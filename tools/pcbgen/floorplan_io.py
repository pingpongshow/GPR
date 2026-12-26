"""Floorplan for the I/O panel board: 110 x 55 mm, four layers.

This board mounts to the **underside of the enclosure lid**, components facing up, on four M3
standoffs. That is where it has to be: the three buttons are pressed through the lid, the RGB LED
is read through it and the buzzer sounds through its grille, and `cart/docs/02_enclosure.md` §3
already allocated all five of those to the Top face.

Orientation, in the enclosure's own terms:

    y = 0    the lid's FRONT edge (towards the pod)
    y = 55   its REAR edge
    x = 0    the LEFT end -- the enclosure's non-conductive panel
    x = 110  towards the middle of the lid

The ESP32 sits hard against **x = 0** with its antenna overhanging that edge, so it radiates
sideways out of the same non-conductive left end panel it used from the main board, not upward
through a lid that is metallised in routes B and C. Nothing about the enclosure's shielding
changes; the module is simply 25 mm higher and further from the cart frame.

One 40-way 1.27 mm ribbon runs from J101 down to J701 on the main board, about 120 mm. It leaves
from the left-hand end so it drops straight down the side of the box without crossing the RF band.
"""
from __future__ import annotations

from place import Floorplan

W, H = 110.0, 55.0

# Where this board sits, relative to the main board below it, so the ribbon length is a number
# and not a guess.
MOUNT = 'underside of the lid, 25 mm above the main board'
MATES_WITH = ('J701', 14.0, 66.0)
RIBBON_MM = 120.0


def build():
    p = Floorplan('GPR-IO', W, H, margin=2.0)

    # Four M3 standoffs down from the lid. The board carries five things a finger pushes on, so
    # it is held at all four corners rather than two: a panel board that flexes under a button
    # press eventually cracks a solder joint.
    # The left-hand pair is 18 mm in, not at the corner: the module's antenna keep-out owns the
    # first 12 mm of the board and nothing, not even a mounting hole, may sit in it.
    for hx, hy in ((18, 6), (W - 6, 6), (18, H - 6), (W - 6, H - 6)):
        p.hole(hx, hy, 3.2)
    p.fiducial(55.0, 6.0)
    p.fiducial(103.0, 27.0)
    p.fiducial(36.0, 49.0)

    # ---------------------------------------------------------------- fixed
    # The module's antenna end goes to the left board edge. The library footprint's keep-out is a
    # real rule area and lands on the board as a strip along that edge, which is why nothing else
    # lives in x 0..9.
    p.fix('U101', 19.0, 27.0, 90.0, at_edge='left',
          why='ESP32-S3; antenna overhangs the left edge, out through the non-conductive panel')
    # Same reasoning as the main board: the 48 x 41 mm library courtyard is an antenna keep-out
    # advisory, not a mechanical outline. The keep-out the module really needs is the rule area
    # inside the same footprint, which DRC enforces once it is placed; this is the body plus a
    # working margin, so the placer does not sterilise half the board.
    p.box_override['U101'] = (22.0, 30.0)

    # The ribbon header at the same end, so the cable drops down the left side of the box.
    p.fix('J101', 44.0, 27.0, 0.0,
          why=f'ribbon to {MATES_WITH[0]} at main board '
              f'({MATES_WITH[1]:.0f}, {MATES_WITH[2]:.0f}); ~{RIBBON_MM:.0f} mm of cable')

    # The five things the operator touches or looks at, in a row along the front of the lid so the
    # panel needs one cut-out region rather than five scattered ones.
    p.fix('D101', 60.0, 14.0, 0.0, why='RGB status LED, under the lid window')
    p.fix('SW102', 72.0, 14.0, 0.0, why='POWER')
    p.fix('SW103', 84.0, 14.0, 0.0, why='SCAN')
    p.fix('SW104', 96.0, 14.0, 0.0, why='MARK')
    p.fix('BZ101', 60.0, 40.0, 0.0, why='buzzer, over its grille of holes')
    p.fix('SW101', 78.0, 40.0, 0.0, why='ESP32 BOOT, service only - not a panel control')
    p.fix('J102', 96.0, 34.0, 0.0, why='ESP32 programming header, service only')

    # ---------------------------------------------------------------- zones
    p.zone('CONN', (36, 4, 56, 12), sheet=None,
           refs=['C101', 'C102', 'C103', 'C104'],
           label='ribbon bulk', note='22u + 100n on +3V3, 1u on +5V_AUX, 10n on the button return')
    p.zone('ESP', (14, 41, 40, 51), sheet=None,
           refs=['C105', 'C106', 'R101', 'R102', 'R103', 'R104', 'R105', 'R106',
                 'TP101', 'TP102'],
           label='ESP32 support', note='bypass, EN and IO0 straps, four series terminations')
    p.zone('LED', (54, 19, 108, 31), sheet=None,
           refs=['U102', 'U103', 'U104', 'R107', 'R108', 'R109', 'C107'],
           label='LED drivers', note='three open-drain buffers and their ballast from +5V_AUX')
    p.zone('BUZZ', (68, 33, 92, 48), sheet=None,
           refs=['Q101', 'R110', 'R111', 'D102'],
           label='buzzer drive', note='low-side FET, gate resistor, flyback diode')

    # ---------------------------------------------------------------- layout rules
    p.require_near('U101', ['C105'], 30.0, 'ESP32 3V3 bypass at the module')
    p.require_near('J101', ['C101'], 26.0, 'bulk at the ribbon end, where the burst current lands')
    p.require_far('U101', ['BZ101'], 35.0, 'buzzer coil away from the Wi-Fi antenna end')
    p.require_far('U101', ['SW102', 'SW103', 'SW104'], 45.0,
                  'operator controls clear of the antenna keep-out end')

    p.edge_labels = {'left': 'ESP32 ANTENNA - KEEP CLEAR', 'front': 'FRONT',
                     'rear': 'REAR'}

    p.notes = [
        f'Mounts on the {MOUNT}; ~{RIBBON_MM:.0f} mm of 40-way 1.27 mm ribbon to '
        f'{MATES_WITH[0]} on the main board.',
        'The ESP32 antenna radiates out of the enclosure\'s left end panel, exactly as it did '
        'from the main board - so the shielding scheme in cart/docs/02_enclosure.md is unchanged.',
        'Below JLCPCB Standard PCBA\'s 70 x 70 mm minimum in one axis; panelise it with the RTK '
        'mezzanine, which has the same problem and the same stack-up.',
    ]
    return p
