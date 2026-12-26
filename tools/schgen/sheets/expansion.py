"""Sheet 11: expansion - array / cart connector, sync & PPS I/O, external reference clock in/out,
switched accessory power, memory add-on (OCTOSPI) header.

Datasheet references
  TPS2596 (TPS259621)  SLVSET8A  pin functions, ILM table (909R = 1.0 A), OVCSEL open = 13.8 V clamp
  TLV3501              SBOS321   SHDN low = enabled, 4.5 ns, internal 6 mV hysteresis
  TPD4E05U06           SLVSBB0   4-channel 0.5 pF ESD, flow-through NC pins
"""
from common import Ctx
from kisch import P
from parts import FP

ESD = ('Diode:ESD9B5.0ST5G', 'Diode_SMD:D_SOD-923')

# expansion connector (2x14, 1.27 mm, keyed): pin -> (local net at the connector, series part, MCU-side net, shape)
#   series part: 'R33' = 33R source / ESD-isolation resistor to the MCU net; None = power, ground or buffered
EXP_PINS = {
    1: ('VSYS_EXP', None), 2: ('VSYS_EXP', None),
    3: ('+3V3_EXP', None), 4: ('GND', None),
    5: ('X_SCK', ('R33', 'EXP_SCK', 'output')), 6: ('X_MISO', ('R33', 'EXP_MISO', 'input')),
    7: ('X_MOSI', ('R33', 'EXP_MOSI', 'output')), 8: ('X_RX', ('R33', 'EXP_RX', 'input')),
    9: ('X_CS0', ('R33', 'EXP_CS0', 'output')), 10: ('X_TX', ('R33', 'EXP_TX', 'output')),
    11: ('X_CS1', ('R33', 'EXP_CS1', 'output')), 12: ('GND', None),
    13: ('X_SCL', ('R33', 'EXP_SCL', 'bidirectional')), 14: ('X_SDA', ('R33', 'EXP_SDA', 'bidirectional')),
    15: ('GND', None), 16: ('GND', None),
    17: ('X_IO0', ('R33', 'EXP_IO0', 'bidirectional')), 18: ('X_IO1', ('R33', 'EXP_IO1', 'bidirectional')),
    19: ('X_IO2', ('R33', 'EXP_IO2', 'bidirectional')), 20: ('X_IO3', ('R33', 'EXP_IO3', 'bidirectional')),
    21: ('X_IO4', ('R33', 'EXP_IO4', 'bidirectional')), 22: ('X_IO5', ('R33', 'EXP_IO5', 'bidirectional')),
    23: ('X_SYNC_OUT', None), 24: ('X_SYNC_IN', None),
    25: ('X_PPS_OUT', None), 26: ('GND', None),
    27: ('X_AIN0', None), 28: ('X_AIN1', None),
}
ESD_NETS = ['X_SCK', 'X_MISO', 'X_MOSI', 'X_RX', 'X_CS0', 'X_TX', 'X_CS1', 'X_SCL', 'X_SDA', 'X_IO0', 'X_IO1',
            'X_IO2', 'X_IO3', 'X_IO4', 'X_IO5', 'X_SYNC_OUT', 'X_SYNC_IN', 'X_PPS_OUT', 'X_AIN0', 'X_AIN1']


def connector(c):
    s = c.s
    X, Y = 71.12, 101.6
    j = c.ic('Connector_Generic:Conn_02x14_Odd_Even', 'EXPANSION', (X, Y), prefix='J',
             fp='Connector_PinHeader_1.27mm:PinHeader_2x14_P1.27mm_Vertical_SMD',
             fields={'MPN': 'Samtec FTSH-114-01-L-DV-K', 'Note': 'keyed 2x14 1.27 mm; array / cart / accessory bus'})
    for pin, (net, _) in EXP_PINS.items():
        pp = j[f'Pin_{pin}']
        if net == 'GND':
            s.power('GND', s.stub(pp, 5.08), pp.out)
        elif net in ('VSYS_EXP', '+3V3_EXP'):
            s.power(net, s.stub(pp, 5.08), pp.out)
        else:
            c.lbl(net, s.stub(pp, 20.32), pp.out)     # labels clear of the power symbols on adjacent rows
    c.note('Pin map: 1-2 VSYS_EXP (1 A eFuse), 3 +3V3_EXP (300 mA), SPI5 5-11, UART6 8/10, I2C4 13/14,',
           (X - 38.1, Y + 38.1))
    c.note('GPIO 17-22 (PF12/PF13/PF5/PG4/PG6/PG7), SYNC out/in 23/24, PPS out 25, ADC3 AIN 27/28 (0-3.3 V)',
           (X - 38.1, Y + 40.64))


def series_column(c):
    """MCU nets -> 33R -> connector-side nets, one row per signal."""
    s = c.s
    x0, y0, pitch = 157.48, 60.96, 7.62
    rows = [(net, ser) for net, ser in EXP_PINS.values() if ser]
    for i, (xnet, (_, mnet, shape)) in enumerate(rows):
        y = y0 + i * pitch
        a = P(x0, y)
        r, rf = c.p.R('33', a, (1, 0), size='0402')
        c.lbl(xnet, s.wire(rf, (rf[0] + 5.08, rf[1])), (1, 0))
        c.hl(mnet, s.wire(a, (a[0] - 5.08, a[1])), (-1, 0), shape)
    c.note('33R series at the connector side of the MCU: edge-rate control + ESD current limit', (x0 - 25.4, y0 - 7.62))
    # I2C4 pull-ups
    bx, by = x0 - 17.78, y0 + len(rows) * pitch + 7.62
    c.rail('+3V3', bx, by)
    s.wire((bx, by), (bx + 15.24, by))
    for i, net in enumerate(('EXP_SCL', 'EXP_SDA')):
        x = bx + 7.62 * (i + 1)
        rr, rb_ = c.p.R('4.7k', (x, by), (0, 1), size='0402')
        c.hl(net, s.wire(rb_, (rb_[0], rb_[1] + 2.54)), (0, 1), 'bidirectional')
    s.junction((bx + 7.62, by))
    c.note('I2C4 pull-ups', (bx, by - 3.81))
    # analog inputs: 1k + 10n anti-alias / protection at the ADC3 pins
    ay = by + 22.86
    for i, (xnet, mnet) in enumerate((('X_AIN0', 'EXP_AIN0'), ('X_AIN1', 'EXP_AIN1'))):
        y = ay + i * 12.7
        c.lbl(xnet, s.wire((x0 + 17.78, y), (x0 + 22.86, y)), (1, 0))
        r, rf = c.p.R('1k', P(x0 + 17.78, y), (-1, 0), size='0402')
        n = s.wire(rf, (rf[0] - 5.08, rf[1]))
        c.vcap(n[0], n[1], '10n', size='0402')
        c.hl(mnet, s.wire(n, (n[0] - 12.7, n[1])), (-1, 0), 'input')
        s.junction(n)
    c.note('AIN: 1k + 10n (16 kHz) into ADC3 INP0/INP1 (PC2_C / PC3_C)', (x0 - 25.4, ay + 22.86))


def esd_bank(c):
    s = c.s
    x0, y0 = 264.16, 63.5
    for k in range(5):
        u = c.ic('Power_Protection:TPD4E05U06DQA', 'TPD4E05U06DQAR', (x0, y0 + k * 33.02),
                 fp='Package_SON:USON-10_2.5x1.0mm_P0.5mm', fields={'MPN': 'TPD4E05U06DQAR'})
        nets = ESD_NETS[4 * k:4 * k + 4]
        for pin, net in zip(('D1+', 'D1-', 'D2+', 'D2-'), nets):
            pp = u[pin]
            c.lbl(net, s.stub(pp, 5.08), pp.out)
        for pin in ('6', '7', '9', '10'):
            s.no_connect(u[pin])
        c.pin_gnd(u['GND'])
    c.note('ESD at the connector: TPD4E05U06 (0.5 pF, IEC 61000-4-2 +/-12 kV contact)', (x0 - 20.32, y0 - 10.16))


def power_switches(c):
    s = c.s
    # ---- VSYS_EXP: TPS259621 eFuse, 1.0 A limit (RILM 909R), 13.8 V OV clamp (OVCSEL open), auto-retry
    X, Y = 391.16, 71.12
    u = c.ic('Power_Management:TPS2596xx', 'TPS259621DDAR', (X, Y), fp='Package_SO:TI_SO-PowerPAD-8_ThermalVias',
             fields={'MPN': 'TPS259621DDAR', 'Manufacturer': 'Texas Instruments'})
    vi = s.stub(u['VIN'], 10.16)
    c.rail('VSYS', *vi)
    ci, cif = c.p.C('1u', s.wire(vi, (vi[0] - 7.62, vi[1])), (0, 1), size='0805', left=True, fields={'Note': '25 V'})
    c.gnd(*cif)
    s.junction(vi)
    en = s.stub(u['EN/UVLO'], 20.32)
    ren, renf = c.p.R('100k', en, (0, 1), size='0402', left=True)
    c.gnd(*renf)
    c.hl('EXP_PWR_EN', s.wire(en, (en[0] - 10.16, en[1])), (-1, 0), 'input')
    s.junction(en)
    s.no_connect(u['OVLO/OVCSEL'])
    dv = s.stub(u['dV/dT'], 5.08)
    cdv, cdvf = c.p.C('3.3n', dv, (0, 1), size='0402', left=True, fields={'Note': 'slew ~13 V/ms'})
    c.gnd(*cdvf)
    c.pin_gnd(u['GND'])
    il = s.stub(u['ILM'], 5.08)
    rl, rlf = c.p.R('909', il, (0, 1), size='0402', fields={'Note': '1 %: 1.0 A limit'})
    c.gnd(*rlf)
    s.no_connect(u['~{FLT}'])
    vo = s.stub(u['OUT'], 12.7)
    c.rail('VSYS_EXP', *vo)
    co, cof = c.p.C('10u', s.wire(vo, (vo[0] + 7.62, vo[1])), (0, 1), size='1206', fields={'Note': '25 V'})
    c.gnd(*cof)
    s.junction(vo)
    c.note('VSYS_EXP: 7-8.4 V, 1.0 A current limit, 13.8 V OV clamp, thermal auto-retry', (X - 22.86, Y + 22.86))
    # ---- +3V3_EXP: TPS22919 load switch (same enable), quick output discharge
    X2, Y2 = 391.16, 124.46
    ls = c.ic('Power_Management:TPS22919DCK', 'TPS22919DCKR', (X2, Y2), fp='Package_TO_SOT_SMD:SOT-363_SC-70-6',
              fields={'MPN': 'TPS22919DCKR', 'Note': 'load switch, quick discharge'})
    a = s.stub(ls['IN'], 7.62)
    c.rail('+3V3', *a)
    ci2 = c.vcap(a[0] - 7.62, a[1], '1u')
    s.wire(a, ci2)
    s.junction(a)
    c.hl('EXP_PWR_EN', s.stub(ls['ON'], 25.4), (-1, 0), 'input')
    c.pin_gnd(ls['GND'])
    o = s.stub(ls['OUT'], 10.16)
    c.rail('+3V3_EXP', *o)
    co2 = c.vcap(o[0] + 7.62, o[1], '1u')
    s.wire(o, co2)
    s.junction(o)
    rq, rqf = c.p.R('100', ls['QOD'], (1, 0), size='0402', fields={'Note': 'quick output discharge'})
    s.power('+3V3_EXP', rqf, (1, 0))
    c.note('+3V3_EXP: budget 300 mA from the +3V3 buck', (X2 - 22.86, Y2 + 17.78))


def buffers(c):
    """SYNC_OUT and PPS_OUT line drivers, SYNC_IN Schmitt receiver (5 V tolerant)."""
    s = c.s
    X = 406.4
    for k, (src, xnet, note) in enumerate((('SYNC_OUT', 'X_SYNC_OUT', 'TIM23_CH2 sweep-start pulse'),
                                            ('GNSS_PPS', 'X_PPS_OUT', 'ZED-F9P time pulse'))):
        Y = 182.88 + k * 33.02
        b = c.ic('74xGxx:74LVC1G125', 'SN74LVC1G125DBVR', (X, Y), fp='Package_TO_SOT_SMD:SOT-23-5',
                 fields={'MPN': 'SN74LVC1G125DBVR'})
        c.hl(src, s.stub(b['2'], 10.16), (-1, 0), 'input')
        oe = s.stub(b['1'], 2.54)
        s.power('GND', oe, (1, 0))
        v = s.stub(b['VCC'], 2.54)
        c.rail('+3V3', *v)
        cv = c.vcap(v[0] - 7.62, v[1], '100n', size='0402')
        s.wire(v, cv)
        s.junction(v)
        c.pin_gnd(b['GND'])
        r, rf = c.p.R('33', s.stub(b['4'], 2.54), (1, 0), size='0402')
        c.lbl(xnet, s.wire(rf, (rf[0] + 5.08, rf[1])), (1, 0))
        c.note(f'{xnet[2:]}: {note}, 24 mA drive, 33R back-termination', (X - 20.32, Y + 15.24))
    # SYNC_IN: 1k + clamp (ESD bank) + 10k pull-up (open-collector friendly) + 100p -> 74LVC1G17 -> TIM24_CH1
    Y = 250.19
    b = c.ic('74xGxx:74LVC1G17', 'SN74LVC1G17DBVR', (X, Y), fp='Package_TO_SOT_SMD:SOT-23-5',
             fields={'MPN': 'SN74LVC1G17DBVR'}, mirror='y')
    c.hl('SYNC_IN', s.stub(b['4'], 10.16), (-1, 0), 'output')
    v = s.stub(b['VCC'], 2.54)
    c.rail('+3V3', *v)
    cv = c.vcap(v[0] + 7.62, v[1], '100n', size='0402')
    s.wire(v, cv)
    s.junction(v)
    c.pin_gnd(b['GND'])
    n = s.stub(b['2'], 7.62)
    cn, cnf = c.p.C('100p', n, (0, 1), size='0402')
    c.gnd(*cnf)
    n2 = s.wire(n, (n[0] + 7.62, n[1]))
    pu, puf = c.p.R('10k', n2, (0, -1), size='0402')
    c.rail('+3V3', *puf)
    r, rf = c.p.R('1k', s.wire(n2, (n2[0] + 5.08, n2[1])), (1, 0), size='0402')
    c.lbl('X_SYNC_IN', s.wire(rf, (rf[0] + 5.08, rf[1])), (1, 0))
    s.junction(n)
    s.junction(n2)
    c.note('SYNC_IN: 3.3/5 V or open-collector, active edge programmable, 100 ns filter', (X - 20.32, Y + 17.78))


def ref_clock(c):
    """External 10/25 MHz reference in (sine or square, 50 ohm) -> TLV3501 squarer -> CLK_EXT (to the synth
    sheet mux) + CLK_EXT_MON (TIM8_ETR frequency check). Buffered reference out on a second SMA."""
    s = c.s
    X, Y = 45.72, 294.64
    jin = c.ic('Connector:Conn_Coaxial', 'CLK_IN', (X, Y), prefix='J', fp=FP['SMA_EDGE'], mirror='y',
               fields={'MPN': 'Amphenol RF 132289', 'Note': '10 or 25 MHz reference, 0 to +13 dBm'})
    c.gnd(*s.stub(jin['Ext'], 2.54))
    a = s.stub(jin['In'], 10.16)
    rt, rtf = c.p.R('49.9', a, (0, 1), size='0402', left=True, fields={'Note': '1 %, 50 ohm termination'})
    c.gnd(*rtf)
    a2 = s.wire(a, (a[0] + 7.62, a[1]))
    d, df = c.p.D(ESD[0], 'ESD9B5.0ST5G', a2, (0, 1), ESD[1])
    c.gnd(*df)
    cc, ccf = c.p.C('100n', s.wire(a2, (a2[0] + 5.08, a2[1])), (1, 0), size='0402', fields={'Note': 'AC coupling'})
    s.junction(a)
    s.junction(a2)
    cx = ccf[0] + 50.8
    cmp_ = c.ic('Comparator:TLV3501AIDBV', 'TLV3501AIDBVR', (cx, Y + 2.54), fp='Package_TO_SOT_SMD:SOT-23-6',
                fields={'MPN': 'TLV3501AIDBVR', 'Manufacturer': 'Texas Instruments'})
    s.wire(ccf, cmp_['+'])
    bn2 = P(cx - 33.02, Y)
    bn = P(cx - 22.86, Y)
    roff, rofff = c.p.R('1M', bn2, (0, 1), size='0402', left=True, fields={'Note': 'offset: idles low, no input'})
    c.gnd(*rofff)
    rb, rbf = c.p.R('10k', bn, (0, 1), size='0402', left=True, fields={'Note': 'input bias'})
    c.lbl('CLK_VMID', rbf, (0, 1))
    s.junction(bn)
    s.junction(bn2)
    nm = s.wire(cmp_['-'], (cmp_['-'][0] - 2.54, cmp_['-'][1]), (cmp_['-'][0] - 2.54, cmp_['-'][1] + 7.62))
    c.lbl('CLK_VMID', nm, (0, 1))
    v = s.stub(cmp_['V+'], 2.54)
    c.rail('+3V3_CLK', *v)
    cv = c.vcap(v[0] - 7.62, v[1], '100n', size='0402')
    s.wire(v, cv)
    s.junction(v)
    g1 = s.stub(cmp_['V-'], 2.54)
    g2 = s.stub(cmp_['SHDN'], 2.54)
    s.wire(g1, g2)
    c.gnd(*g2)
    o = s.stub(cmp_['5'], 5.08)
    r33, r33f = c.p.R('33', o, (1, 0), size='0402')
    c.hl('CLK_EXT', s.wire(r33f, (r33f[0] + 5.08, r33f[1])), (1, 0), 'output')
    o2 = s.wire(o, (o[0], o[1] + 7.62))
    r100, r100f = c.p.R('100', o2, (1, 0), size='0402')
    c.hl('CLK_EXT_MON', s.wire(r100f, (r100f[0] + 5.08, r100f[1])), (1, 0), 'output')
    s.junction(o)
    # mid-supply reference (IN- and input bias)
    dx, dy = cx - 50.8, Y + 22.86
    c.rail('+3V3_CLK', dx, dy)
    r1, m = c.p.R('10k', P(dx, dy), (0, 1), size='0402', left=True)
    r2, r2f = c.p.R('10k', m, (0, 1), size='0402', left=True)
    c.gnd(*r2f)
    m2 = s.wire(m, (m[0] + 7.62, m[1]))
    c.vcap(m2[0], m2[1], '100n', size='0402')
    c.lbl('CLK_VMID', s.wire(m2, (m2[0] + 5.08, m2[1])), (1, 0))
    s.junction(m)
    s.junction(m2)
    c.note('TLV3501 (4.5 ns, 6 mV hysteresis) squares a 10/25 MHz sine >= 100 mVpp; CLK_EXT_MON lets firmware',
           (X - 20.32, Y + 48.26))
    c.note('measure the frequency on TIM8_ETR against the XO before CLK_SEL switches the reference mux.',
           (X - 20.32, Y + 50.8))
    # ---- output: CLK_REF (mux output) -> 74LVC1G125 -> 33R -> SMA
    bx, by = cx + 81.28, Y + 2.54
    b = c.ic('74xGxx:74LVC1G125', 'SN74LVC1G125DBVR', (bx, by), fp='Package_TO_SOT_SMD:SOT-23-5',
             fields={'MPN': 'SN74LVC1G125DBVR'})
    c.hl('CLK_REF', s.stub(b['2'], 10.16), (-1, 0), 'input')
    vv = s.stub(b['VCC'], 2.54)
    c.rail('+3V3_CLK', *vv)
    cvv = c.vcap(vv[0] - 7.62, vv[1], '100n', size='0402')
    s.wire(vv, cvv)
    s.junction(vv)
    c.pin_gnd(b['GND'])
    oe = s.stub(b['1'], 7.62)
    roe, roef = c.p.R('10k', oe, (0, -1), size='0402')
    c.rail('+3V3_CLK', *roef)
    c.hl('CLK_OUT_EN_N', s.wire(oe, (oe[0] + 10.16, oe[1])), (1, 0), 'input')
    s.junction(oe)
    ro, rof = c.p.R('33', s.stub(b['4'], 2.54), (1, 0), size='0402')
    n = s.wire(rof, (rof[0] + 7.62, rof[1]))
    d2, d2f = c.p.D(ESD[0], 'ESD9B5.0ST5G', n, (0, 1), ESD[1])
    c.gnd(*d2f)
    jo = c.ic('Connector:Conn_Coaxial', 'CLK_OUT', (n[0] + 12.7, n[1]), prefix='J', fp=FP['SMA_EDGE'],
              fields={'MPN': 'Amphenol RF 132289', 'Note': 'reference out, 3.3 V CMOS into 50 ohm'})
    s.wire(n, jo['In'])
    c.gnd(*s.stub(jo['Ext'], 2.54))
    s.junction(n)
    c.note('CLK_OUT: daisy-chains the reference to a second unit (coherent multi-unit arrays); off by default',
           (bx - 20.32, by + 20.32))


MEM_PINS = {1: '+3V3', 2: '+3V3', 3: 'GND', 4: 'GND', 5: 'OSPI_CLK', 6: 'GND', 7: 'OSPI_NCS', 8: 'OSPI_DQS',
            9: 'OSPI_IO0', 10: 'OSPI_IO1', 11: 'OSPI_IO2', 12: 'OSPI_IO3', 13: 'GND', 14: 'GND',
            15: 'OSPI_IO4', 16: 'OSPI_IO5', 17: 'OSPI_IO6', 18: 'OSPI_IO7', 19: 'SYS_SCL', 20: 'SYS_SDA'}


def memory_header(c):
    """Board-to-board header for an optional memory module (octal PSRAM / NOR, e.g. APS6408L + MX25UM),
    OCTOSPIM port 2 at up to ~100 MHz STR over a short stack. SYS I2C for a module ID EEPROM."""
    s = c.s
    X, Y = 469.9, 309.88
    j = c.ic('Connector_Generic:Conn_02x10_Odd_Even', 'MEM_ADDON', (X, Y), prefix='J',
             fp='Connector_PinHeader_1.27mm:PinHeader_2x10_P1.27mm_Vertical_SMD',
             fields={'MPN': 'Samtec FTSH-110-01-L-DV-K (mate: CLP-110-02-L-D)', 'Note': 'memory add-on, 1.27 mm'})
    for pin, net in MEM_PINS.items():
        pp = j[f'Pin_{pin}']
        if net in ('GND', '+3V3'):
            s.power(net, s.stub(pp, 5.08), pp.out)
        else:
            c.hl(net, s.stub(pp, 20.32), pp.out, 'bidirectional' if 'IO' in net or 'DQS' in net or 'SDA' in net
                 else ('output' if net != 'SYS_SCL' else 'bidirectional'))
    bk = P(X - 25.4, Y - 30.48)
    c.rail('+3V3', *bk)
    c.p.decap_row(bk, ['10u', '100n'], pitch=7.62, sizes=['0805', '0402'])
    c.note('Module supply +3V3 (500 mA max); module regulates 1.8 V locally if needed', (X - 38.1, Y + 22.86))
    c.note('OSPI_CLK 22R source-terminated at the MCU; keep header within 25 mm of U201', (X - 38.1, Y + 25.4))


def build(project):
    c = Ctx(project, 'expansion', 'Expansion, Sync & Reference Clock', 1100, paper='A2',
            comments=('Array / cart bus: SPI5, UART6, I2C4, 6 GPIO, 2 ADC inputs, sync in/out, PPS out, switched power',
                      'External 10/25 MHz reference in (TLV3501 squarer -> clock mux) and buffered reference out',
                      'Memory add-on header: OCTOSPIM port 2 (8-bit DTR, DQS) + SYS I2C for an ID EEPROM'))
    c.title('EXPANSION, SYNC & REFERENCE CLOCK',
            'Multi-unit arrays, carts and accessories; external reference; OCTOSPI memory add-on')
    connector(c)
    series_column(c)
    esd_bank(c)
    power_switches(c)
    buffers(c)
    ref_clock(c)
    memory_header(c)
    return c
