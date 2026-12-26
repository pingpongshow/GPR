#!/usr/bin/env python3
"""Generate the KiCad board files: placement, stack-up, net classes and design rules.

    python3 build_pcb.py                 # both boards, place and check
    python3 build_pcb.py --board main    # one board
    python3 build_pcb.py --render        # also export a top-view SVG to look at

This produces a *placed, unrouted* board. Every part is positioned, oriented and netted; no track
is drawn. That is deliberate -- placement is the decision that matters and routing is the
consequence, so placement gets checked and signed off on its own.

What gets written, per board:

    <name>.kicad_pcb   the board: stack-up, nets, footprints, zone legends, keep-outs
    <name>.kicad_pro   patched in place with the net classes and DRC constraints
    <name>.kicad_dru   custom rules that a net class cannot express
    build/placement.md the floorplan as a table, and every check's result

It exits non-zero if any check or DRC fails, so it can gate a commit.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))

import checks                     # noqa: E402
import design as design_mod       # noqa: E402
import jlcpcb                     # noqa: E402
import kipcb                      # noqa: E402
import place as placemod          # noqa: E402

CLI = os.environ.get('KICAD_CLI', '/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli')

# DRC violations that are expected at this stage, or are about this machine rather than the board.
EXPECTED = {
    'unconnected_items': 'nothing is routed yet - this is the ratsnest',
    'lib_footprint_issues': 'the headless CLI has no library table configured',
    'lib_footprint_mismatch': 'ditto',
    'silk_over_copper': 'reference designators over pads; silk is tidied at the routing stage',
    'silk_overlap': 'ditto',
    'silk_edge_clearance': 'ditto',
    'missing_footprint': 'no netlist is linked to the board file yet',
    'extra_footprint': 'ditto',
    'footprint_type_mismatch': 'through-hole headers declared SMD in the library',
    'text_height': "silk text inside a library footprint below JLC's 1.0 mm legible minimum "
                   "(the pin-1 '1' in the Wuerth RGB LED). Library geometry, not placement",
    'missing_courtyard': 'mounting holes and artwork polygons have no courtyard by nature',
}


class BoardSpec:
    def __init__(self, key, title, outdir, netlist, root_sch, stackup, floorplan, project,
                 rev='A'):
        self.key, self.title, self.outdir = key, title, outdir
        self.netlist, self.root_sch = netlist, root_sch
        self.stackup, self.floorplan, self.project, self.rev = stackup, floorplan, project, rev


def boards():
    import floorplan_main
    import floorplan_rtk
    import floorplan_io
    return [
        BoardSpec('main', 'GPR-1 main board',
                  os.path.join(REPO, 'hardware', 'GPR-main'),
                  os.path.join(REPO, 'hardware', 'GPR-main', 'output', 'GPR.net'),
                  os.path.join(REPO, 'hardware', 'GPR-main', 'GPR.kicad_sch'),
                  jlcpcb.STACKUP_6L, floorplan_main.build, 'GPR'),
        BoardSpec('rtk', 'GPR-1 RTK GNSS mezzanine',
                  os.path.join(REPO, 'hardware', 'GPR-RTK'),
                  os.path.join(REPO, 'hardware', 'GPR-RTK', 'output', 'GPR-RTK.net'),
                  os.path.join(REPO, 'hardware', 'GPR-RTK', 'GPR-RTK.kicad_sch'),
                  jlcpcb.STACKUP_4L, floorplan_rtk.build, 'GPR-RTK'),
        BoardSpec('io', 'GPR-1 I/O panel board',
                  os.path.join(REPO, 'hardware', 'GPR-IO'),
                  os.path.join(REPO, 'hardware', 'GPR-IO', 'output', 'GPR-IO.net'),
                  os.path.join(REPO, 'hardware', 'GPR-IO', 'GPR-IO.kicad_sch'),
                  jlcpcb.STACKUP_4L, floorplan_io.build, 'GPR-IO'),
    ]


# ------------------------------------------------------------------------------- net classes
def netclass_of(net, classes):
    """Which class a net belongs to. Matches the leaf of a hierarchical name as well as the whole
    thing, because the netlist prefixes sheet-local nets with their sheet path."""
    leaf = net.rsplit('/', 1)[-1]
    for nc in classes:
        for pat in nc['patterns']:
            if fnmatch.fnmatchcase(net, pat) or fnmatch.fnmatchcase(leaf, pat):
                return nc['name']
    return 'Default'


def resolve_ports(design, plan):
    """{net name: class} for every net a floorplan declared by port.

    Raises if a declared port does not exist: a renamed or deleted pin must fail the build, not
    quietly drop a 50 ohm trace back into the default class.
    """
    out = {}
    missing = []
    for cls, ports in plan.ports.items():
        for ref, func in ports:
            net = design.net_on(ref, func)
            if net is None:
                missing.append(f'{ref}.{func}')
            else:
                out[net] = cls
    if missing:
        raise KeyError(f'declared {plan.name} ports with no such pin: {", ".join(missing)}')
    return out


def patch_project(path, stackup, nets, title, forced=None):
    """Write the net classes and DRC constraints into the existing .kicad_pro.

    Patching rather than rewriting: the project file also holds the schematic's own settings, and
    throwing those away to add a board section would be a poor trade.
    """
    doc = {}
    if os.path.exists(path):
        with open(path) as fh:
            doc = json.load(fh)
    classes = jlcpcb.resolved_netclasses(stackup)
    d, f = jlcpcb.DESIGN, jlcpcb.FAB

    out_classes, patterns = [], []
    for nc in classes:
        entry = {
            'name': nc['name'], 'clearance': nc['clearance'], 'track_width': nc['track'],
            'via_diameter': nc['via'], 'via_drill': nc['drill'],
            'microvia_diameter': 0.3, 'microvia_drill': 0.1,
            'diff_pair_width': nc.get('dp_width', 0.2), 'diff_pair_gap': nc.get('dp_gap', 0.25),
            'diff_pair_via_gap': nc.get('dp_gap', 0.25),
            'bus_width': 12, 'line_style': 0, 'wire_width': 6, 'tuning_profile': '',
            'priority': 2147483647 if nc['name'] == 'Default' else classes.index(nc),
            'pcb_color': nc['colour'] or 'rgba(0, 0, 0, 0.000)',
            'schematic_color': 'rgba(0, 0, 0, 0.000)',
        }
        out_classes.append(entry)
    # Explicit per-net patterns. Globbing inside KiCad would have to cope with the sheet-path
    # prefixes on hierarchical nets; resolving the assignment here instead means what KiCad shows
    # is exactly what this generator decided.
    forced = forced or {}
    have = {nc['name'] for nc in classes}
    for net in sorted(nets):
        if not net:
            continue
        cls = forced.get(net) or netclass_of(net, classes)
        if cls in have and cls != 'Default':
            patterns.append({'pattern': net, 'netclass': cls})

    doc.setdefault('net_settings', {})
    doc['net_settings']['classes'] = out_classes
    doc['net_settings']['netclass_patterns'] = patterns
    doc['net_settings'].setdefault('meta', {'version': 5})
    doc['net_settings']['net_colors'] = None
    doc['net_settings']['netclass_assignments'] = None

    board = doc.setdefault('board', {})
    ds = board.setdefault('design_settings', {})
    ds['rules'] = {
        'max_error': 0.005,
        'min_clearance': d['clearance'],
        'min_connection': d['track'],
        'min_copper_edge_clearance': d['copper_to_edge'],
        'min_groove_width': 0.0,
        'min_hole_clearance': d['hole_clearance'],
        'min_hole_to_hole': d['hole_to_hole'],
        'min_microvia_diameter': 0.2,
        'min_microvia_drill': 0.1,
        'min_resolved_spokes': 2,
        'min_silk_clearance': f['min_silk_to_pad'],
        'min_text_height': d['silk_height'],
        'min_text_thickness': d['silk_width'],
        'min_through_hole_diameter': d['via_drill'],
        'min_track_width': d['track'],
        'min_via_annular_width': d['annular_ring'],
        'min_via_diameter': d['via_diameter'],
        'solder_mask_to_copper_clearance': 0.0,
        'use_height_for_length_calcs': True,
    }
    ds['track_widths'] = [0.0] + sorted({nc['track'] for nc in classes})
    ds['via_dimensions'] = [{'diameter': 0.0, 'drill': 0.0}] + [
        {'diameter': v, 'drill': k} for k, v in sorted({(nc['drill'], nc['via'])
                                                        for nc in classes})]
    ds['diff_pair_dimensions'] = [{'gap': 0.0, 'via_gap': 0.0, 'width': 0.0}] + [
        {'gap': nc['dp_gap'], 'via_gap': nc['dp_gap'], 'width': nc['dp_width']}
        for nc in classes if 'dp_width' in nc]
    ds.setdefault('meta', {'version': 2})
    ds.setdefault('defaults', {})
    ds['defaults'].update({'silk_line_width': d['silk_width'],
                           'silk_text_size_h': d['silk_height'],
                           'silk_text_size_v': d['silk_height'],
                           'silk_text_thickness': d['silk_width'],
                           'board_outline_line_width': 0.05,
                           'copper_line_width': d['track']})
    sev = ds.setdefault('rule_severities', {})
    sev.update({'courtyards_overlap': 'error', 'missing_courtyard': 'warning',
                'copper_edge_clearance': 'error', 'annular_width': 'error',
                'hole_to_hole': 'error', 'track_width': 'error'})
    doc.setdefault('meta', {'filename': os.path.basename(path), 'version': 3})
    with open(path, 'w') as fh:
        json.dump(doc, fh, indent=2)
        fh.write('\n')
    return len(patterns)


# ------------------------------------------------------------------------------------ board
def emit(spec, design, plan, pos):
    b = kipcb.Board(spec.project, spec.stackup, paper='A3')
    classes = jlcpcb.resolved_netclasses(spec.stackup)

    # net 0 must stay the unconnected net; everything else in netlist order for a stable file
    for net in sorted(design.nets):
        if net:
            b.net(net)

    # --- outline, holes, fiducials ------------------------------------------------------------
    b.rounded_outline(0, 0, plan.width, plan.height, r=3.0)
    for i, (hx, hy, drill) in enumerate(plan.holes, 1):
        b.hole((hx, hy), drill, ref=f'H{i}')
    for i, (fx, fy) in enumerate(plan.fiducials, 1):
        b.fiducial((fx, fy), ref=f'FID{i}')

    # --- footprints ---------------------------------------------------------------------------
    # Silkscreen designators go only on parts an assembler or a repairer needs to identify by eye:
    # connectors, switches, modules and ICs. JLC's minimum legible silk text is 1.0 mm, and 1.0 mm
    # of text beside each of 250 0402s would bury the board. Every part gets a designator on F.Fab.
    SILK = ('J', 'SW', 'U', 'BZ', 'Y', 'H', 'FID', 'TP')
    # Symbol pins whose footprint calls the pad something else. A mounting lug is a pad with no
    # number in the library and a named pin in the symbol; without this the lug is left floating.
    PAD_ALIAS = {('BarrelJack_CUI_PJ-036AH-SMT_Horizontal', 'MP'): ''}
    unmatched = []
    for ref in sorted(pos, key=lambda r: (len(r), r)):
        x, y, rot, side = pos[ref]
        part = design.parts[ref]
        nets = {PAD_ALIAS.get((part.fp_name, pin), pin): net
                for pin, net in design.pad_nets(ref).items()}
        fields = {k: v for k, v in part.fields.items()
                  if k in ('MPN', 'Manufacturer', 'Note', 'Description')}
        fields['Sheetname'] = part.sheet
        _fp, bad = b.place(part.lib, part.fp_name, ref, part.value, (x, y), rot, side,
                           nets=nets, fields=fields,
                           silk_ref=part.prefix in SILK)
        unmatched += [(ref, pad, net) for pad, net in bad]

    # --- zone legends on a documentation layer -------------------------------------------------
    for z in plan.zones:
        x0, y0, x1, y1 = z.rect
        b.rect(x0, y0, x1, y1, layer='Cmts.User', width=0.12)
        b.text(z.label, ((x0 + x1) / 2, y0 + 1.6), layer='Cmts.User', size=1.2, thickness=0.18)
        if z.rf:
            # a shield can is expected here; mark its footprint so the routing pass has a target
            b.rect(x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5, layer='Eco1.User', width=0.15)

    # --- the ESP32 antenna keep-out ------------------------------------------------------------
    # Not drawn here: the ESP32-S3-WROOM-1 footprint already carries Espressif's keep-out as a
    # rule area, and once its polygon is transformed into board coordinates KiCad enforces it.
    # A second hand-drawn copy would only double the DRC noise. All that is added is a legend so
    # the reserved strip is visible on the documentation layer.
    if 'U701' in pos:
        ax, ay, arot, _s = pos['U701']
        b.text('ESP32 ANTENNA KEEP-OUT', (ax - 9.0, ay), layer='Cmts.User',
               size=1.2, thickness=0.18, rot=90)
    b.unmatched_pins = unmatched

    # --- drawing notes ---------------------------------------------------------------------
    # Title and stack-up go *below* the outline. On a board this full there is no clear space
    # inside it, and a legend printed over the parts it describes is worse than no legend.
    b.text(f'{spec.title}  rev {spec.rev}', (2.0, plan.height + 8.0),
           layer='Dwgs.User', size=3.0, thickness=0.4, justify='left')
    b.text(f'{spec.stackup["name"]} - {len(b.copper)} layer, '
           f'{sum(l[2] for l in spec.stackup["layers"]):.3f} mm, 1 oz outer / 0.5 oz inner, ENIG',
           (2.0, plan.height + 13.0), layer='Dwgs.User', size=1.6, thickness=0.22, justify='left')
    for i, name in enumerate(b.copper):
        b.text(f'{name:8s}  {spec.stackup["roles"][name]}',
               (2.0, plan.height + 17.5 + i * 2.6), layer='Dwgs.User', size=1.6, thickness=0.22,
               justify='left')
    b.text('PLACED, NOT ROUTED - generated by tools/pcbgen/build_pcb.py',
           (2.0, plan.height + 19.0 + len(b.copper) * 2.6), layer='Dwgs.User',
           size=1.6, thickness=0.22, justify='left')

    # Edge legends, on silkscreen, so nobody has to work out which way round the board goes.
    # The wording comes from the floorplan: "front" means something different on a mezzanine.
    where = {'front': ((plan.width / 2, 2.2), 0),
             'rear': ((plan.width / 2, plan.height - 1.6), 0),
             'left': ((2.2, plan.height / 2), 90),
             'right': ((plan.width - 2.2, plan.height / 2), 90)}
    for edge, label in plan.edge_labels.items():
        (tx, ty), rot = where[edge]
        b.text(label, (tx, ty), layer='F.SilkS', size=1.4, thickness=0.2, rot=rot)

    return b


# ------------------------------------------------------------------------------------ drive
def run_drc(pcb_path, refill=False):
    """Run DRC. `refill` re-fills the copper zones first and saves the board.

    The artwork boards are mostly zones; an unfilled zone reads as every net unconnected and every
    track dangling, so checking one without refilling measures nothing.
    """
    if not os.path.exists(CLI):
        return None, f'kicad-cli not found at {CLI}'
    rpt = pcb_path.replace('.kicad_pcb', '_drc.rpt')
    cmd = [CLI, 'pcb', 'drc', '--severity-error', '--severity-warning']
    if refill:
        cmd += ['--refill-zones', '--save-board']
    p = subprocess.run(cmd + ['-o', rpt, pcb_path], capture_output=True, text=True)
    if not os.path.exists(rpt):
        return None, (p.stdout + p.stderr).strip()[-800:]
    kinds = {}
    for line in open(rpt):
        s = line.strip()
        if s.startswith('['):
            k = s[1:s.index(']')]
            kinds[k] = kinds.get(k, 0) + 1
    return kinds, rpt


def report_md(spec, design, plan, pos, density, results, drc_kinds):
    L = [f'# {spec.title} - placement', '',
         f'Generated by `tools/pcbgen/build_pcb.py`. **Placed, not routed.**', '',
         f'| | |', '|---|---|',
         f'| Outline | {plan.width:.0f} x {plan.height:.0f} mm, 3 mm corner radius |',
         f'| Stack-up | {spec.stackup["name"]}, {len(spec.stackup["copper"])} layer, '
         f'{sum(l[2] for l in spec.stackup["layers"]):.3f} mm |',
         f'| Parts placed | {len(pos)} |',
         f'| Assembly | JLCPCB Standard, single-sided |', '']

    L += ['## Layers', '', '| Layer | Role |', '|---|---|']
    for name in spec.stackup['copper']:
        L.append(f'| {name} | {spec.stackup["roles"][name]} |')
    L.append('')

    L += ['## Fixed parts', '',
          'Position and orientation dictated by the enclosure or by a layout rule.', '',
          '| Ref | Value | x | y | rot | Why |', '|---|---|---|---|---|---|']
    for ref, f in sorted(plan.fixed.items(), key=lambda kv: (len(kv[0]), kv[0])):
        part = design.parts.get(ref)
        L.append(f'| {ref} | {part.value if part else "?"} | {f.x:.1f} | {f.y:.1f} | '
                 f'{f.rot:.0f} | {f.why} |')
    L.append('')

    L += ['## Zones', '',
          '| Zone | Block | Parts | Rect (mm) | Free | Used | Headroom |',
          '|---|---|---|---|---|---|---|']
    for r in density:
        z = r['zone']
        head = f'{r["free"] / r["used"]:.1f}x' if r['used'] else '-'
        L.append(f'| {z.name} | {z.label} | {r["parts"]} | '
                 f'{z.rect[0]:.0f},{z.rect[1]:.0f} - {z.rect[2]:.0f},{z.rect[3]:.0f} | '
                 f'{r["free"]:.0f} | {r["used"]:.0f} | {head} |')
    L.append('')

    import math
    L += ['## Layout rules, as built', '', '| Rule | Limit | Measured |', '|---|---|---|']
    for kind, a, b, limit, why in plan.constraints:
        if kind not in ('near', 'far'):
            continue
        for r in b:
            if a in pos and r in pos:
                d = math.hypot(pos[a][0] - pos[r][0], pos[a][1] - pos[r][1])
                L.append(f'| {why} ({a} to {r}) | '
                         f'{"<=" if kind == "near" else ">="} {limit:.0f} mm | {d:.1f} mm |')
    L.append('')

    L += ['## Checks', '', '| Check | Result |', '|---|---|']
    for name, fails in results:
        L.append(f'| {name} | {"PASS" if not fails else f"**{len(fails)} FAIL**"} |')
    L.append('')
    for name, fails in results:
        if fails:
            L += [f'### {name}', '']
            L += [f'* {f}' for f in fails]
            L.append('')

    if drc_kinds is not None:
        L += ['## DRC', '', '| Violation | Count | |', '|---|---|---|']
        for k, v in sorted(drc_kinds.items()):
            note = EXPECTED.get(k, '')
            L.append(f'| {k} | {v} | {note or "**to fix**"} |')
        if not drc_kinds:
            L.append('| - | 0 | clean |')
        L.append('')

    if plan.notes:
        L += ['## Notes', ''] + [f'* {n}' for n in plan.notes] + ['']
    return '\n'.join(L)


def build_one(spec, render=False, verbose=True):
    design, missing = design_mod.load(spec.netlist, spec.root_sch)
    plan = spec.floorplan()
    homeless = placemod.assign(design, plan)
    pos, density = placemod.run(design, plan)
    results = checks.check_all(design, plan, pos)
    if homeless:
        results.append(('every part has a zone',
                        [f'{p.ref} ({p.sheet}) matched no zone' for p in homeless]))
    if missing:
        results.append(('schematic positions found',
                        [f'{r} has no position on its sheet' for r in missing]))

    b = emit(spec, design, plan, pos)
    if getattr(b, 'unmatched_pins', None):
        results.append(('every symbol pin lands on a pad',
                        [f'{r}: pin "{pad}" ({net}) has no pad in {design.parts[r].fp_name}'
                         for r, pad, net in b.unmatched_pins]))
    os.makedirs(spec.outdir, exist_ok=True)
    pcb = os.path.join(spec.outdir, f'{spec.project}.kicad_pcb')
    b.write(pcb)
    forced = resolve_ports(design, plan)
    npat = patch_project(os.path.join(spec.outdir, f'{spec.project}.kicad_pro'),
                         spec.stackup, design.nets, spec.title, forced=forced)
    with open(os.path.join(spec.outdir, f'{spec.project}.kicad_dru'), 'w') as fh:
        fh.write(jlcpcb.dru_text(spec.stackup))

    drc_kinds, drc_info = run_drc(pcb)
    os.makedirs(os.path.join(spec.outdir, 'build'), exist_ok=True)
    with open(os.path.join(spec.outdir, 'build', 'placement.md'), 'w') as fh:
        fh.write(report_md(spec, design, plan, pos, density, results, drc_kinds))

    if render and os.path.exists(CLI):
        od = os.path.join(spec.outdir, 'output')
        os.makedirs(od, exist_ok=True)
        subprocess.run([CLI, 'pcb', 'export', 'svg', '--layers',
                        'F.Cu,F.SilkS,F.CrtYd,Edge.Cuts,Cmts.User,Dwgs.User',
                        '--page-size-mode', '2',
                        '--exclude-drawing-sheet', '--black-and-white',
                        '-o', os.path.join(od, f'{spec.project}-placement.svg'), pcb],
                       capture_output=True, text=True)

    failed = sum(len(f) for _n, f in results)
    real_drc = {k: v for k, v in (drc_kinds or {}).items() if k not in EXPECTED}

    if verbose:
        print(f'\n=== {spec.title}')
        print(f'  {len(pos)} parts placed on {plan.width:.0f} x {plan.height:.0f} mm, '
              f'{len(spec.stackup["copper"])} layers, {npat} nets given a class '
              f'({len(forced)} RF nets resolved by port)')
        for r in density:
            z = r['zone']
            head = r['free'] / r['used'] if r['used'] else 0
            flag = '  <-- tight' if 0 < head < 1.8 else ''
            print(f'    {z.name:9s} {r["parts"]:3d} parts  {r["area"]:6.0f} mm2  '
                  f'{head:4.1f}x headroom{flag}')
        for name, fails in results:
            print(f'    {"PASS" if not fails else "FAIL":4s}  {name}'
                  + ('' if not fails else f'  ({len(fails)})'))
            for f in fails[:6]:
                print(f'          {f}')
            if len(fails) > 6:
                print(f'          ... and {len(fails) - 6} more')
        if drc_kinds is None:
            print(f'    DRC did not run: {drc_info}')
        else:
            for k, v in sorted(drc_kinds.items()):
                print(f'    {v:5d} x {k}' + (f'   ({EXPECTED[k]})' if k in EXPECTED else '   <--'))
            print(f'    DRC: {"clean" if not real_drc else str(sum(real_drc.values())) + " to fix"}')
    return failed == 0 and not real_drc


# ------------------------------------------------------------------------- artwork boards
# The antenna element board and the pod ID board are generated whole by antenna/tools, tracks and
# all, so there is nothing here to place. What they were missing is a project: without one, KiCad
# checks them against its own defaults rather than against what JLCPCB can build. This gives them
# the same net classes and the same rule file as the boards above, and runs DRC to prove it.
ARTWORK = [
    ('element', os.path.join(REPO, 'antenna', 'kicad', 'element'), 'element'),
    ('idboard', os.path.join(REPO, 'antenna', 'kicad', 'idboard'), 'idboard'),
]


def artwork_nets(pcb_path):
    import re
    return [m.group(1) for m in re.finditer(r'\(net \d+ "([^"]*)"\)', open(pcb_path).read())]


def do_artwork(verbose=True):
    ok = True
    for name, outdir, project in ARTWORK:
        pcb = os.path.join(outdir, f'{project}.kicad_pcb')
        if not os.path.exists(pcb):
            continue
        n = patch_project(os.path.join(outdir, f'{project}.kicad_pro'),
                          jlcpcb.STACKUP_2L, artwork_nets(pcb), name)
        with open(os.path.join(outdir, f'{project}.kicad_dru'), 'w') as fh:
            fh.write(jlcpcb.dru_text(jlcpcb.STACKUP_2L))
        kinds, info = run_drc(pcb, refill=True)
        real = {k: v for k, v in (kinds or {}).items() if k not in EXPECTED}
        if verbose:
            print(f'\n=== pod {name} (2 layer, routed artwork)')
            print(f'  net classes applied to {n} nets, JLCPCB rules written')
            if kinds is None:
                print(f'  DRC did not run: {info}')
            else:
                for k, v in sorted(kinds.items()):
                    print(f'    {v:5d} x {k}'
                          + (f'   ({EXPECTED[k]})' if k in EXPECTED else '   <--'))
                print(f'    DRC: {"clean" if not real else str(sum(real.values())) + " to fix"}')
        ok &= not real
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--board', choices=['main', 'rtk', 'io', 'artwork', 'all'], default='all')
    ap.add_argument('--render', action='store_true', help='also export a top-view SVG')
    ap.add_argument('--skip-selftest', action='store_true')
    a = ap.parse_args()
    ok = True
    if not a.skip_selftest:
        # geometry first: if the courtyard maths is wrong, every placement below is wrong in a
        # way that only shows up as a pile of unrelated DRC violations
        for mod in ('jlcpcb.py', 'selftest.py'):
            r = subprocess.run([sys.executable, os.path.join(HERE, mod)],
                               capture_output=True, text=True)
            if r.returncode != 0:
                print(r.stdout + r.stderr)
                print(f'{mod} self-test FAILED')
                return 1
        print('self-tests: jlcpcb PASS, pcbgen geometry PASS')
    for spec in boards():
        if a.board not in ('all', spec.key):
            continue
        ok &= build_one(spec, render=a.render)
    if a.board in ('all', 'artwork'):
        ok &= do_artwork()
    print('\n' + ('all boards placed and checked' if ok else 'FAILED'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
