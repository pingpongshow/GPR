#!/usr/bin/env python3
"""Mechanical drawing generator for the GPR-1 U500 antenna pod.

Emits, into the directory this file lives in:

    cavity_assembly.svg   dimensioned assembly drawing (A3, plan + section + stack detail)
    cavity_panels.dxf     flat cutting layout, six 6 mm birch plywood panels
    absorber_cuts.dxf     absorber cutting plan on one 610 x 610 x 6.35 mm sheet

and validates both DXF files by reading them back.

Everything is driven from the constants in the PARAMETERS block, so the drawings
can be regenerated after a dimension change.  Units are millimetres throughout.

Requires python3, stdlib and numpy.

    python3 gen_cavity.py            write the files and validate
    python3 gen_cavity.py --check    validate the existing files only
"""

from __future__ import annotations

import math
import os
import sys

import numpy as np

# ---------------------------------------------------------------------------
# PARAMETERS  (all mm)
# ---------------------------------------------------------------------------

POD = "U500"
DRAWING_DATE = "2026-09-19"
DRAWING_NO = "GPR-1-U500-MECH-001"

# Cavity (internal, clear)
#   Y budget: 10 + 160 + 15 + 160 + 10 = 355
CAV_X = 300.0
CAV_Y = 355.0
CAV_Z = 70.0

PLY_T = 6.0                       # birch plywood panel thickness
BOX_X = CAV_X + 2 * PLY_T         # 312 outer footprint
BOX_Y = CAV_Y + 2 * PLY_T         # 352
WALL_H = CAV_Z                    # 70, side/end panel height

CLEAT = 20.0                      # external pine cleat, 20 x 20 section
SKID_X = BOX_X + 2 * CLEAT        # 352 skid-plate footprint
SKID_Y = BOX_Y + 2 * CLEAT        # 392

# Septum: 1.0 mm aluminium at Y = 0, centred in the 15 mm channel between the
# element boards.  No coax passes through it -- there is one gland per half.
SEPT_T = 1.0
SEPT_T_PLY = PLY_T                # variant: plywood septum, foil both faces
SEPT_X = CAV_X                    # 300, spans wall to wall

# Element PCB.  Read off the fabricated artwork in
# antenna/kicad/element/element.kicad_pcb -- Edge.Cuts (0,0)-(280,160) and
# J1 SMA_Amphenol_132134_Vertical at (140, 12), five thru_hole pads (centre
# plus four ground pins at +/-2.54).  Nothing overhangs the outline.
PCB_T = 1.6
PCB_X = 280.0
PCB_Y = 160.0
TIP_TO_TIP = 274.0
ARM_W_MAX = 154.73                # max arm width across the dipole axis
CU_MARGIN = (PCB_Y - ARM_W_MAX) / 2.0   # 2.635 bare FR4 beyond copper, each long edge
FEED_GAP = 6.0
ELEM_PITCH = 175.0                # Tx / Rx centre-to-centre in Y (fixed)
SEPT_CHANNEL = ELEM_PITCH - PCB_Y  # 15, clear channel the septum sits in

# Nothing overhangs the board any more, so the wall gap only has to let the
# board sit and be handled.
WALL_CLEAR = (CAV_Y - 2 * PCB_Y - SEPT_CHANNEL) / 2.0   # 10.0

# J1, vertical SMA jack, fitted from the B.Cu face so the body points +Z, away
# from the ground.  Board-local position; body across flats from the footprint
# courtyard (+/-4.17).
J1_LOCAL = (140.0, 12.0)
J1_BODY_D = 8.35
J1_H = 10.0                       # jack height above the board back face
J1_PLUG_H = 15.0                  # a mated straight plug adds this much

# PCB mounting holes, board-local, origin at the (0,0) corner of the 280 x 160
# Edge.Cuts outline, local +Y away from J1.  Taken from the MountingHole_3.2mm
# footprints in element.kicad_pcb; all are >= 40 mm clear of copper.
MOUNT_LOCAL = [(100.0, 16.0), (180.0, 16.0), (100.0, 144.0), (180.0, 144.0)]
MOUNT_D = 3.2

# Stack, Z measured from the outer (ground) face of the skid plate, +Z into the pod
SKID_T = 3.0
AIR_GAP = 8.0
ABS_T = 6.35
ABS_LAYERS = 2          # layers per element; ABS_N_PIECES below is 2 elements x this

Z_SKID_0 = 0.0
Z_SKID_1 = Z_SKID_0 + SKID_T          # 3.00   cavity mouth plane
Z_PCB_0 = Z_SKID_1 + AIR_GAP          # 11.00  copper face
Z_PCB_1 = Z_PCB_0 + PCB_T             # 12.60
Z_ABS_1 = Z_PCB_1 + ABS_T             # 18.95
Z_ABS_2 = Z_ABS_1 + ABS_T             # 25.30
Z_BACK_0 = Z_SKID_1 + CAV_Z           # 73.00  cavity floor plane
Z_BACK_1 = Z_BACK_0 + PLY_T           # 79.00  overall pod thickness
Z_AIR_REAR = Z_BACK_0 - Z_ABS_2       # 47.70
Z_J1_TOP = Z_PCB_1 + J1_H             # 22.60  top of the jack
Z_PLUG_TOP = Z_J1_TOP + J1_PLUG_H     # 37.60  top of a mated straight plug
Z_PLUG_CLEAR = Z_BACK_0 - Z_PLUG_TOP  # 35.40  plug to back panel

# Absorber
ABS_SHEET = 610.0
ABS_PC_X = PCB_X                      # 280, one piece per element per layer
ABS_PC_Y = PCB_Y                      # 160
ABS_RELIEF_D = 18.0                   # clearance hole over J1 through both layers,
                                      # sized for the plug coupling nut, not the body
ABS_N_PIECES = 2 * ABS_LAYERS         # 2 elements x 2 layers

# Cable glands: one per cavity half, so no coax crosses the septum.
GLAND_X = 115.0
GLAND_Y = 150.0                       # +/- this in Y
GLAND_D = 20.5                        # M20 x 1.5 clearance
GLANDS = [(GLAND_X, -GLAND_Y), (GLAND_X, +GLAND_Y)]

# ID board, on the inside of the back panel
IDB_X, IDB_Y, IDB_W, IDB_H = -55.0, -152.0, 45.0, 28.0

# ---------------------------------------------------------------------------
# Derived element placement, global cavity coordinates
#   X along the dipole axis, Y across, origin at the cavity centre,
#   Z per the stack above.
# ---------------------------------------------------------------------------

YC_TX = -ELEM_PITCH / 2.0             # -82.5
YC_RX = +ELEM_PITCH / 2.0             # +82.5
HALF_ARM_W = ARM_W_MAX / 2.0          # 77.365
TIP_X = TIP_TO_TIP / 2.0              # 137
APEX_X = FEED_GAP / 2.0               # 3


def board_to_cavity(lx: float, ly: float, rotated: bool) -> tuple:
    """Map a board-local point to cavity coordinates.

    The Tx is fitted as drawn.  The Rx is rotated 180 deg about Z, which negates
    both local axes.  Both put J1 on the outboard side, away from the septum,
    and the dipole axis stays parallel to X for both, so the pair remains
    co-polarised.
    """
    if rotated:                                  # Rx
        return (PCB_X / 2.0 - lx, YC_RX + PCB_Y / 2.0 - ly)
    return (-PCB_X / 2.0 + lx, YC_TX - PCB_Y / 2.0 + ly)


def board_extent(rotated: bool) -> tuple:
    """(x0, y0, x1, y1) of an element board in cavity coordinates."""
    a = board_to_cavity(0.0, 0.0, rotated)
    b = board_to_cavity(PCB_X, PCB_Y, rotated)
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))


TX_BOARD = board_extent(False)
RX_BOARD = board_extent(True)
TX_J1 = board_to_cavity(J1_LOCAL[0], J1_LOCAL[1], False)
RX_J1 = board_to_cavity(J1_LOCAL[0], J1_LOCAL[1], True)


def mount_holes_global() -> list:
    """Nylon-spacer hole centres in cavity coordinates, Tx then Rx."""
    return ([board_to_cavity(lx, ly, False) for lx, ly in MOUNT_LOCAL]
            + [board_to_cavity(lx, ly, True) for lx, ly in MOUNT_LOCAL])


MOUNTS = mount_holes_global()


def clearances() -> dict:
    """Every clearance a builder or a reviewer needs to check.

    Positive is clear.  Anything negative is an interference and the build
    stops until it is resolved.
    """
    cop_in = abs(YC_RX - HALF_ARM_W)                # copper edge nearest Y = 0
    return {
        "cavity_Y_budget_slack": CAV_Y - (2 * WALL_CLEAR + 2 * PCB_Y + SEPT_CHANNEL),
        "board_to_end_wall_X": CAV_X / 2.0 - PCB_X / 2.0,
        "board_to_side_wall_Y": CAV_Y / 2.0 - abs(RX_BOARD[3]),
        "board_to_septum_alu": abs(RX_BOARD[1]) - SEPT_T / 2.0,
        "board_to_septum_ply": abs(RX_BOARD[1]) - SEPT_T_PLY / 2.0,
        "copper_to_septum_alu": cop_in - SEPT_T / 2.0,
        "copper_to_septum_ply": cop_in - SEPT_T_PLY / 2.0,
        "copper_to_side_wall": CAV_Y / 2.0 - (abs(YC_RX) + HALF_ARM_W),
        "copper_to_end_wall": CAV_X / 2.0 - TIP_X,
        "copper_to_board_edge": CU_MARGIN,
        "J1_to_board_edge": min(J1_LOCAL[1], PCB_Y - J1_LOCAL[1]) - J1_BODY_D / 2.0,
        "J1_relief_web_in_absorber": J1_LOCAL[1] - ABS_RELIEF_D / 2.0,
        "jack_top_to_absorber_top": Z_ABS_2 - Z_J1_TOP,
        "mated_plug_to_back_panel": Z_PLUG_CLEAR,
        "mount_hole_to_copper": min(
            abs(ly - PCB_Y / 2.0)
            - HALF_ARM_W * max(0.0, abs(PCB_X / 2.0 - lx) - APEX_X) / (TIP_X - APEX_X)
            for lx, ly in MOUNT_LOCAL),
    }


# ---------------------------------------------------------------------------
# DXF R12 writer
# ---------------------------------------------------------------------------

LAYERS = [("OUTLINE", 7), ("TEXT", 3), ("HOLE", 1), ("NOTE", 5)]


def _p(code: int, value) -> str:
    if isinstance(value, float):
        return "%d\n%.4f\n" % (code, value)
    return "%d\n%s\n" % (code, value)


def dxf_header(xmin, ymin, xmax, ymax) -> str:
    s = _p(0, "SECTION") + _p(2, "HEADER")
    s += _p(9, "$ACADVER") + _p(1, "AC1009")
    s += _p(9, "$INSBASE") + _p(10, 0.0) + _p(20, 0.0) + _p(30, 0.0)
    s += _p(9, "$EXTMIN") + _p(10, float(xmin)) + _p(20, float(ymin)) + _p(30, 0.0)
    s += _p(9, "$EXTMAX") + _p(10, float(xmax)) + _p(20, float(ymax)) + _p(30, 0.0)
    s += _p(9, "$LUNITS") + _p(70, 2) + _p(9, "$LUPREC") + _p(70, 2)
    s += _p(0, "ENDSEC")
    s += _p(0, "SECTION") + _p(2, "TABLES")
    s += _p(0, "TABLE") + _p(2, "LAYER") + _p(70, len(LAYERS))
    for name, colour in LAYERS:
        s += _p(0, "LAYER") + _p(2, name) + _p(70, 0) + _p(62, colour) + _p(6, "CONTINUOUS")
    s += _p(0, "ENDTAB") + _p(0, "ENDSEC")
    s += _p(0, "SECTION") + _p(2, "ENTITIES")
    return s


def dxf_footer() -> str:
    return _p(0, "ENDSEC") + _p(0, "EOF")


def dxf_polyline(pts, layer="OUTLINE") -> str:
    """Closed POLYLINE / VERTEX / SEQEND (R12-safe; flag 70 = 1 means closed)."""
    s = _p(0, "POLYLINE") + _p(8, layer) + _p(66, 1) + _p(70, 1)
    s += _p(10, 0.0) + _p(20, 0.0) + _p(30, 0.0)
    for x, y in pts:
        s += _p(0, "VERTEX") + _p(8, layer)
        s += _p(10, float(x)) + _p(20, float(y)) + _p(30, 0.0)
    s += _p(0, "SEQEND") + _p(8, layer)
    return s


def dxf_rect(x0, y0, w, h, layer="OUTLINE") -> str:
    return dxf_polyline([(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)], layer)


def dxf_circle(cx, cy, d, layer="HOLE") -> str:
    return (_p(0, "CIRCLE") + _p(8, layer)
            + _p(10, float(cx)) + _p(20, float(cy)) + _p(30, 0.0)
            + _p(40, float(d) / 2.0))


def dxf_text(x, y, h, txt, layer="TEXT") -> str:
    return (_p(0, "TEXT") + _p(8, layer)
            + _p(10, float(x)) + _p(20, float(y)) + _p(30, 0.0)
            + _p(40, float(h)) + _p(1, str(txt)))


def dxf_line(x0, y0, x1, y1, layer="NOTE") -> str:
    return (_p(0, "LINE") + _p(8, layer)
            + _p(10, float(x0)) + _p(20, float(y0)) + _p(30, 0.0)
            + _p(11, float(x1)) + _p(21, float(y1)) + _p(31, 0.0))


# ---------------------------------------------------------------------------
# DXF 1 — plywood panel cutting layout
# ---------------------------------------------------------------------------

PLY_STOCK = 600.0


def ply_nest() -> list:
    """(label, x0, y0, w, h, note) for each panel on the 600 x 600 stock sheet."""
    m = 5.0
    g = 10.0
    nest = []
    nest.append(("P1 BACK 312x352", m, m, BOX_X, BOX_Y, "gland hole M20"))
    x = m + BOX_X + g
    for lbl in ("P4 END-A 300x70", "P5 END-B 300x70", "P6 SEPTUM 300x70"):
        nest.append((lbl, x, m, WALL_H, SEPT_X, "rotated 90 deg"))
        x += WALL_H + g
    y = m + BOX_Y + g
    for lbl in ("P2 SIDE-L 352x70", "P3 SIDE-R 352x70"):
        nest.append((lbl, m, y, BOX_Y, WALL_H, ""))
        y += WALL_H + g
    return nest


def write_panels_dxf(path: str) -> None:
    nest = ply_nest()
    w = max(n[1] + n[3] for n in nest)
    h = max(n[2] + n[4] for n in nest)
    assert w <= PLY_STOCK and h <= PLY_STOCK, "plywood nest exceeds stock sheet"

    s = dxf_header(0, 0, PLY_STOCK, PLY_STOCK)
    s += dxf_rect(0.0, 0.0, PLY_STOCK, PLY_STOCK, "NOTE")          # stock sheet
    for lbl, x0, y0, pw, ph, note in nest:
        s += dxf_rect(x0, y0, pw, ph)
        # keep the label inside the blank: TEXT is roughly 0.6 * height per character
        hgt = min(7.0, max(3.0, (pw - 8.0) / (0.62 * len(lbl))))
        s += dxf_text(x0 + 4.0, y0 + 5.0, hgt, lbl)
        if note:
            s += dxf_text(x0 + 4.0, y0 + 7.0 + hgt, hgt * 0.6, note, "NOTE")

    # Cable-gland holes in P1 BACK, one per cavity half so that no coax crosses
    # the septum.  Panel origin is its lower-left corner; the cavity origin sits
    # at (BOX_X/2, BOX_Y/2) inside the panel.
    bx0, by0 = nest[0][1], nest[0][2]
    for i, (cgx, cgy) in enumerate(GLANDS):
        gx = bx0 + BOX_X / 2.0 + cgx
        gy = by0 + BOX_Y / 2.0 + cgy
        s += dxf_circle(gx, gy, GLAND_D)
        s += dxf_text(gx - 62.0, gy - 3.0, 5.0,
                      "GLAND %d M20 dia %.1f" % (i + 1, GLAND_D), "HOLE")

    # Septum landing line on the back panel, for setting out.
    s += dxf_line(bx0, by0 + BOX_Y / 2.0, bx0 + BOX_X, by0 + BOX_Y / 2.0)
    s += dxf_text(bx0 + 8.0, by0 + BOX_Y / 2.0 + 4.0, 5.0, "SEPTUM LINE Y=0", "NOTE")

    s += dxf_text(5.0, PLY_STOCK - 16.0, 9.0,
                  "GPR-1 POD %s  PLYWOOD PANELS  6mm BIRCH  %s  mm  1:1"
                  % (POD, DRAWING_DATE))
    s += dxf_text(5.0, PLY_STOCK - 28.0, 5.0,
                  "STOCK 600x600x6. CUT LINES ARE FINISHED SIZE, ALLOW FOR KERF.", "NOTE")
    s += dxf_text(5.0, PLY_STOCK - 37.0, 5.0,
                  "P6 SEPTUM: PLY VARIANT ONLY. BASELINE IS 1.0mm ALUMINIUM, SAME OUTLINE.",
                  "NOTE")
    s += dxf_footer()
    open(path, "w").write(s)


# ---------------------------------------------------------------------------
# DXF 2 — absorber cutting plan
# ---------------------------------------------------------------------------

def absorber_piece(x0, y0):
    """Closed rectangular outline of one absorber blank.

    The blank matches the 280 x 160 board.  The J1 clearance hole is a separate
    CIRCLE entity -- a hole cannot be part of the same closed polyline.
    """
    return [(x0, y0), (x0 + ABS_PC_X, y0),
            (x0 + ABS_PC_X, y0 + ABS_PC_Y), (x0, y0 + ABS_PC_Y)]


def absorber_relief(x0, y0):
    """(cx, cy, d) of the J1 clearance hole in a blank placed at (x0, y0).

    The blank is laid on the board with its own local origin at the board's, so
    the hole sits over J1 at board-local (140, 12).
    """
    return (x0 + J1_LOCAL[0], y0 + J1_LOCAL[1], ABS_RELIEF_D)


def absorber_nest() -> list:
    """(label, x0, y0) for the six blanks that fit on one 610 x 610 sheet."""
    cols = [10.0, 10.0 + ABS_PC_X + 20.0]
    rows = [10.0, 10.0 + ABS_PC_Y + 10.0, 10.0 + 2 * (ABS_PC_Y + 10.0)]
    labels = ["A1 TX L1", "A2 TX L2", "A3 RX L1",
              "A4 RX L2", "S1 SPARE", "S2 SPARE"]
    nest = []
    i = 0
    for r in rows:
        for c in cols:
            nest.append((labels[i], c, r))
            i += 1
    return nest


def write_absorber_dxf(path: str) -> None:
    nest = absorber_nest()
    used = np.array([[c + ABS_PC_X, r + ABS_PC_Y] for _, c, r in nest])
    assert used[:, 0].max() <= ABS_SHEET and used[:, 1].max() <= ABS_SHEET, \
        "absorber nest exceeds the 610 x 610 sheet"

    s = dxf_header(0, 0, ABS_SHEET, ABS_SHEET)
    s += dxf_rect(0.0, 0.0, ABS_SHEET, ABS_SHEET, "NOTE")
    for lbl, x0, y0 in nest:
        s += dxf_polyline(absorber_piece(x0, y0))
        cx, cy, dia = absorber_relief(x0, y0)
        s += dxf_circle(cx, cy, dia)
        s += dxf_text(x0 + 6.0, y0 + 30.0, 9.0, lbl)
        s += dxf_text(x0 + 6.0, y0 + 46.0, 5.0,
                      "%gx%g  dia %g J1 relief at (%g, %g)"
                      % (ABS_PC_X, ABS_PC_Y, ABS_RELIEF_D, J1_LOCAL[0], J1_LOCAL[1]),
                      "NOTE")

    s += dxf_text(6.0, ABS_SHEET - 16.0, 10.0,
                  "GPR-1 POD %s  ABSORBER  ECCOSORB LS-26  6.35mm  %s  mm  1:1"
                  % (POD, DRAWING_DATE))
    s += dxf_text(6.0, ABS_SHEET - 30.0, 6.0,
                  "ONE 610x610 SHEET PER POD. A1-A4 USED, S1-S2 SPARE.", "NOTE")
    s += dxf_text(6.0, ABS_SHEET - 40.0, 6.0,
                  "J1 RELIEF SIDE FACES OUTBOARD. CUT WITH A LONG SHARP BLADE.", "NOTE")
    s += dxf_footer()
    open(path, "w").write(s)


# ---------------------------------------------------------------------------
# DXF validator
# ---------------------------------------------------------------------------

def validate_dxf(path: str) -> dict:
    """Read a DXF back and check it is structurally sound.

    Checks: balanced (group code, value) pairs, integer group codes, balanced
    SECTION/ENDSEC with a terminating EOF, and that every POLYLINE is closed
    (flag 70 bit 1 set), carries at least three VERTEX entities and is
    terminated by a SEQEND.
    """
    res = {"file": os.path.basename(path), "ok": True, "errors": [],
           "polylines": 0, "vertices": 0, "text": 0, "circles": 0,
           "lines": 0, "open_polylines": 0}

    raw = open(path, "r").read().split("\n")
    if raw and raw[-1] == "":
        raw.pop()
    if len(raw) % 2 != 0:
        res["errors"].append("odd number of lines (%d): group codes unbalanced" % len(raw))
        res["ok"] = False
        return res

    pairs = []
    for i in range(0, len(raw), 2):
        code = raw[i].strip()
        try:
            pairs.append((int(code), raw[i + 1]))
        except ValueError:
            res["errors"].append("line %d: group code %r is not an integer" % (i + 1, code))
            res["ok"] = False
            return res

    depth = 0
    saw_eof = False
    cur = None          # (n_vertices, closed_flag, seen_seqend)
    for idx, (code, val) in enumerate(pairs):
        if code != 0:
            if cur is not None and code == 70 and cur[1] is None:
                cur[1] = int(val)
            continue
        v = val.strip()
        if v == "SECTION":
            depth += 1
        elif v == "ENDSEC":
            depth -= 1
            if depth < 0:
                res["errors"].append("ENDSEC without SECTION at pair %d" % idx)
        elif v == "EOF":
            saw_eof = True
        elif v == "POLYLINE":
            if cur is not None:
                res["errors"].append("POLYLINE %d not terminated by SEQEND" % res["polylines"])
            res["polylines"] += 1
            cur = [0, None, False]
        elif v == "VERTEX":
            res["vertices"] += 1
            if cur is None:
                res["errors"].append("VERTEX outside a POLYLINE at pair %d" % idx)
            else:
                cur[0] += 1
        elif v == "SEQEND":
            if cur is None:
                res["errors"].append("SEQEND without POLYLINE at pair %d" % idx)
            else:
                if cur[0] < 3:
                    res["errors"].append("POLYLINE %d has only %d vertices"
                                         % (res["polylines"], cur[0]))
                if cur[1] is None or not (cur[1] & 1):
                    res["open_polylines"] += 1
                    res["errors"].append("POLYLINE %d is not closed (70=%s)"
                                         % (res["polylines"], cur[1]))
                cur = None
        elif v == "TEXT":
            res["text"] += 1
        elif v == "CIRCLE":
            res["circles"] += 1
        elif v == "LINE":
            res["lines"] += 1

    if cur is not None:
        res["errors"].append("file ends inside a POLYLINE")
    if depth != 0:
        res["errors"].append("SECTION/ENDSEC unbalanced, depth %d at end" % depth)
    if not saw_eof:
        res["errors"].append("no EOF marker")
    res["ok"] = not res["errors"]
    return res


# ---------------------------------------------------------------------------
# SVG assembly drawing
# ---------------------------------------------------------------------------

A3_W, A3_H = 420.0, 297.0
THIN, MED, THICK = 0.18, 0.35, 0.6
FS_DIM, FS_LBL, FS_HEAD = 2.4, 3.0, 4.2


class SVG:
    def __init__(self):
        self.b = []

    def add(self, s):
        self.b.append(s)

    def line(self, x0, y0, x1, y1, w=THIN, colour="#000", dash=None):
        d = ' stroke-dasharray="%s"' % dash if dash else ""
        self.add('<line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="%s" '
                 'stroke-width="%.3f"%s/>' % (x0, y0, x1, y1, colour, w, d))

    def rect(self, x, y, w, h, sw=MED, fill="none", colour="#000", dash=None):
        d = ' stroke-dasharray="%s"' % dash if dash else ""
        self.add('<rect x="%.3f" y="%.3f" width="%.3f" height="%.3f" fill="%s" '
                 'stroke="%s" stroke-width="%.3f"%s/>' % (x, y, w, h, fill, colour, sw, d))

    def poly(self, pts, sw=MED, fill="none", colour="#000", dash=None):
        d = ' stroke-dasharray="%s"' % dash if dash else ""
        p = " ".join("%.3f,%.3f" % q for q in pts)
        self.add('<polygon points="%s" fill="%s" stroke="%s" stroke-width="%.3f"%s/>'
                 % (p, fill, colour, sw, d))

    def circle(self, cx, cy, r, sw=THIN, fill="none", colour="#000", dash=None):
        d = ' stroke-dasharray="%s"' % dash if dash else ""
        self.add('<circle cx="%.3f" cy="%.3f" r="%.3f" fill="%s" stroke="%s" '
                 'stroke-width="%.3f"%s/>' % (cx, cy, r, fill, colour, sw, d))

    def text(self, x, y, s, size=FS_LBL, anchor="start", colour="#000",
             weight="normal", rot=None, family="Helvetica, Arial, sans-serif"):
        t = ('<text x="%.3f" y="%.3f" font-family="%s" font-size="%.2f" fill="%s" '
             'text-anchor="%s" font-weight="%s"'
             % (x, y, family, size, colour, anchor, weight))
        if rot is not None:
            t += ' transform="rotate(%.2f %.3f %.3f)"' % (rot, x, y)
        t += ">%s</text>" % _esc(s)
        self.add(t)

    def render(self) -> str:
        head = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<svg xmlns="http://www.w3.org/2000/svg" version="1.1" '
                'width="%gmm" height="%gmm" viewBox="0 0 %g %g">\n' % (A3_W, A3_H, A3_W, A3_H))
        defs = """<defs>
  <marker id="ar" markerWidth="2.8" markerHeight="2.0" refX="2.6" refY="0.8"
          orient="auto" markerUnits="userSpaceOnUse">
    <path d="M0,0 L2.7,0.8 L0,1.6 z" fill="#000"/>
  </marker>
  <pattern id="ply" width="2.2" height="2.2" patternTransform="rotate(45)"
           patternUnits="userSpaceOnUse">
    <line x1="0" y1="0" x2="0" y2="2.2" stroke="#000" stroke-width="0.14"/>
  </pattern>
  <pattern id="absorb" width="1.8" height="1.8" patternUnits="userSpaceOnUse">
    <rect width="1.8" height="1.8" fill="#e8e8e8"/>
    <circle cx="0.9" cy="0.9" r="0.28" fill="#555"/>
  </pattern>
  <pattern id="skid" width="2.0" height="2.0" patternTransform="rotate(-45)"
           patternUnits="userSpaceOnUse">
    <line x1="0" y1="0" x2="0" y2="2.0" stroke="#000" stroke-width="0.12"/>
  </pattern>
</defs>
"""
        return head + defs + "\n".join(self.b) + "\n</svg>\n"


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def dim_h(svg, x0, x1, y, txt, size=FS_DIM, off=1.2, ext=None, flip=False):
    """Horizontal linear dimension between x0 and x1 on line y."""
    svg.line(x0, y, x1, y, THIN)
    svg.add('<line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000" '
            'stroke-width="%.3f" marker-end="url(#ar)"/>'
            % (x0 + (x1 - x0) * 0.5, y, x1, y, THIN))
    svg.add('<line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000" '
            'stroke-width="%.3f" marker-end="url(#ar)"/>'
            % (x0 + (x1 - x0) * 0.5, y, x0, y, THIN))
    if ext:
        svg.line(x0, ext[0], x0, ext[1], THIN)
        svg.line(x1, ext[0], x1, ext[1], THIN)
    ty = y - off if not flip else y + off + size * 0.8
    svg.text((x0 + x1) / 2.0, ty, txt, size, "middle")


def dim_v(svg, y0, y1, x, txt, size=FS_DIM, off=1.1, ext=None, right=True):
    """Vertical linear dimension between y0 and y1 on line x."""
    svg.line(x, y0, x, y1, THIN)
    svg.add('<line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000" '
            'stroke-width="%.3f" marker-end="url(#ar)"/>'
            % (x, (y0 + y1) / 2.0, x, y1, THIN))
    svg.add('<line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000" '
            'stroke-width="%.3f" marker-end="url(#ar)"/>'
            % (x, (y0 + y1) / 2.0, x, y0, THIN))
    if ext:
        svg.line(ext[0], y0, ext[1], y0, THIN)
        svg.line(ext[0], y1, ext[1], y1, THIN)
    tx = x - off if right else x + off
    svg.text(tx, (y0 + y1) / 2.0, txt, size, "middle", rot=-90)


def leader(svg, x0, y0, x1, y1, txt, size=FS_DIM, anchor="start", dx=1.0):
    svg.add('<line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000" '
            'stroke-width="%.3f" marker-end="url(#ar)"/>' % (x1, y1, x0, y0, THIN))
    svg.text(x1 + (dx if anchor == "start" else -dx), y1 + size * 0.35, txt, size, anchor)


def build_svg() -> str:
    svg = SVG()

    # ---- frame ------------------------------------------------------------
    svg.rect(8, 8, A3_W - 16, A3_H - 16, 0.5)
    svg.rect(10, 10, A3_W - 20, A3_H - 20, THIN)

    # =======================================================================
    # VIEW 1 — PLAN, 1:2.5
    # =======================================================================
    S1 = 1.0 / 3.0
    PCX, PCY = 90.0, 112.0           # paper position of the cavity origin
    ACOL = 154.0                     # paper x of the annotation column, right of the plan

    def px(x):                        # cavity X -> paper x
        return PCX + x * S1

    def py(y):                        # cavity Y -> paper y (+Y up the page)
        return PCY - y * S1

    def prect(x0, y0, x1, y1, **kw):
        svg.rect(px(min(x0, x1)), py(max(y0, y1)),
                 abs(x1 - x0) * S1, abs(y1 - y0) * S1, **kw)

    svg.text(px(0), py(SKID_Y / 2.0) - 17.0,
             "PLAN  —  skid plate removed, viewed from the ground face",
             FS_HEAD, "middle", weight="bold")
    svg.text(px(0), py(SKID_Y / 2.0) - 12.0,
             "scale 1:3   +X = dipole axis, +Y across, origin at cavity centre",
             FS_DIM, "middle")

    # external cleats / skid-plate footprint
    prect(-SKID_X / 2, -SKID_Y / 2, SKID_X / 2, SKID_Y / 2, sw=THIN, dash="3,1.5")
    # plywood box outer, walls hatched
    prect(-BOX_X / 2, -BOX_Y / 2, BOX_X / 2, BOX_Y / 2, sw=MED, fill="url(#ply)")
    # cavity clear
    prect(-CAV_X / 2, -CAV_Y / 2, CAV_X / 2, CAV_Y / 2, sw=MED, fill="#fff")

    # absorber footprint, one per element (behind the boards)
    for (bx0, by0, bx1, by1) in (TX_BOARD, RX_BOARD):
        prect(bx0, by0, bx1, by1, sw=THIN, fill="url(#absorb)", dash="1.2,1.2")

    # element boards and bow-tie copper
    for (bx0, by0, bx1, by1), yc in ((TX_BOARD, YC_TX), (RX_BOARD, YC_RX)):
        prect(bx0, by0, bx1, by1, sw=MED, fill="none")
        for sgn in (-1.0, 1.0):
            svg.poly([(px(sgn * APEX_X), py(yc)),
                      (px(sgn * TIP_X), py(yc - HALF_ARM_W)),
                      (px(sgn * TIP_X), py(yc + HALF_ARM_W))],
                     sw=THIN, fill="#f0b9a8")

    # septum, unbroken: no coax crosses it
    svg.rect(px(-SEPT_X / 2), py(SEPT_T / 2), SEPT_X * S1, max(SEPT_T * S1, 0.55),
             sw=THICK, fill="#000")

    # J1 bodies (they overhang the board edge in-plane) and cable routes
    # J1 vertical jacks: on the board, body pointing +Z out of the page
    for (jx, jy) in (TX_J1, RX_J1):
        svg.circle(px(jx), py(jy), ABS_RELIEF_D * S1 / 2, THIN, dash="1.5,1")
        svg.circle(px(jx), py(jy), J1_BODY_D * S1 / 2, MED, fill="#fff")
    for (cgx, cgy) in GLANDS:
        svg.circle(px(cgx), py(cgy), GLAND_D * S1 / 2, MED, dash="2,1")
    svg.rect(px(IDB_X), py(IDB_Y + IDB_H), IDB_W * S1, IDB_H * S1, THIN, dash="2,1")
    svg.text(px(IDB_X + IDB_W / 2), py(IDB_Y + IDB_H / 2) + 1.0, "ID BD", 2.2, "middle")
    for route, (cgx, cgy) in (
            ([TX_J1, (60.0, YC_TX - PCB_Y / 2 - WALL_CLEAR / 2)], GLANDS[0]),
            ([RX_J1, (60.0, YC_RX + PCB_Y / 2 + WALL_CLEAR / 2)], GLANDS[1])):
        pts = " ".join("%.3f,%.3f" % (px(a), py(b)) for a, b in route)
        pts += " %.3f,%.3f" % (px(cgx), py(cgy))
        svg.add('<polyline points="%s" fill="none" stroke="#0a6" stroke-width="%.3f" '
                'stroke-dasharray="2,1.4"/>' % (pts, 0.28))

    # nylon spacer positions
    for (mx, my) in MOUNTS:
        svg.circle(px(mx), py(my), MOUNT_D * S1 / 2 + 0.35, THIN)

    # labels
    svg.text(px(0), py(YC_TX) - 13.0, "Tx ELEMENT", 3.2, "middle", weight="bold")
    svg.text(px(0), py(YC_RX) - 13.0, "Rx ELEMENT", 3.2, "middle", weight="bold")

    # Annotation column to the right of the plan, one leader per callout.
    ann = [
        (px(RX_J1[0]), py(RX_J1[1]), 52.0,
         ["J1 vertical SMA jack at board (140, 12), FITTED",
          "FROM THE BACK so the body points +Z, into the",
          "cavity. Nothing overhangs the board outline."]),
        (px(100.0), py(RX_BOARD[1] + 144.0), 70.0,
         ["M3 nylon spacer, 4 per element,", "board holes (100/180, 16/144)"]),
        (px(CAV_X / 2), py(70.0), 86.0,
         ["cavity wall 6 mm birch ply,", "foil lined on the inside face"]),
        (px(SEPT_X / 2), py(0.0), 102.0,
         ["SEPTUM 1.0 mm aluminium, full height, unbroken;",
          "bonded to the lining on all 3 buried edges"]),
        (px(60.0), py(YC_RX - HALF_ARM_W), 120.0,
         ["%g channel between boards: board edge %g and" % (SEPT_CHANNEL, SEPT_CHANNEL / 2),
          "copper %.1f clear of the septum face" % (abs(YC_RX - HALF_ARM_W) - SEPT_T / 2)]),
        (px(GLANDS[1][0]), py(GLANDS[1][1]), 140.0,
         ["M20 gland per cavity half (hidden in the back",
          "panel): no coax crosses the septum"]),
        (px(0), py(YC_TX), 158.0,
         ["Tx and Rx are the SAME board; Rx is fitted",
          "rotated 180 deg about Z. Dipole axis unchanged,",
          "so the two remain co-polarised."]),
        (px(IDB_X + IDB_W / 2), py(IDB_Y + IDB_H / 2), 178.0,
         ["ID board on the inside of the back panel"]),
    ]
    for ax, ay, ty, lines in ann:
        svg.add('<line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000" '
                'stroke-width="%.3f" marker-end="url(#ar)"/>' % (ACOL - 1.5, ty, ax, ay, THIN))
        svg.line(ACOL - 1.5, ty, ACOL, ty, THIN)
        for i, t in enumerate(lines):
            svg.text(ACOL + 1.0, ty + 0.8 + i * 3.1, t, 2.2)

    # section line A-A at X = +70, arrows pointing in the viewing direction (+X)
    sa_x = px(70.0)
    for ytop, ybot in ((py(SKID_Y / 2) - 6.5, py(SKID_Y / 2) + 4),
                       (py(-SKID_Y / 2) - 4, py(-SKID_Y / 2) + 6.5)):
        svg.line(sa_x, ytop, sa_x, ybot, 0.45)
    svg.line(sa_x, py(SKID_Y / 2) + 4, sa_x, py(-SKID_Y / 2) - 4, 0.25, dash="6,2,1.2,2")
    for yy in (py(SKID_Y / 2) - 6.5, py(-SKID_Y / 2) + 6.5):
        svg.add('<line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000" '
                'stroke-width="0.45" marker-end="url(#ar)"/>' % (sa_x, yy, sa_x + 7.0, yy))
        svg.text(sa_x + 8.5, yy + 1.0, "A", 3.0, weight="bold")

    # plan dimensions.  py() inverts Y, so "+" on a paper y moves DOWN the page.
    ybase = py(-SKID_Y / 2)
    dim_h(svg, px(-CAV_X / 2), px(CAV_X / 2), ybase + 12,
          "%g cavity X" % CAV_X, ext=(py(-CAV_Y / 2), ybase + 13), flip=True)
    dim_h(svg, px(-BOX_X / 2), px(BOX_X / 2), ybase + 18,
          "%g box outer" % BOX_X, ext=(py(-BOX_Y / 2), ybase + 19), flip=True)
    dim_h(svg, px(-SKID_X / 2), px(SKID_X / 2), ybase + 24,
          "%g skid plate, over cleats" % SKID_X, ext=(ybase, ybase + 25), flip=True)
    dim_h(svg, px(-TIP_X), px(TIP_X), py(YC_RX) + 4, "%g tip to tip" % TIP_TO_TIP)
    dim_h(svg, px(-TIP_X), px(TIP_X), py(YC_TX) + 4, "%g tip to tip" % TIP_TO_TIP)
    dim_v(svg, py(CAV_Y / 2), py(-CAV_Y / 2), px(-SKID_X / 2) - 10,
          "%g cavity Y" % CAV_Y, ext=(px(-CAV_X / 2), px(-SKID_X / 2) - 11))
    dim_v(svg, py(SKID_Y / 2), py(-SKID_Y / 2), px(-SKID_X / 2) - 18,
          "%g over cleats" % SKID_Y, ext=(px(-SKID_X / 2), px(-SKID_X / 2) - 19))
    dim_v(svg, py(YC_RX), py(YC_TX), px(-SKID_X / 2) - 3, "%g element pitch" % ELEM_PITCH)
    dim_v(svg, py(RX_BOARD[3]), py(RX_BOARD[1]), px(TIP_X) + 5, "%g board Y" % PCB_Y)

    # =======================================================================
    # VIEW 2 — SECTION A-A, 1:2.5
    # =======================================================================
    SEC_X = 302.0                  # paper x of cavity Y = 0
    SEC_Y = 78.0                   # paper y of Z = 0 (ground face)

    def sx(y):                     # cavity Y -> paper x
        return SEC_X + y * S1

    def sy(z):                     # stack Z -> paper y (+Z up the page)
        return SEC_Y - z * S1

    def srect(y0, z0, y1, z1, **kw):
        svg.rect(sx(min(y0, y1)), sy(max(z0, z1)),
                 abs(y1 - y0) * S1, abs(z1 - z0) * S1, **kw)

    svg.text(SEC_X, 30.0, "SECTION A–A   (plane X = +70, viewed towards +X)",
             FS_HEAD, "middle", weight="bold")
    svg.text(SEC_X, 35.0, "scale 1:2.5   +Y to the right, +Z up the page",
             FS_DIM, "middle")

    srect(-SKID_X / 2, Z_SKID_0, SKID_X / 2, Z_SKID_1, sw=MED, fill="url(#skid)")
    for s_ in (-1.0, 1.0):
        srect(s_ * BOX_Y / 2, Z_SKID_1, s_ * SKID_Y / 2, Z_SKID_1 + CLEAT,
              sw=MED, fill="url(#ply)")
        srect(s_ * CAV_Y / 2, Z_SKID_1, s_ * BOX_Y / 2, Z_BACK_0, sw=MED, fill="url(#ply)")
    srect(-BOX_Y / 2, Z_BACK_0, BOX_Y / 2, Z_BACK_1, sw=MED, fill="url(#ply)")
    srect(-SEPT_T / 2, Z_SKID_1, SEPT_T / 2, Z_BACK_0, sw=THICK, fill="#000")
    for (bx0, by0, bx1, by1) in (TX_BOARD, RX_BOARD):
        srect(by0, Z_PCB_0, by1, Z_PCB_1, sw=MED, fill="#2a6f3a")
        srect(by0, Z_PCB_1, by1, Z_ABS_1, sw=THIN, fill="url(#absorb)")
        srect(by0, Z_ABS_1, by1, Z_ABS_2, sw=THIN, fill="url(#absorb)")
        svg.line(sx(by0), sy(Z_PCB_0), sx(by1), sy(Z_PCB_0), 0.5, "#b35")

    # J1 and a mated straight plug, both halves.  A-A is at X = +70, clear of
    # J1 at X = 0, so these are projected in for the envelope check.
    for (jx, jy) in (TX_J1, RX_J1):
        srect(jy - J1_BODY_D / 2, Z_PCB_1, jy + J1_BODY_D / 2, Z_J1_TOP,
              sw=THIN, fill="#bbb", dash="1.5,1")
        srect(jy - 4.5, Z_J1_TOP, jy + 4.5, Z_PLUG_TOP,
              sw=THIN, fill="none", dash="1.5,1")

    # foil lining, shown as a heavy line round the cavity
    lin = [(-CAV_Y / 2, Z_SKID_1), (-CAV_Y / 2, Z_BACK_0),
           (CAV_Y / 2, Z_BACK_0), (CAV_Y / 2, Z_SKID_1)]
    svg.add('<polyline points="%s" fill="none" stroke="#c60" stroke-width="0.7"/>'
            % " ".join("%.3f,%.3f" % (sx(a), sy(b)) for a, b in lin))
    leader(svg, sx(-CAV_Y / 2), sy(45), sx(-SKID_Y / 2) - 4, sy(62),
           "Al foil lining, all faces", 2.2, "end", 0.5)

    # sy() inverts Z, so "+" on a paper y moves DOWN the page, below the view.
    zbase = sy(Z_SKID_0)
    dim_h(svg, sx(-CAV_Y / 2), sx(CAV_Y / 2), zbase + 7, "%g cavity Y" % CAV_Y,
          ext=(zbase, zbase + 8), flip=True)
    dim_h(svg, sx(RX_BOARD[1]), sx(RX_BOARD[3]), zbase + 14, "%g board" % PCB_Y, flip=True)
    dim_h(svg, sx(-SKID_Y / 2), sx(SKID_Y / 2), zbase + 21, "%g over cleats" % SKID_Y,
          ext=(zbase, zbase + 22), flip=True)
    dim_v(svg, sy(Z_SKID_1), sy(Z_BACK_0), sx(SKID_Y / 2) + 7, "%g cavity Z" % CAV_Z)
    dim_v(svg, sy(Z_SKID_0), sy(Z_BACK_1), sx(SKID_Y / 2) + 14, "%g overall" % Z_BACK_1)
    svg.text(sx(0), zbase + 29.0,
             "septum is unbroken: one cable gland per half, so no coax crosses it. "
             "J1 and plug projected from X = 0.", 2.2, "middle")

    # =======================================================================
    # VIEW 3 — DETAIL B, stack, 1:1
    # =======================================================================
    DX, DY = 250.0, 214.0          # paper x of the strip left edge, paper y of Z = 0
    DW = 46.0

    def dy(z):
        return DY - z

    svg.text(DX + DW / 2, 121.0, "DETAIL B  —  stack, scale 1:1",
             FS_HEAD, "middle", weight="bold")
    svg.text(DX + DW / 2, 125.6, "running Z from the ground face of the skid plate",
             FS_DIM, "middle")

    layers = [
        (Z_SKID_0, Z_SKID_1, "url(#skid)", "3.0  skid plate, HDPE / UHMW-PE"),
        (Z_SKID_1, Z_PCB_0, "#fff", "8.0  air gap, M3 nylon spacers"),
        (Z_PCB_0, Z_PCB_1, "#2a6f3a", "1.6  element PCB, Cu to the ground"),
        (Z_PCB_1, Z_ABS_1, "url(#absorb)", "6.35 absorber layer 1"),
        (Z_ABS_1, Z_ABS_2, "url(#absorb)", "6.35 absorber layer 2"),
        (Z_ABS_2, Z_BACK_0, "#fff", "%.1f air" % Z_AIR_REAR),
        (Z_BACK_0, Z_BACK_1, "url(#ply)", "6.0  plywood back panel"),
    ]
    for z0, z1, fill, lbl in layers:
        svg.rect(DX, dy(z1), DW, z1 - z0, MED, fill=fill)
        svg.text(DX - 2.0, dy((z0 + z1) / 2.0) + 0.9, lbl, 2.35, "end")
    svg.line(DX, dy(Z_PCB_0), DX + DW, dy(Z_PCB_0), 0.6, "#b35")
    svg.rect(DX + 14.0, dy(Z_PCB_0), 6.0, AIR_GAP, THIN, fill="#ddd")
    svg.text(DX + 17.0, dy(Z_SKID_1) - 2.6, "M3 nylon", 2.0, "middle")

    # Running Z chain.  Z = 11.00 and 12.60 are only 1.6 mm apart at 1:1, so the
    # leaders for tightly spaced faces are kinked out to separate the text.
    # J1 and a mated straight plug, standing in the dead air
    jx0 = DX + DW / 2.0 - J1_BODY_D / 2.0
    svg.rect(jx0, dy(Z_J1_TOP), J1_BODY_D, J1_H, MED, fill="#bbb")
    svg.rect(DX + DW / 2.0 - 4.5, dy(Z_PLUG_TOP), 9.0, J1_PLUG_H, THIN,
             fill="none", dash="1.5,1")
    svg.rect(DX + DW / 2.0 - ABS_RELIEF_D / 2.0, dy(Z_ABS_2), ABS_RELIEF_D,
             Z_ABS_2 - Z_PCB_1, THIN, fill="#fff", dash="1,1")
    svg.text(DX + DW / 2.0, dy(Z_PLUG_TOP) - 1.5, "mated plug", 2.0, "middle")
    for i, t in enumerate([
            "J1 vertical SMA jack at board (140, 12),",
            "fitted from the BACK so the body points +Z.",
            "dia %g relief through both absorber layers," % ABS_RELIEF_D,
            "sized for the plug coupling nut.",
            "Nut finishes %.1f below the absorber face," % (Z_ABS_2 - Z_J1_TOP),
            "so it can be reached to mate after bonding."]):
        svg.text(DX + DW + 13.0, 150.0 + i * 3.4, t, 2.2)
    svg.add('<line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000" '
            'stroke-width="%.3f" marker-end="url(#ar)"/>'
            % (DX + DW + 3.0, dy(Z_PLUG_TOP), DX + DW + 3.0, dy(Z_BACK_0), THIN))
    svg.text(DX + 3.0, dy((Z_PLUG_TOP + Z_BACK_0) / 2.0) + 0.9,
             "%.1f clear above the plug" % Z_PLUG_CLEAR, 2.3)

    zs = [Z_SKID_0, Z_SKID_1, Z_PCB_0, Z_PCB_1, Z_ABS_1, Z_ABS_2,
          Z_J1_TOP, Z_PLUG_TOP, Z_BACK_0, Z_BACK_1]
    xr = DX + DW + 12.0
    prev_ty = None
    for z in zs:
        ty = dy(z)
        if prev_ty is not None and prev_ty - ty < 3.2:
            ty = prev_ty - 3.2
        svg.line(DX + DW, dy(z), xr - 3.0, dy(z), THIN)
        svg.line(xr - 3.0, dy(z), xr, ty, THIN)
        svg.text(xr + 1.0, ty + 0.85, "Z = %.2f" % z, 2.3)
        prev_ty = ty
    svg.add('<line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke="#000" '
            'stroke-width="%.3f" marker-end="url(#ar)"/>'
            % (DX + DW + 3.0, dy(Z_BACK_1), DX + DW + 3.0, dy(Z_SKID_0), THIN))
    svg.text(DX - 2.0, dy(Z_BACK_1) - 3.0, "ground face at Z = 0", 2.2, "end")

    # =======================================================================
    # NOTES
    # =======================================================================
    nx, ny = 16.0, 220.0
    svg.text(nx, ny, "NOTES", FS_LBL, weight="bold")
    notes = [
        "1  All dimensions in millimetres. Do not scale from the drawing; it is generated by cad/gen_cavity.py.",
        "2  Cavity 300 (X) x 355 (Y) x 70 (Z) clear, from 6 mm birch plywood, fully lined inside with overlapping",
        "   self-adhesive aluminium foil tape. Overlap every seam by at least 20 mm; the overlap is the RF bond.",
        "3  Septum is 1.0 mm aluminium at Y = 0, full X and Z, unbroken, bonded to the lining on all three buried",
        "   edges. It sits in the 15 mm channel between the boards: 7.0 to each board edge, 9.6 to the nearest copper.",
        "4  Element boards are 280 x 160 as fabricated (element.kicad_pcb). Nothing overhangs the outline.",
        "5  J1 is a vertical SMA jack at board (140, 12), FITTED FROM THE BACK (B.Cu) so the body points +Z into the",
        "   cavity. Fitted from the ground side it fouls the skid plate. Jack 10 tall, mated plug 15 more; 35.4 clear",
        "   to the back panel, so a right-angle plug is optional, not required.",
        "6  Tx and Rx are the same board. The Rx is fitted rotated 180 deg about Z so both J1 sit outboard. The",
        "   dipole axis is unchanged by that rotation, so the two elements stay co-polarised. Do not \"correct\" it.",
        "7  One M20 gland per cavity half. No coax crosses the septum; the septum has no holes in it.",
        "8  Absorber is 2 x 6.35 mm Eccosorb LS-26 on the back of each element, 280 x 160, with a dia 18 clearance",
        "   hole through both layers over J1. The hole is sized for the plug coupling nut, not the jack body.",
        "9  Nylon M3 hardware only inside the cavity. No steel fastener within 150 mm of either element.",
        "10 Skid plate is 3 mm HDPE; outer face is the ground-contact wear face. Countersink all skid screws flush.",
        "   The septum bears on its inner face at Y = 0 and stiffens it; cut the septum height to +/-0.3.",
    ]
    for i, t in enumerate(notes):
        svg.text(nx, ny + 4.6 + i * 3.35, t, 2.25)

    # =======================================================================
    # TITLE BLOCK
    # =======================================================================
    tx, ty, tw, th = 255.0, 238.0, 150.0, 49.0
    svg.rect(tx, ty, tw, th, 0.5)
    for yy in (ty + 9.0, ty + 18.0, ty + 27.0, ty + 36.0):
        svg.line(tx, yy, tx + tw, yy, THIN)
    for xx in (tx + 52.0, tx + 100.0):
        svg.line(xx, ty + 9.0, xx, ty + th, THIN)
    svg.text(tx + 3.0, ty + 6.5, "GPR-1  ANTENNA POD %s  —  CAVITY ASSEMBLY" % POD,
             FS_HEAD, weight="bold")
    cells = [
        (tx + 3.0, ty + 15.5, "DRAWING", DRAWING_NO),
        (tx + 55.0, ty + 15.5, "DATE", DRAWING_DATE),
        (tx + 103.0, ty + 15.5, "UNITS", "mm"),
        (tx + 3.0, ty + 24.5, "SCALE", "as noted: plan 1:3, section 1:2.5, detail 1:1"),
        (tx + 3.0, ty + 33.5, "SHEET SIZE", "A3 (420 x 297) — print at 100 %, no fit-to-page"),
        (tx + 3.0, ty + 42.5, "PROJECTION", "first angle"),
        (tx + 55.0, ty + 42.5, "TOLERANCE", "+/-0.5 wood, +/-0.2 machined"),
    ]
    for cx, cy, k, v in cells:
        svg.text(cx, cy - 3.4, k, 2.0, colour="#666")
        svg.text(cx, cy, v, 2.6)
    svg.text(tx + 103.0, ty + 21.1, "REV", 2.0, colour="#666")
    svg.text(tx + 103.0, ty + 24.5, "A  first issue", 2.6)
    svg.text(tx + 103.0, ty + 30.1, "SOURCE", 2.0, colour="#666")
    svg.text(tx + 103.0, ty + 33.5, "cad/gen_cavity.py", 2.6)

    return svg.render()


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def report_geometry() -> None:
    cl = clearances()
    print("Cavity %g x %g x %g, box outer %g x %g, skid %g x %g, pod %g thick"
          % (CAV_X, CAV_Y, CAV_Z, BOX_X, BOX_Y, SKID_X, SKID_Y, Z_BACK_1))
    print("Stack Z: skid %.2f-%.2f | air %.2f-%.2f | PCB %.2f-%.2f | abs %.2f-%.2f "
          "| air %.2f-%.2f | back %.2f-%.2f"
          % (Z_SKID_0, Z_SKID_1, Z_SKID_1, Z_PCB_0, Z_PCB_0, Z_PCB_1,
             Z_PCB_1, Z_ABS_2, Z_ABS_2, Z_BACK_0, Z_BACK_0, Z_BACK_1))
    print("Cavity depth check: %.2f (target %.2f)" % (Z_BACK_0 - Z_SKID_1, CAV_Z))
    for k, v in cl.items():
        print("  %-24s %+7.2f" % (k, v))
    n_fit = len(absorber_nest())
    print("Absorber: piece %g x %g, %d needed, %d blanks per %g x %g sheet -> %d sheet(s)"
          % (ABS_PC_X, ABS_PC_Y, ABS_N_PIECES, n_fit, ABS_SHEET, ABS_SHEET,
             math.ceil(ABS_N_PIECES / n_fit)))
    bad = [k for k, v in cl.items() if v < 0]
    print("Clearance check: %s" % ("ALL POSITIVE" if not bad else "NEGATIVE: %s" % bad))


def main(argv) -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    svg_path = os.path.join(here, "cavity_assembly.svg")
    ply_path = os.path.join(here, "cavity_panels.dxf")
    abs_path = os.path.join(here, "absorber_cuts.dxf")

    if "--check" not in argv:
        open(svg_path, "w").write(build_svg())
        write_panels_dxf(ply_path)
        write_absorber_dxf(abs_path)
        print("wrote %s" % svg_path)
        print("wrote %s" % ply_path)
        print("wrote %s" % abs_path)
        print()
        report_geometry()
        print()

    rc = 0
    for p in (ply_path, abs_path):
        r = validate_dxf(p)
        print("DXF CHECK %-20s %s  polylines=%d (open=%d) vertices=%d text=%d "
              "circles=%d lines=%d"
              % (r["file"], "PASS" if r["ok"] else "FAIL", r["polylines"],
                 r["open_polylines"], r["vertices"], r["text"], r["circles"], r["lines"]))
        for e in r["errors"]:
            print("    ! %s" % e)
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
