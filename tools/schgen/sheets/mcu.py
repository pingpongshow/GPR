"""Sheet 2: STM32H723ZGT6 (LQFP-144) radar controller."""
from common import Ctx
from kisch import P

# pin -> (net, shape). Side/direction is taken from the symbol pin itself.
PINS = {
    # ---- port H / E: clock, power latch, RF switch matrix, PLL status, ESP32 SPI link
    'PH0': ('CLK_25M_MCU', 'input'), 'PH1': ('PWR_HOLD', 'output'),
    'PE0': ('TXSW_V1', 'output'), 'PE1': ('TXSW_V2', 'output'),
    'PE2': ('RXSW_V1', 'output'), 'PE3': ('RXSW_V2', 'output'),
    'PE4': ('CALSW_V1', 'output'), 'PE5': ('CALSW_V2', 'output'),
    'PE7': ('DSAR_LE', 'output'),
    'PE8': ('PLLT_LD', 'input'), 'PE9': ('PLLL_LD', 'input'),
    'PE10': ('ACC_PWR_EN', 'output'), 'PE11': ('ESP_CS', 'output'),
    'PE12': ('ESP_SCK', 'output'), 'PE13': ('ESP_MISO', 'input'),
    'PE14': ('ESP_MOSI', 'output'), 'PE15': ('ESP_HS', 'input'),
    # ---- port D
    'PD0': ('ESP_EN', 'output'), 'PD1': ('SD_DET', 'input'), 'PD2': ('SD_CMD', 'bidirectional'),
    'PD3': ('TRIG_N', 'input'), 'PD4': ('MARK_N', 'input'), 'PD5': ('GNSS_RST_N', 'output'),
    'PD6': ('GNSS_RTK', 'input'), 'PD7': ('ACC_INT', 'input'),
    'PD8': ('PLLT_EN', 'output'), 'PD9': ('PLLL_EN', 'output'), 'PD10': ('RF_EN', 'output'),
    'PD11': ('MIX_EN', 'output'), 'PD12': ('CHG_INT_N', 'input'), 'PD13': ('PD_INT_N', 'input'),
    'PD14': ('TXAMP_PD_MCU', 'local'), 'PD15': ('LNA_PD', 'output'),
    # ---- ports A/B/C
    'PA0': ('GNSS_PPS', 'input'), 'PA1': ('GNSS_EXTINT', 'output'), 'PA2': ('GNSS_RXD', 'output'),
    'PA3': ('GNSS_TXD', 'input'), 'PA4': ('PLLT_LE', 'output'), 'PA6': ('PLLL_LE', 'output'),
    'PA8': ('BUZZER', 'output'), 'PA9': ('ESP_RXD', 'output'), 'PA10': ('ESP_TXD', 'input'),
    'PA11': ('USB_DM', 'bidirectional'), 'PA12': ('USB_DP', 'bidirectional'),
    'PA15(JTDI)': ('LED_R', 'output'), 'PB0': ('ADC_MEAS_N', 'input'), 'PB1': ('ADC_MEAS_P', 'input'),
    'PB2': ('DSAT_LE', 'output'), 'PB4(NJTRST)': ('LED_G', 'output'), 'PB5': ('LED_B', 'output'),
    'PB6': ('SYS_SCL', 'bidirectional'), 'PB7': ('SYS_SDA', 'bidirectional'),
    'PB8': ('IMU_INT1', 'input'), 'PB9': ('MAG_DRDY', 'input'), 'PB10': ('ACC_SCL', 'bidirectional'),
    'PB11': ('ACC_SDA', 'bidirectional'), 'PB12': ('IMU_CS', 'output'), 'PB13': ('IMU_SCK', 'output'),
    'PB14': ('IMU_MISO', 'input'), 'PB15': ('IMU_MOSI', 'output'), 'PC0': ('VBAT_SENSE', 'input'),
    'PC1': ('ENC_PWR_EN', 'output'), 'PC2_C': ('EXP_AIN0', 'input'), 'PC3_C': ('EXP_AIN1', 'input'),
    'PC4': ('ADC_REF_P', 'input'), 'PC5': ('ADC_REF_N', 'input'),
    'PC6': ('ENC_A', 'input'), 'PC7': ('ENC_B', 'input'), 'PC8': ('SD_D0', 'bidirectional'),
    'PC9': ('SD_D1', 'bidirectional'), 'PC10': ('SD_D2', 'bidirectional'), 'PC11': ('SD_D3', 'bidirectional'),
    'PC12': ('SD_CLK', 'output'), 'PC13': ('PWR_BTN', 'input'),
    # ---- port F (LQFP-144 only): OCTOSPIM port 2 memory add-on, expansion SPI5 / I2C4, sync input
    'PF0': ('OSPI_IO0', 'bidirectional'), 'PF1': ('OSPI_IO1', 'bidirectional'),
    'PF2': ('OSPI_IO2', 'bidirectional'), 'PF3': ('OSPI_IO3', 'bidirectional'),
    'PF5': ('EXP_IO2', 'bidirectional'), 'PF6': ('EXP_CS0', 'output'), 'PF7': ('EXP_SCK', 'output'),
    'PF8': ('EXP_MISO', 'input'), 'PF9': ('EXP_MOSI', 'output'), 'PF10': ('EXP_CS1', 'output'),
    'PF11': ('SYNC_IN', 'input'), 'PF12': ('EXP_IO0', 'bidirectional'), 'PF13': ('EXP_IO1', 'bidirectional'),
    'PF14': ('EXP_SCL', 'bidirectional'), 'PF15': ('EXP_SDA', 'bidirectional'),
    # ---- port G (LQFP-144 only): memory add-on, expansion UART6 / GPIO, sync output, reference-clock control
    'PG0': ('OSPI_IO4', 'bidirectional'), 'PG1': ('OSPI_IO5', 'bidirectional'),
    'PG2': ('CLK_OUT_EN_N', 'output'), 'PG3': ('EXP_PWR_EN', 'output'), 'PG4': ('EXP_IO3', 'bidirectional'),
    'PG5': ('CLK_SEL', 'output'), 'PG6': ('EXP_IO4', 'bidirectional'), 'PG7': ('EXP_IO5', 'bidirectional'),
    'PG8': ('CLK_EXT_MON', 'input'), 'PG9': ('EXP_RX', 'input'),
    'PG10': ('OSPI_IO6', 'bidirectional'), 'PG11': ('OSPI_IO7', 'bidirectional'),
    'PG12': ('OSPI_NCS', 'output'), 'PG13': ('SYNC_OUT', 'output'), 'PG14': ('EXP_TX', 'output'),
    'PG15': ('OSPI_DQS', 'bidirectional'),
}


def build(project):
    c = Ctx(project, 'mcu', 'MCU - STM32H723ZGT6', 200, paper='A2',
            comments=('550 MHz Cortex-M7 LQFP-144, LDO supply mode (no SMPS on H723), HSE bypass from reference mux',
                      'ADC1 ch4 (REF) + ADC2 ch5 (MEAS) dual simultaneous, 16-bit, 2 MSPS',
                      'SPI1 = RF bus, SPI2 = IMU, SPI4 = ESP32, SPI5/I2C4/USART6 = expansion, OCTOSPIM P2 = memory add-on'))
    c.title('MCU - STM32H723ZGT6', 'Radar sequencer, DSP (FFT/calibration), sensor fusion front-end, SD logging, '
            'expansion / memory add-on host')
    s = c.s
    X, Y = 254.0, 210.82
    u = c.ic('MCU_ST_STM32H7:STM32H723ZGTx', 'STM32H723ZGT6', (X, Y), fp='Package_QFP:LQFP-144_20x20mm_P0.5mm',
             fields={'MPN': 'STM32H723ZGT6', 'Manufacturer': 'STMicroelectronics'})
    for pin, (net, shape) in PINS.items():
        stub = s.stub(u[pin], 7.62)
        if shape == 'local':          # net does not leave this sheet (e.g. into the deadman gates)
            c.lbl(net, stub, u[pin].out)
        else:
            c.hl(net, stub, u[pin].out, shape)
    # RF SPI bus: 330R source series (also limits back-powering of unpowered PLL/DSA)
    for pin, net in (('PA5', 'RF_SCK'), ('PA7', 'RF_MOSI')):
        r, f = c.p.R('330', s.stub(u[pin], 33.02), (1, 0))
        c.hl(net, s.wire(f, (f[0] + 2.54, f[1])), (1, 0), 'output')
    # OCTOSPI clock to the memory add-on header: 22R source termination at the MCU
    r, f = c.p.R('22', s.stub(u['PF4'], 33.02), (-1, 0), size='0402')
    c.hl('OSPI_CLK', s.wire(f, (f[0] - 2.54, f[1])), (-1, 0), 'output')
    # PDR_ON high = internal power-down reset enabled
    s.power('+3V3', s.stub(u['PDR_ON'], 7.62), (-1, 0))
    # ---------------- hardware deadman gate: TX_RF_GATE = NOR(TX_EN_N, TRIG_N)
    gx, gy = X - 106.68, u['PE6'][1] + 2.54
    gate = c.ic('74xGxx:74LVC1G02', 'SN74LVC1G02DBVR', (gx, gy), fp='Package_TO_SOT_SMD:SOT-23-5',
                fields={'MPN': 'SN74LVC1G02DBVR'}, mirror='y')
    c.rail('+3V3', *s.stub(gate['VCC'], 2.54))
    c.pin_gnd(gate['GND'])
    gb = P(gx - 20.32, gy - 20.32)
    c.rail('+3V3', *gb)
    c.p.decap_row(gb, ['100n'], pitch=7.62, sizes=['0402'])
    # input 1 <- PE6 (TX_EN_N, active low) with 10k pull-up: TX disabled while MCU is in reset
    pe6 = u['PE6']
    k = P(gate['1'][0] + 12.7, pe6[1])
    kk = P(k[0] + 7.62, pe6[1])
    s.wire(pe6, kk)
    s.wire(kk, k)
    s.wire(k, gate['1'])
    pr, prt = c.p.R('10k', kk, (0, -1), size='0402')
    c.rail('+3V3', *prt)
    s.junction(kk)
    # input 2 <- SCAN trigger (active low, from I/O sheet)
    c.hl('TRIG_N', s.stub(gate['2'], 10.16), (1, 0), 'input')
    r, rf = c.p.R('1k', s.stub(gate['4'], 2.54), (-1, 0))
    c.hl('TX_RF_GATE', s.wire(rf, (rf[0] - 5.08, rf[1])), (-1, 0), 'output')
    c.note('Deadman: RF only while MCU asserts TX_EN_N=0 AND SCAN held (TRIG_N=0)', (gx - 30.48, gy + 17.78))
    # ---------------- second deadman leg: the PA power-down
    # PDB_RF alone is not an interlock. The ADF4351 datasheet specifies -40 dBm still present at
    # the output with the mute asserted, and nowhere states that the pin overrides the software
    # enable bits - so the regulatory claim cannot rest on it. The TRF37A73's PWDN is active high
    # with a 10k pull-up, so OR-ing the MCU's request with TRIG_N powers the amplifier down
    # whenever the trigger is released, in hardware, whatever the firmware is doing.
    ox, oy = gx, gy + 38.1
    org = c.ic('74xGxx:74LVC1G32', 'SN74LVC1G32DBVR', (ox, oy), fp='Package_TO_SOT_SMD:SOT-23-5',
               fields={'MPN': 'SN74LVC1G32DBVR', 'Note': 'PA power-down = TXAMP_PD_MCU OR TRIG_N'},
               mirror='y')
    c.rail('+3V3', *s.stub(org['VCC'], 2.54))
    c.pin_gnd(org['GND'])
    ob = P(ox - 20.32, oy - 12.7)
    c.rail('+3V3', *ob)
    c.p.decap_row(ob, ['100n'], pitch=7.62, sizes=['0402'])
    c.lbl('TXAMP_PD_MCU', s.stub(org['1'], 12.7), (1, 0))
    c.hl('TRIG_N', s.stub(org['2'], 17.78), (1, 0), 'input')
    c.hl('TXAMP_PD', s.stub(org['4'], 7.62), (-1, 0), 'output')
    c.note('PA off unless the MCU asks AND the trigger is held - the interlock PDB_RF cannot be.',
           (ox - 30.48, oy + 12.7))
    # ---------------- supplies (top)
    vb = u['VBAT']
    t = s.wire(vb, (vb[0], vb[1] - 5.08), (vb[0] - 12.7, vb[1] - 5.08))
    c.rail('+3V3_AON', *t)
    vdds = [u[n] for n in ('17', '30', '39', '52', '62', '72', '84', '108', '121', '131', '144', '95')]
    yb = vdds[0][1] - 5.08
    for p in vdds:
        s.wire(p, (p[0], yb))
    s.wire((vdds[0][0], yb), (vdds[-1][0], yb))
    for p in vdds[1:-1]:
        s.junction((p[0], yb))
    c.rail('+3V3', *s.wire((vdds[5][0], yb), (vdds[5][0], yb - 2.54)))
    va = u['VDDA']
    c.rail('+3V3A', *s.wire(va, (va[0], va[1] - 5.08), (va[0] + 12.7, va[1] - 5.08)))
    # VREF+ from +3V3A
    vr = s.stub(u['VREF+'], 7.62)
    s.power('+3V3A', vr, (-1, 0))
    # grounds
    c.gnd_bus([u['16'], u['VSSA']], y_extra=2.54)
    # VCAP
    for pin in (u['71'], u['106']):
        e = s.stub(pin, 15.24 if pin == u['71'] else 5.08)
        c.vcap(e[0], e[1], '2.2u', size='0805')
    c.note('VCAP: 2.2 uF X7R, ESR < 100 mOhm, one per pin', (X - 71.12, Y + 101.6))
    # ---------------- decoupling banks (place at pins)
    bank = [('+3V3', ['100n'] * 12 + ['4.7u', '1u'],
             'VDD 17/30/39/52/62/72/84/108/121/131/144 + VDD33USB 95: 100n each, 4.7u bulk, 1u at VDD33USB'),
            ('+3V3A', ['1u', '100n', '1u', '100n'], 'VDDA (33) and VREF+ (32): 1u+100n each'),
            ('+3V3_AON', ['100n'], 'VBAT (6)')]
    by = 38.1
    bx = 60.96
    for net, vals, txt in bank:
        c.rail(net, bx, by)
        end = c.p.decap_row((bx, by), vals, pitch=10.16, sizes=['0402' if v in ('100n',) else '0805' for v in vals])
        c.note(txt, (bx, by + 16.51))
        bx = end[0] + 17.78
    # ---------------- reset + boot
    nr = u['NRST']
    n1 = s.wire(nr, (nr[0] - 7.62, nr[1]))
    c.p.C('100n', n1, (0, -1), size='0402', left=True)
    s.power('GND', (n1[0], n1[1] - 7.62), (0, -1))
    c.hl('NRST', s.wire(n1, (n1[0] - 7.62, n1[1])), (-1, 0), 'bidirectional')
    s.junction(n1)
    bo = u['BOOT0']
    b1 = s.wire(bo, (bo[0] - 25.4, bo[1]))
    c.p.R('10k', b1, (0, 1), left=True)
    c.gnd(b1[0], b1[1] + 7.62)
    c.hl('BOOT0', s.wire(b1, (b1[0] - 2.54, b1[1])), (-1, 0), 'input')
    s.junction(b1)
    # ---------------- SWD header (Cortex 10-pin 1.27 mm)
    j = c.ic('Connector_Generic:Conn_02x05_Odd_Even', 'SWD', (X + 91.44, Y - 99.06), prefix='J',
             fp='Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical_SMD',
             fields={'Note': 'ARM Cortex 10-pin debug (Tag-Connect TC2050 alternative)'})
    c.rail('+3V3', *s.stub(j['Pin_1'], 5.08))
    for pn in ('Pin_3', 'Pin_5', 'Pin_9'):
        s.power('GND', s.stub(j[pn], 2.54), (-1, 0))
    s.no_connect(j['Pin_7'])
    s.no_connect(j['Pin_8'])
    c.rt(u['PA13(JTMS'], j['Pin_2'])
    c.rt(u['PA14(JTCK'], j['Pin_4'])
    c.rt(u['PB3(JTDO'], j['Pin_6'])
    c.hl('NRST', s.stub(j['Pin_10'], 5.08), (1, 0), 'bidirectional')
    # ---------------- LSE 32.768 kHz
    x14, x15 = u['PC14'], u['PC15']
    yc = x15[1] + 12.7
    # run clear of the port-D label column before turning down
    k14 = s.wire(x14, (x14[0] + 45.72, x14[1]), (x14[0] + 45.72, yc))
    k15 = s.wire(x15, (x15[0] + 38.1, x15[1]), (x15[0] + 38.1, yc))
    xt = c.ic('Device:Crystal', '32.768kHz', ((k14[0] + k15[0]) / 2, yc), prefix='Y',
              fp='Crystal:Crystal_SMD_3215-2Pin_3.2x1.5mm',
              fields={'MPN': 'ABS07-32.768KHZ-7 (7 pF CL)'})
    s.wire(k15, xt['1'])
    s.wire(xt['2'], k14)
    for k in (k15, k14):
        c.vcap(k[0], k[1], '10p', size='0402')
        s.junction(k)
    c.note('LSE: RTC for log timestamps when no GNSS fix (VBAT from +3V3_AON)', (X + 38.1, Y + 101.6))
    return c
