"""Build the I/O panel board (hardware/GPR-IO) from Python.

    python3 build_io.py [--verify] [--export]

The board that mounts under the enclosure lid. It carries everything the operator touches or
looks at -- POWER, SCAN, MARK, the RGB status LED and the buzzer -- and the ESP32-S3 that talks to
the phone. All of it used to be on the main board; it is here because:

* the buttons and the LED belong behind the panel they are pressed and read through, not 25 mm
  below it on the floor of the box;
* the ESP32's PCB antenna gets 25 mm further from the cart's metalwork and from a >110 dB
  receiver, and still radiates out the same non-conductive left end panel;
* it takes about 2,700 mm2 of pressure off the main board, which went to the charger and LO PLL
  blocks that were the tightest on it.

One 40-way 1.27 mm ribbon carries everything, on a strict pinout: odd pins power and ground, even
pins signals, so the 15.6 MHz SPI has a ground conductor beside every line. See
tools/schgen/sheets/panel.py for the main-board end and docs/18_io_panel.md for the whole story.

Single sheet, so the content is built straight into the project's root sheet.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'sheets'))

from common import Ctx  # noqa: E402
from kisch import Project, P  # noqa: E402
from parts import Parts  # noqa: E402
from router import Router  # noqa: E402
import customlib  # noqa: E402
from power import flag  # noqa: E402

OUT = os.path.join(HERE, '..', '..', 'hardware', 'GPR-IO')

# J101 mirrors J701 on the main board exactly. (pin, net) with odd pins power and ground.
RAILS = {1: '+3V3', 17: '+3V3', 27: '+5V_AUX'}
SIGNALS = [
    (2, 'ESP_SCK'), (4, 'ESP_MOSI'), (6, 'ESP_MISO'), (8, 'ESP_CS'), (10, 'ESP_HS'),
    (12, 'ESP_TXD'), (14, 'ESP_RXD'), (16, 'ESP_EN'), (18, 'NRST'), (20, 'BOOT0'),
    (22, 'GNSS_TXD2'), (24, 'GNSS_RXD2'), (26, 'LED_R'), (28, 'LED_G'), (30, 'LED_B'),
    (32, 'BUZZER'), (34, 'TRIG_N'), (36, 'MARK_N'), (38, 'PWR_BTN_HI'), (40, 'PWR_BTN_LO'),
]

# ESP32 module pin -> net. The four lines the ESP32 drives get a 33 R series termination here,
# at the driver, to match the five on the main board.
ESP_LEFT = {
    'IO4': ('NRST', None),             # open-drain: resets the STM32 for OTA
    'IO5': ('BOOT0', None),            # drives STM32 BOOT0 during OTA
    'IO6': ('GNSS_RXD2', '33'),        # RTCM3 corrections -> ZED-F9P UART2
    'IO7': ('GNSS_TXD2', None),        # ZED-F9P UART2 out
    'IO10': ('ESP_CS', None),          # SPI slave from the STM32
    'IO11': ('ESP_MOSI', None),
    'IO12': ('ESP_SCK', None),
    'IO13': ('ESP_MISO', '33'),        # driven here
    'IO14': ('ESP_HS', '33'),          # handshake / data-ready
}
ESP_RIGHT = {
    'IO17': ('ESP_TXD', '33'),         # UART1 -> STM32 USART1 RX
    'IO18': ('ESP_RXD', None),         # UART1 <- STM32 USART1 TX
}
NC_PINS = ['IO1', 'IO2', 'IO3', 'IO8', 'IO9', 'IO15', 'IO16', 'IO21', 'IO35', 'IO36', 'IO37',
           'IO38', 'IO39', 'IO40', 'IO41', 'IO42', 'IO45', 'IO46', 'IO47', 'IO48']


def root_ctx(project, paper='A3'):
    """A Ctx bound to the project's root sheet: this board is one sheet, not a hierarchy."""
    c = Ctx.__new__(Ctx)
    c.s = project.root
    c.p = Parts(c.s, 100)
    c.r = Router(c.s, {'A3': (420, 297), 'A4': (297, 210)}[paper])
    c.ref = c.p.ref
    return c


def connector(c):
    """J101: the 40-way ribbon back to the main board."""
    s = c.s
    X, Y = 71.12, 88.9
    j = c.ic('Connector_Generic:Conn_02x20_Odd_Even', 'IO_PANEL', (X, Y), prefix='J',
             fp='Connector_PinHeader_1.27mm:PinHeader_2x20_P1.27mm_Vertical_SMD',
             fields={'MPN': 'FTSH-120-01-L-DV-K',
                     'Note': 'same keyed header as J701; joined by an FFSD-20-D ribbon assembly'})
    for pin in range(1, 41, 2):
        p = s.stub(j[f'Pin_{pin}'], 10.16)
        if pin in RAILS:
            c.rail(RAILS[pin], *p)
        else:
            c.gnd(*p)
    for pin, net in SIGNALS:
        c.lbl(net, s.stub(j[f'Pin_{pin}'], 12.7), (1, 0))
    c.note('Odd pins power and ground, even pins signals - same order as J701.', (X - 30.48, Y + 33.02))

    # Local bulk. The ESP32 pulls ~350 mA in bursts while transmitting; the ribbon is fine for
    # that on two pins, but the bulk has to be on this end of it.
    b = P(X - 40.64, Y - 38.1)
    c.rail('+3V3', *b)
    c.p.decap_row(b, ['22u', '100n'], pitch=7.62, sizes=['1206', '0402'])
    b5 = P(X - 40.64, Y - 22.86)
    c.rail('+5V_AUX', *b5)
    c.p.decap_row(b5, ['1u'], pitch=7.62, sizes=['0805'])
    # PWR_BTN_LO floats through 147 k on the main board when the button is open. 10 n at this end
    # keeps a metre of ribbon from turning that into an aerial.
    c.vcap(X - 15.24, Y + 45.72, '10n', size='0402')
    c.lbl('PWR_BTN_LO', P(X - 15.24, Y + 45.72), (0, -1))

    # Every rail on this board arrives over the ribbon. PWR_FLAG tells ERC so; without it every
    # load reads as an undriven power pin.
    for k, net in enumerate(('+3V3', '+5V_AUX', 'GND')):
        fx, fy = X - 45.72 + 22.86 * k, Y + 60.96
        node = s.wire((fx, fy), (fx, fy - 7.62))
        if net == 'GND':
            s.power('GND', (fx, fy), (0, 1))
        else:
            c.rail(net, fx, fy)
        flag(c, node)
    return j


def esp32(c):
    s = c.s
    X, Y = 233.68, 116.84
    u = c.ic('RF_Module:ESP32-S3-WROOM-1', 'ESP32-S3-WROOM-1-N16R8', (X, Y),
             fp='RF_Module:ESP32-S3-WROOM-1',
             fields={'MPN': 'ESP32-S3-WROOM-1-N16R8', 'Manufacturer': 'Espressif'})
    for pin, (net, term) in ESP_LEFT.items():
        p = s.stub(u[pin], 15.24)
        if term:
            r, rf = c.p.R(term, p, (-1, 0), size='0402',
                          fields={'Note': 'series termination for the panel ribbon'})
            c.lbl(net, s.wire(rf, (rf[0] - 10.16, rf[1])), (-1, 0))
        else:
            c.lbl(net, p, (-1, 0))
    for pin, (net, term) in ESP_RIGHT.items():
        p = s.stub(u[pin], 30.48)
        if term:
            r, rf = c.p.R(term, p, (1, 0), size='0402',
                          fields={'Note': 'series termination for the panel ribbon'})
            c.lbl(net, s.wire(rf, (rf[0] + 10.16, rf[1])), (1, 0))
        else:
            c.lbl(net, p, (1, 0))
    for pin in NC_PINS:
        s.no_connect(u[pin])
    c.note('IO35-37: octal PSRAM (N16R8) - do not use.  IO0/IO3/IO45/IO46: strapping, left at defaults.',
           (X - 40.64, Y + 43.18))

    v = s.stub(u['3V3'], 7.62)
    c.rail('+3V3', *v)
    c.p.decap_row(v, ['100n'], pitch=7.62, sizes=['0402'])
    s.junction(v)
    c.gnd(*s.stub(u['1'], 2.54))

    # EN: 10k pull-up + 1u (RC reset); the STM32 can pull it low through ESP_EN
    en = u['EN']
    n = s.wire(en, (en[0] - 10.16, en[1]))
    r, rt = c.p.R('10k', n, (0, -1))
    c.rail('+3V3', *rt)
    s.junction(n)
    ce = s.wire(n, (n[0] - 7.62, n[1]))
    cc, ccf = c.p.C('1u', ce, (0, -1), left=True)
    s.power('GND', ccf, (0, -1))
    s.junction(ce)
    c.lbl('ESP_EN', s.wire(ce, (ce[0] - 12.7, ce[1])), (-1, 0))

    # IO0 boot strap: 10k pull-up + BOOT button to ground
    b0 = u['IO0']
    nb = s.wire(b0, (b0[0] - 50.8, b0[1]))
    r2, rb2 = c.p.R('10k', nb, (0, 1), left=True)
    s.power('+3V3', rb2, (0, 1))
    s.junction(nb)
    lb = s.wire(nb, (nb[0] - 7.62, nb[1]))
    c.lbl('ESP_IO0', s.wire(lb, (lb[0], lb[1] + 10.16)), (0, 1))
    s.junction(lb)
    sw = c.ic('Switch:SW_Push', 'BOOT', (lb[0] - 12.7, lb[1]), prefix='SW',
              fp='Button_Switch_SMD:SW_SPST_TL3342', fields={'MPN': 'E-Switch TL3342F160QG'})
    s.wire(lb, sw['2'])
    c.gnd(*s.wire(sw['1'], (sw['1'][0] - 2.54, sw['1'][1]), (sw['1'][0] - 2.54, sw['1'][1] + 2.54)))

    # programming / debug header: 3V3, GND, TXD0, RXD0, EN, IO0
    j = c.ic('Connector_Generic:Conn_01x06', 'ESP_PROG', (X + 76.2, Y - 45.72), prefix='J',
             fp='Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical',
             fields={'Note': 'Factory flashing (esptool)'})
    c.rail('+3V3', *s.stub(j['Pin_1'], 5.08))
    s.power('GND', s.stub(j['Pin_2'], 2.54), (-1, 0))
    c.rt(u['TXD0'], j['Pin_3'])
    c.rt(u['RXD0'], j['Pin_4'])
    c.lbl('ESP_EN', s.stub(j['Pin_5'], 5.08), (-1, 0))
    c.lbl('ESP_IO0', s.stub(j['Pin_6'], 5.08), (-1, 0))

    # native USB -> test pads (debug / JTAG over USB)
    for pin, name in (('USB_D-', 'ESP_USB_DM'), ('USB_D+', 'ESP_USB_DP')):
        e = s.stub(u[pin], 71.12 if pin == 'USB_D-' else 86.36)
        c.p.TP(name, e, d=(1, 0))


def status_led(c):
    """RGB status LED, unchanged from the main board: +5V_AUX anode, open-drain cathodes.

    Green and blue are 3.2 V typ / 3.6 V max, so they cannot run from +3V3 at all - there is no
    headroom for a ballast resistor. The anode goes to +5V_AUX and each cathode is pulled down by
    an open-drain 74LVC1G07 whose output is 5 V tolerant, leaving the firmware's active-low drive
    unchanged.
    """
    s = c.s
    led = c.ic('GPR:LED_RGB_150141M173100', '150141M173100', (152.4, 228.6), prefix='D',
               fp='LED_SMD:LED_RGB_Wuerth-PLCC4_3.2x2.8mm_150141M173100',
               fields={'MPN': 'Wuerth 150141M173100', 'Note': 'RGB, common anode, Vf 2.0/3.2/3.2 V'})
    c.rail('+5V_AUX', *s.wire(led['A'], (led['A'][0] - 5.08, led['A'][1]),
                              (led['A'][0] - 5.08, led['A'][1] - 7.62)))
    for i, (pn, net, v) in enumerate((('RK', 'LED_R', '560'), ('GK', 'LED_G', '1k'),
                                      ('BK', 'LED_B', '680'))):
        bx, by = 195.58, 213.36 + 15.24 * i
        buf = c.ic('74xGxx:74LVC1G07', 'SN74LVC1G07DBVR', (bx, by), fp='Package_TO_SOT_SMD:SOT-23-5',
                   fields={'MPN': 'SN74LVC1G07DBVR',
                           'Note': 'open drain, 5 V tolerant: sinks the LED from +5V_AUX'})
        c.rail('+3V3', *s.stub(buf['VCC'], 2.54))
        c.pin_gnd(buf['GND'])
        s.no_connect(buf['1'])          # SOT-23-5 single gate: 1 NC, 2 in, 3 GND, 4 out, 5 VCC
        r, rf = c.p.R(v, led[pn], (1, 0))
        s.wire(rf, (buf['4'][0] - 7.62, rf[1]), (buf['4'][0] - 7.62, buf['4'][1]), buf['4'])
        c.lbl(net, s.stub(buf['2'], 12.7), (-1, 0))
    bb = P(180.34, 200.66)
    c.rail('+3V3', *bb)
    c.p.decap_row(bb, ['100n'], pitch=7.62, sizes=['0402'])
    c.note('Active low: MCU low -> buffer sinks -> LED lit. Ballast trimmed for equal apparent '
           'brightness (green is 950 mcd against red 270 at the same current).', (127.0, 251.46))


def buzzer(c):
    """Magnetic transducer, low-side NFET with a flyback diode, from +3V3.

    CMT-8504-100-SMT is a 3.6 V part, so +3V3 is its rail - not +5V_AUX, which only exists on this
    board to give the green and blue LED dice their headroom.
    """
    s = c.s
    bz = c.ic('Device:Buzzer', 'CMT-8504-100-SMT', (298.45, 228.6), prefix='BZ',
              fp='Buzzer_Beeper:MagneticBuzzer_CUI_CMT-8504-100-SMT',
              fields={'MPN': 'CUI CMT-8504-100-SMT (3.6 V magnetic)'})
    q = c.ic('Transistor_FET:2N7002', '2N7002', (290.83, 248.92), prefix='Q',
             fp='Package_TO_SOT_SMD:SOT-23', fields={'MPN': '2N7002K'})
    plus = s.wire(bz['+'], (bz['+'][0] - 7.62, bz['+'][1]))
    c.rail('+3V3', *s.wire(plus, (plus[0], plus[1] - 5.08)))
    minus = s.wire(bz['-'], (bz['-'][0] - 15.24, bz['-'][1]))
    c.rt(minus, q['D'])
    kpt = P(minus[0], minus[1] - 7.62)
    d, dfa = c.p.D('Device:D', 'BAT54WS', kpt, (0, 1), 'Diode_SMD:D_SOD-323', left=True)
    s.wire(kpt, (plus[0], kpt[1]))
    s.junction((plus[0], kpt[1]))
    s.junction(minus)
    c.gnd(*s.stub(q['S'], 2.54))
    g = s.stub(q['G'], 2.54)
    rg, rgf = c.p.R('100', g, (-1, 0))
    c.lbl('BUZZER', s.wire(rgf, (rgf[0] - 7.62, rgf[1])), (-1, 0))
    c.vres(rgf[0] - 2.54, rgf[1], '100k', to='GND')
    s.junction((rgf[0] - 2.54, rgf[1]))
    c.note('TIM1 PWM ~4 kHz: target tones and deadman warnings.', (266.7, 269.24))


def buttons(c):
    """POWER, SCAN and MARK.

    All three simply short a main-board node to something, so all three are just a switch and a
    label here. The protection that matters -- ESD clamp, debounce capacitor, pull-up on TRIG_N and
    MARK_N; the 1 k fault limit on PWR_BTN_HI -- stays on the main board at the cable entry.
    """
    s = c.s
    y = 228.6
    # POWER: closes the 1 k feed from (VBAT | VSYS) onto the PWR_EN diode and the sense divider
    swp = c.ic('Switch:SW_Push', 'POWER', (63.5, y), rot=90, prefix='SW',
               fp='Button_Switch_SMD:SW_SPST_TL3342', fields={'MPN': 'E-Switch TL3342F160QG'})
    top, bot = (swp['1'], swp['2']) if swp['1'][1] < swp['2'][1] else (swp['2'], swp['1'])
    c.lbl('PWR_BTN_HI', s.wire(top, (top[0], top[1] - 7.62)), (0, -1))
    c.lbl('PWR_BTN_LO', s.wire(bot, (bot[0], bot[1] + 7.62)), (0, 1))
    # SCAN and MARK: short the handle-trigger nets to ground, in parallel with the handle loom
    for i, (name, net) in enumerate((('SCAN', 'TRIG_N'), ('MARK', 'MARK_N'))):
        sw = c.ic('Switch:SW_Push', name, (93.98 + 25.4 * i, y), rot=90, prefix='SW',
                  fp='Button_Switch_SMD:SW_SPST_TL3342', fields={'MPN': 'E-Switch TL3342F160QG'})
        t, b = (sw['1'], sw['2']) if sw['1'][1] < sw['2'][1] else (sw['2'], sw['1'])
        c.lbl(net, s.wire(t, (t[0], t[1] - 7.62)), (0, -1))
        c.gnd(*s.wire(b, (b[0], b[1] + 5.08)))
    c.note('SCAN is the hold-to-transmit deadman and parallels the handle trigger; the hardware '
           'gate is on the main board.', (48.26, 251.46))
    c.note('POWER carries no battery current: the main board limits its feed to 8.4 mA with a 1 k.',
           (48.26, 256.54))


def build(project):
    c = root_ctx(project)
    c.title('I/O PANEL BOARD', 'ESP32-S3 Wi-Fi/BLE, status LED, buzzer, POWER / SCAN / MARK - '
                               'lid-mounted, one 40-way ribbon to J701')
    connector(c)
    esp32(c)
    status_led(c)
    buzzer(c)
    buttons(c)
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--verify', action='store_true')
    ap.add_argument('--export', action='store_true')
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    customlib.write(os.path.join(a.out, 'lib', 'GPR.kicad_sym'))
    pr = Project('GPR-IO', 'GPR-1 I/O panel board', company='GPR-1 in-house', rev='A')
    c = build(pr)
    pr.write(a.out)
    # The RGB LED uses the project's own symbol library, so this project needs the same
    # sym-lib-table entry the main board has or ERC cannot resolve it.
    pro = os.path.join(a.out, 'GPR-IO.kicad_pro')
    if not os.path.exists(pro):
        import json
        json.dump({'board': {'design_settings': {}},
                   'meta': {'filename': 'GPR-IO.kicad_pro', 'version': 3},
                   'schematic': {'legacy_lib_dir': '', 'legacy_lib_list': []},
                   'sheets': [], 'text_variables': {}}, open(pro, 'w'), indent=2)
    open(os.path.join(a.out, 'sym-lib-table'), 'w').write(
        '(sym_lib_table\n  (version 7)\n  (lib (name "GPR")(type "KiCad")'
        '(uri "${KIPRJMOD}/lib/GPR.kicad_sym")(options "")(descr "GPR project symbols"))\n)\n')
    print(f'built GPR-IO: {len(c.s.comps)} symbols -> {os.path.normpath(a.out)}')

    k = '/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli'
    sch = os.path.join(a.out, 'GPR-IO.kicad_sch')
    bad = False
    if a.verify and os.path.exists(k):
        r = subprocess.run([k, 'sch', 'erc', '--severity-all', '--exit-code-violations',
                            '-o', os.path.join(a.out, 'erc.rpt'), sch],
                           capture_output=True, text=True)
        rpt = open(os.path.join(a.out, 'erc.rpt')).read()
        kinds = {}
        for line in rpt.splitlines():
            if line.strip().startswith('['):
                kind = line.strip()[1:line.strip().index(']')]
                kinds[kind] = kinds.get(kind, 0) + 1
        print('ERC:', kinds or 'clean')
        errs = {k2: v for k2, v in kinds.items()
                if k2 in ('multiple_net_names', 'endpoint_off_grid')}
        bad |= bool(errs)
        if errs:
            print('  ERC gate FAIL:', errs)
        # datasheet rules: the ESP32 and RGB LED checks moved here with their parts
        work = os.path.join(a.out, 'build')
        os.makedirs(work, exist_ok=True)
        net = os.path.join(work, 'netlist.net')
        subprocess.run([k, 'sch', 'export', 'netlist', '-o', net, sch],
                       capture_output=True, text=True)
        import design_check
        bad |= bool(design_check.run_io(net, os.path.join(work, 'design_check.md')))
    if a.export and os.path.exists(k):
        od = os.path.join(a.out, 'output')
        os.makedirs(od, exist_ok=True)
        subprocess.run([k, 'sch', 'export', 'pdf', '-o', os.path.join(od, 'GPR-IO.pdf'), sch],
                       capture_output=True, text=True)
        subprocess.run([k, 'sch', 'export', 'netlist', '-o', os.path.join(od, 'GPR-IO.net'), sch],
                       capture_output=True, text=True)
        import bom
        bom.run(os.path.join(od, 'GPR-IO.net'), os.path.join(od, 'GPR-IO-BOM.csv'),
                os.path.join(od, 'BOM.md'), title='I/O panel board', builder='build_io.py', doc_no='')
        print(f'exported to {os.path.normpath(od)}')
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
