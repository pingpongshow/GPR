#!/usr/bin/env python3
"""Antenna-pod EEPROM image: identity header + calibration record (24AA025E48).

A pod carries a 24AA025E48 on the accessory I2C bus (0x50): 128 bytes of user array at 0x00..0x7F plus
a factory EUI-48 at 0xFA..0xFF that cannot be written.  firmware/stm32/app/pod.c reads the header at
0x00, refuses any write reaching 0x80, writes in 16-byte pages and re-probes afterwards.  This module
only builds and parses the bytes; gpr_tool.py moves them over the radio link.

Header, 0x00..0x2D (46 bytes) -- byte-for-byte pod_header_t, which is what pod.c verifies:

  off   type      field
  0x00  u32       magic "PPD1" = 0x31445050
  0x04  u8[6]     eui48            informational: pod.c re-reads 0xFA..0xFF over it after the CRC
                                   check, but the CRC still covers whatever is stored here
  0x0A  u16       model
  0x0C  u32       f_min_khz
  0x10  u32       f_max_khz
  0x14  i16       phase_center_mm
  0x16  u16       separation_mm    Tx-Rx feed spacing
  0x18  i16       time_zero_ps     the value the firmware actually uses
  0x1A  u8        pol_a            0 = along track, 1 = cross track
  0x1B  u8        pol_b
  0x1C  char[16]  name             NUL padded
  0x2C  u16       crc16            CRC-16/CCITT-FALSE, init 0xFFFF, over 0x00..0x2B (44 bytes)

Calibration record, 0x2E..0x7F (82 bytes available, 20 + 3*n used, n <= 20):

  off   type      field
  0x2E  u16       magic "PC" = 0x4350
  0x30  u8        version = 1
  0x31  u8        n_pts            frequency-response points, 0..20
  0x32  u16       cal_date         days since 2000-01-01 (u16 lasts to 2179)
  0x34  i16       time_zero_ps     as measured on the bench, with the date and CRC below as provenance
  0x36  i16       phase_centre_dmm measured phase-centre offset, 0.1 mm (+-3276.7 mm)
  0x38  u32       f_start_khz      first response point
  0x3C  u32       f_step_khz       uniform grid, 250..1200 MHz in ~50 MHz steps is the intent
  0x40  n * 3     per point: i8 mag_q (0.25 dB), i16 phase_cdeg (0.01 deg)
  ..    u16       crc16            CRC-16/CCITT-FALSE, init 0xFFFF, over the record up to itself

A full 20-point record ends at 0x7D, leaving 0x7E..0x7F spare for a later version to claim.

Why this shape: the header's time_zero_ps is a single number the firmware consumes, so the record keeps
the measured one separately with a date -- re-calibrating a pod must not silently rewrite identity.
The response is stored on a uniform grid rather than as (f, mag, phase) triples because the grid costs
8 bytes once instead of 4 per point, which is what buys 20 points inside 82 bytes.  Magnitude in 0.25 dB
steps (+-31.75 dB) is finer than the amplitude accuracy of any field measurement and still covers
band-edge roll-off; phase needs the resolution instead, so it keeps 16 bits (0.01 deg = 0.03 ps at
1 GHz, below the 1 ps quantisation of time_zero_ps).  Values are the pod's measured deviation from a
flat, zero-phase reference: the host corrects a spectrum by subtracting mag_db and phase_deg.

Stdlib only -- bench scripts import this without NumPy.  crc16() is a third copy of the routine in
gpr_protocol.h / gpr_tool.py; gpr_tool's selftest pins the two Python copies against each other.
"""
import datetime
import struct

EE_SIZE = 0x80                   # user array; pod.c refuses off+len > 0x80
EE_PAGE = 16                     # 24AA025E48 page, writes must not cross a page boundary
POD_MAGIC = 0x31445050           # "PPD1"
HDR = struct.Struct('<I6sHIIhHhBB16s')   # 44 bytes, magic + gpr_pod_info_t
HDR_SIZE = HDR.size + 2                  # + crc16 = 46 = sizeof(pod_header_t)

CAL_OFF = HDR_SIZE               # 0x2E
CAL_ROOM = EE_SIZE - CAL_OFF     # 82
CAL_MAGIC = 0x4350               # "PC"
CAL_VERSION = 1
CAL_HDR = struct.Struct('<HBBHhhII')     # 18 bytes
CAL_PT = struct.Struct('<bh')            # 3 bytes
CAL_MAX_PTS = min((CAL_ROOM - CAL_HDR.size - 2) // CAL_PT.size, 20)   # 21 fit; 20 is the useful grid
CAL_EPOCH = datetime.date(2000, 1, 1)
MAG_LSB_DB = 0.25
POL = {0: 'along-track', 1: 'cross-track'}
INFO_FIELDS = ('eui48', 'model', 'f_min_khz', 'f_max_khz', 'phase_center_mm', 'separation_mm',
               'time_zero_ps', 'pol_a', 'pol_b', 'name')


def crc16(data, crc=0xFFFF):
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def parse_eui(s):
    """'AA:BB:CC:DD:EE:FF' (any or no separator) -> 6 bytes. Zeros are legal: pod.c overwrites them."""
    h = ''.join(c for c in str(s) if c not in ':-. ')
    if len(h) != 12:
        raise ValueError(f'EUI-48 must be 12 hex digits, got {s!r}')
    return bytes.fromhex(h)


def pack_header(eui48=b'\0' * 6, model=0, f_min_khz=0, f_max_khz=0, phase_center_mm=0, separation_mm=0,
                time_zero_ps=0, pol_a=0, pol_b=0, name=''):
    """46 bytes for 0x00. name is truncated to 15 characters so it stays a C string in char[16]."""
    if isinstance(eui48, str):
        eui48 = parse_eui(eui48)
    if len(eui48) != 6:
        raise ValueError('eui48 must be 6 bytes')
    if f_max_khz and f_min_khz > f_max_khz:
        raise ValueError('f_min_khz > f_max_khz')
    body = HDR.pack(POD_MAGIC, eui48, model, f_min_khz, f_max_khz, phase_center_mm, separation_mm,
                    time_zero_ps, pol_a, pol_b, name.encode()[:15])
    return body + struct.pack('<H', crc16(body))


def parse_header(blob):
    """Decode 0x00..0x2D. Returns a dict; crc_ok/magic_ok mirror exactly what pod_probe() checks."""
    if len(blob) < HDR_SIZE:
        raise ValueError(f'need {HDR_SIZE} bytes of header, got {len(blob)}')
    v = HDR.unpack_from(blob)
    stored = struct.unpack_from('<H', blob, HDR.size)[0]
    keys = ('magic', 'eui48', 'model', 'f_min_khz', 'f_max_khz', 'phase_center_mm', 'separation_mm',
            'time_zero_ps', 'pol_a', 'pol_b', 'name')
    d = dict(zip(keys, v))
    d['name'] = d['name'].split(b'\0')[0].decode(errors='replace')
    d['eui48'] = ':'.join(f'{b:02X}' for b in d['eui48'])
    d['magic_ok'] = d['magic'] == POD_MAGIC
    d['crc'] = stored
    d['crc_ok'] = crc16(blob[:HDR.size]) == stored
    return d


def repack(h):
    """Rebuild a 46-byte header from a parsed one, e.g. after editing a field read back from a pod."""
    return pack_header(**{k: h[k] for k in INFO_FIELDS})


def pack_info(h):
    """The 40-byte gpr_pod_info_t slice of a header dict, i.e. what GPR_MSG_POD_INFO carries."""
    return repack(h)[4:44]


def info_to_header(payload):
    """Wrap a 40-byte GPR_MSG_POD_INFO payload back into the 46-byte header it was read from."""
    if len(payload) < 40:
        raise ValueError(f'POD_INFO is 40 bytes, got {len(payload)}')
    body = struct.pack('<I', POD_MAGIC) + bytes(payload[:40])
    return body + struct.pack('<H', crc16(body))


def parse_info(payload):
    """Decode a 40-byte GPR_MSG_POD_INFO payload: the same fields, minus the magic and CRC."""
    return parse_header(info_to_header(payload))


def pack_cal(time_zero_ps=0, phase_centre_mm=0.0, f_start_khz=0, f_step_khz=0, points=(), date=None,
             version=CAL_VERSION):
    """Calibration record for 0x2E. points = [(mag_db, phase_deg), ...] on the f_start/f_step grid.

    Raises ValueError rather than truncating: a record that does not fit is a calibration error, not
    something to silently shorten.
    """
    pts = list(points)
    if len(pts) > CAL_MAX_PTS:
        raise ValueError(f'{len(pts)} response points, at most {CAL_MAX_PTS} fit in {CAL_ROOM} bytes')
    if pts and f_step_khz <= 0:
        raise ValueError('f_step_khz must be positive when response points are present')
    if not -32768 <= time_zero_ps <= 32767:
        raise ValueError('time_zero_ps out of i16 range')
    dmm = int(round(phase_centre_mm * 10))
    if not -32768 <= dmm <= 32767:
        raise ValueError('phase_centre_mm out of range (+-3276.7 mm)')
    d = date or datetime.date.today()
    if isinstance(d, str):
        d = datetime.date.fromisoformat(d)
    days = (d - CAL_EPOCH).days
    if not 0 <= days <= 0xFFFF:
        raise ValueError(f'calibration date {d} outside 2000-01-01..2179-06-06')
    body = CAL_HDR.pack(CAL_MAGIC, version, len(pts), days, time_zero_ps, dmm, f_start_khz, f_step_khz)
    for mag_db, phase_deg in pts:
        q = int(round(mag_db / MAG_LSB_DB))
        if not -128 <= q <= 127:
            raise ValueError(f'magnitude {mag_db} dB outside +-31.75 dB')
        ph = (float(phase_deg) + 180.0) % 360.0 - 180.0        # wrap; +-180 deg always fits i16 cdeg
        body += CAL_PT.pack(q, int(round(ph * 100)))
    body += struct.pack('<H', crc16(body))
    if len(body) > CAL_ROOM:                                   # belt and braces against a future edit
        raise ValueError(f'calibration record is {len(body)} bytes, budget is {CAL_ROOM}')
    return body


def parse_cal(blob, offset=0):
    """Decode a calibration record. Returns None for an erased/absent record, else a dict with crc_ok."""
    b = blob[offset:]
    if len(b) < CAL_HDR.size + 2 or b[:2] in (b'\xff\xff', b'\x00\x00'):
        return None
    magic, version, n, days, tz, dmm, f0, df = CAL_HDR.unpack_from(b)
    if magic != CAL_MAGIC:
        return None
    if n > CAL_MAX_PTS:                                        # a corrupt count must not run off the end
        return dict(magic=magic, version=version, n_pts=n, crc_ok=False, error=f'n_pts {n} > {CAL_MAX_PTS}')
    end = CAL_HDR.size + n * CAL_PT.size
    if len(b) < end + 2:
        return dict(magic=magic, version=version, n_pts=n, crc_ok=False, error='record truncated')
    pts = []
    for i in range(n):
        q, ph = CAL_PT.unpack_from(b, CAL_HDR.size + i * CAL_PT.size)
        pts.append((f0 + i * df, q * MAG_LSB_DB, ph / 100.0))
    stored = struct.unpack_from('<H', b, end)[0]
    return dict(magic=magic, version=version, n_pts=n, date=CAL_EPOCH + datetime.timedelta(days=days),
                time_zero_ps=tz, phase_centre_mm=dmm / 10.0, f_start_khz=f0, f_step_khz=df, points=pts,
                size=end + 2, crc=stored, crc_ok=crc16(b[:end]) == stored)


def cal_from_json(obj):
    """Build a record from the JSON form documented in gpr_tool.py's 'pod cal'.

    points: [[f_mhz, mag_db, phase_deg], ...] on a uniform grid (the grid is derived and checked here
    so the operator never has to restate f_start/f_step).
    """
    pts = obj.get('points') or []
    f = [int(round(float(p[0]) * 1000)) for p in pts]
    if len(f) > 1:
        step = f[1] - f[0]
        bad = [i for i in range(len(f)) if f[i] != f[0] + i * step]
        if bad:
            raise ValueError(f'response points must be on a uniform grid; point {bad[0]} is off-grid')
    else:
        step = int(round(float(obj.get('f_step_mhz', 0)) * 1000))
    return pack_cal(time_zero_ps=int(round(float(obj.get('time_zero_ps', 0)))),
                    phase_centre_mm=float(obj.get('phase_centre_mm', obj.get('phase_center_mm', 0.0))),
                    f_start_khz=f[0] if f else 0, f_step_khz=step,
                    points=[(float(p[1]), float(p[2])) for p in pts], date=obj.get('date'),
                    version=int(obj.get('version', CAL_VERSION)))


def pack_image(header=b'', cal=b'', fill=0xFF):
    """Assemble the 128-byte user array for a bench programmer or a dry run."""
    img = bytearray([fill]) * EE_SIZE
    img[0:len(header)] = header
    if cal:
        if CAL_OFF + len(cal) > EE_SIZE:
            raise ValueError('calibration record overruns the user array')
        img[CAL_OFF:CAL_OFF + len(cal)] = cal
    return bytes(img)


def chunks(offset, data, page=EE_PAGE):
    """Split a write into POD_WRITE payloads that never cross a page boundary.

    pod_write() already walks pages itself, but it re-probes the pod after every command, so one
    payload per page keeps each command a single 6 ms write cycle and makes a partial failure obvious
    from the offset that stopped.
    """
    if offset < 0 or offset + len(data) > EE_SIZE:
        raise ValueError(f'write 0x{offset:02X}+{len(data)} leaves the user array (0x00..0x{EE_SIZE - 1:02X})')
    out, i = [], 0
    while i < len(data):
        n = min(page - ((offset + i) % page), len(data) - i)
        out.append((offset + i, data[i:i + n]))
        i += n
    return out


def format_info(payload):
    """Pretty-print a GPR_MSG_POD_INFO payload.

    No magic or CRC line: those bytes never leave the pod. The device has already checked them and
    reports the name 'unprogrammed' when they did not hold.
    """
    return '\n'.join(_fields(parse_info(payload)))


def _fields(h):
    return [f'eui48   {h["eui48"]}',
            f'name    {h["name"]!r}  model {h["model"]}',
            f'band    {h["f_min_khz"] / 1000:.1f} - {h["f_max_khz"] / 1000:.1f} MHz',
            f'geom    phase centre {h["phase_center_mm"]} mm, Tx-Rx {h["separation_mm"]} mm, '
            f'time zero {h["time_zero_ps"]} ps',
            f'pol     A {POL.get(h["pol_a"], h["pol_a"])}, B {POL.get(h["pol_b"], h["pol_b"])}']


def format_image(blob):
    """Pretty-print a raw user array (or just a header) for 'pod read --blob'."""
    h = parse_header(blob)
    L = [f'magic   {h["magic"]:#010x} {"ok" if h["magic_ok"] else "BAD (not PPD1)"}',
         f'crc     {h["crc"]:#06x} {"ok" if h["crc_ok"] else "BAD - the pod reads as unprogrammed"}'] + _fields(h)
    if len(blob) <= CAL_OFF:                     # a bare header, e.g. rebuilt from POD_INFO
        return '\n'.join(L)
    c = parse_cal(blob, CAL_OFF)
    if c is None:
        L.append('cal     none (0x2E..0x7F erased)')
    elif not c['crc_ok']:
        L.append(f'cal     v{c["version"]} CRC BAD{" - " + c["error"] if c.get("error") else ""}')
    else:
        L.append(f'cal     v{c["version"]} {c["date"]}, {c["size"]}/{CAL_ROOM} bytes, '
                 f'time zero {c["time_zero_ps"]} ps, phase centre {c["phase_centre_mm"]:+.1f} mm')
        for f_khz, mag, ph in c['points']:
            L.append(f'        {f_khz / 1000:7.1f} MHz  {mag:+6.2f} dB  {ph:+8.2f} deg')
    return '\n'.join(L)


def selftest():
    # CRC-16/CCITT-FALSE known vector, the check value every implementation of this polynomial shares
    assert crc16(b'123456789') == 0x29B1, hex(crc16(b'123456789'))
    assert HDR.size == 44 and HDR_SIZE == 46 and CAL_OFF == 0x2E and CAL_ROOM == 82

    h = pack_header('70:B3:D5:12:34:56', model=2, f_min_khz=250000, f_max_khz=1200000, phase_center_mm=-41,
                    separation_mm=180, time_zero_ps=812, pol_a=0, pol_b=1, name='POD-700')
    # golden bytes: the same fields packed by a host build of pod_header_t + gpr_crc16() from
    # gpr_protocol.h, so this pins layout, endianness and CRC span against the firmware, not just
    # against ourselves
    assert h.hex() == ('5050443170b3d5123456020090d00300804f1200d7ffb4002c030001'
                       '504f442d373030000000000000000000ab36'), h.hex()
    assert len(h) == HDR_SIZE
    d = parse_header(h)
    assert d['crc_ok'] and d['magic_ok'] and d['name'] == 'POD-700' and d['eui48'] == '70:B3:D5:12:34:56'
    assert d['time_zero_ps'] == 812 and d['phase_center_mm'] == -41
    # the CRC must cover magic..name, i.e. sizeof(pod_header_t) - 2, exactly as pod.c does
    assert struct.unpack_from('<H', h, 44)[0] == crc16(h[:44])
    assert not parse_header(h[:20] + bytes([h[20] ^ 0x01]) + h[21:])['crc_ok']
    # a 16-char name would lose its terminator in char[16]
    assert parse_header(pack_header(name='0123456789ABCDEF'))['name'] == '0123456789ABCDE'

    pts = [(-0.25 * (i % 5), 12.5 * i - 90) for i in range(CAL_MAX_PTS)]
    c = pack_cal(time_zero_ps=812, phase_centre_mm=-41.3, f_start_khz=250000, f_step_khz=50000,
                 points=pts, date='2026-09-19')
    assert len(c) == 20 + 3 * CAL_MAX_PTS == 80 and len(c) <= CAL_ROOM
    p = parse_cal(c)
    assert p['crc_ok'] and p['n_pts'] == CAL_MAX_PTS and p['time_zero_ps'] == 812
    assert abs(p['phase_centre_mm'] + 41.3) < 0.05 and str(p['date']) == '2026-09-19'
    assert p['points'][0][0] == 250000 and p['points'][-1][0] == 250000 + 50000 * (CAL_MAX_PTS - 1)
    for (mag, ph), (_, gm, gp) in zip(pts, p['points']):
        assert abs(gm - mag) <= MAG_LSB_DB / 2 + 1e-9
        assert abs(((gp - ph + 180) % 360) - 180) <= 0.006
    assert parse_cal(b'\xff' * CAL_ROOM) is None and parse_cal(bytes(CAL_ROOM)) is None
    assert not parse_cal(c[:18] + bytes([c[18] ^ 0x02]) + c[19:])['crc_ok']
    assert parse_cal(bytes([0x50, 0x43, 1, 99]) + bytes(CAL_ROOM - 4))['crc_ok'] is False   # bogus n_pts
    assert parse_cal(c[:-1])['crc_ok'] is False                                              # truncated
    for bad in (dict(points=[(0, 0)] * (CAL_MAX_PTS + 1)),                       # over budget
                dict(points=[(40.0, 0)]),                                        # magnitude out of range
                dict(time_zero_ps=40000), dict(phase_centre_mm=4000.0),
                dict(points=[(0, 0)], f_step_khz=0), dict(date='1999-12-31')):
        try:
            pack_cal(**dict(dict(f_start_khz=250000, f_step_khz=50000), **bad))
            raise AssertionError(f'pack_cal accepted {bad}')
        except ValueError:
            pass
    try:
        cal_from_json(dict(points=[[250, 0, 0], [300, 0, 0], [420, 0, 0]]))
        raise AssertionError('cal_from_json accepted a non-uniform grid')
    except ValueError:
        pass

    img = pack_image(h, c)
    assert len(img) == EE_SIZE and img[CAL_OFF:CAL_OFF + len(c)] == c and img[EE_SIZE - 1] == 0xFF
    assert parse_header(img)['crc_ok'] and parse_cal(img, CAL_OFF)['crc_ok']
    assert 'POD-700' in format_image(img) and '1200.0 MHz' in format_image(img)

    # chunking: page aligned, order preserving, never across a 16-byte boundary, never past 0x80
    for off, data in ((0, h), (CAL_OFF, c), (0x7F, b'\x01'), (0, bytes(EE_SIZE))):
        ch = chunks(off, data)
        assert b''.join(x[1] for x in ch) == data and ch[0][0] == off
        assert all(a[0] + len(a[1]) == b[0] for a, b in zip(ch, ch[1:]))
        assert all(o // EE_PAGE == (o + len(x) - 1) // EE_PAGE and len(x) <= EE_PAGE for o, x in ch)
    assert [o for o, _ in chunks(CAL_OFF, c)] == [0x2E, 0x30, 0x40, 0x50, 0x60, 0x70]
    assert [len(x) for _, x in chunks(CAL_OFF, c)] == [2, 16, 16, 16, 16, 14]
    for bad in ((0x7F, b'\x01\x02'), (EE_SIZE, b'\x01'), (-1, b'\x01'), (0x00, bytes(EE_SIZE + 1))):
        try:
            chunks(*bad)
            raise AssertionError(f'chunks accepted {bad}')
        except ValueError:
            pass
    print(f'pod_eeprom selftest OK (header {HDR_SIZE} B, cal {len(c)}/{CAL_ROOM} B, {CAL_MAX_PTS} points)')


if __name__ == '__main__':
    import sys

    if len(sys.argv) > 1:
        print(format_image(open(sys.argv[1], 'rb').read()))
    else:
        selftest()
