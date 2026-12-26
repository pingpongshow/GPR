"""Build the optional RTK GNSS add-on board (hardware/GPR-RTK) from Python.

usage: python3 build_rtk.py [--verify] [--export]

A mezzanine that plugs into J801 on the main board. It carries everything the ZED-F9P needs and
that the main board no longer does: the module, its dedicated low-noise LDO, the antenna SMA, the
bias tee and the RF ESD. Fit it only when the survey needs centimetre georeferencing; without it the
radar runs on the survey wheel and IMU and nothing in the sweep, the timebase or array sync changes.

Single sheet, so the content is built straight into the project's root sheet rather than into a
hierarchical block.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'sheets'))

from common import Ctx  # noqa: E402
from kisch import Project, P  # noqa: E402
from parts import Parts  # noqa: E402
from router import Router  # noqa: E402
from synth import ldo  # noqa: E402
from power import flag  # noqa: E402
from rfblocks import SMA_FP, ESD_FP  # noqa: E402

OUT = os.path.join(HERE, '..', '..', 'hardware', 'GPR-RTK')

# The mezzanine pinout, mirroring J801 on the main board. Odd pins are power and ground, even pins
# are signals, so every signal has a ground beside it.
PINOUT = [(1, '+3V8_RF'), (2, 'GNSS_TXD'), (3, 'GND'), (4, 'GNSS_RXD'),
          (5, '+3V3_AON'), (6, 'GNSS_TXD2'), (7, 'GND'), (8, 'GNSS_RXD2'),
          (9, 'GND'), (10, 'GNSS_PPS'), (11, 'GND'), (12, 'GNSS_EXTINT'),
          (13, 'GND'), (14, 'GNSS_RST_N'), (15, 'GND'), (16, 'GNSS_RTK')]


def root_ctx(project, paper='A3'):
    """A Ctx bound to the project's root sheet: this board is one sheet, not a hierarchy."""
    c = Ctx.__new__(Ctx)
    c.s = project.root
    c.p = Parts(c.s, 100)
    c.r = Router(c.s, {'A3': (420, 297), 'A4': (297, 210)}[paper])
    c.ref = c.p.ref
    return c


def build(project):
    c = root_ctx(project)
    s = c.s
    c.title('RTK GNSS ADD-ON', 'optional ZED-F9P mezzanine for the GPR-1 main board (J801)')

    # ---------------------------------------------------------------- mezzanine connector
    JX, JY = 63.5, 101.6
    j = c.ic('Connector_Generic:Conn_02x08_Odd_Even', 'TO_MAIN', (JX, JY), prefix='J',
             fp='Connector_PinHeader_1.27mm:PinHeader_2x08_P1.27mm_Vertical_SMD',
             fields={'MPN': 'Samtec CLP-108-02-L-D',
                     'Note': 'mates with J801 (FTSH-108-01-L-DV-K) on the main board'})
    for pin, net in PINOUT:
        p = s.stub(j[f'Pin_{pin}'], 10.16 if pin % 2 else 12.7)
        if net == 'GND':
            c.gnd(*p)
        elif net.startswith('+'):
            c.rail(net, *p)
        else:
            c.lbl(net, p, (-1, 0) if pin % 2 else (1, 0))
    # The main board sources these rails; PWR_FLAG tells ERC so, or every load on them reads as an
    # undriven power pin. Parked in clear space below the connector, one per rail, well spaced.
    for k, net in enumerate(('+3V8_RF', '+3V3_AON', 'GND')):
        fx = JX - 40.64 + 20.32 * k
        fy = JY + 25.4
        node = s.wire((fx, fy), (fx, fy - 7.62))
        if net == 'GND':
            s.power('GND', (fx, fy), (0, 1))
        else:
            c.rail(net, fx, fy)
        flag(c, node)
    c.note('Odd pins power and ground, even pins signals - same order as J801.', (JX - 25.4, JY + 30.48))

    # ---------------------------------------------------------------- clean supply for the module
    # The LDO lives here, beside the module, so the quiet rail is never carried across a connector.
    ldo(c, 63.5, 38.1, '+3V8_RF', '+3V3_GNSS', en_tie=True, cout='10u')

    # ---------------------------------------------------------------- ZED-F9P
    X, Y = 233.68, 127
    g = c.ic('RF_GPS:ZED-F9P', 'ZED-F9P-05B', (X, Y), fp='RF_GPS:ublox_ZED',
             fields={'MPN': 'ZED-F9P-05B', 'Manufacturer': 'u-blox'})
    vcc = s.stub(g['34'], 12.7)
    c.rail('+3V3_GNSS', *vcc)
    c.p.decap_row(vcc, ['1u', '100n'], d=(-1, 0), pitch=7.62, sizes=['0805', '0402'])
    s.junction(vcc)
    vb = s.stub(g['V_BCKP'], 20.32)
    c.rail('+3V3_AON', *vb)
    vu = s.stub(g['V_USB'], 5.08)
    s.power('GND', vu, (0, -1))
    c.gnd(*s.stub(g['48'], 2.54))
    bcap = P(X - 50.8, Y - 55.88)                 # 2.2 uF holds V_BCKP through a brown-out
    c.rail('+3V3_AON', *bcap)
    c.p.decap_row(bcap, ['2.2u'], pitch=7.62)
    c.note('V_BCKP from the main board always-on rail -> hot start and fast RTK re-fix.',
           (X - 76.2, Y - 43.18))

    # host interfaces, all arriving from the mezzanine connector
    for pin_name, net, d in (('TXD/SPI_MISO', 'GNSS_TXD', (-1, 0)),
                             ('RXD/SPI_MOSI', 'GNSS_RXD', (-1, 0)),
                             ('TXD2', 'GNSS_TXD2', (-1, 0)),
                             ('RXD2', 'GNSS_RXD2', (-1, 0)),
                             ('EXTINT', 'GNSS_EXTINT', (-1, 0)),
                             ('~{RESET}', 'GNSS_RST_N', (-1, 0)),
                             ('TIMEPULSE', 'GNSS_PPS', (1, 0))):
        c.lbl(net, s.stub(g[pin_name], 12.7), d)

    # SAFEBOOT is module-local: a pad to short to ground for firmware recovery. It never crossed to
    # the main board even when the module lived there, so it stays here.
    sb = s.stub(g['~{SAFEBOOT}'], 25.4)
    c.p.TP('SAFEBOOT', sb, d=(-1, 0))

    for pn in ('USB_DM', 'USB_DP', 'SDA/~{SPI_CS}', 'SCL/SPI_CLK', 'D_SEL', 'ANT_OFF', 'ANT_DETECT',
               '~{ANT_SHORT}', 'GEOFENCE_STAT', 'TX_READY'):
        s.no_connect(g[pn])
    c.note('D_SEL open = UART1 + I2C. USB and the antenna supervisor are unused (open).',
           (X - 30.48, Y + 38.1))

    # RTK_STAT drives the host line and a local LED: the LED is for the bench, the app shows fix
    # status in the field from the same signal.
    rk = s.stub(g['RTK_STAT'], 30.48)
    c.lbl('GNSS_RTK', s.wire(rk, (rk[0] + 15.24, rk[1])), (1, 0))
    led, le = c.p.LED('RTK', rk, (0, 1), fields={'MPN': 'green 0805'})
    r, rb = c.p.R('1k', le, (0, 1))
    s.power('+3V3_GNSS', rb, (0, 1))
    s.junction(rk)

    # ---------------------------------------------------------------- antenna chain
    rf = g['RF_IN']
    blk, bf = c.p.C('47p', s.stub(rf, 5.08), (1, 0), size='0402', fields={'Note': 'C0G, 50R line'})
    node = s.wire(bf, (bf[0] + 10.16, bf[1]))
    esdn = s.wire(node, (node[0] + 12.7, node[1]))
    ja = s.add('Connector:Conn_Coaxial', c.ref('J'), 'GNSS_ANT', (esdn[0] + 20.32, esdn[1]), 0,
               footprint=SMA_FP, fields={'MPN': 'Amphenol RF 132289 (edge SMA)',
                                         'Note': 'active L1/L2 antenna'})
    s.wire(esdn, ja['In'])
    c.gnd(*s.stub(ja['Ext'], 2.54))
    d, df = c.p.D('Device:D_TVS', 'PGB1010603MR', esdn, (0, 1), ESD_FP,
                  fields={'MPN': 'Littelfuse PGB1010603MR'})
    c.gnd(*df)
    s.junction(esdn)
    l, lt = c.p.L('47n', node, (0, -1), size='0402', left=True,
                  fields={'MPN': 'Murata LQG15HS47NJ02'})
    fb, fbt = c.p.FB('BLM15HB121SH1', lt, (0, -1), size='0603', left=True)
    s.junction(node)
    vr = s.stub(g['VCC_RF'], 7.62)
    r10, r10f = c.p.R('10', s.wire(vr, (vr[0] + 5.08, vr[1])), (1, 0))
    rn = s.wire(r10f, (r10f[0] + 5.08, r10f[1]))
    c.vcap(rn[0], rn[1], '100n', size='0402')
    s.wire(rn, (fbt[0], rn[1]), fbt)
    s.junction(rn)
    c.note('Antenna bias current limited by 10R; RF_IN ESD is mandatory (u-blox integration manual).',
           (node[0] - 12.7, Y + 20.32))
    c.note('Mount so the SMA lines up with the enclosure GNSS cutout (cart/docs/02_enclosure.md).',
           (node[0] - 12.7, Y + 25.4))
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--verify', action='store_true')
    ap.add_argument('--export', action='store_true')
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    pr = Project('GPR-RTK', 'GPR-1 optional RTK GNSS add-on', company='GPR-1 in-house', rev='A')
    c = build(pr)
    pr.write(a.out)
    print(f'built GPR-RTK: {len(c.s.comps)} symbols -> {os.path.normpath(a.out)}')

    k = '/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli'
    sch = os.path.join(a.out, 'GPR-RTK.kicad_sch')
    bad = False
    if a.verify and os.path.exists(k):
        r = subprocess.run([k, 'sch', 'erc', '--severity-all', '--exit-code-violations',
                            '-o', os.path.join(a.out, 'erc.rpt'), sch],
                           capture_output=True, text=True)
        rpt = open(os.path.join(a.out, 'erc.rpt')).read()
        kinds = {}
        for line in rpt.splitlines():
            if line.strip().startswith('['):
                kind = line.strip()[1:line.strip().index(']')]
                kinds[kind] = kinds.get(kind, 0) + 1
        print('ERC:', kinds or 'clean')
        errs = {k2: v for k2, v in kinds.items() if k2 in ('multiple_net_names', 'endpoint_off_grid')}
        bad |= bool(errs)
        if errs:
            print('  ERC gate FAIL:', errs)
    if a.export and os.path.exists(k):
        od = os.path.join(a.out, 'output')
        os.makedirs(od, exist_ok=True)
        subprocess.run([k, 'sch', 'export', 'pdf', '-o', os.path.join(od, 'GPR-RTK.pdf'), sch],
                       capture_output=True, text=True)
        subprocess.run([k, 'sch', 'export', 'netlist', '-o', os.path.join(od, 'GPR-RTK.net'), sch],
                       capture_output=True, text=True)
        import bom
        bom.run(os.path.join(od, 'GPR-RTK.net'), os.path.join(od, 'GPR-RTK-BOM.csv'),
                os.path.join(od, 'BOM.md'), title='RTK GNSS mezzanine', builder='build_rtk.py', doc_no='')
        print(f'exported to {os.path.normpath(od)}')
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
