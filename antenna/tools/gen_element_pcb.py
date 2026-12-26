#!/usr/bin/env python3
"""Generate the KiCad PCB for one GPR-1 antenna element (resistively loaded bow-tie).

The board is artwork, not a circuit: the two arms are drawn as filled copper polygons split into
panels by 1.2 mm slots, and every slot is bridged by a row of 0805 chip resistors whose values come
straight from pod_design.geometry_table(). The feed network - a TCM2-43X+ 1:2 balun, two series
inductors and an edge-mount SMA - sits in the wedge of empty board between the two flares, on the
antenna's symmetry line where the differential field is smallest.

    python3 gen_element_pcb.py            # writes ../kicad/element/element.kicad_pcb

Two identical boards make one pod (one Tx, one Rx).
"""
from __future__ import annotations

import math
import os

import kipcb
from kipcb import Board
from pod_design import PodSpec, geometry_table, e24

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kicad', 'element')

# --- board frame -------------------------------------------------------------------------------
# Board outline. H is the 155 mm flare plus a 2.6 mm margin, and it is deliberately smaller than
# the 175 mm element pitch: the difference is the channel the cavity septum lives in.
W, H = 280.0, 160.0
AX = H / 2                 # the dipole axis runs along y = AX
CX = W / 2                 # feed centre
SLOT = 1.2                 # width of the copper cut a resistor row bridges
TAB = 1.25                 # half height of the blunt apex tab the feed solders to
BALUN_Y = 48.0             # balun centre on the symmetry line
IND_Y = 64.0               # series inductors
SMA_Y = 12.0               # vertical SMA, pointing back into the cavity's dead air
GND_X0, GND_X1, GND_Y1 = 129.0, 151.0, 52.0     # B.Cu reference patch under the 50 ohm line
MH = [(100.0, 16.0), (180.0, 16.0), (100.0, 144.0), (180.0, 144.0)]


def arm_polygons(spec: PodSpec, sign):
    """Copper panels of one arm. `sign` is +1 for the arm growing in +x, -1 for -x."""
    t = math.tan(math.radians(spec.flare) / 2)
    L = spec.arm_len
    apex = CX + sign * spec.gap / 2
    x = lambda u: apex + sign * u
    hw = lambda u: u * t

    cuts = [r['z_mm'] for r in geometry_table(spec)]
    bounds = [(0.0, cuts[0] - SLOT / 2)]
    for i in range(len(cuts) - 1):
        bounds.append((cuts[i] + SLOT / 2, cuts[i + 1] - SLOT / 2))
    bounds.append((cuts[-1] + SLOT / 2, L))

    polys = []
    for i, (u0, u1) in enumerate(bounds):
        if i == 0:
            u_tab = TAB / t                       # where the flare has grown to the tab half height
            polys.append([(x(0), AX - TAB), (x(u_tab), AX - TAB),
                          (x(u1), AX - hw(u1)), (x(u1), AX + hw(u1)),
                          (x(u_tab), AX + TAB), (x(0), AX + TAB)])
        else:
            polys.append([(x(u0), AX - hw(u0)), (x(u1), AX - hw(u1)),
                          (x(u1), AX + hw(u1)), (x(u0), AX + hw(u0))])
    return polys, cuts, apex


def build(spec: PodSpec):
    b = Board(title='GPR1 antenna element', thickness=1.6)
    b.rect_outline(0, 0, W, H)

    ref = 1
    for sign, tag in ((-1, 'A'), (+1, 'B')):
        polys, cuts, apex = arm_polygons(spec, sign)
        # every panel is its own net, bridged to the next one only through its resistor row, so the
        # board carries real connectivity and DRC can see an accidental short across a slot
        nets = [f'ANT_{tag}' if i == 0 else f'{tag}{i}' for i in range(len(polys))]
        for p, net in zip(polys, nets):
            b.zone(p, net=net, layer='F.Cu')
        for ci, (row, z) in enumerate(zip(geometry_table(spec), cuts), start=1):
            rx = apex + sign * z
            n_res, pitch = row['n_res'], row['pitch_mm']
            val = e24(row['r_each'])
            inner, outer = nets[ci - 1], nets[ci]     # pad 1 of an 0805 sits at -x
            pads = {'1': outer, '2': inner} if sign < 0 else {'1': inner, '2': outer}
            for j in range(n_res):
                y = AX + (j - (n_res - 1) / 2) * pitch
                b.footprint('Resistor_SMD', 'R_0805_2012Metric_Pad1.20x1.40mm_HandSolder',
                            f'R{ref}', f'{val:g}R', (rx, y), nets=pads, ref_layer='F.Fab')
                ref += 1
            # the only silkscreen that has to survive assembly: which value goes in which row.
            # It lives in the clear margin strip above the flare, where no copper reaches.
            # keep the label on the board at the arm tips; a clamped one drops to a second row
            # so it does not land on top of its neighbour
            # Two rows, alternating by cut number: the outer cuts are close together in x once
            # clamped away from the board edge, so they would otherwise print on top of each other.
            lx = min(max(rx, 34.0), W - 34.0)
            b.text(f'{tag}{ci} {n_res}x{val:g}R', (lx, 3.4 if ci % 2 else 7.4),
                   size=2.2, thickness=0.32)
            b.text(f'{tag}{ci}', (rx, H - 3.2), size=2.2, thickness=0.32)

    feed(b, spec)

    for i, p in enumerate(MH, start=1):
        b.hole(p, ref=f'H{i}')

    # build notes on F.Fab: visible in KiCad and on the fab drawing, off the silkscreen
    for i, line in enumerate((
            'GPR-1 ANTENNA ELEMENT U500  250-1200 MHz on eps_r 9 soil',
            f'arm {spec.arm_len:g} mm, flare {spec.flare:g} deg, '
            f'{spec.r_end:g} ohm Wu-King ladder per arm',
            f'feed {spec.z_feed:g} ohm balanced via TCM2-43X+, '
            f'2 x {spec.feed_l_nh / 2:g} nH series tuning',
            'two identical boards per pod: one Tx, one Rx',
            'J1 IS FITTED FROM THE B.Cu SIDE so its body points into the cavity, away from',
            'the ground. The footprint is drawn on F.Cu because the pads are plated through',
            'and the board is hand-assembled from the copper face - see antenna/docs/02_build.md',
            'no copper pour on B.Cu except the patch under the 50 ohm line')):
        b.text(line, (70.0, 14.0 + i * 4.5), layer='F.Fab', size=2.6, thickness=0.35)
    b.text('GPR-1 U500', (CX, H - 8.0), size=3.2, thickness=0.5)
    return b


def feed(b: Board, spec: PodSpec):
    """Balun, series inductors, SMA and the ground patch that references the 50 ohm line."""
    gnd = b.net('GND')
    rf = b.net('RF_IN')
    pa, pb = b.net('ANT_A'), b.net('ANT_B')

    # B.Cu reference under the microstrip only: a balanced line must not have a plane under it
    b.zone([(GND_X0, 0), (GND_X1, 0), (GND_X1, GND_Y1), (GND_X0, GND_Y1)],
           net='GND', layer='B.Cu')

    # balun: pins 1,2,3 on the top row, 6,5,4 on the bottom (secondary faces the antenna)
    px = {1: CX - 1.27, 2: CX, 3: CX + 1.27, 6: CX - 1.27, 5: CX, 4: CX + 1.27}
    top, bot = BALUN_Y - 1.59, BALUN_Y + 1.59
    b.footprint('gpr_antenna', 'MiniCircuits_DB1627', 'T1', 'TCM2-43X+', (CX, BALUN_Y),
                nets={'1': 'GND', '2': 'GND', '3': 'RF_IN', '4': 'BAL_B', '6': 'BAL_A'},
                ref_layer='F.Fab')

    # balanced legs: balun secondary -> series inductor -> bow-tie apex
    for pin, tag, sign in ((6, 'A', -1), (4, 'B', +1)):
        x = px[pin]
        bal, ant = b.net(f'BAL_{tag}'), b.net(f'ANT_{tag}')
        apex = (CX + sign * spec.gap / 2, AX)
        b.footprint('Inductor_SMD', 'L_0603_1608Metric',
                    f'L{1 if sign < 0 else 2}', f'{spec.feed_l_nh / 2:g}nH', (x, IND_Y), rot=90,
                    nets={'1': f'ANT_{tag}', '2': f'BAL_{tag}'}, ref_layer='F.Fab',
                    strip_silk=True)
        # coplanar strips: 2.0 mm wide on 2.54 mm centres (0.54 mm gap) is about 100 ohm
        # differential on 1.6 mm FR4 with no plane underneath - near enough to the 100 ohm the
        # balun presents that the 35 mm run does not transform the feed appreciably
        # narrow for the first few mm: the balun's unused pad 5 sits between the two secondary pads
        b.track((x, bot), (x, bot + 3.5), width=1.0, net=bal)
        b.track((x, bot + 3.5), (x, IND_Y - 3.0), width=2.0, net=bal)
        # necked to the pad width at the inductor: a 2 mm track's rounded end would otherwise reach
        # across the component and short the two sides together
        b.track((x, IND_Y - 3.0), (x, IND_Y - 0.79), width=0.9, net=bal)
        b.track((x, IND_Y + 0.79), (x, IND_Y + 3.0), width=0.9, net=ant)
        b.track((x, IND_Y + 3.0), (x, AX - 14), width=2.0, net=ant)
        b.track((x, AX - 14), apex, width=1.5, net=ant)

    # 50 ohm microstrip: 2.9 mm over 1.6 mm FR4 with the B.Cu patch as reference, necked down to
    # the connector pad width for the last few mm so the launch does not look like a wide CPW
    b.track((px[3], top), (px[3], 40.0), width=1.0, net=rf)
    b.track((px[3], 40.0), (CX, 38.0), width=1.0, net=rf)
    b.track((CX, 38.0), (CX, 20.0), width=2.9, net=rf)
    # necked to clear the connector's ground pins, which straddle the trace at +-2.54 mm
    b.track((CX, 20.0), (CX, SMA_Y), width=1.5, net=rf)
    # A vertical jack, fitted from the back so it points into the cavity rather than at the ground.
    # Its four ground pins are through-holes, which is all the stitching the launch needs.
    b.footprint('Connector_Coaxial', 'SMA_Amphenol_132134_Vertical', 'J1', 'SMA', (CX, SMA_Y),
                nets={'1': 'RF_IN', '2': 'GND'}, ref_layer='F.Fab')

    # ground stitching: balun pins 1 and 2 down to the B.Cu patch
    for pin in (1, 2):
        v = (px[pin], top - 2.2)
        b.track((px[pin], top), v, width=0.8, net=gnd)
        b.via(v, net=gnd)

    # silk labels placed by hand: the feed area is too tight for the footprints' own reference text
    b.text('J1 SMA (fit from back)', (CX + 22, 12), size=1.8, thickness=0.28)
    b.text('50 ohm', (CX + 10, 28), size=1.6, thickness=0.25)
    b.text('T1 TCM2-43X+', (CX + 14, BALUN_Y), size=1.8, thickness=0.28)
    b.text('L1', (CX - 6, IND_Y), size=1.8, thickness=0.28)
    b.text('L2', (CX + 6, IND_Y), size=1.8, thickness=0.28)
    b.text('100 ohm balanced', (CX + 20, 72), size=1.6, thickness=0.25)


def main():
    spec = PodSpec()
    b = build(spec)
    path = b.write(os.path.join(OUT, 'element.kicad_pcb'))
    rows = geometry_table(spec)
    n_res = 2 * sum(r['n_res'] for r in rows)
    print(f'element board {W:g} x {H:g} mm, {n_res} chip resistors, '
          f'{2 * (len(rows) + 1)} copper panels')
    for i, r in enumerate(rows, 1):
        print(f'  cut {i}: 2 x {r["n_res"]} x {e24(r["r_each"]):g} R at '
              f'{r["z_mm"]:.1f} mm, pitch {r["pitch_mm"]:.1f} mm')
    print(f'wrote {os.path.normpath(path)}')


if __name__ == '__main__':
    main()
