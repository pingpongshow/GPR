import sys
from kisch import libsym
for lid in sys.argv[1:]:
    ls=libsym(lid)
    print('==',lid)
    side={0:'L',180:'R',90:'B',270:'T'}
    for p in sorted(ls.pins,key=lambda p:(p['unit'],side[int(p['ang'])],-p['y'],p['x'])):
        print(f"   {side[int(p['ang'])]} {p['num']:>4} {p['name']:<14} ({p['x']:7.2f},{p['y']:7.2f}) u{p['unit']}{' H' if p['hidden'] else ''}")
