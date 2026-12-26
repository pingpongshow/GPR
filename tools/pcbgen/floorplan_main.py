"""Floorplan for the GPR-1 main board: a 160 x 120 mm, six-layer, JLCPCB board.

Orientation, which everything else follows from:

    y = 0    FRONT   faces the pod. All four RF SMAs and the pod ID cable leave here.
    y = 120  REAR    USB-C, DC jack, microSD, battery.
    x = 0    LEFT    the enclosure's non-conductive end panel: ESP32 antenna, handle, wheel.
    x = 160  RIGHT   expansion ribbon and the RTK mezzanine's GNSS SMA.

KiCad draws +y downwards, so the front edge appears at the *top* of the layout. Silkscreen legends
name every edge on the board itself so this cannot be misread at assembly time.

The 160 x 120 outline and the four M3 standoffs are fixed by cart/docs/02_enclosure.md; the port
allocation by its section 3. The two clock SMAs are the one addition to that table -- there was no
face allocated for them, and the front edge had 40 mm of unused length, so they join the other
SMAs on one face and one gasket line.

The RF floorplan is three rows deep, front to back:

    row A   the two chains and the clock I/O, each hanging off its own SMAs
    row B   TX PLL | mixers | IF
    row C   reference | LO PLL

which puts every PLL directly behind what it drives, leaves the LO PLL 52 mm from the TX PLL
(docs/04 asks for 15), and -- the reason for the arrangement -- lets the mixer IF outputs run
straight sideways into the IF drivers and then straight back into the MCU's ADC pins without ever
crossing a synthesiser.
"""
from __future__ import annotations

from place import Floorplan

W, H = 160.0, 120.0

# Where a connector's mating face sits relative to its footprint origin, and which way it points
# at rotation 0. Derived from the library footprints, not from memory:
#   SMA edge mount   pads span x -2.54..2.54, body and barrel run out to x 13.97  -> opens +X
#   JST GH horizontal, USB-C, barrel jack, microSD                                -> open +Y
# (the USB-C footprint carries a "PCB Edge" marker at y = 3.1 that confirms the convention).
SMA_INSET = 2.84        # origin this far inside the edge: pads stop 0.3 mm short of the outline
JST_INSET = 3.05        # JST GH housing face, recessed 0.6 so its mounting lugs clear the edge
USB_INSET = 3.10        # the footprint's own "PCB Edge" marker
DC_INSET = 10.00        # barrel jack body front face
SD_INSET = 13.72        # microSD: card outline flush with the board edge, body 5 mm back

# Rotations that point a footprint's "+Y face" connector outward through each edge.
FRONT, REAR, LEFT, RIGHT = 180.0, 0.0, 270.0, 90.0
# ... and the same for the SMA, whose face is +X.
SMA_FRONT, SMA_REAR, SMA_LEFT, SMA_RIGHT = 90.0, 270.0, 180.0, 0.0

# Mating faces in the footprint's own frame: (outward normal at rotation 0, distance from origin).
# checks.py uses these to prove every connector opens through the board edge it is assigned to,
# rather than into the middle of the board.
FACE_Y = (0.0, 1.0)
FACE_X = (1.0, 0.0)


def build():
    p = Floorplan('GPR-main', W, H, margin=2.0)

    # ---------------------------------------------------------------- mechanical
    # Four M3 standoffs on a 148 x 108 rectangle. cart/docs/02_enclosure.md quotes four M3; these
    # are the coordinates it should quote.
    # Four at the corners on a 148 x 108 rectangle. The rear-left one was pulled 10 mm inboard
    # while the ESP32's antenna keep-out owned that corner; with the module on the panel board it
    # goes back where it belongs. cart/docs/02_enclosure.md carries these coordinates.
    for hx, hy in ((6, 6), (W - 6, 6), (6, H - 6), (W - 6, H - 6)):
        p.hole(hx, hy, 3.2)
    # Three fiducials, non-collinear, for JLC's Standard assembly service.
    for fx, fy in ((29.0, 7.0), (152.0, 36.0), (100.0, 90.0)):
        p.fiducial(fx, fy)

    # ---------------------------------------------------------------- front edge: RF out
    p.fix('J904', 18.0, JST_INSET, FRONT, why='pod ID / accessory cable, front face',
          face=(FACE_Y, JST_INSET), at_edge='front')
    for ref, x, why in (('J401', 40.0, 'TX_A'), ('J402', 56.0, 'TX_B'),
                        ('J501', 88.0, 'RX_A'), ('J502', 104.0, 'RX_B'),
                        ('J1102', 126.0, 'CLK_IN'), ('J1103', 142.0, 'CLK_OUT')):
        p.fix(ref, x, SMA_INSET, SMA_FRONT, why=f'{why} SMA, front face',
              face=(FACE_X, SMA_INSET), at_edge='front')

    # ---------------------------------------------------------------- rear edge: power and storage
    p.fix('J901', 19.0, H - SD_INSET, REAR, why='microSD, rear hatch',
          face=(FACE_Y, SD_INSET), at_edge='rear')
    p.fix('J1001', 42.0, H - USB_INSET, REAR, why='USB-C PD input, rear face',
          face=(FACE_Y, USB_INSET), at_edge='rear')
    p.fix('J1002', 64.0, H - DC_INSET, REAR, why='DC barrel jack, rear face',
          face=(FACE_Y, DC_INSET), at_edge='rear')
    p.fix('J1003', 84.0, 114.0, 0.0, why='battery JST-XH, vertical, lead exits upward')

    # ---------------------------------------------------------------- left edge: operator I/O
    p.fix('J903', JST_INSET, 63.0, LEFT, why='handle loom, left face',
          face=(FACE_Y, JST_INSET), at_edge='left')
    p.fix('J902', JST_INSET, 53.0, LEFT, why='survey wheel loom, left face',
          face=(FACE_Y, JST_INSET), at_edge='left')
    # The ESP32 module's antenna end faces the left edge, so its keep-out hangs off the board
    # rather than eating into it. The left panel is the enclosure's RF window for exactly this.
    # The ESP32, the status LED, the buzzer and POWER / SCAN / MARK are all on the panel board
    # now (hardware/GPR-IO). What is left of them here is one 40-way ribbon header.
    #
    # It sits on the LEFT, not beside the MCU, and that is the point: the panel board is under the
    # lid with its ESP32 at the left end, so a ribbon leaving from here goes straight up and never
    # crosses the RF band. The five 33 R series terminations do *not* come with it -- termination
    # belongs within about 25 mm of the driver, so they are assigned to the MCU zone instead and
    # the 95 mm from there to the connector is ordinary inner-layer trace over solid ground.
    p.fix('J701', 14.0, 66.0, 0.0,
          why='panel ribbon to GPR-IO; on the left so the cable never crosses the RF band')

    # ---------------------------------------------------------------- right edge and digital core
    p.fix('U201', 108.0, 74.0, 0.0, why='STM32H723, centre of the digital half')
    p.fix('J201', 129.0, 79.0, 0.0, why='SWD, clear of the MCU courtyard')
    p.fix('J1104', 129.0, 65.0, 0.0, why='memory add-on; 21 mm from the MCU, docs/04 asks for 25')
    p.fix('J1101', 153.0, 74.0, 0.0, why='expansion ribbon, right face')
    p.fix('U1106', 143.0, 84.0, 0.0,
          why='expansion eFuse; a thermal part, given the rear-right corner deliberately')
    # The mezzanine hangs off the rear edge, not the right one: the GNSS mast is behind the cart,
    # so a rear-facing SMA is the shorter cable. Nothing tall may sit under x 110..150, y 84..120.
    p.fix('J801', 139.0, 94.0, 0.0,
          why='RTK mezzanine socket; sets where the mezzanine and its SMA land')

    # ---------------------------------------------------------------- switchers
    # Fixed so the switching loops are deliberate rather than whatever the relaxation produced.
    p.fix('U101', 60.0, 62.0, 0.0, why='+5V buck; loop kept tight to L101')
    p.fix('L101', 70.0, 62.0, 0.0, why='+5V buck inductor')
    p.fix('U102', 60.0, 74.0, 0.0, why='+3V3 buck; loop kept tight to L102')
    p.fix('L102', 70.0, 74.0, 0.0, why='+3V3 buck inductor')
    p.fix('U1003', 88.0, 98.0, 0.0, why='BQ25792 charger, beside its inductor and the input jacks')
    p.fix('L1001', 81.0, 98.0, 0.0, why='charger inductor; 60 mm from the magnetometer')

    # ---------------------------------------------------------------- zones
    # RF band, three rows. `rf` marks the zones a shield can is expected over.
    p.zone('POD', (2, 5, 26, 46), sheet='User I/O, Storage & Deadman',
           anchors=['J904', 'U903'],
           label='pod port', note='antenna-pod ID bus: switched 3V3, I2C and its ESD')

    p.zone('TX', (26, 5, 70, 24), sheet='RF Transmit Chain', rf=True,
           label='TX chain', note='DSA, PA, loop-back tap, TX switch')
    p.zone('RX', (74, 5, 114, 24), sheet='RF Receive Chain & Mixers', rf=True,
           anchors=['U501', 'U502', 'U503', 'U504'],
           label='RX front end', note='RX and cal switches, DSA, LNA')
    p.zone('CLKIO', (118, 5, 158, 24), sheet='Expansion, Sync & Reference Clock',
           anchors=['U1110', 'U1111', 'U1112', 'J1102', 'J1103', 'U1108', 'U1109'],
           label='clock I/O', note='external reference in and out, comparator and buffers')

    p.zone('TXPLL', (26, 26, 70, 40), sheet='Reference Clock & Synthesizers', rf=True,
           anchors=['U304', 'U305'],
           label='TX PLL', note='ADF4351 + loop filter, directly behind the TX chain')
    p.zone('MIX', (74, 26, 114, 40), sheet='RF Receive Chain & Mixers', rf=True,
           anchors=['U505', 'U506'],
           label='mixers', note='LT5560 MEAS and REF; IF exits to the right')
    p.zone('IF', (118, 26, 158, 58), sheet='IF Amplifiers & ADC Drivers',
           label='IF / ADC drivers', note='THS4521 pair; feeds the MCU ADC directly below')

    p.zone('REF', (26, 42, 70, 58), sheet='Reference Clock & Synthesizers', rf=True,
           anchors=['Y301', 'U302', 'U303', 'U301'],
           label='reference', note='25 MHz XO, source mux, three-way fan-out')
    p.zone('LOPLL', (74, 42, 114, 58), sheet='Reference Clock & Synthesizers', rf=True,
           anchors=['U306', 'U307'],
           label='LO PLL', note='ADF4351 + loop filter, 52 mm from the TX PLL')

    # Digital half. The blocks that moved to the panel board freed about 2,700 mm2 of the left
    # side; it went to the charger and to the two PLL rows, which were the tightest on the board.
    p.zone('PANEL', (6, 50, 26, 84), sheet=None, refs=[],
           label='panel ribbon', note='40-way header to the lid board; the cable exits upward')
    p.zone('LOOMS', (28, 60, 50, 86), sheet='User I/O, Storage & Deadman',
           anchors=['J902', 'J903', 'U901', 'U902'],
           label='wheel / handle', note='encoder supply, Schmitt buffer, trigger conditioning')
    p.zone('SD', (2, 88, 30, 118), sheet='User I/O, Storage & Deadman',
           anchors=['J901'],
           label='microSD', note='card socket and its pull-up bank')
    p.zone('PWR', (50, 60, 86, 86), sheet='Power: Soft Switch & Regulators',
           label='regulators', note='two bucks and two LDOs, well away from the RF band')
    # The five 33 R panel-ribbon terminations live in the MCU's zone, not beside the connector
    # they serve: series termination only damps a reflection if it is close to the *driver*. At a
    # 2 ns edge and ~150 mm/ns on an inner layer the critical distance is about 50 mm, so
    # anywhere in this zone works and the 95 mm on to J701 is ordinary controlled-impedance trace.
    p.zone('MCU', (88, 58, 136, 88), sheet='MCU - STM32H723ZGT6',
           refs=['R701', 'R702', 'R703', 'R704', 'R705'],
           label='MCU', note='STM32H723, decoupling, and the panel ribbon terminations')
    p.zone('EXP', (138, 58, 158, 88), sheet='Expansion, Sync & Reference Clock',
           anchors=['J1101', 'U1101', 'U1102', 'U1103', 'U1104', 'U1105', 'U1106', 'U1107'],
           label='expansion', note='connector, ESD arrays, eFuse and load switch')
    p.zone('CHG', (32, 88, 104, 118), sheet='Power Input, Charger & Battery',
           label='charger', note='PD sink, charger, gauge, balancer, shunt')
    p.zone('GNSS', (106, 90, 138, 118), sheet='Positioning - RTK add-on header & IMU',
           label='IMU / RTK', note='IMU and magnetometer; 60 mm from the nearest inductor')

    # ---------------------------------------------------------------- the 50 ohm nets
    # Declared by port, because most of them are KiCad-auto-named (`Net-(U403-RFOUT)`) and no
    # name pattern can reach them. This list IS the transmission-line path through the radar;
    # build_pcb.py fails if any of these pins goes missing.
    p.port('RF',
           # the six SMAs, centre pin
           ('J401', 'In'), ('J402', 'In'), ('J501', 'In'), ('J502', 'In'),
           ('J1102', 'In'), ('J1103', 'In'),
           # TX: DSA -> PA -> switch -> SMA
           ('U402', 'RF1'), ('U402', 'RF2'),
           ('U403', 'RFIN'), ('U403', 'RFOUT'),
           ('U404', 'J1'), ('U404', 'J2'), ('U404', 'J3'),
           # RX: SMA -> switch -> cal switch -> DSA -> LNA
           ('U501', 'J1'), ('U501', 'J2'), ('U501', 'J3'),
           ('U502', 'J1'), ('U502', 'J2'), ('U502', 'J3'),
           ('U503', 'RF1'), ('U503', 'RF2'),
           ('U504', 'RFIN'), ('U504', 'RFOUT'),
           # the mixers: RF input and both LO ports on each
           ('U505', 'IN+'), ('U505', 'LO+'), ('U505', 'LO-'),
           ('U506', 'IN+'), ('U506', 'LO+'), ('U506', 'LO-'),
           # the synthesiser outputs that feed them
           ('U304', 'RF_OUT_A+'), ('U304', 'RF_OUT_A-'),
           ('U306', 'RF_OUT_A+'), ('U306', 'RF_OUT_A-'))

    # ---------------------------------------------------------------- layout rules
    # Every one of these is from docs/04_block_design.md section 12 or the cart keep-out study.
    p.require_far('U304', ['U306'], 15.0, 'TX and LO PLL separation')
    p.require_far('U802', ['L101', 'L102', 'L1001', 'J1003', 'R1013'], 20.0,
                  'magnetometer keep-out')
    p.require_near('U201', ['J1104'], 25.0, 'OCTOSPI memory bus length')
    p.require_near('U101', ['L101'], 14.0, '+5V buck switching loop')
    p.require_near('U102', ['L102'], 14.0, '+3V3 buck switching loop')
    p.require_near('U1003', ['L1001'], 14.0, 'charger switching loop')
    # The mixer IF pair has to reach the ADC without passing over a synthesiser.
    p.require_clear_box(['U505', 'U506', 'U602', 'U603', 'U201'], ['U304', 'U306'],
                        'IF path clear of the synthesisers')
    # Nothing tall may sit under the RTK mezzanine. Height is not in the netlist, so this names
    # the parts that are actually tall -- connectors, switches, the buzzer, the power inductors --
    # and asserts they are outside the rectangle the mezzanine occupies.
    p.require_outside(['J201', 'J1101', 'J1104', 'J1003', 'J1002', 'J1001', 'J901', 'J701',
                       'L1001', 'L101', 'L102'],
                      (106, 84, 152, 120), 'RTK mezzanine footprint stays clear of tall parts')
    # Series termination only works within about 25 mm of the driver, so the five 33 R resistors
    # have to stay with the MCU even though the connector they serve is 95 mm away.
    p.require_near('U201', ['R701', 'R702', 'R703', 'R704', 'R705'], 30.0,
                   'panel ribbon terminations stay at the driver')
    # The TX PLL drives the TX chain and the LO PLL drives the mixers; both loop filters have to
    # stay near what they feed, which is the whole reason for the three-row arrangement.
    p.require_near('U304', ['U402'], 45.0, 'TX PLL to the TX chain')
    p.require_near('U306', ['U505', 'U506'], 35.0, 'LO PLL to the mixers')

    p.edge_labels = {'front': 'FRONT - TOWARDS THE POD', 'rear': 'REAR',
                     'left': 'LEFT - PANEL RIBBON', 'right': 'RIGHT'}

    p.notes = [
        'Front edge carries every RF port so the enclosure needs one gasketed face, not two.',
        'The reference distribution runs ~80 mm from the clock I/O block to the mux. Route it on '
        'In2.Cu between the In1 and In3 planes; it is a 25 MHz logic signal crossing the RF band.',
        'The magnetometer keep-out got easier when the buzzer left for the panel board; it is '
        'now limited only by the charger inductor.',
        'J701 is on the left so the ribbon to the lid board runs up the digital side and never '
        'passes over the RF band.',
    ]
    return p
