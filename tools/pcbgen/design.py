"""Read a generated KiCad design: the netlist, and where each symbol sits on its schematic sheet.

The schematic positions matter as much as the netlist. The schematics already encode a sensible 2D
arrangement -- a decoupling capacitor is drawn beside the pin it decouples -- so carrying it onto
the board keeps the layout in the same blocks and is a better starting point than a placement
heuristic.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'schgen'))
from sexpr import parse, find, find_all      # noqa: E402


class Part:
    __slots__ = ('ref', 'value', 'footprint', 'sheet', 'sheetfile', 'fields',
                 'sx', 'sy', 'srot', 'lib_id')

    def __init__(self, ref, value, footprint, sheet, sheetfile, fields):
        self.ref, self.value, self.footprint = ref, value, footprint
        self.sheet, self.sheetfile, self.fields = sheet, sheetfile, fields
        self.sx = self.sy = self.srot = None      # schematic position, filled in later
        self.lib_id = ''

    @property
    def lib(self):
        return self.footprint.split(':', 1)[0] if ':' in self.footprint else ''

    @property
    def fp_name(self):
        return self.footprint.split(':', 1)[1] if ':' in self.footprint else self.footprint

    @property
    def prefix(self):
        return ''.join(c for c in self.ref if c.isalpha())

    def __repr__(self):
        return f'<{self.ref} {self.value} {self.fp_name}>'


class Design:
    def __init__(self, parts, nets, pin_net, pin_func=None):
        self.parts = parts                    # ref -> Part
        self.nets = nets                      # net name -> [(ref, pin), ...]
        self.pin_net = pin_net                # (ref, pin) -> net name
        self.pin_func = pin_func or {}        # (ref, pin) -> pin function name

    def net_on(self, ref, func):
        """The net connected to `ref`'s pin named `func`, or None.

        Net *names* are unusable for classifying RF: the nets that matter most are the ones KiCad
        auto-names, like `Net-(U403-RFOUT)`. A pin function is stable, so RF membership is declared
        by port and resolved here.
        """
        for (r, pin), f in self.pin_func.items():
            if r == ref and f == func:
                return self.pin_net.get((r, pin))
        return None

    def nets_of(self, ref):
        return {net for (r, _p), net in self.pin_net.items() if r == ref}

    def pad_nets(self, ref):
        return {pin: net for (r, pin), net in self.pin_net.items() if r == ref}

    def by_sheet(self):
        out = {}
        for p in self.parts.values():
            out.setdefault(p.sheet, []).append(p)
        return out


def read_netlist(path):
    d = parse(open(path).read())
    parts = {}
    for c in find_all(find(d, 'components'), 'comp'):
        ref = find(c, 'ref')[1]
        val = find(c, 'value')
        fp = find(c, 'footprint')
        props = {find(p, 'name')[1]: (find(p, 'value')[1] if find(p, 'value') else '')
                 for p in find_all(c, 'property')}
        fields = {}
        fb = find(c, 'fields')
        if fb:
            for f in find_all(fb, 'field'):
                fields[find(f, 'name')[1]] = f[2] if len(f) > 2 else ''
        fields.update({k: v for k, v in props.items() if not k.startswith('ki_')})
        p = Part(ref, val[1] if len(val) > 1 else '', fp[1] if len(fp) > 1 else '',
                 props.get('Sheetname', ''), props.get('Sheetfile', ''), fields)
        ls = find(c, 'libsource')
        if ls:
            p.lib_id = f"{find(ls, 'lib')[1]}:{find(ls, 'part')[1]}"
        parts[ref] = p

    nets, pin_net, pin_func = {}, {}, {}
    for netnode in find_all(find(d, 'nets'), 'net'):
        name = find(netnode, 'name')[1]
        nodes = []
        for nd in find_all(netnode, 'node'):
            r, pin = find(nd, 'ref')[1], find(nd, 'pin')[1]
            nodes.append((r, pin))
            pin_net[(r, pin)] = name
            f = find(nd, 'pinfunction')
            if f and len(f) > 1:
                # KiCad appends the pin number to the function name ("RFOUT_7"); strip it so the
                # name matches what the datasheet and the schematic call the pin
                fname = f[1]
                if fname.endswith('_' + pin):
                    fname = fname[:-(len(pin) + 1)]
                pin_func[(r, pin)] = fname
        nets[name] = nodes
    return Design(parts, nets, pin_net, pin_func)


def read_schematic_positions(design, root_sch):
    """Fill in each Part's schematic x/y/rotation, from the sheet file it belongs to.

    Positions come back in the sheet's own millimetre coordinates. Sheets have different sizes, so
    callers normalise per sheet rather than comparing across them.
    """
    root = os.path.dirname(os.path.abspath(root_sch))
    wanted = {}
    for p in design.parts.values():
        wanted.setdefault(p.sheetfile or os.path.basename(root_sch), []).append(p)

    for sheetfile, plist in wanted.items():
        path = os.path.join(root, sheetfile)
        if not os.path.exists(path):
            path = root_sch
        try:
            doc = parse(open(path).read())
        except OSError:
            continue
        pos = {}
        for sym in find_all(doc, 'symbol'):
            at = find(sym, 'at')
            ref = None
            for pr in find_all(sym, 'property'):
                if len(pr) > 1 and pr[1] == 'Reference':
                    ref = pr[2] if len(pr) > 2 else None
            if ref and at:
                # a multi-unit symbol appears more than once; the first instance is enough to
                # place the part, and nothing here is multi-unit in more than one location
                pos.setdefault(ref, (float(at[1]), float(at[2]),
                                     float(at[3]) if len(at) > 3 else 0.0))
        for p in plist:
            if p.ref in pos:
                p.sx, p.sy, p.srot = pos[p.ref]
    missing = [p.ref for p in design.parts.values() if p.sx is None]
    return missing


def load(netlist, root_sch):
    d = read_netlist(netlist)
    missing = read_schematic_positions(d, root_sch)
    return d, missing
