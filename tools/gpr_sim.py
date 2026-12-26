#!/usr/bin/env python3
"""GPR-1 device emulator for app development: serves the gateway WebSocket (ws://HOST:PORT/ws) and the
OTA endpoints, speaking the real frame protocol (firmware/common/gpr_protocol.h).

  python3 tools/gpr_sim.py [--port 8765]        then connect the app to <this machine's IP>:8765

Emits HELLO on PING, STATUS 2 Hz, POWER_INFO 1 Hz (fuel gauge draining / charging), NAV 20 Hz along a
straight line with RTK fix, and time-domain TRACEs (~25/s while armed) over three buried targets
(hyperbolas) plus a layer. Handles SET_CONFIG, START/STOP, CALIBRATE, EXPANSION, POD_WRITE, POWER, BEEP. Stdlib only.
"""
import argparse
import asyncio
import base64
import hashlib
import math
import random
import struct
import time

import gpr_tool as g

C = 0.299792458
EPS_R = 9.0
V = C / math.sqrt(EPS_R)
TARGETS = [(4.0, 0.6, 1.0), (9.0, 1.2, 0.7), (15.0, 0.9, 0.9)]   # (x m, depth m, amplitude)
POD_EUI = bytes.fromhex('70B3D5123456')   # 24AA025E48 factory EUI-48 at 0xFA, not writable
POD_EE = bytearray(b'\xff' * 0x80)        # blank pod EEPROM user array; one pod, so it outlives a client


class Device:
    def __init__(self):
        self.seq = 0
        self.cfg = g.CONFIG.unpack(g.default_config())
        self.armed = False
        self.trace_idx = 0
        self.x = 0.0
        self.soc = 83.0
        self.charging = False
        self.t0 = time.time()
        self.exp = bytes(8)
        self.ee = POD_EE                      # a reconnecting client finds the same pod

    def frame(self, t, payload=b''):
        self.seq = (self.seq + 1) & 0xFFFF
        return g.encode(t, payload, seq=self.seq)

    def hello(self):
        return self.frame(0x01, struct.pack('<BBHHII16s', 2, ord('A'), 0x000A, 0x0103, 0x1F2E3D4C,
                                            (1 << 12) - 1, b'GPR-1 (sim)'))

    def status(self):
        rate = 25.0 if self.armed else 0.0
        return self.frame(0x02, struct.pack('<IHhBBbBBBBBHHII', int((time.time() - self.t0) * 1000),
                                            int(6400 + 20 * self.soc), -450 if not self.charging else 1800,
                                            int(self.soc), 2 if self.charging else 0, 31, 2 if self.armed else 0,
                                            1 if self.armed else 0, 6, 22, 1, 0, int(rate * 10), self.trace_idx, 28000))

    def power(self):
        ibat = 1800 if self.charging else -450
        return self.frame(0x17, struct.pack('<HHHHhBBHHBBHHHHbbHH', 20000 if self.charging else 0,
                                            2100 if self.charging else 0, 8050, int(6400 + 20 * self.soc), ibat,
                                            1 if self.charging else 0, 2 if self.charging else 0,
                                            20000 if self.charging else 0, 2250 if self.charging else 0,
                                            int(self.soc), 97, int(68 * self.soc), 6800,
                                            0xFFFF if self.charging else int(self.soc * 8.8),
                                            int((100 - self.soc) * 1.5) if self.charging else 0xFFFF, 27, 38, 0, 0))

    def nav(self):
        lat0, lon0 = 47.620500, -122.349300
        lat = lat0 + self.x / 111_320.0
        t_ns = int((time.time() - 315964800 + 18) * 1e9)
        return self.frame(0x11, struct.pack('<qiiiHHhhHhiBBH', t_ns, int(lat * 1e7), int(lon0 * 1e7), 52_300, 12, 20,
                                            80, -150, 0, 800 if self.armed else 0, int(self.x * 1000), 6, 7, 0))

    def exp_status(self):
        acc, role, falling, ext, clk = struct.unpack_from('<BBBBB', self.exp)
        return self.frame(0x18, self.exp[:8] + struct.pack('<IIIIII', 10_000_000 if ext else 25_000_000,
                                                          10_000_012 if ext else 0, 0, self.trace_idx if role == 1 else 0,
                                                          0xC22539, 65536))

    def pod_info(self):
        """Mirror pod_probe(): "PPD1" plus a good CRC over the first 44 bytes, else unprogrammed."""
        ok = (struct.unpack_from('<I', self.ee)[0] == 0x31445050
              and g.crc16(self.ee[:44]) == struct.unpack_from('<H', self.ee, 44)[0])
        info = bytearray(self.ee[4:44] if ok else bytes(40))
        if not ok:
            info[24:36] = b'unprogrammed'
        info[0:6] = POD_EUI                   # the write-protected area always wins
        return self.frame(0x15, bytes(info))

    def pod_write(self, p):
        """POD_WRITE payload is [offset][bytes...]; anything reaching 0x80 is refused, as in pod.c."""
        if len(p) < 2 or p[0] + len(p) - 1 > 0x80:
            return False
        self.ee[p[0]:p[0] + len(p) - 1] = p[1:]
        return True

    def trace(self):
        n = self.cfg[15]                      # time_samples
        f_start, f_stop, steps = self.cfg[0], self.cfg[1], self.cfg[2]
        f_step = max((f_stop - f_start) // max(steps - 1, 1), 200)
        dt = 1.0 / (n * f_step * 1e3) * 1e9   # ns
        bw = (f_stop - f_start) * 1e3
        width = 1.0 / max(bw, 1e6) * 1e9      # ns, pulse width ~ 1/B
        s = [random.gauss(0, 0.004) for _ in range(n)]

        def add(t_ns, a):
            for k in range(max(0, int((t_ns - 4 * width) / dt)), min(n, int((t_ns + 4 * width) / dt) + 1)):
                u = (k * dt - t_ns) / width
                s[k] += a * (1 - 2 * (math.pi * u) ** 2) * math.exp(-(math.pi * u) ** 2)
        add(1.0, 1.0)                                       # direct wave
        add(2 * 1.8 / V, 0.25)                              # layer at 1.8 m
        for tx, d, a in TARGETS:
            r = math.hypot(self.x - tx, d)
            add(2 * r / V, a * 0.6 * (d / r) ** 2)
        scale = max(abs(v) for v in s) / 30000
        body = struct.pack(f'<{n}h', *[int(v / scale) for v in s])
        hdr = g.TRACE_HDR.pack(self.trace_idx, int((time.time() - 315964800 + 18) * 1e9), int(time.time() * 1e6) & 0xFFFFFFFF,
                               int(self.x * 1000), 1, 1, n, f_start, f_step, scale, 0, 20, 12, self.seq, 0)
        self.trace_idx += 1
        return self.frame(0x10, hdr + body)

    def handle(self, t, p):
        out = [self.frame(0x30, struct.pack('<BBH', t, 0, 0))]
        if t == 0x31:
            out.append(self.hello())
        elif t == 0x20 and len(p) >= 32:
            self.cfg = g.CONFIG.unpack(p[:32])
            out.append(self.frame(0x29, p[:32]))
        elif t == 0x29:
            out.append(self.frame(0x29, g.CONFIG.pack(*self.cfg)))
        elif t == 0x21:
            self.armed = True
        elif t == 0x22:
            self.armed = False
        elif t == 0x23:
            out.append(self.frame(0x14, struct.pack('<BBHffB3x', p[0] if p else 0, 0, 256, 0.84, -12.5, 24)))
            if p and p[0] == 3:
                out.append(self.frame(0x13, struct.pack('<H', 64) + bytes(200 if i in (12, 13, 40) else random.randint(0, 40)
                                                                           for i in range(64))))
        elif t == 0x27:
            if self.pod_write(p):
                out.insert(0, self.pod_info())       # a successful write re-probes, as pod.c does
            else:
                out[0] = self.frame(0x30, struct.pack('<BBH', t, 3, 0))
        elif t == 0x2B:
            if len(p) >= 8:
                rising = p[0] and not self.exp[0]    # accessory power up re-triggers pod detect
                self.exp = p[:8]
                if rising:
                    out.append(self.pod_info())
            out.append(self.exp_status())
        elif t == 0x25 and p and p[0] == 1:
            self.armed = False
        return out


async def ws_send(writer, data):
    hdr = bytearray([0x82])
    n = len(data)
    if n < 126:
        hdr.append(n)
    elif n < 65536:
        hdr += bytes([126]) + struct.pack('>H', n)
    else:
        hdr += bytes([127]) + struct.pack('>Q', n)
    writer.write(bytes(hdr) + data)
    await writer.drain()


async def ws_recv(reader):
    b0, b1 = await reader.readexactly(2)
    op, n = b0 & 0x0F, b1 & 0x7F
    if n == 126:
        n = struct.unpack('>H', await reader.readexactly(2))[0]
    elif n == 127:
        n = struct.unpack('>Q', await reader.readexactly(8))[0]
    mask = await reader.readexactly(4) if b1 & 0x80 else b'\0\0\0\0'
    data = bytes(c ^ mask[i % 4] for i, c in enumerate(await reader.readexactly(n)))
    return op, data


async def client(reader, writer):
    req = (await reader.readuntil(b'\r\n\r\n')).decode(errors='replace')
    path = req.split(' ')[1] if ' ' in req else '/'
    headers = {l.split(':', 1)[0].strip().lower(): l.split(':', 1)[1].strip() for l in req.split('\r\n')[1:] if ':' in l}
    if path.startswith('/api/'):
        body = await reader.readexactly(int(headers.get('content-length', '0')))
        msg = f'{{"device":"GPR-1 (sim)","ota_bytes":{len(body)}}}'.encode()
        writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n' % len(msg) + msg)
        await writer.drain()
        writer.close()
        return
    key = headers.get('sec-websocket-key', '')
    acc = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
    writer.write(('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                  f'Sec-WebSocket-Accept: {acc}\r\n\r\n').encode())
    await writer.drain()
    dev = Device()
    print('client connected', writer.get_extra_info('peername'))
    await ws_send(writer, dev.pod_info())      # the gateway replays the last plug-in event

    async def rx():
        while True:
            op, data = await ws_recv(reader)
            if op == 8:
                return
            for t, _, p in g.frames(data):
                for f in dev.handle(t, p):
                    await ws_send(writer, f)

    async def tx():
        k = 0
        while True:
            await asyncio.sleep(0.04)
            k += 1
            if dev.armed:
                dev.x += 0.8 * 0.04
                if dev.x > 20:
                    dev.x = 0.0
                await ws_send(writer, dev.trace())
            if k % 2 == 0:
                await ws_send(writer, dev.nav())
            if k % 12 == 0:
                await ws_send(writer, dev.status())
            if k % 25 == 0:
                dev.soc = max(5.0, dev.soc - 0.05) if not dev.charging else min(100.0, dev.soc + 0.2)
                await ws_send(writer, dev.power())

    try:
        await asyncio.gather(rx(), tx())
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        print('client disconnected')
        writer.close()


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8765)
    a = ap.parse_args()
    srv = await asyncio.start_server(client, '0.0.0.0', a.port)
    print(f'GPR-1 simulator on ws://0.0.0.0:{a.port}/ws')
    async with srv:
        await srv.serve_forever()


if __name__ == '__main__':
    asyncio.run(main())
