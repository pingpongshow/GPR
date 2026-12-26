"""Parse KiCad netlist -> per-component pin/net table (used by design_check and docs)."""
import sys
from sexpr import parse, find, find_all


def load(path):
    t = parse(open(path).read())
    comps = {}
    for c in find_all(find(t, 'components'), 'comp'):
        ref = find(c, 'ref')[1]
        props = {}
        for p in find_all(c, 'property'):
            nm, vl = find(p, 'name'), find(p, 'value')
            if nm and vl:
                props[nm[1]] = vl[1]
        fl = find(c, 'fields')
        if fl:
            for f in find_all(fl, 'field'):
                nm = find(f, 'name')
                if nm and len(f) > 2:
                    props[nm[1]] = f[2]
        comps[ref] = dict(value=find(c, 'value')[1], fp=(find(c, 'footprint') or [0, ''])[1],
                          lib=find(find(c, 'libsource'), 'part')[1] if find(c, 'libsource') else '', props=props,
                          sheet=props.get('Sheetname', ''))
    pinnet = {}
    nets = {}
    for n in find_all(find(t, 'nets'), 'net'):
        name = find(n, 'name')[1]
        nodes = []
        for nd in find_all(n, 'node'):
            ref, pin = find(nd, 'ref')[1], find(nd, 'pin')[1]
            fn = find(nd, 'pinfunction')
            nodes.append((ref, pin, fn[1] if fn else ''))
            pinnet[(ref, pin)] = name
        nets[name] = nodes
    return comps, pinnet, nets


if __name__ == '__main__':
    comps, pinnet, nets = load(sys.argv[1])
    for ref in sorted(comps, key=lambda r: (r[0], int(''.join(ch for ch in r if ch.isdigit()) or 0))):
        if not ref.startswith(('U', 'J', 'Y')):
            continue
        c = comps[ref]
        print(f"\n### {ref}  {c['value']}  ({c['sheet']})")
        rows = sorted([(p, n) for (r, p), n in pinnet.items() if r == ref], key=lambda x: (len(x[0]), x[0]))
        for p, n in rows:
            fn = next((f for (r2, p2, f) in nets[n] if r2 == ref and p2 == p), '')
            print(f"  {p:>4} {fn:<16} {n}")
