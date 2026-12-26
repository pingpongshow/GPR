"""Part helpers: default footprints, auto reference numbering, common motifs."""
from kisch import P, libsym

FP = {
    'R0805': 'Resistor_SMD:R_0805_2012Metric',
    'R0603': 'Resistor_SMD:R_0603_1608Metric',
    'R0402': 'Resistor_SMD:R_0402_1005Metric',
    'R1206': 'Resistor_SMD:R_1206_3216Metric',
    'C0805': 'Capacitor_SMD:C_0805_2012Metric',
    'C0603': 'Capacitor_SMD:C_0603_1608Metric',
    'C0402': 'Capacitor_SMD:C_0402_1005Metric',
    'C1206': 'Capacitor_SMD:C_1206_3216Metric',
    'L0805': 'Inductor_SMD:L_0805_2012Metric',
    'L0603': 'Inductor_SMD:L_0603_1608Metric',
    'L0402': 'Inductor_SMD:L_0402_1005Metric',
    'FB0805': 'Inductor_SMD:L_0805_2012Metric',
    'FB0603': 'Inductor_SMD:L_0603_1608Metric',
    'LED0805': 'LED_SMD:LED_0805_2012Metric',
    'SOD123': 'Diode_SMD:D_SOD-123',
    'SOD323': 'Diode_SMD:D_SOD-323',
    'SOT23': 'Package_TO_SOT_SMD:SOT-23',
    'SMA_EDGE': 'Connector_Coaxial:SMA_Amphenol_132289_EdgeMount',
    'TP': 'TestPoint:TestPoint_Pad_D1.5mm',
}


class Refs:
    """Per-sheet reference designator allocation: sheet N uses N01..N99."""

    def __init__(self, base):
        self.base = base
        self.n = {}

    def __call__(self, prefix):
        k = self.n.get(prefix, 0) + 1
        self.n[prefix] = k
        return f'{prefix}{self.base + k}'


class Parts:
    def __init__(self, sheet, base):
        self.s = sheet
        self.ref = Refs(base)

    # ---- two-terminal parts: pin1 at point a, extending in direction d
    def R(self, value, a, d, size='0805', **kw):
        return self.s.two('Device:R', self.ref('R'), value, a, d, footprint=FP['R' + size], **kw)

    def C(self, value, a, d, size=None, **kw):
        if size is None:
            size = '0805'
        return self.s.two('Device:C', self.ref('C'), value, a, d, footprint=FP['C' + size], **kw)

    def L(self, value, a, d, size='0805', fp=None, **kw):
        return self.s.two('Device:L', self.ref('L'), value, a, d, footprint=fp or FP['L' + size], **kw)

    def FB(self, value, a, d, size='0805', **kw):
        return self.s.two('Device:FerriteBead_Small', self.ref('FB'), value, a, d, footprint=FP['FB' + size], **kw)

    def D(self, lib, value, a, d, fp, **kw):
        return self.s.two(lib, self.ref('D'), value, a, d, footprint=fp, **kw)

    def LED(self, value, a, d, **kw):
        return self.s.two('Device:LED', self.ref('D'), value, a, d, footprint=FP['LED0805'], **kw)

    def TP(self, name, a, d=(0, -1)):
        """Test point with its pin at a; body extends in direction d."""
        from kisch import xform, libsym
        rot = {(0, -1): 0, (0, 1): 180, (1, 0): 270, (-1, 0): 90}[tuple(d)]
        pin = libsym('Connector:TestPoint').pins[0]
        dx, dy = xform(pin['x'], pin['y'], rot)
        pos = {0: ((2.54, -3.81, ['left']), (2.54, -1.27, ['left'])),
               180: ((2.54, 3.81, ['left']), (2.54, 6.35, ['left'])),
               270: ((1.27, -3.81, ['left']), (1.27, -1.27 - 5.08, ['left'])),
               90: ((-1.27, -3.81, ['right']), (-1.27, -6.35, ['right']))}[rot]
        return self.s.add('Connector:TestPoint', self.ref('TP'), name, (a[0] - dx, a[1] - dy), rot,
                          footprint=FP['TP'], ref_pos=pos[0] + ((0,) if rot in (0, 180) else (90,)),
                          val_pos=pos[1] + ((0,) if rot in (0, 180) else (90,)))

    # ---- motifs
    def cap_to_gnd(self, a, value, size=None, gnd='GND', d=(0, 1), **kw):
        """Cap from point a going in direction d, far end to ground symbol."""
        c, end = self.C(value, a, d, size=size, **kw)
        self.s.power(gnd, end, (0, 1) if d[1] >= 0 else (0, -1)) if gnd.startswith('GND') else self.s.power(gnd, end)
        return c

    def decap_row(self, start, values, d=(1, 0), pitch=5.08, gnd='GND', down=True, size=None, sizes=None):
        """Extend a rail from `start` in direction d, hanging caps down (or up) to GND.
        Returns the far end point of the rail."""
        cur = P(*start)
        n = len(values)
        for i, v in enumerate(values):
            nxt = P(cur[0] + d[0] * pitch, cur[1] + d[1] * pitch)
            self.s.wire(cur, nxt)
            if i < n - 1 or True:
                pass
            sz = sizes[i] if sizes else size
            self.cap_to_gnd(nxt, v, size=sz, gnd=gnd, d=(0, 1) if down else (0, -1))
            cur = nxt
        # junctions at every tap except the last
        pts = [P(start[0] + d[0] * pitch * (i + 1), start[1] + d[1] * pitch * (i + 1)) for i in range(n)]
        for p in pts[:-1]:
            self.s.junction(p)
        return cur

    def pullup(self, pp, value, rail, length=5.08, d=None):
        """Resistor from a pin/point toward a rail symbol (pin -> stub -> R -> rail)."""
        d = d or pp.out
        c, end = self.R(value, pp, d) if length == 0 else self.R(value, self.s.stub(pp, length, d), d)
        self.s.power(rail, end, d) if not rail.startswith('GND') else self.s.power(rail, end, d)
        return c
