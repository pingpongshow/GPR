#!/usr/bin/env python3
"""Design calculator for the GPR-1 antenna pod: geometry, resistive loading, and the numbers that
go into the PCB, the cavity drawing and the docs.

The element is a resistively loaded bow-tie dipole (a "ladder" bow-tie: the copper arm is cut into
panels and the cuts are bridged by chip resistors). The loading follows a Wu-King style profile,
which is the classic way to stop a GPR dipole from ringing after the pulse has left it.

Model
    * Each arm is a wire grid (radial wires + transverse ties) solved with tools/mom.py.
    * A cut carries a lumped resistor on every radial; n_rad resistors in parallel reproduce the
      wanted cut resistance, so each radial gets n_rad x R_cut.
    * The pod sits on soil, so the antenna sees an effective permittivity eps_eff = (1 + eps_soil)/2.
      A free-space solve at f * sqrt(eps_eff) with impedance divided by sqrt(eps_eff) is the standard
      first-order stand-in for the loaded half space; treat absolute impedance as +-30 % and use the
      measured pod calibration (docs/03_calibration.md) for the real numbers.

Metrics per loading value
    efficiency   radiated power / input power (the resistors eat the rest)
    ring         late-time |S11| impulse response relative to the main peak, in dB - the number that
                 actually matters for GPR, because ringing masks shallow targets
    match        fraction of the band under -10 dB return loss against the feed impedance

Usage
    python3 pod_design.py explore       # arm length / flare study
    python3 pod_design.py sweep         # loading sweep -> csv + svg, recommends a profile
    python3 pod_design.py report        # final design: tables, plots, NEC deck (writes ../out)
"""
from __future__ import annotations

import argparse
import cmath
import csv
import json
import math
import os
from dataclasses import dataclass, asdict, field

import numpy as np

import mom

C0 = mom.C0
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out')


# --------------------------------------------------------------------------------------- spec
@dataclass
class PodSpec:
    """Physical description of one pod. Lengths in mm, frequencies in MHz (in-ground)."""

    name: str = 'U500'
    f_lo: float = 250.0            # usable band on soil
    f_hi: float = 1200.0
    eps_soil: float = 9.0          # design soil (damp sand / typical glacial till)
    arm_len: float = 134.0         # apex to the straight outer edge, along the axis
    flare: float = 60.0            # full flare angle (packaging: width = 2*arm*tan(flare/2))
    gap: float = 6.0               # total feed gap between the two apexes
    cut_frac: tuple = (0.313, 0.537, 0.769, 0.925)  # resistor cuts as a fraction of arm_len
                                   # (42, 72, 103, 124 mm on the 134 mm arm)
    res_pitch: float = 15.0        # chip-resistor pitch across a cut on the PCB (mm)
    n_x: int = 13                  # model mesh: grid stations apex -> outer edge (model only)
    r_end: float = 300.0           # Wu-King scale: total series resistance from apex to the last cut
    z_feed: float = 100.0          # balanced feed: TCM2-43X+ 1:2 balun from the 50 ohm coax
    feed_l_nh: float = 9.4         # series tuning, split 2 x 4.7 nH to keep the feed balanced
    tx_rx_sep: float = 175.0       # element pitch in the cavity: board height plus a septum channel

    @property
    def cell(self) -> float:
        """Grid pitch in mm. Square cells keep the wire-grid radius a = cell/2pi well inside a
        segment length, which the thin-wire kernel needs."""
        return self.arm_len / self.n_x

    @property
    def cut_idx(self):
        """Cut fractions snapped to the model grid (the mesh must have a node at every cut)."""
        idx = sorted({min(max(1, round(c * self.n_x)), self.n_x - 1) for c in self.cut_frac})
        if len(idx) != len(self.cut_frac):
            raise ValueError(f'mesh too coarse: n_x={self.n_x} cannot resolve cuts {self.cut_frac}')
        return tuple(idx)

    @property
    def cuts(self):
        return tuple(i / self.n_x for i in self.cut_idx)

    @property
    def eps_eff(self) -> float:
        return (1.0 + self.eps_soil) / 2.0

    @property
    def scale(self) -> float:
        """Free-space frequency multiplier for a given on-ground frequency."""
        return math.sqrt(self.eps_eff)

    def band(self, n=41):
        return np.linspace(self.f_lo, self.f_hi, n)


# --------------------------------------------------------------------- Wu-King loading profile
def cut_resistors(spec: PodSpec):
    """Lumped resistance at each cut for a Wu-King 1/(1 - z/h) internal-impedance profile.

    r(z) = A / (1 - z/h) ohm/m, sampled at the cut and multiplied by the length of the panel that
    cut represents (midpoint rule):  R_i = A * panel_i / (1 - z_i/h).
    The integral form would diverge at the tip, which is exactly the part of a Wu-King taper that
    cannot be built; sampling at the cut keeps the shape and stays finite. A is scaled so the
    resistors sum to spec.r_end (total series resistance apex -> last cut).
    """
    h = spec.arm_len
    z = [c * h for c in spec.cut_frac]
    edges = [0.0] + [0.5 * (z[i] + z[i + 1]) for i in range(len(z) - 1)] + [h]
    raw = [(edges[i + 1] - edges[i]) / (1.0 - zi / h) for i, zi in enumerate(z)]
    s = sum(raw)
    return [spec.r_end * x / s for x in raw]


# -------------------------------------------------------------------------------- wire model
def _stations(spec: PodSpec):
    """Uniform grid along the arm: every station carries a transverse tie except the cut stations,
    where the copper is severed and bridged by resistors."""
    mm = 1e-3
    d = spec.cell * mm
    L = spec.arm_len * mm
    stops = [round(i * d, 9) for i in range(spec.n_x + 1)]
    cuts = [stops[i] for i in spec.cut_idx]
    ties = [x for i, x in enumerate(stops) if i not in (0,) and i not in spec.cut_idx]
    return L, d, cuts, ties, stops


def build(spec: PodSpec, loads_on=True, cut_r=None):
    """Wire-grid model of the bow-tie pair: a cartesian ladder (axial wires + transverse ties)
    clipped to the triangular arm. Returns (structure, feed_basis, loads, info).

    Axial wires run parallel to the feed axis on a `cell` pitch, so the mesh is the wire-grid
    equivalent of the copper ladder actually etched on the element PCB: each axial wire crossing a
    cut is one chip resistor. Radial wires converging on the apex would overlap each other there and
    wreck the conditioning, which is why the grid is cartesian.
    """
    mm = 1e-3
    half = math.radians(spec.flare) / 2.0
    tan = math.tan(half)
    L, d, cuts, ties, stops = _stations(spec)
    # The delta-gap source occupies one grid cell: sub-cell segments next to the feed would break the
    # thin-wire kernel (a = cell/2pi). The PCB's real gap (spec.gap, for the balun pads) is smaller;
    # its effect is a small series capacitance that the balun network absorbs.
    g = d
    radius = d / (2 * math.pi)                    # equal-surface-area wire-grid rule

    st = mom.Structure()
    kmax = int(math.floor(L * tan / d))
    ks = list(range(-kmax, kmax + 1))

    def pt(sign, x, k):
        return (sign * (g / 2 + x), k * d, 0.0)

    def inside(x, k):
        return abs(k) * d <= x * tan + 1e-9

    cut_nodes = {ci: [] for ci in range(len(cuts))}
    for sign in (+1, -1):
        for k in ks:                              # axial wires, staircased to the flare edge
            xs = [x for x in stops if inside(x, k)]
            if len(xs) < 2:
                continue
            for a, b in zip(xs, xs[1:]):
                st.add(mom.Wire(pt(sign, a, k), pt(sign, b, k), 1, radius))
            for ci, c in enumerate(cuts):
                if c in xs and c != xs[0] and c != xs[-1]:
                    cut_nodes[ci].append(st._node(pt(sign, c, k)))
        for t in ties:                            # transverse ties: panel centres and the outer edge
            for k in ks[:-1]:
                if inside(t, k) and inside(t, k + 1):
                    st.add(mom.Wire(pt(sign, t, k), pt(sign, t, k + 1), 1, radius))

    st.add(mom.Wire((-g / 2, 0, 0), (0, 0, 0), 1, radius))     # feed gap, split so the centre node
    st.add(mom.Wire((0, 0, 0), (+g / 2, 0, 0), 1, radius))     # carries a single (delta-gap) basis

    basis = st.basis()
    centre = st._node((0, 0, 0))
    feed = [b for b, (_, _, node) in enumerate(basis) if node == centre]
    if len(feed) != 1:
        raise RuntimeError(f'feed node has {len(feed)} basis functions')

    by_node = {}
    for b, (_, _, node) in enumerate(basis):
        by_node.setdefault(node, []).append(b)

    n_cross = {ci: len(nodes) // 2 for ci, nodes in cut_nodes.items()}   # per arm
    loads = {}
    if loads_on:
        rc = cut_r if cut_r is not None else cut_resistors(spec)
        for ci, nodes in cut_nodes.items():
            r_each = rc[ci] * max(n_cross[ci], 1)  # n parallel resistors reproduce the cut value
            for nd in nodes:
                for b in by_node[nd]:
                    loads[b] = loads.get(b, 0.0) + r_each
    info = {'radius': radius, 'cell': d, 'n_cross': n_cross, 'cuts_m': cuts, 'L': L}
    return st, feed[0], loads, info


def analyse(spec: PodSpec, freqs_mhz, quad=3, loads_on=True, cut_r=None):
    """Input impedance on soil, efficiency, S11 and the broadside radiated response."""
    st, feed, loads, _ = build(spec, loads_on=loads_on, cut_r=cut_r)
    basis = st.basis()
    z, eff, rad = [], [], []
    for f in freqs_mhz:
        fs = f * 1e6 * spec.scale                                   # free-space equivalent
        Z = mom.impedance_matrix(st, fs, basis, quad=quad)
        for b, r in loads.items():
            Z[b, b] += r
        V = np.zeros(len(basis), dtype=complex)
        V[feed] = 1.0
        I = np.linalg.solve(Z, V)
        zin = 1.0 / I[feed] / spec.scale                             # eta scaling into the half space
        p_in = 0.5 * (I[feed].conjugate()).real
        p_loss = 0.5 * sum(r * abs(I[b]) ** 2 for b, r in loads.items())
        z.append(zin)
        eff.append(max(0.0, 1.0 - p_loss / p_in) if p_in > 0 else 0.0)
        # broadside radiated field ~ j w * dipole moment, normalised to the drive current
        mom_x = mom.moment(st, basis, I)[0] / I[feed]
        rad.append(1j * 2 * math.pi * fs * mom_x)
    z = np.array(z)
    s11 = (z - spec.z_feed) / (z + spec.z_feed)
    return z, np.array(eff), s11, np.array(rad)


def ring_db(spec: PodSpec, freqs_mhz, s11, settle_ns=4.0, nfft=8192):
    """Late-time ringing of the feed-point reflection, dB below the main peak.

    The windowed S11 is placed on a DC-anchored grid (so the time axis is real, not relative) and
    transformed to an impulse response. Anything still ringing `settle_ns` after the main peak is
    what smears the direct wave across the first metre of the record - the thing resistive loading
    exists to kill. A two-way trip along one arm is about 2 ns in eps_eff = 5 soil, so 4 ns is
    comfortably "late".
    """
    return late_time_db(freqs_mhz, s11, settle_ns, nfft)


def late_time_db(freqs_mhz, spectrum, settle_ns=4.0, nfft=8192):
    """dB of the worst late-time sample of a band-limited spectrum's impulse response,
    relative to its main peak."""
    freqs_mhz = np.asarray(freqs_mhz, dtype=float)
    s11 = np.asarray(spectrum)
    if len(freqs_mhz) < 4:
        return float('nan')
    df = freqs_mhz[1] - freqs_mhz[0]
    grid = np.arange(nfft // 2 + 1) * df
    w = np.hanning(len(freqs_mhz))
    sw = s11 * w
    spec_c = (np.interp(grid, freqs_mhz, sw.real, left=0.0, right=0.0)
              + 1j * np.interp(grid, freqs_mhz, sw.imag, left=0.0, right=0.0))
    h = np.fft.irfft(spec_c, n=nfft)
    dt = 1.0 / (nfft * df * 1e6) * 1e9                               # ns per sample
    mag = np.abs(h)
    pk = int(np.argmax(mag))
    if mag[pk] == 0:
        return float('nan')
    mag = np.roll(mag, -pk)                    # the response is circular; put the main peak at t = 0
    tail = mag[max(1, int(settle_ns / dt)): nfft // 2]
    if not len(tail):
        return float('nan')
    return 20 * math.log10(max(tail.max(), 1e-12) / mag[0])


def best_match(z, freqs_mhz, z0s=range(50, 301, 10), ls=np.arange(0, 41, 2.0), cs=np.arange(0, 8.1, 0.5)):
    """Best series-L / shunt-C / balun-ratio network for the feed board.

    Topology (antenna outward): Z1 = Zant + jwL, then a shunt C, then the balun to the 50 ohm coax.
    L is a chip inductor or a printed stub on the feed board, C a chip capacitor; the balun ratio is
    set by the transformer turns. Returns (z0, L_nH, C_pF, matched_fraction, worst_dB).
    """
    w = 2 * np.pi * np.asarray(freqs_mhz) * 1e6
    z1 = z[None, :] + 1j * w[None, :] * (np.asarray(ls)[:, None] * 1e-9)          # (L, f)
    y2 = 1.0 / z1[:, None, :] + 1j * w[None, None, :] * (np.asarray(cs)[None, :, None] * 1e-12)
    zin = 1.0 / y2                                                                # (L, C, f)
    best = None
    for z0 in z0s:
        db = 20 * np.log10(np.abs((zin - z0) / (zin + z0)) + 1e-12)
        frac = (db < -10).mean(axis=2)
        worst = db.max(axis=2)
        key = frac - 1e-4 * worst
        i, j = np.unravel_index(int(np.argmax(key)), key.shape)
        cand = (float(frac[i, j]), -float(worst[i, j]), float(z0), float(ls[i]), float(cs[j]))
        if best is None or cand > best:
            best = cand
    frac, nworst, z0, l, c = best
    return z0, l, c, frac, -nworst


def best_z0(z, choices=range(50, 321, 5)):
    """Feed impedance giving the widest -10 dB band (i.e. what the balun should transform to)."""
    best = None
    for z0 in choices:
        db = 20 * np.log10(np.abs((z - z0) / (z + z0)) + 1e-12)
        key = (float((db < -10).mean()), -float(db.max()))
        if best is None or key > best[0]:
            best = (key, float(z0), db)
    return best[1], best[0][0], -best[0][1]


def metrics(spec: PodSpec, n=41, quad=3):
    f = spec.band(n)
    z, eff, s11, rad = analyse(spec, f, quad=quad)
    db = 20 * np.log10(np.abs(s11) + 1e-12)
    z0_opt, frac_opt, worst_opt = best_z0(z)
    z0, l, c, frac, worst = best_match(z, f)
    return {
        'f': f, 'z': z, 'eff': eff, 's11': s11, 's11_db': db, 'rad': rad,
        'ring_rad': late_time_db(f, rad),
        'z0_opt': z0_opt, 'match_opt': frac_opt, 's11_worst_opt': worst_opt,
        'z0': z0, 'l_nh': l, 'c_pf': c, 'match_net': frac, 'worst_net': worst,
        'eff_mid': float(np.interp(math.sqrt(spec.f_lo * spec.f_hi), f, eff)),
        'eff_mean': float(eff.mean()),
        'match_frac': float((db < -10).mean()),
        's11_worst': float(db.max()),
        'ring': ring_db(spec, f, s11),
        'r_mean': float(z.real.mean()), 'x_mean': float(z.imag.mean()),
    }


# ------------------------------------------------------------------------------------ outputs
def _svg(path, series, xlabel, ylabel, title, xlim=None, ylim=None, size=(760, 440)):
    """Minimal line plot writer (no plotting dependency in the build path)."""
    w, h = size
    ml, mr, mt, mb = 70, 150, 40, 55
    xs = np.concatenate([s['x'] for s in series])
    ys = np.concatenate([s['y'] for s in series])
    x0, x1 = xlim or (xs.min(), xs.max())
    y0, y1 = ylim or (ys.min(), ys.max())
    if y1 - y0 < 1e-9:
        y1 = y0 + 1
    px = lambda v: ml + (v - x0) / (x1 - x0) * (w - ml - mr)
    py = lambda v: h - mb - (v - y0) / (y1 - y0) * (h - mt - mb)
    colors = ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e', '#17becf', '#8c564b']
    def tick(lo, hi, v):                              # as many decimals as the span needs, no more
        step = abs(hi - lo) / 5
        dp = 0 if step >= 5 else (1 if step >= 0.5 else 2)
        return f'{v:.{dp}f}'

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" font-family="sans-serif">',
         f'<defs><clipPath id="plot"><rect x="{ml}" y="{mt}" width="{w-ml-mr}" '
         f'height="{h-mt-mb}"/></clipPath></defs>',
         f'<rect width="{w}" height="{h}" fill="white"/>',
         f'<text x="{w/2:.0f}" y="22" text-anchor="middle" font-size="15">{title}</text>']
    for i in range(6):
        v = y0 + (y1 - y0) * i / 5
        o.append(f'<line x1="{ml}" y1="{py(v):.1f}" x2="{w-mr}" y2="{py(v):.1f}" stroke="#eee"/>')
        o.append(f'<text x="{ml-8}" y="{py(v)+4:.1f}" text-anchor="end" '
                 f'font-size="11">{tick(y0, y1, v)}</text>')
    for i in range(6):
        v = x0 + (x1 - x0) * i / 5
        o.append(f'<line x1="{px(v):.1f}" y1="{mt}" x2="{px(v):.1f}" y2="{h-mb}" stroke="#eee"/>')
        o.append(f'<text x="{px(v):.1f}" y="{h-mb+18}" text-anchor="middle" '
                 f'font-size="11">{tick(x0, x1, v)}</text>')
    o.append(f'<rect x="{ml}" y="{mt}" width="{w-ml-mr}" height="{h-mt-mb}" fill="none" stroke="#333"/>')
    for i, s in enumerate(series):
        c = colors[i % len(colors)]
        pts = ' '.join(f'{px(a):.1f},{py(b):.1f}' for a, b in zip(s['x'], s['y']))
        dash = ' stroke-dasharray="6 3"' if s.get('dash') else ''
        o.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="2"{dash} '
                 f'clip-path="url(#plot)"/>')
        o.append(f'<text x="{w-mr+10}" y="{mt+16+i*18}" font-size="12" fill="{c}">{s["label"]}</text>')
    o.append(f'<text x="{(w-mr+ml)/2:.0f}" y="{h-14}" text-anchor="middle" '
             f'font-size="12">{xlabel}</text>')
    o.append(f'<text x="16" y="{h/2:.0f}" text-anchor="middle" font-size="12" '
             f'transform="rotate(-90 16 {h/2:.0f})">{ylabel}</text>')
    o.append('</svg>')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w').write('\n'.join(o))
    return path


def as_built(spec: PodSpec):
    """Per-cut resistance actually delivered by the E24 chips on the board."""
    return [r['r_e24'] / r['n_res'] for r in geometry_table(spec)]


def geometry_table(spec: PodSpec):
    """Per-cut geometry as built: distance from the apex, arm width there, the resistance the cut
    must present, and the chip resistors that make it up."""
    half = math.radians(spec.flare) / 2
    rows = []
    for c, r in zip(spec.cut_frac, cut_resistors(spec)):
        z = c * spec.arm_len
        w = 2 * z * math.tan(half)
        n = max(2, int(round(w / spec.res_pitch)))
        rows.append({'frac': c, 'z_mm': z, 'width_mm': w, 'r_cut': r, 'n_res': n,
                     'r_each': r * n, 'r_e24': e24(r * n), 'pitch_mm': w / n})
    return rows


def e24(value, series=(10, 11, 12, 13, 15, 16, 18, 20, 22, 24, 27, 30, 33, 36, 39, 43,
                       47, 51, 56, 62, 68, 75, 82, 91)):
    if value <= 0:
        return 0.0
    dec = math.floor(math.log10(value))
    best, err = None, 1e9
    for d in (dec - 1, dec):
        for s in series:
            v = s * 10 ** (d - 1)
            if abs(v - value) / value < err:
                best, err = v, abs(v - value) / value
    return best


def nec_deck(spec: PodSpec, path, f_mhz=None):
    """NEC-2 deck for cross-checking in xnec2c / 4nec2 (free-space, i.e. the scaled frequency)."""
    st, feed, loads, radius = build(spec)
    basis = st.basis()
    lines = [f'CM GPR-1 pod {spec.name} bow-tie pair, wire grid, Wu-King ladder loading',
             f'CM arm {spec.arm_len} mm, flare {spec.flare} deg, gap {spec.gap} mm, '
             f'R_end {spec.r_end} ohm, eps_soil {spec.eps_soil}',
             'CM free-space model: multiply real frequencies by sqrt((1+eps)/2) = '
             f'{spec.scale:.3f}, divide impedance by the same',
             'CE']
    for s, (i, j, r) in enumerate(st.segments, start=1):
        a, b = st.nodes[i], st.nodes[j]
        lines.append(f'GW {s} 1 {a[0]:.5f} {a[1]:.5f} {a[2]:.5f} {b[0]:.5f} {b[1]:.5f} {b[2]:.5f} {r:.5f}')
    lines.append('GE 0')
    for b, r in sorted(loads.items()):
        seg = basis[b][1] + 1                      # NEC loads a segment; use the outward one
        lines.append(f'LD 4 {seg} 1 1 {r:.1f} 0.0')
    lines.append(f'EX 0 {basis[feed][1] + 1} 1 0 1.0 0.0')
    f = f_mhz or math.sqrt(spec.f_lo * spec.f_hi)
    lo, hi = spec.f_lo * spec.scale, spec.f_hi * spec.scale
    lines += [f'FR 0 21 0 0 {lo:.3f} {(hi - lo) / 20:.3f}', 'RP 0 19 37 1000 0 0 10 10', 'EN']
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w').write('\n'.join(lines) + '\n')
    return path


# ------------------------------------------------------------------------------------- CLI
def cmd_explore(args):
    print('arm/flare study (efficiency at band centre, ringing, match fraction)\n')
    print(f'{"arm mm":>7} {"flare":>6} {"Rin":>7} {"Xin":>7} {"Z0 opt":>7} {"eff%":>6} '
          f'{"ring dB":>8} {"match%":>7} {"worst":>7}')
    rows = []
    for arm in (110, 122, 134, 146, 160):
        for flare in (60, 90, 120):
            spec = PodSpec(arm_len=arm, flare=flare)
            m = metrics(spec, n=41)
            rows.append((arm, flare, m))
            print(f'{arm:7.0f} {flare:6.0f} {m["r_mean"]:7.1f} {m["x_mean"]:7.1f} {m["z0_opt"]:7.0f} '
                  f'{100*m["eff_mid"]:6.1f} {m["ring"]:8.1f} {100*m["match_opt"]:7.0f} '
                  f'{m["s11_worst_opt"]:7.1f}')
    print('\nPick for band coverage first (match% at the optimum Z0), then ringing; efficiency is a '
          '\nconsolation prize in a loaded GPR antenna - depth comes from averaging, not from gain.')


def cmd_sweep(args):
    base = PodSpec()
    rows = []
    print('loading sweep: ringing is the design driver, efficiency is what it costs\n')
    print(f'{"R_end":>7} {"eff%":>6} {"ringS11":>8} {"ringRad":>8} {"Z0":>5} {"L nH":>6} '
          f'{"C pF":>6} {"match%":>7} {"worst":>7} {"Rin":>7}')
    for r_end in (0, 150, 250, 400, 550, 700, 900, 1200, 1600, 2200):
        s = PodSpec(**{**{k: v for k, v in asdict(base).items()}, 'r_end': float(r_end)})
        f = s.band(41)
        z, eff, s11, rad = analyse(s, f, quad=3, loads_on=bool(r_end))
        z0, l, c, frac, worst = best_match(z, f)
        m = {'r_end': r_end, 'eff_mid': float(np.interp(math.sqrt(s.f_lo * s.f_hi), f, eff)) if r_end else 1.0,
             'eff_mean': float(eff.mean()) if r_end else 1.0,
             'ring': ring_db(s, f, s11), 'ring_rad': late_time_db(f, rad),
             'z0': z0, 'l_nh': l, 'c_pf': c, 'match': frac,
             'worst': worst, 'r_mean': float(z.real.mean()), 'x_mean': float(z.imag.mean())}
        rows.append((r_end, m))
        print(f'{r_end:7.0f} {100*m["eff_mid"]:6.1f} {m["ring"]:8.1f} {m["ring_rad"]:8.1f} '
              f'{z0:5.0f} {l:6.1f} {c:6.1f} {100*frac:7.0f} {worst:7.1f} {m["r_mean"]:7.1f}')
    path = os.path.join(OUT, 'loading_sweep.csv')
    os.makedirs(OUT, exist_ok=True)
    with open(path, 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['r_end_ohm', 'eff_mid', 'eff_mean', 'ring_db', 'ring_rad_db', 'z0_ohm', 'l_nh', 'c_pf',
                    'match_frac', 'worst_s11_db', 'r_mean', 'x_mean'])
        for r_end, m in rows:
            w.writerow([r_end, f'{m["eff_mid"]:.4f}', f'{m["eff_mean"]:.4f}', f'{m["ring"]:.2f}',
                        f'{m["ring_rad"]:.2f}',
                        f'{m["z0"]:.0f}', f'{m["l_nh"]:.1f}', f'{m["c_pf"]:.1f}',
                        f'{m["match"]:.3f}', f'{m["worst"]:.1f}',
                        f'{m["r_mean"]:.1f}', f'{m["x_mean"]:.1f}'])
    _svg(os.path.join(OUT, 'loading_tradeoff.svg'),
         [{'x': [r for r, _ in rows], 'y': [100 * m['eff_mid'] for _, m in rows], 'label': 'efficiency %'},
          {'x': [r for r, _ in rows], 'y': [-m['ring'] for _, m in rows], 'label': 'S11 ring suppr. dB'},
          {'x': [r for r, _ in rows], 'y': [-m['ring_rad'] for _, m in rows], 'label': 'radiated ring suppr. dB'},
          {'x': [r for r, _ in rows], 'y': [100 * m['match'] for _, m in rows],
           'label': 'band matched %', 'dash': True}],
         'total loading resistance per arm (ohm)', 'percent / dB',
         'GPR pod: resistive loading trade-off')
    print(f'\nwrote {path} and loading_tradeoff.svg')


def impulse(freqs_mhz, spectrum, nfft=8192):
    """Impulse response of a band-limited spectrum -> (t_ns, amplitude normalised to the peak)."""
    freqs_mhz = np.asarray(freqs_mhz, dtype=float)
    df = freqs_mhz[1] - freqs_mhz[0]
    grid = np.arange(nfft // 2 + 1) * df
    w = np.hanning(len(freqs_mhz))
    sw = np.asarray(spectrum) * w
    sp = (np.interp(grid, freqs_mhz, sw.real, left=0.0, right=0.0)
          + 1j * np.interp(grid, freqs_mhz, sw.imag, left=0.0, right=0.0))
    h = np.fft.irfft(sp, n=nfft)
    mag = np.abs(h)
    h = np.roll(mag, -int(np.argmax(mag)))
    dt = 1.0 / (nfft * df * 1e6) * 1e9
    n = min(int(20.0 / dt), nfft // 2)
    return np.arange(n) * dt, 20 * np.log10(h[:n] / h[0] + 1e-12)


def resistor_power(spec: PodSpec, p_in_mw=100.0, f_mhz=None):
    """Worst-case dissipation in one chip resistor at a given drive power (mW)."""
    f = f_mhz or math.sqrt(spec.f_lo * spec.f_hi)
    st, feed, loads, info = build(spec)
    basis = st.basis()
    Z = mom.impedance_matrix(st, f * 1e6 * spec.scale, basis, quad=4)
    for b, r in loads.items():
        Z[b, b] += r
    V = np.zeros(len(basis), dtype=complex)
    V[feed] = 1.0
    I = np.linalg.solve(Z, V)
    p_in = 0.5 * I[feed].conjugate().real                 # watts for a 1 V delta-gap drive
    k2 = (p_in_mw * 1e-3) / p_in
    # each model wire load stands for one chip; scale by the ratio of model wires to real chips
    worst = max(0.5 * r * abs(I[b]) ** 2 * k2 for b, r in loads.items())
    return worst * 1e3


def cmd_report(args):
    spec = PodSpec()
    os.makedirs(OUT, exist_ok=True)
    m = metrics(spec, n=41, quad=4)
    f, z = m['f'], m['z']
    w = 2 * np.pi * f * 1e6
    z_net = z + 1j * w * spec.feed_l_nh * 1e-9
    s11_net = 20 * np.log10(np.abs((z_net - spec.z_feed) / (z_net + spec.z_feed)) + 1e-12)
    rows = geometry_table(spec)

    _svg(os.path.join(OUT, 'pod_impedance.svg'),
         [{'x': f, 'y': z.real, 'label': 'R (ohm)'},
          {'x': f, 'y': z.imag, 'label': 'X (ohm)', 'dash': True}],
         'frequency on soil (MHz)', 'ohm',
         f'{spec.name} feed impedance on soil (eps_r = {spec.eps_soil:g})')
    _svg(os.path.join(OUT, 'pod_s11.svg'),
         [{'x': f, 'y': m['s11_db'], 'label': f'bare, re {spec.z_feed:g} ohm'},
          {'x': f, 'y': s11_net, 'label': f'+ {spec.feed_l_nh:g} nH series'},
          {'x': f, 'y': np.full_like(f, -10.0), 'label': '-10 dB', 'dash': True}],
         'frequency on soil (MHz)', 'dB', f'{spec.name} return loss at the balanced feed')
    _svg(os.path.join(OUT, 'pod_efficiency.svg'),
         [{'x': f, 'y': 100 * m['eff'], 'label': 'radiation efficiency %'}],
         'frequency on soil (MHz)', '%',
         f'{spec.name} efficiency (the rest is heat in the ladder resistors)')
    t_r, h_r = impulse(f, m['rad'])
    t_s, h_s = impulse(f, m['s11'])
    _svg(os.path.join(OUT, 'pod_impulse.svg'),
         [{'x': t_r, 'y': h_r, 'label': 'radiated'},
          {'x': t_s, 'y': h_s, 'label': 'feed reflection', 'dash': True}],
         'time after the main peak (ns)', 'dB below peak',
         f'{spec.name} late-time response (ringing is what buries shallow targets)',
         ylim=(-70, 2))

    # the chips are E24 values, not the ideal ones: check the board as it will actually be built
    ab = as_built(spec)
    f_ab = spec.band(41)
    z_ab, eff_ab, s11_ab, rad_ab = analyse(spec, f_ab, quad=3, cut_r=ab)
    z_ab_net = z_ab + 1j * 2 * np.pi * f_ab * 1e6 * spec.feed_l_nh * 1e-9
    db_ab = 20 * np.log10(np.abs((z_ab_net - spec.z_feed) / (z_ab_net + spec.z_feed)) + 1e-12)
    p_max = resistor_power(spec, p_in_mw=100.0)
    with open(os.path.join(OUT, 'element_geometry.csv'), 'w', newline='') as fh:
        wtr = csv.writer(fh)
        wtr.writerow(['cut', 'z_from_apex_mm', 'arm_width_mm', 'r_cut_ohm', 'n_resistors',
                      'r_each_ideal_ohm', 'r_each_e24_ohm', 'pitch_mm'])
        for i, r in enumerate(rows, 1):
            wtr.writerow([i, f'{r["z_mm"]:.1f}', f'{r["width_mm"]:.1f}', f'{r["r_cut"]:.1f}',
                          r['n_res'], f'{r["r_each"]:.0f}', f'{r["r_e24"]:.0f}', f'{r["pitch_mm"]:.1f}'])
    with open(os.path.join(OUT, 'pod_band.csv'), 'w', newline='') as fh:
        wtr = csv.writer(fh)
        wtr.writerow(['f_mhz', 'r_ohm', 'x_ohm', 's11_db_bare', 's11_db_matched', 'efficiency'])
        for i in range(len(f)):
            wtr.writerow([f'{f[i]:.1f}', f'{z[i].real:.1f}', f'{z[i].imag:.1f}',
                          f'{m["s11_db"][i]:.2f}', f'{s11_net[i]:.2f}', f'{m["eff"][i]:.4f}'])
    nec = nec_deck(spec, os.path.join(OUT, f'pod_{spec.name}.nec'))

    summary = {'spec': asdict(spec),
               'derived': {'cell_mm': spec.cell, 'eps_eff': spec.eps_eff, 'scale': spec.scale,
                           'width_mm': 2 * spec.arm_len * math.tan(math.radians(spec.flare) / 2),
                           'tip_to_tip_mm': 2 * spec.arm_len + spec.gap,
                           'cut_idx_model': list(spec.cut_idx)},
               'performance': {'r_mean': m['r_mean'], 'x_mean': m['x_mean'],
                               'eff_mid': m['eff_mid'], 'eff_mean': m['eff_mean'],
                               'ring_s11_db': m['ring'], 'ring_rad_db': m['ring_rad'],
                               's11_worst_matched_db': float(s11_net.max()),
                               'matched_fraction': float((s11_net < -10).mean()),
                               'resistor_p_max_mw_at_100mw': p_max},
               'as_built': {'r_per_arm': sum(ab), 'r_cuts': ab,
                            's11_worst_db': float(db_ab.max()),
                            'matched_fraction': float((db_ab < -10).mean()),
                            'ring_rad_db': late_time_db(f_ab, rad_ab),
                            'eff_mid': float(np.interp(548, f_ab, eff_ab))},
               'cuts': rows}
    json.dump(summary, open(os.path.join(OUT, 'pod_summary.json'), 'w'), indent=2, default=float)

    width = 2 * spec.arm_len * math.tan(math.radians(spec.flare) / 2)
    print(f'pod {spec.name}  {spec.f_lo:.0f}-{spec.f_hi:.0f} MHz on eps_r {spec.eps_soil:g} soil')
    print(f'  element: arm {spec.arm_len:.0f} mm, flare {spec.flare:.0f} deg -> '
          f'{2*spec.arm_len + spec.gap:.0f} x {width:.0f} mm, feed gap {spec.gap:.0f} mm')
    print(f'  feed:    {spec.z_feed:.0f} ohm balanced (TCM2-43X+ 1:2) + '
          f'2 x {spec.feed_l_nh/2:.1f} nH series')
    print(f'  Z on soil {m["r_mean"]:.0f} {m["x_mean"]:+.0f}j ohm | matched better than '
          f'{s11_net.max():.1f} dB across {100*(s11_net < -10).mean():.0f} % of the band')
    print(f'  efficiency {100*m["eff_mid"]:.0f} % mid-band ({100*m["eff_mean"]:.0f} % mean) | '
          f'late-time: radiated {m["ring_rad"]:.0f} dB, feed {m["ring"]:.0f} dB')
    print(f'  worst chip resistor dissipates {p_max:.1f} mW at 100 mW drive (0805 rated 125 mW)')
    print(f'  as built with E24 chips ({sum(ab):.0f} ohm per arm vs {spec.r_end:g} ideal): '
          f'worst S11 {db_ab.max():.1f} dB, matched {100*(db_ab < -10).mean():.0f} %, '
          f'radiated ringing {late_time_db(f_ab, rad_ab):.0f} dB, '
          f'efficiency {100*np.interp(548, f_ab, eff_ab):.0f} %')
    print(f'\n{"cut":>4} {"z mm":>7} {"width mm":>9} {"R cut":>7} {"n":>3} {"each":>8} {"E24":>7} '
          f'{"pitch mm":>9}')
    for i, r in enumerate(rows, 1):
        print(f'{i:4d} {r["z_mm"]:7.1f} {r["width_mm"]:9.1f} {r["r_cut"]:7.1f} {r["n_res"]:3d} '
              f'{r["r_each"]:8.0f} {r["r_e24"]:7.0f} {r["pitch_mm"]:9.1f}')
    total = sum(r['r_cut'] for r in rows)
    print(f'{"":>4} {"":>7} {"":>9} {total:7.1f} {sum(r["n_res"] for r in rows):3d} chips per arm')
    print(f'\nwrote {os.path.normpath(OUT)}/: pod_impedance.svg pod_s11.svg pod_efficiency.svg '
          f'pod_impulse.svg\n       element_geometry.csv pod_band.csv pod_summary.json '
          f'{os.path.basename(nec)}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('explore').set_defaults(fn=cmd_explore)
    sub.add_parser('sweep').set_defaults(fn=cmd_sweep)
    sub.add_parser('report').set_defaults(fn=cmd_report)
    a = ap.parse_args()
    a.fn(a)


if __name__ == '__main__':
    main()
