#!/usr/bin/env python3
"""How close can metal get to the pod before it matters?

The cart design (../../cart/docs/01_design.md) forbids metal within 200 mm of the pod, a number
that came out of the textbook reactive-near-field formula 0.62*sqrt(D^3/lambda). That formula is
about where the field stops being reactive, not about how much a conductor actually perturbs the
antenna, so this script checks the rule against the same method-of-moments model the pod itself was
designed with.

A cart rail is modelled as a conducting tube running alongside the pod, parallel to the dipole
axis, in the plane of the element - the worst realistic case, because a conductor parallel to the
current is what couples. For each standoff distance the script reports the shift in feed impedance
and, more importantly, the shift in the radiated response, since that is what moves time zero and
invalidates the pod's calibration.

    python3 keepout_study.py

Distances are physical; frequency is scaled into the soil half space exactly as in pod_design.py.
"""
from __future__ import annotations

import math

import numpy as np

import mom
from pod_design import PodSpec, build, cut_resistors, late_time_db


def with_rail(spec: PodSpec, standoff_mm, rail_len_mm=400.0, rail_dia_mm=25.0, side='y'):
    """Pod model plus a conducting rail. `standoff_mm` is measured from the copper edge."""
    st, feed, loads, info = build(spec)
    if standoff_mm is None:
        return st, feed, loads
    mm = 1e-3
    half_w = spec.arm_len * math.tan(math.radians(spec.flare) / 2)      # copper half width
    a = rail_dia_mm / 2 * mm
    n = max(8, int(rail_len_mm / 25))                                   # <= 25 mm segments
    if side == 'y':                     # rail alongside the pod, parallel to the dipole axis
        y = (half_w + standoff_mm) * mm
        p0 = (-rail_len_mm / 2 * mm, y, 0.0)
        p1 = (+rail_len_mm / 2 * mm, y, 0.0)
    elif side == 'x':
        # Longitudinal side rail: runs along the travel direction, beside the pod, in its plane.
        # Perpendicular to the element current, which is what makes it benign.
        x = (spec.arm_len + spec.gap / 2 + standoff_mm) * mm
        p0 = (x, -rail_len_mm / 2 * mm, 0.0)
        p1 = (x, +rail_len_mm / 2 * mm, 0.0)
    else:
        # Rail crossing the aperture, standing off in z. It must be offset from x = 0: a conductor
        # lying on the symmetry plane is driven in antiphase by the two arms and picks up exactly
        # nothing, which is an artefact of perfect symmetry rather than a useful result.
        z = standoff_mm * mm
        x = 70.0 * mm
        p0 = (x, -rail_len_mm / 2 * mm, z)
        p1 = (x, +rail_len_mm / 2 * mm, z)
    st.add(mom.Wire(p0, p1, n, a))
    return st, feed, loads


def sweep(spec: PodSpec, st, feed, loads, freqs_mhz, quad=3):
    basis = st.basis()
    z, rad = [], []
    for f in freqs_mhz:
        fs = f * 1e6 * spec.scale
        Z = mom.impedance_matrix(st, fs, basis, quad=quad)
        for b, r in loads.items():
            Z[b, b] += r
        V = np.zeros(len(basis), dtype=complex)
        V[feed] = 1.0
        I = np.linalg.solve(Z, V)
        z.append(1.0 / I[feed] / spec.scale)
        rad.append(1j * 2 * math.pi * fs * mom.moment(st, basis, I)[0] / I[feed])
    return np.array(z), np.array(rad)


def time_shift_ps(f, ref, test):
    """Delay difference between two band-limited responses, from the phase slope (ps)."""
    w = np.hanning(len(f))
    num = np.unwrap(np.angle(test / ref))
    p = np.polyfit(f * 1e6 * 2 * np.pi, num * w / max(w.mean(), 1e-9), 1)
    return -p[0] * 1e12


def main():
    spec = PodSpec()
    f = spec.band(31)
    st, feed, loads = with_rail(spec, None)
    z0, r0 = sweep(spec, st, feed, loads, f)

    print('A 25 mm conducting rail alongside the pod, parallel to the dipole axis.')
    print('Shifts are against the same pod with no metal near it.\n')
    print(f'{"standoff":>9} {"R mean":>8} {"dR":>7} {"dX":>7} {"|dZ|/|Z|":>9} '
          f'{"radiated":>12} {"time zero":>10}')
    print(f'{"mm":>9} {"ohm":>8} {"ohm":>7} {"ohm":>7} {"%":>9} {"rms dB":>12} {"ps":>10}')
    for d in (25, 50, 100, 150, 200, 300, 500):
        st, feed, loads = with_rail(spec, d)
        z, r = sweep(spec, st, feed, loads, f)
        dz = np.abs(z - z0) / np.abs(z0)
        drad = 20 * np.log10(np.abs(r) / np.abs(r0))
        print(f'{d:9.0f} {z.real.mean():8.1f} {(z - z0).real.mean():+7.1f} '
              f'{(z - z0).imag.mean():+7.1f} {100 * dz.mean():9.1f} '
              f'{np.sqrt((drad ** 2).mean()):12.2f} {time_shift_ps(f, r0, r):+10.1f}')

    print('\nSame rail crossing the aperture, offset 70 mm from the symmetry plane so the two '
          'arms do\nnot cancel its excitation - a cart rail passing under or over the pod:')
    print(f'{"standoff":>9} {"|dZ|/|Z| %":>11} {"radiated rms dB":>16} {"time zero ps":>13}')
    for d in (50, 100, 200, 300):
        st, feed, loads = with_rail(spec, d, side='z')
        z, r = sweep(spec, st, feed, loads, f)
        dz = np.abs(z - z0) / np.abs(z0)
        drad = 20 * np.log10(np.abs(r) / np.abs(r0))
        print(f'{d:9.0f} {100 * dz.mean():11.1f} {np.sqrt((drad ** 2).mean()):16.2f} '
              f'{time_shift_ps(f, r0, r):+13.1f}')

    print('\nLongitudinal side rail - along the travel direction, beside the pod, in its plane.\n'
          'This is what a cart frame actually presents, and it is perpendicular to the current:')
    print(f'{"standoff":>9} {"|dZ|/|Z| %":>11} {"radiated rms dB":>16} {"time zero ps":>13}')
    for d in (25, 50, 100, 200):
        st, feed, loads = with_rail(spec, d, side='x')
        z, r = sweep(spec, st, feed, loads, f)
        dz = np.abs(z - z0) / np.abs(z0)
        drad = 20 * np.log10(np.abs(r) / np.abs(r0))
        print(f'{d:9.0f} {100 * dz.mean():11.1f} {np.sqrt((drad ** 2).mean()):16.2f} '
              f'{time_shift_ps(f, r0, r):+13.1f}')

    print('\nFor reference, the calibration record stores time zero to 1 ps and the pod\'s own')
    print('mesh-convergence uncertainty is about +-30 % on impedance, so an impedance shift')
    print('below a few per cent is lost in the noise but a time-zero shift is not.')


if __name__ == '__main__':
    main()
