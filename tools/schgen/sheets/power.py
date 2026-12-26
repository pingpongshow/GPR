"""Sheet 1: power - soft power switch, VBAT sense, bucks, always-on LDOs (charger: sheet 10)."""
from common import Ctx
from kisch import P

BUCK_FP = 'Package_DFN_QFN:VQFN-16-1EP_3x3mm_P0.5mm_EP1.68x1.68mm_ThermalVias'


def flag(c, p):
    s = c.s
    s.project.pwr_count += 1
    s.add('power:PWR_FLAG', f'#FLG{s.project.pwr_count:04d}', 'PWR_FLAG', p, 0)


def soft_power(c):
    s = c.s
    # VBAT sense divider (1M / 330k -> 2.08 V at 8.4 V; ~6 uA)
    sx, sy = 96.52, 147.32
    c.rail('VBAT', sx, sy)
    r1, r1b = c.p.R('1M', (sx, sy), (0, 1))
    r2, r2b = c.p.R('330k', r1b, (0, 1))
    c.gnd(*r2b)
    cs = s.wire(r1b, (r1b[0] + 7.62, r1b[1]))
    c.vcap(cs[0], cs[1], '100n', size='0402')
    c.hl('VBAT_SENSE', s.wire(cs, (cs[0] + 12.7, cs[1])), (1, 0), 'output')
    s.junction(r1b)
    s.junction(cs)
    # soft power: button fed from VBAT OR VSYS (works on a flat pack with a charger attached, and in ship mode)
    bx, by = 60.96, 226.06
    ds = c.ic('Diode:BAT54C', 'BAT54C', (bx - 12.7, by - 15.24), prefix='D', fp='Package_TO_SOT_SMD:SOT-23',
              fields={'MPN': 'BAT54C (common cathode)'}, rot=180)
    c.rail('VBAT', *s.wire(ds['2'], (ds['2'][0] - 2.54, ds['2'][1]), (ds['2'][0] - 2.54, ds['2'][1] - 5.08)))
    c.rail('VSYS', *s.wire(ds['1'], (ds['1'][0] + 2.54, ds['1'][1]), (ds['1'][0] + 2.54, ds['1'][1] - 5.08)))
    # The POWER button itself lives on the panel board (hardware/GPR-IO) with SCAN and MARK; only
    # its two-wire tail is here. The 1 k limits the feed so that a crushed or mis-seated ribbon can
    # draw at most 8.4 mA from the pack instead of shorting VBAT through the BAT54C. It sits in
    # series with 147 k of divider, so it shifts every voltage in this network by under 1 %.
    k0 = ds['3']
    feed = s.wire(k0, (k0[0], by - 10.16))
    rl, rlf = c.p.R('1k', feed, (0, 1),
                    fields={'Note': 'fault limit on the panel ribbon: 8.4 mA worst case'})
    c.hl('PWR_BTN_HI', s.wire(rlf, (rlf[0], rlf[1] + 5.08), (rlf[0] - 20.32, rlf[1] + 5.08)),
         (-1, 0), 'output')
    btn = P(bx + 10.16, by + 5.08)
    c.hl('PWR_BTN_LO', s.wire(btn, (btn[0] - 20.32, btn[1])), (-1, 0), 'input')
    ra, raf = c.p.R('47k', btn, (1, 0))
    d = c.ic('Diode:BAT54C', 'BAT54C', (raf[0] + 7.62 + 7.62, raf[1]), prefix='D', fp='Package_TO_SOT_SMD:SOT-23',
             fields={'MPN': 'BAT54C (common cathode)'})
    s.wire(raf, d['1'])
    c.hl('PWR_HOLD', s.stub(d['2'], 10.16), (1, 0), 'input')
    k = s.stub(d['3'], 5.08)
    en = s.wire(k, (k[0] + 17.78, k[1]))
    rpd, rpdf = c.p.R('100k', en, (0, 1))
    c.gnd(*rpdf)
    # Hold-up. PH1 goes high-impedance at every MCU reset, so without this the 100k pull-down
    # collapsed PWR_EN in microseconds and both bucks shut down: a watchdog or brown-out reset
    # switched the instrument off instead of rebooting it, and the ESP32-driven STM32 OTA (which
    # asserts NRST) could not work at all. 4.7 uF against 100k decays 3.0 V -> 1.2 V in about
    # 430 ms, far longer than any reset plus firmware boot, while still enabling within ~55 ms of
    # the button being pressed through the 47k.
    en2 = s.wire(en, (en[0] + 7.62, en[1]))
    hold = c.vcap(en2[0], en2[1], '4.7u', size='0805',
                  fields={'Note': 'PWR_EN hold-up: rides out an MCU reset (>= 200 ms)'})
    s.junction(en)
    c.lbl('PWR_EN', s.wire(en2, (en2[0] + 7.62, en2[1])), (1, 0))
    s.junction(en2)
    # button sense for MCU (long-press off): 100k/47k divider
    bs = s.wire(btn, (btn[0], btn[1] + 10.16))
    s.junction(btn)
    rs1, rs1f = c.p.R('100k', bs, (0, 1))
    rs2, rs2f = c.p.R('47k', s.wire(rs1f, (rs1f[0], rs1f[1] + 2.54)), (0, 1))
    c.gnd(*rs2f)
    sense = P(rs1f[0], rs1f[1] + 2.54)
    c.hl('PWR_BTN', s.wire(sense, (rs1f[0] + 17.78, rs1f[1] + 2.54)), (1, 0), 'output')
    s.junction(sense)
    # ship-mode exit / charger system reset: BSS138 pulls BQ25792 /QON low while the button is held
    q = c.ic('Transistor_FET:BSS138', 'BSS138', (sense[0] + 30.48, sense[1] + 7.62), prefix='Q',
             fp='Package_TO_SOT_SMD:SOT-23', fields={'MPN': 'BSS138 (Vth < 1.5 V)'})
    s.wire(P(sense[0] + 17.78, sense[1]), (sense[0] + 17.78, q['G'][1]), q['G'])
    s.junction(P(sense[0] + 17.78, sense[1]))
    c.gnd(*s.stub(q['S'], 2.54))
    c.hl('CHG_QON_N', s.wire(q['D'], (q['D'][0], q['D'][1] - 2.54), (q['D'][0] + 12.7, q['D'][1] - 2.54)),
         (1, 0), 'output')
    c.note('Press (button on the panel board): (VBAT | VSYS) -> 1k -> ribbon -> button -> ribbon '
           '-> 47k -> D -> PWR_EN starts bucks; MCU latches PWR_HOLD; long press read on PWR_BTN.',
           (22.86, 276.86))
    c.note('The same press pulls BQ25792 /QON low: exits ship mode (tSM_EXIT); > tRST resets system power.',
           (22.86, 279.4))


def buck(c, X, Y, net_out, r_top, vout_txt, post_filter=None):
    s = c.s
    u = c.ic('Regulator_Switching:TPS62130', 'TPS62130RGTR', (X, Y), fp=BUCK_FP,
             fields={'MPN': 'TPS62130RGTR', 'Manufacturer': 'Texas Instruments'})
    v = s.stub(u['VIN'], 12.7)
    c.rail('VSYS', *v)
    c.p.decap_row(v, ['10u', '100n'], d=(-1, 0), pitch=7.62, sizes=['1206', '0402'])
    s.junction(v)
    c.pin_gnd(u['GND'])
    c.lbl('PWR_EN', s.stub(u['EN'], 25.4), (-1, 0))
    ss = s.stub(u['SS/TR'], 15.24)
    c.vcap(ss[0], ss[1], '3.3n', size='0402')
    de = s.stub(u['DEF'], 10.16)
    s.power('GND', de, (0, 1))
    fs = s.stub(u['FSW'], 5.08)
    s.power('GND', fs, (0, 1))
    s.no_connect(u['PG'])
    # SW -> L -> output bus
    l_, lf = c.p.L('2.2u', s.stub(u['SW'], 2.54), (1, 0), fp='Inductor_SMD:L_Coilcraft_XAL4020-XXX',
                   fields={'MPN': 'Coilcraft XAL4020-222MEC (2.2 uH, 5.9 A sat)'})
    xo = lf[0] + 5.08
    out = s.wire(lf, (xo, lf[1]))
    vos = u['VOS']
    s.wire(vos, (xo, vos[1]))
    fbp = u['FB']
    r1, r1f = c.p.R(r_top, s.stub(fbp, 5.08), (1, 0))
    fbn = P(fbp[0] + 5.08, fbp[1])
    r2, r2f = c.p.R('100k' if r_top != '499k' else '160k', fbn, (0, 1), left=True)
    c.gnd(*r2f)
    s.junction(fbn)
    bot = s.wire(out, (xo, r1f[1] + 12.7))
    s.wire(r1f, (xo, r1f[1]))
    for yy in (vos[1], r1f[1]):
        s.junction((xo, yy))
    c1 = s.wire(bot, (xo + 7.62, bot[1]))
    c.vcap(c1[0], c1[1], '22u', size='0805')
    c2 = s.wire(c1, (c1[0] + 7.62, c1[1]))
    c.vcap(c2[0], c2[1], '22u', size='0805')
    s.junction(c1)
    top = s.wire(out, (xo, out[1] - 7.62))
    s.junction(out)
    if post_filter:
        o2 = s.wire(top, (top[0] + 7.62, top[1]))
        fb_, fbf = c.p.FB('BLM21PG221SN1', o2, (1, 0), size='0805',
                          fields={'MPN': 'Murata BLM21PG221SN1 (3 A, 220R@100MHz)'})
        pf = s.wire(fbf, (fbf[0] + 5.08, fbf[1]))
        c.vcap(pf[0], pf[1], '22u', size='0805')
        pf2 = s.wire(pf, (pf[0] + 7.62, pf[1]))
        c.rail(post_filter, *pf2)
        flag(c, pf2)
        s.junction(pf)
    else:
        c.rail(net_out, *top)
        flag(c, top)
    c.note(vout_txt, (X - 20.32, Y + 30.48))
    return u


def aon(c):
    s = c.s
    for i, (val, net, fields) in enumerate((('MCP1703AT-3302E/CB', '+3V3_AON', 'always-on: STM32 VBAT/RTC, GNSS V_BCKP'),
                                            ('MCP1703AT-5002E/CB', '+5V_AUX', 'wheel encoder supply (from VSYS)'))):
        X, Y = 320.04, 60.96 + i * 40.64
        lib = 'Regulator_Linear:MCP1703Ax-330xxTT' if i == 0 else 'Regulator_Linear:MCP1703Ax-500xxTT'
        u = c.ic(lib, val, (X, Y), fp='Package_TO_SOT_SMD:SOT-23', fields={'MPN': val, 'Note': fields})
        a = s.stub(u['VI'], 10.16)
        c.rail('VBAT' if i == 0 else 'VSYS', *a)
        ci = c.vcap(a[0] - 5.08, a[1], '1u', size='0805')
        s.wire(a, ci)
        s.junction(a)
        o = s.stub(u['VO'], 10.16)
        c.rail(net, *o)
        co = c.vcap(o[0] + 5.08, o[1], '1u', size='0805')
        s.wire(o, co)
        s.junction(o)
        c.pin_gnd(u['GND'])
        c.note(fields + ' (2 uA Iq, 16 V in)', (X - 12.7, Y + 15.24))


def build(project):
    c = Ctx(project, 'power', 'Power: Soft Switch & Regulators', 100,
            comments=('VSYS (BQ25792 NVDC output, 7.0-8.4 V) feeds the bucks; VBAT (pack) feeds the always-on LDO',
                      'TPS62130 x2: +3V3 digital (3 A) and +3V8 RF pre-regulator -> ferrite -> LDOs on RF sheets',
                      'Soft power: button OR MCU PWR_HOLD drives buck EN; always-on MCP1703 for RTC / GNSS backup'))
    c.title('POWER: SOFT SWITCH & REGULATORS', 'VSYS -> TPS62130 x2 (+3V3, +3V8_RF) / MCP1703 (+5V_AUX); '
            'VBAT -> MCP1703 (+3V3_AON)')
    soft_power(c)
    buck(c, 208.28, 218.44, '+3V3', '499k', '+3V3: R1 499k / R2 160k -> 3.295 V, 2.5 MHz, 3 A')
    buck(c, 320.04, 218.44, '+3V8_PRE', '374k', '+3V8_RF: R1 374k / R2 100k -> 3.79 V, LC post-filter',
         post_filter='+3V8_RF')
    aon(c)
    c.note('PWR_FLAGs mark the real sources for ERC.', (320.04, 150.0))
    return c
