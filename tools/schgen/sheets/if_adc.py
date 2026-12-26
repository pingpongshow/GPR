"""Sheet 6: IF amplifiers (THS4521 FDA x2) -> STM32 differential ADC inputs, +3V3A analog LDO."""
from common import Ctx
from kisch import P
from synth import ldo


def channel(c, X, Y, inp, inn, outp, outn, tag):
    s = c.s
    u = c.ic('Amplifier_Difference:THS4521IDGK', 'THS4521IDGK', (X, Y),
             fp='Package_SO:VSSOP-8_3x3mm_P0.65mm',
             fields={'MPN': 'THS4521IDGKR', 'Manufacturer': 'Texas Instruments'})
    # supplies
    c.rail('+3V3A', *s.stub(u['V_{S+}'], 5.08))
    c.gnd(*s.stub(u['V_{S-}'], 5.08))
    # PD high = on (tied to +3V3A)
    s.power('+3V3A', s.stub(u['~{PD}'], 2.54), (-1, 0))
    # VOCM: internal mid-supply divider (= VREF+/2 since VREF+ = +3V3A); 220n bypass
    vo = s.stub(u['V_{OCM}'], 5.08)
    cv, cvf = c.p.C('220n', vo, (-1, 0), size='0805', ref_pos=(0, -2.286, ['right']),
                    val_pos=(0, -2.286, ['left']))
    s.power('GND', cvf, (-1, 0))
    # inputs: AC couple 1u + Rg 330R
    for pin, lab, sign in ((u['+'], inp, -1), (u['-'], inn, 1)):
        node = P(X - 30.48, pin[1])
        s.wire(pin, node)
        rg, rgf = c.p.R('330', node, (-1, 0))
        cc, ccf = c.p.C('1u', rgf, (-1, 0))
        c.hl(lab, s.wire(ccf, (ccf[0] - 5.08, ccf[1])), (-1, 0), 'input')
        # feedback Rf || Cf to the opposite output
        out = u['5'] if sign < 0 else u['4']
        onode = P(X + 17.78, out[1])
        s.wire(out, onode)
        y1 = pin[1] + sign * 12.7
        y2 = pin[1] + sign * 20.32
        a1 = s.wire(node, (node[0], y1))
        a2 = s.wire(a1, (node[0], y2))
        rf, rff = c.p.R('4.99k', a1, (1, 0))
        cf, cff = c.p.C('68p', a2, (1, 0))
        b1 = s.wire(rff, (onode[0], y1))
        b2 = s.wire(cff, (onode[0], y2))
        s.wire(b2, b1)
        s.wire(b1, onode)
        s.junction(node)
        s.junction(a1)
        s.junction(b1)
        s.junction(onode)
        # output: 47R + 1n to GND (anti-alias / ADC kickback), then to MCU
        ro, rof = c.p.R('47', onode, (1, 0))
        cn = s.wire(rof, (rof[0] + 5.08, rof[1]))
        c.p.C('1n', cn, (0, sign), size='0805')
        c.gnd(cn[0], cn[1] + sign * 7.62) if sign > 0 else s.power('GND', (cn[0], cn[1] - 7.62), (0, -1))
        s.junction(cn)
        c.hl(outp if sign > 0 else outn, s.wire(cn, (cn[0] + 10.16, cn[1])), (1, 0), 'output')
    c.note(f'{tag}: G = 4.99k/(330+~170 source) ~ 10 V/V, f-3dB ~ 470 kHz (Rf||68p)', (X - 43.18, Y + 38.1))
    return u


def build(project):
    c = Ctx(project, 'if_adc', 'IF Amplifiers & ADC Drivers', 600,
            comments=('LT5560 IF (200 kHz, 200R pull-ups) -> 1u AC couple -> THS4521 G~10 -> 47R/1n -> STM32 ADC',
                      'MEAS -> ADC2 ch5 (PB1/PB0), REF -> ADC1 ch4 (PC4/PC5): dual regular simultaneous mode',
                      '+3V3A also supplies STM32 VDDA and VREF+ (VOCM = VREF+/2 automatically)'))
    c.title('IF AMPLIFIERS & ADC DRIVERS', 'Fully differential, DC-referenced to VREF+/2; IF bandwidth ~470 kHz')
    s = c.s
    ldo(c, 45.72, 50.8, '+3V8_RF', '+3V3A', en_tie=True, cout='10u')
    # group bypass for the two FDAs (place at pins 3 of U602/U603)
    pt = P(101.6, 45.72)
    c.rail('+3V3A', *pt)
    c.p.decap_row(pt, ['100n', '100n', '10u'], pitch=7.62, sizes=['0402', '0402', '0805'])
    c.note('FDA supply bypass: one 100n at each VS+ pin, 10u shared', (99.06, 66.04))
    channel(c, 203.2, 101.6, 'IF_MEAS_P', 'IF_MEAS_N', 'ADC_MEAS_P', 'ADC_MEAS_N', 'MEAS')
    channel(c, 203.2, 198.12, 'IF_REF_P', 'IF_REF_N', 'ADC_REF_P', 'ADC_REF_N', 'REF')
    c.note('Full scale: +/-3.3 V differential (6.6 Vpp). Mixer IF at -20 dBm in -> ~1.3 Vpp at ADC.', (30.48, 262.0))
    return c
