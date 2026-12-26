#!/usr/bin/env python3
"""Generate the KiCad PCB for the pod ID board.

Every pod carries one of these: a 24AA025E48 EEPROM holding the pod's identity and calibration
(see docs/03_calibration.md) and a factory EUI-48 that gives the pod a unique serial number nobody
has to allocate. It hangs off the radar's ACC/POD port (JST GH 5-way: 3V3, SDA, SCL, INT, GND).

INT is the hot-plug detect. The main board pulls it up through 10k to the always-on 3V3 rail and
takes a falling edge as "something was just connected"; this board ties it to ground through 1k, so
plugging a pod in makes the radar re-probe the EEPROM (firmware/stm32/app/pod.c).

    python3 gen_idboard.py            # writes ../kicad/idboard/idboard.kicad_pcb
"""
from __future__ import annotations

import os

import kipcb
from kipcb import Board, pad_positions

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kicad', 'idboard')

W, H = 40.0, 24.0
EE = ('Package_SO', 'SOIC-8_3.9x4.9mm_P1.27mm')
JST = ('Connector_JST', 'JST_GH_SM05B-GHS-TB_1x05-1MP_P1.25mm_Horizontal')

# ACC/POD port pinout, from tools/schgen/sheets/io_ui.py (must match the main board)
J_NETS = {'1': '+3V3_ACC', '2': 'ACC_SDA', '3': 'ACC_SCL', '4': 'ACC_INT', '5': 'GND'}
# 24AA025E48-I/SN: 1-3 A0..A2, 4 VSS, 5 SDA, 6 SCL, 7 NC (no write protect), 8 VCC
U_NETS = {'1': 'GND', '2': 'GND', '3': 'GND', '4': 'GND',
          '5': 'ACC_SDA', '6': 'ACC_SCL', '8': '+3V3_ACC'}


def build():
    b = Board(title='GPR1 pod ID board', thickness=1.6)
    b.rect_outline(0, 0, W, H)

    # Placement follows the SOIC pinout: A0..A2 and VSS are all on U1's left and drop straight into
    # the plane, so every signal fans out on the right, towards the connector.
    j_at, u_at, c_at, r_at = (26.0, 4.0), (12.0, 12.0), (22.0, 13.0), (27.25, 12.0)
    b.footprint(*JST, 'J1', 'SM05B-GHS-TB', j_at, nets=dict(J_NETS, MP='GND'),
                ref_layer='F.Fab')
    b.footprint(*EE, 'U1', '24AA025E48-I/SN', u_at, nets=U_NETS)
    b.footprint('Capacitor_SMD', 'C_0603_1608Metric', 'C1', '100n', c_at, rot=270,
                nets={'1': '+3V3_ACC', '2': 'GND'})
    b.footprint('Resistor_SMD', 'R_0805_2012Metric', 'R1', '1k', r_at, rot=270,
                nets={'1': 'ACC_INT', '2': 'GND'})
    for i, p in enumerate(((4.0, 4.0), (36.0, 20.0)), start=1):
        b.hole(p, ref=f'H{i}')

    jp = pad_positions(*JST, at=j_at)
    up = pad_positions(*EE, at=u_at)
    cp = pad_positions('Capacitor_SMD', 'C_0603_1608Metric', at=c_at, rot=270)
    rp = pad_positions('Resistor_SMD', 'R_0805_2012Metric', at=r_at, rot=270)

    gnd, n3, nd, nc, ni = (b.net(x) for x in
                           ('GND', '+3V3_ACC', 'ACC_SDA', 'ACC_SCL', 'ACC_INT'))
    b.zone([(0.5, 0.5), (W - 0.5, 0.5), (W - 0.5, H - 0.5), (0.5, H - 0.5)],
           net='GND', layer='B.Cu')

    # SDA and SCL sit side by side at the connector but the other way round at the chip, so one of
    # them has to cross the other. They both dive to the back layer and take routes that nest: SDA
    # goes round the outside, SCL cuts straight down. The ground zone clears around them by itself.
    for pin, pad, way in (('2', '5', [(24.75, 4.5), (32.0, 4.5), (32.0, 17.0), (16.5, 17.0)]),
                          ('3', '6', [(26.0, 6.0), (26.0, 12.635), (19.5, 12.635)])):
        net = nd if pin == '2' else nc
        b.track(jp[pin], way[0], width=0.3, net=net)            # front: down off the connector
        b.via(way[0], net=net)
        for a, c in zip(way, way[1:]):
            b.track(a, c, layer='B.Cu', width=0.3, net=net)
        b.via(way[-1], net=net)
        if way[-1][1] != up[pad][1]:                            # front again, up into the pin
            b.track(way[-1], (way[-1][0], up[pad][1]), width=0.3, net=net)
        b.track((way[-1][0], up[pad][1]), up[pad], width=0.3, net=net)

    # 3V3 stays on the front all the way: down the right-hand side, branching to pin 8 and to C1
    b.track(jp['1'], (jp['1'][0], cp['1'][1]), width=0.4, net=n3)
    b.track((jp['1'][0], up['8'][1]), up['8'], width=0.4, net=n3)
    b.track((jp['1'][0], cp['1'][1]), cp['1'], width=0.4, net=n3)

    # INT runs down the outside to its pull-down; nothing else is that far right
    b.track(jp['4'], (jp['4'][0], rp['1'][1]), width=0.3, net=ni)

    for p in (up['1'], up['2'], up['3'], up['4'], cp['2'], rp['2']):
        v = (p[0], p[1] + 1.8) if p in (cp['2'], rp['2']) else (p[0] - 1.8, p[1])
        b.track(p, v, width=0.4, net=gnd)
        b.via(v, net=gnd)
    # the connector's ground pin and both metal shell tabs get their own via into the plane, clear
    # of the back-side SDA run
    for p, v in ((jp['5'], (30.2, 2.15)), ((21.65, 5.35), (21.65, 7.8)), ((30.35, 5.35), (30.35, 7.8))):
        b.track(p, v, width=0.5, net=gnd)
        b.via(v, net=gnd)

    b.text('J1', (33.5, 4.5), size=1.4, thickness=0.24)
    b.text('GPR-1 POD ID', (12.0, 19.5), size=2.0, thickness=0.32)
    b.text('POD:', (4.0, 16.4), size=1.4, thickness=0.24)
    b.line((7.0, 17.0), (13.5, 17.0), layer='F.SilkS', width=0.2)   # write the pod name here
    b.text('1:3V3 2:SDA 3:SCL 4:INT 5:GND', (20.0, 22.2), size=1.2, thickness=0.2)
    for i, line in enumerate((
            'GPR-1 antenna pod ID / calibration EEPROM',
            'ACC/POD port: 1 +3V3  2 SDA  3 SCL  4 INT  5 GND',
            'U1 holds a factory EUI-48 at 0xFA: the pod serial number',
            'R1 pulls INT low so the radar re-probes on plug-in',
            'program with: tools/gpr_tool.py pod write / pod cal')):
        b.text(line, (W / 2, 4.5 + i * 2.4), layer='F.Fab', size=1.5, thickness=0.22)
    return b


def main():
    b = build()
    path = b.write(os.path.join(OUT, 'idboard.kicad_pcb'))
    print(f'pod ID board {W:g} x {H:g} mm: 24AA025E48 + JST GH 5-way + decoupling + INT pull-down')
    print(f'wrote {os.path.normpath(path)}')


if __name__ == '__main__':
    main()
