"""Reusable RF building blocks (PE4312 DSA, TRF37A73 gain block, AS179 switch, SMA+ESD)."""
from kisch import P

SMA_FP = 'Connector_Coaxial:SMA_Amphenol_132289_EdgeMount'
ESD_FP = 'Resistor_SMD:R_0603_1608Metric'   # PGB1010603 polymer ESD, 0603 body


def dsa(c, at, le, rail='+3V3_RF', powerup_max=False, name='DSA'):
    """PE4312 in serial mode. Returns (comp, rf1, rf2)."""
    u = c.ic('GPR:PE4312', 'PE4312C-Z', at, fp='Package_DFN_QFN:QFN-20-1EP_4x4mm_P0.5mm_EP2.5x2.5mm',
             fields={'MPN': 'PE4312C-Z', 'Manufacturer': 'pSemi/Murata'})
    s = c.s
    tie = rail if powerup_max else 'GND'
    # supply: both VDD pins -> rail, decaps to the left (100n + 100p)
    v1, v2 = u['6'], u['9']
    y = v1[1] - 12.7
    s.wire(v1, (v1[0], y))
    s.wire(v2, (v2[0], y))
    s.wire((v2[0], y), (v1[0], y))
    c.rail(rail, v2[0], y)
    s.junction((v1[0], y))
    c.p.decap_row((v1[0], y), ['100n', '100p'], d=(-1, 0), pitch=7.62, sizes=['0402', '0402'])
    # grounds
    c.gnd_bus([u['10'], u['11'], u['VSS_EXT'], u['18'], u['EP']], y_extra=2.54)
    # serial interface (10k series on DATA per datasheet resonance note)
    r, far = c.p.R('10k', u['DATA'], (-1, 0), size='0402')
    c.hl('RF_MOSI', s.wire(far, (far[0] - 5.08, far[1])), (-1, 0), 'input')
    c.hl('RF_SCK', s.stub(u['CLOCK'], 17.78), (-1, 0), 'input')
    c.hl(le, s.stub(u['LE'], 17.78), (-1, 0), 'input')
    # P/S high = serial; PUP1/PUP2 -> power-up state
    ps = u['P/S']
    xb = ps[0] - 5.08
    s.wire(ps, (xb, ps[1]))
    if tie == 'GND':
        c.rail(rail, *s.wire((xb, ps[1]), (xb, ps[1] - 0)))  # rail symbol directly on the stub end
        ends = [s.stub(u[pn], 5.08) for pn in ('PUP1', 'PUP2')]
        s.wire(ends[0], ends[1])
        c.gnd(*s.wire(ends[1], (ends[1][0], ends[1][1] + 2.54)))
    else:
        ends = [s.stub(u[pn], 5.08) for pn in ('PUP1', 'PUP2')]
        s.wire((xb, ps[1]), (xb, ends[1][1]))
        s.junction((xb, ends[0][1]))
        c.rail(rail, *s.wire((xb, ps[1]), (xb, ps[1] - 0)))
    # parallel bits: C16 via 10k (datasheet), others direct, all to the power-up state
    r16, f16 = c.p.R('10k', u['C16'], (1, 0), size='0402')
    ends = [f16]
    for pn in ('C8', 'C4', 'C2', 'C1', 'C0.5'):
        ends.append(s.stub(u[pn], 7.62))
    x = max(e[0] for e in ends) + 2.54
    for e in ends:
        s.wire(e, (x, e[1]))
    s.wire((x, ends[0][1]), (x, ends[-1][1]))
    for e in ends[1:-1]:
        s.junction((x, e[1]))
    if tie == 'GND':
        c.gnd(*s.wire((x, ends[-1][1]), (x, ends[-1][1] + 2.54)))
    else:
        c.rail(tie, *s.wire((x, ends[-1][1]), (x + 2.54, ends[-1][1])))
    return u, u['RF1'], u['RF2']


def gain_block(c, at, pd_label, rail='+3V3_RF', name='AMP'):
    """TRF37A73 with broadband bias-tee (100 nH high-SRF + 1 uH) on RFOUT.
    Returns (comp, rfin_pin, rf_out_node) where rf_out_node is the RFOUT pin itself."""
    u = c.ic('RF_Amplifier:TRF37A73', 'TRF37A73IDSGR', at,
             fp='Package_SON:Texas_DSG0008A_WSON-8-1EP_2x2mm_P0.5mm_EP0.9x1.6mm',
             fields={'MPN': 'TRF37A73IDSGR', 'Manufacturer': 'Texas Instruments'})
    s = c.s
    # NC pins -> GND (datasheet): upper pair and lower pair grounded separately (no crossing of RFIN)
    for pa, pb, up in ((u['6'], u['4'], True), (u['3'], u['8'], False)):
        xa = pa[0] - 2.54
        s.wire(pa, (xa, pa[1]))
        s.wire(pb, (xa, pb[1]))
        s.wire((xa, pa[1]), (xa, pb[1]))
        if up:
            g_ = s.wire((xa, pa[1]), (xa - 2.54, pa[1]))
            s.junction((xa, pa[1]))
            s.power('GND', g_, (-1, 0))
        else:
            c.gnd(*s.wire((xa, pb[1]), (xa, pb[1] + 2.54)))
            s.junction((xa, pb[1]))
    c.pin_gnd(u['GND'])
    # VCC: stub up, decaps to the left
    v = s.stub(u['VCC'], 17.78)
    c.rail(rail, *v)
    c.p.decap_row(v, ['100n', '1n'], d=(-1, 0), pitch=7.62, sizes=['0402', '0402'])
    # PWDN: 10k pull-up (default powered-down), MCU pulls low to enable
    pd = s.stub(u['PWDN'], 2.54)
    node_pd = s.wire(pd, (pd[0] - 17.78, pd[1]))
    r, rt = c.p.R('10k', node_pd, (0, -1), size='0402', left=True)
    c.rail(rail, *rt)
    c.hl(pd_label, s.wire(node_pd, (node_pd[0] - 7.62, node_pd[1])), (-1, 0), 'input')
    s.junction(node_pd)
    # bias tee on RFOUT: node -> 100nH (high SRF) -> 1uH -> rail (100n local bypass)
    o = u['RFOUT']
    node = s.stub(o, 5.08)
    l1, l1t = c.p.L('100n', node, (0, -1), size='0603', left=True,
                     fields={'MPN': 'Coilcraft 0603CS-R10XJLU (SRF>1.4GHz)'})
    l2, l2t = c.p.L('1u', l1t, (0, -1), size='0805', left=True,
                     fields={'MPN': 'Murata LQM21PN1R0MC0 / Coilcraft 0805LS-102'})
    c.rail(rail, *l2t)
    cd = c.vcap(l2t[0] + 7.62, l2t[1], '100n', size='0402')
    s.wire(l2t, cd)
    s.junction(l2t)
    return u, u['RFIN'], node


def spdt(c, at, v1, v2, mirror=None):
    """AS179-92LF: J1 common, J2/J3 throws. Control labels v1, v2 (complementary).
    mirror='y' puts J1 (common) on the right and the throws on the left."""
    u = c.ic('RF_Switch:AS179-92LF', 'AS179-92LF', at, fp='Package_TO_SOT_SMD:SOT-363_SC-70-6',
             fields={'MPN': 'AS179-92LF', 'Manufacturer': 'Skyworks'}, mirror=mirror)
    s = c.s
    if mirror:
        for pin, lab, dy in ((u['V1'], v1, 10.16), (u['V2'], v2, 15.24)):
            a = s.stub(pin, 7.62 if lab == v1 else 2.54)
            b = s.wire(a, (a[0], pin[1] + dy))
            c.hl(lab, s.wire(b, (b[0] + 5.08, b[1])), (1, 0), 'input')
    else:
        c.hl(v1, s.stub(u['V1'], 10.16), (-1, 0), 'input')
        c.hl(v2, s.stub(u['V2'], 10.16), (-1, 0), 'input')
    c.pin_gnd(u['GND'])
    return u


def rx_port(c, x, y, name, esd=True):
    """SMA on the left edge (mirrored so the centre pin faces right). Returns point on the RF line
    to the right of the ESD element."""
    s = c.s
    j = s.add('Connector:Conn_Coaxial', c.ref('J'), name, (x, y), 0, footprint=SMA_FP, mirror='y',
              fields={'MPN': 'Amphenol RF 132289 (edge SMA, 1.6 mm PCB)'})
    c.pin_gnd(j['Ext'])
    pin = j['In']
    node = s.wire(pin, (pin[0] + 7.62, pin[1]))
    end = s.wire(node, (node[0] + 10.16, node[1]))
    if esd:
        d, far = c.p.D('Device:D_TVS', 'PGB1010603MR', node, (0, 1), ESD_FP,
                       fields={'MPN': 'Littelfuse PGB1010603MR (0.06 pF polymer ESD)'})
        c.gnd(*far)
        s.junction(node)
    return j, end


# 50 ohm pi pads, E96 values. Shunt / series / shunt.
PAD_E96 = {10: ('95.3', '71.5'), 20: ('61.9', '249')}


def pad(c, a, db=10, d=(1, 0)):
    """`db` dB 50-ohm pi pad starting at point a (horizontal, to the right). Returns output point."""
    shunt, series = PAD_E96[db]
    s = c.s
    c.p.R(shunt, a, (0, 1), size='0402', left=True)
    c.gnd(a[0], a[1] + 7.62)
    r, far = c.p.R(series, a, (1, 0), size='0402')
    c.p.R(shunt, far, (0, 1), size='0402')
    c.gnd(far[0], far[1] + 7.62)
    return far


def pad10(c, a, d=(1, 0)):
    """Kept for callers that want the original 10 dB pad."""
    return pad(c, a, 10, d)


def mixer(c, at, rf_in, lo_in, if_p, if_n, rail='+3V3_RF', en=None, name='M'):
    """LT5560 down-converter, single-ended RF and LO drive, 200R IF pull-ups (low IF).
    rf_in / lo_in: DC-blocked source points on the left. Returns comp."""
    s = c.s
    X, Y = at
    u = c.ic('RF_Mixer:LT5560', 'LT5560EDD#PBF', at, fp='Package_DFN_QFN:DFN-8-1EP_3x3mm_P0.5mm_EP1.66x2.38mm',
             fields={'MPN': 'LT5560EDD#PBF', 'Manufacturer': 'Analog Devices',
                     'Note': 'tube SKU has stock, reel does not: forward-buy 50 '
                             '(docs/16_mixer_alternatives.md)'})
    bias = f'{name}_INBIAS'
    # supply: decaps to the left of the VCC stub
    v = s.stub(u['VCC'], 12.7)
    c.rail(rail, *v)
    c.p.decap_row(v, ['1n', '100n', '1u'], d=(1, 0), pitch=7.62, sizes=['0402', '0402', '0805'])
    s.junction(v)
    c.pin_gnd(u['PGND'])
    # enable: up and over the RF input area
    e = s.stub(u['EN'], 2.54)
    e2 = s.wire(e, (e[0], Y - 30.48), (X - 48.26, Y - 30.48))
    c.hl(en, e2, (-1, 0), 'input')
    # RF input: IN+ driven; DC return through ferrite + 680 nH up to the shared bias node
    inp = u['IN+']
    q = P(X - 22.86, inp[1])
    s.wire(inp, q)
    q_up = s.wire(q, (q[0], q[1] - 5.08))
    fb, fbe = c.p.FB('BLM18HE601SN1', q_up, (0, -1), size='0603', left=True)
    l, le = c.p.L('680n', fbe, (0, -1), size='0805', left=True,
                  fields={'MPN': 'Coilcraft 0805CS-681 / Murata LQW21'})
    c.lbl(bias, s.wire(le, (le[0] - 2.54, le[1])), (-1, 0))
    s.junction(q)
    # IN-: bias node (AC grounded, 3R sets ~10 mA mixer current) - network drawn below
    c.lbl(bias, s.stub(u['IN-'], 5.08), (-1, 0))
    c.rt(rf_in, q)
    bx, by = X - 38.1, Y + 20.32
    c.lbl(bias, (bx, by), (-1, 0))
    n = s.wire((bx, by), (bx + 5.08, by))
    c.p.R('3', n, (0, 1), size='0402', left=True)
    c.gnd(n[0], n[1] + 7.62)
    n2 = s.wire(n, (n[0] + 7.62, n[1]))
    s.junction(n)
    c.vcap(n2[0], n2[1], '10n', size='0402')
    n3 = s.wire(n2, (n2[0] + 7.62, n2[1]))
    s.junction(n2)
    c.vcap(n3[0], n3[1], '100p', size='0402')
    c.note('IN- bias: place 10n+100p at pin 4', (bx - 7.62, by + 15.24))
    # LO+: 1n block, 75R shunt on the source side; LO-: 1n + 75R to GND (balanced DC)
    lop, lon = u['LO+'], u['LO-']
    cb, cbf = c.p.C('1n', lop, (-1, 0), size='0402')
    ln = s.wire(cbf, (X - 27.94, cbf[1]))
    c.p.R('75', ln, (0, 1), size='0402', left=True)
    c.gnd(ln[0], ln[1] + 7.62)
    src = s.wire(ln, (ln[0] - 5.08, ln[1]))
    s.junction(ln)
    c.rt(lo_in, src)
    ls_ = s.stub(lon, 2.54)
    cn, cnf = c.p.C('1n', ls_, (0, 1), size='0402')
    rr, rre = c.p.R('75', cnf, (0, 1), size='0402')
    c.gnd(*rre)
    # IF outputs: 200R pull-ups to rail (OUT+ up, OUT- down)
    op = s.stub(u['OUT+'], 7.62)
    r, rt_ = c.p.R('200', op, (0, -1), size='0402', left=True)
    c.rail(rail, *rt_)
    s.junction(op)
    c.hl(if_p, s.wire(op, (op[0] + 17.78, op[1])), (1, 0), 'output')
    on = s.stub(u['OUT-'], 12.7)
    r, rb_ = c.p.R('200', on, (0, 1), size='0402')
    s.power(rail, rb_, (0, 1))
    s.junction(on)
    c.hl(if_n, s.wire(on, (on[0] + 12.7, on[1])), (1, 0), 'output')
    return u


def antenna_port(c, at_pin, name, conn_ref_note='', esd=True):
    """SMA edge connector to the right of at_pin (TX outputs). ESD element next to the connector."""
    s = c.s
    x_in = at_pin[0] + 22.86
    j = s.add('Connector:Conn_Coaxial', c.ref('J'), name, (x_in + 5.08, at_pin[1]), 0, footprint=SMA_FP,
              fields={'MPN': 'Amphenol RF 132289 (edge SMA, 1.6 mm PCB)'})
    s.wire(at_pin, j['In'])
    c.pin_gnd(j['Ext'])
    if esd:
        node = P(at_pin[0] + 12.7, at_pin[1])
        d, far = c.p.D('Device:D_TVS', 'PGB1010603MR', node, (0, 1), ESD_FP,
                       fields={'MPN': 'Littelfuse PGB1010603MR (0.06 pF polymer ESD)'})
        c.gnd(*far)
        s.junction(node)
    return j
