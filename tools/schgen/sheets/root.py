"""Root sheet: hierarchical block diagram with every sheet pin wired.

Layout: RF sheets in the left column, MCU in the centre, digital/power sheets on the right.
MCU-side pins are aligned with their partner pins so most connections are straight wires;
multi-drop nets (SPI/I2C buses) get a vertical trunk in the channel; sheet-to-sheet nets that
bypass the MCU run in outer channels.
"""
from kisch import P

LEFT = ['synth', 'rf_tx', 'rf_rx', 'if_adc', 'expansion']
RIGHT = ['panel', 'gnss_imu', 'io_ui', 'power', 'charger']
PITCH = 2.54
BW = 60.96          # block width


def build(pr, ctxs):
    root = pr.root
    root.paper = 'A2'
    names = {n: c.s for n, c in ctxs.items()}
    if not all(n in names for n in LEFT + RIGHT + ['mcu']):
        # partial build (testing): simple column of blocks
        x = 30.48
        for n, s in names.items():
            labels = sorted(s.hlabels)
            pins = [(l, 'L', PITCH * (k + 1), s.hlabels[l]) for k, l in enumerate(labels)]
            pr.block(s, (x, 30.48), (40.64, max(20.32, (len(labels) + 1) * PITCH)), pins)
            x += 76.2
        return
    nets = {}
    for n, s in names.items():
        for h in s.hlabels:
            nets.setdefault(h, set()).add(n)

    def shape(sheet, net):
        return names[sheet].hlabels[net]

    # ------------------------------------------------------------ side columns
    geo = {}   # sheet -> dict(net -> point)
    blocks_pins = {}

    def column(sheets, x, y0, toward_mcu_side):
        y = y0
        for n in sheets:
            s = names[n]
            to_mcu = sorted([h for h in s.hlabels if 'mcu' in nets[h]])
            other = sorted([h for h in s.hlabels if 'mcu' not in nets[h]])
            rows = max(len(to_mcu), len(other))
            h = (rows + 3) * PITCH
            pins = []
            for k, net in enumerate(to_mcu):
                pins.append((net, toward_mcu_side, PITCH * (k + 2), shape(n, net)))
            away = 'L' if toward_mcu_side == 'R' else 'R'
            for k, net in enumerate(other):
                pins.append((net, away, PITCH * (k + 2), shape(n, net)))
            blocks_pins[n] = ((x, y), (BW, h), pins)
            y += h + 22.86
        return y

    xl, xm, xr = 76.2, 266.7, 457.2
    endl = column(LEFT, xl, 45.72, 'R')
    endr = column(RIGHT, xr, 30.48, 'L')
    # absolute pin points of side blocks
    for n, ((x, y), (w, h), pins) in blocks_pins.items():
        geo[n] = {}
        for net, side, off, sh in pins:
            geo[n][net] = P(x, y + off) if side == 'L' else P(x + w, y + off)

    # ------------------------------------------------------------ MCU block pins aligned to partners
    mcu = names['mcu']
    mpins = {}
    for net in mcu.hlabels:
        partners = sorted(nets[net] - {'mcu'})
        if not partners:
            continue
        nl = sum(p in LEFT for p in partners)
        side = 'L' if nl > len(partners) - nl else 'R'
        ys = [geo[p][net][1] for p in partners if (p in LEFT) == (side == 'L')]
        mpins[net] = (side, min(ys))
    ytop = min(y for _, y in mpins.values()) - 2 * PITCH
    ybot = max(y for _, y in mpins.values()) + 2 * PITCH
    pins = [(net, side, round(y - ytop, 4), shape('mcu', net)) for net, (side, y) in mpins.items()]
    for n, ((x, y), size, p) in blocks_pins.items():
        pr.block(names[n], (x, y), size, p)
    pr.block(mcu, (xm, ytop), (BW, ybot - ytop), pins)
    mgeo = {net: P(xm, y) if side == 'L' else P(xm + BW, y) for net, (side, y) in mpins.items()}

    s = root
    # ------------------------------------------------------------ MCU <-> side wiring
    track = {'L': xl + BW + 12.7, 'R': xr - 12.7}
    nbypass = 0
    for net, mp in mgeo.items():
        side = mpins[net][0]
        partners = sorted(nets[net] - {'mcu'})
        same = [p for p in partners if (p in LEFT) == (side == 'L')]
        pts = [geo[p][net] for p in same]
        straight = [p for p in pts if abs(p[1] - mp[1]) < 1e-6]
        others = [p for p in pts if abs(p[1] - mp[1]) >= 1e-6]
        for p in straight:
            s.wire(mp, p)
        if others:
            tx = track[side]
            track[side] += 5.08 if side == 'L' else -5.08
            ys = [mp[1]] + [p[1] for p in others]
            s.wire((tx, min(ys)), (tx, max(ys)))
            s.junction((tx, mp[1]))
            for p in others:
                s.wire(p, (tx, p[1]))
                if min(ys) < p[1] < max(ys):
                    s.junction((tx, p[1]))
        # partners in the opposite column: run over the top of the MCU block on a private lane. The lanes sit
        # on odd 1.27 mm offsets so they can never land on a track (tracks are on the 2.54 mm grid).
        for p in partners:
            if p in same:
                continue
            q = geo[p][net]
            k = nbypass
            nbypass += 1
            yo = ytop - 5.08 - 2.54 * k
            xs = mp[0] + (1.27 + 2.54 * k) * (1 if side == 'R' else -1)
            xo = (xm - 1.27 - 2.54 * k) if side == 'R' else (xm + BW + 1.27 + 2.54 * k)
            # the MCU pin's same-side wire already passes (xs, y): tee off it
            s.wire((xs, mp[1]), (xs, yo), (xo, yo), (xo, q[1]), q)
            s.junction((xs, mp[1]))
    # ------------------------------------------------------------ side <-> side (outer channels)
    outer = {'L': xl - 10.16, 'R': xr + BW + 10.16}
    done = set()
    for net, owners in sorted(nets.items()):
        if 'mcu' in owners or net in done:
            continue
        done.add(net)
        col = 'L' if next(iter(owners)) in LEFT else 'R'
        pts = [geo[o][net] for o in sorted(owners)]
        tx = outer[col]
        outer[col] += -5.08 if col == 'L' else 5.08
        ys = [p[1] for p in pts]
        s.wire((tx, min(ys)), (tx, max(ys)))
        for p in pts:
            s.wire(p, (tx, p[1]))
            if min(ys) < p[1] < max(ys):
                s.junction((tx, p[1]))

    # ------------------------------------------------------------ annotations
    s.text('GPR-1  SFCW GROUND PENETRATING RADAR - MAIN BOARD', (12.7, 17.78), size=3.5, bold=True)
    s.text('Software-defined stepped-frequency CW radar 35 MHz-4.4 GHz (antenna-limited 50 MHz-3 GHz), '
           'VNA-style MEAS/REF receiver, RTK GNSS + IMU, Wi-Fi/BLE app link', (12.7, 24.13), size=1.8)
    notes = ['RF column (left): synthesizers -> TX chain / RX chain -> IF amplifiers -> MCU ADC',
             'Digital column (right): ESP32-S3 wireless, ZED-F9P RTK + IMU, user I/O & storage, power, charger',
             'Expansion (left, bottom): array bus, sync/PPS, external reference clock, memory add-on',
             'Power rails are global power symbols: VIN_USB, VIN_DC, VBUS, VSYS, VBAT, +3V3, +3V8_RF, +3V3_PLLT, '
             '+3V3_PLLL, +3V3_RF, +3V3_CLK, +3V3A, +3V3_GNSS, +3V3_AON, +5V_AUX, +5V_ENC, +3V3_ACC, '
             'VSYS_EXP, +3V3_EXP',
             'Reference designators: sheet N uses N01..N99 (power 1xx, MCU 2xx, synth 3xx, TX 4xx, RX 5xx, '
             'IF 6xx, wireless 7xx, GNSS/IMU 8xx, I/O 9xx, charger 10xx, expansion 11xx)']
    for i, t in enumerate(notes):
        s.text(t, (12.7, 380.0 + i * 5.08), size=1.8)
