"""Build the GPR main-board KiCad project from Python.

usage: python3 build_gpr.py [--only sheet,sheet] [--verify]
"""
import argparse
import importlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'sheets'))

from kisch import Project  # noqa: E402
import verify  # noqa: E402
import customlib  # noqa: E402

OUT = os.path.join(HERE, '..', '..', 'hardware', 'GPR-main')
SHEETS = ['power', 'mcu', 'synth', 'rf_tx', 'rf_rx', 'if_adc', 'panel', 'gnss_imu', 'io_ui', 'charger', 'expansion']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--verify', action='store_true')
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--export', action='store_true', help='PDF + BOM + netlist into output/')
    a = ap.parse_args()
    customlib.write(os.path.join(a.out, 'lib', 'GPR.kicad_sym'))
    pr = Project('GPR', 'SFCW Ground Penetrating Radar - Main Board', company='GPR-1 in-house', rev='A')
    names = [n for n in SHEETS if not a.only or n in a.only.split(',')]
    ctxs = {}
    for n in names:
        mod = importlib.import_module(n)
        ctxs[n] = mod.build(pr)
        print(f'built {n}: {len(ctxs[n].s.comps)} symbols')
    import root
    root.build(pr, ctxs)
    errs = pr.check_hier()
    for e in errs:
        print('HIER:', e)
    pr.write(a.out)
    write_project_files(a.out)
    if a.verify:
        sch = os.path.join(a.out, 'GPR.kicad_sch')
        work = os.path.join(a.out, 'build')
        os.makedirs(work, exist_ok=True)
        probs, knets = verify.compare(pr, sch, work)
        print(f'netlist compare: {len(probs)} problems, {len(knets)} kicad nets')
        for p in probs[:60]:
            print('  ', p)
        viol = verify.erc(sch, work)
        from collections import Counter
        print('ERC:', Counter((v[0], v[1]) for v in viol))
        # gate: ERC errors, and net-name conflicts (a short the generator drew itself passes the intent compare)
        gate = [v for v in viol if v[0] == 'error' or v[1] == 'multiple_net_names']
        print(f'ERC gate: {"FAIL" if gate else "PASS"}')
        with open(os.path.join(work, 'erc_summary.txt'), 'w') as f:
            for v in viol:
                f.write(repr(v) + '\n')
        import design_check
        import stm32_pincheck
        nfail = design_check.run(os.path.join(work, 'netlist.net'), os.path.join(work, 'design_check.md'))
        rows, bad = stm32_pincheck.check(os.path.join(HERE, 'data', 'STM32H723ZGTx.xml'))
        print(f'STM32 pin-function check: {len(rows) - bad}/{len(rows)} OK')
        with open(os.path.join(work, 'verify_summary.txt'), 'w') as f:
            f.write(f'netlist_problems={len(probs)}\nkicad_nets={len(knets)}\n')
            f.write(f'erc={dict(Counter((v[0], v[1]) for v in viol))}\n')
            f.write(f'design_check_failures={nfail}\nstm32_pin_failures={bad}\n')
        if a.export:
            export(a.out)
        if probs or gate or nfail or bad:
            sys.exit(1)


def export(out):
    import subprocess
    K = verify.KCLI
    od = os.path.join(out, 'output')
    os.makedirs(od, exist_ok=True)
    sch = os.path.join(out, 'GPR.kicad_sch')
    run = lambda *a: subprocess.run([K] + list(a), capture_output=True, text=True)
    run('sch', 'export', 'pdf', '-o', os.path.join(od, 'GPR-schematic.pdf'), sch)
    run('sch', 'export', 'bom', '-o', os.path.join(od, 'GPR-BOM.csv'), '--fields',
        'Reference,Value,Footprint,MPN,Manufacturer,Note,${QUANTITY}', '--group-by', 'Value,Footprint,MPN',
        '--ref-range-delimiter', '', '--exclude-dnp', sch)
    run('sch', 'export', 'netlist', '-o', os.path.join(od, 'GPR.net'), sch)
    import bom
    bom.run(os.path.join(od, 'GPR.net'), os.path.join(od, 'GPR-BOM-purchasing.csv'),
            os.path.join(HERE, '..', '..', 'docs', '06_bom.md'))
    print('exported to', od)


def write_project_files(out):
    pro = os.path.join(out, 'GPR.kicad_pro')
    if not os.path.exists(pro):
        import json
        json.dump({
            "board": {"design_settings": {}},
            "meta": {"filename": "GPR.kicad_pro", "version": 3},
            "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
            "sheets": [],
            "text_variables": {},
        }, open(pro, 'w'), indent=2)
    open(os.path.join(out, 'sym-lib-table'), 'w').write(
        '(sym_lib_table\n  (version 7)\n  (lib (name "GPR")(type "KiCad")(uri "${KIPRJMOD}/lib/GPR.kicad_sym")'
        '(options "")(descr "GPR project symbols"))\n)\n')


if __name__ == '__main__':
    main()
