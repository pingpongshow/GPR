"""Assertions a placement has to pass before it is worth showing anyone.

`kicad-cli pcb drc` is the authority on the *file*: courtyards, clearances, edges. These checks
cover what DRC cannot know -- whether a connector opens through the board edge it was meant to,
whether the magnetometer is far enough from the inductors, whether the two PLLs are far enough
apart. Each one exists because getting it wrong produces a board that passes DRC and is still
useless.

Every check returns a list of failure strings. An empty list is a pass.
"""
from __future__ import annotations

import math

import jlcpcb
import kipcb
import place as placemod

EDGE_NORMAL = {'front': (0.0, -1.0), 'rear': (0.0, 1.0),
               'left': (-1.0, 0.0), 'right': (1.0, 0.0)}


def _edge_coord(plan, edge):
    return {'front': 0.0, 'rear': plan.height, 'left': 0.0, 'right': plan.width}[edge]


def check_all(design, plan, pos):
    """Run every check. Returns [(name, [failures...]), ...] in report order."""
    return [
        ('every part placed', every_part_placed(design, plan, pos)),
        ('parts inside the board', inside_board(design, plan, pos)),
        ('no courtyard overlaps', no_overlaps(design, plan, pos)),
        ('connectors open outward', connectors_face_out(design, plan, pos)),
        ('parts clear of mounting holes', clear_of_holes(design, plan, pos)),
        ('fiducials usable', fiducials(design, plan, pos)),
        ('RF zones hold only RF', rf_zone_purity(design, plan, pos)),
        ('floorplan layout rules', layout_rules(design, plan, pos)),
    ]


# ------------------------------------------------------------------------------------- basics
def every_part_placed(design, plan, pos):
    out = []
    for ref in design.parts:
        if ref not in pos:
            out.append(f'{ref} was never placed')
    for ref in plan.fixed:
        if ref not in design.parts:
            out.append(f'{ref} is fixed in the floorplan but is not in the netlist')
    return out


def inside_board(design, plan, pos):
    out = []
    for ref, (x, y, rot, side) in sorted(pos.items()):
        part = design.parts[ref]
        b = placemod.box_at(plan, part, x, y, rot, side)
        if ref in plan.edge_parts:
            continue                      # these are meant to hang over an edge
        m = plan.margin
        if b[0] < m or b[1] < m or b[2] > plan.width - m or b[3] > plan.height - m:
            out.append(f'{ref} ({part.value}) courtyard '
                       f'({b[0]:.1f},{b[1]:.1f})-({b[2]:.1f},{b[3]:.1f}) '
                       f'breaks the {m} mm edge margin')
    return out


def no_overlaps(design, plan, pos):
    out = []
    items = []
    for ref, (x, y, rot, side) in pos.items():
        part = design.parts[ref]
        # box_at honours the floorplan's collision overrides, so this check and the placer agree
        # on what each part occupies -- including the one module whose library courtyard is an
        # antenna keep-out rather than a mechanical outline.
        items.append((ref, part, placemod.box_at(plan, part, x, y, rot, side)))
    items.sort(key=lambda t: t[2][0])
    for i, (ra, pa, ba) in enumerate(items):
        for rb, pb, bb in items[i + 1:]:
            if bb[0] > ba[2]:             # sorted by x0: nothing further right can overlap
                break
            need = jlcpcb.min_spacing(pa.footprint, pb.footprint)
            ov = placemod.overlap(placemod._grow(ba, need / 2), placemod._grow(bb, need / 2))
            if ov:
                out.append(f'{ra} ({pa.value}) and {rb} ({pb.value}) overlap by '
                           f'{min(ov):.2f} mm (JLC asks {need} mm between these packages)')
    return out


def clear_of_holes(design, plan, pos):
    out = []
    for hx, hy, drill in plan.holes:
        r = drill / 2 + 2.5               # M3 washer, 6 mm across, plus a little
        hb = (hx - r, hy - r, hx + r, hy + r)
        for ref, (x, y, rot, side) in pos.items():
            part = design.parts[ref]
            b = placemod.box_at(plan, part, x, y, rot, side)
            if placemod.overlap(b, hb):
                out.append(f'{ref} fouls the M3 standoff at ({hx:.0f},{hy:.0f})')
    return out


def fiducials(design, plan, pos):
    """Fiducials have to be usable by the placement machine's camera, not just present.

    They carry no net and no part, which is exactly why nothing else catches a bad set: DRC sees
    three isolated copper dots and is perfectly happy. What the machine needs is three of them,
    spread out, not in a line, clear of the board edge, and *asymmetric* -- if the pattern maps
    onto itself under a 180 degree rotation the camera cannot tell a board loaded back-to-front
    from one loaded correctly, and every part goes on mirrored.
    """
    out = []
    f = plan.fiducials
    if len(f) < 3:
        out.append(f'{len(f)} fiducials; the machine needs 3 to solve for offset, rotation '
                   f'and board stretch')
        return out

    # clear of the board edge, so the camera sees the whole mask opening against board, not air
    for fx, fy in f:
        d = min(fx, fy, plan.width - fx, plan.height - fy)
        if d < 5.0:
            out.append(f'fiducial at ({fx:.1f},{fy:.1f}) is {d:.1f} mm from the board edge; '
                       f'5 mm is the working minimum')

    # spread: the triangle they span has to be a real triangle, not three dots nearly in a line
    (x1, y1), (x2, y2), (x3, y3) = f[0], f[1], f[2]
    area = abs((x2 - x1) * (y3 - y1) - (y2 - y1) * (x3 - x1)) / 2.0
    board = plan.width * plan.height
    if area < 0.03 * board:
        out.append(f'the three fiducials span {area:.0f} mm2, only {100 * area / board:.1f} % of '
                   f'the board; they are too close to collinear to solve rotation well')

    # asymmetry under a half turn about the board centre
    cx, cy = plan.width / 2.0, plan.height / 2.0
    tol = 2.0
    mirrored = [(2 * cx - fx, 2 * cy - fy) for fx, fy in f]
    if all(any(math.hypot(mx - fx, my - fy) <= tol for fx, fy in f) for mx, my in mirrored):
        out.append('the fiducial pattern is symmetric under a 180 degree rotation: a board loaded '
                   'back-to-front would look identical to the camera')
    return out


# ---------------------------------------------------------------------------------- outward
def connectors_face_out(design, plan, pos):
    """The check that stops a port opening into the middle of the board.

    For each connector with a declared mating face, rotate that face's normal and offset by the
    part's placement and confirm two things: the normal points at the edge the floorplan assigned
    it, and the face actually lands on that edge.
    """
    out = []
    for ref, f in sorted(plan.fixed.items()):
        if not f.face or not f.at_edge:
            continue
        if ref not in pos:
            continue
        (nx, ny), offset = f.face
        gn = kipcb.rotate((nx, ny), f.rot)
        want = EDGE_NORMAL[f.at_edge]
        dot = gn[0] * want[0] + gn[1] * want[1]
        if dot < 0.95:
            facing = min(EDGE_NORMAL, key=lambda e: -(gn[0] * EDGE_NORMAL[e][0]
                                                      + gn[1] * EDGE_NORMAL[e][1]))
            out.append(f'{ref} ({design.parts[ref].value}) is assigned to the {f.at_edge} edge '
                       f'but at rotation {f.rot:.0f} it opens towards the {facing}')
            continue
        fp = kipcb.rotate((nx * offset, ny * offset), f.rot)
        gx, gy = f.x + fp[0], f.y + fp[1]
        got = gx if f.at_edge in ('left', 'right') else gy
        want_c = _edge_coord(plan, f.at_edge)
        # 1 mm of tolerance: a connector is deliberately recessed a few tenths so its mounting
        # lugs clear the board edge by the fab's copper-to-edge rule. The enclosure cut-out is
        # +0.5 mm per side with a chamfer, so a small recess costs nothing.
        if abs(got - want_c) > 1.0:
            out.append(f'{ref} mating face lands {abs(got - want_c):.2f} mm from the '
                       f'{f.at_edge} edge (want it within 1.0 mm)')
    return out


# ------------------------------------------------------------------------------ RF integrity
def rf_zone_purity(design, plan, pos):
    """Nothing digital may sit inside a zone that will get a shield can over it."""
    out = []
    rf_sheets = {'RF Transmit Chain', 'RF Receive Chain & Mixers',
                 'Reference Clock & Synthesizers', 'IF Amplifiers & ADC Drivers'}
    for z in plan.zones:
        if not z.rf:
            continue
        x0, y0, x1, y1 = z.rect
        for ref, (x, y, _r, _s) in pos.items():
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                continue
            part = design.parts[ref]
            if part.sheet not in rf_sheets and ref not in plan.fixed:
                out.append(f'{ref} ({part.sheet}) sits inside RF zone {z.name}')
    return out


def _centre(pos, ref):
    return (pos[ref][0], pos[ref][1]) if ref in pos else None


def _dist(pos, a, b):
    pa, pb = _centre(pos, a), _centre(pos, b)
    if pa is None or pb is None:
        return None
    return math.hypot(pa[0] - pb[0], pa[1] - pb[1])


def layout_rules(design, plan, pos):
    """Evaluate the floorplan's own declared rules.

    Each one came from docs/04_block_design.md section 12 or from the cart's keep-out study, and
    each is a rule KiCad has no way to express.
    """
    out = []
    for kind, a, b, limit, why in plan.constraints:
        if kind == 'outside':
            x0, y0, x1, y1 = b
            for r in a:
                if r not in pos:
                    continue
                part = design.parts[r]
                bx = placemod.box_at(plan, part, pos[r][0], pos[r][1], pos[r][2], pos[r][3])
                if placemod.overlap(bx, (x0, y0, x1, y1)):
                    out.append(f'{why}: {r} ({part.value}) is inside '
                               f'({x0:.0f},{y0:.0f})-({x1:.0f},{y1:.0f})')
            continue
        if kind == 'clear_box':
            pts = [c for c in (_centre(pos, r) for r in a) if c is not None]
            if len(pts) < 2:
                continue
            x0, x1 = min(p[0] for p in pts) - 2, max(p[0] for p in pts) + 2
            y0, y1 = min(p[1] for p in pts) - 2, max(p[1] for p in pts) + 2
            for r in b:
                c = _centre(pos, r)
                if c and x0 <= c[0] <= x1 and y0 <= c[1] <= y1:
                    out.append(f'{why}: {r} sits inside '
                               f'({x0:.0f},{y0:.0f})-({x1:.0f},{y1:.0f})')
            continue
        for r in b:
            d = _dist(pos, a, r)
            if d is None:
                out.append(f'{why}: {a} or {r} is missing from the board')
            elif kind == 'near' and d > limit:
                out.append(f'{why}: {a} to {r} is {d:.1f} mm, limit {limit:.0f}')
            elif kind == 'far' and d < limit:
                out.append(f'{why}: {a} to {r} is {d:.1f} mm, minimum {limit:.0f}')
    return out


# ------------------------------------------------------------------------------------ report
def density_report(report):
    rows = []
    for r in report:
        z = r['zone']
        rows.append((z.name, z.label, r['parts'], r['area'], r['used'],
                     r['area'] / r['used'] if r['used'] else float('inf')))
    return rows
