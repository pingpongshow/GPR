#!/usr/bin/env python3
"""Small KiCad .kicad_pcb writer: enough to generate artwork boards from a script.

Footprints are embedded by reading the real .kicad_mod files out of the KiCad installation, so the
pads, courtyards and 3D models are the genuine library ones rather than something approximated here.
Everything is plain text; verify the result with `kicad-cli pcb drc` (build_pod.py does).
"""
from __future__ import annotations

import hashlib
import math
import os

KICAD_SHARE = os.environ.get(
    'KICAD_SHARE', '/Applications/KiCad/KiCad.app/Contents/SharedSupport')
FP_DIR = os.path.join(KICAD_SHARE, 'footprints')
LOCAL_FP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kicad')
FP_PATHS = [FP_DIR, LOCAL_FP]          # KiCad's own libraries, then this project's

LAYERS = """\t(layers
\t\t(0 "F.Cu" signal)
\t\t(2 "B.Cu" signal)
\t\t(9 "F.Adhes" user "F.Adhesive")
\t\t(11 "B.Adhes" user "B.Adhesive")
\t\t(13 "F.Paste" user)
\t\t(15 "B.Paste" user)
\t\t(5 "F.SilkS" user "F.Silkscreen")
\t\t(7 "B.SilkS" user "B.Silkscreen")
\t\t(1 "F.Mask" user)
\t\t(3 "B.Mask" user)
\t\t(17 "Dwgs.User" user "User.Drawings")
\t\t(19 "Cmts.User" user "User.Comments")
\t\t(21 "Eco1.User" user "User.Eco1")
\t\t(23 "Eco2.User" user "User.Eco2")
\t\t(25 "Edge.Cuts" user)
\t\t(27 "Margin" user)
\t\t(31 "F.CrtYd" user "F.Courtyard")
\t\t(29 "B.CrtYd" user "B.Courtyard")
\t\t(35 "F.Fab" user)
\t\t(33 "B.Fab" user)
\t)"""


def _uuid(seed):
    h = hashlib.md5(str(seed).encode()).hexdigest()
    return f'{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}'


def _close_paren(text, start):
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
    """KiCad-style number: no trailing zeros, but never bare '-0'."""
    s = f'{float(v):.6f}'.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


class Board:
    def __init__(self, title='board', thickness=1.6, copper_clearance=0.25, track_width=0.25):
        self.title = title
        self.thickness = thickness
        self.clearance = copper_clearance
        self.track_width = track_width
        self.items = []                       # raw s-expression strings
        self.footprints = []
        self.nets = ['']                      # net 0 is the unconnected net
        self._seed = 0

    # ---------------------------------------------------------------- nets
    def net(self, name):
        if name not in self.nets:
            self.nets.append(name)
        return self.nets.index(name)

    def _id(self, tag=''):
        self._seed += 1
        return _uuid(f'{self.title}:{tag}:{self._seed}')

    # ------------------------------------------------------------ graphics
    def line(self, a, b, layer='Edge.Cuts', width=0.1):
        self.items.append(
            f'\t(gr_line\n\t\t(start {n(a[0])} {n(a[1])})\n\t\t(end {n(b[0])} {n(b[1])})\n'
            f'\t\t(stroke\n\t\t\t(width {n(width)})\n\t\t\t(type solid)\n\t\t)\n'
            f'\t\t(layer "{layer}")\n\t\t(uuid "{self._id("line")}")\n\t)')

    def rect_outline(self, x0, y0, x1, y1, layer='Edge.Cuts', width=0.1):
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
                     ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            self.line(a, b, layer, width)

    def poly(self, pts, layer='F.Cu', width=0.0, fill=True):
        body = ' '.join(f'(xy {n(x)} {n(y)})' for x, y in pts)
        self.items.append(
            f'\t(gr_poly\n\t\t(pts {body})\n'
            f'\t\t(stroke\n\t\t\t(width {n(width)})\n\t\t\t(type solid)\n\t\t)\n'
            f'\t\t(fill {"solid" if fill else "no"})\n'
            f'\t\t(layer "{layer}")\n\t\t(uuid "{self._id("poly")}")\n\t)')

    def zone(self, pts, net='', layer='F.Cu', min_thickness=0.2, clearance=0.2):
        """Filled copper with a net. KiCad fills it on load, so the artwork stays net-aware and DRC
        can see shorts between panels."""
        idx = self.net(net) if net else 0
        body = ' '.join(f'(xy {n(x)} {n(y)})' for x, y in pts)
        self.items.append(
            f'\t(zone\n\t\t(net {idx})\n\t\t(net_name "{net}")\n\t\t(layer "{layer}")\n'
            f'\t\t(uuid "{self._id("zone")}")\n\t\t(name "{net}")\n\t\t(hatch edge 0.5)\n'
            f'\t\t(connect_pads yes\n\t\t\t(clearance 0)\n\t\t)\n'
            f'\t\t(min_thickness {n(min_thickness)})\n\t\t(filled_areas_thickness no)\n'
            f'\t\t(fill yes\n\t\t\t(thermal_gap 0.5)\n\t\t\t(thermal_bridge_width 0.5)\n\t\t)\n'
            f'\t\t(polygon\n\t\t\t(pts\n\t\t\t\t{body}\n\t\t\t)\n\t\t)\n\t)')

    def text(self, s, at, layer='F.SilkS', size=1.5, thickness=0.3, rot=0, mirror=False):
        just = ' (justify mirror)' if mirror else ''
        self.items.append(
            f'\t(gr_text "{s}"\n\t\t(at {n(at[0])} {n(at[1])} {n(rot)})\n\t\t(layer "{layer}")\n'
            f'\t\t(uuid "{self._id("text")}")\n\t\t(effects\n\t\t\t(font\n'
            f'\t\t\t\t(size {n(size)} {n(size)})\n\t\t\t\t(thickness {n(thickness)})\n\t\t\t)'
            f'{just}\n\t\t)\n\t)')

    def track(self, a, b, layer='F.Cu', width=None, net=0):
        w = self.track_width if width is None else width
        self.items.append(
            f'\t(segment\n\t\t(start {n(a[0])} {n(a[1])})\n\t\t(end {n(b[0])} {n(b[1])})\n'
            f'\t\t(width {n(w)})\n\t\t(layer "{layer}")\n\t\t(net {net})\n'
            f'\t\t(uuid "{self._id("seg")}")\n\t)')

    def via(self, at, net=0, size=0.8, drill=0.4):
        self.items.append(
            f'\t(via\n\t\t(at {n(at[0])} {n(at[1])})\n\t\t(size {n(size)})\n\t\t(drill {n(drill)})\n'
            f'\t\t(layers "F.Cu" "B.Cu")\n\t\t(net {net})\n\t\t(uuid "{self._id("via")}")\n\t)')

    # ----------------------------------------------------------- footprints
    def footprint(self, lib, name, ref, value, at, rot=0.0, nets=None, layer='F.Cu',
                  ref_layer='F.SilkS', strip_silk=False):
        """Embed a library footprint. `nets` maps pad number (str) -> net name."""
        for root in FP_PATHS:
            path = os.path.join(root, f'{lib}.pretty', f'{name}.kicad_mod')
            if os.path.exists(path):
                break
        else:
            raise FileNotFoundError(f'{lib}:{name} not found in {FP_PATHS}')
        with open(path) as fh:
            src = fh.read()
        body = src[src.index('\n') + 1:src.rindex(')')]          # strip the outer (footprint "..")
        out, i = [], 0
        while i < len(body):                                      # drop the library's own uuids
            j = body.find('(uuid "', i)
            if j < 0:
                out.append(body[i:])
                break
            out.append(body[i:j])
            k = body.index(')', j)
            out.append(f'(uuid "{self._id(ref + str(j))}")')
            i = k + 1
        # drop the library's own Reference/Value placeholders: keeping them would leave every part
        # on the board called REF**, and their silk would land wherever the library happened to put it
        for prop in ('(property "Reference"', '(property "Value"'):
            while True:
                j = body.find(prop)
                if j < 0:
                    break
                body = body[:j] + body[_close_paren(body, j) + 1:]
        if strip_silk:
            for tag in ('(fp_line', '(fp_arc', '(fp_circle', '(fp_poly', '(fp_rect', '(fp_text'):
                j = 0
                while True:
                    j = body.find(tag, j)
                    if j < 0:
                        break
                    end = _close_paren(body, j)
                    if '"F.SilkS"' in body[j:end]:
                        body = body[:j] + body[end + 1:]
                    else:
                        j = end
        body = ''.join(out) if False else body
        if rot:
            # KiCad rotates pad *positions* by the footprint angle but stores each pad's own angle
            # absolutely, so it has to be added here or rectangular pads come out unrotated.
            pos = body.find('(pad "')
            while pos >= 0:
                end = _close_paren(body, pos)
                at_i = body.index('(at ', pos)
                at_end = _close_paren(body, at_i)
                parts = body[at_i + 4:at_end].split()
                a = (float(parts[2]) if len(parts) > 2 else 0.0) + rot
                body = (body[:at_i] + f'(at {parts[0]} {parts[1]} {n(a % 360)})'
                        + body[at_end + 1:])
                pos = body.find('(pad "', _close_paren(body, pos))
        if nets:                                                  # attach nets to the pads
            for pad, netname in nets.items():
                if not netname:
                    continue
                idx = self.net(netname)
                key = f'(pad "{pad}" '
                pos = body.find(key)
                while pos >= 0:
                    close = _close_paren(body, pos)               # pads may be one line or many
                    if '(net ' not in body[pos:close]:
                        body = body[:close] + f' (net {idx} "{netname}")' + body[close:]
                    pos = body.find(key, close)
        fp = (f'\t(footprint "{lib}:{name}"\n\t\t(layer "{layer}")\n'
              f'\t\t(uuid "{self._id(ref)}")\n\t\t(at {n(at[0])} {n(at[1])} {n(rot)})\n'
              f'\t\t(property "Reference" "{ref}"\n\t\t\t(at 0 -2 {n(rot)})\n'
              f'\t\t\t(layer "{ref_layer}")\n\t\t\t(uuid "{self._id(ref + "r")}")\n'
              # 1.0 mm / 0.15 mm is JLCPCB's minimum legible silkscreen; smaller text is printed
              # but may not survive their screen, so designators are held at the floor.
              f'\t\t\t(effects\n\t\t\t\t(font (size 1 1) (thickness 0.15))\n\t\t\t)\n\t\t)\n'
              f'\t\t(property "Value" "{value}"\n\t\t\t(at 0 2 {n(rot)})\n'
              f'\t\t\t(layer "F.Fab")\n\t\t\t(uuid "{self._id(ref + "v")}")\n'
              f'\t\t\t(effects\n\t\t\t\t(font (size 0.8 0.8) (thickness 0.12))\n\t\t\t)\n\t\t)\n'
              f'{body})')
        self.footprints.append(fp)
        return fp

    def hole(self, at, drill=3.2, pad=6.0, ref='H'):
        """Plain mounting hole (no plating)."""
        self.footprints.append(
            f'\t(footprint "MountingHole:MountingHole_3.2mm"\n\t\t(layer "F.Cu")\n'
            f'\t\t(uuid "{self._id(ref)}")\n\t\t(at {n(at[0])} {n(at[1])})\n'
            f'\t\t(attr exclude_from_pos_files exclude_from_bom)\n'
            f'\t\t(property "Reference" "{ref}"\n\t\t\t(at 0 -{n(pad / 2 + 1)} 0)\n'
            f'\t\t\t(layer "F.Fab")\n\t\t\t(uuid "{self._id(ref + "r")}")\n'
            f'\t\t\t(effects\n\t\t\t\t(font (size 1 1) (thickness 0.15))\n\t\t\t)\n\t\t)\n'
            f'\t\t(pad "" np_thru_hole circle\n\t\t\t(at 0 0)\n\t\t\t(size {n(drill)} {n(drill)})\n'
            f'\t\t\t(drill {n(drill)})\n\t\t\t(layers "F&B.Cu" "*.Mask")\n'
            f'\t\t\t(uuid "{self._id(ref + "p")}")\n\t\t)\n\t)')

    # ---------------------------------------------------------------- write
    def render(self):
        nets = '\n'.join(f'\t(net {i} "{s}")' for i, s in enumerate(self.nets))
        setup = (f'\t(setup\n\t\t(pad_to_mask_clearance 0.05)\n'
                 f'\t\t(allow_soldermask_bridges_in_footprints no)\n'
                 f'\t\t(pcbplotparams\n\t\t\t(layerselection 0x00010fc_ffffffff)\n'
                 f'\t\t\t(plot_on_all_layers_selection 0x0000000_00000000)\n'
                 f'\t\t\t(disableapertmacros no)\n\t\t\t(usegerberextensions no)\n'
                 f'\t\t\t(usegerberattributes yes)\n\t\t\t(usegerberadvancedattributes yes)\n'
                 f'\t\t\t(creategerberjobfile yes)\n\t\t\t(dashed_line_dash_ratio 12)\n'
                 f'\t\t\t(dashed_line_gap_ratio 3)\n\t\t\t(svgprecision 4)\n'
                 f'\t\t\t(plotframeref no)\n\t\t\t(mode 1)\n\t\t\t(useauxorigin no\n\t\t\t)\n'
                 f'\t\t\t(dxfpolygonmode yes)\n\t\t\t(dxfimperialunits yes)\n'
                 f'\t\t\t(dxfusepcbnewfont yes)\n\t\t\t(psnegative no)\n'
                 f'\t\t\t(psa4output no)\n\t\t\t(plotreference yes)\n\t\t\t(plotvalue yes)\n'
                 f'\t\t\t(plotfptext yes)\n\t\t\t(plotinvisibletext no)\n'
                 f'\t\t\t(sketchpadsonfab no)\n\t\t\t(plotpadnumbers no)\n'
                 f'\t\t\t(hidednponfab no)\n\t\t\t(sketchdnponfab yes)\n\t\t\t(crossoutdnponfab yes)\n'
                 f'\t\t\t(subtractmaskfromsilk no)\n\t\t\t(outputformat 1)\n\t\t\t(mirror no)\n'
                 f'\t\t\t(drillshape 1)\n\t\t\t(scaleselection 1)\n\t\t\t(outputdirectory "")\n\t\t)\n\t)')
        parts = ['(kicad_pcb', '\t(version 20241229)', '\t(generator "gpr-antenna-gen")',
                 '\t(generator_version "9.0")',
                 f'\t(general\n\t\t(thickness {n(self.thickness)})\n\t\t(legacy_teardrops no)\n\t)',
                 '\t(paper "A2")', LAYERS, setup, nets]
        parts += self.footprints + self.items
        return '\n'.join(parts) + '\n)\n'

    def write(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, 'w') as fh:
            fh.write(self.render())
        return path


def pad_positions(lib, name, at=(0.0, 0.0), rot=0.0):
    """Absolute pad centres of a library footprint placed at `at`/`rot`.

    Routing against the real library geometry beats copying numbers out of a datasheet by hand.
    """
    for root in FP_PATHS:
        path = os.path.join(root, f'{lib}.pretty', f'{name}.kicad_mod')
        if os.path.exists(path):
            break
    else:
        raise FileNotFoundError(f'{lib}:{name} not found in {FP_PATHS}')
    src = open(path).read()
    out = {}
    i = src.find('(pad "')
    while i >= 0:
        end = _close_paren(src, i)
        num = src[i + 6:src.index('"', i + 6)]
        at_i = src.index('(at ', i)
        parts = src[at_i + 4:_close_paren(src, at_i)].split()
        if num not in out:                        # a repeated number is the same pad on B.Cu
            x, y = rotate((float(parts[0]), float(parts[1])), rot)
            out[num] = (x + at[0], y + at[1])
        i = src.find('(pad "', end)
    return out


def rotate(p, angle_deg, centre=(0, 0)):
    """Rotate in KiCad's screen sense (y down, positive angle anticlockwise on screen)."""
    a = math.radians(angle_deg)
    x, y = p[0] - centre[0], p[1] - centre[1]
    return (centre[0] + x * math.cos(a) + y * math.sin(a),
            centre[1] - x * math.sin(a) + y * math.cos(a))
