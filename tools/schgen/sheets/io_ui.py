"""Sheet 9: user I/O - microSD, survey wheel, accessory/antenna-pod port, handle, deadman gate.

The status LED, the buzzer and the SCAN / MARK buttons used to be here too. They are now on the
panel board (hardware/GPR-IO) and reach this sheet's nets through J701 on sheet 7. What stayed is
everything that belongs at a cable entry: the ESD clamps, debounce capacitors and pull-ups on
TRIG_N and MARK_N still sit where the handle loom lands, which is where they protect.
"""
from common import Ctx
from kisch import P

GH = 'Connector_JST:JST_GH_SM0{n}B-GHS-TB_1x0{n}-1MP_P1.25mm_Horizontal'
ESD = ('Diode:ESD9B5.0ST5G', 'Diode_SMD:D_SOD-923')


def esd_down(c, pt):
    d, f = c.p.D(ESD[0], 'ESD9B5.0ST5G', pt, (0, 1), ESD[1])
    c.gnd(*f)
    return d


def microsd(c):
    s = c.s
    sd = c.ic('Connector:Micro_SD_Card_Det1', 'microSD', (60.96, 91.44), prefix='J',
              fp='Connector_Card:microSD_HC_Hirose_DM3AT-SF-PEJM5',
              fields={'MPN': 'Hirose DM3AT-SF-PEJM5'}, mirror='y')
    for pin, net in (('DAT2', 'SD_D2'), ('DAT3/CD', 'SD_D3'), ('CMD', 'SD_CMD'), ('DAT0', 'SD_D0'), ('DAT1', 'SD_D1')):
        c.hl(net, s.stub(sd[pin], 30.48), (1, 0), 'bidirectional')
    r, rf = c.p.R('22', s.stub(sd['CLK'], 12.7), (1, 0))
    c.hl('SD_CLK', s.wire(rf, (rf[0] + 10.16, rf[1])), (1, 0), 'input')
    s.power('+3V3', s.stub(sd['VDD'], 5.08), (1, 0))
    s.power('GND', s.stub(sd['VSS'], 5.08), (1, 0))
    c.gnd(*s.stub(sd['SHIELD'], 2.54))
    c.hl('SD_DET', s.stub(sd['DET'], 30.48), (1, 0), 'output')
    # pull-up bank (SD spec 10k-100k on CMD/DAT; card-detect pull-up)
    bx, by = 132.08, 50.8
    c.rail('+3V3', bx, by)
    s.wire((bx, by), (bx + 7.62 * 6, by))
    for i, net in enumerate(('SD_CMD', 'SD_D0', 'SD_D1', 'SD_D2', 'SD_D3', 'SD_DET')):
        x = bx + 7.62 * (i + 1)
        rr, rb = c.p.R('47k' if net != 'SD_DET' else '10k', (x, by), (0, 1), size='0402')
        c.hl(net, s.wire(rb, (rb[0], rb[1] + 2.54)), (0, 1), 'bidirectional')
        if i < 5:
            s.junction((x, by))
    c.note('SD pull-up bank (place at the card socket)', (bx, by - 5.08))
    bk = P(132.08, 106.68)
    c.rail('+3V3', *bk)
    c.p.decap_row(bk, ['10u', '100n'], pitch=7.62, sizes=['0805', '0402'])
    c.note('microSD VDD bypass', (bk[0], bk[1] + 15.24))


def wheel(c):
    s = c.s
    je = c.ic('Connector_Generic:Conn_01x04', 'WHEEL', (401.32, 76.2), prefix='J', fp=GH.format(n=4),
              fields={'MPN': 'JST SM04B-GHS-TB', 'Note': '1:+5V 2:A 3:B 4:GND'})
    # 5 V supply for the wheel encoder: current-limited switch
    sw5 = c.ic('Power_Management:TPS2051CDBV', 'TPS2051CDBVR', (330.2, 40.64), fp='Package_TO_SOT_SMD:SOT-23-5',
               fields={'MPN': 'TPS2051CDBVR', 'Note': '0.5 A current-limited switch'})
    a = s.stub(sw5['IN'], 7.62)
    c.rail('+5V_AUX', *a)
    ci = c.vcap(a[0] - 7.62, a[1], '1u')
    s.wire(a, ci)
    s.junction(a)
    c.hl('ENC_PWR_EN', s.stub(sw5['EN'], 25.4), (-1, 0), 'input')
    s.no_connect(sw5['~{FLT}'])
    c.pin_gnd(sw5['GND'])
    o = s.stub(sw5['OUT'], 15.24)
    c.rail('+5V_ENC', *o)
    co = c.vcap(o[0] + 7.62, o[1], '10u')
    s.wire(o, co)
    s.junction(o)
    c.rail('+5V_ENC', *s.stub(je['Pin_1'], 7.62))
    c.gnd(*s.stub(je['Pin_4'], 2.54))
    # Schmitt buffers (mirrored: input on the right, output on the left)
    ua = c.ic('74xGxx:74LVC2G17', 'SN74LVC2G17DBVR', (299.72, 76.2), fp='Package_TO_SOT_SMD:SOT-23-6',
              fields={'MPN': 'SN74LVC2G17DBVR'}, mirror='y')
    ub = s.add('74xGxx:74LVC2G17', ua.ref, ua.value, (299.72, 101.6), 0, footprint=ua.footprint, unit=2,
               mirror='y', fields=ua.fields)
    up = s.add('74xGxx:74LVC2G17', ua.ref, ua.value, (299.72, 132.08), 0, footprint=ua.footprint, unit=3,
               fields=ua.fields)
    c.rail('+3V3', *s.stub(up['VCC'], 2.54))
    c.pin_gnd(up['GND'])
    bb = P(312.42, 121.92)
    c.rail('+3V3', *bb)
    c.p.decap_row(bb, ['100n'], pitch=7.62, sizes=['0402'])
    rows = ((je['Pin_2'], ua, '1', '6', 'ENC_A', 17.78), (je['Pin_3'], ub, '3', '4', 'ENC_B', 27.94))
    for pin_c, unit, inp, outp, net, jog in rows:
        e0 = s.stub(pin_c, jog)
        yrow = unit[inp][1]
        e1 = s.wire(e0, (e0[0], yrow))
        n_esd = s.wire(e1, (e1[0] - 5.08, yrow))
        esd_down(c, n_esd)
        rr, rrf = c.p.R('1k', n_esd, (-1, 0))
        s.junction(n_esd)
        node = s.wire(rrf, (rrf[0] - 7.62, yrow))
        pu, put = c.p.R('4.7k', node, (0, -1), size='0402')
        c.rail('+3V3', *put)
        cn = s.wire(node, (node[0] - 7.62, yrow))
        c.vcap(cn[0], cn[1], '1n', size='0402')
        s.wire(cn, unit[inp])
        s.junction(node)
        s.junction(cn)
        c.hl(net, s.stub(unit[outp], 10.16), (-1, 0), 'output')
    c.note('Wheel inputs 5 V tolerant (LVC); 4.7k pull-ups support open-collector encoders; 1k+1n = 150 ns filter',
           (254.0, 149.86))


def handle_and_gate(c):
    s = c.s
    jh = c.ic('Connector_Generic:Conn_01x04', 'HANDLE', (193.04, 190.5), prefix='J', fp=GH.format(n=4),
              fields={'MPN': 'JST SM04B-GHS-TB', 'Note': '1:SCAN 2:MARK 3:GND 4:3V3 (LED)'})
    g3 = s.stub(jh['Pin_3'], 2.54)
    s.power('GND', g3, (-1, 0))
    r4, r4f = c.p.R('100', s.stub(jh['Pin_4'], 2.54), (-1, 0))
    s.power('+3V3', r4f, (-1, 0))
    # SCAN trigger row: connector -> node (ESD, debounce, pull-up, on-board button) -> gate input 2 + MCU
    trig_row = jh['Pin_1'][1] - 10.16
    p1 = jh['Pin_1']
    e = s.wire(p1, (p1[0] - 7.62, p1[1]), (p1[0] - 7.62, trig_row))
    n1 = s.wire(e, (e[0] - 7.62, trig_row))
    esd_down(c, n1)
    n2 = s.wire(n1, (n1[0] - 10.16, trig_row))
    c.vcap(n2[0], n2[1], '100n', size='0402')
    n3 = s.wire(n2, (n2[0] - 10.16, trig_row))
    pr, prt = c.p.R('10k', n3, (0, -1), size='0402')
    c.rail('+3V3', *prt)
    n4 = s.wire(n3, (n3[0] - 10.16, trig_row))
    # The SCAN button moved to the panel board and parallels this node through J701.34. The ESD
    # clamp, debounce cap and pull-up stay here, at the cable entry they protect.
    c.hl('TRIG_N', s.wire(n4, (n4[0] - 20.32, trig_row)), (-1, 0), 'bidirectional')
    for n in (n1, n2, n3, n4):
        s.junction(n)
    # MARK row (below): connector pin 2 -> jog down -> node chain -> MCU
    p2 = jh['Pin_2']
    mrow = trig_row + 30.48
    m0 = s.wire(p2, (p2[0] - 2.54, p2[1]), (p2[0] - 2.54, mrow))
    m1 = s.wire(m0, (m0[0] - 12.7, mrow))
    esd_down(c, m1)
    m2 = s.wire(m1, (m1[0] - 10.16, mrow))
    c.vcap(m2[0], m2[1], '100n', size='0402')
    m3 = s.wire(m2, (m2[0] - 10.16, mrow))
    pr2, prt2 = c.p.R('10k', m3, (0, -1), size='0402')
    c.rail('+3V3', *prt2)
    m4 = s.wire(m3, (m3[0] - 10.16, mrow))
    c.hl('MARK_N', s.wire(m4, (m4[0] - 20.32, mrow)), (-1, 0), 'bidirectional')
    for n in (m1, m2, m3, m4):
        s.junction(n)
    c.note('SCAN = hold-to-transmit (FCC 15.509 / EN 302 066 10 s rule). Hardware gate is on the MCU sheet.',
           (20.32, 262.89))


def accessory(c):
    s = c.s
    ja = c.ic('Connector_Generic:Conn_01x05', 'ACC/POD', (401.32, 190.5), prefix='J', fp=GH.format(n=5),
              fields={'MPN': 'JST SM05B-GHS-TB', 'Note': '1:3V3 2:SDA 3:SCL 4:INT 5:GND (antenna pod ID/cal EEPROM)'})
    ls = c.ic('Power_Management:TPS22919DCK', 'TPS22919DCKR', (342.9, 160.02), fp='Package_TO_SOT_SMD:SOT-363_SC-70-6',
              fields={'MPN': 'TPS22919DCKR', 'Note': 'load switch, quick discharge'})
    a = s.stub(ls['IN'], 7.62)
    c.rail('+3V3', *a)
    ci = c.vcap(a[0] - 7.62, a[1], '1u')
    s.wire(a, ci)
    s.junction(a)
    c.hl('ACC_PWR_EN', s.stub(ls['ON'], 25.4), (-1, 0), 'input')
    c.pin_gnd(ls['GND'])
    o = s.stub(ls['OUT'], 10.16)
    c.rail('+3V3_ACC', *o)
    co = c.vcap(o[0] + 7.62, o[1], '1u')
    s.wire(o, co)
    s.junction(o)
    rq, rqf = c.p.R('100', ls['QOD'], (1, 0), size='0402', fields={'Note': 'quick output discharge'})
    s.power('+3V3_ACC', rqf, (1, 0))
    c.rail('+3V3_ACC', *s.stub(ja['Pin_1'], 7.62))
    s.power('GND', s.stub(ja['Pin_5'], 2.54), (-1, 0))
    rows = (('Pin_2', 'ACC_SDA', 0.0, '4.7k', '+3V3_ACC', -1), ('Pin_3', 'ACC_SCL', 15.24, '4.7k', '+3V3_ACC', 1),
            ('Pin_4', 'ACC_INT', 30.48, '10k', '+3V3', 1))
    for pn, net, dy, rv, rail, pdir in rows:
        p = ja[pn]
        yr = ja['Pin_2'][1] + dy
        xj = p[0] - 12.7 - (2 - dy / 15.24) * 2.54
        e = s.wire(p, (xj, p[1]), (xj, yr))
        n1 = s.wire(e, (e[0] - 10.16, yr))
        esd_down(c, n1)
        n2 = s.wire(n1, (n1[0] - 10.16, yr))
        rr, rrt = c.p.R(rv, n2, (0, pdir), size='0402')
        if pdir < 0:
            c.rail(rail, *rrt)
        else:
            s.power(rail, rrt, (0, 1))
        c.hl(net, s.wire(n2, (n2[0] - 15.24, yr)), (-1, 0), 'bidirectional' if net != 'ACC_INT' else 'output')
        s.junction(n1)
        s.junction(n2)
    c.note('Pod: 24AA025E48 ID/cal EEPROM + temp sensor; RF via SMA cables', (325.12, 259.08))


def build(project):
    c = Ctx(project, 'io', 'User I/O, Storage & Deadman', 900,
            comments=('Status LED, buzzer and the SCAN / MARK buttons moved to hardware/GPR-IO (J701)',
                      'SCAN trigger is a hold-to-transmit deadman: TX PLL RF output is gated in hardware (74LVC1G02)',
                      'Survey wheel: 5 V / open-collector quadrature -> 1k + clamp -> Schmitt buffer -> TIM3 encoder',
                      'Accessory / antenna-pod port: switched 3V3 + I2C (ID EEPROM with calibration) + interrupt'))
    c.title('USER I/O, STORAGE & DEADMAN',
            'microSD raw log, survey wheel, antenna-pod ID bus, handle trigger loom')
    microsd(c)
    wheel(c)
    handle_and_gate(c)
    accessory(c)
    return c
