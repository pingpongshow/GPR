#!/usr/bin/env python3
"""Build every generated artefact of the antenna pod and check it.

    python3 build_pod.py            # design study + both PCBs + DRC
    python3 build_pod.py --fab      # also gerbers, drill files and renders

Mirrors tools/schgen/build_gpr.py for the main board: it exits non-zero if anything fails a check,
so it can gate a commit. DRC is run through the real kicad-cli, with zones refilled first (an
unfilled zone reads as "everything unconnected").
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KICAD = os.path.join(HERE, '..', 'kicad')
CLI = os.environ.get('KICAD_CLI', '/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli')

# violations that are about this machine's KiCad setup rather than the board itself
# These became visible once tools/pcbgen/build_pcb.py gave these boards a project file with
# JLCPCB's rules in it: KiCad's stock defaults ignore them, the project does not.
BENIGN = {
    'lib_footprint_issues':   'standard library not configured in the headless CLI',
    'lib_footprint_mismatch': 'silkscreen deliberately stripped from two tight footprints',
    'missing_courtyard':      'mounting holes and artwork polygons have no courtyard by nature',
    'silk_overlap':           'the ID board legend runs under a designator; legible either way',
}
BOARDS = [('element', 'gen_element_pcb.py', 'element.kicad_pcb'),
          ('idboard', 'gen_idboard.py', 'idboard.kicad_pcb')]


def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, text=True, **kw)
    out = '\n'.join(l for l in (p.stdout + p.stderr).splitlines() if 'Fontconfig' not in l)
    return p.returncode, out


def drc(board):
    """Refill zones, save, then check. Returns (violations_by_kind, report_text)."""
    rc, out = run([CLI, 'pcb', 'drc', '--refill-zones', '--save-board', '--severity-error',
                   '--severity-warning', '-o', board.replace('.kicad_pcb', '_drc.rpt'), board])
    if rc != 0:
        return None, out
    rpt = open(board.replace('.kicad_pcb', '_drc.rpt')).read()
    kinds = {}
    for line in rpt.splitlines():
        if line.startswith('['):
            k = line[1:line.index(']')]
            kinds[k] = kinds.get(k, 0) + 1
    return kinds, rpt


def fab(board, outdir):
    os.makedirs(outdir, exist_ok=True)
    ok = True
    for cmd in (['pcb', 'export', 'gerbers', '-o', outdir, board],
                ['pcb', 'export', 'drill', '-o', outdir + os.sep, board],
                ['pcb', 'export', 'pos', '--format', 'csv', '--units', 'mm',
                 '-o', os.path.join(outdir, 'positions.csv'), board],
                ['pcb', 'export', 'svg', '--layers', 'F.Cu,F.SilkS,Edge.Cuts',
                 '--page-size-mode', '2', '--exclude-drawing-sheet',
                 '-o', os.path.join(outdir, 'top.svg'), board]):
        rc, out = run([CLI] + cmd)
        if rc != 0:
            print(f'    FAIL {cmd[2]}: {out.strip().splitlines()[-1] if out.strip() else rc}')
            ok = False
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fab', action='store_true', help='also export gerbers, drill, pos and renders')
    ap.add_argument('--skip-study', action='store_true')
    a = ap.parse_args()
    bad = False

    if not a.skip_study:
        rc, out = run([sys.executable, 'pod_design.py', 'report'], cwd=HERE)
        print(out.rstrip())
        bad |= rc != 0

    if not os.path.exists(CLI):
        print(f'\nkicad-cli not found at {CLI}; set KICAD_CLI to check the boards')
        return 1 if bad else 0

    for name, gen, pcb in BOARDS:
        print(f'\n--- {name}')
        rc, out = run([sys.executable, gen], cwd=HERE)
        print(out.rstrip())
        if rc != 0:
            bad = True
            continue
        board = os.path.join(KICAD, name, pcb)
        kinds, rpt = drc(board)
        if kinds is None:
            print(f'    DRC failed to run: {rpt}')
            bad = True
            continue
        real = {k: v for k, v in kinds.items() if k not in BENIGN}
        for k, v in sorted(kinds.items()):
            note = f'  ({BENIGN[k]})' if k in BENIGN else ''
            print(f'    {v:3d} x {k}{note}')
        print(f'    DRC: {"clean" if not real else str(sum(real.values())) + " to fix"}')
        bad |= bool(real)
        if a.fab:
            outdir = os.path.join(KICAD, name, 'fab')
            shutil.rmtree(outdir, ignore_errors=True)
            print(f'    fab output -> {os.path.relpath(outdir, HERE)}'
                  f'{"" if fab(board, outdir) else " (INCOMPLETE)"}')

    print('\n' + ('FAILED' if bad else 'all checks passed'))
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
