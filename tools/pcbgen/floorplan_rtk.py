"""Floorplan for the optional RTK GNSS mezzanine: 46 x 36 mm, four layers.

The mezzanine plugs into J801 on the main board and sits over the main board's rear-right corner,
with its GNSS SMA on the **rear** face. The rear face is the right one for it: the GNSS mast sits
660 mm behind the cart (cart/docs/03_cart.md section 1), so a rear-facing SMA is the shorter cable,
and the main board's right face is already carrying the expansion ribbon.

How the two boards line up -- this is the interface, and build_pcb.py checks it:

    mezzanine (0, 0)          ==  main board (106, 84)
    J101 at mezzanine (33, 10) mates with J801 at main board (139, 94)
    the mezzanine covers main board x 106..152, y 84..120

so nothing over about 3 mm tall may sit inside that rectangle on the main board. What is under it:
the MCU's rear-right corner (1.6 mm), the IMU zone (under 1 mm) and the right-hand end of the
charger block. The rear-right M3 standoff at (154, 114) clears it by 2 mm and the expansion header
at (150, 74) clears it by 0.6 mm.

Size note: at 46 x 36 mm this board is well below JLCPCB's 70 x 70 mm minimum for their Standard
assembly service -- the service that carries the impedance-controlled stack-up. It has to be
panelised; see docs/17_pcb_layout.md.
"""
from __future__ import annotations

from place import Floorplan

W, H = 46.0, 36.0

# Where this board sits in the main board's coordinates, so the interface is one number pair
# rather than a paragraph.
MOUNT_ORIGIN = (106.0, 84.0)
MATES_WITH = ('J801', 139.0, 94.0)

SMA_INSET = 2.84
FACE_X = (1.0, 0.0)
SMA_REAR = 270.0       # SMA barrel (+X at rotation 0) turned to face +Y


def build():
    p = Floorplan('GPR-RTK', W, H, margin=1.5)

    # Two M2.5 standoffs carry the cantilever. A mezzanine held only by its 1.27 mm socket works
    # loose in a season of being pushed across a field; these are the difference between a module
    # and a hinge.
    p.hole(42.0, 5.0, 2.7)
    p.hole(42.0, 31.0, 2.7)
    # Three, non-collinear, and deliberately not symmetric under a 180 degree rotation: that is
    # what lets the placement machine spot a board loaded the wrong way round. See
    # docs/17_pcb_layout.md section 5a.
    p.fiducial(24.0, 6.0)
    p.fiducial(40.5, 20.0)
    p.fiducial(26.0, 30.0)

    # ---------------------------------------------------------------- fixed
    # The socket position IS the interface: move it and J801 on the main board moves with it.
    p.fix('J101', 33.0, 10.0, 0.0,
          why=f'mates with {MATES_WITH[0]} at main board '
              f'({MATES_WITH[1]:.0f}, {MATES_WITH[2]:.0f})')
    p.fix('J102', 11.0, H - SMA_INSET, SMA_REAR, why='GNSS antenna SMA, rear face',
          face=(FACE_X, SMA_INSET), at_edge='rear')
    # The module sits as far from the socket as the board allows, with RF_IN towards the SMA.
    p.fix('U102', 13.0, 13.0, 0.0, why='ZED-F9P; RF_IN side towards the SMA')

    # ---------------------------------------------------------------- zones
    p.zone('SUPPLY', (23, 18, 39, 34), sheet=None,
           refs=['U101', 'C101', 'C102', 'C103', 'C105', 'R101', 'D101'],
           label='clean supply', note='TPS7A20 LDO, bulk caps and the RTK status LED')
    p.zone('ANT', (3, 26, 22, 33.5), sheet=None,
           refs=['L101', 'FB101', 'C106', 'C107', 'D102', 'R102'],
           label='bias tee / ESD', note='47 nH bias tee, ferrite, DC block and the RF_IN TVS')
    p.zone('MODULE', (23, 2, 27.5, 17), sheet=None,
           refs=['C104', 'TP101'],
           label='module', note='ZED-F9P decoupling and the SAFEBOOT pad')

    # ---------------------------------------------------------------- the 50 ohm net
    # One transmission line on this board: SMA centre pin, through the DC block, to RF_IN.
    p.port('RF', ('J102', 'In'), ('U102', 'RF_IN'))

    # ---------------------------------------------------------------- layout rules
    p.require_near('U102', ['C104'], 16.0, 'ZED-F9P VCC decoupling at the pin')
    p.require_near('J102', ['C106', 'L101'], 22.0, 'bias tee close to the antenna port')
    p.require_near('U101', ['C102'], 12.0, 'LDO output capacitor at the pin')

    # The mezzanine has no front and back of its own; it inherits the main board's, and the only
    # thing anyone needs to read off it is which edge carries the antenna.
    p.edge_labels = {'rear': 'GNSS ANTENNA - REAR FACE', 'front': 'TOWARDS THE MCU'}

    p.notes = [
        f'Mezzanine origin sits at main board {MOUNT_ORIGIN}; keep main board '
        f'x {MOUNT_ORIGIN[0]:.0f}..{MOUNT_ORIGIN[0] + W:.0f}, '
        f'y {MOUNT_ORIGIN[1]:.0f}..{MOUNT_ORIGIN[1] + H:.0f} free of anything over 3 mm tall.',
        "Below JLCPCB Standard PCBA's 70 x 70 mm minimum: panelise it, or accept Economic "
        'assembly and lose the impedance-controlled stack-up the GNSS RF trace wants.',
        'The L1-L2 prepreg is the same 0.2104 mm of 7628 as on the six-layer main board, so the '
        '50 ohm trace width is identical on both boards.',
    ]
    return p
