"""Grid A* router for schematic wires.

Rules (KiCad connectivity-safe):
  * never enters a symbol body / field text / label text cell
  * never touches a pin endpoint or pin line that is not the target
  * may cross a wire of another net only at a right angle, never on that
    wire's endpoints/corners, never run collinear on it
  * may terminate on any cell of a same-net wire (junction added)
"""
import heapq
import math

from kisch import GRID, P, xform, find, find_all

DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1)]


def g(v):
    return int(round(v / GRID))


def _graphic_bbox(ls, unit):
    xs, ys = [], []
    for sub in find_all(ls.node, 'symbol'):
        parts = sub[1].rsplit('_', 2)
        u, b = int(parts[1]), int(parts[2])
        if u not in (0, unit) or b not in (0, 1):
            continue
        for it in sub[2:]:
            if not isinstance(it, list):
                continue
            k = it[0]
            if k == 'rectangle':
                s, e = find(it, 'start'), find(it, 'end')
                xs += [float(s[1]), float(e[1])]
                ys += [float(s[2]), float(e[2])]
            elif k in ('polyline', 'bezier'):
                for xy in find_all(find(it, 'pts'), 'xy'):
                    xs.append(float(xy[1]))
                    ys.append(float(xy[2]))
            elif k == 'circle':
                c, r = find(it, 'center'), float(find(it, 'radius')[1])
                xs += [float(c[1]) - r, float(c[1]) + r]
                ys += [float(c[2]) - r, float(c[2]) + r]
            elif k == 'arc':
                for key in ('start', 'mid', 'end'):
                    q = find(it, key)
                    xs.append(float(q[1]))
                    ys.append(float(q[2]))
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


class Router:
    def __init__(self, sheet, size=(420, 297)):
        self.s = sheet
        self.W, self.H = g(size[0]), g(size[1])
        self.block = set()          # hard obstacles
        self.pincell = {}           # cell -> (ref,pin)
        self.wire = {}              # cell -> {net: set('H','V')}
        self.node = {}              # cell -> set(net)  endpoints / corners / junctions
        self.done_comps = set()
        self.done_items = 0

    # ---------------------------------------------------------- obstacle map
    def _mark_rect(self, x0, y0, x1, y1, pad=0):
        for i in range(g(min(x0, x1)) - pad, g(max(x0, x1)) + pad + 1):
            for j in range(g(min(y0, y1)) - pad, g(max(y0, y1)) + pad + 1):
                self.block.add((i, j))

    def _text_rect(self, txt, x, y, ang, just, size=1.27):
        w = max(1, len(txt)) * size * 0.85
        h = size * 1.1
        horiz = ang in (0, 180)
        if horiz:
            if 'left' in just:
                xa, xb = x, x + w
            elif 'right' in just:
                xa, xb = x - w, x
            else:
                xa, xb = x - w / 2, x + w / 2
            ya, yb = y - h / 2, y + h / 2
            if 'bottom' in just:
                ya, yb = y - h, y
        else:
            if 'left' in just:
                ya, yb = y - w, y
            elif 'right' in just:
                ya, yb = y, y + w
            else:
                ya, yb = y - w / 2, y + w / 2
            xa, xb = x - h / 2, x + h / 2
        return xa, ya, xb, yb

    def refresh(self):
        """Add obstacles for components/labels added since last call."""
        for c in self.s.comps:
            if id(c) in self.done_comps:
                continue
            self.done_comps.add(id(c))
            bb = _graphic_bbox(c.ls, c.unit)
            if bb:
                pts = [xform(bb[0], bb[1], c.rot, c.mirror), xform(bb[2], bb[3], c.rot, c.mirror)]
                x0 = c.at[0] + min(p[0] for p in pts)
                x1 = c.at[0] + max(p[0] for p in pts)
                y0 = c.at[1] + min(p[1] for p in pts)
                y1 = c.at[1] + max(p[1] for p in pts)
                self._mark_rect(x0, y0, x1, y1)
            for p in c.ls.pins_for_unit(c.unit):
                ex, ey = c._abs(p)
                vx, vy = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[int(p['ang']) % 360]
                dx, dy = xform(vx * p.get('len', 2.54), vy * p.get('len', 2.54), c.rot, c.mirror)
                ln = max(1, g(math.hypot(dx, dy)))
                ux, uy = (round(dx / max(abs(dx), abs(dy), 1e-9)), round(dy / max(abs(dx), abs(dy), 1e-9)))
                for k in range(1, ln + 1):
                    self.block.add((g(ex) + ux * k, g(ey) + uy * k))
                self.pincell[(g(ex), g(ey))] = (c.ref, p['num'])
            # fields
            for k in ('Reference', 'Value'):
                if k == 'Value' and (c.hide_value or c.ls.power and False):
                    continue
                if c.ls.power and k == 'Reference':
                    continue
                pos, ang, just = c._prop_pos(k)
                txt = c.ref if k == 'Reference' else str(c.value)
                self._mark_rect(*self._text_rect(txt, pos[0], pos[1], ang, just or []))
        for it in self.s.items[self.done_items:]:
            k = it[0]
            if k in ('label', 'hierarchical_label', 'global_label'):
                at = find(it, 'at')
                x, y, ang = float(at[1]), float(at[2]), int(float(at[3]))
                w = len(it[1]) * 1.1 + (3 if k != 'label' else 0.5)
                if ang == 0:
                    r = (x + 0.6, y - 1.0, x + w, y + 1.0)
                elif ang == 180:
                    r = (x - w, y - 1.0, x - 0.6, y + 1.0)
                elif ang == 90:
                    r = (x - 1.0, y - w, x + 1.0, y - 0.6)
                else:
                    r = (x - 1.0, y + 0.6, x + 1.0, y + w)
                self._mark_rect(*r)
            elif k == 'text':
                at = find(it, 'at')
                self._mark_rect(*self._text_rect(it[1], float(at[1]), float(at[2]), 0, ['left', 'bottom'], 1.5))
            elif k == 'wire':
                pts = find_all(find(it, 'pts'), 'xy')
                a = (float(pts[0][1]), float(pts[0][2]))
                b = (float(pts[1][1]), float(pts[1][2]))
                self._mark_wire(a, b, ('pt', self.s.name) + P(*a))
            elif k == 'junction':
                at = find(it, 'at')
                c = (g(float(at[1])), g(float(at[2])))
                self.node.setdefault(c, []).append(('pt', self.s.name) + P(float(at[1]), float(at[2])))
        self.done_items = len(self.s.items)

    def _mark_wire(self, a, b, net):
        ia, ja, ib, jb = g(a[0]), g(a[1]), g(b[0]), g(b[1])
        o = 'H' if ja == jb else 'V'
        n = max(abs(ib - ia), abs(jb - ja))
        di = (ib > ia) - (ib < ia)
        dj = (jb > ja) - (jb < ja)
        for k in range(n + 1):
            c = (ia + di * k, ja + dj * k)
            self.wire.setdefault(c, []).append((net, o))
        self.node.setdefault((ia, ja), []).append(net)
        self.node.setdefault((ib, jb), []).append(net)

    # ---------------------------------------------------------- search
    def _netof(self, pt):
        return self.s.uf.f(('pt', self.s.name) + P(*pt))

    def route(self, a, b, bend=6.0, cross=4.0, near=0.6, max_expand=600000, to_net=False):
        """Route from point a to point b. With to_net=True the route may end on any
        wire cell of b's net (a junction is added there). Draws wires."""
        self.refresh()
        s = self.s
        uf = s.uf
        na = s._touch(a)
        nb = s._touch(b)
        allowed = {uf.f(na), uf.f(nb)}
        start, goal = (g(a[0]), g(a[1])), (g(b[0]), g(b[1]))
        goals = {goal}
        if to_net:
            for c, lst in self.wire.items():
                if any(uf.f(k) == uf.f(nb) for k, _ in lst):
                    goals.add(c)
        wroot = {c: [(uf.f(k), o) for k, o in lst] for c, lst in self.wire.items()}
        nroot = {c: {uf.f(k) for k in lst} for c, lst in self.node.items()}

        def passable(c, d):
            if c in goals or c == start:
                return True
            if not (0 <= c[0] < self.W and 0 <= c[1] < self.H):
                return False
            if c in self.block or c in self.pincell:
                return False
            nd = nroot.get(c)
            if nd:
                return False
            w = wroot.get(c)
            if w:
                o = 'H' if d[1] == 0 else 'V'
                for net, o2 in w:
                    if net in allowed or o2 == o:
                        return False
            return True

        def h(c):
            return min(abs(c[0] - t[0]) + abs(c[1] - t[1]) for t in (goals if len(goals) < 40 else [goal]))

        openq = [(h(start), 0.0, start, None)]
        best = {(start, None): 0.0}
        prev = {}
        found = None
        expand = 0
        while openq:
            f, cost, c, d = heapq.heappop(openq)
            if c in goals and c != start:
                found = (c, d)
                break
            expand += 1
            if expand > max_expand:
                break
            for nd_ in DIRS:
                if d is not None and nd_ == (-d[0], -d[1]):
                    continue
                n = (c[0] + nd_[0], c[1] + nd_[1])
                if not passable(n, nd_):
                    continue
                if d is not None and nd_ != d and c in wroot and c != start:
                    continue  # never bend on top of a crossing
                step = 1.0
                if d is not None and nd_ != d:
                    step += bend
                if n in wroot and n not in goals:
                    step += cross
                for q in DIRS:
                    if (n[0] + q[0], n[1] + q[1]) in self.block:
                        step += near
                nc = cost + step
                key = (n, nd_)
                if nc < best.get(key, 1e18):
                    best[key] = nc
                    prev[key] = (c, d)
                    heapq.heappush(openq, (nc + h(n), nc, n, nd_))
        if not found:
            raise RuntimeError(f'{s.name}: no route {a} -> {b}')
        path = [found[0]]
        key = found
        while key in prev:
            key = prev[key]
            path.append(key[0])
        path.reverse()
        pts = [path[0]]
        for i in range(1, len(path) - 1):
            p0, p1, p2 = path[i - 1], path[i], path[i + 1]
            if (p1[0] - p0[0], p1[1] - p0[1]) != (p2[0] - p1[0], p2[1] - p1[1]):
                pts.append(p1)
        pts.append(path[-1])
        mm = [P(x * GRID, y * GRID) for x, y in pts]
        mm[0] = P(*a)
        end_on_goal = found[0] == goal
        if end_on_goal:
            mm[-1] = P(*b)
        s.wire(*mm)
        if not end_on_goal:
            s.junction(mm[-1])
        self.refresh()
        return mm
