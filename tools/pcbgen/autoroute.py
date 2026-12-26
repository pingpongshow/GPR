#!/usr/bin/env python3
"""Autoroute a board with Freerouting, without disturbing anything that was placed by hand.

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 \
        tools/pcbgen/autoroute.py [main|io|rtk|all] [--passes N] [--dry-run]

Has to run under **KiCad's own Python**, because the Specctra DSN export and SES import live in the
`pcbnew` module and nowhere else -- `kicad-cli` has no DSN subcommand.

The pipeline is: export .dsn -> Freerouting -> import .ses -> save. Three things about it are
deliberate:

* **Component positions are treated as sacred.** A Specctra session file *can* carry placement, and
  an importer is entitled to apply it. Every footprint's position, orientation and side is recorded
  before the export and compared after the import; if anything moved at all, the board is not
  saved and the run is reported as failed. The placement in these files was adjusted by hand and
  the router has no business touching it.
* **Single-threaded optimisation.** Freerouting itself warns that its multi-threaded optimiser
  "is broken and it is known to generate clearance violations", so `-mt 1` is not optional.
* **The original is copied aside first**, next to the board, before anything is written.

What this does *not* do is make the RF nets correct. See the notes at the end of the run.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
FREEROUTING = '/Applications/freerouting.app/Contents/MacOS/freerouting'
KICAD_CLI = '/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli'

BOARDS = {
    'main': ('hardware/GPR-main/GPR.kicad_pcb', 'GPR-1 main board'),
    'io':   ('hardware/GPR-IO/GPR-IO.kicad_pcb', 'GPR-1 I/O panel board'),
    'rtk':  ('hardware/GPR-RTK/GPR-RTK.kicad_pcb', 'GPR-1 RTK GNSS mezzanine'),
}

# Violations that are about this machine or about the stage we are at, not about the routing.
EXPECTED_DRC = {
    'lib_footprint_issues': 'the headless CLI has no library table configured',
    'lib_footprint_mismatch': 'ditto',
    'silk_over_copper': 'silk is tidied after routing',
    'silk_overlap': 'ditto',
    'silk_edge_clearance': 'ditto',
    'text_height': 'silk inside a library footprint below 1.0 mm',
    'missing_courtyard': 'mounting holes and fiducials have no courtyard by nature',
}

# Violations the autorouter is expected to leave behind, listed so the report separates "the
# router did something wrong" from "the router did what autorouters do and this needs a cleanup
# pass". None of these are acceptable on a finished board.
ROUTER_ARTEFACTS = {
    'track_width': 'Freerouting necked traces below the class width in tight escapes',
    'connection_width': 'ditto, seen from the zone-connection side',
    'isolated_copper': 'zone islands the refill could not reach; stitch or remove',
}


def snapshot(board):
    """Everything about a footprint the router must not change."""
    import pcbnew  # noqa: F401  (imported by the caller's interpreter)
    out = {}
    for f in board.GetFootprints():
        p = f.GetPosition()
        out[f.GetReference()] = [p.x, p.y, round(f.GetOrientationDegrees(), 4), bool(f.IsFlipped())]
    return out


def compare(before, after):
    moved = []
    for ref, b in before.items():
        a = after.get(ref)
        if a is None:
            moved.append(f'{ref}: disappeared')
        elif a != b:
            dx, dy = (a[0] - b[0]) / 1e6, (a[1] - b[1]) / 1e6
            bits = []
            if dx or dy:
                bits.append(f'moved {dx:+.3f}, {dy:+.3f} mm')
            if a[2] != b[2]:
                bits.append(f'rotated {b[2]} -> {a[2]}')
            if a[3] != b[3]:
                bits.append('flipped side')
            moved.append(f'{ref}: ' + ', '.join(bits))
    for ref in after:
        if ref not in before:
            moved.append(f'{ref}: appeared')
    return moved


def drc(pcb):
    """DRC with the copper zones refilled first.

    This is not optional after a SES import. The ground pours were filled against the *unrouted*
    board; every track the router then laid through them reads as a clearance violation until the
    fill is recomputed. On the mezzanine that alone was the difference between 486 violations and
    78 -- almost all of the first number was an artefact of stale fill, not of the routing.
    """
    if not os.path.exists(KICAD_CLI):
        return None, 'kicad-cli not found'
    rpt = pcb.replace('.kicad_pcb', '_drc.rpt')
    r = subprocess.run([KICAD_CLI, 'pcb', 'drc', '--refill-zones', '--save-board',
                        '--severity-error', '--severity-warning',
                        '-o', rpt, pcb], capture_output=True, text=True)
    if not os.path.exists(rpt):
        return None, (r.stdout + r.stderr)[-400:]
    kinds = {}
    for line in open(rpt):
        s = line.strip()
        if s.startswith('['):
            k = s[1:s.index(']')]
            kinds[k] = kinds.get(k, 0) + 1
    return kinds, rpt


def route(key, passes, threads, dry_run, workdir):
    import pcbnew
    rel, title = BOARDS[key]
    pcb = os.path.join(REPO, rel)
    print(f'\n=== {title}')
    print(f'  {rel}')

    board = pcbnew.LoadBoard(pcb)
    before = snapshot(board)
    n_before = len(board.GetTracks())
    print(f'  {len(before)} footprints, {n_before} track segments before')

    dsn = os.path.join(workdir, f'{key}.dsn')
    ses = os.path.join(workdir, f'{key}.ses')
    if not pcbnew.ExportSpecctraDSN(board, dsn):
        print('  FAILED: Specctra DSN export')
        return False
    print(f'  exported {os.path.getsize(dsn) / 1024:.0f} kB of DSN')

    t0 = time.time()
    cmd = [FREEROUTING, '-de', dsn, '-do', ses, '-mp', str(passes), '-mt', str(threads)]
    # Streamed, not captured. Freerouting writes its session file only after the last optimisation
    # pass, so a captured run shows nothing at all until it is completely finished -- on the main
    # board that was two hours of silence with no way to tell routing from a hang.
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            bufsize=1)
    for line in proc.stdout:
        line = line.rstrip()
        if any(k in line for k in ('pass', 'Pass', 'completed', 'unrouted', 'incomplete',
                                   'violation', 'ERROR', 'WARN')):
            print(f'  [{time.time() - t0:5.0f}s] ' + line.split('INFO')[-1].strip()[:140],
                  flush=True)
    proc.wait()
    took = time.time() - t0
    if not os.path.exists(ses):
        print(f'  FAILED: Freerouting produced no session file after {took:.0f} s')
        return False
    print(f'  routed in {took:.0f} s')

    if dry_run:
        print('  --dry-run: session file kept, board not touched')
        return True

    # Import into a fresh load, so a failed import cannot leave the in-memory board half-modified.
    board2 = pcbnew.LoadBoard(pcb)
    if not pcbnew.ImportSpecctraSES(board2, ses):
        print('  FAILED: Specctra SES import')
        return False
    after = snapshot(board2)

    moved = compare(before, after)
    if moved:
        print(f'  REFUSING TO SAVE: the import moved {len(moved)} footprint(s)')
        for m in moved[:10]:
            print(f'      {m}')
        return False

    shutil.copy2(pcb, pcb + '.preroute')
    board2.Save(pcb)
    n_after = len(board2.GetTracks())
    tracks = sum(1 for t in board2.GetTracks() if t.GetClass() == 'PCB_TRACK')
    vias = sum(1 for t in board2.GetTracks() if t.GetClass() == 'PCB_VIA')
    print(f'  saved: {tracks} segments + {vias} vias (was {n_before} items)')
    print(f'  every one of {len(before)} footprints is exactly where it was')
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('board', nargs='?', default='all', choices=['main', 'io', 'rtk', 'all'])
    ap.add_argument('--passes', type=int, default=20)
    ap.add_argument('--threads', type=int, default=1,
                    help="Freerouting's own warning: multi-threaded optimisation is broken")
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    if not os.path.exists(FREEROUTING):
        print(f'Freerouting not found at {FREEROUTING}')
        return 1
    workdir = os.environ.get('AUTOROUTE_WORK', '/tmp/gpr-autoroute')
    os.makedirs(workdir, exist_ok=True)

    keys = ['rtk', 'io', 'main'] if a.board == 'all' else [a.board]
    ok = True
    for k in keys:
        ok &= route(k, a.passes, a.threads, a.dry_run, workdir)

    if not a.dry_run:
        print('\n--- DRC')
        for k in keys:
            pcb = os.path.join(REPO, BOARDS[k][0])
            kinds, info = drc(pcb)
            print(f'  {BOARDS[k][1]}')
            if kinds is None:
                print(f'    DRC did not run: {info}')
                continue
            real = {kk: v for kk, v in kinds.items()
                    if kk not in EXPECTED_DRC and kk not in ROUTER_ARTEFACTS}
            arte = {kk: v for kk, v in kinds.items() if kk in ROUTER_ARTEFACTS}
            for kk, v in sorted(kinds.items()):
                if kk in EXPECTED_DRC:
                    note = f'   ({EXPECTED_DRC[kk]})'
                elif kk in ROUTER_ARTEFACTS:
                    note = f'   (cleanup: {ROUTER_ARTEFACTS[kk]})'
                else:
                    note = '   <--'
                print(f'    {v:5d} x {kk}{note}')
            if arte:
                print(f'    {sum(arte.values())} router artefacts needing a cleanup pass')
            if not real:
                print('    DRC: nothing unexpected')
            else:
                print(f'    DRC: {sum(real.values())} to look at')
                ok = False

    print('\n' + ('autoroute complete' if ok else 'FAILED'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
