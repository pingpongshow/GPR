"""Verify a generated KiCad project: run ERC, export netlist, diff against intent."""
import json
import os
import subprocess
import sys

from sexpr import parse, find, find_all

KCLI = '/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli'


def run(args):
    r = subprocess.run([KCLI] + args, capture_output=True, text=True)
    if r.returncode not in (0, 5):  # ERC returns 5 when violations exist with --exit-code-violations
        print(r.stdout, r.stderr)
    return r


def kicad_nets(sch, out):
    run(['sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', out, sch])
    tree = parse(open(out).read())
    nets = []
    for net in find_all(find(tree, 'nets'), 'net'):
        name = find(net, 'name')[1]
        pins = set()
        for node in find_all(net, 'node'):
            pins.add((find(node, 'ref')[1], find(node, 'pin')[1]))
        nets.append((name, pins))
    comps = {}
    for comp in find_all(find(tree, 'components'), 'comp'):
        comps[find(comp, 'ref')[1]] = comp
    return nets, comps


def compare(project, sch, workdir):
    net_file = os.path.join(workdir, 'netlist.net')
    knets, _ = kicad_nets(sch, net_file)
    intent = project.intent()
    # map (ref,pin) -> group id for both sides
    kmap = {}
    for i, (name, pins) in enumerate(knets):
        for p in pins:
            kmap[p] = i
    imap = {}
    for i, (names, pins) in enumerate(intent):
        for p in pins:
            imap[p] = i
    problems = []
    for i, (names, pins) in enumerate(intent):
        kids = {kmap.get(p) for p in pins}
        if len(pins) > 1 and (len(kids) != 1 or None in kids):
            problems.append(('SPLIT', names, sorted(pins), [knets[k][0] if k is not None else None for k in kids]))
            continue
        k = next(iter(kids))
        if k is None:
            if len(pins) > 1:
                problems.append(('MISSING', names, sorted(pins)))
            continue
        extra = knets[k][1] - pins
        if extra:
            problems.append(('MERGED', names, sorted(pins), knets[k][0], sorted(extra)))
    return problems, knets


def erc(sch, workdir):
    out = os.path.join(workdir, 'erc.json')
    run(['sch', 'erc', '--format', 'json', '--severity-all', '-o', out, sch])
    data = json.load(open(out))
    viol = []
    for sheet in data.get('sheets', []):
        for v in sheet.get('violations', []):
            items = '; '.join(i.get('description', '') for i in v.get('items', []))
            viol.append((v.get('severity'), v.get('type'), sheet.get('path'), v.get('description'), items))
    return viol
