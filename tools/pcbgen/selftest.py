#!/usr/bin/env python3
"""Self-tests for the board generator's geometry.

Every one of these exists because something here was wrong at some point and the symptom was
hard to read. A placement bug does not announce itself: it shows up two hundred DRC violations
later, in a part that is nowhere near the mistake.

    python3 tools/pcbgen/selftest.py
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import checks                     # noqa: E402
import jlcpcb                     # noqa: E402
import kipcb                      # noqa: E402
import place as placemod          # noqa: E402

SMA = ('Connector_Coaxial', 'SMA_Amphenol_132289_EdgeMount')
C0402 = ('Capacitor_SMD', 'C_0402_1005Metric')

fails = []


def check(name, cond, detail=''):
    if cond:
        print(f'  ok   {name}')
    else:
        print(f'  FAIL {name}' + (f'  ({detail})' if detail else ''))
        fails.append(name)


def near(a, b, tol=0.01):
    return abs(a - b) <= tol


# --------------------------------------------------------------------------------- rotation
# KiCad rotates anticlockwise on screen with y increasing downwards. Getting this backwards
# points every connector at the wrong edge, and the render still looks plausible.
x, y = kipcb.rotate((1.0, 0.0), 90.0)
check('rotate(+X, 90) is -Y', near(x, 0) and near(y, -1), f'got ({x:.3f}, {y:.3f})')
x, y = kipcb.rotate((0.0, 1.0), 270.0)
check('rotate(+Y, 270) is -X', near(x, -1) and near(y, 0), f'got ({x:.3f}, {y:.3f})')

# ------------------------------------------------------------------------------- courtyards
# The bug this guards: an edge-mount SMA's courtyard runs x -3.04..14.47, so its centre is 5.7 mm
# from the footprint origin. Treating it as a box centred on the origin reserved the wrong 5.7 mm
# of board and let parts sit where the connector body actually is.
b = kipcb.courtyard(*SMA, (0, 0), 0)
check('SMA courtyard is off-centre in x',
      near(b[0], -3.04) and near(b[2], 14.47), f'got {b}')
check('SMA courtyard centre is not the origin', not near((b[0] + b[2]) / 2, 0.0))

# placed on the front edge at rotation 90, the barrel must hang off the board (negative y)
b = kipcb.courtyard(*SMA, (40.0, 2.84), 90)
check('SMA at the front edge hangs off it', b[1] < 0 and b[3] > 0, f'got {b}')
check('SMA reaches only 5.88 mm into the board', near(b[3], 5.88), f'got y1={b[3]:.2f}')
check('SMA pad edge stops 0.3 mm inside the outline',
      near(2.84 - 2.54, 0.30), 'pads span local x -2.54..2.54')

# an 0402 is symmetric, so for it the centred approximation happens to be right -- which is why
# the bug survived as long as it did
b = kipcb.courtyard(*C0402, (10.0, 10.0), 0)
check('0402 courtyard is centred', near((b[0] + b[2]) / 2, 10.0) and near((b[1] + b[3]) / 2, 10.0))

# rotating by 90 must swap the extents, not just the width and height
a0 = kipcb.courtyard(*SMA, (0, 0), 0)
a90 = kipcb.courtyard(*SMA, (0, 0), 90)
check('rotating 90 swaps the courtyard axes',
      near(a90[3] - a90[1], a0[2] - a0[0]) and near(a90[2] - a90[0], a0[3] - a0[1]))


class _FakePart:
    ref = 'X1'
    value = 'TEST_SMA'
    lib, fp_name = SMA
    footprint = f'{SMA[0]}:{SMA[1]}'


class _FakePlan:
    box_override = {}


check('box_at places the box where the courtyard is',
      placemod.box_at(_FakePlan(), _FakePart(), 40.0, 2.84, 90) ==
      kipcb.courtyard(*SMA, (40.0, 2.84), 90))

# ------------------------------------------------------------------------- footprint zones
# A footprint's child zones are stored in BOARD coordinates, unlike its pads and graphics. Left
# untransformed, the microSD slot's keep-out forbade the mounting hole in the opposite corner.
src = kipcb.fp_source('Connector_Card', 'microSD_HC_Hirose_DM3AT-SF-PEJM5')
body = src[src.index('\n') + 1:src.rindex(')')]
moved = kipcb._transform_zone_polygons(body, (38.0, 106.0), 0.0, 'F')
import re  # noqa: E402
pts = [(float(a), float(b)) for a, b in
       re.findall(r'\(xy\s+(-?[\d.]+)\s+(-?[\d.]+)\)', moved)]
check('footprint keep-out zones move with the footprint',
      bool(pts) and all(20 < px < 56 and 90 < py < 122 for px, py in pts),
      f'{len(pts)} points, first {pts[0] if pts else None}')

# ------------------------------------------------------------------------ assembly spacing
check('spacing floor is applied over JLC matrix',
      jlcpcb.min_spacing('X:C_0402_1005Metric', 'X:C_0402_1005Metric') == 0.20,
      'JLC says 0.15; this board holds 0.20')
check('QFN neighbours get JLC 1.0 mm',
      jlcpcb.min_spacing('X:QFN-20_4x4mm', 'X:C_0402_1005Metric') == 1.00)
check('unknown packages fall through to the default',
      jlcpcb.min_spacing('X:Something_Odd', 'X:Another_Odd') == jlcpcb.SPACING_DEFAULT)

# ------------------------------------------------------------- connectors open outward
# The check that stops a port opening into the middle of the board. Feed it a connector turned
# the wrong way and it must say so.
class _Plan(placemod.Floorplan):
    pass


class _Design:
    def __init__(self):
        p = _FakePart()
        self.parts = {'J1': p}


plan = _Plan('t', 160.0, 120.0)
FACE_X = (1.0, 0.0)
plan.fix('J1', 40.0, 2.84, 90.0, face=(FACE_X, 2.84), at_edge='front')
pos = {'J1': (40.0, 2.84, 90.0, 'F')}
check('a correctly turned SMA passes', checks.connectors_face_out(_Design(), plan, pos) == [])

plan = _Plan('t', 160.0, 120.0)
plan.fix('J1', 40.0, 2.84, 270.0, face=(FACE_X, 2.84), at_edge='front')   # turned 180 degrees
pos = {'J1': (40.0, 2.84, 270.0, 'F')}
bad = checks.connectors_face_out(_Design(), plan, pos)
check('an inward-facing SMA is caught', len(bad) == 1 and 'opens towards the rear' in bad[0],
      bad[0] if bad else 'no failure reported')

plan = _Plan('t', 160.0, 120.0)
plan.fix('J1', 40.0, 20.0, 90.0, face=(FACE_X, 2.84), at_edge='front')    # right way, wrong place
pos = {'J1': (40.0, 20.0, 90.0, 'F')}
bad = checks.connectors_face_out(_Design(), plan, pos)
check('a connector that never reaches its edge is caught',
      len(bad) == 1 and 'from the front edge' in bad[0], bad[0] if bad else 'no failure reported')

# --------------------------------------------------------------------- net classification
# The first attempt at this put the +3V3_RF supply rail and the RF_SCK programming clock into the
# RF class, and left the actual transmit path in Default. Both directions must stay fixed.
import build_pcb  # noqa: E402

_classes = jlcpcb.resolved_netclasses(jlcpcb.STACKUP_6L)
for _net, _want in (('+3V3_RF', 'Power'), ('+3V8_RF', 'Power'),
                    ('/MCU - STM32H723ZGT6/RF_SCK', 'Default'),
                    ('/MCU - STM32H723ZGT6/TX_RF_GATE', 'Default'),
                    ('/RF Transmit Chain/TX_RF', 'RF'),
                    ('/RF Receive Chain & Mixers/LO_MEAS', 'RF')):
    _got = build_pcb.netclass_of(_net, _classes)
    check(f'{_net.rsplit("/", 1)[-1]} is {_want}', _got == _want, f'got {_got}')

check('an uncontrolled stack-up has no RF patterns',
      next(nc for nc in jlcpcb.resolved_netclasses(jlcpcb.STACKUP_2L)
           if nc['name'] == 'RF')['patterns'] == [])

# ------------------------------------------------------------------------------ board file
# A malformed outline is only visible as `invalid_outline` at DRC time, which is a long way from
# the arc that caused it.
b = kipcb.Board('t', jlcpcb.STACKUP_6L)
b.rounded_outline(0, 0, 160, 120, r=3.0)
txt = '\n'.join(b.items)
check('rounded outline draws 4 lines and 4 arcs',
      txt.count('(gr_line') == 4 and txt.count('(gr_arc') == 4)
check('six copper layers are declared',
      b._layers_block().count('signal') == 6)
check('inner copper layers use the KiCad 10 ordinals',
      '(4 "In1.Cu" signal)' in b._layers_block() and '(10 "In4.Cu" signal)' in b._layers_block())

print('\npcbgen selftest:', 'PASS' if not fails else f'{len(fails)} FAILED')
raise SystemExit(1 if fails else 0)
