"""Shared helpers for sheet builders."""
from kisch import P
from parts import Parts, FP
from router import Router

U = 2.54


class Ctx:
    """Bundle of sheet + parts + router, with convenience motifs."""

    def __init__(self, project, name, title, base, paper='A3', comments=()):
        self.s = project.sheet(name, title, paper=paper, comments=comments)
        self.p = Parts(self.s, base)
        size = {'A3': (420, 297), 'A2': (594, 420), 'A4': (297, 210)}[paper]
        self.r = Router(self.s, size)
        self.ref = self.p.ref

    # ---- placement shortcuts
    def ic(self, lib, value, at, rot=0, fp='', prefix='U', fields=None, **kw):
        return self.s.add(lib, self.ref(prefix), value, at, rot, footprint=fp, fields=fields or {}, **kw)

    def unit(self, comp, lib, unit, at, rot=0):
        return self.s.add(lib, comp.ref, comp.value, at, rot, footprint=comp.footprint, unit=unit,
                          fields=comp.fields)

    def w(self, *pts):
        return self.s.wire(*pts)

    def rt(self, a, b, **kw):
        return self.r.route(a, b, **kw)

    def rtn(self, a, b, **kw):
        """Route a to the net that b belongs to (may T into an existing wire)."""
        return self.r.route(a, b, to_net=True, **kw)

    # ---- vertical shunt caps: pin1 at (x,y), GND below
    def vcap(self, x, y, value, size=None, gnd='GND', **kw):
        c, end = self.p.C(value, (x, y), (0, 1), size=size, **kw)
        self.s.power(gnd, end, (0, 1))
        return c['1']

    def vres(self, x, y, value, size='0805', to=None, down=True, **kw):
        """Vertical resistor pin1 at (x,y) going down (or up); `to` = power net at far end."""
        c, end = self.p.R(value, (x, y), (0, 1) if down else (0, -1), size=size, **kw)
        if to:
            self.s.power(to, end, (0, 1) if to.startswith('GND') else (0, -1))
        return c

    def rail(self, net, x, y):
        """Power symbol with its pin at (x,y), pointing up (or down for GND)."""
        self.s.power(net, (x, y), (0, 1) if net.startswith('GND') else (0, -1))
        return P(x, y)

    def gnd(self, x, y):
        self.s.power('GND', (x, y), (0, 1))
        return P(x, y)

    def hl(self, name, p, d, shape='bidirectional'):
        self.s.hlabel(name, p, d, shape)
        return P(*p)

    def lbl(self, name, p, d):
        self.s.label(name, p, d)
        return P(*p)

    def pin_gnd(self, pp, length=U):
        """Short stub from pin, then GND symbol (for bottom GND pins)."""
        end = self.s.stub(pp, length)
        self.s.power('GND', end, (0, 1))
        return end

    def pin_rail(self, pp, net, length=U):
        end = self.s.stub(pp, length)
        self.s.power(net, end, (0, -1) if not net.startswith('GND') else (0, 1))
        return end

    def gnd_bus(self, pins, y_extra=U * 2):
        """Tie a row of bottom pins together with a horizontal wire and one GND symbol."""
        pts = sorted(pins, key=lambda p: p[0])
        y = max(p[1] for p in pts) + y_extra
        for p in pts:
            self.s.wire(p, (p[0], y))
        self.s.wire((pts[0][0], y), (pts[-1][0], y))
        for p in pts[1:-1]:
            self.s.junction((p[0], y))
        mid = pts[len(pts) // 2]
        self.s.power('GND', (mid[0], y), (0, 1)) if len(pts) % 2 == 1 else \
            self.s.power('GND', (pts[0][0], y), (0, 1))
        return y

    def title(self, text, sub=None):
        self.s.text(text, (12.7, 17.78), size=3.0, bold=True)
        if sub:
            self.s.text(sub, (12.7, 22.86), size=1.5)

    def note(self, text, p, size=1.27):
        self.s.text(text, p, size=size)
