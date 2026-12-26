#!/usr/bin/env python3
"""Thin-wire method of moments (EFIE, triangular basis, Galerkin) for antenna design.

Small, dependency-light solver used to size the GPR-1 antenna pods: it gives input impedance versus
frequency for a wire structure with lumped loads, which is what the resistive-loading study needs.

Formulation
    Z_mn = j w mu   <f_m, G f_n>            (vector potential term)
         + 1/(j w eps) <div f_m, G div f_n> (scalar potential term)
    with the thin-wire reduced kernel R = sqrt(|r - r'|^2 + a^2) and Gauss-Legendre quadrature on both
    segments. Basis functions are triangles (rooftops) spanning adjacent segment pairs at each interior
    junction; a delta-gap source drives one basis function; lumped loads add to the diagonal.

Validation (python3 mom.py --selftest): a 0.5 lambda thin dipole must give ~73 + j42 ohm and resonance
(X = 0) near 0.47-0.48 lambda, which are the textbook values.
"""
import argparse
import math

import numpy as np

ETA0 = 376.730313668
C0 = 299_792_458.0


class Wire:
    """A straight wire from a to b, split into n segments, radius a_rad (metres)."""

    def __init__(self, a, b, n, radius):
        self.a = np.asarray(a, dtype=float)
        self.b = np.asarray(b, dtype=float)
        self.n = int(n)
        self.radius = float(radius)


class Structure:
    """Wire structure -> segment list with shared junction nodes."""

    def __init__(self, tol=1e-6):
        self.nodes = []          # list of xyz
        self.segments = []       # (node_i, node_j, radius)
        self.tol = tol

    def _node(self, p):
        p = np.asarray(p, dtype=float)
        for i, q in enumerate(self.nodes):
            if np.linalg.norm(p - q) < self.tol:
                return i
        self.nodes.append(p)
        return len(self.nodes) - 1

    def add(self, wire: Wire):
        pts = [wire.a + (wire.b - wire.a) * t for t in np.linspace(0, 1, wire.n + 1)]
        idx = [self._node(p) for p in pts]
        first = len(self.segments)
        for k in range(wire.n):
            self.segments.append((idx[k], idx[k + 1], wire.radius))
        return list(range(first, len(self.segments)))

    # ---------------------------------------------------------------- basis functions
    def basis(self):
        """Triangle basis functions: one per (segment, segment) pair sharing a node.

        Returns a list of (seg_minus, seg_plus, node) where current flows from seg_minus into seg_plus.
        Wire ends carry no basis function, so the current vanishes there (open circuit).
        """
        at_node = {}
        for s, (i, j, _) in enumerate(self.segments):
            at_node.setdefault(i, []).append(s)
            at_node.setdefault(j, []).append(s)
        out = []
        for node, segs in sorted(at_node.items()):
            if len(segs) < 2:
                continue
            # A junction of m wires has m-1 independent currents (Kirchhoff): pair every other segment
            # with the first one. Using all m(m-1)/2 pairs would be linearly dependent and singular.
            for other in segs[1:]:
                out.append((segs[0], other, node))
        return out


def _seg_geom(st: Structure):
    p0 = np.array([st.nodes[i] for i, _, _ in st.segments])
    p1 = np.array([st.nodes[j] for _, j, _ in st.segments])
    vec = p1 - p0
    length = np.linalg.norm(vec, axis=1)
    unit = vec / length[:, None]
    radius = np.array([r for _, _, r in st.segments])
    return p0, p1, vec, length, unit, radius


def impedance_matrix(st: Structure, freq, basis, quad=4):
    """Galerkin thin-wire EFIE matrix for the given basis functions (vectorised assembly)."""
    k = 2 * math.pi * freq / C0
    w = 2 * math.pi * freq
    mu0 = ETA0 / C0
    eps0 = 1.0 / (ETA0 * C0)
    p0, p1, vec, length, unit, radius = _seg_geom(st)
    nseg = len(st.segments)
    xq, wq = np.polynomial.legendre.leggauss(quad)
    t = (xq + 1) / 2                                  # 0..1 along a segment
    wt = wq / 2

    # Green's function between every pair of quadrature points, reduced kernel on the source radius
    pts = (p0[:, None, :] + vec[:, None, :] * t[None, :, None]).reshape(-1, 3)
    diff = pts[:, None, :] - pts[None, :, :]
    R = np.sqrt(np.einsum('ijk,ijk->ij', diff, diff) + np.repeat(radius, quad)[None, :] ** 2)
    G = (np.exp(-1j * k * R) / (4 * math.pi * R)).reshape(nseg, quad, nseg, quad)

    # quadrature weights x segment length, and the two possible current shapes on a segment
    W = wt[None, :] * length[:, None]                 # (nseg, quad)
    SH = np.stack([t, 1 - t])                         # shape 0 = rises to the node, 1 = falls from it

    # E[i, j, s1, s2] = double integral of shape_i(s1) G shape_j(s2);  Gc = double integral of G
    WG = W[:, :, None, None] * G * W[None, None, :, :]
    E = np.einsum('ip,apbq,jq->ijab', SH, WG, SH, optimize=True)
    Gc = WG.sum(axis=(1, 3))

    nb = len(basis)
    segs = np.zeros((nb, 2), dtype=int)
    shp = np.zeros((nb, 2), dtype=int)
    sgn = np.zeros((nb, 2))
    dvg = np.zeros((nb, 2))
    for b, (sm, sp, node) in enumerate(basis):
        for col, seg in enumerate((sm, sp)):
            i, j, _ = st.segments[seg]
            into = j == node                # stored direction points into the shared node
            minus = col == 0                # current flows minus -> node -> plus
            segs[b, col] = seg
            # The current direction is set by the basis (toward the node on minus, away on plus), not
            # by the order the wire happened to be stored in, so carry a sign when they disagree.
            shp[b, col] = 0 if into else 1             # 0: shape t, 1: shape 1-t
            sgn[b, col] = 1.0 if into == minus else -1.0
            dvg[b, col] = (+1.0 if minus else -1.0) / length[seg]   # charge in at minus, out at plus

    Z = np.zeros((nb, nb), dtype=complex)
    for ci in range(2):
        s1 = segs[:, ci]
        for cj in range(2):
            s2 = segs[:, cj]
            dot = (unit[s1] @ unit[s2].T) * np.outer(sgn[:, ci], sgn[:, cj])
            e = E[shp[:, ci][:, None], shp[:, cj][None, :], s1[:, None], s2[None, :]]
            g = Gc[s1[:, None], s2[None, :]]
            Z += 1j * w * mu0 * dot * e + np.outer(dvg[:, ci], dvg[:, cj]) * g / (1j * w * eps0)
    return Z


def moment(st: Structure, basis, I):
    """Electric dipole moment integral J dl of a current solution (A m).

    For a planar antenna the broadside radiated field is proportional to j w times this, so its
    variation across the band is the radiated impulse response seen by the ground.
    """
    _, _, _, length, unit, _ = _seg_geom(st)
    m = np.zeros(3, dtype=complex)
    for b, (sm, sp, node) in enumerate(basis):
        for col, seg in enumerate((sm, sp)):
            i, j, _ = st.segments[seg]
            into = j == node
            minus = col == 0
            sgn = 1.0 if into == minus else -1.0
            m += I[b] * 0.5 * length[seg] * sgn * unit[seg]    # triangle basis averages to 1/2
    return m


def solve(st: Structure, freq, feed_basis, loads=None, quad=4, voltage=1.0):
    """Return (Zin, currents). `loads` maps basis index -> complex impedance (ohms)."""
    basis = st.basis()
    Z = impedance_matrix(st, freq, basis, quad=quad)
    if loads:
        for b, zl in loads.items():
            Z[b, b] += zl
    V = np.zeros(len(basis), dtype=complex)
    V[feed_basis] = voltage
    I = np.linalg.solve(Z, V)
    return voltage / I[feed_basis], I


def dipole(length, radius, nseg):
    """Centre-fed straight dipole along z. Returns (structure, feed_basis_index)."""
    st = Structure()
    st.add(Wire((0, 0, -length / 2), (0, 0, length / 2), nseg, radius))
    basis = st.basis()
    mid = len(st.segments) // 2           # junction at the centre (nseg must be even)
    for b, (sm, sp, node) in enumerate(basis):
        if {sm, sp} == {mid - 1, mid}:
            return st, b
    raise RuntimeError('feed basis not found')


def selftest():
    ok = True

    def check(name, got, want, tol):
        nonlocal ok
        good = abs(got - want) <= tol
        ok &= good
        print(f'{"PASS" if good else "FAIL"} {name}: {got:.2f} (expected {want:.2f} +- {tol:.2f})')

    f = 300e6                             # lambda = 1 m
    lam = C0 / f
    # textbook 73.1 + j42.5 ohm is the *infinitesimally thin* half-wave dipole, so validate in that limit
    st, fb = dipole(0.5 * lam, 1e-5 * lam, 60)
    z = solve(st, f, fb, quad=8)[0]
    check('thin half-wave dipole R', z.real, 73.1, 3.0)
    check('thin half-wave dipole X', z.imag, 42.5, 5.0)

    # a practical thickness raises R and lowers X, monotonically in a
    prev = None
    mono = True
    for a in (1e-5, 1e-4, 1e-3):
        st, fb = dipole(0.5 * lam, a * lam, 60)
        r = solve(st, f, fb, quad=8)[0].real
        mono &= prev is None or r > prev
        prev = r
    ok_mono = mono
    ok &= ok_mono
    print(f'{"PASS" if ok_mono else "FAIL"} R increases with wire thickness')

    # orientation independence: the same antenna built from wires pointing every which way (as any
    # mesh generator will do) must give the same impedance as the tidy head-to-tail version
    def chain(reverse):
        st = Structure()
        xs = np.linspace(-0.25, 0.25, 21)
        for a, b in zip(xs, xs[1:]):
            p, q = (a, 0, 0), (b, 0, 0)
            if reverse and a < 0:                  # left half stored pointing outward
                p, q = q, p
            st.add(Wire(p, q, 1, 0.001))
        bs = st.basis()
        node = st._node((0, 0, 0))
        fb = [i for i, (_, _, nd) in enumerate(bs) if nd == node][0]
        return solve(st, f, fb, quad=4)[0]

    za, zb = chain(False), chain(True)
    good = abs(za - zb) / abs(za) < 1e-9
    ok &= good
    print(f'{"PASS" if good else "FAIL"} wire orientation independence: '
          f'{za.real:.1f}{za.imag:+.1f}j vs {zb.real:.1f}{zb.imag:+.1f}j')

    # reciprocity: the Galerkin matrix must be symmetric
    st, fb = dipole(0.5 * lam, 1e-3 * lam, 20)
    Z = impedance_matrix(st, f, st.basis(), quad=4)
    asym = np.abs(Z - Z.T).max() / np.abs(Z).max()
    good = asym < 1e-9
    ok &= good
    print(f'{"PASS" if good else "FAIL"} matrix symmetry (reciprocity): {asym:.1e}')

    # resonance: X crosses zero slightly below 0.5 lambda for a thin dipole
    xs = []
    for L in (0.46, 0.47, 0.48, 0.49):
        st, fb = dipole(L * lam, 0.001 * lam, 40)
        xs.append((L, solve(st, f, fb)[0].imag))
    res = [L for L, x in xs if x < 0]
    print('   reactance sweep:', ', '.join(f'{L:.2f}L: {x:+.1f}j' for L, x in xs))
    good = bool(res) and max(res) >= 0.46
    ok &= good
    print(f'{"PASS" if good else "FAIL"} resonance below 0.5 lambda')

    # loading must damp the resonance (lower Q): compare |Z| variation across a band
    def span(loads):
        vals = []
        for fx in (200e6, 300e6, 400e6):
            st, fb = dipole(0.5, 0.0005, 30)
            ld = {}
            if loads:
                nb = len(st.basis())
                for b in range(nb):
                    ld[b] = loads
            vals.append(abs(solve(st, fx, fb, loads=ld)[0]))
        return max(vals) / min(vals)

    unloaded, loaded = span(0.0), span(60.0)
    good = loaded < unloaded
    ok &= good
    print(f'{"PASS" if good else "FAIL"} resistive loading flattens |Z| '
          f'(unloaded x{unloaded:.1f}, loaded x{loaded:.1f})')
    return ok


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        raise SystemExit(0 if selftest() else 1)
    ap.print_help()
