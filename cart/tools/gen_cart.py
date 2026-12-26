#!/usr/bin/env python3
"""Generate the GPR-1 cart drawings and cutting layouts.

    python3 gen_cart.py

Writes to ../cad/:
    cart_ga.svg          A3 general arrangement - side and plan, with the metal keep-out drawn on
    cart_panels.dxf      route A nesting: every plywood and HDPE panel on one 1220 x 610 sheet

Geometry lives in CART below. The script asserts its own clearances and validates the DXF it
writes, so a change that breaks the design fails here rather than at the saw. The keep-out rule it
enforces comes from antenna/tools/keepout_study.py, not from a textbook formula: transverse metal
(parallel to the dipoles) must stay 200 mm clear of the pod, longitudinal metal may come to 25 mm.
"""
from __future__ import annotations

import math
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'cad')

# ---------------------------------------------------------------- geometry (mm, travel along +Y)
CART = dict(
    pod_len=392.0, pod_wid=352.0, pod_h=79.0,      # over the skid plate and cleats
    rail_gap=25.0,                                  # longitudinal rail clearance to the pod side
    rail_t=12.0, rail_h=140.0,
    axle_clear=200.0,                               # transverse metal keep-out behind the pod
    wheel_d=200.0, wheel_w=45.0,
    deck_y=600.0, deck_len=200.0, deck_wid=300.0,   # electronics deck
    grip_y=1100.0, grip_z=950.0,
    mast_y=660.0, mast_h=300.0,
    front_strap_y=-10.0, front_strap_h=60.0,
)
CART['axle_y'] = CART['pod_len'] + CART['axle_clear']
CART['rail_x'] = CART['pod_wid'] / 2 + CART['rail_gap']
CART['rail_len'] = CART['axle_y'] + 110.0
MASS = dict(pod=2.47, electronics=1.15, frame=3.0)
G = 9.81


# ------------------------------------------------------------------------------ tiny SVG writer
class Draw:
    def __init__(self, w, h, scale, ox, oy):
        self.o, self.s, self.ox, self.oy, self.w, self.h = [], scale, ox, oy, w, h

    def frame(self, scale, ox, oy):
        """Switch to a new view: model (x, y) maps to page (ox + x*scale, oy - y*scale)."""
        self.s, self.ox, self.oy = scale, ox, oy

    def page_text(self, px, py, s, size=3.2, anchor='start', weight='normal'):
        self.o.append(f'<text x="{px:.2f}" y="{py:.2f}" font-family="sans-serif" '
                      f'font-size="{size}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>')

    def xy(self, x, y):
        return self.ox + x * self.s, self.oy - y * self.s

    def line(self, a, b, style='stroke:#000;stroke-width:0.8'):
        (x1, y1), (x2, y2) = self.xy(*a), self.xy(*b)
        self.o.append(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" style="{style}"/>')

    def rect(self, x, y, w, h, style='fill:none;stroke:#000;stroke-width:0.8'):
        px, py = self.xy(x, y + h)
        self.o.append(f'<rect x="{px:.2f}" y="{py:.2f}" width="{w*self.s:.2f}" '
                      f'height="{h*self.s:.2f}" style="{style}"/>')

    def circle(self, x, y, r, style='fill:none;stroke:#000;stroke-width:0.8'):
        px, py = self.xy(x, y)
        self.o.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{r*self.s:.2f}" style="{style}"/>')

    def text(self, x, y, s, size=3.2, anchor='start', style=''):
        px, py = self.xy(x, y)
        self.o.append(f'<text x="{px:.2f}" y="{py:.2f}" font-family="sans-serif" '
                      f'font-size="{size}" text-anchor="{anchor}" style="{style}">{s}</text>')

    def dim(self, a, b, off, label, vertical=False):
        """Dimension line with witness lines and a label."""
        if vertical:
            xa = a[0] + off
            self.line((a[0], a[1]), (xa + 3, a[1]), 'stroke:#888;stroke-width:0.3')
            self.line((b[0], b[1]), (xa + 3, b[1]), 'stroke:#888;stroke-width:0.3')
            self.line((xa, a[1]), (xa, b[1]), 'stroke:#000;stroke-width:0.4')
            self.text(xa - 2, (a[1] + b[1]) / 2, label, 3.0, 'middle',
                      f'transform:rotate(-90 {self.xy(xa - 2, (a[1]+b[1])/2)[0]:.1f} '
                      f'{self.xy(xa - 2, (a[1]+b[1])/2)[1]:.1f})')
        else:
            ya = a[1] + off
            self.line((a[0], a[1]), (a[0], ya + 3), 'stroke:#888;stroke-width:0.3')
            self.line((b[0], b[1]), (b[0], ya + 3), 'stroke:#888;stroke-width:0.3')
            self.line((a[0], ya), (b[0], ya), 'stroke:#000;stroke-width:0.4')
            self.text((a[0] + b[0]) / 2, ya + 4, label, 3.0, 'middle')

    def svg(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}mm" height="{self.h}mm" '
                f'viewBox="0 0 {self.w} {self.h}"><rect width="{self.w}" height="{self.h}" '
                f'fill="white"/>' + '\n'.join(self.o) + '</svg>')


# ------------------------------------------------------------------------------ minimal DXF R12
def dxf(polys, texts, path):
    o = ['0', 'SECTION', '2', 'ENTITIES']
    for layer, pts in polys:
        o += ['0', 'POLYLINE', '8', layer, '66', '1', '70', '1']
        for x, y in pts:
            o += ['0', 'VERTEX', '8', layer, '10', f'{x:.3f}', '20', f'{y:.3f}']
        o += ['0', 'SEQEND', '8', layer]
    for layer, x, y, h, s in texts:
        o += ['0', 'TEXT', '8', layer, '10', f'{x:.3f}', '20', f'{y:.3f}', '40', f'{h:.2f}', '1', s]
    o += ['0', 'ENDSEC', '0', 'EOF']
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w').write('\n'.join(o) + '\n')
    return path


def check_dxf(path):
    """Group codes paired, sections balanced, every polyline closed with a SEQEND."""
    t = open(path).read().split('\n')[:-1]
    assert len(t) % 2 == 0, 'odd number of DXF lines: group codes are not paired'
    codes = t[0::2]
    assert all(c.strip().lstrip('-').isdigit() for c in codes), 'non-numeric group code'
    body = '\n'.join(t)
    assert body.count('SECTION') == body.count('ENDSEC') and body.endswith('EOF')
    assert body.count('POLYLINE') == body.count('SEQEND'), 'unclosed polyline'
    return body.count('POLYLINE')


# ---------------------------------------------------------------------------------- the drawing
def general_arrangement(c, path):
    """A3 landscape: side elevation above, plan below, title block bottom right."""
    S = 0.125                                                # about 1:8
    d = Draw(420, 297, S, 34, 148)                           # side view: ground line at y=148 mm
    wr = c['wheel_d'] / 2
    pod_y1 = c['pod_len']
    rail_z = c['pod_h'] + 6

    d.page_text(34, 18, 'SIDE ELEVATION', 5.5, weight='bold')
    d.page_text(34, 25, 'travel to the right; the dipoles run across the page', 3.2)

    d.line((-230, 0), (1200, 0), 'stroke:#000;stroke-width:1.0')          # ground
    d.rect(0, 0, c['pod_len'], c['pod_h'], 'fill:#f6d5cc;stroke:#000;stroke-width:0.9')
    d.text(c['pod_len'] / 2, c['pod_h'] / 2 - 12, 'POD on its skid', 3.4, 'middle')
    d.rect(c['front_strap_y'], rail_z, c['rail_len'], c['rail_h'],
           'fill:none;stroke:#000;stroke-width:1.0')
    d.text(20, rail_z + c['rail_h'] / 2, 'longitudinal side rails x2', 3.2)
    d.circle(c['axle_y'], wr, wr, 'fill:none;stroke:#000;stroke-width:1.2')
    d.circle(c['axle_y'], wr, 7, 'fill:#000;stroke:none')
    d.text(c['axle_y'] - wr - 10, wr - 40, f'{c["wheel_d"]:.0f} dia', 3.2, 'end')

    deck_z = rail_z + c['rail_h']
    d.rect(c['deck_y'], deck_z, c['deck_len'], 12, 'fill:#ddd;stroke:#000;stroke-width:0.8')
    d.rect(c['deck_y'] + 8, deck_z + 12, 155, 70, 'fill:#e8f0ff;stroke:#000;stroke-width:0.9')
    d.text(c['deck_y'] + 86, deck_z + 44, 'electronics', 3.2, 'middle')
    d.line((c['mast_y'], deck_z + 82), (c['mast_y'], deck_z + 82 + c['mast_h']),
           'stroke:#000;stroke-width:1.4')
    d.circle(c['mast_y'], deck_z + 82 + c['mast_h'] + 18, 18, 'fill:#cfc;stroke:#000;stroke-width:0.9')
    d.text(c['mast_y'] + 26, deck_z + 82 + c['mast_h'] + 18, 'GNSS on its ground plane', 3.2)

    d.line((c['axle_y'] + 30, rail_z), (c['grip_y'], c['grip_z']), 'stroke:#000;stroke-width:2.0')
    d.line((c['grip_y'] - 55, c['grip_z'] + 26), (c['grip_y'] + 25, c['grip_z'] - 14),
           'stroke:#000;stroke-width:3.2')
    d.text(c['grip_y'] - 150, c['grip_z'] + 52, 'grip: SCAN deadman + MARK', 3.2)

    # keep-out band, drawn just below the ground line
    ko = c['axle_clear']
    d.rect(-ko, -34, c['pod_len'] + 2 * ko, 26, 'fill:#c00;stroke:none;opacity:0.18')
    d.text(-ko + 8, -25, f'NO TRANSVERSE METAL within {ko:.0f} mm of the pod', 3.2, 'start')

    d.dim((0, -40), (pod_y1, -40), -22, f'pod {c["pod_len"]:.0f}')
    d.dim((pod_y1, -40), (c['axle_y'], -40), -22, f'{ko:.0f}')
    d.dim((0, -40), (c['grip_y'], -40), -50, f'overall {c["grip_y"]:.0f}')
    d.dim((c['grip_y'], 0), (c['grip_y'], c['grip_z']), 40, f'grip {c["grip_z"]:.0f}', vertical=True)

    # ---------------- plan view, its own frame lower down the sheet
    d.frame(S, 34, 246)
    d.page_text(34, 175, 'PLAN', 5.5, weight='bold')
    d.rect(0, -c['pod_wid'] / 2, c['pod_len'], c['pod_wid'],
           'fill:#f6d5cc;stroke:#000;stroke-width:0.9')
    d.text(c['pod_len'] / 2, -6, 'POD', 3.6, 'middle')
    for sgn in (+1, -1):
        y0 = sgn * c['rail_x'] - (c['rail_t'] if sgn < 0 else 0)
        d.rect(c['front_strap_y'], y0, c['rail_len'], c['rail_t'],
               'fill:#ccc;stroke:#000;stroke-width:0.8')
        wy = sgn * (c['rail_x'] + c['rail_t'] + 4) - (c['wheel_w'] if sgn < 0 else 0)
        d.rect(c['axle_y'] - c['wheel_d'] / 2, wy, c['wheel_d'], c['wheel_w'],
               'fill:#eee;stroke:#000;stroke-width:0.8')
    d.rect(c['deck_y'], -c['deck_wid'] / 2, c['deck_len'], c['deck_wid'],
           'fill:#ddd;stroke:#000;stroke-width:0.8')
    d.text(c['deck_y'] + c['deck_len'] / 2, -6, 'deck', 3.2, 'middle')
    d.line((c['axle_y'], -c['rail_x'] - 70), (c['axle_y'], c['rail_x'] + 70),
           'stroke:#c00;stroke-width:1.4')
    d.text(c['axle_y'] + 90, c['rail_x'] + 78, 'axle is transverse metal: 200 mm back', 3.0)
    d.dim((0, -c['pod_wid'] / 2), (0, c['pod_wid'] / 2), -26, f'pod {c["pod_wid"]:.0f}', vertical=True)
    d.dim((c['axle_y'] - 150, -c['rail_x'] - c['rail_t']),
          (c['axle_y'] - 150, c['rail_x'] + c['rail_t']), 26,
          f'track {2 * (c["rail_x"] + c["rail_t"]):.0f}', vertical=True)
    d.text(10, -c['rail_x'] - 60, f'rails clear the pod by {c["rail_gap"]:.0f} - longitudinal '
           f'metal may come close (01_design.md)', 3.0)

    # ---------------- title block, page coordinates
    d.o.append('<rect x="266" y="252" width="150" height="41" fill="none" stroke="#000" '
               'stroke-width="0.6"/>')
    d.page_text(270, 262, 'GPR-1 CART - GENERAL ARRANGEMENT', 5, weight='bold')
    d.page_text(270, 270, 'GPR-1-CART-001    2026-09-19    mm    A3 at 1:8', 3.0)
    d.page_text(270, 277, f'payload {MASS["pod"] + MASS["electronics"]:.2f} kg    '
                          f'frame target {MASS["frame"]:.1f} kg', 3.0)
    d.page_text(270, 284, 'generated by cart/tools/gen_cart.py - do not scale', 3.0)
    d.page_text(270, 290, 'keep-out from antenna/tools/keepout_study.py', 3.0)

    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w').write(d.svg())
    return path


# ------------------------------------------------------------------- route A nesting (ply/HDPE)
def panels(c):
    """(name, width, height, material) for the flat-pack route."""
    return [
        ('P1 side rail L', c['rail_len'], c['rail_h'], '12 ply'),
        ('P2 side rail R', c['rail_len'], c['rail_h'], '12 ply'),
        ('P3 rear cross', 2 * c['rail_x'], c['rail_h'], '12 ply'),
        ('P4 front strap', 2 * c['rail_x'], c['front_strap_h'], '12 ply'),
        ('P5 deck', c['deck_len'], c['deck_wid'], '12 ply'),
        ('P6 axle block L', 160.0, 120.0, '18 ply'),
        ('P7 axle block R', 160.0, 120.0, '18 ply'),
        ('P8 pod pad', c['pod_len'] - 40, 90.0, '6 HDPE'),
    ]


def nest(c, path, sheet=(1220.0, 610.0), kerf=6.0):   # a standard quarter sheet
    polys, texts, x, y, row_h = [], [], kerf, kerf, 0.0
    for name, w, h, mat in sorted(panels(c), key=lambda p: -p[2]):    # tallest first packs better
        if x + w > sheet[0] - kerf:
            x, y, row_h = kerf, y + row_h + kerf, 0.0
        assert y + h <= sheet[1] - kerf, f'{name} does not fit the {sheet[0]:.0f}x{sheet[1]:.0f} sheet'
        polys.append(('PANEL', [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]))
        texts.append(('TEXT', x + 8, y + h / 2, 10.0, f'{name} [{mat}]'))
        x += w + kerf
        row_h = max(row_h, h)
    polys.append(('SHEET', [(0, 0), (sheet[0], 0), (sheet[0], sheet[1]), (0, sheet[1])]))
    dxf(polys, texts, path)
    return path, check_dxf(path)


# ----------------------------------------------------------------------------------- self-check
def checks(c):
    """Every assertion the design has to satisfy. Fails here rather than at the saw."""
    out = []
    ko = c['axle_clear']
    gap = c['axle_y'] - c['pod_len']
    assert gap >= ko, f'axle only {gap:.0f} mm behind the pod, needs {ko:.0f}'
    out.append(('axle (transverse metal) behind the pod', gap, '>= 200'))

    assert c['rail_x'] - c['pod_wid'] / 2 >= 20, 'side rail fouls the pod'
    out.append(('side rail clearance to the pod', c['rail_x'] - c['pod_wid'] / 2, '>= 20, may be close'))

    # the deck and its box must clear the wheel
    assert c['deck_y'] >= c['axle_y'] - c['deck_len'] / 2, 'deck overhangs the axle too far forward'
    out.append(('deck front edge behind the pod', c['deck_y'] - c['pod_len'], '> 0'))

    # wheels must not foul the pod in plan
    assert c['axle_y'] - c['wheel_d'] / 2 > c['pod_len'], 'wheel overlaps the pod in side view'
    out.append(('wheel leading edge clear of the pod', c['axle_y'] - c['wheel_d'] / 2 - c['pod_len'], '> 0'))

    # statics
    fwd = MASS['pod'] * G * (c['axle_y'] - c['pod_len'] / 2) + MASS['frame'] * G * (c['axle_y'] - c['pod_len'] * 0.9)
    back = MASS['electronics'] * G * (c['deck_y'] + c['deck_len'] / 2 - c['axle_y'])
    assert fwd > back, 'cart tips backwards onto the handle when parked'
    out.append(('parked: forward vs rearward moment (Nm)', (fwd - back) / 1000, '> 0'))

    lift = MASS['pod'] * G * (c['axle_y'] - c['pod_len'] / 2) / (c['grip_y'] - c['axle_y'])
    assert lift < 40, 'too heavy to lift the pod at the handle'
    out.append(('handle force to lift the pod clear (N)', lift, '< 40'))

    mm_per_count = math.pi * c['wheel_d'] / (600 * 4)
    assert mm_per_count < 2.0, 'odometry too coarse'
    out.append(('odometry, 600 CPR x4 (mm/count)', mm_per_count, '< 2'))
    return out


def main():
    c = CART
    for name, val, want in checks(c):
        print(f'  {name:46} {val:8.2f}  {want}')
    ga = general_arrangement(c, os.path.join(OUT, 'cart_ga.svg'))
    pth, npoly = nest(c, os.path.join(OUT, 'cart_panels.dxf'))
    print(f'\nwrote {os.path.normpath(ga)}')
    print(f'wrote {os.path.normpath(pth)} ({npoly} closed polylines, DXF validated)')
    print(f'\ncart envelope {c["pod_wid"]:.0f} wide x {c["grip_y"]:.0f} long x {c["grip_z"]:.0f} high')


if __name__ == '__main__':
    main()
