"""A KiCad .kicad_pcb writer big enough for a real multilayer assembly board.

Footprints are embedded by reading the genuine .kicad_mod files out of the KiCad installation, so
pads, courtyards and 3D models are the library's rather than something approximated here. That also
means courtyard geometry used for placement checks is the same geometry DRC will check.

Everything is plain text. The authority on whether the result is correct is `kicad-cli pcb drc`,
which build_pcb.py runs; nothing in this module should be trusted over that.

There is a second, smaller writer at antenna/tools/kipcb.py. It is deliberately left alone: it
generates two-layer *artwork* boards -- filled polygons, resistor ladders, no netlist -- which is
a different job from placing a 517-part assembly, and it works.
"""
from __future__ import annotations

import hashlib
import math
import os
import re

KICAD_SHARE = os.environ.get(
    'KICAD_SHARE', '/Applications/KiCad/KiCad.app/Contents/SharedSupport')
_REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

# KiCad's own libraries first, then this project's. Callers may append more.
FP_PATHS = [os.path.join(KICAD_SHARE, 'footprints'),
            os.path.join(_REPO, 'antenna', 'kicad'),
            os.path.join(_REPO, 'hardware', 'footprints')]

# KiCad 9/10 layer ordinals. Copper is even and counts outward from F.Cu; everything else is odd.
# Confirmed against pcbnew.F_Cu / In1_Cu / ... on KiCad 10.0.5 rather than guessed.
COPPER_ORD = {'F.Cu': 0, 'B.Cu': 2, 'In1.Cu': 4, 'In2.Cu': 6, 'In3.Cu': 8, 'In4.Cu': 10,
              'In5.Cu': 12, 'In6.Cu': 14, 'In7.Cu': 16, 'In8.Cu': 18}
TECH_LAYERS = [
    (9, 'F.Adhes', 'user', 'F.Adhesive'), (11, 'B.Adhes', 'user', 'B.Adhesive'),
    (13, 'F.Paste', 'user', None), (15, 'B.Paste', 'user', None),
    (5, 'F.SilkS', 'user', 'F.Silkscreen'), (7, 'B.SilkS', 'user', 'B.Silkscreen'),
    (1, 'F.Mask', 'user', None), (3, 'B.Mask', 'user', None),
    (17, 'Dwgs.User', 'user', 'User.Drawings'), (19, 'Cmts.User', 'user', 'User.Comments'),
    (21, 'Eco1.User', 'user', 'User.Eco1'), (23, 'Eco2.User', 'user', 'User.Eco2'),
    (25, 'Edge.Cuts', 'user', None), (27, 'Margin', 'user', None),
    (31, 'F.CrtYd', 'user', 'F.Courtyard'), (29, 'B.CrtYd', 'user', 'B.Courtyard'),
    (35, 'F.Fab', 'user', None), (33, 'B.Fab', 'user', None),
    (39, 'User.1', 'user', None), (41, 'User.2', 'user', None),
]

# Flipping a footprint to the back swaps every front/back layer it carries.
FLIP = {'F.Cu': 'B.Cu', 'B.Cu': 'F.Cu', 'F.SilkS': 'B.SilkS', 'B.SilkS': 'F.SilkS',
        'F.Mask': 'B.Mask', 'B.Mask': 'F.Mask', 'F.Paste': 'B.Paste', 'B.Paste': 'F.Paste',
        'F.CrtYd': 'B.CrtYd', 'B.CrtYd': 'F.CrtYd', 'F.Fab': 'B.Fab', 'B.Fab': 'F.Fab',
        'F.Adhes': 'B.Adhes', 'B.Adhes': 'F.Adhes'}


def _uuid(seed):
    h = hashlib.md5(str(seed).encode()).hexdigest()
    return f'{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}'


def close_paren(text, start):
    """Index of the ')' closing the '(' at `start`, ignoring parentheses inside strings."""
    depth, i, in_str = 0, start, False
    while i < len(text):
        c = text[i]
        if in_str:
            if c == '\\':
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError('unbalanced s-expression')


def n(v):
    """KiCad-style number: no trailing zeros, but never a bare '-0'."""
    s = f'{float(v):.6f}'.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def rotate(p, angle_deg, centre=(0, 0)):
    """Rotate in KiCad's screen sense (y down, positive angle anticlockwise on screen)."""
    a = math.radians(angle_deg)
    x, y = p[0] - centre[0], p[1] - centre[1]
    return (centre[0] + x * math.cos(a) + y * math.sin(a),
            centre[1] - x * math.sin(a) + y * math.cos(a))


# --------------------------------------------------------------------------- footprint library
_fp_cache = {}


def fp_path(lib, name):
    for root in FP_PATHS:
        p = os.path.join(root, f'{lib}.pretty', f'{name}.kicad_mod')
        if os.path.exists(p):
            return p
        # the antenna project keeps its .pretty one level down
        for sub in ('', 'gpr_antenna'):
            p = os.path.join(root, sub, f'{lib}.pretty', f'{name}.kicad_mod')
            if os.path.exists(p):
                return p
    raise FileNotFoundError(f'{lib}:{name} not found under {FP_PATHS}')


def fp_source(lib, name):
    key = (lib, name)
    if key not in _fp_cache:
        with open(fp_path(lib, name)) as fh:
            _fp_cache[key] = fh.read()
    return _fp_cache[key]


def _block_extents(src, want_layer):
    """Bounding box of every graphic item on `want_layer`, or None."""
    xs, ys = [], []
    for m in re.finditer(r'\(fp_(?:line|rect|poly|circle|arc)\b', src):
        i = m.start()
        blk = src[i:close_paren(src, i) + 1]
        if f'"{want_layer}"' not in blk:
            continue
        pts = [(float(a), float(b)) for a, b in
               re.findall(r'\((?:start|end|center|mid|xy)\s+(-?[\d.eE+-]+)\s+(-?[\d.eE+-]+)\)', blk)]
        if blk.startswith('(fp_circle') and len(pts) >= 2:
            (cx, cy), (ex, ey) = pts[0], pts[1]
            r = math.hypot(ex - cx, ey - cy)
            pts = [(cx - r, cy - r), (cx + r, cy + r)]
        for x, y in pts:
            xs.append(x)
            ys.append(y)
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def _pad_extents(src):
    xs, ys = [], []
    i = src.find('(pad "')
    while i >= 0:
        end = close_paren(src, i)
        blk = src[i:end + 1]
        at = re.search(r'\(at\s+(-?[\d.eE+-]+)\s+(-?[\d.eE+-]+)(?:\s+(-?[\d.eE+-]+))?\)', blk)
        sz = re.search(r'\(size\s+([\d.eE+-]+)\s+([\d.eE+-]+)\)', blk)
        if at and sz:
            px, py = float(at.group(1)), float(at.group(2))
            pa = float(at.group(3) or 0.0)
            w, h = float(sz.group(1)), float(sz.group(2))
            for cx, cy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
                rx, ry = rotate((cx, cy), pa)
                xs.append(px + rx)
                ys.append(py + ry)
        i = src.find('(pad "', end)
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


_crtyd_cache = {}


def courtyard_base(lib, name):
    """Unplaced courtyard box of a footprint, in its own frame.

    Memoised: the placer asks for this millions of times while relaxing, and re-parsing a
    .kicad_mod each time turned a ten-second placement into a ten-minute one.
    """
    key = (lib, name)
    if key in _crtyd_cache:
        return _crtyd_cache[key]
    src = fp_source(lib, name)
    box = _block_extents(src, 'F.CrtYd') or _block_extents(src, 'B.CrtYd')
    if box is None:
        box = _pad_extents(src)
        if box is None:
            raise ValueError(f'{lib}:{name} has neither a courtyard nor pads')
        box = (box[0] - 0.25, box[1] - 0.25, box[2] + 0.25, box[3] + 0.25)
    _crtyd_cache[key] = box
    return box


def courtyard(lib, name, at=(0.0, 0.0), rot=0.0, side='F'):
    """Axis-aligned courtyard box of a placed footprint, as (x0, y0, x1, y1).

    Falls back to the pad extents plus a margin when a footprint has no courtyard, and raises if it
    has neither -- a footprint with no geometry at all would otherwise silently place on top of its
    neighbour.
    """
    x0, y0, x1, y1 = courtyard_base(lib, name)
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if side == 'B':
        corners = [(-x, y) for x, y in corners]        # flipping mirrors in X
    corners = [rotate(c, rot) for c in corners]
    xs = [c[0] + at[0] for c in corners]
    ys = [c[1] + at[1] for c in corners]
    return (min(xs), min(ys), max(xs), max(ys))


def courtyard_size(lib, name, rot=0.0):
    x0, y0, x1, y1 = courtyard_base(lib, name)
    w, h = x1 - x0, y1 - y0
    return (h, w) if round(rot) % 180 else (w, h)


def pad_positions(lib, name, at=(0.0, 0.0), rot=0.0, side='F'):
    """Absolute pad centres of a placed footprint: {pad number: (x, y)}."""
    src = fp_source(lib, name)
    out = {}
    i = src.find('(pad "')
    while i >= 0:
        end = close_paren(src, i)
        num = src[i + 6:src.index('"', i + 6)]
        m = re.search(r'\(at\s+(-?[\d.eE+-]+)\s+(-?[\d.eE+-]+)', src[i:end])
        if num not in out and m:                       # a repeated number is the same pad on B.Cu
            p = (float(m.group(1)), float(m.group(2)))
            if side == 'B':
                p = (-p[0], p[1])
            x, y = rotate(p, rot)
            out[num] = (x + at[0], y + at[1])
        i = src.find('(pad "', end)
    return out


def _transform_zone_polygons(body, at, rot, side):
    """Move every `(zone ...)` polygon in a footprint body into board coordinates.

    KiCad stores a footprint's pads and graphics in the footprint's own frame but its child zones
    in board coordinates, so a library footprint's keep-out areas have to be rotated and shifted
    here or they stay wherever the library author's board happened to put them.
    """
    out, i = [], 0
    while True:
        z = body.find('(zone', i)
        if z < 0:
            out.append(body[i:])
            break
        end = close_paren(body, z)
        blk = body[z:end + 1]

        def move(m):
            x, y = float(m.group(1)), float(m.group(2))
            if side == 'B':
                x = -x
            rx, ry = rotate((x, y), rot)
            return f'(xy {n(rx + at[0])} {n(ry + at[1])})'

        out.append(body[i:z])
        out.append(re.sub(r'\(xy\s+(-?[\d.eE+-]+)\s+(-?[\d.eE+-]+)\)', move, blk))
        i = end + 1
    return ''.join(out)


def pad_numbers(lib, name):
    src = fp_source(lib, name)
    out, i = [], src.find('(pad "')
    while i >= 0:
        num = src[i + 6:src.index('"', i + 6)]
        if num and num not in out:
            out.append(num)
        i = src.find('(pad "', close_paren(src, i))
    return out


# ------------------------------------------------------------------------------------- board
class Board:
    """A board under construction. Coordinates are millimetres, y down, as KiCad stores them."""

    def __init__(self, title, stackup, origin=(0.0, 0.0), paper='A3'):
        self.title = title
        self.stackup = stackup
        self.copper = list(stackup['copper'])
        self.thickness = sum(l[2] for l in stackup['layers'])
        self.origin = origin
        self.paper = paper
        self.items = []
        self.footprints = []
        self.placed = {}          # ref -> dict(lib, name, at, rot, side, value)
        self.nets = ['']
        self.netclass_of = {}     # net name -> class name, for the .kicad_pro
        self._seed = 0

    # ------------------------------------------------------------------ nets
    def net(self, name):
        if name not in self.nets:
            self.nets.append(name)
        return self.nets.index(name)

    def _id(self, tag=''):
        self._seed += 1
        return _uuid(f'{self.title}:{tag}:{self._seed}')

    # -------------------------------------------------------------- graphics
    def line(self, a, b, layer='Edge.Cuts', width=0.1):
        self.items.append(
            f'\t(gr_line\n\t\t(start {n(a[0])} {n(a[1])})\n\t\t(end {n(b[0])} {n(b[1])})\n'
            f'\t\t(stroke\n\t\t\t(width {n(width)})\n\t\t\t(type solid)\n\t\t)\n'
            f'\t\t(layer "{layer}")\n\t\t(uuid "{self._id("line")}")\n\t)')

    def rect_outline(self, x0, y0, x1, y1, layer='Edge.Cuts', width=0.1):
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
                     ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            self.line(a, b, layer, width)

    def rounded_outline(self, x0, y0, x1, y1, r=3.0, layer='Edge.Cuts', width=0.1):
        """Board outline with rounded corners.

        The four straights and the four corner arcs are written out explicitly rather than swept
        through angles: KiCad rejects an outline whose arc endpoints do not land exactly on the
        adjoining segment endpoints, and the sign conventions of a y-down arc are easy to get
        wrong in a way that only shows up as `invalid_outline` at DRC time.
        """
        k = r * (1 - math.sqrt(0.5))        # corner inset of the arc midpoint
        self.line((x0 + r, y0), (x1 - r, y0), layer, width)          # top
        self.line((x1, y0 + r), (x1, y1 - r), layer, width)          # right
        self.line((x1 - r, y1), (x0 + r, y1), layer, width)          # bottom
        self.line((x0, y1 - r), (x0, y0 + r), layer, width)          # left
        self.arc((x0, y0 + r), (x0 + k, y0 + k), (x0 + r, y0), layer, width)
        self.arc((x1 - r, y0), (x1 - k, y0 + k), (x1, y0 + r), layer, width)
        self.arc((x1, y1 - r), (x1 - k, y1 - k), (x1 - r, y1), layer, width)
        self.arc((x0 + r, y1), (x0 + k, y1 - k), (x0, y1 - r), layer, width)

    def arc(self, start, mid, end, layer='Edge.Cuts', width=0.1):
        self.items.append(
            f'\t(gr_arc\n\t\t(start {n(start[0])} {n(start[1])})\n'
            f'\t\t(mid {n(mid[0])} {n(mid[1])})\n\t\t(end {n(end[0])} {n(end[1])})\n'
            f'\t\t(stroke\n\t\t\t(width {n(width)})\n\t\t\t(type solid)\n\t\t)\n'
            f'\t\t(layer "{layer}")\n\t\t(uuid "{self._id("arc")}")\n\t)')

    def rect(self, x0, y0, x1, y1, layer='Dwgs.User', width=0.1, fill=False):
        self.items.append(
            f'\t(gr_rect\n\t\t(start {n(x0)} {n(y0)})\n\t\t(end {n(x1)} {n(y1)})\n'
            f'\t\t(stroke\n\t\t\t(width {n(width)})\n\t\t\t(type solid)\n\t\t)\n'
            f'\t\t(fill {"solid" if fill else "no"})\n'
            f'\t\t(layer "{layer}")\n\t\t(uuid "{self._id("rect")}")\n\t)')

    def text(self, s, at, layer='F.SilkS', size=1.0, thickness=0.15, rot=0, mirror=False,
             justify=None):
        j = []
        if mirror:
            j.append('mirror')
        if justify:
            j.append(justify)
        jt = f'\n\t\t\t(justify {" ".join(j)})' if j else ''
        self.items.append(
            f'\t(gr_text "{s}"\n\t\t(at {n(at[0])} {n(at[1])} {n(rot)})\n\t\t(layer "{layer}")\n'
            f'\t\t(uuid "{self._id("text")}")\n\t\t(effects\n\t\t\t(font\n'
            f'\t\t\t\t(size {n(size)} {n(size)})\n\t\t\t\t(thickness {n(thickness)})\n\t\t\t)'
            f'{jt}\n\t\t)\n\t)')

    def keepout(self, pts, name='keepout', layers=('F.Cu',), tracks=False, vias=False,
                pads=False, copperpour=False, footprints=False):
        """A rule area. Used for the ESP32 antenna clearance and the shield can walls."""
        body = ' '.join(f'(xy {n(x)} {n(y)})' for x, y in pts)
        ly = ' '.join(f'"{l}"' for l in layers)
        allow = lambda b: 'allowed' if b else 'not_allowed'   # noqa: E731
        self.items.append(
            f'\t(zone\n\t\t(net 0)\n\t\t(net_name "")\n\t\t(layers {ly})\n'
            f'\t\t(uuid "{self._id("ko")}")\n\t\t(name "{name}")\n\t\t(hatch full 0.5)\n'
            f'\t\t(connect_pads\n\t\t\t(clearance 0)\n\t\t)\n\t\t(min_thickness 0.25)\n'
            f'\t\t(filled_areas_thickness no)\n'
            f'\t\t(keepout\n\t\t\t(tracks {allow(tracks)})\n\t\t\t(vias {allow(vias)})\n'
            f'\t\t\t(pads {allow(pads)})\n\t\t\t(copperpour {allow(copperpour)})\n'
            f'\t\t\t(footprints {allow(footprints)})\n\t\t)\n'
            f'\t\t(placement\n\t\t\t(enabled no)\n\t\t\t(sheetname "")\n\t\t)\n'
            f'\t\t(fill\n\t\t\t(thermal_gap 0.5)\n\t\t\t(thermal_bridge_width 0.5)\n\t\t)\n'
            f'\t\t(polygon\n\t\t\t(pts\n\t\t\t\t{body}\n\t\t\t)\n\t\t)\n\t)')

    def zone(self, pts, net='', layer='F.Cu', min_thickness=0.25, name=None, priority=0):
        idx = self.net(net) if net else 0
        body = ' '.join(f'(xy {n(x)} {n(y)})' for x, y in pts)
        pr = f'\t\t(priority {priority})\n' if priority else ''
        self.items.append(
            f'\t(zone\n\t\t(net {idx})\n\t\t(net_name "{net}")\n\t\t(layer "{layer}")\n'
            f'\t\t(uuid "{self._id("zone")}")\n\t\t(name "{name or net}")\n{pr}'
            f'\t\t(hatch edge 0.5)\n\t\t(connect_pads\n\t\t\t(clearance 0.25)\n\t\t)\n'
            f'\t\t(min_thickness {n(min_thickness)})\n\t\t(filled_areas_thickness no)\n'
            f'\t\t(fill yes\n\t\t\t(thermal_gap 0.3)\n\t\t\t(thermal_bridge_width 0.4)\n\t\t)\n'
            f'\t\t(polygon\n\t\t\t(pts\n\t\t\t\t{body}\n\t\t\t)\n\t\t)\n\t)')

    # ------------------------------------------------------------ footprints
    def place(self, lib, name, ref, value, at, rot=0.0, side='F', nets=None, fields=None,
              strip_silk=False, attrs=None, silk_ref=False):
        """Embed a library footprint. `nets` maps pad number (str) -> net name.

        `silk_ref` puts the reference designator on silkscreen as well as the fab layer. It is off
        by default: JLC's minimum legible silk text is 1.0 mm, and 1.0 mm designators beside every
        0402 would cover the board in text that overlaps its own pads. Designators always go on
        F.Fab, which is what an assembler and a repairer actually read.

        Returns (footprint_text, unmatched_pins) so the caller can notice a symbol pin that has no
        pad to land on -- a mismatch the netlist alone cannot show.
        """
        src = fp_source(lib, name)
        body = src[src.index('\n') + 1:src.rindex(')')]

        # the library's Reference/Value placeholders would otherwise leave every part called REF**
        for prop in ('(property "Reference"', '(property "Value"'):
            while True:
                j = body.find(prop)
                if j < 0:
                    break
                body = body[:j] + body[close_paren(body, j) + 1:]

        # give every embedded item a uuid unique to this board
        out, i = [], 0
        while True:
            j = body.find('(uuid "', i)
            if j < 0:
                out.append(body[i:])
                break
            out.append(body[i:j])
            out.append(f'(uuid "{self._id(ref + str(j))}")')
            i = body.index(')', j) + 1
        body = ''.join(out)

        if strip_silk:
            for tag in ('(fp_line', '(fp_arc', '(fp_circle', '(fp_poly', '(fp_rect', '(fp_text'):
                j = 0
                while True:
                    j = body.find(tag, j)
                    if j < 0:
                        break
                    end = close_paren(body, j)
                    if '"F.SilkS"' in body[j:end]:
                        body = body[:j] + body[end + 1:]
                    else:
                        j = end

        if side == 'B':
            # Flipping mirrors every x coordinate and swaps the front/back layers. Pad angles
            # mirror too, which is why they are rewritten below rather than left alone.
            body = re.sub(r'"(F|B)\.(Cu|SilkS|Mask|Paste|CrtYd|Fab|Adhes)"',
                          lambda m: f'"{FLIP[m.group(0).strip(chr(34))]}"', body)
            body = re.sub(r'"(F|B)&(F|B)\.Cu"', '"F&B.Cu"', body)
            body = self._mirror_x(body)

        if rot:
            # KiCad rotates pad *positions* with the footprint but stores each pad's own angle
            # absolutely, so it has to be added here or rectangular pads come out unrotated.
            pos = body.find('(pad "')
            while pos >= 0:
                at_i = body.index('(at ', pos)
                at_end = close_paren(body, at_i)
                parts = body[at_i + 4:at_end].split()
                a = (float(parts[2]) if len(parts) > 2 else 0.0) + rot
                body = body[:at_i] + f'(at {parts[0]} {parts[1]} {n(a % 360)})' + body[at_end + 1:]
                pos = body.find('(pad "', close_paren(body, pos))

        # A footprint's child *zones* are stored in board coordinates, unlike its pads and
        # graphics which are stored in the footprint's own frame. Embedding one verbatim therefore
        # leaves its keep-out areas sitting at the board origin -- which is how the microSD slot's
        # keep-out ended up forbidding the mounting hole in the opposite corner of the board.
        body = _transform_zone_polygons(body, at, rot, side)

        unmatched = []
        if nets:
            for pad, netname in nets.items():
                if not netname:
                    continue
                idx = self.net(netname)
                key = f'(pad "{pad}" '
                pos = body.find(key)
                if pos < 0:
                    unmatched.append((pad, netname))
                while pos >= 0:
                    close = close_paren(body, pos)
                    if '(net ' not in body[pos:close]:
                        body = body[:close] + f' (net {idx} "{netname}")' + body[close:]
                    pos = body.find(key, close)

        extra = ''
        for k, v in (fields or {}).items():
            extra += (f'\t\t(property "{k}" "{v}"\n\t\t\t(at 0 0 0)\n\t\t\t(layer "F.Fab")\n'
                      f'\t\t\t(hide yes)\n\t\t\t(uuid "{self._id(ref + k)}")\n'
                      f'\t\t\t(effects\n\t\t\t\t(font (size 1 1) (thickness 0.15))\n\t\t\t)\n\t\t)\n')
        attr = f'\t\t(attr {attrs})\n' if attrs else ''
        fab = 'B.Fab' if side == 'B' else 'F.Fab'
        mir = '\n\t\t\t\t(justify mirror)' if side == 'B' else ''
        # Designator on the fab layer at a size that fits beside an 0402; a second copy on silk,
        # at JLC's 1.0 mm legible minimum, only where it was asked for.
        w, h = courtyard_size(lib, name, rot)
        off = max(1.4, h / 2 + 0.9)
        ref_prop = (f'\t\t(property "Reference" "{ref}"\n\t\t\t(at 0 {n(-off)} {n(rot)})\n'
                    f'\t\t\t(layer "{fab}")\n\t\t\t(uuid "{self._id(ref + "r")}")\n'
                    f'\t\t\t(effects\n\t\t\t\t(font (size 0.7 0.7) (thickness 0.12))'
                    f'{mir}\n\t\t\t)\n\t\t)\n')
        if silk_ref:
            sl = 'B.SilkS' if side == 'B' else 'F.SilkS'
            ref_prop += (f'\t\t(fp_text user "{ref}"\n\t\t\t(at 0 {n(off + 1.3)} {n(rot)})\n'
                         f'\t\t\t(layer "{sl}")\n\t\t\t(uuid "{self._id(ref + "s")}")\n'
                         f'\t\t\t(effects\n\t\t\t\t(font (size 1 1) (thickness 0.15))'
                         f'{mir}\n\t\t\t)\n\t\t)\n')
        fp = (f'\t(footprint "{lib}:{name}"\n\t\t(layer "{"B.Cu" if side == "B" else "F.Cu"}")\n'
              f'\t\t(uuid "{self._id(ref)}")\n\t\t(at {n(at[0])} {n(at[1])} {n(rot)})\n{attr}'
              f'{ref_prop}'
              f'\t\t(property "Value" "{value}"\n\t\t\t(at 0 {n(off)} {n(rot)})\n'
              f'\t\t\t(layer "{fab}")\n'
              f'\t\t\t(uuid "{self._id(ref + "v")}")\n'
              f'\t\t\t(effects\n\t\t\t\t(font (size 0.7 0.7) (thickness 0.12)){mir}\n\t\t\t)\n\t\t)\n'
              f'{extra}{body})')
        self.footprints.append(fp)
        self.placed[ref] = dict(lib=lib, name=name, at=tuple(at), rot=rot, side=side, value=value)
        return fp, unmatched

    @staticmethod
    def _mirror_x(body):
        """Negate the x of every (at ...), (start ...), (end ...), (mid/center ...) and (xy ...)."""
        def flip_pair(m):
            head, x, y, rest = m.group(1), float(m.group(2)), m.group(3), m.group(4) or ''
            return f'({head} {n(-x)} {y}{rest})'
        body = re.sub(r'\((at|start|end|mid|center|xy)\s+(-?[\d.eE+-]+)\s+(-?[\d.eE+-]+)'
                      r'((?:\s+-?[\d.eE+-]+)*)\)', flip_pair, body)
        return body

    def courtyard_of(self, ref):
        p = self.placed[ref]
        return courtyard(p['lib'], p['name'], p['at'], p['rot'], p['side'])

    def hole(self, at, drill=3.2, ref='H', plated=False):
        """A non-plated mounting hole. The library names the same drill several ways
        (`MountingHole_3.2mm_M3`, `MountingHole_2.7mm`), so try the variants rather than assume."""
        lib = 'MountingHole'
        screw = {3.2: 'M3', 2.7: 'M2.5', 2.2: 'M2', 3.7: 'M3.5', 4.3: 'M4'}.get(drill, '')
        pad = '_Pad' if plated else ''
        for name in (f'MountingHole_{drill}mm_{screw}{pad}' if screw else '',
                     f'MountingHole_{drill}mm{pad}',
                     f'MountingHole_{drill}mm'):
            if not name:
                continue
            try:
                fp_path(lib, name)
                break
            except FileNotFoundError:
                continue
        else:
            raise FileNotFoundError(f'no MountingHole footprint for a {drill} mm drill')
        return self.place(lib, name, ref, screw or f'{drill}mm', at, silk_ref=True,
                          attrs='exclude_from_pos_files exclude_from_bom')

    def fiducial(self, at, ref='FID'):
        return self.place('Fiducial', 'Fiducial_1mm_Mask3mm', ref, 'FIDUCIAL', at,
                          attrs='exclude_from_bom')

    # ------------------------------------------------------------------ write
    def _layers_block(self):
        rows = []
        for name in self.copper:
            rows.append(f'\t\t({COPPER_ORD[name]} "{name}" signal)')
        for ordn, name, kind, nick in TECH_LAYERS:
            nk = f' "{nick}"' if nick else ''
            rows.append(f'\t\t({ordn} "{name}" {kind}{nk})')
        return '\t(layers\n' + '\n'.join(rows) + '\n\t)'

    def _stackup_block(self):
        rows = ['\t\t\t(layer "F.SilkS"\n\t\t\t\t(type "Top Silk Screen")\n\t\t\t)',
                '\t\t\t(layer "F.Paste"\n\t\t\t\t(type "Top Solder Paste")\n\t\t\t)',
                '\t\t\t(layer "F.Mask"\n\t\t\t\t(type "Top Solder Mask")\n'
                '\t\t\t\t(thickness 0.01)\n\t\t\t)']
        d = 0
        for kind, name, th, mat, er in self.stackup['layers']:
            if kind == 'copper':
                rows.append(f'\t\t\t(layer "{name}"\n\t\t\t\t(type "copper")\n'
                            f'\t\t\t\t(thickness {n(th)})\n\t\t\t)')
            else:
                d += 1
                rows.append(f'\t\t\t(layer "dielectric {d}"\n\t\t\t\t(type "{kind}")\n'
                            f'\t\t\t\t(thickness {n(th)})\n\t\t\t\t(material "{mat}")\n'
                            f'\t\t\t\t(epsilon_r {n(er)})\n\t\t\t\t(loss_tangent 0.02)\n\t\t\t)')
        rows += ['\t\t\t(layer "B.Mask"\n\t\t\t\t(type "Bottom Solder Mask")\n'
                 '\t\t\t\t(thickness 0.01)\n\t\t\t)',
                 '\t\t\t(layer "B.Paste"\n\t\t\t\t(type "Bottom Solder Paste")\n\t\t\t)',
                 '\t\t\t(layer "B.SilkS"\n\t\t\t\t(type "Bottom Silk Screen")\n\t\t\t)',
                 '\t\t\t(copper_finish "ENIG")',
                 '\t\t\t(dielectric_constraints yes)']
        return '\t\t(stackup\n' + '\n'.join(rows) + '\n\t\t)'

    def _setup_block(self, design):
        return (f'\t(setup\n{self._stackup_block()}\n'
                f'\t\t(pad_to_mask_clearance 0)\n'
                f'\t\t(allow_soldermask_bridges_in_footprints no)\n'
                f'\t\t(tenting front back)\n'
                f'\t\t(pcbplotparams\n\t\t\t(layerselection 0x00010fc_ffffffff)\n'
                f'\t\t\t(plot_on_all_layers_selection 0x0000000_00000000)\n'
                f'\t\t\t(disableapertmacros no)\n\t\t\t(usegerberextensions no)\n'
                f'\t\t\t(usegerberattributes yes)\n\t\t\t(usegerberadvancedattributes yes)\n'
                f'\t\t\t(creategerberjobfile yes)\n\t\t\t(dashed_line_dash_ratio 12)\n'
                f'\t\t\t(dashed_line_gap_ratio 3)\n\t\t\t(svgprecision 4)\n'
                f'\t\t\t(plotframeref no)\n\t\t\t(mode 1)\n\t\t\t(useauxorigin no)\n'
                f'\t\t\t(dxfpolygonmode yes)\n\t\t\t(dxfimperialunits yes)\n'
                f'\t\t\t(dxfusepcbnewfont yes)\n\t\t\t(psnegative no)\n'
                f'\t\t\t(psa4output no)\n\t\t\t(plotreference yes)\n\t\t\t(plotvalue no)\n'
                f'\t\t\t(plotfptext yes)\n\t\t\t(plotinvisibletext no)\n'
                f'\t\t\t(sketchpadsonfab no)\n\t\t\t(plotpadnumbers no)\n'
                f'\t\t\t(hidednponfab no)\n\t\t\t(sketchdnponfab yes)\n\t\t\t(crossoutdnponfab yes)\n'
                f'\t\t\t(subtractmaskfromsilk no)\n\t\t\t(outputformat 1)\n\t\t\t(mirror no)\n'
                f'\t\t\t(drillshape 1)\n\t\t\t(scaleselection 1)\n\t\t\t(outputdirectory "")\n'
                f'\t\t)\n\t)')

    def render(self, design=None):
        nets = '\n'.join(f'\t(net {i} "{s}")' for i, s in enumerate(self.nets))
        parts = ['(kicad_pcb', '\t(version 20241229)', '\t(generator "gpr-pcbgen")',
                 '\t(generator_version "9.0")',
                 f'\t(general\n\t\t(thickness {n(self.thickness)})\n\t\t(legacy_teardrops no)\n\t)',
                 f'\t(paper "{self.paper}")', self._layers_block(), self._setup_block(design), nets]
        parts += self.footprints + self.items
        return '\n'.join(parts) + '\n)\n'

    def write(self, path, design=None):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, 'w') as fh:
            fh.write(self.render(design))
        return path
