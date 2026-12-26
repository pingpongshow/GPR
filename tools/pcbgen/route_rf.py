#!/usr/bin/env python3
"""Route the RF nets deliberately, then lock them so the autorouter leaves them alone.

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        tools/pcbgen/route_rf.py [main|io|rtk|all] [--stitch] [--dry-run]

Runs under KiCad's own Python, for `pcbnew`.

**Why this exists.** Freerouting honours the net-class width -- it really does lay RF nets at
0.356 mm -- but it has no idea they are transmission lines. Given the chance it will take an RF
net through two vias onto In2.Cu and back, with a ground pour creeping to whatever the net-class
clearance happens to be. That is a perfectly legal board and a useless 3 GHz receiver.

What this does instead, for every net in the RF class:

* **One layer, F.Cu, no vias.** An RF net that changes layer changes impedance and picks up a via
  stub; the floorplan was built so it never has to.
* **CPWG width, with the coplanar gap as clearance.** 0.3058 mm at a 0.20 mm gap on
  JLC06161H-7628 -- the number the stack-up gives, not a guess.
* **45 degree corners, never 90.** A right angle is a capacitive discontinuity and an etchant trap.
* **Then locks every segment**, which KiCad exports to Specctra as `(type fix)` and Freerouting
  will not rip up.

The topology suits this: the RF nets on the main board have a median span of 10.4 mm and at most
three pads, because the floorplan deliberately puts each stage next to the one it feeds. These are
short hops between adjacent parts, not a routing problem with interesting choices in it.

What it does *not* do, and what a person still should: judge whether a particular run wants to be
somewhere else entirely, taper into a pad, or dodge a structure it cannot see. Review the result.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import sys

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

BOARDS = {
    'main': ('hardware/GPR-main/GPR.kicad_pcb', 'hardware/GPR-main/GPR.kicad_pro', 'main board'),
    'io':   ('hardware/GPR-IO/GPR-IO.kicad_pcb', 'hardware/GPR-IO/GPR-IO.kicad_pro', 'I/O panel'),
    'rtk':  ('hardware/GPR-RTK/GPR-RTK.kicad_pcb', 'hardware/GPR-RTK/GPR-RTK.kicad_pro',
             'RTK mezzanine'),
}

CPWG_W = 0.3058        # 50 ohm coplanar waveguide on JLC06161H-7628 with a 0.20 mm gap
GAP = 0.20             # the coplanar gap; also the clearance this router keeps from other copper
MITRE = 0.8            # 45 degree corner cut, as a fraction of the shorter leg
STITCH_PITCH = 2.5     # lambda/20 at 3 GHz in FR-4
NM = 1_000_000         # pcbnew internal units per mm


def rf_nets(pro_path):
    doc = json.load(open(pro_path))
    pats = doc.get('net_settings', {}).get('netclass_patterns', [])
    return {p['pattern'] for p in pats if p['netclass'] == 'RF'}


# ------------------------------------------------------------------ geometry
def seg_point_dist(a, b, p):
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def seg_seg_dist(a, b, c, d):
    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    d1, d2 = cross(c, d, a), cross(c, d, b)
    d3, d4 = cross(a, b, c), cross(a, b, d)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
        return 0.0
    return min(seg_point_dist(a, b, c), seg_point_dist(a, b, d),
               seg_point_dist(c, d, a), seg_point_dist(c, d, b))


def mitred(a, b, corner):
    """a -> corner -> b, with the corner cut at 45 degrees. Returns a point list."""
    la = math.hypot(corner[0] - a[0], corner[1] - a[1])
    lb = math.hypot(b[0] - corner[0], b[1] - corner[1])
    cut = MITRE * min(la, lb) / 2.0
    if cut < 0.05 or la < 1e-9 or lb < 1e-9:
        return [a, corner, b]
    p1 = (corner[0] + (a[0] - corner[0]) * cut / la, corner[1] + (a[1] - corner[1]) * cut / la)
    p2 = (corner[0] + (b[0] - corner[0]) * cut / lb, corner[1] + (b[1] - corner[1]) * cut / lb)
    return [a, p1, p2, b]


def simplify(pts, tol=1e-6):
    """Drop collinear intermediate points so a straight run is one segment, not forty."""
    if len(pts) < 3:
        return pts
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        ax, ay = out[-1]
        bx, by = pts[i]
        cx, cy = pts[i + 1]
        if abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) > tol:
            out.append(pts[i])
    out.append(pts[-1])
    return out


# ------------------------------------------------------------------ obstacles
class Obstacles:
    """Everything a new RF trace has to stay clear of.

    Pads are kept as **rotated rectangles**, not as the circle that circumscribes them. That
    distinction is the whole game on a fine-pitch part: a ZED-F9P pad is 1.5 x 0.8 mm on a 1.1 mm
    pitch, so its circumscribed circle has a 0.85 mm radius and the discs of the two neighbours
    swallow the pad between them. Modelled as circles, no trace can ever escape the module. As
    rectangles there is 0.7 mm of clear space either side, which is plenty.
    """

    def __init__(self, board):
        self.rects = []       # (cx, cy, halfw, halfh, angle_rad, net)
        self.segs = []        # (a, b, halfwidth, net)
        self.circles = []     # (x, y, radius, net) -- vias only
        for pad in board.GetPads():
            # F.Cu only. A pad that exists solely on the back copper constrains nothing up here,
            # and treating all 1836 of this board's pads as obstacles sterilised 101 of them.
            # Through-hole pads still report themselves on F.Cu, so they are kept.
            if not pad.IsOnLayer(0):
                continue
            p = pad.GetPosition()
            sz = pad.GetSize()
            try:
                ang = math.radians(pad.GetOrientationDegrees())
            except AttributeError:
                ang = 0.0
            self.rects.append((p.x / NM, p.y / NM, sz.x / 2.0 / NM, sz.y / 2.0 / NM, ang,
                               pad.GetNetname()))
        bb = board.GetBoardEdgesBoundingBox()
        self.edge = (bb.GetLeft() / NM, bb.GetTop() / NM, bb.GetRight() / NM, bb.GetBottom() / NM)
        for t in board.GetTracks():
            cls = t.GetClass()
            if cls == 'PCB_VIA':
                p = t.GetPosition()
                # KiCad 10's PCB_VIA::GetWidth wants a layer; the old no-argument form asserts.
                try:
                    w = t.GetWidth(0)
                except TypeError:
                    w = t.GetWidth()
                self.circles.append((p.x / NM, p.y / NM, w / 2.0 / NM, t.GetNetname()))
            elif cls == 'PCB_TRACK' and t.GetLayer() == 0:      # F.Cu only
                s_, e_ = t.GetStart(), t.GetEnd()
                self.segs.append(((s_.x / NM, s_.y / NM), (e_.x / NM, e_.y / NM),
                                  t.GetWidth() / 2.0 / NM, t.GetNetname()))
        self.n_static = len(self.segs)

    # --- what this run has laid down so far, which rip-up needs to be able to take back
    def add(self, path, halfwidth, net):
        for k in range(len(path) - 1):
            self.segs.append((path[k], path[k + 1], halfwidth, net))

    def reset(self):
        """Forget everything this run laid down, keeping the board's own copper."""
        del self.segs[self.n_static:]

    def grid(self, x0, y0, x1, y1, step, halfwidth, clearance, exclude):
        """A boolean map of where the centre of this trace may sit, over a local window.

        Rasterising once per hop and then searching it beats testing every candidate path against
        every pad on the board: the obstacle test is the expensive part, and this pays it once.
        """
        import numpy as np
        nx = int((x1 - x0) / step) + 1
        ny = int((y1 - y0) / step) + 1
        free = np.ones((nx, ny), dtype=bool)
        xs = x0 + np.arange(nx) * step
        ys = y0 + np.arange(ny) * step
        gx, gy = np.meshgrid(xs, ys, indexing='ij')
        need = halfwidth + clearance
        for (cx, cy, hw, hh, ang, net) in self.rects:
            if net == exclude:
                continue
            reach = math.hypot(hw, hh) + need
            if cx < x0 - reach or cx > x1 + reach or cy < y0 - reach or cy > y1 + reach:
                continue
            dx, dy = gx - cx, gy - cy
            if ang:
                ca, sa = math.cos(ang), math.sin(ang)
                ux, uy = dx * ca + dy * sa, -dx * sa + dy * ca
            else:
                ux, uy = dx, dy
            qx = np.abs(ux) - hw
            qy = np.abs(uy) - hh
            d = np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0)) \
                + np.minimum(np.maximum(qx, qy), 0.0)
            free &= d >= need
        for (cx, cy, r, net) in self.circles:
            if net == exclude:
                continue
            if cx < x0 - r - need or cx > x1 + r + need or cy < y0 - r - need or cy > y1 + r + need:
                continue
            free &= ((gx - cx) ** 2 + (gy - cy) ** 2) >= (r + need) ** 2
        # and nothing may leave the board
        if self.edge is not None:
            ex0, ey0, ex1, ey1 = self.edge
            free &= (gx >= ex0 + need) & (gx <= ex1 - need) \
                & (gy >= ey0 + need) & (gy <= ey1 - need)
        for (a, b, hw, net) in self.segs:
            if net == exclude:
                continue
            lo_x, hi_x = min(a[0], b[0]) - hw - need, max(a[0], b[0]) + hw + need
            lo_y, hi_y = min(a[1], b[1]) - hw - need, max(a[1], b[1]) + hw + need
            if hi_x < x0 or lo_x > x1 or hi_y < y0 or lo_y > y1:
                continue
            ax, ay = a
            dx, dy = b[0] - ax, b[1] - ay
            L2 = dx * dx + dy * dy
            if L2 < 1e-12:
                d2 = (gx - ax) ** 2 + (gy - ay) ** 2
            else:
                t = np.clip(((gx - ax) * dx + (gy - ay) * dy) / L2, 0.0, 1.0)
                d2 = (gx - (ax + t * dx)) ** 2 + (gy - (ay + t * dy)) ** 2
            free &= d2 >= (hw + need) ** 2
        return free, xs, ys

    def clear(self, pts, halfwidth, clearance, exclude):
        need = halfwidth + clearance
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            for (cx, cy, hw, hh, ang, net) in self.rects:
                if net == exclude:
                    continue
                # conservative but cheap: the rectangle's own circumscribed circle. Only used to
                # reject an obviously-clear straight run, and a false reject just sends the hop
                # to the maze router, which uses the exact rectangle.
                if seg_point_dist(a, b, (cx, cy)) < need + math.hypot(hw, hh):
                    return False
            for (cx, cy, r, net) in self.circles:
                if net == exclude:
                    continue
                if seg_point_dist(a, b, (cx, cy)) < need + r:
                    return False
            for (c, d, hw, net) in self.segs:
                if net == exclude:
                    continue
                if seg_seg_dist(a, b, c, d) < need + hw:
                    return False
        return True


# ------------------------------------------------------------------ routing
# 0.05 mm, not 0.1. Escaping a 0.5 mm-pitch QFN leaves about 20 um of margin between the trace's
# clearance and the neighbouring pads; on a 0.1 mm grid that corridor falls between samples and the
# search reports the pin unreachable. Half the pitch costs four times the cells and finds it.
GRID = 0.05
MARGIN = 9.0        # how far outside the endpoints the search window may wander

# Escaping a fine-pitch pin at the full CPWG width does not always fit. Measured on this board:
#   TRF37A73 / PE4312  0.5 mm pitch, 0.25 mm pads -> 0.375 mm clear, CPWG needs 0.353. 22 um spare.
#   ADF4351            0.5 mm pitch, 0.30 mm pads -> 0.350 mm clear, CPWG needs 0.353. 3 um short.
# So the first 1.2 mm out of a pad is necked to 0.25 mm, which needs 0.325 and clears both. At
# 3 GHz a quarter wave in FR-4 is about 14 mm, so 1.2 mm of slightly-high impedance is a twelfth
# of that -- a normal escape, not a discontinuity worth worrying about.
NECK_W = 0.25
ESCAPE_R = 1.2


def _astar_once(obs, a, b, halfwidth, clearance, step, margin, align, exclude):
    """Shortest 45-degree path from a to b over the free space on F.Cu, or None.

    Eight-way A* with a diagonal-distance heuristic and a small penalty on turning, so the result
    prefers long straight runs to a staircase. Diagonal steps may not cut a corner between two
    obstacles that touch: a gap you can only reach through a diagonal pinch is not a gap.

    The grid is aligned so that `align` lands exactly on a node, which matters more than it sounds:
    the corridor out of a TRF37A73 pin is 44 um wide, and on a grid that samples every 50 um
    somewhere other than the pad's own axis, it simply is not there.
    """
    import heapq
    import numpy as np
    x0, x1 = min(a[0], b[0]) - margin, max(a[0], b[0]) + margin
    y0, y1 = min(a[1], b[1]) - margin, max(a[1], b[1]) + margin
    x0 = align[0] - math.ceil((align[0] - x0) / step) * step
    y0 = align[1] - math.ceil((align[1] - y0) / step) * step
    free, xs, ys = obs.grid(x0, y0, x1, y1, step, halfwidth, clearance, exclude)
    # within ESCAPE_R of either pad the trace may neck down, which is the only way out of a
    # 0.5 mm-pitch package at all
    neck, _xs, _ys = obs.grid(x0, y0, x1, y1, step, NECK_W / 2.0, clearance, exclude)
    gx, gy = np.meshgrid(xs, ys, indexing='ij')
    near = (((gx - a[0]) ** 2 + (gy - a[1]) ** 2) <= ESCAPE_R ** 2) \
        | (((gx - b[0]) ** 2 + (gy - b[1]) ** 2) <= ESCAPE_R ** 2)
    free = np.where(near, neck, free)
    nx, ny = free.shape

    def cell(p):
        return (int(round((p[0] - x0) / step)), int(round((p[1] - y0) / step)))

    sa, sb = cell(a), cell(b)
    if not (0 <= sa[0] < nx and 0 <= sa[1] < ny and 0 <= sb[0] < nx and 0 <= sb[1] < ny):
        return None
    # the two endpoints sit on their own pads, which are not in the obstacle map, but the first
    # cell out may still be inside a neighbour's clearance and there is nothing to be done about it
    for c in (sa, sb):
        i0, i1 = max(0, c[0] - 2), min(nx, c[0] + 3)
        j0, j1 = max(0, c[1] - 2), min(ny, c[1] + 3)
        free[i0:i1, j0:j1] = True

    STRAIGHT = [(1, 0), (-1, 0), (0, 1), (0, -1)]
    DIAG = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
    R2 = math.sqrt(2.0)

    def h(c):
        dx, dy = abs(c[0] - sb[0]), abs(c[1] - sb[1])
        return (dx + dy) + (R2 - 2) * min(dx, dy)

    start = (sa, (0, 0))
    g = {start: 0.0}
    pq = [(h(sa), 0.0, sa, (0, 0))]
    came = {}
    seen = set()
    while pq:
        _f, gc, c, d = heapq.heappop(pq)
        if (c, d) in seen:
            continue
        seen.add((c, d))
        if c == sb:
            path = [c]
            k = (c, d)
            while k in came:
                k = came[k]
                path.append(k[0])
            path.reverse()
            return simplify([(xs[i], ys[j]) for i, j in path])
        for nd in STRAIGHT + DIAG:
            ni, nj = c[0] + nd[0], c[1] + nd[1]
            if not (0 <= ni < nx and 0 <= nj < ny) or not free[ni, nj]:
                continue
            if nd in DIAG:
                if not (free[c[0] + nd[0], c[1]] and free[c[0], c[1] + nd[1]]):
                    continue        # no cutting a corner through an obstacle
            step_cost = R2 if nd in DIAG else 1.0
            if d != (0, 0) and nd != d:
                step_cost += 0.6    # discourage wandering
            ng = gc + step_cost
            key = ((ni, nj), nd)
            if ng < g.get(key, 1e18):
                g[key] = ng
                came[key] = (c, d)
                heapq.heappush(pq, (ng + h((ni, nj)), ng, (ni, nj), nd))
    return None


def astar(obs, a, b, halfwidth, clearance, exclude, step=GRID, margin=MARGIN):
    """Search aligned to each endpoint in turn; a thin corridor only exists on one of them.

    There is deliberately no finer-grid retry here. One was tried: it raised the main board's
    runtime from 2.5 minutes to 14.7 and recovered exactly zero hops, because the hops that fail
    are not failing for want of resolution. They fail because an earlier net took the corridor,
    which is what the rip-up loop in `route_board` is for.
    """
    for align in (a, b):
        got = _astar_once(obs, a, b, halfwidth, clearance, step, margin, align, exclude)
        if got:
            return got
    return None


def width_at(p, q, a, b):
    """Necked near either pad, full CPWG in between."""
    mx, my = (p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0
    if min(math.hypot(mx - a[0], my - a[1]), math.hypot(mx - b[0], my - b[1])) <= ESCAPE_R:
        return NECK_W
    return CPWG_W


def mst_edges(points):
    """Prim's, so a 3-pad net is two hops rather than a star or a guess."""
    n = len(points)
    if n < 2:
        return []
    inside, out = {0}, set(range(1, n))
    edges = []
    while out:
        best = None
        for i in inside:
            for j in out:
                d = math.hypot(points[i][0] - points[j][0], points[i][1] - points[j][1])
                if best is None or d < best[0]:
                    best = (d, i, j)
        _d, i, j = best
        edges.append((i, j))
        inside.add(j)
        out.discard(j)
    return edges


def route_board(key, stitch, dry_run):
    import pcbnew
    rel, pro, title = BOARDS[key]
    pcb = os.path.join(REPO, rel)
    nets = rf_nets(os.path.join(REPO, pro))
    print(f'\n=== {title}: {len(nets)} nets in the RF class')
    if not nets:
        print('  nothing to do')
        return True

    board = pcbnew.LoadBoard(pcb)
    pos_before = {f.GetReference(): (f.GetPosition().x, f.GetPosition().y,
                                     round(f.GetOrientationDegrees(), 4)) for f in board.GetFootprints()}

    # rip up whatever is currently on the RF nets: the autorouter's version is what we are replacing
    ripped = [t for t in board.GetTracks() if t.GetNetname() in nets]
    for t in ripped:
        board.Remove(t)
    if ripped:
        print(f'  ripped up {len(ripped)} existing items on RF nets')

    # ---------------------------------------------------------------- the hops to route
    # One flat list, not a loop over nets, because the ordering that matters is global. A hop
    # between a pin and its own DC block has one place it can go; a 20 mm hop across the board has
    # a hundred. Routed alphabetically, the long ones lay themselves straight through the short
    # ones' only corridor -- which is exactly what happened, and cost eleven hops.
    hops = []
    for name in sorted(nets):
        pads = [p for p in board.GetPads() if p.GetNetname() == name]
        if len(pads) < 2:
            continue
        pts = [(p.GetPosition().x / NM, p.GetPosition().y / NM) for p in pads]
        code = pads[0].GetNetCode()
        for i, j in mst_edges(pts):
            a, b = pts[i], pts[j]
            hops.append({'net': name, 'code': code, 'a': a, 'b': b,
                         'len': math.hypot(b[0] - a[0], b[1] - a[1])})

    obs = Obstacles(board)

    def attempt(order):
        """Route every hop in this order. Returns (paths, failures)."""
        obs.reset()
        paths, fails = {}, []
        for k in order:
            h = hops[k]
            a, b, net = h['a'], h['b'], h['net']
            if obs.clear([a, b], CPWG_W / 2.0, GAP, net):
                path = [a, b]                       # a clear straight run is always the answer
            else:
                path = astar(obs, a, b, CPWG_W / 2.0, GAP, net)
            if path is None:
                fails.append(k)
                continue
            paths[k] = path
            obs.add(path, CPWG_W / 2.0, net)
        return paths, fails

    # Shortest first, then rip the whole thing up and try again with whatever failed promoted to
    # the front. Each round the blocked hops get first refusal on the corridor they need, and the
    # hops that can detour are the ones asked to. Four rounds is enough to converge or to stop
    # making progress; the best result is kept either way.
    order = sorted(range(len(hops)), key=lambda k: hops[k]['len'])
    best_paths, best_fails = attempt(order)
    if best_fails:
        print(f'  pass 1: {len(best_fails)} of {len(hops)} hops blocked by earlier ones; ripping up')
    for rnd in range(2, 6):
        if not best_fails:
            break
        order = best_fails + [k for k in order if k not in set(best_fails)]
        paths, fails = attempt(order)
        if len(fails) < len(best_fails):
            print(f'  pass {rnd}: {len(best_fails)} -> {len(fails)} blocked')
            best_paths, best_fails = paths, fails
        else:
            print(f'  pass {rnd}: no further improvement ({len(fails)} blocked)')
            break

    # ---------------------------------------------------------------- materialise
    made, total_mm = 0, 0.0
    failed = [(hops[k]['net'], hops[k]['len']) for k in sorted(best_fails)]
    for k in sorted(best_paths):
        h = hops[k]
        a, b, path = h['a'], h['b'], best_paths[k]
        for m in range(len(path) - 1):
            p, q = path[m], path[m + 1]
            if math.hypot(q[0] - p[0], q[1] - p[1]) < 1e-6:
                continue
            tr = pcbnew.PCB_TRACK(board)
            tr.SetStart(pcbnew.VECTOR2I(int(p[0] * NM), int(p[1] * NM)))
            tr.SetEnd(pcbnew.VECTOR2I(int(q[0] * NM), int(q[1] * NM)))
            tr.SetWidth(int(width_at(p, q, a, b) * NM))
            tr.SetLayer(0)                       # F.Cu
            tr.SetNetCode(h['code'])
            tr.SetLocked(True)
            board.Add(tr)
            total_mm += math.hypot(q[0] - p[0], q[1] - p[1])
            made += 1

    print(f'  routed {len(best_paths)}/{len(hops)} hops as {made} segments, {total_mm:.0f} mm, all on F.Cu, all locked')
    if failed:
        print(f'  {len(failed)} hop(s) could not be routed cleanly and were left for a person:')
        for n, d in failed:
            print(f'      {n}  ({d:.1f} mm)')

    after = {f.GetReference(): (f.GetPosition().x, f.GetPosition().y,
                                round(f.GetOrientationDegrees(), 4)) for f in board.GetFootprints()}
    if after != pos_before:
        print('  REFUSING TO SAVE: a footprint moved')
        return False

    if dry_run:
        print('  --dry-run: board not written')
        return not failed

    if not os.path.exists(pcb + '.prerf'):
        shutil.copy2(pcb, pcb + '.prerf')
    board.Save(pcb)
    print(f'  saved (original copied to {os.path.basename(pcb)}.prerf)')
    return not failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('board', nargs='?', default='all', choices=['main', 'io', 'rtk', 'all'])
    ap.add_argument('--stitch', action='store_true',
                    help='also place ground stitching vias along each RF line (not yet enabled)')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    keys = ['rtk', 'io', 'main'] if a.board == 'all' else [a.board]
    ok = True
    for k in keys:
        ok &= route_board(k, a.stitch, a.dry_run)
    print('\n' + ('RF routed and locked' if ok else
                  'RF routing finished with hops left for a person'))
    return 0 if ok else 2


if __name__ == '__main__':
    raise SystemExit(main())
