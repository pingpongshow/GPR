#!/usr/bin/env python3
"""GPR-1 desktop tool: decode device frames, export B-scans, live view.

  gpr_tool.py info   LOG.GPR                  summary of a microSD log
  gpr_tool.py export LOG.GPR out.npz          traces (+ positions) to NumPy
  gpr_tool.py segy   LOG.GPR out.sgy          SEG-Y rev 1 (IEEE float, coordinates in trace headers)
  gpr_tool.py live   [ws://gpr.local/ws]      connect over Wi-Fi, configure, stream and plot (needs websockets, matplotlib)
  gpr_tool.py status [ws://gpr.local/ws]      one-shot device snapshot: versions, rails, state (bringup)
  gpr_tool.py pod    read|write|cal|verify    programme / check an antenna pod's EEPROM (pod --help)
  gpr_tool.py selftest                        round-trip test of the frame codec

The wire format is defined in firmware/common/gpr_protocol.h.
"""
import argparse
import base64
import json
import os
import socket
import struct
import sys
import time
import urllib.parse

import numpy as np

import pod_eeprom as pod

MAGIC = 0x5047
HDR = struct.Struct('<HBBHH')
MSG = {0x01: 'HELLO', 0x02: 'STATUS', 0x03: 'LOG_TEXT', 0x10: 'TRACE', 0x11: 'NAV', 0x12: 'MARK', 0x13: 'RFI_MAP',
       0x14: 'CAL_RESULT', 0x15: 'POD_INFO', 0x16: 'GNSS_RAW', 0x17: 'POWER_INFO', 0x18: 'EXP_STATUS',
       0x20: 'SET_CONFIG', 0x21: 'START', 0x22: 'STOP', 0x23: 'CALIBRATE', 0x24: 'RTCM', 0x25: 'POWER', 0x26: 'LOG',
       0x27: 'POD_WRITE', 0x28: 'SET_NAV', 0x29: 'CONFIG', 0x2A: 'BEEP', 0x2B: 'EXPANSION', 0x30: 'ACK', 0x31: 'PING'}
TRACE_HDR = struct.Struct('<IqIiBBHIIfHBBHH')          # 44 bytes
NAV = struct.Struct('<qiiiHHhhHhiBBH')                  # 40 bytes
CONFIG = struct.Struct('<IIHHHbBBBBBHHBBHBBBB')         # 32 bytes
POWER = struct.Struct('<HHHHhBBHHBBHHHHbbHH')           # 32 bytes (gpr_power_info_t)
EXP_CFG = struct.Struct('<BBBBB3x')                     # 8 bytes (gpr_exp_cfg_t)
EXP_STATUS = struct.Struct('<8sIIIIII')                 # 32 bytes (gpr_exp_status_t)
HELLO = struct.Struct('<BBHHII16s')                     # 28 bytes (gpr_hello_t)
STATUS = struct.Struct('<IHhBBbBBBBBHHII')              # 28 bytes (gpr_status_t)
RADAR_STATE = ('idle', 'armed', 'scanning', 'calibrating', 'RFI scan', 'fault')
CHARGE_STATE = ('not charging', 'precharge', 'fast charge', 'taper', 'done', 'fault')
GNSS_FIX = {0: 'none', 2: '2D', 3: '3D', 4: 'DGNSS', 5: 'RTK float', 6: 'RTK fixed'}
ERRORS = ('TX PLL unlocked', 'LO PLL unlocked', 'ADC overrun', 'clipping', 'microSD', 'GNSS', 'IMU',
          'battery low', 'lift-off', 'regulatory', 'link', 'charger', 'reference lost')
CAPS = ('RTK', 'IMU', 'wheel', 'microSD', 'dual TX', 'dual RX', 'loop-back', 'expansion',
        'external reference', 'memory add-on', 'fuel gauge', 'USB PD')


def decode_power(p):
    v = POWER.unpack_from(p)
    keys = ('vbus_mv', 'ibus_ma', 'vsys_mv', 'vbat_mv', 'ibat_ma', 'input', 'charge_state', 'pd_mv', 'pd_ma',
            'soc_pct', 'soh_pct', 'remaining_mah', 'full_mah', 'tte_min', 'ttf_min', 'pack_temp_c', 'charger_temp_c',
            'charger_faults', 'reserved')
    d = dict(zip(keys, v))
    d['input'] = ('none', 'USB-C', 'DC')[d['input']] if d['input'] < 3 else d['input']
    return d


def expansion_cmd(acc_power=0, sync_role=0, sync_in_falling=0, ref_external=0, clk_out=0):
    """Payload for GPR_CMD_EXPANSION (0x2B). sync_role: 0 off, 1 master, 2 follower."""
    return EXP_CFG.pack(acc_power, sync_role, sync_in_falling, ref_external, clk_out)


def crc16(data, crc=0xFFFF):
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def encode(mtype, payload=b'', seq=0, flags=0):
    h = HDR.pack(MAGIC, mtype, flags, len(payload), seq) + payload
    return h + struct.pack('<H', crc16(h))


def frames(data):
    """Yield (type, seq, payload) from a byte stream, resynchronising on the magic."""
    i, n = 0, len(data)
    while i + 10 <= n:
        if data[i] != 0x47 or data[i + 1] != 0x50:
            i += 1
            continue
        _, t, _, ln, seq = HDR.unpack_from(data, i)
        end = i + 8 + ln + 2
        if ln > 12288 or end > n:
            i += 1
            continue
        if crc16(data[i:i + 8 + ln]) == struct.unpack_from('<H', data, i + 8 + ln)[0]:
            yield t, seq, data[i + 8:i + 8 + ln]
            i = end
        else:
            i += 1


def load(path):
    raw = open(path, 'rb').read()
    if raw[:7] == b'GPR1LOG':
        raw = raw[16:]
    traces, navs, marks, other = [], [], [], {}
    for t, seq, p in frames(raw):
        if t == 0x10:
            h = TRACE_HDR.unpack_from(p)
            idx, tg, tl, wheel, ch, fmt, n, f0, df, scale, flags, txa, rxa, nav_seq, _ = h
            body = p[TRACE_HDR.size:]
            if fmt == 1:
                data = np.frombuffer(body, '<i2', n).astype(np.float32) * scale
            elif fmt == 0:
                iq = np.frombuffer(body, '<i2', 2 * n).astype(np.float32) * scale
                data = iq[0::2] + 1j * iq[1::2]
            else:
                data = np.frombuffer(body, '<f4', 2 * n)
                data = data[0::2] + 1j * data[1::2]
            traces.append(dict(idx=idx, t_gnss_ns=tg, t_local_us=tl, wheel=wheel, channel=ch, fmt=fmt,
                               f_start_khz=f0, f_step_khz=df, flags=flags, nav_seq=nav_seq, data=data))
        elif t == 0x11:
            v = NAV.unpack_from(p)
            navs.append(dict(seq=seq, t_gnss_ns=v[0], lat=v[1] * 1e-7, lon=v[2] * 1e-7, h=v[3] * 1e-3,
                             hacc=v[4] * 1e-3, roll=v[6] / 100, pitch=v[7] / 100, heading=v[8] / 100,
                             along=v[10] * 1e-3, fix=v[11]))
        elif t == 0x12:
            marks.append(struct.unpack_from('<Iq', p))
        else:
            other[MSG.get(t, hex(t))] = other.get(MSG.get(t, hex(t)), 0) + 1
    return traces, navs, marks, other


def positions(traces, navs):
    """Interpolate lat/lon/h for each trace from NAV samples by GNSS time (fallback: nearest nav_seq)."""
    if not navs:
        return np.full((len(traces), 3), np.nan)
    tn = np.array([n['t_gnss_ns'] for n in navs], dtype=np.float64)
    ll = np.array([[n['lat'], n['lon'], n['h']] for n in navs])
    out = np.zeros((len(traces), 3))
    for i, tr in enumerate(traces):
        if tr['t_gnss_ns'] and tn.max() > 0:
            for k in range(3):
                out[i, k] = np.interp(tr['t_gnss_ns'], tn, ll[:, k])
        else:
            j = min(range(len(navs)), key=lambda j: abs(((navs[j]['seq'] - tr['nav_seq']) + 32768) % 65536 - 32768))
            out[i] = ll[j]
    return out


def cmd_info(path):
    traces, navs, marks, other = load(path)
    print(f'{len(traces)} traces, {len(navs)} nav samples, {len(marks)} marks, other: {other}')
    if traces:
        t0 = traces[0]
        print(f'channel(s) {sorted({t["channel"] for t in traces})}, format {t0["fmt"]}, n={len(t0["data"])}, '
              f'band {t0["f_start_khz"] / 1e3:.1f} MHz + k*{t0["f_step_khz"] / 1e3:.3f} MHz')
        flags = np.bitwise_or.reduce([t['flags'] for t in traces])
        print(f'flags seen: 0x{flags:04x} (1 clip, 2 liftoff, 4 rfi-interp, 8 unlock, 16 calibrated, 32 mark)')


def cmd_export(path, out):
    traces, navs, marks, _ = load(path)
    tt = [t for t in traces if t['fmt'] == 1]
    if not tt:
        sys.exit('no time-domain traces in log')
    B = np.stack([t['data'] for t in tt], axis=1)
    dt = 1.0 / (len(tt[0]['data']) * tt[0]['f_step_khz'] * 1e3)
    np.savez_compressed(out, bscan=B, dt=dt, pos=positions(tt, navs), channel=[t['channel'] for t in tt],
                        wheel=[t['wheel'] for t in tt], t_gnss_ns=[t['t_gnss_ns'] for t in tt],
                        flags=[t['flags'] for t in tt])
    print(f'wrote {out}: {B.shape[1]} traces x {B.shape[0]} samples, dt = {dt * 1e12:.1f} ps')


def cmd_segy(path, out):
    traces, navs, _, _ = load(path)
    tt = [t for t in traces if t['fmt'] == 1]
    if not tt:
        sys.exit('no time-domain traces in log')
    ns = len(tt[0]['data'])
    dt_ps = round(1e12 / (ns * tt[0]['f_step_khz'] * 1e3))
    pos = positions(tt, navs)
    with open(out, 'wb') as f:
        f.write(b'C 1 GPR-1 SFCW GPR'.ljust(80) + b''.join(f'C{i:2d}'.encode().ljust(80) for i in range(2, 41)))
        bh = bytearray(400)
        struct.pack_into('>h', bh, 16, max(1, dt_ps // 1000))  # sample interval (us field; GPR uses ps/1000)
        struct.pack_into('>h', bh, 20, ns)
        struct.pack_into('>h', bh, 24, 5)                       # IEEE float
        struct.pack_into('>h', bh, 300, 0x0100)                 # SEG-Y rev 1
        struct.pack_into('>h', bh, 302, 1)                      # fixed length traces
        f.write(bh)
        for i, t in enumerate(tt):
            th = bytearray(240)
            struct.pack_into('>i', th, 0, i + 1)
            struct.pack_into('>h', th, 70, -10000)               # coordinate scalar: /10000
            struct.pack_into('>h', th, 88, 2)                    # units: seconds of arc -> use degrees*1e4 here
            struct.pack_into('>i', th, 72, int(round(pos[i, 1] * 1e4)) if np.isfinite(pos[i, 1]) else 0)
            struct.pack_into('>i', th, 76, int(round(pos[i, 0] * 1e4)) if np.isfinite(pos[i, 0]) else 0)
            struct.pack_into('>h', th, 114, ns)
            struct.pack_into('>h', th, 116, max(1, dt_ps // 1000))
            f.write(th)
            f.write(np.asarray(t['data'], '>f4').tobytes())
    print(f'wrote {out}: {len(tt)} traces, {ns} samples, dt {dt_ps} ps')


def default_config(**kw):
    c = dict(f_start_khz=100000, f_stop_khz=2600000, n_steps=256, dwell_samples=120, settle_us=60, tx_power_dbm=-10,
             rx_att_halfdb=0xFF, channels=1, stacks=1, trigger=0, out_fmt=1, trace_spacing_mm=20,
             trace_period_ms=0, region=0, window=1, time_samples=1024, rfi_avoid=1, liftoff_mute=1, log_sd=1,
             reserved=0)
    c.update(kw)
    return CONFIG.pack(*c.values())


def cmd_live(url):
    import asyncio

    import matplotlib.pyplot as plt
    import websockets

    async def run():
        async with websockets.connect(url, max_size=None) as ws:
            await ws.send(encode(0x31))                     # ping -> HELLO
            await ws.send(encode(0x20, default_config()))  # config
            await ws.send(encode(0x21))                     # start (hold SCAN to transmit)
            cols = []
            plt.ion()
            fig, ax = plt.subplots()
            img = None
            while True:
                msg = await ws.recv()
                for t, seq, p in frames(msg):
                    if t == 0x10:
                        h = TRACE_HDR.unpack_from(p)
                        n, scale = h[6], h[9]
                        cols.append(np.frombuffer(p[TRACE_HDR.size:], '<i2', n) * scale)
                        cols = cols[-400:]
                        B = np.stack(cols, 1)
                        B = B - B.mean(axis=1, keepdims=True)    # background removal
                        if img is None:
                            img = ax.imshow(B, aspect='auto', cmap='gray')
                        else:
                            img.set_data(B)
                            img.set_clim(-3 * B.std(), 3 * B.std())
                        plt.pause(0.001)
                    elif t == 0x17:
                        pw = decode_power(p)
                        print(f"POWER in={pw['input']} PD {pw['pd_mv']} mV/{pw['pd_ma']} mA  VBAT {pw['vbat_mv']} mV "
                              f"{pw['ibat_ma']:+d} mA  SOC {pw['soc_pct']} %")
                    elif t in (0x01, 0x02, 0x03, 0x18, 0x30):
                        print(MSG.get(t), p[:64])

    asyncio.run(run())


# ------------------------------------------------------------------ one-shot status
POD_URL = 'ws://gpr.local/ws'


def bits(value, names):
    return [n for i, n in enumerate(names) if value & (1 << i)]


def cmd_status(args):
    """Print one snapshot of the device: versions, rails, radar and navigation state.

    Bringup wants a single answer, not a plot, so this stays in the standard library - no
    websockets package, no matplotlib. The device pushes HELLO/STATUS/POWER unprompted, and a PING
    provokes an immediate HELLO, so listening briefly is enough.
    """
    url = next((a for a in args if not a.startswith('-')), POD_URL)
    wait = 3.0
    link = WsLink(url)
    try:
        link.send(0x31)                                  # PING -> HELLO
        seen = {}
        for t, _seq, p in link.poll(time.monotonic() + wait):
            if t in (0x01, 0x02, 0x15, 0x17, 0x18) and t not in seen:
                seen[t] = p
            if {0x01, 0x02}.issubset(seen) and len(seen) >= 3:
                break
    finally:
        link.close()

    if 0x01 in seen and len(seen[0x01]) >= HELLO.size:
        pv, rev, fw_s, fw_e, serial, caps, name = HELLO.unpack_from(seen[0x01])
        nm = name.split(b'\0')[0].decode(errors='replace')
        print(f'{nm} rev {chr(rev) if 32 < rev < 127 else rev}  serial {serial:08X}  protocol v{pv}')
        print(f'  firmware   STM32 {fw_s >> 8}.{fw_s & 0xFF}   ESP32 {fw_e >> 8}.{fw_e & 0xFF}')
        print(f'  capability {", ".join(bits(caps, CAPS)) or "none reported"}')
    else:
        print(f'{url}: no HELLO in {wait:g} s - the ESP32 answered but the STM32 link may be down')

    if 0x02 in seen and len(seen[0x02]) >= STATUS.size:
        (up, vbat, ibat, soc, chg, tb, rs, dead, fix, sats, pod, err, rate,
         total, sd) = STATUS.unpack_from(seen[0x02])
        print(f'  radar      {RADAR_STATE[rs] if rs < len(RADAR_STATE) else rs}'
              f'{"  SCAN held" if dead else ""}   {rate / 10:.1f} traces/s, {total} total')
        print(f'  power      VBAT {vbat / 1000:.2f} V {ibat:+d} mA, {soc} %, '
              f'{CHARGE_STATE[chg] if chg < len(CHARGE_STATE) else chg}, board {tb} C')
        print(f'  navigation {GNSS_FIX.get(fix, fix)}, {sats} satellites')
        print(f'  storage    {sd} MB free      pod {"present" if pod else "none"}')
        print(f'  uptime     {up // 3600000} h {up // 60000 % 60} m {up // 1000 % 60} s')
        bad = bits(err, ERRORS)
        print(f'  errors     {", ".join(bad) if bad else "none"}')
    else:
        print('  no STATUS received')

    if 0x17 in seen and len(seen[0x17]) >= POWER.size:
        pw = decode_power(seen[0x17])
        src = ('none', 'USB-C', 'DC jack')[pw['input']] if pw['input'] < 3 else pw['input']
        pd = f", PD {pw['pd_mv'] / 1000:.1f} V / {pw['pd_ma'] / 1000:.2f} A" if pw['pd_mv'] else ''
        print(f"  input      {src}{pd}, VBUS {pw['vbus_mv'] / 1000:.2f} V {pw['ibus_ma']} mA")
        print(f"  gauge      {pw['soc_pct']} %, health {pw['soh_pct']} %, "
              f"{pw['remaining_mah']}/{pw['full_mah']} mAh, pack {pw['pack_temp_c']} C")
    if 0x15 in seen:
        try:
            print(f"  pod        {pod_eeprom.format_info(pod_eeprom.parse_info(seen[0x15]))}")
        except Exception:
            pass
    return 0


class WsLink:
    """Blocking WebSocket client for short command/ACK exchanges.

    cmd_live streams through the asyncio `websockets` package; pod programming is a handful of round
    trips on a bench, so it stays in the standard library instead and mirrors the server-side framing
    in gpr_sim.py. Binary frames only, no fragmentation, no TLS - the device is on the local network.
    """

    def __init__(self, url=POD_URL, timeout=6.0):
        u = urllib.parse.urlparse(url if '://' in url else 'ws://' + url)
        if u.scheme != 'ws':
            sys.exit(f'{url}: only ws:// is supported here (use cmd_live for anything else)')
        self.seq, self.buf = 0, b''
        try:
            self.sock = socket.create_connection((u.hostname, u.port or 80), timeout)
        except OSError as e:
            sys.exit(f'{url}: {e}')
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f'GET {u.path or "/ws"} HTTP/1.1\r\nHost: {u.hostname}\r\nUpgrade: websocket\r\n'
                           f'Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n'
                           'Sec-WebSocket-Version: 13\r\n\r\n').encode())
        while b'\r\n\r\n' not in self.buf:
            self._more()
        head, self.buf = self.buf.split(b'\r\n\r\n', 1)
        status = head.split(b'\r\n')[0].decode(errors='replace')
        if ' 101' not in status:
            sys.exit(f'{url}: not a WebSocket endpoint ({status})')

    def _more(self):
        b = self.sock.recv(65536)
        if not b:
            raise ConnectionError('link closed')
        self.buf += b

    def _frame(self):
        """One WebSocket frame, or None when more bytes are needed.

        Nothing is consumed until the whole frame has arrived, so a poll that runs out of time in the
        middle of one leaves the stream in step for the next command.
        """
        b = self.buf
        if len(b) < 2:
            return None
        n, i = b[1] & 0x7F, 2
        if n == 126:
            if len(b) < 4:
                return None
            n, i = struct.unpack_from('>H', b, 2)[0], 4
        elif n == 127:
            if len(b) < 10:
                return None
            n, i = struct.unpack_from('>Q', b, 2)[0], 10
        if b[1] & 0x80:
            i += 4
        if len(b) < i + n:
            return None
        data, self.buf = b[i:i + n], b[i + n:]
        if b[1] & 0x80:
            data = bytes(c ^ b[i - 4 + k % 4] for k, c in enumerate(data))
        return b[0] & 0x0F, data

    def _ws(self, op, data):
        mask, n, h = os.urandom(4), len(data), bytearray([0x80 | op])   # clients must mask
        if n < 126:
            h.append(0x80 | n)
        elif n < 65536:
            h += bytes([0xFE]) + struct.pack('>H', n)
        else:
            h += bytes([0xFF]) + struct.pack('>Q', n)
        self.sock.sendall(bytes(h) + mask + bytes(c ^ mask[i % 4] for i, c in enumerate(data)))

    def send(self, mtype, payload=b''):
        self.seq = (self.seq + 1) & 0xFFFF
        self._ws(0x2, encode(mtype, payload, seq=self.seq))
        return self.seq

    def message(self):
        """One data message; control frames are dealt with on the way past."""
        while True:
            f = self._frame()
            if f is None:
                self._more()
                continue
            op, data = f
            if op == 0x8:
                raise ConnectionError('link closed by the device')
            if op == 0x9:
                self._ws(0xA, data)
            elif op in (0x0, 0x1, 0x2):
                return data

    def poll(self, deadline):
        """Yield (type, seq, payload) until deadline (time.monotonic), then stop quietly."""
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return
            self.sock.settimeout(left)
            try:
                msg = self.message()
            except (TimeoutError, socket.timeout):
                return
            yield from frames(msg)

    def close(self):
        try:
            self._ws(0x8, b'\x03\xe8')
        except OSError:
            pass
        self.sock.close()


def pod_exchange(link, mtype, payload=b'', timeout=6.0):
    """Send a command, wait for its ACK, and keep the last POD_INFO seen on the way.

    pod_write() re-probes the pod before cmd.c sends the ACK, so a chunked write produces one
    POD_INFO per chunk; only the last describes the finished header, and the intermediate ones
    legitimately read as unprogrammed while the CRC is stale.
    """
    seq = link.send(mtype, payload)
    info, deadline = None, time.monotonic() + timeout
    for t, _, p in link.poll(deadline):
        if t == 0x15 and len(p) >= 40:
            info = bytes(p[:40])
        elif t == 0x30 and len(p) >= 4:
            acked, code, acked_seq = struct.unpack_from('<BBH', p)
            if acked == mtype and acked_seq in (seq, 0):      # some gateways ack with seq 0
                return code, info
    return None, info


def pod_provoke(link, timeout=6.0, linger=1.5):
    """Cycle accessory power so the pod-detect interrupt re-probes and POD_INFO comes back.

    The protocol has no 'read pod EEPROM' command - POD_INFO is only emitted on plug-in and after a
    successful POD_WRITE - so this is the one non-destructive way to ask for it again. The re-probe
    runs from pod_poll(), i.e. after the ACK, so keep listening once the ACK has landed.
    """
    pod_exchange(link, 0x2B, expansion_cmd(acc_power=0), timeout)
    return pod_exchange(link, 0x2B, expansion_cmd(acc_power=1), timeout)[1] or pod_listen(link, linger)


def pod_listen(link, wait):
    """Pick up a POD_INFO the device volunteers (plug-in, or a gateway replaying the last one)."""
    info = None
    for t, _, p in link.poll(time.monotonic() + wait):
        if t == 0x15 and len(p) >= 40:
            info = bytes(p[:40])
    return info


def pod_put(link, off, blob, timeout=6.0):
    """Write blob at off in page-aligned chunks; returns the device's final POD_INFO."""
    info = None
    for o, d in pod.chunks(off, blob):
        code, got = pod_exchange(link, 0x27, bytes([o]) + d, timeout)
        info = got or info
        if code is None:
            sys.exit(f'no ACK for the chunk at 0x{o:02X} - pod EEPROM is now half written')
        if code:
            sys.exit(f'device refused the chunk at 0x{o:02X} (ACK code {code}: 2 bad param, 3 busy/no pod)')
        print(f'  wrote 0x{o:02X} +{len(d):2d}')
    return info


def pod_check(info, want, what='header'):
    """Compare a POD_INFO against the header we wrote. Exits non-zero on any mismatch.

    eui48 is exempt: pod_probe() always overwrites it from the write-protected 0xFA..0xFF, so the
    bytes we store there are only ever documentation.
    """
    if not info:
        sys.exit(f'{what} written but the device sent no POD_INFO to check it against')
    got, exp = pod.parse_info(info), pod.parse_header(want)
    bad = [k for k in pod.INFO_FIELDS if k != 'eui48' and got[k] != exp[k]]
    if bad:
        for k in bad:
            print(f'  MISMATCH {k}: wrote {exp[k]!r}, pod reports {got[k]!r}')
        sys.exit(f'{what} read-back failed - the pod reports {got["name"]!r}')
    print(f'read-back ok: {got["name"]!r} model {got["model"]}, EUI {got["eui48"]}')
    return got


def pod_identity(args, info=None):
    """Header bytes from the CLI identity arguments, defaulting the EUI-48 to whatever the pod reports."""
    eui = args.eui or (pod.parse_info(info)['eui48'] if info else '00:00:00:00:00:00')
    return pod.pack_header(eui48=eui, model=args.model, f_min_khz=int(round(args.f_min * 1000)),
                           f_max_khz=int(round(args.f_max * 1000)), phase_center_mm=args.phase_centre,
                           separation_mm=args.separation, time_zero_ps=args.time_zero, pol_a=args.pol_a,
                           pol_b=args.pol_b, name=args.name)


def cmd_pod(argv):
    """Programme and check the antenna pod's 24AA025E48 EEPROM (layout in pod_eeprom.py).

    The pod is written over the radar link with GPR_CMD_POD_WRITE, in chunks that respect the 16-byte
    page boundaries and stop at 0x80. There is no matching read command: the device only ever reports
    the 40-byte gpr_pod_info_t, so 'read'/'verify' check the identity header against what the pod says
    and the calibration record can only be verified from a local image or a bench programmer.

    'cal' takes JSON, frequencies in MHz, magnitude in dB and phase in degrees:

        {"date": "2026-09-19", "time_zero_ps": 812, "phase_centre_mm": -41.3,
         "points": [[250, -0.5, 4.2], [300, -0.4, 9.1], ...]}   uniform grid, at most 20 points
    """
    link_args = argparse.ArgumentParser(add_help=False)
    link_args.add_argument('--url', default=POD_URL, help=f'device WebSocket (default {POD_URL})')
    link_args.add_argument('--timeout', type=float, default=6.0, help='seconds to wait for each ACK')
    link_args.add_argument('--wait', type=float, default=1.5, help='seconds to listen for POD_INFO first')
    link_args.add_argument('--probe', action='store_true',
                           help='cycle accessory power to make the device re-probe the pod')
    ap = argparse.ArgumentParser(prog='gpr_tool.py pod', description=cmd_pod.__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='what', required=True)

    p = sub.add_parser('read', parents=[link_args], help='print the fitted pod, or decode a local image')
    p.add_argument('--blob', help='decode a raw 128-byte EEPROM image instead of talking to a device')

    p = sub.add_parser('write', parents=[link_args], help='write the identity header')
    p.add_argument('--name', required=True, help='pod name, 15 characters')
    p.add_argument('--model', type=int, default=0)
    p.add_argument('--eui', help='factory EUI-48 (default: whatever the pod reports)')
    p.add_argument('--f-min', type=float, default=0.0, metavar='MHz')
    p.add_argument('--f-max', type=float, default=0.0, metavar='MHz')
    p.add_argument('--phase-centre', type=int, default=0, metavar='MM')
    p.add_argument('--separation', type=int, default=0, metavar='MM', help='Tx-Rx feed spacing')
    p.add_argument('--time-zero', type=int, default=0, metavar='PS')
    p.add_argument('--pol-a', type=int, default=0, choices=(0, 1), help='0 along track, 1 cross track')
    p.add_argument('--pol-b', type=int, default=0, choices=(0, 1))
    p.add_argument('--out', help='build the image into this file instead of writing the pod')

    p = sub.add_parser('cal', parents=[link_args], help='write a measured calibration record')
    p.add_argument('json', help='calibration file, see the description above')
    p.add_argument('--sync-header', action='store_true',
                   help="copy the record's time-zero and phase centre into the identity header")
    p.add_argument('--out', help='build the record into this file instead of writing the pod')

    p = sub.add_parser('verify', parents=[link_args], help='check a pod, or a local image')
    p.add_argument('--blob', help='check the CRCs of a raw 128-byte image')
    p.add_argument('--expect', help='image file the fitted pod must agree with (as built by --out)')
    a = ap.parse_args(argv)

    if a.what in ('read', 'verify') and a.blob:                       # offline: no device involved
        blob = open(a.blob, 'rb').read()
        print(pod.format_image(blob))
        h, c = pod.parse_header(blob), pod.parse_cal(blob, pod.CAL_OFF)
        if not (h['magic_ok'] and h['crc_ok']) or (c is not None and not c['crc_ok']):
            sys.exit(f'{a.blob}: bad image')
        return
    if a.what == 'write' and a.out:
        open(a.out, 'wb').write(pod.pack_image(pod_identity(a)))
        print(f'wrote {a.out}: 128-byte image, identity only')
        return
    if a.what == 'cal' and a.out:
        rec = pod.cal_from_json(json.load(open(a.json)))
        img = bytearray(pod.pack_image())
        if os.path.exists(a.out):                                     # merge into an identity image
            img[:pod.CAL_OFF] = open(a.out, 'rb').read()[:pod.CAL_OFF]
        img[pod.CAL_OFF:pod.CAL_OFF + len(rec)] = rec
        open(a.out, 'wb').write(bytes(img))
        print(f'wrote {a.out}: calibration record {len(rec)}/{pod.CAL_ROOM} bytes at 0x{pod.CAL_OFF:02X}')
        return

    link = WsLink(a.url, a.timeout)
    try:
        info = pod_provoke(link, a.timeout, a.wait) if a.probe else pod_listen(link, a.wait)
        if a.what in ('read', 'verify'):
            if not info:
                sys.exit('no POD_INFO seen - unplug and replug the pod, or try --probe')
            got = pod.parse_info(info)
            print(pod.format_info(info))
            print('(0x2E..0x7F is not readable over the link: the protocol has no POD_READ)')
        if a.what == 'verify':
            if got['name'] == 'unprogrammed':
                sys.exit('pod header is missing or its CRC is bad')
            if a.expect:
                pod_check(info, open(a.expect, 'rb').read()[:pod.HDR_SIZE], 'expected image')
        elif a.what == 'write':
            hdr = pod_identity(a, info)
            print(f'writing {pod.HDR_SIZE} bytes of identity at 0x00')
            pod_check(pod_put(link, 0, hdr, a.timeout), hdr)
        elif a.what == 'cal':
            rec = pod.cal_from_json(json.load(open(a.json)))
            c = pod.parse_cal(rec)
            print(f'writing {len(rec)}/{pod.CAL_ROOM} bytes of calibration at 0x{pod.CAL_OFF:02X}')
            info = pod_put(link, pod.CAL_OFF, rec, a.timeout) or info
            now = pod.parse_info(info) if info else None
            if not now or now['name'] == 'unprogrammed':
                sys.exit('the pod no longer reports a valid identity - write the header first')
            print(f'pod still reads {now["name"]!r}; the record has no read-back path over the link, '
                  'so keep a local image for the bench programmer')
            if a.sync_header:
                now.update(time_zero_ps=c['time_zero_ps'], phase_center_mm=int(round(c['phase_centre_mm'])))
                hdr = pod.repack(now)
                print(f'syncing the header to {c["time_zero_ps"]} ps / {c["phase_centre_mm"]:+.1f} mm')
                pod_check(pod_put(link, 0, hdr, a.timeout), hdr)
    finally:
        link.close()


def selftest():
    p = default_config()
    assert len(p) == 32
    f = encode(0x20, p, seq=7)
    got = list(frames(b'\x00\x47' + f + b'\x13'))
    assert got == [(0x20, 7, p)], got
    assert POWER.size == 32 and EXP_CFG.size == 8 and EXP_STATUS.size == 32
    assert decode_power(POWER.pack(5000, 900, 8000, 7900, 1500, 1, 2, 20000, 2250, 55, 98, 3000, 5400, 0xFFFF, 80,
                                   25, 41, 0, 0))['input'] == 'USB-C'
    # synthetic trace frame
    n = 64
    data = (np.sin(np.arange(n) / 3) * 1000).astype('<i2')
    th = TRACE_HDR.pack(5, 0, 1000, 0, 1, 1, n, 100000, 10000, 0.001, 0, 0, 0, 0, 0)
    tr = encode(0x10, th + data.tobytes())
    import tempfile
    import os
    fn = os.path.join(tempfile.gettempdir(), 'gpr_selftest.GPR')
    open(fn, 'wb').write(b'GPR1LOG\x00' + b'\x01' + b'\x00' * 7 + tr * 3)
    traces, _, _, _ = load(fn)
    assert len(traces) == 3 and np.allclose(traces[0]['data'], data * 0.001, atol=1e-6)

    # pod EEPROM: the module's own checks, plus the two Python copies of the CRC agreeing
    assert pod.crc16(b'123456789') == crc16(b'123456789') == 0x29B1
    pod.selftest()
    hdr = pod.pack_header('70:B3:D5:12:34:56', model=2, f_min_khz=250000, f_max_khz=1200000,
                          phase_center_mm=-41, separation_mm=180, time_zero_ps=812, pol_a=0, pol_b=1,
                          name='POD-700')
    assert pod.parse_info(hdr[4:44])['name'] == 'POD-700'   # POD_INFO is the header without magic/crc
    cal = pod.cal_from_json({'date': '2026-09-19', 'time_zero_ps': 812, 'phase_centre_mm': -41.3,
                             'points': [[250 + 50 * i, -0.25 * i, 7.5 * i] for i in range(20)]})
    # replay a full programming run against a stand-in for pod_write(): same page rule, same 0x80 limit
    ee = bytearray(b'\xff' * pod.EE_SIZE)
    for off, blob in ((0, hdr), (pod.CAL_OFF, cal)):
        for o, d in pod.chunks(off, blob):
            assert len(d) <= pod.EE_PAGE and o // pod.EE_PAGE == (o + len(d) - 1) // pod.EE_PAGE
            assert o + len(d) <= pod.EE_SIZE            # pod_write() refuses off+len > 0x80
            ee[o:o + len(d)] = d
    assert bytes(ee) == pod.pack_image(hdr, cal)
    back = pod.parse_cal(ee, pod.CAL_OFF)
    assert pod.parse_header(ee)['crc_ok'] and back['crc_ok'] and back['n_pts'] == 20
    assert back['points'][-1][0] == 1200000 and abs(back['points'][-1][2] - 142.5) < 0.01
    try:
        pod.cal_from_json({'points': [[250 + 50 * i, 0, 0] for i in range(21)]})
        raise AssertionError('a 21-point record should not fit the 82-byte budget')
    except ValueError:
        pass
    # ... and the same run through the emulator's POD_WRITE, which mirrors pod.c's own checks
    import gpr_sim
    dev = gpr_sim.Device()
    dev.ee = bytearray(b'\xff' * pod.EE_SIZE)
    assert 'unprogrammed' in str(list(frames(dev.pod_info()))[0][2])
    for off, blob in ((0, hdr), (pod.CAL_OFF, cal)):
        for o, d in pod.chunks(off, blob):
            assert dev.pod_write(bytes([o]) + d), f'device refused 0x{o:02X}'
    assert bytes(dev.ee) == pod.pack_image(hdr, cal)
    assert not dev.pod_write(bytes([0x7F, 1, 2])) and not dev.pod_write(b'\x00')   # past 0x80, and empty
    assert pod.parse_info(list(frames(dev.pod_info()))[0][2])['name'] == 'POD-700'
    print('selftest OK (codec, CRC, log parsing, pod EEPROM)')


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__)
    elif a[0] == 'info':
        cmd_info(a[1])
    elif a[0] == 'export':
        cmd_export(a[1], a[2])
    elif a[0] == 'segy':
        cmd_segy(a[1], a[2])
    elif a[0] == 'live':
        cmd_live(a[1] if len(a) > 1 else POD_URL)
    elif a[0] == 'status':
        cmd_status(a[1:])
    elif a[0] == 'pod':
        cmd_pod(a[1:])
    elif a[0] == 'selftest':
        selftest()
