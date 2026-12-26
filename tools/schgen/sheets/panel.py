"""Sheet 7: interface to the I/O panel board (hardware/GPR-IO).

The ESP32-S3 and the operator controls -- status LED, buzzer, POWER / SCAN / MARK -- used to sit on
this board. They now live on a separate panel board that mounts under the enclosure lid, where the
buttons reach the panel they are pressed through and the Wi-Fi antenna is 25 mm further from the
cart's metalwork. All that is left here is the connector, the series terminations on the lines this
board drives, and the two-wire tail of the soft-power button.

**The cable carries a 15.6 MHz SPI bus**, so the pinout is strict: odd pins are power and ground,
even pins are signals. Every signal therefore has a ground conductor beside it the whole way down
the ribbon, which is what makes a 40-way IDC cable usable at that rate.

Nothing on the ribbon can hurt anything if it is damaged or mis-seated: the highest voltage is
+5V_AUX, and the two power-button wires are current-limited to 180 uA by moving the 47 k ahead of
the connector (see power.py) rather than behind the switch as it used to be.
"""
from common import Ctx
from kisch import P

# The panel connector, J701. (pin, net, shape, series terminated here?)
#
# Series resistors sit at the *driver*, so the lines this board drives are terminated here and the
# lines the panel drives are terminated over there. 33 R against a ribbon's ~100 R characteristic
# impedance damps the reflection from an unterminated far end without slowing the edge enough to
# matter at 15.6 MHz.
SIGNALS = [
    (2,  'ESP_SCK',    'output',        True),    # SPI4 from the MCU
    (4,  'ESP_MOSI',   'output',        True),
    (6,  'ESP_MISO',   'input',         False),   # driven by the ESP32: terminated on the panel
    (8,  'ESP_CS',     'output',        True),
    (10, 'ESP_HS',     'input',         False),   # handshake / data-ready from the ESP32
    (12, 'ESP_TXD',    'input',         False),   # ESP32 UART1 out
    (14, 'ESP_RXD',    'output',        True),    # ESP32 UART1 in
    (16, 'ESP_EN',     'bidirectional', False),   # slow, and RC-damped on the panel
    (18, 'NRST',       'bidirectional', False),   # ESP32 resets the MCU for OTA
    (20, 'BOOT0',      'bidirectional', False),
    (22, 'GNSS_TXD2',  'input',         True),    # from the RTK mezzanine, through this board
    (24, 'GNSS_RXD2',  'output',        False),   # RTCM3 out of the ESP32: terminated on the panel
    (26, 'LED_R',      'output',        False),   # status LED, slow
    (28, 'LED_G',      'output',        False),
    (30, 'LED_B',      'output',        False),
    (32, 'BUZZER',     'output',        False),   # TIM1 PWM, ~4 kHz
    (34, 'TRIG_N',     'bidirectional', False),   # SCAN: the panel button parallels the handle trigger
    (36, 'MARK_N',     'bidirectional', False),
    (38, 'PWR_BTN_HI', 'output',        False),   # 47 k-limited feed to the POWER button
    (40, 'PWR_BTN_LO', 'input',         False),   # its return, into the PWR_EN diode
]
# Odd pins: +3V3 twice for the ESP32's transmit bursts, +5V_AUX once for the LED anode, GND on the
# other seventeen.
RAILS = {1: '+3V3', 17: '+3V3', 27: '+5V_AUX'}


def build(project):
    c = Ctx(project, 'panel', 'I/O Panel & Wireless Interface', 700,
            comments=('ESP32-S3 and the operator controls moved to hardware/GPR-IO, a lid-mounted panel board',
                      'J701 is a 2x20 1.27 mm ribbon header: odd pins power/ground, even pins signals',
                      'SPI4 runs at 15.6 MHz down this cable - series terminated at each driver'))
    c.title('I/O PANEL & WIRELESS INTERFACE',
            'J701 -> hardware/GPR-IO: ESP32-S3 Wi-Fi/BLE, status LED, buzzer, POWER / SCAN / MARK')
    s = c.s

    X, Y = 203.2, 76.2
    j = c.ic('Connector_Generic:Conn_02x20_Odd_Even', 'IO_PANEL', (X, Y), prefix='J',
             fp='Connector_PinHeader_1.27mm:PinHeader_2x20_P1.27mm_Vertical_SMD',
             fields={'MPN': 'FTSH-120-01-L-DV-K',
                     'Note': 'mates with J101 on GPR-IO via a 40-way 1.27 mm IDC ribbon'})

    # odd column: rails and ground, to the left
    for pin in range(1, 41, 2):
        p = s.stub(j[f'Pin_{pin}'], 7.62)
        if pin in RAILS:
            c.rail(RAILS[pin], *p)
        else:
            c.gnd(*p)

    # even column: signals, to the right, with a 33 R at each line this board drives
    for pin, net, shape, terminate in SIGNALS:
        p = s.stub(j[f'Pin_{pin}'], 7.62)
        if terminate:
            r, rf = c.p.R('33', p, (1, 0), size='0402',
                          fields={'Note': 'series termination for the panel ribbon'})
            c.hl(net, s.wire(rf, (rf[0] + 10.16, rf[1])), (1, 0), shape)
        else:
            c.hl(net, s.wire(p, (p[0] + 20.32, p[1])), (1, 0), shape)

    c.note('Odd pins power and ground, even pins signals: every signal has a ground beside it '
           'the whole way down the ribbon.', (X - 63.5, Y + 40.64))
    c.note('33 R series terminations are at the driver. The panel board carries the matching '
           'four for the lines it drives.', (X - 63.5, Y + 45.72))
    c.note('Maximum on this cable is +5V_AUX. PWR_BTN_HI is limited to 180 uA by the 47 k on '
           'the power sheet, so a crushed ribbon cannot start the instrument or sink battery current.',
           (X - 63.5, Y + 50.8))
    return c
