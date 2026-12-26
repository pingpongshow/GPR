"""kisch - a small programmatic KiCad (v10) schematic writer.

Design goals
  * embed real KiCad library symbols (flattened) so files are self-contained
  * place parts on a 1.27 mm grid, draw real wires between pins
  * record the *intended* connectivity of every wire/label/power symbol so the
    result can be diffed against KiCad's own netlist export (see verify.py)
"""
import copy
import math
import os
import uuid as _uuid

from sexpr import Atom, parse, dump, find, find_all

KICAD_SYMDIR = '/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols'
PROJECT_LIBDIR = os.path.join(os.path.dirname(__file__), '..', '..', 'hardware', 'GPR-main', 'lib')
SCH_VERSION = 20260306
GRID = 1.27

A = Atom
YES, NO = A('yes'), A('no')


def uid(seed=None):
    if seed is None:
        return str(_uuid.uuid4())
    return str(_uuid.uuid5(_uuid.NAMESPACE_URL, 'gpr/' + seed))


def snap(v):
    return round(round(v / GRID) * GRID, 4)


def P(x, y):
    return (round(x, 4), round(y, 4))


# ---------------------------------------------------------------- libraries
_libcache = {}


def _load_lib(lib):
    if lib not in _libcache:
        path = os.path.join(KICAD_SYMDIR, lib + '.kicad_sym')
        if not os.path.exists(path):
            path = os.path.join(PROJECT_LIBDIR, lib + '.kicad_sym')
        tree = parse(open(path).read())
        _libcache[lib] = {s[1]: s for s in find_all(tree, 'symbol')}
    return _libcache[lib]


# Pin electrical-type corrections applied to embedded symbol copies.
# (library symbol pin types that are wrong for ERC purposes or datasheet-required connections)
PIN_FIX = {
    ('Timer_PLL:ADF4351', '25'): 'output',          # LD is a push-pull output
    ('RF_Amplifier:TRF37A73', '3'): 'passive',      # "NC" pins must be grounded per datasheet
    ('RF_Amplifier:TRF37A73', '4'): 'passive',
    ('RF_Amplifier:TRF37A73', '6'): 'passive',
    ('RF_Amplifier:TRF37A73', '8'): 'passive',
}


class LibSymbol:
    def __init__(self, libid):
        self.libid = libid
        lib, name = libid.split(':', 1)
        syms = _load_lib(lib)
        node = copy.deepcopy(syms[name])
        ext = find(node, 'extends')
        if ext is not None:
            parent = copy.deepcopy(syms[ext[1]])
            pname = ext[1]
            child_props = {p[1]: p for p in find_all(node, 'property')}
            newnode = [A('symbol'), name]
            for item in parent[2:]:
                if isinstance(item, list) and item[0] == 'property' and item[1] in child_props:
                    newnode.append(child_props.pop(item[1]))
                elif isinstance(item, list) and item[0] == 'symbol':
                    item[1] = name + item[1][len(pname):]
                    newnode.append(item)
                else:
                    newnode.append(item)
            # extra child-only props go before first sub-symbol
            idx = next(i for i, it in enumerate(newnode) if isinstance(it, list) and it[0] == 'symbol')
            for p in child_props.values():
                newnode.insert(idx, p)
            node = newnode
        self.name = name
        node[1] = libid
        self.node = node
        self.power = find(node, 'power') is not None
        self.props = {p[1]: p for p in find_all(node, 'property')}
        self.pins = []  # dicts
        for sub in find_all(node, 'symbol'):
            for pin in find_all(sub, 'pin'):
                fix = PIN_FIX.get((libid, find(pin, 'number')[1]))
                if fix:
                    pin[1] = A(fix)
        for sub in find_all(node, 'symbol'):
            parts = sub[1].rsplit('_', 2)
            unit, body = int(parts[1]), int(parts[2])
            for pin in find_all(sub, 'pin'):
                at = find(pin, 'at')
                nm = find(pin, 'name')[1]
                num = find(pin, 'number')[1]
                hidden = any(isinstance(x, list) and x[0] == 'hide' and x[1] == 'yes' for x in pin) or \
                    A('hide') in pin
                ln = find(pin, 'length')
                self.pins.append(dict(num=num, name=nm, etype=str(pin[1]), x=float(at[1]), y=float(at[2]),
                                      ang=float(at[3]), unit=unit, body=body, hidden=hidden,
                                      len=float(ln[1]) if ln else 2.54))
        self.units = sorted({p['unit'] for p in self.pins if p['unit'] > 0}) or [1]

    def pins_for_unit(self, unit):
        return [p for p in self.pins if p['unit'] in (0, unit) and p['body'] in (0, 1)]


_symcache = {}


def libsym(libid):
    if libid not in _symcache:
        _symcache[libid] = LibSymbol(libid)
    return _symcache[libid]


# ---------------------------------------------------------------- geometry
def xform(x, y, rot, mirror=None):
    """Library coordinates (Y up) -> schematic offset (Y down).
    KiCad applies the rotation first, then the mirror in schematic space."""
    if rot == 0:
        sx, sy = x, -y
    elif rot == 90:
        sx, sy = -y, -x
    elif rot == 180:
        sx, sy = -x, y
    elif rot == 270:
        sx, sy = y, x
    else:
        raise ValueError(rot)
    if mirror == 'x':      # up/down flip
        sy = -sy
    elif mirror == 'y':    # left/right flip
        sx = -sx
    return sx, sy


DIRV = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}


class PinPt(tuple):
    """A schematic point that knows which pin it belongs to."""

    def __new__(cls, x, y, comp, pin):
        t = super().__new__(cls, (round(x, 4), round(y, 4)))
        t.comp = comp
        t.pin = pin
        return t

    @property
    def out(self):
        return self.comp.pin_out(self.pin)

    def go(self, dist, d=None):
        """Point `dist` mm outward from this pin (or in direction d)."""
        dx, dy = d if d else self.out
        return P(self[0] + dx * dist, self[1] + dy * dist)


class Comp:
    def __init__(self, sheet, libid, ref, value, at, rot=0, mirror=None, footprint='', fields=None,
                 unit=1, hide_value=False, ref_pos=None, val_pos=None, dnp=False):
        self.sheet = sheet
        self.ls = libsym(libid)
        self.libid = libid
        self.ref = ref
        self.value = value
        self.at = P(snap(at[0]), snap(at[1]))
        self.rot = rot
        self.mirror = mirror
        self.footprint = footprint
        self.fields = fields or {}
        self.unit = unit
        self.hide_value = hide_value
        self.ref_pos = ref_pos
        self.val_pos = val_pos
        self.dnp = dnp
        self.uuid = uid(sheet.name + '/' + ref + '/' + str(unit))
        self._pins = {}
        for p in self.ls.pins_for_unit(unit):
            self._pins.setdefault(p['num'], p)
        self.used = set()

    # pin lookup by number or unique name
    def _find(self, key):
        key = str(key)
        if key in self._pins:
            return self._pins[key]
        cands = [p for p in self._pins.values() if p['name'] == key]
        if len(cands) == 1:
            return cands[0]
        if len(cands) > 1 and len({(p['x'], p['y']) for p in cands}) == 1:
            vis = [p for p in cands if not p['hidden']]
            return (vis or cands)[0]
        if len(cands) > 1:
            raise KeyError(f'{self.ref}: pin name {key} ambiguous: {[c["num"] for c in cands]}')
        raise KeyError(f'{self.ref} ({self.libid}): no pin {key}; have {sorted(set(p["name"] for p in self._pins.values()))}')

    def pins_named(self, name):
        return [PinPt(*self._abs(p), self, p['num']) for p in self._pins.values() if p['name'] == name]

    def _abs(self, p):
        dx, dy = xform(p['x'], p['y'], self.rot, self.mirror)
        return self.at[0] + dx, self.at[1] + dy

    def p(self, key):
        pin = self._find(key)
        return PinPt(*self._abs(pin), self, pin['num'])

    __getitem__ = p

    def pin_out(self, num):
        pin = self._pins[str(num)]
        vx, vy = DIRV[int(pin['ang']) % 360]
        dx, dy = xform(vx, vy, self.rot, self.mirror)
        return (-round(dx), -round(dy))

    def all_pins(self):
        return [PinPt(*self._abs(p), self, p['num']) for p in self._pins.values()]

    def node(self, project, path):
        n = [A('symbol'), [A('lib_id'), self.libid], [A('at'), self.at[0], self.at[1], self.rot]]
        if self.mirror:
            n.append([A('mirror'), A(self.mirror)])
        n += [[A('unit'), self.unit], [A('body_style'), 1], [A('exclude_from_sim'), NO],
              [A('in_bom'), NO if self.ls.power or self.ref.startswith('#') else YES],
              [A('on_board'), NO if self.ls.power else YES], [A('in_pos_files'), YES],
              [A('dnp'), YES if self.dnp else NO], [A('uuid'), self.uuid]]
        props = [('Reference', self.ref), ('Value', self.value), ('Footprint', self.footprint),
                 ('Datasheet', self._libprop('Datasheet')), ('Description', self._libprop('Description'))]
        for k, v in self.fields.items():
            props.append((k, v))
        vertical = self.rot in (90, 270)
        for i, (k, v) in enumerate(props):
            if k not in ('Reference', 'Value', 'Footprint', 'Datasheet', 'Description') and v == '':
                continue
            hide = k not in ('Reference', 'Value') or (k == 'Value' and self.hide_value) or \
                (self.ls.power and k == 'Reference')
            pos, ang, just = self._prop_pos(k)
            e = [A('effects'), [A('font'), [A('size'), 1.27, 1.27]]]
            if just:
                e.append([A('justify')] + [A(j) for j in just])
            if k == 'Value' and len(str(v)) > 0:
                pass
            pn = [A('property'), k, v, [A('at'), pos[0], pos[1], ang], [A('show_name'), NO],
                  [A('do_not_autoplace'), NO]]
            if hide:
                pn.append([A('hide'), YES])
            pn.append(e)
            n.append(pn)
        for num in sorted(self._pins, key=str):
            n.append([A('pin'), num, [A('uuid'), uid(self.uuid + '/pin/' + num)]])
        n.append([A('instances'), [A('project'), project, [A('path'), path, [A('reference'), self.ref],
                                                              [A('unit'), self.unit]]]])
        return n

    def _libprop(self, k):
        p = self.ls.props.get(k)
        return p[2] if p else ''

    def _prop_pos(self, k):
        """Return (pos, angle, justify) for a property."""
        override = {'Reference': self.ref_pos, 'Value': self.val_pos}.get(k)
        lp = self.ls.props.get(k)
        if override is not None:
            # override given as (dx, dy[, justify]) relative to symbol origin in schematic space
            dx, dy = override[0], override[1]
            just = override[2] if len(override) > 2 else ['left']
            ang = override[3] if len(override) > 3 else (90 if self.rot in (90, 270) else 0)
            # KiCad stores field angles relative to the symbol; text whose net direction is 180 deg
            # is drawn upright with mirrored justification, so pre-flip it.
            if (self.rot + ang) % 360 == 180:
                just = [{'left': 'right', 'right': 'left', 'top': 'bottom', 'bottom': 'top'}.get(j, j) for j in just]
            return P(self.at[0] + dx, self.at[1] + dy), ang, just
        if lp is None:
            return self.at, 0, None
        at = find(lp, 'at')
        dx, dy = xform(float(at[1]), float(at[2]), self.rot, self.mirror)
        ang = (float(at[3]) + self.rot) % 180
        eff = find(lp, 'effects')
        just = None
        if eff is not None:
            j = find(eff, 'justify')
            if j is not None:
                just = [str(x) for x in j[1:]]
                if self.rot in (180,) or (self.rot == 90 and float(at[3]) == 90):
                    just = [{'left': 'right', 'right': 'left'}.get(x, x) for x in just]
        return P(self.at[0] + dx, self.at[1] + dy), int(ang), just


# ---------------------------------------------------------------- union-find for intent
class UF:
    def __init__(self):
        self.p = {}

    def f(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def u(self, a, b):
        ra, rb = self.f(a), self.f(b)
        if ra != rb:
            self.p[ra] = rb


def on_segment(pt, a, b):
    (x, y), (x1, y1), (x2, y2) = pt, a, b
    if abs(x1 - x2) < 1e-6 and abs(x - x1) < 1e-6:
        return min(y1, y2) - 1e-6 <= y <= max(y1, y2) + 1e-6
    if abs(y1 - y2) < 1e-6 and abs(y - y1) < 1e-6:
        return min(x1, x2) - 1e-6 <= x <= max(x1, x2) + 1e-6
    return False


# ---------------------------------------------------------------- sheet
POWER_SYMS = {
    'GND': 'power:GND', 'GNDA': 'power:GNDA', 'PWR_FLAG': 'power:PWR_FLAG',
}


class Sheet:
    def __init__(self, project, name, title, paper='A3', rev='A', company='', comments=(), file=None):
        self.project = project
        self.file = file or ('sheets/%s.kicad_sch' % name)
        self.name = name
        self.title = title
        self.paper = paper
        self.rev = rev
        self.company = company
        self.comments = list(comments)
        self.uuid = uid('sheet/' + name)
        self.comps = []
        self.items = []          # raw nodes (wires, labels, junctions, text ...)
        self.segments = []       # wire segments for intent/junction logic
        self.uf = None           # set by Project.add_sheet
        self.pwr_count = 0
        self.hlabels = {}        # name -> shape
        self.nc = []
        self.pinpts = {}         # (x,y) -> list of (ref, pin)
        self.path = None         # instance path, set by project

    # ---- parts
    def add(self, libid, ref, value, at, rot=0, **kw):
        c = Comp(self, libid, ref, value, at, rot, **kw)
        self.comps.append(c)
        for pp in c.all_pins():
            self.pinpts.setdefault((pp[0], pp[1]), []).append((c.ref, pp.pin))
            self.uf.f(('pin', c.ref, pp.pin))
        self.project.register_ref(c)
        return c

    def _pt(self, p):
        p = P(p[0], p[1])
        if isinstance(p, PinPt):
            pass
        return p

    def _touch(self, p):
        key = ('pt', self.name) + P(p[0], p[1])
        # link any pins sitting exactly here
        for ref, pin in self.pinpts.get(P(p[0], p[1]), []):
            self.uf.u(key, ('pin', ref, pin))
        return key

    # ---- wires
    def wire(self, *pts):
        pts = [P(p[0], p[1]) for p in pts]
        for a, b in zip(pts, pts[1:]):
            if a == b:
                continue
            if abs(a[0] - b[0]) > 1e-6 and abs(a[1] - b[1]) > 1e-6:
                raise ValueError(f'{self.name}: non-orthogonal wire {a}->{b}')
            self.items.append([A('wire'), [A('pts'), [A('xy'), a[0], a[1]], [A('xy'), b[0], b[1]]],
                               [A('stroke'), [A('width'), 0], [A('type'), A('default')]],
                               [A('uuid'), uid(f'{self.name}/w/{a}/{b}/{len(self.items)}')]])
            self.segments.append((a, b))
            self.uf.u(self._touch(a), self._touch(b))
        return pts[-1]

    def route(self, a, b, first='h'):
        """Orthogonal L route from a to b."""
        a, b = P(*a), P(*b)
        if a[0] == b[0] or a[1] == b[1]:
            return self.wire(a, b)
        mid = (b[0], a[1]) if first == 'h' else (a[0], b[1])
        return self.wire(a, mid, b)

    def route_z(self, a, b, xmid=None, ymid=None):
        """Z-shaped route: horizontal-vertical-horizontal at xmid (or V-H-V at ymid)."""
        a, b = P(*a), P(*b)
        if xmid is not None:
            return self.wire(a, (xmid, a[1]), (xmid, b[1]), b)
        return self.wire(a, (a[0], ymid), (b[0], ymid), b)

    def junction(self, p):
        p = P(*p)
        self.items.append([A('junction'), [A('at'), p[0], p[1]], [A('diameter'), 0],
                           [A('color'), 0, 0, 0, 0], [A('uuid'), uid(f'{self.name}/j/{p}')]])
        key = self._touch(p)
        for a, b in self.segments:
            if on_segment(p, a, b):
                self.uf.u(key, self._touch(a))

    def no_connect(self, p):
        p = P(*p)
        self.items.append([A('no_connect'), [A('at'), p[0], p[1]], [A('uuid'), uid(f'{self.name}/nc/{p}')]])
        self.nc.append(p)

    # ---- labels
    def _label_node(self, kind, name, p, ang, shape=None, just=None):
        p = P(*p)
        n = [A(kind), name]
        if shape:
            n.append([A('shape'), A(shape)])
        n.append([A('at'), p[0], p[1], ang])
        if kind != 'label':
            n.append([A('fields_autoplaced'), YES])
        e = [A('effects'), [A('font'), [A('size'), 1.27, 1.27]]]
        if just is None:
            just = 'right' if ang in (180, 270) else 'left'
        e.append([A('justify'), A(just)] + ([A('bottom')] if kind == 'label' else []))
        n.append(e)
        n.append([A('uuid'), uid(f'{self.name}/{kind}/{name}/{p}')])
        if kind == 'global_label':
            n.insert(-1, [A('property'), 'Intersheetrefs', '${INTERSHEET_REFS}',
                          [A('at'), p[0], p[1], 0], [A('effects'), [A('font'), [A('size'), 1.27, 1.27]], [A('hide'), YES]]])
        self.items.append(n)
        scoped = {'label': ('lbl', self.name, name), 'global_label': ('net', name),
                  'hierarchical_label': ('hl', self.name, name)}[kind]
        self.uf.u(self._touch(p), scoped)

    @staticmethod
    def _ang_for_dir(d):
        # label angle: text extends away from the wire end in direction d
        return {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[tuple(d)]

    def label(self, name, p, d=(1, 0)):
        self._label_node('label', name, p, self._ang_for_dir(d))

    def hlabel(self, name, p, d=(1, 0), shape='bidirectional'):
        self.hlabels[name] = shape
        self._label_node('hierarchical_label', name, p, self._ang_for_dir(d), shape=shape)

    def glabel(self, name, p, d=(1, 0), shape='bidirectional'):
        self._label_node('global_label', name, p, self._ang_for_dir(d), shape=shape)

    # ---- power symbols
    def power(self, net, p, d=None):
        """Place a power symbol whose pin sits at p. d = direction the symbol points (default: GND down, rails up)."""
        p = P(*p)
        self.project.pwr_count += 1
        ref = f'#PWR{self.project.pwr_count:04d}'
        if net.startswith('GND'):
            libid = 'power:GNDA' if net == 'GNDA' else 'power:GND'
            rot = {None: 0, (0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[d]
        else:
            libid = 'power:VCC'
            rot = {None: 0, (0, -1): 0, (0, 1): 180, (1, 0): 270, (-1, 0): 90}[d]
        c = self.add(libid, ref, net, p, rot)
        assert c.p('1') == p, (c.p('1'), p)
        self.uf.u(('pin', ref, '1'), ('net', net))
        self._touch(p)
        return c

    def gnd(self, p, d=None):
        return self.power('GND', p, d)

    # ---- text & graphics
    def text(self, s, p, size=1.27, bold=False):
        p = P(*p)
        f = [A('font'), [A('size'), size, size]]
        if bold:
            f.append([A('bold'), YES])
        self.items.append([A('text'), s, [A('exclude_from_sim'), NO], [A('at'), p[0], p[1], 0],
                           [A('effects'), f, [A('justify'), A('left'), A('bottom')]],
                           [A('uuid'), uid(f'{self.name}/t/{s[:40]}/{p}')]])

    def box(self, p1, p2, title=None):
        self.items.append([A('rectangle'), [A('start'), p1[0], p1[1]], [A('end'), p2[0], p2[1]],
                           [A('stroke'), [A('width'), 0], [A('type'), A('dash')]],
                           [A('fill'), [A('type'), A('none')]], [A('uuid'), uid(f'{self.name}/box/{p1}/{p2}')]])
        if title:
            self.text(title, (p1[0] + 1.27, p1[1] + 3.0), size=2.0, bold=True)

    # ---- high level helpers
    def stub(self, pp, length=2.54, d=None):
        end = pp.go(length, d)
        self.wire(pp, end)
        return end

    def to_label(self, pp, name, length=2.54, kind='label', shape='bidirectional', d=None):
        d = d or pp.out
        end = self.stub(pp, length, d) if length else P(*pp)
        {'label': lambda: self.label(name, end, d),
         'h': lambda: self.hlabel(name, end, d, shape),
         'g': lambda: self.glabel(name, end, d, shape)}[kind]()
        return end

    def to_power(self, pp, net, length=2.54, d=None):
        d = d or pp.out
        end = self.stub(pp, length, d) if length else P(*pp)
        if net.startswith('GND'):
            self.power(net, end, (0, 1) if d[1] >= 0 or d[0] != 0 else (0, -1))
        else:
            self.power(net, end, (0, -1) if d[1] <= 0 or d[0] != 0 else (0, 1))
        return end

    def nc_pin(self, pp):
        self.no_connect(pp)

    def two(self, libid, ref, value, a, d, footprint='', gap=0, **kw):
        """Place a 2-pin part so its pin1 lands at point a and pin2 lies in direction d.
        Returns (comp, far_point)."""
        ls = libsym(libid)
        p1 = next(p for p in ls.pins if p['num'] == '1')
        p2 = next(p for p in ls.pins if p['num'] == '2')
        rot = None
        for r in (0, 90, 180, 270):
            vx, vy = xform(p2['x'] - p1['x'], p2['y'] - p1['y'], r)
            n = max(abs(vx), abs(vy))
            if (round(vx / n), round(vy / n)) == tuple(d):
                rot = r
                break
        dx, dy = xform(p1['x'], p1['y'], rot)
        origin = (a[0] - dx, a[1] - dy)
        vertical = d[0] == 0
        left = kw.pop('left', False)
        if 'ref_pos' not in kw and 'val_pos' not in kw:
            if vertical:
                sx = -2.032 if left else 2.032
                j = ['right'] if left else ['left']
                kw['ref_pos'] = (sx, -1.27, j)
                kw['val_pos'] = (sx, 1.27, j)
            else:
                kw['ref_pos'] = (0, -2.286, [])
                kw['val_pos'] = (0, 2.286, [])
        c = self.add(libid, ref, value, origin, rot, footprint=footprint, **kw)
        assert P(*c.p('1')) == P(*a), (ref, c.p('1'), a)
        return c, c.p('2')

    # ---- intent export
    def intent_nets(self):
        groups = {}
        for key in list(self.uf.p):
            if key[0] == 'pin' and not key[1].startswith('#'):
                groups.setdefault(self.uf.f(key), set()).add((key[1], key[2]))
        names = {}
        for key in list(self.uf.p):
            if key[0] == 'net':
                names.setdefault(self.uf.f(key), set()).add(key[1])
        out = []
        for root, pins in groups.items():
            out.append((sorted(names.get(root, [])), pins))
        # nets with names but no real pins are ignored
        return out

    # ---- file output
    def lib_symbols(self):
        seen = {}
        for c in self.comps:
            seen[c.libid] = c.ls.node
        return [A('lib_symbols')] + [seen[k] for k in sorted(seen)]

    def serialize(self, root_uuid, instance_path, page, sheets=()):
        n = [A('kicad_sch'), [A('version'), SCH_VERSION], [A('generator'), 'eeschema'],
             [A('generator_version'), '10.0'], [A('uuid'), self.uuid], [A('paper'), self.paper]]
        tb = [A('title_block'), [A('title'), self.title], [A('date'), '2026-09-18'], [A('rev'), self.rev]]
        if self.company:
            tb.append([A('company'), self.company])
        for i, cmt in enumerate(self.comments[:9]):
            tb.append([A('comment'), i + 1, cmt])
        n.append(tb)
        n.append(self.lib_symbols())
        n += self.items
        for c in self.comps:
            n.append(c.node(self.project.name, instance_path))
        for s in sheets:
            n.append(s)
        if instance_path == '/' + root_uuid:
            n.append([A('sheet_instances'), [A('path'), '/', [A('page'), '1']]])
        n.append([A('embedded_fonts'), NO])
        return dump(n) + '\n'


# ---------------------------------------------------------------- project
class SheetBlock:
    def __init__(self, child, at, size, page):
        self.child = child
        self.at = P(*at)
        self.size = size
        self.page = page
        self.uuid = uid('block/' + child.name)
        self.pins = {}   # name -> (point, side, shape)


class Project:
    def __init__(self, name, title, company='', rev='A'):
        self.name = name
        self.uf = UF()
        self.pwr_count = 0
        self.refs = {}
        self.company = company
        self.rev = rev
        self.root = self.sheet('root', title, file=name + '.kicad_sch')
        self.blocks = []

    def sheet(self, name, title, paper='A3', comments=(), file=None):
        s = Sheet(self, name, title, paper=paper, rev=self.rev, company=self.company, comments=comments,
                  file=file)
        s.uf = self.uf
        if hasattr(self, 'sheets'):
            self.sheets.append(s)
        else:
            self.sheets = [s]
        return s

    def register_ref(self, c):
        if c.ref.startswith('#'):
            return
        key = (c.ref, c.unit)
        if key in self.refs:
            raise ValueError(f'duplicate reference {c.ref} unit {c.unit}')
        self.refs[key] = c

    def block(self, child, at, size, pins):
        """pins: list of (name, side 'L'|'R'|'T'|'B', offset_mm, shape). Returns SheetBlock."""
        b = SheetBlock(child, at, size, len(self.blocks) + 2)
        x0, y0 = b.at
        w, h = size
        for name, side, off, shape in pins:
            if side == 'L':
                pt = P(x0, y0 + off)
            elif side == 'R':
                pt = P(x0 + w, y0 + off)
            elif side == 'T':
                pt = P(x0 + off, y0)
            else:
                pt = P(x0 + off, y0 + h)
            b.pins[name] = (pt, side, shape)
            self.uf.u(('pt', 'root') + pt, ('hl', child.name, name))
        self.blocks.append(b)
        return b

    def _block_node(self, b):
        x0, y0 = b.at
        w, h = b.size
        n = [A('sheet'), [A('at'), x0, y0], [A('size'), w, h], [A('exclude_from_sim'), NO],
             [A('in_bom'), YES], [A('on_board'), YES], [A('dnp'), NO], [A('fields_autoplaced'), YES],
             [A('stroke'), [A('width'), 0.1524], [A('type'), A('solid')]],
             [A('fill'), [A('color'), 255, 255, 225, 1]], [A('uuid'), b.uuid],
             [A('property'), 'Sheetname', b.child.title, [A('at'), x0, round(y0 - 0.7112, 4), 0],
              [A('show_name'), NO], [A('do_not_autoplace'), NO],
              [A('effects'), [A('font'), [A('size'), 1.27, 1.27]], [A('justify'), A('left'), A('bottom')]]],
             [A('property'), 'Sheetfile', b.child.file, [A('at'), x0, round(y0 + h + 0.5588, 4), 0],
              [A('show_name'), NO], [A('do_not_autoplace'), NO],
              [A('effects'), [A('font'), [A('size'), 1.27, 1.27]], [A('justify'), A('left'), A('top')],
               [A('hide'), YES]]]]
        for name, (pt, side, shape) in b.pins.items():
            ang = {'L': 180, 'R': 0, 'T': 90, 'B': 270}[side]
            just = {'L': 'left', 'R': 'right', 'T': 'right', 'B': 'left'}[side]
            n.append([A('pin'), name, A(shape), [A('at'), pt[0], pt[1], ang], [A('uuid'), uid(b.uuid + '/' + name)],
                      [A('effects'), [A('font'), [A('size'), 1.27, 1.27]], [A('justify'), A(just)]]])
        n.append([A('instances'), [A('project'), self.name, [A('path'), '/' + self.root.uuid,
                                                                  [A('page'), str(b.page)]]]])
        return n

    def check_hier(self):
        errs = []
        for b in self.blocks:
            hl = set(b.child.hlabels)
            sp = set(b.pins)
            if hl - sp:
                errs.append(f'{b.child.name}: hierarchical labels without sheet pin: {sorted(hl - sp)}')
            if sp - hl:
                errs.append(f'{b.child.name}: sheet pins without hierarchical label: {sorted(sp - hl)}')
        return errs

    def write(self, outdir):
        os.makedirs(os.path.join(outdir, 'sheets'), exist_ok=True)
        rootpath = '/' + self.root.uuid
        nodes = [self._block_node(b) for b in self.blocks]
        open(os.path.join(outdir, self.root.file), 'w').write(
            self.root.serialize(self.root.uuid, rootpath, 1, sheets=nodes))
        for b in self.blocks:
            path = rootpath + '/' + b.uuid
            open(os.path.join(outdir, b.child.file), 'w').write(
                b.child.serialize(self.root.uuid, path, b.page))

    # ---- intended netlist: list of (names, set((ref,pin)))
    def intent(self):
        # link pins to every wire/label point that sits on them (order independent)
        for key in list(self.uf.p):
            if key[0] == 'pt':
                sh = next(x for x in self.sheets if x.name == key[1])
                for ref, pin in sh.pinpts.get((key[2], key[3]), []):
                    self.uf.u(key, ('pin', ref, pin))
        # pins stacked at the same point on a sheet connect in KiCad too
        for s in self.sheets:
            for pt, lst in s.pinpts.items():
                for ref, pin in lst[1:]:
                    self.uf.u(('pin', lst[0][0], lst[0][1]), ('pin', ref, pin))
        groups, names = {}, {}
        for key in list(self.uf.p):
            r = self.uf.f(key)
            if key[0] == 'pin' and not key[1].startswith('#'):
                groups.setdefault(r, set()).add((key[1], key[2]))
            elif key[0] in ('net', 'lbl', 'hl'):
                names.setdefault(r, set()).add(key[-1])
        return [(sorted(names.get(r, [])), pins) for r, pins in groups.items()]
