"""Sheet 4: TX chain - DSA, gain block, loop-back tap, TX antenna switch, RF LDO."""
from common import Ctx
from kisch import P
from synth import ldo
from rfblocks import dsa, gain_block, spdt, antenna_port


def build(project):
    c = Ctx(project, 'rf_tx', 'RF Transmit Chain', 400,
            comments=('TX PLL RFOUTA -> PE4312 (0-31.5 dB) -> TRF37A73 (+12 dB) -> AS179 -> TX_A/TX_B',
                      'Loop-back tap: 1k + 10 dB pad -> RX calibration port (time-zero/drift tracking)',
                      'All RF parts 0402; 50 ohm CPWG lines; DC blocks 1 nF C0G'))
    c.title('RF TRANSMIT CHAIN', 'Programmable TX level: PLL (-4..+5 dBm) x DSA (0..31.5 dB) -> approx -30..+15 dBm conducted')
    s = c.s
    # RF LDO (shared by TX and RX front-end parts)
    ldo(c, 50.8, 48.26, '+3V8_RF', '+3V3_RF', en_label='RF_EN', cout='10u')
    c.note('+3V3_RF: TX amp 55 mA, LNA 55 mA, 2x mixer 10 mA, DSAs, switches (~140 mA)', (30.48, 78.74))

    y = 147.32
    # input from the TX synthesizer (already DC blocked on the synth sheet)
    c.hl('TX_RF', (30.48, y), (-1, 0), 'input')
    u_dsa, rf1, rf2 = dsa(c, (78.74, y + 12.7), 'DSAT_LE', powerup_max=True)
    s.wire((30.48, y), rf1)
    c.note('TX DSA powers up at 31.5 dB (all bits tied high)', (60.96, y + 38.1))
    # DSA -> DC block -> amp
    cb, cbf = c.p.C('1n', s.stub(rf2, 12.7), (1, 0), size='0402')
    amp, rfin, onode = gain_block(c, (160.02, y), 'TXAMP_PD')
    c.rt(cbf, rfin)
    # amp output -> DC block -> tap node -> DC block -> switch common
    c1, c1f = c.p.C('1n', s.wire(onode, (onode[0] + 5.08, onode[1])), (1, 0), size='0402')
    s.junction(onode)
    tap = s.wire(c1f, (c1f[0] + 7.62, c1f[1]))
    c2, c2f = c.p.C('1n', tap, (1, 0), size='0402')
    sw = spdt(c, (256.54, y + 2.54 - 2.54), 'TXSW_V1', 'TXSW_V2')
    c.rt(c2f, sw['J1'])
    # loop-back tap: 1k series + 10 dB pi pad -> RX_CAL
    rt_, rtf = c.p.R('1k', tap, (0, 1), size='0402')
    s.junction(tap)
    pad_in = s.wire(rtf, (rtf[0], rtf[1] + 5.08))
    c.p.R('95.3', pad_in, (-1, 0), size='0402')
    sh1 = P(pad_in[0] - 7.62, pad_in[1])
    c.gnd(*s.wire(sh1, (sh1[0], sh1[1] + 2.54)))
    r_ser, r_ser_f = c.p.R('71.5', pad_in, (1, 0), size='0402')
    s.junction(pad_in)
    sh2, _ = c.p.R('95.3', r_ser_f, (0, 1), size='0402')
    c.gnd(*_)
    out = s.wire(r_ser_f, (r_ser_f[0] + 12.7, r_ser_f[1]))
    s.junction(r_ser_f)
    c.hl('RX_CAL', out, (1, 0), 'output')
    c.note('Loop-back coupling approx -36 dB (1k tap + 10 dB pad)', (pad_in[0] - 20.32, pad_in[1] + 15.24))
    # switch throws -> DC block -> ESD -> SMA
    for pin, name, dy in ((sw['J2'], 'TX_A', 17.78), (sw['J3'], 'TX_B', -17.78)):
        a = s.stub(pin, 5.08)
        b = s.wire(a, (a[0], pin[1] + dy), (a[0] + 5.08, pin[1] + dy))
        cc, ccf = c.p.C('1n', b, (1, 0), size='0402')
        antenna_port(c, ccf, name, '')
    c.note('AS179 truth table: V1=H,V2=L -> J1-J3 (TX_B);  V1=L,V2=H -> J1-J2 (TX_A)', (231.14, y + 25.4))
    c.note('Hardware deadman: TX_RF_GATE (io sheet) mutes TX PLL RF output when SCAN trigger released.',
           (30.48, 250.0))
    return c
