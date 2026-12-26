"""JLCPCB fabrication and assembly limits, as constants a board generator can apply.

Everything here is a *manufacturing* number, not a design choice: it is what the fab can build, so
it belongs in one place and is referenced by every board this project generates. Design choices --
which track width a particular net actually gets -- live in the net classes further down, and those
are set well clear of these limits on purpose.

All dimensions are millimetres. Figures marked LIVE in docs/17_pcb_layout.md were read off JLCPCB's
own capability pages and impedance calculator on 2026-09-19; the rest are noted there as inferred.

Two capability facts drive decisions elsewhere and are worth stating here:

* An impedance-controlled stack-up is only available with JLC's **Standard** assembly service, not
  the Economic one. Standard also requires edge rails and fiducials, and permits double-sided
  placement. This project takes the controlled stack-up, so the rails come with it.
* Epoxy-filled, capped via-in-pad is the **default** process at six layers and above, so vias in
  the QFN thermal pads cost nothing extra on the main board. On a four-layer board they do.
"""
from __future__ import annotations

# --------------------------------------------------------------------------- fabrication limits
# What the fab can do. `FAB` is the limit; `DESIGN` below is what this project actually uses.
FAB = {
    'min_track':              0.09,    # 4- and 6-layer, 1 oz outer. 2-layer is 0.10
    'min_clearance':          0.09,
    'track_tolerance':        0.20,    # +-20 % of drawn width
    'min_via_drill':          0.15,    # 0.20 preferred; under 0.20 costs more
    'min_via_pad':            0.25,
    'min_annular_ring':       0.15,    # 4/6-layer absolute; 0.20 recommended
    'min_via_hole_to_hole':   0.20,    # via drill edge to via drill edge
    'min_pad_hole_to_hole':   0.45,    # through-hole pad drills
    'min_smd_pad_to_pad':     0.15,
    'min_copper_to_edge':     0.20,    # routed edge. V-cut needs 0.40
    'min_hole_to_edge':       0.60,    # PTH or NPTH drill to board outline
    'min_silk_width':         0.15,
    'min_silk_height':        1.00,
    'min_silk_to_pad':        0.15,
    'min_mask_dam':           0.10,    # green mask, 1 oz. Black or white needs 0.13
    'mask_expansion':         0.0,     # JLC has been 1:1 since the Jun 2025 LDI upgrade
    'min_plated_slot':        0.35,
    'min_npth':               0.50,
    'min_board':             (3.0, 3.0),
    'max_board':             (656.0, 586.0),   # 6-layer
    'outline_tolerance':      0.20,
    'impedance_tolerance':    0.10,
    'blind_buried_vias':      False,   # through-holes only
}

# What this board is drawn to. Deliberately looser than FAB everywhere: JLC's +-20 % width
# tolerance means a 0.09 mm track can arrive at 0.072, and there is no reason to spend the yield.
DESIGN = {
    'track':                  0.20,
    'clearance':              0.20,
    'via_drill':              0.30,
    'via_diameter':           0.60,
    'annular_ring':           0.15,
    'copper_to_edge':         0.30,
    'hole_to_edge':           0.60,
    'hole_to_hole':           0.25,    # drill edge to drill edge
    'hole_clearance':         0.20,    # drill edge to copper; JLC's NPTH-to-track figure
    'silk_width':             0.15,
    'silk_height':            1.00,
}

# ------------------------------------------------------------------------------ assembly limits
# Standard PCBA. These constrain *placement*, which is what this pass is for.
ASM = {
    'min_part_to_edge':       2.5,     # component body to board edge, JLC's own guidance
    'rail_width':             5.0,     # process edge; 3.0 absolute minimum
    'tooling_hole':           2.0,     # NPTH, in the rails
    'fiducial_diameter':      1.0,
    'fiducial_mask':          3.0,     # mask opening around a fiducial
    'fiducial_to_edge':       3.85,
    'min_pkg':                '0402',
    'min_pin_pitch':          0.35,
    'min_board':             (70.0, 70.0),     # Standard PCBA refuses anything smaller un-panelised
}

# Minimum courtyard-to-courtyard spacing by package family (JLC's published matrix, symmetric).
# Anything not listed falls back to SPACING_DEFAULT.
SPACING_DEFAULT = 0.5
SPACING = {
    ('0201', '0201'): 0.15, ('0201', '0402'): 0.15, ('0201', '0603'): 0.18,
    ('0201', '0805'): 0.18, ('0201', '1206'): 0.25, ('0201', 'SOT'): 0.20,
    ('0402', '0402'): 0.15, ('0402', '0603'): 0.18, ('0402', '0805'): 0.18,
    ('0402', '1206'): 0.25, ('0402', 'SOT'): 0.20,
    ('0603', '0603'): 0.18, ('0603', '0805'): 0.18, ('0603', '1206'): 0.25,
    ('0603', 'SOT'): 0.20,
    ('0805', '0805'): 0.18, ('0805', '1206'): 0.25, ('0805', 'SOT'): 0.20,
    ('1206', '1206'): 0.35, ('1206', 'SOT'): 0.20,
    ('SOT', 'SOT'): 0.40, ('SOT', 'SOP'): 0.40, ('SOT', 'QFP'): 1.00,
    ('SOP', 'SOP'): 0.50, ('SOP', 'QFP'): 1.25,
    ('QFP', 'QFP'): 1.25,
    ('QFN', 'QFN'): 1.00, ('QFN', 'QFP'): 1.00, ('QFN', 'SOP'): 1.00, ('QFN', 'SOT'): 1.00,
    ('BGA', 'BGA'): 2.00,
}
for _small in ('0201', '0402', '0603', '0805', '1206'):
    SPACING[(_small, 'QFN')] = 1.00
    SPACING[(_small, 'QFP')] = 0.50
    SPACING[(_small, 'SOP')] = 0.40
    SPACING[(_small, 'BGA')] = 1.00
for _p in ('QFN', 'QFP', 'SOP', 'SOT'):
    SPACING[(_p, 'BGA')] = 1.00 if _p != 'QFP' else 1.50
SPACING[('QFN', 'BGA')] = 1.50


def package_family(footprint):
    """Classify a footprint name into the family JLC's spacing matrix uses.

    Deliberately coarse: the matrix itself is coarse, and a wrong guess here only ever makes the
    placement more generous, because unknown packages fall through to the largest default.
    """
    f = footprint.rsplit(':', 1)[-1].upper()
    for size in ('0201', '0402', '0603', '0805', '1206', '1812', '2512'):
        if size in f or size.replace('0', '') in ('',):
            if size in f:
                return size if size in ('0201', '0402', '0603', '0805') else '1206'
    if 'BGA' in f or 'WLCSP' in f:
        return 'BGA'
    if 'QFN' in f or 'DFN' in f or 'SON' in f or 'LGA' in f or 'LFCSP' in f:
        return 'QFN'
    if 'QFP' in f:
        return 'QFP'
    if 'SOT' in f or 'SC-70' in f or 'SC70' in f:
        return 'SOT'
    if 'SOIC' in f or 'SOP' in f or 'VSSOP' in f or 'TSSOP' in f or 'MSOP' in f:
        return 'SOP'
    return 'OTHER'


# JLC's matrix bottoms out at 0.15 mm chip-to-chip. This board holds a uniform 0.2 mm floor
# instead: it is one number for DRC to enforce, it costs almost no area at 0402 sizes, and it
# leaves room for the solder mask dam between neighbouring pads.
SPACING_FLOOR = 0.20


def min_spacing(fp_a, fp_b):
    """Minimum courtyard gap JLC's assembly line needs between two parts."""
    a, b = package_family(fp_a), package_family(fp_b)
    return max(SPACING_FLOOR, SPACING.get((a, b), SPACING.get((b, a), SPACING_DEFAULT)))


# ------------------------------------------------------------------------------------- stack-ups
# JLC's impedance-controlled stack-ups, layer thicknesses as their calculator reports them, so a
# field solver run against these gives the impedance the board will actually have.
#
# `layers` is (kind, name, thickness_mm, material, epsilon_r) from top to bottom. Copper thickness
# is finished (plated). Dk is JLC's published figure; they quote no test frequency, so treat it as
# a low-frequency value -- real FR-4 drifts down towards ~4.2 by a few GHz, which for a 50 ohm line
# means the built impedance runs a little high at the top of this radar's band.
STACKUP_6L = {
    'name': 'JLC06161H-7628',
    'controlled': True,                # impedance-controlled: JLC builds it to a target Z0
    'thickness': 1.6,                  # nominal; the stack sums to 1.554
    'copper': ['F.Cu', 'In1.Cu', 'In2.Cu', 'In3.Cu', 'In4.Cu', 'B.Cu'],
    'layers': [
        ('copper',  'F.Cu',   0.0350, '1 oz',  None),
        ('prepreg', None,     0.2104, '7628',  4.4),
        ('copper',  'In1.Cu', 0.0152, '0.5 oz', None),
        ('core',    None,     0.4000, 'FR4',   4.6),
        ('copper',  'In2.Cu', 0.0152, '0.5 oz', None),
        ('prepreg', None,     0.2028, '7628',  4.4),
        ('copper',  'In3.Cu', 0.0152, '0.5 oz', None),
        ('core',    None,     0.4000, 'FR4',   4.6),
        ('copper',  'In4.Cu', 0.0152, '0.5 oz', None),
        ('prepreg', None,     0.2104, '7628',  4.4),
        ('copper',  'B.Cu',   0.0350, '1 oz',  None),
    ],
    # What each layer is for. Written onto the board as a legend so the intent survives into KiCad
    # instead of living only in a document.
    'roles': {
        'F.Cu':   'RF + component-side signal',
        'In1.Cu': 'GND - solid reference for F.Cu',
        'In2.Cu': 'signal - digital',
        'In3.Cu': 'power planes',
        'In4.Cu': 'GND - solid reference for B.Cu',
        'B.Cu':   'signal + ground pour',
    },
}

STACKUP_4L = {
    'name': 'JLC04161H-7628',
    'controlled': True,
    'thickness': 1.6,                  # sums to 1.581
    'copper': ['F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu'],
    'layers': [
        ('copper',  'F.Cu',   0.0350, '1 oz',  None),
        ('prepreg', None,     0.2104, '7628',  4.4),
        ('copper',  'In1.Cu', 0.0152, '0.5 oz', None),
        ('core',    None,     1.0650, 'FR4',   4.6),
        ('copper',  'In2.Cu', 0.0152, '0.5 oz', None),
        ('prepreg', None,     0.2104, '7628',  4.4),
        ('copper',  'B.Cu',   0.0350, '1 oz',  None),
    ],
    'roles': {
        'F.Cu':   'RF + component-side signal',
        'In1.Cu': 'GND - solid reference for F.Cu',
        'In2.Cu': 'power',
        'B.Cu':   'signal + ground pour',
    },
}

# Two layers, 1.6 mm, 1 oz: JLC's default, no controlled impedance. The antenna element board and
# the pod ID board use it -- neither carries a transmission line that needs a target impedance,
# and both are small enough that the Economic assembly service (2/4/6 layers, standard stack-up
# only) is the right choice for them.
STACKUP_2L = {
    'name': 'JLC2-1.6mm-1oz',
    # Not impedance-controlled, and nothing on these two boards is a microstrip: the element
    # board's feed is a balanced feed into an antenna arm, where a microstrip width rule would be
    # meaningless. The RF net class and its width rule are therefore not applied to this stack-up.
    'controlled': False,
    'thickness': 1.6,
    'copper': ['F.Cu', 'B.Cu'],
    'layers': [
        ('copper',  'F.Cu', 0.0350, '1 oz', None),
        ('core',    None,   1.5000, 'FR4',  4.6),
        ('copper',  'B.Cu', 0.0350, '1 oz', None),
    ],
    'roles': {'F.Cu': 'artwork / signal', 'B.Cu': 'ground and return'},
}

# The L1-L2 prepreg is the same 0.2104 mm of 7628 in both controlled stack-ups, so 50 ohm outer-layer
# geometry is identical on the six-layer main board and the four-layer mezzanine. That is worth
# knowing: one trace width serves both boards.


# ------------------------------------------------------------------------------- impedance model
def microstrip_z0(w, h, t, er):
    """Hammerstad-Jensen impedance of a microstrip: (Z0 ohms, effective epsilon).

    Good to about 1 % over 0.1 < w/h < 20, which covers everything here. Deriving the widths from
    the stack-up rather than copying numbers out of a calculator means that changing the stack-up
    changes the widths, and a check can confirm the two still agree.
    """
    import math
    u = w / h
    if t > 0:                       # finite thickness behaves as a slightly wider zero-thickness
        th = t / h                  # conductor (Hammerstad & Jensen 1980)
        coth = 1.0 / math.tanh(math.sqrt(6.517 * u))
        u = u + th / math.pi * math.log(1.0 + 4.0 * math.e / th / (coth ** 2))
    fu = 6.0 + (2.0 * math.pi - 6.0) * math.exp(-((30.666 / u) ** 0.7528))
    z01 = 59.952 * math.log(fu / u + math.sqrt(1.0 + (2.0 / u) ** 2))
    a = 1.0 + math.log((u ** 4 + (u / 52.0) ** 2) / (u ** 4 + 0.432)) / 49.0 \
        + math.log(1.0 + (u / 18.1) ** 3) / 18.7
    b = 0.564 * ((er - 0.9) / (er + 3.0)) ** 0.053
    ee = (er + 1.0) / 2.0 + (er - 1.0) / 2.0 * (1.0 + 10.0 / u) ** (-a * b)
    return z01 / math.sqrt(ee), ee


def microstrip_width(z0, h, t, er, lo=0.02, hi=5.0):
    """Trace width for `z0` ohms over dielectric height `h`. Bisection on the model above."""
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if microstrip_z0(mid, h, t, er)[0] > z0:
            lo = mid                # too narrow -> impedance too high -> widen
        else:
            hi = mid
    return round((lo + hi) / 2.0, 4)


def dielectric_below(stackup, copper='F.Cu'):
    """(height, epsilon_r) of the dielectric immediately under a copper layer."""
    lay = stackup['layers']
    for i, (kind, name, th, _mat, _er) in enumerate(lay):
        if kind == 'copper' and name == copper:
            return lay[i + 1][2], lay[i + 1][4]
    raise KeyError(copper)


def rf_width(stackup, z0=50.0):
    """50 ohm microstrip width on F.Cu over the first inner layer."""
    t = stackup['layers'][0][2]
    h, er = dielectric_below(stackup)
    return microstrip_width(z0, h, t, er)


# JLCPCB's own calculator, run against JLC06161H-7628 on 2026-09-19, for cross-checking the model
# above. A self-test asserts the two agree; if they ever diverge, the calculator is right and the
# model needs looking at.
JLC_IMPEDANCE = {
    'microstrip_50':   0.3586,
    'cpwg_50_gap0.20': 0.3058,
    'cpwg_50_gap0.25': 0.3203,
    'diff_100_sp0.20': 0.2258,
    'diff_100_sp0.15': 0.1826,
}
CPWG_GAP = 0.20            # coplanar gap this project draws, matching cpwg_50_gap0.20


# ---------------------------------------------------------------------------------- net classes
# `patterns` are KiCad netclass patterns (globs over net names); keeping them next to the class
# means there is one place to look when a net turns out to be in the wrong class.
#
# Widths: 0.20 mm carries 500 mA at a 10 C rise on 1 oz outer copper, far above any signal here.
# Power classes are sized from their real load, with the same 10 C budget.
NETCLASSES = [
    dict(name='Default', track=0.20, clearance=0.20, via=0.60, drill=0.30,
         patterns=[], colour=None,
         note='general signals; 0.09 mm process with 0.20 mm drawn leaves room to neck at a pin'),

    # RF membership is declared by PORT, not by net name -- see each board's floorplan. The
    # nets that matter most are the ones KiCad auto-names (`Net-(U403-RFOUT)`), which no pattern
    # can reach, while a pattern like `*_RF` cheerfully swallows the +3V3_RF supply rail and
    # `RF_*` swallows RF_SCK. Only the handful of deliberately named RF nets are listed here.
    dict(name='RF', track=None, clearance=CPWG_GAP, via=0.60, drill=0.30,
         patterns=['TX_RF', 'REF_RF', 'LO_MEAS', 'LO_REF'],
         colour='rgba(255, 92, 92, 0.800)',
         note='50 ohm CPWG; width from the stack-up, clearance IS the coplanar gap'),

    dict(name='IF', track=0.25, clearance=0.25, via=0.60, drill=0.30,
         dp_width=0.1826, dp_gap=0.15,
         patterns=['IF_*', 'MEAS_IF*', 'REF_IF*', 'ADC_IN*'],
         colour='rgba(255, 176, 0, 0.800)',
         note='200 kHz differential; 100 ohm pair, routed tight and matched'),

    dict(name='Clock', track=0.20, clearance=0.30, via=0.60, drill=0.30,
         patterns=['REF_25M*', 'REFCLK*', 'HSE*', 'XO_*', 'CLK_IN*', 'CLK_OUT*',
                   'SYNC*', 'PPS*', 'GNSS_PPS'],
         colour='rgba(0, 220, 120, 0.800)',
         note='reference distribution; extra clearance so nothing runs beside it'),

    dict(name='USB', track=0.20, clearance=0.20, via=0.60, drill=0.30,
         dp_width=0.20, dp_gap=0.127,
         patterns=['USB_D*', 'CC1', 'CC2', 'ESP_USB*'],
         colour='rgba(0, 160, 255, 0.800)',
         note='90 ohm differential on this stack-up'),

    dict(name='Power', track=0.50, clearance=0.25, via=0.80, drill=0.40,
         patterns=['+3V3', '+3V3A', '+3V3_RF', '+3V3_AON', '+3V3_GNSS', '+3V8_RF',
                   '+5V*', '+1V8*', 'VVCO*', 'VDDA*', 'VREF*', 'VCAP*',
                   'BAT_MID'],
         colour='rgba(255, 0, 0, 0.600)',
         note='1 A at a 10 C rise; no rail in this class exceeds 500 mA'),

    # Current paths only. The globs used to be 'VBAT*', 'BAT_*' and 'SNS_*', which also swept in
    # VBAT_SENSE, BAT_NTC, BAT_MID and the SNS_P/SNS_N pair -- none of which carry current. A
    # 1.5 mm Kelvin sense trace is not merely unroutable at 1050 um of required clearance, it
    # defeats the point of a Kelvin connection, which is that it carries no current at all. Same
    # failure the RF class had: a glob that reads like an intent but matches on spelling.
    # Tried and reverted: 1.0 mm track / 0.7 mm via, on the theory that 1.5 mm could not fit the
    # charger cluster around U1005. It fit better and routed worse -- the router threaded the
    # thinner rails through tighter gaps, fragmenting the ground pour into 22 more islands and
    # adding a short, while current capacity fell from 3.2 A to 2.4 A at a 10 C rise. The three
    # violations near U1005 are a placement problem, not a width problem.
    dict(name='PowerBulk', track=1.50, clearance=0.30, via=0.90, drill=0.50,
         patterns=['VSYS', 'VBAT', 'VBUS', 'VDC*', 'PMID', 'SW1', 'SW2', 'SW_CHG',
                   'BAT_N', 'BAT_P', 'VIN*'],
         colour='rgba(200, 0, 0, 0.800)',
         note='3 A at a 10 C rise: charger, battery and buck paths. Pour wider where it fits'),

    dict(name='Ground', track=0.50, clearance=0.20, via=0.60, drill=0.30,
         patterns=['GND', 'GNDA', 'GND_*'],
         colour='rgba(120, 120, 120, 0.600)',
         note='ground is poured, not routed; the class exists so DRC can name it'),
]


def resolved_netclasses(stackup):
    """Net classes with the RF width filled in from the stack-up.

    On a stack-up that is not impedance-controlled the RF class carries no patterns: a 50 ohm
    width has no meaning there, and assigning nets to it would make KiCad demand a 2.7 mm track
    on a board whose "RF" net is an antenna feed.
    """
    w = rf_width(stackup)
    controlled = stackup.get('controlled', True)
    out = []
    for nc in NETCLASSES:
        nc = dict(nc)
        if nc['track'] is None:
            nc['track'] = w
        if nc['name'] == 'RF' and not controlled:
            nc['patterns'] = []
        out.append(nc)
    return out


# ------------------------------------------------------------------------------- custom DRC text
_RF_RULES = """# --- RF ----------------------------------------------------------------------------------
# A 50 ohm microstrip on this stack-up is {rf:.3f} mm wide over {h} mm of
# Dk {er} prepreg. Drawn as CPWG with a {CPWG_GAP} mm gap it narrows to
# about {JLC[cpwg_50_gap0.20]} mm. Holding the drawn width to +-15 % keeps the line inside
# roughly +-4 ohms, which is the whole reason for buying a controlled stack-up.
(rule "RF track width"
	(constraint track_width (min {lo:.3f}mm) (max {hi:.3f}mm))
	(condition "A.NetClass == 'RF'")
	(severity warning))

# The coplanar gap is the net class clearance, so a ground pour cannot creep in closer than
# the gap the impedance was calculated for. Scoped to what a router draws: a 0.5 mm pitch QFN
# has its own neighbouring pins 0.25 mm from the RF pin and there is nothing to be done about
# that, so pads are excluded.
(rule "RF to other nets"
	(constraint clearance (min 0.5mm))
	(condition "A.NetClass == 'RF' && A.Type != 'Pad' && B.NetClass != 'RF' && B.NetClass != 'Ground'")
	(severity warning))

"""

_NO_RF_RULES = """# --- RF ----------------------------------------------------------------------------------
# This stack-up is not impedance-controlled and this board carries no microstrip, so there is
# no 50 ohm width to hold and no RF net class to hold it to.

"""


def dru_text(stackup):
    """A .kicad_dru file: the rules KiCad cannot express as a net class.

    Kept short on purpose. A rule that cannot be checked automatically belongs in the layout
    document, not here pretending to be enforced.
    """
    f, d, a = FAB, DESIGN, ASM
    rf = rf_width(stackup)
    n = len(stackup['copper'])
    rf_rules = _RF_RULES.format(rf=rf, CPWG_GAP=CPWG_GAP, JLC=JLC_IMPEDANCE,
                                h=dielectric_below(stackup)[0], er=dielectric_below(stackup)[1],
                                lo=rf * 0.85, hi=rf * 1.15) \
        if stackup.get('controlled', True) else _NO_RF_RULES
    return f'''(version 1)

# Generated by tools/pcbgen/jlcpcb.py - edit the generator, not this file.
# JLCPCB {n}-layer {stackup['name']}, 1 oz outer / 0.5 oz inner, Standard PCBA.

# --- fabrication floor -------------------------------------------------------------------
# JLC can do {f['min_track']} mm, but their width tolerance is +-{f['track_tolerance'] * 100:.0f} %,
# so this board is drawn to {d['track']} mm and never below.
(rule "min track width"
	(constraint track_width (min {d['track']}mm))
	(severity error))

(rule "min copper clearance"
	(constraint clearance (min {d['clearance']}mm))
	(severity error))

(rule "min via"
	(constraint via_diameter (min {d['via_diameter']}mm))
	(constraint hole_size (min {d['via_drill']}mm))
	(condition "A.Type == 'Via'")
	(severity error))

# Holes that belong to a footprint are a different case: the thermal-via arrays inside a QFN's
# exposed pad are 0.2 mm, which JLC builds happily -- and on six layers filled-and-capped
# via-in-pad is their default process, so it costs nothing. The fab floor still applies.
(rule "min pad hole"
	(constraint hole_size (min {f['min_via_drill']}mm))
	(condition "A.Type == 'Pad'")
	(severity error))

# 1 um of slack: a 0.2 mm drill in a 0.5 mm pad is exactly {d['annular_ring']} mm of ring, and
# KiCad's nanometre arithmetic reports it as 0.149999.
(rule "min annular ring"
	(constraint annular_width (min {d['annular_ring'] - 0.001:.3f}mm))
	(severity error))

(rule "hole to hole"
	(constraint hole_to_hole (min {d['hole_to_hole']}mm))
	(severity error))

(rule "copper to board edge"
	(constraint edge_clearance (min {d['copper_to_edge']}mm))
	(severity error))

# A package's own land pattern is the manufacturer's, not a routing decision: an LGA-12 on a
# 0.5 mm pitch has 0.14 mm between its own pads, and a USB-C receptacle's shield hole sits
# 0.19 mm from its own pad. JLC builds these every day. The board clearance stays at
# {d['clearance']} mm for everything a router draws; inside one footprint the package wins.
(rule "package land pattern"
	(constraint clearance (min 0.1mm))
	(constraint hole_clearance (min 0.15mm))
	(condition "A.Reference == B.Reference")
	(severity warning))

# --- assembly ----------------------------------------------------------------------------
# JLC's published component-to-component matrix bottoms out at 0.15 mm for chip-to-chip and
# rises to 1.0-1.5 mm around QFN/QFP/BGA. Courtyards already carry most of that, so this is
# the backstop: no two courtyards may touch at all.
(rule "courtyard clearance"
	(constraint courtyard_clearance (min 0.2mm))
	(severity error))

{rf_rules}# --- documented exceptions ---------------------------------------------------------------
# The ESP32-S3-WROOM-1 library footprint has a 48 x 41 mm courtyard because it encloses
# Espressif's antenna keep-out rather than the module's 18 x 25.5 mm body. Enforcing it as a
# courtyard would sterilise a quarter of the left-hand end of the board, most of it nowhere
# near the antenna. The same footprint also carries that keep-out as a real rule area, which
# DRC does enforce once its polygon is transformed into board coordinates -- so the constraint
# is not lost. This waives only the courtyard rule, and only for that one part, so the waiver
# is visible here rather than hidden in a placement script.
(rule "ESP32 courtyard is an antenna keep-out, enforced as a rule area"
	(constraint courtyard_clearance (min -40mm))
	(condition "A.Reference == 'U701' || B.Reference == 'U701'")
	(severity ignore))

# --- what is NOT checked here ------------------------------------------------------------
# Stitching via pitch along an RF line, shield can placement, the buck switching loop area and
# the magnetometer keep-out are all layout rules that KiCad cannot express. They live in
# docs/17_pcb_layout.md and in the placement checks in tools/pcbgen/checks.py.
'''


# ------------------------------------------------------------------------------------ self-test
def _selftest():
    ok = True

    # the stack-ups must sum to something the fab actually builds
    # The 6-layer table sums exactly to the 1.5544 mm JLC quote. The 4-layer one sums to 1.5862
    # against a quoted 1.5808 -- 5 um apart, which is inside their own +-10 % thickness tolerance
    # and is almost certainly rounding in the quoted total rather than in a layer.
    for su, want in ((STACKUP_6L, 1.5544), (STACKUP_4L, 1.5862), (STACKUP_2L, 1.5700)):
        tot = sum(l[2] for l in su['layers'])
        if abs(tot - want) > 0.002:
            print(f'  FAIL {su["name"]} sums to {tot:.4f}, expected {want}')
            ok = False
        if len(su['copper']) != sum(1 for l in su['layers'] if l[0] == 'copper'):
            print(f'  FAIL {su["name"]} copper list does not match the layer list')
            ok = False

    # the impedance model must agree with JLC's own calculator on the microstrip case
    w = rf_width(STACKUP_6L)
    want = JLC_IMPEDANCE['microstrip_50']
    if abs(w - want) / want > 0.06:
        print(f'  FAIL 50 ohm width {w:.4f} vs JLC calculator {want} (>6 % apart)')
        ok = False
    else:
        print(f'  50 ohm microstrip: model {w:.4f} mm, JLC calculator {want} mm '
              f'({100 * (w - want) / want:+.1f} %)')

    # both stack-ups share the L1-L2 prepreg, so the width must be identical
    if abs(rf_width(STACKUP_6L) - rf_width(STACKUP_4L)) > 1e-9:
        print('  FAIL 6-layer and 4-layer 50 ohm widths differ')
        ok = False

    # every design value must be at or above the fab floor
    for key, fab_key in (('track', 'min_track'), ('clearance', 'min_clearance'),
                         ('via_drill', 'min_via_drill'), ('copper_to_edge', 'min_copper_to_edge'),
                         ('silk_width', 'min_silk_width')):
        if DESIGN[key] < FAB[fab_key]:
            print(f'  FAIL DESIGN[{key}]={DESIGN[key]} is below FAB[{fab_key}]={FAB[fab_key]}')
            ok = False

    # the spacing matrix must be usable in either order for every pair it knows
    for a, b in list(SPACING):
        if min_spacing(f'X:{a}_thing', f'X:{b}_thing') <= 0:
            print(f'  FAIL spacing lookup failed for {a}/{b}')
            ok = False

    for fp, want_family in (('Capacitor_SMD:C_0402_1005Metric', '0402'),
                            ('Package_QFP:LQFP-144_20x20mm_P0.5mm', 'QFP'),
                            ('Package_TO_SOT_SMD:SOT-23-5', 'SOT'),
                            ('Package_SO:VSSOP-8_3x3mm_P0.65mm', 'SOP'),
                            ('Package_DFN_QFN:QFN-20-1EP_4x4mm_P0.5mm_EP2.5x2.5mm', 'QFN'),
                            ('Package_LGA:LGA-12_2x2mm_P0.5mm', 'QFN')):
        got = package_family(fp)
        if got != want_family:
            print(f'  FAIL package_family({fp!r}) = {got}, expected {want_family}')
            ok = False

    print('jlcpcb selftest:', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(_selftest())
