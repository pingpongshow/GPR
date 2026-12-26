"""Placement: turn a schematic arrangement into a board arrangement.

The approach, and why:

* **Fixed parts come first.** Connectors, the SMAs, the module and anything whose position or
  orientation is dictated by the enclosure are placed by hand, in the floorplan file. Nothing may
  move them.
* **Everything else inherits the schematic's arrangement.** Each zone takes the schematic
  coordinates of its members, scales them into the zone rectangle and drops them there. The
  schematics already put a decoupling capacitor beside the pin it decouples; that relationship is
  worth more than any heuristic, and reproducing it is what makes the board legible against the
  schematic.
* **Then the overlaps are pushed out.** A relaxation pass separates courtyards, respecting JLC's
  package-to-package spacing matrix and treating the fixed parts and the zone walls as immovable.

The result is a placement, not a layout: no tracks are routed. What it has to be is *buildable* --
every part inside the board, nothing overlapping, connectors facing out -- and checks.py asserts
exactly that.
"""
from __future__ import annotations

import math
import random

import jlcpcb
import kipcb


class Zone:
    """A rectangle of board given over to one block of the schematic.

    `anchors` are the refs that identify the block when a single schematic sheet is split across
    several zones: every part of that sheet joins the zone whose nearest anchor is closest to it on
    the schematic. That keeps a sub-block together without listing its parts by hand.
    """

    def __init__(self, name, rect, sheet=None, anchors=(), refs=(), label=None, pad=1.0,
                 rf=False, note=''):
        self.name = name
        self.rect = tuple(float(v) for v in rect)     # x0, y0, x1, y1
        self.sheet = sheet
        self.anchors = list(anchors)
        self.refs = list(refs)
        self.label = label or name
        self.pad = pad                                # keep parts this far inside the zone wall
        self.rf = rf
        self.note = note
        self.members = []

    @property
    def area(self):
        x0, y0, x1, y1 = self.rect
        return (x1 - x0) * (y1 - y0)

    @property
    def inner(self):
        x0, y0, x1, y1 = self.rect
        return (x0 + self.pad, y0 + self.pad, x1 - self.pad, y1 - self.pad)

    def __repr__(self):
        return f'<Zone {self.name} {self.rect} n={len(self.members)}>'


class Fixed:
    """A part whose position and orientation are dictated, not derived.

    `face` and `at_edge` are what make "does this connector point out of the box?" a checkable
    question rather than something to eyeball. `face` is (normal_at_rot0, distance_from_origin) for
    the mating face, read off the library footprint; `at_edge` is the board edge it must reach.
    """

    def __init__(self, ref, x, y, rot=0.0, side='F', why='', face=None, at_edge=None):
        self.ref, self.x, self.y, self.rot, self.side, self.why = ref, x, y, rot, side, why
        self.face = face                 # ((nx, ny), offset_mm) in the footprint's own frame
        self.at_edge = at_edge           # 'front' | 'rear' | 'left' | 'right'


class Floorplan:
    def __init__(self, name, width, height, margin=2.5, corner_radius=3.0):
        self.name = name
        self.width, self.height = width, height
        self.margin = margin                 # body-to-edge for ordinary parts (JLC asks 2.5)
        self.corner_radius = corner_radius
        self.zones = []
        self.fixed = {}                      # ref -> Fixed
        self.holes = []                      # (x, y, drill)
        self.fiducials = []
        self.edge_parts = set()               # refs exempt from the body-to-edge margin
        self.box_override = {}                # ref -> (w, h) collision box, when the courtyard lies
        self.constraints = []                 # layout rules this board has to satisfy
        self.edge_labels = {}                 # 'front'|'rear'|'left'|'right' -> silkscreen legend
        self.ports = {}                       # net class name -> [(ref, pin function), ...]
        self.notes = []

    # Layout rules live with the floorplan, not in the checker, because a reference designator
    # only means something within one board: U101 is a buck converter on the main board and an
    # LDO on the mezzanine. Declaring the rule where the refs are known keeps that straight.
    def require_near(self, a, b, limit, why):
        """`a` must be within `limit` mm of every ref in `b`."""
        self.constraints.append(('near', a, list(b) if isinstance(b, (list, tuple)) else [b],
                                 limit, why))

    def require_far(self, a, b, limit, why):
        """`a` must be at least `limit` mm from every ref in `b`."""
        self.constraints.append(('far', a, list(b) if isinstance(b, (list, tuple)) else [b],
                                 limit, why))

    def require_clear_box(self, corners, intruders, why):
        """The bounding box of `corners` must contain none of `intruders`."""
        self.constraints.append(('clear_box', list(corners), list(intruders), 0.0, why))

    def port(self, netclass, *refs_and_funcs):
        """Put whatever net is on these pins into `netclass`.

        For RF this is the only workable route: the 50 ohm nets are mostly KiCad-auto-named, so
        there is nothing for a name pattern to match. Declaring the ports instead states the
        design intent -- these pins are the transmission line -- and build_pcb.py fails if one of
        them does not exist, so a renamed pin cannot silently drop a trace out of the class.
        """
        self.ports.setdefault(netclass, []).extend(refs_and_funcs)

    def require_outside(self, refs, rect, why):
        """None of `refs` may have its courtyard inside `rect`."""
        self.constraints.append(('outside', list(refs), list(rect), 0.0, why))

    def zone(self, *a, **kw):
        z = Zone(*a, **kw)
        self.zones.append(z)
        return z

    def fix(self, ref, x, y, rot=0.0, side='F', why='', face=None, at_edge=None):
        self.fixed[ref] = Fixed(ref, x, y, rot, side, why, face, at_edge)
        if at_edge:
            self.edge_parts.add(ref)

    def hole(self, x, y, drill=3.2):
        self.holes.append((x, y, drill))

    def fiducial(self, x, y):
        self.fiducials.append((x, y))


# --------------------------------------------------------------------------------- assignment
def assign(design, plan):
    """Attach every part to a zone. Returns the list of parts that found no home."""
    by_ref = {}
    for z in plan.zones:
        z.members = []
        for r in z.refs:
            by_ref[r] = z

    homeless = []
    for p in design.parts.values():
        if p.ref in plan.fixed:
            # a fixed part is placed by hand; it does not need a zone to belong to. It is still
            # added to one when its sheet has exactly one, so the density figures stay honest.
            cands = [z for z in plan.zones if z.sheet == p.sheet]
            if len(cands) == 1:
                cands[0].members.append(p)
            continue
        if p.ref in by_ref:
            by_ref[p.ref].members.append(p)
            continue
        cands = [z for z in plan.zones if z.sheet == p.sheet]
        if not cands:
            homeless.append(p)
            continue
        if len(cands) == 1:
            cands[0].members.append(p)
            continue
        # a sheet split across zones: join the zone whose nearest anchor is closest on the schematic
        best, best_d = None, None
        for z in cands:
            for a in z.anchors:
                ap = design.parts.get(a)
                if ap is None or ap.sx is None or p.sx is None:
                    continue
                d = math.hypot(ap.sx - p.sx, ap.sy - p.sy)
                if best_d is None or d < best_d:
                    best, best_d = z, d
        (best or cands[0]).members.append(p)
    return homeless


# ------------------------------------------------------------------------------------- boxes
_box_cache = {}


def collision_offsets(plan, part, rot, side='F'):
    """The courtyard box relative to the footprint origin: (dx0, dy0, dx1, dy1).

    Offsets, not a width and height, because a courtyard is frequently *not* centred on the
    origin. An edge-mount SMA's origin is on its pads and its body reaches 14 mm out one side;
    treating that as a centred box reserves the wrong 5.7 mm of board and lets a part sit where
    the connector body actually is.
    """
    if part.ref in plan.box_override:
        w, h = plan.box_override[part.ref]
        if round(rot) % 180:
            w, h = h, w
        return (-w / 2, -h / 2, w / 2, h / 2)
    key = (part.lib, part.fp_name, round(rot) % 360, side)
    hit = _box_cache.get(key)
    if hit is None:
        hit = _box_cache[key] = kipcb.courtyard(part.lib, part.fp_name, (0, 0), rot, side)
    return hit


def collision_box(plan, part, rot, side='F'):
    """(w, h) the part occupies -- for area arithmetic, where the offset does not matter."""
    a, b, c, d = collision_offsets(plan, part, rot, side)
    return (c - a, d - b)


def box_at(plan, part, x, y, rot, side='F', grow=0.0):
    a, b, c, d = collision_offsets(plan, part, rot, side)
    return (x + a - grow, y + b - grow, x + c + grow, y + d + grow)


def overlap(a, b):
    """Penetration depth in x and y, or None when the boxes are clear of one another."""
    dx = min(a[2], b[2]) - max(a[0], b[0])
    dy = min(a[3], b[3]) - max(a[1], b[1])
    if dx <= 0 or dy <= 0:
        return None
    return dx, dy


# -------------------------------------------------------------------------------- the placer
def place_zone(plan, zone, design, rng, iterations=600):
    """Map a zone's members in from the schematic, then push the overlaps out.

    Returns {ref: (x, y, rot)} for the movable members. Fixed members are not returned; they were
    never candidates for moving.
    """
    movable = [p for p in zone.members if p.ref not in plan.fixed]
    if not movable:
        return {}

    zx0, zy0, zx1, zy1 = zone.inner

    # --- 1. carry the schematic arrangement across -------------------------------------------
    sx = [p.sx for p in movable if p.sx is not None]
    sy = [p.sy for p in movable if p.sy is not None]
    if sx and (max(sx) - min(sx)) > 1e-6 and (max(sy) - min(sy)) > 1e-6:
        smin_x, smax_x, smin_y, smax_y = min(sx), max(sx), min(sy), max(sy)
    else:                                   # degenerate sheet: fall back to a grid
        smin_x = smin_y = 0.0
        smax_x = smax_y = 1.0

    pos = {}
    rot = {}
    for i, p in enumerate(movable):
        r = (p.srot or 0.0) % 360
        if r not in (0.0, 90.0, 180.0, 270.0):
            r = round(r / 90.0) * 90.0 % 360
        rot[p.ref] = r
        if p.sx is None or smax_x == smin_x:
            fx = (i % 8) / 7.0
            fy = (i // 8) / max(1, (len(movable) - 1) // 8)
        else:
            fx = (p.sx - smin_x) / (smax_x - smin_x)
            fy = (p.sy - smin_y) / (smax_y - smin_y)
        ox0, oy0, ox1, oy1 = collision_offsets(plan, p, r)
        x = zx0 - ox0 + fx * max(0.0, (zx1 - zx0) - (ox1 - ox0))
        y = zy0 - oy0 + fy * max(0.0, (zy1 - zy0) - (oy1 - oy0))
        # a whisker of jitter so that two parts drawn at the same schematic point do not start
        # exactly on top of each other, where the separation force has no direction to work with
        pos[p.ref] = [x + rng.uniform(-0.08, 0.08), y + rng.uniform(-0.08, 0.08)]

    # --- 2. obstacles that will not move ------------------------------------------------------
    obstacles = []
    for ref, f in plan.fixed.items():
        fp = design.parts.get(ref)
        if fp is None:
            continue
        obstacles.append((ref, box_at(plan, fp, f.x, f.y, f.rot, f.side), fp.footprint))
    for (hx, hy, drill) in plan.holes:
        r = drill / 2 + 3.0                  # washer and screw head, not just the hole
        obstacles.append(('HOLE', (hx - r, hy - r, hx + r, hy + r), 'MountingHole'))
    for (fx, fy) in plan.fiducials:
        # the fiducial footprint carries a 1.1 mm local clearance override, so it needs more
        # room around it than its 3 mm mask opening suggests
        r = jlcpcb.ASM['fiducial_mask'] / 2 + 1.3
        obstacles.append(('FID', (fx - r, fy - r, fx + r, fy + r), 'Fiducial'))

    # --- 3. relax ------------------------------------------------------------------------------
    refs = [p.ref for p in movable]
    part_of = {p.ref: p for p in movable}
    for it in range(iterations):
        moved = 0.0
        boxes = {r: box_at(plan, part_of[r], pos[r][0], pos[r][1], rot[r]) for r in refs}
        for i, ra in enumerate(refs):
            for rb in refs[i + 1:]:
                need = jlcpcb.min_spacing(part_of[ra].footprint, part_of[rb].footprint)
                a = _grow(boxes[ra], need / 2)
                b = _grow(boxes[rb], need / 2)
                ov = overlap(a, b)
                if ov is None:
                    continue
                dx, dy = ov
                ax = (a[0] + a[2]) / 2 - (b[0] + b[2]) / 2
                ay = (a[1] + a[3]) / 2 - (b[1] + b[3]) / 2
                if dx < dy:
                    s = (dx / 2 + 0.01) * (1 if ax >= 0 else -1)
                    pos[ra][0] += s
                    pos[rb][0] -= s
                else:
                    s = (dy / 2 + 0.01) * (1 if ay >= 0 else -1)
                    pos[ra][1] += s
                    pos[rb][1] -= s
                moved += abs(s)
                boxes[ra] = box_at(plan, part_of[ra], pos[ra][0], pos[ra][1], rot[ra])
                boxes[rb] = box_at(plan, part_of[rb], pos[rb][0], pos[rb][1], rot[rb])
            # fixed parts and holes push, and are never pushed
            for oref, ob, ofp in obstacles:
                need = jlcpcb.min_spacing(part_of[ra].footprint, ofp)
                ov = overlap(_grow(boxes[ra], need), ob)
                if ov is None:
                    continue
                dx, dy = ov
                ax = (boxes[ra][0] + boxes[ra][2]) / 2 - (ob[0] + ob[2]) / 2
                ay = (boxes[ra][1] + boxes[ra][3]) / 2 - (ob[1] + ob[3]) / 2
                if dx < dy:
                    pos[ra][0] += (dx + 0.02) * (1 if ax >= 0 else -1)
                else:
                    pos[ra][1] += (dy + 0.02) * (1 if ay >= 0 else -1)
                moved += min(dx, dy)
                boxes[ra] = box_at(plan, part_of[ra], pos[ra][0], pos[ra][1], rot[ra])
            # and the zone walls hold everything in
            ox0, oy0, ox1, oy1 = collision_offsets(plan, part_of[ra], rot[ra])
            pos[ra][0] = min(max(pos[ra][0], zx0 - ox0), max(zx0 - ox0, zx1 - ox1))
            pos[ra][1] = min(max(pos[ra][1], zy0 - oy0), max(zy0 - oy0, zy1 - oy1))
        if moved < 0.005:
            break

    _repair(plan, refs, part_of, pos, rot, obstacles, zone)
    return {r: (round(pos[r][0], 3), round(pos[r][1], 3), rot[r]) for r in refs}


def _repair(plan, refs, part_of, pos, rot, obstacles, zone, step=0.4):
    """Place by search anything the relaxation could not separate.

    Relaxation deadlocks when the free area of a zone is not convex -- a fixed connector in the
    middle of it, say -- because the wall pushes a part back into exactly the obstacle that pushed
    it out. Rather than tune the forces, the few parts still in collision are moved to the nearest
    free grid position. That always terminates, and it either succeeds or reports honestly.
    """
    zx0, zy0, zx1, zy1 = zone.inner

    def clashes(ref, x, y, others):
        b = box_at(plan, part_of[ref], x, y, rot[ref])
        for oref, ob, ofp in obstacles:
            need = jlcpcb.min_spacing(part_of[ref].footprint, ofp)
            if overlap(_grow(b, need), ob):
                return True
        for o in others:
            if o == ref:
                continue
            need = jlcpcb.min_spacing(part_of[ref].footprint, part_of[o].footprint)
            ob = box_at(plan, part_of[o], pos[o][0], pos[o][1], rot[o])
            if overlap(_grow(b, need / 2), _grow(ob, need / 2)):
                return True
        return False

    for _pass in range(3):
        stuck = [r for r in refs if clashes(r, pos[r][0], pos[r][1], refs)]
        if not stuck:
            return
        # largest first: a big part has fewer places it can go, so it should choose before the
        # 0402s fill the gaps it needed
        stuck.sort(key=lambda r: -(lambda wh: wh[0] * wh[1])(collision_box(plan, part_of[r],
                                                                          rot[r])))
        for ref in stuck:
            ox0, oy0, ox1, oy1 = collision_offsets(plan, part_of[ref], rot[ref])
            cx, cy = pos[ref]
            cands = []
            y = zy0 - oy0
            while y <= zy1 - oy1 + 1e-9:
                x = zx0 - ox0
                while x <= zx1 - ox1 + 1e-9:
                    cands.append((((x - cx) ** 2 + (y - cy) ** 2), x, y))
                    x += step
                y += step
            cands.sort()
            for _d, x, y in cands:
                if not clashes(ref, x, y, refs):
                    pos[ref] = [x, y]
                    break


def _grow(b, m):
    return (b[0] - m, b[1] - m, b[2] + m, b[3] + m)


def run(design, plan, seed=7):
    """Place every part. Returns {ref: (x, y, rot, side)} and the per-zone density report."""
    rng = random.Random(seed)
    out = {}
    for ref, f in plan.fixed.items():
        if ref in design.parts:
            out[ref] = (f.x, f.y, f.rot, f.side)
    report = []
    zone_of = {}
    for z in plan.zones:
        got = place_zone(plan, z, design, rng)
        for ref, (x, y, r) in got.items():
            out[ref] = (x, y, r, 'F')
            zone_of[ref] = z
        used = spent = 0.0
        for p in z.members:
            rot = out[p.ref][2] if p.ref in out else 0
            w, h = collision_box(plan, p, rot)
            if p.ref in plan.fixed:
                # a fixed part is area already committed, not demand the packer has to satisfy;
                # counting it as demand made a zone holding one big module read as hopeless
                b = box_at(plan, p, out[p.ref][0], out[p.ref][1], rot, out[p.ref][3])
                ov = overlap(b, z.rect)
                spent += (ov[0] * ov[1]) if ov else 0.0
            else:
                used += w * h
        free = max(1.0, z.area - spent)
        report.append(dict(zone=z, parts=len(z.members), used=used, area=z.area, free=free,
                           density=used / free))

    # Zones are placed one at a time, so two parts in different zones can still land on top of
    # each other where the zones abut. This pass sees the whole board at once and is the only
    # thing that can resolve that.
    _global_repair(design, plan, out, zone_of)
    return out, report


BIN = 8.0          # mm; a coarse spatial index, so a candidate position is tested against its
                   # neighbours rather than against all five hundred parts on the board


def _global_repair(design, plan, out, zone_of, step=0.2):
    """Last pass: move anything still colliding, considering every part on the board."""
    boxes = {}
    index = {}

    def bins(b):
        for bx in range(int(b[0] // BIN), int(b[2] // BIN) + 1):
            for by in range(int(b[1] // BIN), int(b[3] // BIN) + 1):
                yield (bx, by)

    def reindex(ref):
        old = boxes.get(ref)
        if old is not None:
            for k in bins(old):
                index.get(k, set()).discard(ref)
        x, y, r, s = out[ref]
        b = boxes[ref] = box_at(plan, design.parts[ref], x, y, r, s)
        for k in bins(b):
            index.setdefault(k, set()).add(ref)

    for ref in out:
        reindex(ref)

    def clashes(ref, x, y):
        p = design.parts[ref]
        r, s = out[ref][2], out[ref][3]
        b = box_at(plan, p, x, y, r, s)
        near = set()
        for k in bins(_grow(b, BIN / 2)):
            near |= index.get(k, set())
        for o in near:
            if o == ref:
                continue
            need = jlcpcb.min_spacing(p.footprint, design.parts[o].footprint)
            if overlap(_grow(b, need / 2), _grow(boxes[o], need / 2)):
                return True
        for hx, hy, drill in plan.holes:
            hr = drill / 2 + 2.5
            if overlap(b, (hx - hr, hy - hr, hx + hr, hy + hr)):
                return True
        for fx, fy in plan.fiducials:
            fr = jlcpcb.ASM['fiducial_mask'] / 2 + 1.3
            if overlap(b, (fx - fr, fy - fr, fx + fr, fy + fr)):
                return True
        return False

    for _pass in range(6):
        stuck = [r for r in out if r not in plan.fixed and clashes(r, out[r][0], out[r][1])]
        if not stuck:
            return
        stuck.sort(key=lambda r: -(lambda wh: wh[0] * wh[1])(
            collision_box(plan, design.parts[r], out[r][2], out[r][3])))
        for ref in stuck:
            z = zone_of.get(ref)
            if z is None:
                continue
            zx0, zy0, zx1, zy1 = z.inner
            ox0, oy0, ox1, oy1 = collision_offsets(plan, design.parts[ref],
                                                   out[ref][2], out[ref][3])
            cx, cy = out[ref][0], out[ref][1]
            cands = []
            y = zy0 - oy0
            while y <= zy1 - oy1 + 1e-9:
                x = zx0 - ox0
                while x <= zx1 - ox1 + 1e-9:
                    cands.append(((x - cx) ** 2 + (y - cy) ** 2, x, y))
                    x += step
                y += step
            cands.sort()
            for _d, x, y in cands:
                if not clashes(ref, x, y):
                    out[ref] = (round(x, 3), round(y, 3), out[ref][2], out[ref][3])
                    reindex(ref)
                    break
