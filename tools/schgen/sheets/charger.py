"""Sheet 10: power input & battery - USB-C PD sink, DC input, BQ25792 buck-boost NVDC charger,
reverse-polarity protected 2S pack, BQ34Z100-R2 fuel gauge, BQ29209 cell balancer / OVP.

Datasheet references
  BQ25792     SLUSDG1C  Table 7-1 pins, Table 9-1 PROG, 9.3.5.4 two ACFET-RBFET, Figure 10-1, 10.2.2 caps / L
  STUSB4500   DS12499r7 Table 1 typical connections, Figure 10 typical schematic
  BQ34Z100-R2 SLUSF37   Table 5-1, 8.2.2.1.3 divider, 8.2.2.1.4 sense resistor, 9 power supply
  BQ29209     SLUSA52C  Figure 9 2-series configuration, 7.6 cell-balance current table
"""
from common import Ctx
from kisch import P

FET_FP = 'Package_SON:VSON-8_3.3x3.3mm_P0.65mm_NexFET'


def flag(c, p):
    s = c.s
    s.project.pwr_count += 1
    s.add('power:PWR_FLAG', f'#FLG{s.project.pwr_count:04d}', 'PWR_FLAG', p, 0)


def upright_fields(rot):
    """Ref/value above a rotated transistor, drawn horizontally (field angles are relative to the symbol)."""
    ang = (360 - rot) % 360
    return dict(ref_pos=(-3.81, -8.89, ['left'], ang), val_pos=(-3.81, -6.35, ['left'], ang))


# ------------------------------------------------------------------ USB-C + PD controller
def usb_c(c):
    s = c.s
    X, Y = 45.72, 88.9
    j = c.ic('Connector:USB_C_Receptacle_USB2.0_16P', 'USB-C', (X, Y), prefix='J',
             fp='Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal',
             fields={'MPN': 'GCT USB4105-GF-A', 'Note': 'USB PD sink 5-20 V, up to 3 A'})
    # VBUS -> TVS + HF cap -> VIN_USB
    vb = j['A4']
    v1 = s.wire(vb, (vb[0] + 2.54, vb[1]), (vb[0] + 2.54, vb[1] - 25.4), (vb[0] + 25.4, vb[1] - 25.4))
    d, df = c.p.D('Diode:SMF5V0A', 'SMF20A', v1, (0, 1), 'Diode_SMD:D_SMF',
                  fields={'MPN': 'Littelfuse SMF20A', 'Note': '20 V standoff (PD 20 V), 32 V clamp'})
    c.gnd(*df)
    v2 = s.wire(v1, (v1[0] + 10.16, v1[1]))
    c.vcap(v2[0], v2[1], '100n', size='0805')
    v3 = s.wire(v2, (v2[0] + 7.62, v2[1]))
    c.rail('VIN_USB', *v3)
    flag(c, v1)
    s.junction(v1)
    s.junction(v2)
    # D-/D+ -> USBLC6 -> MCU + charger BC1.2 detection
    esd = c.ic('Power_Protection:USBLC6-2SC6', 'USBLC6-2SC6', (X + 45.72, Y + 5.08), fp='Package_TO_SOT_SMD:SOT-23-6',
               fields={'MPN': 'USBLC6-2SC6'})
    dm1, dm2 = s.stub(j['A7'], 5.08), s.stub(j['B7'], 5.08)
    s.wire(dm1, dm2)
    dp1, dp2 = s.stub(j['A6'], 12.7), s.stub(j['B6'], 12.7)
    s.wire(dp1, dp2)
    c.rt(dm2, esd['1'])
    c.rt(dp1, esd['3'])
    c.hl('USB_DM', s.stub(esd['6'], 10.16), (1, 0), 'bidirectional')
    c.hl('USB_DP', s.stub(esd['4'], 10.16), (1, 0), 'bidirectional')
    c.rail('+3V3', *s.stub(esd['VBUS'], 2.54))
    c.pin_gnd(esd['GND'])
    for pin in ('A8', 'B8'):
        s.no_connect(j[pin])
    c.gnd(*s.stub(j['A1'], 2.54))
    c.gnd(*s.stub(j['SH'], 2.54))
    c.note('USBLC6 VBUS reference on +3V3 (VBUS reaches 20 V)', (X + 30.48, Y + 22.86))
    # ---------------- STUSB4500: CC1DB/CC2DB -> CC1/CC2 = dead-battery Rd without supply
    ux, uy = X + 106.68, Y + 63.5
    pd = c.ic('Interface_USB:STUSB4500QTR', 'STUSB4500QTR', (ux, uy),
              fp='Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm',
              fields={'MPN': 'STUSB4500QTR', 'Manufacturer': 'STMicroelectronics'})
    c.rt(j['A5'], pd['CC1'])
    c.rt(j['B5'], pd['CC2'])
    c.rtn(pd['CC1DB'], pd['CC1'])
    c.rtn(pd['CC2DB'], pd['CC2'])
    # VBUS_VS_DISCH: 470R series (datasheet: limit the 50 mA discharge current)
    r, rf = c.p.R('470', s.stub(pd['VBUS_VS_DISCH'], 5.08), (-1, 0), fields={'Note': '0.25 W'})
    s.power('VIN_USB', s.wire(rf, (rf[0] - 2.54, rf[1])), (-1, 0))
    # VDD from VBUS (dead battery) with 1 uF; VSYS from +3V3 (system on); regulator caps 1 uF
    vd = s.stub(pd['VDD'], 12.7)
    c.rail('VIN_USB', *vd)
    cv, cvf = c.p.C('1u', s.wire(vd, (vd[0] - 7.62, vd[1])), (0, 1), size='0805', left=True)
    c.gnd(*cvf)
    s.junction(vd)
    c.rail('+3V3', *s.stub(pd['VSYS'], 20.32))
    for pin, stub in (('VREG_1V2', 12.7), ('VREG_2V7', 5.08)):
        e = s.stub(pd[pin], stub)
        cc, ccf = c.p.C('1u', e, (1, 0), size='0402')
        s.power('GND', ccf, (1, 0))
    c.pin_gnd(pd['GND'])
    for pin in ('RESET', 'ADDR0', 'ADDR1'):
        s.power('GND', s.stub(pd[pin], 5.08), (-1, 0))
    c.hl('SYS_SCL', s.stub(pd['SCL'], 12.7), (-1, 0), 'bidirectional')
    c.hl('SYS_SDA', s.stub(pd['SDA'], 12.7), (-1, 0), 'bidirectional')
    c.hl('PD_INT_N', s.stub(pd['ALERT'], 12.7), (-1, 0), 'output')
    for pin in ('VBUS_EN_SNK', 'POWER_OK2', 'POWER_OK3', 'DISCH', 'A_B_SIDE', 'ATTACH', 'GPIO'):
        s.no_connect(pd[pin])
    c.note('STUSB4500 I2C 0x28. The charger ACFET1/RBFET1 pair is the VBUS power switch (VBUS_EN_SNK unused).',
           (ux - 38.1, uy + 33.02))
    c.note('NVM: PDO1 5 V / 3 A, PDO2 15 V / 3 A, PDO3 20 V / 2.25 A; firmware can re-negotiate over I2C.',
           (ux - 38.1, uy + 35.56))


# ------------------------------------------------------------------ DC jack
def dc_in(c):
    s = c.s
    X, Y = 38.1, 213.36
    jd = c.ic('Connector:Barrel_Jack_MountingPin', 'DC IN', (X, Y), prefix='J',
              fp='Connector_BarrelJack:BarrelJack_CUI_PJ-036AH-SMT_Horizontal',
              fields={'MPN': 'CUI PJ-036AH-SMT-TR', 'Note': '5.5 x 2.1 mm, centre +, 5-18 V'})
    c.gnd(*s.stub(jd['2'], 5.08))
    c.gnd(*s.stub(jd['MP'], 2.54))
    p = s.wire(jd['1'], (jd['1'][0] + 7.62, jd['1'][1]), (jd['1'][0] + 7.62, jd['1'][1] - 10.16))
    n1 = s.wire(p, (p[0] + 10.16, p[1]))
    d, df = c.p.D('Diode:SMF5V0A', 'SMF18A', n1, (0, 1), 'Diode_SMD:D_SMF',
                  fields={'MPN': 'Littelfuse SMF18A', 'Note': '18 V standoff, 29 V clamp'})
    c.gnd(*df)
    n2 = s.wire(n1, (n1[0] + 10.16, n1[1]))
    rs, rsf = c.p.R('2.2', n2, (0, 1), size='1206', fields={'Note': 'hot-plug RC snubber'})
    c.vcap(rsf[0], rsf[1], '2.2u', size='1206')
    n3 = s.wire(n2, (n2[0] + 10.16, n2[1]))
    c.vcap(n3[0], n3[1], '100n', size='0805')
    n4 = s.wire(n3, (n3[0] + 7.62, n3[1]))
    c.rail('VIN_DC', *n4)
    flag(c, p)
    for n in (n1, n2, n3):
        s.junction(n)
    c.note('DC input for cart / vehicle supply: 5-18 V; reverse-blocked by RBFET2', (X - 20.32, Y + 25.4))


# ------------------------------------------------------------------ ACFET / RBFET pairs
def fet_pair(c, x, y, vin, acdrv, name):
    """Common-source back-to-back N-FETs driven from ACDRVx (gates tied). Drains: VINx | VBUS."""
    s = c.s
    qa = c.ic('Transistor_FET:CSD17581Q3A', 'CSD17581Q3A', (x, y), rot=90, prefix='Q', fp=FET_FP,
              fields={'MPN': 'CSD17581Q3AT', 'Note': f'ACFET ({name}) 30 V 3.8 mOhm'}, **upright_fields(90))
    qb = c.ic('Transistor_FET:CSD17581Q3A', 'CSD17581Q3A', (x + 17.78, y), rot=270, mirror='x', prefix='Q',
              fp=FET_FP, fields={'MPN': 'CSD17581Q3AT', 'Note': f'RBFET ({name}) 30 V 3.8 mOhm'},
              **upright_fields(270))
    s.wire(qa['S'], qb['S'])
    gy = qa['G'][1] + 2.54
    s.wire(qa['G'], (qa['G'][0], gy))
    s.wire(qb['G'], (qb['G'][0], gy))
    mid = P((qa['G'][0] + qb['G'][0]) / 2, gy)
    s.wire((qa['G'][0], gy), (qb['G'][0], gy))
    c.lbl(acdrv, s.wire(mid, (mid[0], mid[1] + 5.08)), (0, 1))
    s.junction(mid)
    a = s.stub(qa['D'], 12.7)
    c.rail(vin, *a)
    b = s.stub(qb['D'], 12.7)
    c.rail('VBUS', *b)
    return b


# ------------------------------------------------------------------ BQ25792
def charger(c):
    s = c.s
    X, Y = 342.9, 160.02
    u = c.ic('Battery_Management:BQ25798', 'BQ25792RQMR', (X, Y), fp='Package_DFN_QFN:Texas_RQM0029A_VQFN-29_4x4mm_P0.4mm',
             fields={'MPN': 'BQ25792RQMR', 'Manufacturer': 'Texas Instruments',
                     'Note': 'pin-compatible with the BQ25798 library symbol (SLUSDG1C Table 7-1)'})
    c.pin_gnd(u['GND'])
    L = -1, 0
    # ---- left: power inputs (labels / rails on short stubs)
    s.power('VBUS', s.stub(u['VBUS'], 5.08), L)
    s.power('VIN_USB', s.stub(u['VAC1'], 5.08), L)
    c.lbl('ACDRV1', s.stub(u['ACDRV1'], 17.78), L)
    s.power('VIN_DC', s.stub(u['VAC2'], 5.08), L)
    c.lbl('ACDRV2', s.stub(u['ACDRV2'], 17.78), L)
    for pin, net, shape in (('D-', 'USB_DM', 'bidirectional'), ('D+', 'USB_DP', 'bidirectional'),
                            ('SCL', 'SYS_SCL', 'bidirectional'), ('SDA', 'SYS_SDA', 'bidirectional'),
                            ('~{INT}', 'CHG_INT_N', 'output'), ('~{QON}', 'CHG_QON_N', 'input')):
        c.hl(net, s.stub(u[pin], 5.08), L, shape)
    # /CE: 10k pull-down = charge enabled; BQ29209 OUT (cell OV) pulls it high through 22k (divider 22k/10k)
    ce = s.wire(u['~{CE}'], (u['~{CE}'][0] - 35.56, u['~{CE}'][1]))
    rce, rcef = c.p.R('10k', ce, (0, -1), size='0402')
    s.power('GND', rcef, (0, -1))
    r22, r22f = c.p.R('22k', ce, (-1, 0), size='0402')
    c.lbl('BAL_OVP', s.wire(r22f, (r22f[0] - 2.54, r22f[1])), L)
    # ILIM_HIZ: REGN - 47k - pin - 100k - GND = 3.40 V -> IINDPM = (3.40 V - 1 V) / 0.8 ohm = 3.0 A
    il = s.wire(u['ILIM_HIZ'], (u['ILIM_HIZ'][0] - 33.02, u['ILIM_HIZ'][1]))
    rb, rbf = c.p.R('100k', il, (0, 1), size='0402')
    c.gnd(*rbf)
    ra, raf = c.p.R('47k', il, (-1, 0), size='0402')
    c.lbl('CHG_REGN', s.wire(raf, (raf[0] - 2.54, raf[1])), L)
    # PROG: 8.2k 1 % = 750 kHz, 2S defaults (Table 9-1)
    rp, rpf = c.p.R('8.2k', s.stub(u['PROG'], 5.08), L, size='0402', fields={'Note': '1 %'})
    s.power('GND', rpf, L)
    # TS: REGN - 5.23k - TS - 30.1k - GND, 103AT NTC in the pack (Figure 10-1)
    ts = s.stub(u['TS'], 5.08)
    r30, r30f = c.p.R('30.1k', ts, (0, 1), size='0402', left=True)
    c.gnd(*r30f)
    t2 = s.wire(ts, (ts[0] - 12.7, ts[1]))
    r5, r5f = c.p.R('5.23k', t2, (0, 1), size='0402', left=True)
    c.lbl('CHG_REGN', s.wire(r5f, (r5f[0], r5f[1] + 2.54)), (0, 1))
    t3 = s.wire(t2, (t2[0] - 7.62, t2[1]))
    c.lbl('BAT_NTC', s.wire(t3, (t3[0], t3[1] + 5.08)), (0, 1))
    s.junction(ts)
    s.junction(t2)
    # ---- right: switching node, bootstraps, status; rails on short stubs, banks placed separately
    R_ = 1, 0
    c.lbl('CHG_PMID', s.stub(u['PMID'], 5.08), R_)
    sw1 = s.stub(u['SW1'], 17.78)
    sw2 = s.stub(u['SW2'], 17.78)
    lx = sw1[0] + 5.08
    s.wire(sw1, (lx, sw1[1]))
    l_, lf = c.p.L('2.2u', P(lx, sw1[1]), (0, 1), fp='Inductor_SMD:L_Coilcraft_XAL5030-XXX',
                   fields={'MPN': 'Coilcraft XAL5030-222MEC', 'Note': '2.2 uH (750 kHz), Isat > 7 A'})
    s.wire(lf, (lx, sw2[1]), sw2)
    b1 = s.stub(u['BTST1'], 7.62)
    cb1, cb1f = c.p.C('47n', b1, R_, size='0402', fields={'Note': 'bootstrap, >= 10 V across'})
    s.wire(cb1f, (sw1[0], cb1f[1]), sw1)
    b2 = s.stub(u['BTST2'], 7.62)
    cb2, cb2f = c.p.C('47n', b2, R_, size='0402', fields={'Note': 'bootstrap, >= 10 V across'})
    s.wire(cb2f, (sw2[0], cb2f[1]), sw2)
    s.junction(sw1)
    s.junction(sw2)
    st = s.stub(u['STAT'], 22.86)
    led, la = c.p.LED('CHG', st, R_, fields={'MPN': 'amber 0805'})
    r, rf = c.p.R('2.2k', la, R_)
    c.lbl('CHG_REGN', s.wire(rf, (rf[0] + 2.54, rf[1])), R_)
    c.lbl('CHG_REGN', s.stub(u['REGN'], 5.08), R_)
    s.power('VSYS', s.stub(u['SYS'], 5.08), R_)
    s.power('VBAT', s.stub(u['BAT'], 5.08), R_)
    cs_, csf = c.p.C('1n', s.stub(u['SDRV'], 5.08), R_, size='0402', fields={'Note': '50 V (no ship FET)'})
    s.power('GND', csf, R_)
    rbp, rbpf = c.p.R('100', s.stub(u['BATP'], 5.08), R_, size='0402', fields={'Note': 'BATP Kelvin to pack side'})
    s.power('VBAT', rbpf, R_)
    c.note('ILIM_HIZ 47k/100k from REGN = 3.40 V -> 3.0 A hardware cap; firmware sets IINDPM from the PD contract.',
           (X - 76.2, Y + 58.42))
    c.note('PROG 8.2k: 750 kHz, 2S defaults (VREG 8.4 V, ICHG 2 A, VSYSMIN 7 V). I2C 0x6B.', (X - 76.2, Y + 60.96))
    c.note('SW1/SW2 loop, PMID and SYS caps tight to the IC (SLUSDG1C 11.1).', (X - 76.2, Y + 63.5))
    return u


def charger_banks(c):
    """Decoupling banks for the charger power pins (datasheet 7-1 / 10.2.2), placed at the pins in layout."""
    s = c.s
    bx, by = 419.1, 88.9
    banks = [('VBUS', ['10u', '10u', '100n'], ['1206', '1206', '0805'], 'VBUS pins 2-3: 2x10u + 100n'),
             ('CHG_PMID', ['10u', '10u', '10u', '100n'], ['1206'] * 3 + ['0805'], 'PMID pin 29: 3x10u + 100n'),
             ('VSYS', ['10u'] * 5 + ['100n'], ['1206'] * 5 + ['0805'], 'SYS pin 25: 5x10u + 100n'),
             ('VBAT', ['10u', '10u'], ['1206', '1206'], 'BAT pins 22-23: 2x10u'),
             ('CHG_REGN', ['4.7u'], ['0805'], 'REGN pin 5: 4.7u')]
    for i, (net, vals, sizes, txt) in enumerate(banks):
        y = by + i * 27.94
        if net.startswith('CHG_'):
            c.lbl(net, P(bx, y), (-1, 0))
        else:
            c.rail(net, bx, y)
        c.p.decap_row(P(bx, y), vals, pitch=10.16, sizes=sizes)
        c.note(txt, (bx, y + 16.51))
    flag(c, P(bx + 10.16, by))


# ------------------------------------------------------------------ battery, protection, shunt
def battery(c):
    s = c.s
    X, Y = 38.1, 330.2
    jb = c.ic('Connector_Generic:Conn_01x04', 'BATTERY 2S', (X, Y), mirror='y', prefix='J',
              fp='Connector_JST:JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical',
              fields={'Note': '1:BAT+ 2:MID 3:NTC 4:BAT-  (2S Li-ion pack with protection PCB)'})
    p1 = s.stub(jb['Pin_1'], 5.08)
    fu, fuf = s.two('Device:Polyfuse', c.ref('F'), '3A hold', s.wire(p1, (p1[0], p1[1] - 25.4)), (0, -1),
                    footprint='Fuse:Fuse_1812_4532Metric', fields={'MPN': 'Littelfuse 1812L300/16GR'})
    # reverse-battery P-FET: drain = pack, source = VBAT, gate = GND. The body diode conducts first, then
    # Vgs = -VBAT enhances the channel (bidirectional: charge and discharge). A reversed pack leaves it off.
    q = c.ic('Transistor_FET:DMP3013SFV', 'DMP3013SFV', (fuf[0] + 10.16, fuf[1] + 2.54), rot=90, prefix='Q',
             fp='Package_SON:Diodes_PowerDI3333-8',
             fields={'MPN': 'DMP3013SFV-7', 'Note': 'P-ch 30 V 11 mOhm, reverse-battery FET'},
             **upright_fields(90))
    s.wire(fuf, q['D'])
    rg, rgf = c.p.R('100k', s.stub(q['G'], 2.54), (0, 1), size='0402', left=True)
    c.gnd(*rgf)
    c.rail('VBAT', *s.wire(q['S'], (q['S'][0] + 10.16, q['S'][1])))
    c.lbl('BAT_MID', s.stub(jb['Pin_2'], 15.24), (1, 0))
    c.lbl('BAT_NTC', s.stub(jb['Pin_3'], 15.24), (1, 0))
    # BAT- -> 10 mOhm Kelvin shunt -> GND
    p4 = s.stub(jb['Pin_4'], 5.08)
    bn = s.wire(p4, (p4[0], p4[1] + 12.7))
    c.lbl('BAT_N', s.wire(bn, (bn[0], bn[1] + 5.08)), (0, 1))
    sn = s.wire(bn, (bn[0] + 7.62, bn[1]))
    rsh, rshf = s.two('Device:R', c.ref('R'), '10m', sn, (1, 0), footprint='Resistor_SMD:R_2512_6332Metric',
                      fields={'MPN': 'Vishay WSL2512R0100FEA', 'Note': '1 %, 1 W; Kelvin-route SNS_P / SNS_N'})
    gn = s.wire(rshf, (rshf[0] + 7.62, rshf[1]))
    c.gnd(*gn)
    flag(c, P(gn[0] + 12.7, gn[1]))
    s.wire(gn, (gn[0] + 12.7, gn[1]))
    flag(c, P(bn[0] - 7.62, bn[1]))
    s.wire(bn, (bn[0] - 7.62, bn[1]))
    # Kelvin sense taps: net ties at the shunt pads keep SNS_P / SNS_N as separate routed nets
    for node, net in ((sn, 'SNS_P'), (gn, 'SNS_N')):
        nt, ntf = s.two('Device:NetTie_2', c.ref('NT'), 'NetTie_2', s.wire(node, (node[0], node[1] - 2.54)), (0, -1),
                        footprint='NetTie:NetTie-2_SMD_Pad0.5mm', fields={'Note': 'Kelvin tap at the shunt pad'})
        c.lbl(net, s.wire(ntf, (ntf[0], ntf[1] - 2.54)), (0, -1))
    for n in (bn, sn, gn):
        s.junction(n)
    c.note('Keyed JST-XH. The P-FET blocks a reversed pack on the power path; sense lines are resistor-limited.',
           (X - 20.32, Y + 40.64))
    c.note('Polyfuse 3 A hold: firmware limits ICHG to 2.8 A.', (X - 20.32, Y + 43.18))


# ------------------------------------------------------------------ fuel gauge
def gauge(c):
    s = c.s
    X, Y = 203.2, 332.74
    u = c.ic('GPR:BQ34Z100-R2', 'BQ34Z100PWR-R2', (X, Y), fp='Package_SO:TSSOP-14_4.4x5mm_P0.65mm',
             fields={'MPN': 'BQ34Z100PWR-R2', 'Manufacturer': 'Texas Instruments'})
    c.pin_gnd(u['VSS'])
    # REGIN from +3V3_AON (2.7-4.5 V allowed, datasheet 9) with 100n; REG25 1 uF; CE tied high
    rg = s.stub(u['REGIN'], 12.7)
    rgl = s.wire(rg, (rg[0] - 10.16, rg[1]))
    c.rail('+3V3_AON', *rgl)
    cr, crf = c.p.C('100n', P(rg[0] - 5.08, rg[1]), (0, 1), size='0402', left=True)
    c.gnd(*crf)
    s.junction((rg[0] - 5.08, rg[1]))
    r25 = s.stub(u['REG25'], 5.08)
    c25, c25f = c.p.C('1u', r25, (1, 0), size='0402')
    s.power('GND', c25f, (1, 0))
    s.power('+3V3_AON', s.stub(u['CE'], 5.08), (-1, 0))
    # battery divider 165k / 16.5k: 8.4 V -> 0.76 V; full scale (0.9 V) = 9.9 V (8.2.2.1.3)
    bt = s.stub(u['BAT'], 50.8)
    r1, r1f = c.p.R('165k', bt, (0, -1), size='0402', fields={'Note': '0.1 % 25 ppm'})
    c.rail('VBAT', *r1f)
    bt2 = s.wire(bt, (bt[0] - 7.62, bt[1]))
    r2, r2f = c.p.R('16.5k', bt2, (0, 1), size='0402', left=True, fields={'Note': '0.1 % 25 ppm'})
    c.gnd(*r2f)
    s.junction(bt)
    # SRP/SRN: 100n differential at the pins, 100R series to the Kelvin sense points
    srp, srn = u['SRP'], u['SRN']
    xc = srp[0] - 27.94
    a = s.wire(srp, (xc, srp[1]))
    yb = srp[1] + 7.62
    b = s.wire(srn, (srn[0] - 22.86, srn[1]), (srn[0] - 22.86, yb), (xc, yb))
    cf, cff = c.p.C('100n', a, (0, 1), size='0402', left=True)
    rp, rpf = c.p.R('100', s.wire(a, (a[0] - 7.62, a[1])), (-1, 0), size='0402')
    c.lbl('SNS_P', s.wire(rpf, (rpf[0] - 2.54, rpf[1])), (-1, 0))
    rn, rnf = c.p.R('100', s.wire(b, (b[0] - 7.62, b[1])), (-1, 0), size='0402')
    c.lbl('SNS_N', s.wire(rnf, (rnf[0] - 2.54, rnf[1])), (-1, 0))
    s.junction(a)
    s.junction(b)
    # on-board 103AT NTC (place at the battery connector)
    th, thf = s.two('Device:Thermistor_NTC', c.ref('TH'), '10k NTC', s.stub(u['P6/TS'], 17.78), (0, 1),
                    footprint='Resistor_SMD:R_0603_1608Metric', left=True,
                    fields={'MPN': 'Murata NCP18XH103F03RB', 'Note': 'place at the battery connector'})
    c.gnd(*thf)
    c.hl('SYS_SDA', s.stub(u['P3/SDA'], 12.7), (1, 0), 'bidirectional')
    c.hl('SYS_SCL', s.stub(u['P4/SCL'], 12.7), (1, 0), 'bidirectional')
    s.no_connect(u['P5/HDQ'])                      # HDQ unused: may float (Table 5-1)
    for pin in ('VEN', 'P1', 'P2'):                 # divider always connected; LED pins to VSS
        s.power('GND', s.stub(u[pin], 5.08), (1, 0))
    c.note('BQ34Z100-R2 I2C 0x55: VOLSEL = 1, 2 series cells, Voltage Divider 9900 mV, CC Gain/Delta 10 mOhm',
           (X - 50.8, Y + 30.48))
    c.note('Chem-ID / golden image written by firmware at first boot; SRP on the cell side of the shunt',
           (X - 50.8, Y + 33.02))


# ------------------------------------------------------------------ cell balancer / OVP
def balancer(c):
    s = c.s
    X, Y = 368.3, 335.28
    u = c.ic('GPR:BQ29209', 'BQ29209DRBR', (X, Y), fp='Package_DFN_QFN:Texas_DRB0008A',
             fields={'MPN': 'BQ29209DRBR', 'Manufacturer': 'Texas Instruments'})
    # ground = BAT_N (cell negative, cell side of the shunt) so the shunt drop does not skew cell 1
    gy = u['GND'][1] + 5.08
    s.wire(u['GND'], (u['GND'][0], gy))
    s.wire(u['EP'], (u['EP'][0], gy))
    s.wire((u['GND'][0], gy), (u['EP'][0], gy))
    c.lbl('BAT_N', s.wire((u['GND'][0], gy), (u['GND'][0], gy + 2.54)), (0, 1))
    s.junction((u['GND'][0], gy))
    # VDD: RVD 100R from VBAT, CVD 100n to BAT_N
    vd = s.stub(u['VDD'], 7.62)
    flag(c, P(vd[0] - 10.16, vd[1]))
    s.wire(vd, (vd[0] - 10.16, vd[1]))
    rv, rvf = c.p.R('100', vd, (0, -1), size='0402', left=True)
    c.rail('VBAT', *rvf)
    cvd, cvdf = c.p.C('100n', s.wire(vd, (vd[0] + 7.62, vd[1])), (0, -1), size='0402')
    c.lbl('BAT_N', cvdf, (0, -1))
    s.junction(vd)
    # pins to local nodes; the RC network is drawn as a column to the left
    c.lbl('BAL_VC2', s.stub(u['VC2'], 5.08), (-1, 0))
    c.lbl('BAL_VC1', s.stub(u['VC1'], 5.08), (-1, 0))
    rcb, rcbf = c.p.R('360', s.stub(u['VC1_CB'], 5.08), (-1, 0), size='0402', fields={'Note': 'RCB (balance)'})
    c.lbl('BAT_MID', s.wire(rcbf, (rcbf[0] - 2.54, rcbf[1])), (-1, 0))
    ccd, ccdf = c.p.C('330n', s.stub(u['CD'], 5.08), (0, 1), size='0402', left=True, fields={'Note': 'OVP delay ~3 s'})
    c.lbl('BAT_N', ccdf, (0, 1))
    s.wire(u['CB_EN'], (u['CB_EN'][0] + 5.08, u['CB_EN'][1]))
    c.lbl('BAT_N', (u['CB_EN'][0] + 5.08, u['CB_EN'][1]), (1, 0))
    c.lbl('BAL_OVP', s.stub(u['OUT'], 10.16), (1, 0))
    # column: VBAT -360R- VC2 -100n- VC1 -100n- BAT_N ; VC1 -360R- BAT_MID
    xa, ya = X - 50.8, Y - 22.86
    c.rail('VBAT', xa, ya)
    r2, n2 = c.p.R('360', P(xa, ya), (0, 1), size='0402', left=True, fields={'Note': 'RIN/RCB top cell'})
    c.lbl('BAL_VC2', s.wire(n2, (n2[0] + 5.08, n2[1])), (1, 0))
    c2, n1 = c.p.C('100n', n2, (0, 1), size='0402', left=True, fields={'Note': 'CIN'})
    c.lbl('BAL_VC1', s.wire(n1, (n1[0] + 5.08, n1[1])), (1, 0))
    r1, r1f = c.p.R('360', s.wire(n1, (n1[0] - 7.62, n1[1])), (-1, 0), size='0402', fields={'Note': 'RIN/RCB bottom cell'})
    c.lbl('BAT_MID', s.wire(r1f, (r1f[0] - 2.54, r1f[1])), (-1, 0))
    c1, c1f = c.p.C('100n', n1, (0, 1), size='0402', left=True, fields={'Note': 'CIN'})
    c.lbl('BAT_N', c1f, (0, 1))
    s.junction(n2)
    s.junction(n1)
    c.note('CB_EN low: automatic balancing above 30 mV imbalance (~6 mA with 360R). OUT high on cell OV',
           (X - 58.42, Y + 25.4))
    c.note('-> charger /CE high (hardware secondary protection). Balance current bypasses the gauge shunt.',
           (X - 58.42, Y + 27.94))


def pullups(c):
    s = c.s
    bx, by = 505.46, 43.18
    c.rail('+3V3', bx, by)
    nets = (('SYS_SCL', '4.7k'), ('SYS_SDA', '4.7k'), ('CHG_INT_N', '10k'), ('PD_INT_N', '10k'))
    s.wire((bx, by), (bx + 7.62 * len(nets), by))
    for i, (net, v) in enumerate(nets):
        x = bx + 7.62 * (i + 1)
        rr, rb_ = c.p.R(v, (x, by), (0, 1), size='0402')
        c.hl(net, s.wire(rb_, (rb_[0], rb_[1] + 2.54)), (0, 1), 'bidirectional')
        if i < len(nets) - 1:
            s.junction((x, by))
    c.note('SYS I2C pull-ups (400 kHz)', (bx, by - 5.08))
    c.note('BQ25792 0x6B, STUSB4500 0x28, BQ34Z100 0x55, LIS2MDL 0x1E', (bx - 22.86, by + 25.4))


def build(project):
    c = Ctx(project, 'charger', 'Power Input, Charger & Battery', 1000, paper='A2',
            comments=('USB-C PD sink (STUSB4500, up to 20 V) and DC jack -> BQ25792 dual-input 5 A buck-boost',
                      'NVDC power path: VSYS runs the unit while charging; integrated BATFET gives ship mode',
                      'BQ34Z100-R2 Impedance Track gauge, BQ29209 cell balance + OVP, P-FET reverse-battery'))
    c.title('POWER INPUT, CHARGER & BATTERY',
            'USB-C PD / DC IN -> ACFET-RBFET pairs -> BQ25792 (buck-boost, NVDC) -> VSYS; 2S pack on VBAT')
    usb_c(c)
    dc_in(c)
    fet_pair(c, 226.06, 83.82, 'VIN_USB', 'ACDRV1', 'USB')
    fet_pair(c, 226.06, 124.46, 'VIN_DC', 'ACDRV2', 'DC')
    c.note('Input selector (SLUSDG1C 9.3.5.4): back-to-back N-FETs per input, gates on ACDRVx, sources common',
           (200.66, 147.32))
    charger(c)
    charger_banks(c)
    battery(c)
    gauge(c)
    balancer(c)
    pullups(c)
    return c
