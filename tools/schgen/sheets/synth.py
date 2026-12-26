"""Sheet 3: reference clock + TX/LO synthesizers (2x ADF4351)."""
from common import Ctx, U
from kisch import P
from parts import FP

ADF_FP = 'Package_CSP:LFCSP-32-1EP_5x5mm_P0.5mm_EP3.25x3.25mm'
LDO_FP = 'Package_TO_SOT_SMD:SOT-23-5'


def ldo(c, x, y, vin, vout, en_label=None, en_tie=False, value='TPS7A2033PDBVR', cout='2.2u'):
    """TPS7A2033 at origin (x,y). Returns (comp, out_point)."""
    u = c.ic('Regulator_Linear:TPS7A20xxxDBV', value, (x, y), fp=LDO_FP,
             fields={'MPN': value, 'Manufacturer': 'Texas Instruments'},
             ref_pos=(0, -6.35, []), val_pos=(3.81, 10.16, ['left']))
    pin_in = u['IN']
    a = c.s.stub(pin_in, 7.62)
    c.rail(vin, *a)
    ci = c.vcap(a[0] - 7.62, a[1], '1u')
    c.w(a, ci)
    c.s.junction(a)
    if en_tie:
        e = c.s.stub(u['EN'], 2.54)
        c.w(e, (e[0], a[1]))
        c.s.junction((e[0], a[1]))
    elif en_label:
        e = c.s.stub(u['EN'], 2.54)
        node = c.s.wire(e, (e[0], e[1] + 12.7))
        c.vres(node[0], node[1], '100k', to='GND')
        c.s.junction(node)
        c.hl(en_label, c.s.wire(node, (node[0] - 12.7, node[1])), (-1, 0), 'input')
    c.pin_gnd(u['GND'])
    o = c.s.stub(u['OUT'], 10.16)
    c.rail(vout, *o)
    co = c.vcap(o[0] + 5.08, o[1], cout)
    c.w(o, co)
    c.s.junction(o)
    return u, co


def output_net(c, pin, x_node, y_row, rail, label=None, term=False, jog_first=True):
    """ADF4351 open-collector output: 51R pull-up to VVCO + 1nF DC block.
    pin -> route to node (x_node, y_row); pull-up goes up from node; block goes right.
    If term: block feeds a 51R termination to GND.  Returns far side of block."""
    node = P(x_node, y_row)
    if jog_first:
        c.s.route_z(pin, node, xmid=pin[0] + 2.54 * 2) if pin[1] != y_row else c.w(pin, node)
    ru, rtop = c.p.R('51', node, (0, -1), size='0402')
    c.rail(rail, *rtop)
    cb, far = c.p.C('1n', node, (1, 0), size='0402')
    if term:
        rt, _ = c.p.R('51', far, (0, 1), size='0402')
        c.gnd(*_)
    elif label:
        end = c.s.wire(far, (far[0] + 5.08, far[1]))
        c.hl(label, end, (1, 0), 'output')
    return far


def pll(c, origin, name, rail, en, le, ld, gate=None, outs=None):
    X, Y = origin
    u = c.ic('Timer_PLL:ADF4351', 'ADF4351BCPZ', origin, fp=ADF_FP,
             fields={'MPN': 'ADF4351BCPZ', 'Manufacturer': 'Analog Devices'})
    # ---------------- supply rail over the top pins
    yr = Y - 40.64
    tops = [u['Vp'], u['AVDD'], u['16'], u['17'], u['DVDD'], u['SDVDD']]
    for t in tops:
        c.w(t, (t[0], yr))
    c.w((tops[0][0], yr), (tops[-1][0], yr))
    for t in tops[1:-1]:
        c.s.junction((t[0], yr))
    lu, lout = ldo(c, X - 60.96, yr + 2.54, '+3V8_RF', rail, en_label=en)
    c.w(lout, (tops[0][0], yr))
    c.s.junction((tops[-1][0], yr))
    start = P(tops[-1][0], yr)
    rail_end = c.s.wire(start, (X + 22.86, yr))
    vals = ['10u'] + ['100n'] * 6 + ['10p', '10p']
    sizes = ['0805'] + ['0402'] * 8
    c.p.decap_row(rail_end, vals, pitch=7.62, sizes=sizes)
    c.s.junction(rail_end)
    c.note('100n at each supply pin 6,10,16,17,28,32; 10p at VVCO 16/17', (X + 27.94, yr - 3.81))
    # ---------------- ground pins
    c.gnd_bus([u['CPGND'], u['AGND'], u['11'], u['18'], u['21'], u['DGND'], u['SDGND'], u['EP']], y_extra=2.54)
    # ---------------- control pins (left); series R for these nets sit at the MCU
    for pin, lab, ln in ((u['CLK'], 'RF_SCK', 10.16), (u['DATA'], 'RF_MOSI', 10.16), (u['LE'], le, 10.16)):
        c.hl(lab, c.s.stub(pin, ln), (-1, 0), 'input')
    e = c.s.stub(u['CE'], 5.08)
    c.w(e, (e[0], e[1] - 2.54 * 0))
    c.rail(rail, *e)
    pd = u['PDB_RF']
    if gate:
        c.hl(gate, c.s.stub(pd, 10.16), (-1, 0), 'input')
    else:
        e2 = c.s.stub(pd, 12.7)
        c.rail(rail, *e2)
    rc, rfar = c.p.C('1n', u['REFIN'], (-1, 0), size='0402')
    # staircase decoupling for TEMP / VCOM / VREF and RSET
    rs, rfar2 = c.p.R('4.7k', c.s.stub(u['RSET'], 5.08), (0, 1))
    c.gnd(*rfar2)
    for pin, stub in ((u['VREF'], 20.32), (u['VCOM'], 35.56), (u['TEMP'], 50.8)):
        end = c.s.stub(pin, stub)
        c.vcap(end[0], end[1], '100n', size='0402')
        mid = P(end[0] + 7.62, end[1])
        c.vcap(mid[0], mid[1], '10p', size='0402')
        c.s.junction(mid)
    # ---------------- right side: lock detect + muxout
    c.hl(ld, c.s.stub(u['LD'], 5.08), (1, 0), 'output')
    m = c.s.stub(u['MUXOUT'], 22.86)
    c.p.TP(f'{name}_MUX', m, d=(1, 0))
    c.s.no_connect(u['SW'])
    # ---------------- loop filter (3rd order, 25 MHz PFD, ~35 kHz BW; EV-ADF4351EB1Z values)
    cp, vt = u['CPout'], u['VTUNE']
    n1 = c.s.stub(cp, 7.62)
    c.vcap(n1[0], n1[1], '2.7n')
    n2 = c.s.wire(n1, (n1[0] + 7.62, n1[1]))
    c.s.junction(n1)
    r1, r1b = c.p.R('360', n2, (0, 1), left=True)
    c2, c2b = c.p.C('47n', r1b, (0, 1), left=True)
    c.gnd(*c2b)
    r2, r2far = c.p.R('1k', n2, (1, 0))
    c.s.junction(n2)
    vt_node = P(r2far[0] + 5.08, r2far[1])
    c.w(r2far, vt_node)
    c.vcap(vt_node[0], vt_node[1], '680p')
    top = c.s.wire(vt_node, (vt_node[0] + 5.08, vt_node[1]), (vt_node[0] + 5.08, vt[1]))
    c.w(top, vt)
    c.s.junction(vt_node)
    c.note('Loop filter: C1 2.7n / R1 360 + C2 47n / R2 1k + C3 680p', (n1[0] - 2.54, n1[1] + 22.86))
    c.note('25 MHz PFD, ICP 2.5 mA, ~35 kHz BW (EV-ADF4351EB1Z)', (n1[0] - 2.54, n1[1] + 25.4))
    # ---------------- RF outputs: 51R pull-up to VVCO + 1nF DC block (+51R term if unused)
    outs = outs or {}
    nodes = {'12': (X + 55.88, Y - 15.24), '13': (X + 81.28, Y + 0.0),
             '14': (X + 55.88, Y + 15.24), '15': (X + 81.28, Y + 30.48)}
    for pnum in ('12', '13', '14', '15'):
        node = P(*nodes[pnum])
        c.rt(u[pnum], node)
        c.p.R('51', node, (0, -1), size='0402', left=True)
        c.rail(rail, node[0], node[1] - 7.62)
        cb, far = c.p.C('1n', node, (1, 0), size='0402')
        lab = outs.get(pnum)
        if lab:
            c.hl(lab, c.s.wire(far, (far[0] + 20.32 if pnum in ('12', '14') else far[0] + 5.08, far[1])),
                 (1, 0), 'output')
        else:
            t = c.s.wire(far, (far[0] + 2.54, far[1]))
            rt_, g_ = c.p.R('51', t, (0, 1), size='0402')
            c.gnd(*g_)
    return u, rc, rfar


def build(project):
    c = Ctx(project, 'synth', 'Reference Clock & Synthesizers', 300,
            comments=('25 MHz XO or external ref (mux) -> 3-way buffer -> TX PLL / LO PLL / MCU HSE',
                      'ADF4351 x2: TX = f, LO = f + 200 kHz; RF outputs biased by 51R to VVCO',
                      'All RF passives 0402 C0G/thin-film; LDOs placed next to each PLL'))
    c.title('REFERENCE CLOCK & SYNTHESIZERS', 'TX PLL (U) drives TX chain + REF mixer; LO PLL drives both mixers')
    s = c.s
    # ---------------------------------------------------------------- clock
    lu, lout = ldo(c, 45.72, 45.72, '+3V8_RF', '+3V3_CLK', en_tie=True)
    xo = c.ic('Oscillator:ECS-2520MV-xxx-xx', 'ECS-2520MV-250-BN-TR', (45.72, 83.82),
              fp='Oscillator:Oscillator_SMD_ECS_2520MV-xxx-xx-4Pin_2.5x2.0mm', prefix='Y',
              fields={'MPN': 'ECS-2520MV-250-BN-TR', 'Manufacturer': 'ECS', 'Note': '25 MHz CMOS XO'})
    v = c.s.stub(xo['VDD'], 5.08)
    c.rail('+3V3_CLK', *v)
    cx = c.vcap(v[0] + 7.62, v[1], '100n')
    c.w(v, cx)
    c.s.junction(v)
    # tri-state high = enabled
    t = c.s.stub(xo['Tri-State'], 5.08)
    c.w(t, (t[0], v[1]), v)
    c.pin_gnd(xo['GND'])
    # 3-way buffer
    buf = c.ic('74xGxx:74LVC3G34', '74LVC3G34DCUR', (93.98, 71.12), fp='Package_SO:VSSOP-8_2.3x2mm_P0.5mm',
               fields={'MPN': 'SN74LVC3G34DCUR', 'Manufacturer': 'Texas Instruments'})
    b2 = c.unit(buf, '74xGxx:74LVC3G34', 2, (93.98, 88.9))
    b3 = c.unit(buf, '74xGxx:74LVC3G34', 3, (93.98, 106.68))
    b4 = c.unit(buf, '74xGxx:74LVC3G34', 4, (124.46, 45.72))
    rs, rsf = c.p.R('22', xo['OUT'], (1, 0))
    # reference select: onboard XO (A) or squared external 10/25 MHz from the expansion sheet (B)
    mux = c.ic('74xGxx:74LVC2G157', 'SN74LVC2G157DCUR', (66.04, 154.94), fp='Package_SO:VSSOP-8_2.3x2mm_P0.5mm',
               fields={'MPN': 'SN74LVC2G157DCUR', 'Manufacturer': 'Texas Instruments'})
    c.rt(rsf, mux['A'])
    c.hl('CLK_EXT', s.stub(mux['B'], 17.78), (-1, 0), 'input')
    sel = s.stub(mux['~{A}/B'], 10.16)
    rsel, rself = c.p.R('10k', sel, (0, 1), size='0402', left=True)
    c.gnd(*rself)
    c.hl('CLK_SEL', s.wire(sel, (sel[0] - 7.62, sel[1])), (-1, 0), 'input')
    s.junction(sel)
    s.power('GND', s.stub(mux['~{G}'], 2.54), (-1, 0))
    s.no_connect(mux['~{Y}'])
    ym = s.stub(mux['Y'], 5.08)
    c.hl('CLK_REF', s.wire(ym, (ym[0] + 15.24, ym[1])), (1, 0), 'output')
    c.rtn(buf['1'], ym)
    c.rtn(b2['6'], ym)
    c.rtn(b3['3'], ym)
    mv = s.stub(mux['VCC'], 2.54)
    c.rail('+3V3_CLK', *mv)
    cm = c.vcap(mv[0] + 5.08, mv[1], '100n', size='0402')
    c.w(mv, cm)
    s.junction(mv)
    c.pin_gnd(mux['GND'])
    c.note('CLK_SEL low (10k default) = onboard 25 MHz XO; high = external reference (firmware switches the',
           (25.4, 180.34))
    c.note('MCU to HSI first, sets the PLL R/MOD for 10 or 25 MHz, then returns to HSE; CSS guards loss of clock).',
           (25.4, 182.88))
    pv = c.s.stub(b4['VCC'], 2.54)
    c.rail('+3V3_CLK', *pv)
    cb = c.vcap(pv[0] + 5.08, pv[1], '100n')
    c.w(pv, cb)
    c.s.junction(pv)
    c.pin_gnd(b4['GND'])
    # series terminations
    r_tx, tx_far = c.p.R('33', buf['7'], (1, 0))
    r_lo, lo_far = c.p.R('33', b2['2'], (1, 0))
    r_mcu, mcu_far = c.p.R('33', b3['5'], (1, 0))
    e = s.wire(mcu_far, (mcu_far[0] + 7.62, mcu_far[1]))
    c.hl('CLK_25M_MCU', e, (1, 0), 'output')
    c.note('25 MHz CMOS reference. XO jitter dominates close-in PN; keep traces short, 33R source terminated.',
           (15.24, 125.73))
    # ---------------------------------------------------------------- PLLs
    utx, rc_tx, rin_tx = pll(c, (231.14, 93.98), 'PLLT', '+3V3_PLLT', 'PLLT_EN', 'PLLT_LE', 'PLLT_LD',
                             gate='TX_RF_GATE', outs={'12': 'TX_RF', '14': 'REF_RF'})
    ulo, rc_lo, rin_lo = pll(c, (231.14, 223.52), 'PLLL', '+3V3_PLLL', 'PLLL_EN', 'PLLL_LE', 'PLLL_LD',
                             outs={'12': 'LO_MEAS', '14': 'LO_REF'})
    c.rt(tx_far, rin_tx)
    c.rt(lo_far, rin_lo)
    c.note('TX PLL: RFOUTA+ -> TX chain, RFOUTB+ -> REF mixer (same divider = fixed phase relation).',
           (180.34, 145.0))
    c.note('LO PLL: RFOUTA+ -> MEAS mixer LO, RFOUTB+ -> REF mixer LO. Unused complementary outputs '
           'terminated identically (51R).', (180.34, 277.0))
    return c
