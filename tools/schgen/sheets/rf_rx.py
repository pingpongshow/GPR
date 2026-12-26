"""Sheet 5: RX chain - antenna select, cal select, DSA, LNA, MEAS + REF mixers."""
from common import Ctx
from kisch import P
from rfblocks import dsa, gain_block, spdt, rx_port, pad, mixer


def build(project):
    c = Ctx(project, 'rf_rx', 'RF Receive Chain & Mixers', 500,
            comments=('RX_A/RX_B -> AS179 (antenna select) -> AS179 (cal select) -> PE4312 -> TRF37A73 LNA',
                      'LT5560 x2: MEAS (antenna) and REF (TX PLL RFOUTB) mixed with LO (f + 200 kHz)',
                      'Low IF 200 kHz: 200R pull-ups on the open-collector IF outputs (datasheet low-IF app)'))
    c.title('RF RECEIVE CHAIN & MIXERS', 'MEAS/REF ratio per frequency step cancels PLL relock phase and TX drift')
    s = c.s
    y = 106.68
    # ---------------------------------------------------------------- antenna ports + select switch
    ja, pa = rx_port(c, 25.4, y - 10.16, 'RX_A')
    jb, pb = rx_port(c, 25.4, y + 22.86, 'RX_B')
    sw1 = spdt(c, (93.98, y + 2.54), 'RXSW_V1', 'RXSW_V2', mirror='y')
    for src, pin in ((pa, sw1['J2']), (pb, sw1['J3'])):
        cc, ccf = c.p.C('1n', src, (1, 0), size='0402')
        c.rt(ccf, pin)
    c.note('RXSW: V1=H,V2=L -> RX_B ; V1=L,V2=H -> RX_A', (68.58, y + 38.1))
    # cal select switch: J2 = antenna path, J3 = internal loop-back from TX tap
    sw2 = spdt(c, (152.4, y + 2.54), 'CALSW_V1', 'CALSW_V2', mirror='y')
    c12, c12f = c.p.C('1n', s.stub(sw1['J1'], 5.08), (1, 0), size='0402')
    c.rt(c12f, sw2['J2'])
    cal_in = P(116.84, y + 30.48)
    c.hl('RX_CAL', cal_in, (-1, 0), 'input')
    cc2, cc2f = c.p.C('1n', cal_in, (1, 0), size='0402')
    c.rt(cc2f, sw2['J3'])
    c.note('CALSW: V1=H,V2=L -> loop-back ; V1=L,V2=H -> antenna', (132.08, y + 38.1))
    # ---------------------------------------------------------------- DSA + LNA
    u_dsa, rf1, rf2 = dsa(c, (210.82, y + 12.7 - 2.54), 'DSAR_LE', powerup_max=False)
    c3, c3f = c.p.C('1n', s.stub(sw2['J1'], 5.08), (1, 0), size='0402')
    c.rt(c3f, rf1)
    c4, c4f = c.p.C('1n', s.stub(rf2, 12.7), (1, 0), size='0402')
    lna, rfin, onode = gain_block(c, (294.64, y + 2.54 - 2.54 + 2.54 * 0 + 0), 'LNA_PD')
    c.rt(c4f, rfin)
    c5, c5f = c.p.C('1n', s.wire(onode, (onode[0] + 5.08, onode[1])), (1, 0), size='0402')
    s.junction(onode)
    # ---------------------------------------------------------------- MEAS mixer
    # LO inputs come from the synth sheet as hierarchical labels
    lo_meas = c.hl('LO_MEAS', (284.48, y + 55.88), (-1, 0), 'input')
    mm = mixer(c, (360.68, y + 50.8), c5f, lo_meas, 'IF_MEAS_P', 'IF_MEAS_N', en='MIX_EN', name='MMEAS')
    c.note('MEAS mixer', (381.0, y + 72.39), size=1.8)
    # ---------------------------------------------------------------- REF mixer
    yr = 223.52
    ref_in = c.hl('REF_RF', (215.9, yr + 5.08), (-1, 0), 'input')
    po = pad(c, s.wire(ref_in, (ref_in[0] + 10.16, ref_in[1])), 20)
    c.note('20 dB pad: the REF channel has no DSA to auto-range with, so it is padded to sit',
           (220.98, yr + 20.32))
    c.note('10-11 dB below mixer clip across the whole PLL output range.', (220.98, yr + 25.4))
    cr, crf = c.p.C('1n', s.wire(po, (po[0] + 5.08, po[1])), (1, 0), size='0402')
    lo_ref = c.hl('LO_REF', (284.48, yr + 10.16), (-1, 0), 'input')
    mr = mixer(c, (360.68, yr + 5.08), crf, lo_ref, 'IF_REF_P', 'IF_REF_N', en='MIX_EN', name='MREF')
    c.note('REF mixer', (381.0, yr + 26.67), size=1.8)
    # MIX_EN default low
    c.note('MIX_EN: 100k pull-down on MCU side; LT5560 EN must not exceed VCC+0.3 V', (30.48, 270.0))
    return c
