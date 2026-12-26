"""Purchasing BOM: groups parts, derives capacitor voltage/dielectric from the nets they sit on,
adds manufacturer part numbers for ICs/connectors and generic ordering specs for passives.

usage: python3 bom.py <netlist.net> <out.csv> <out.md>
"""
import csv
import re
import sys
from collections import OrderedDict

from netreport import load
from design_check import val

# worst-case DC voltage on named nets (V)
NET_V = {'VIN_USB': 21.0, 'VIN_DC': 18.0, 'VBUS': 21.0, 'CHG_PMID': 21.0, 'VSYS': 8.4, 'VBAT': 8.4, 'VSYS_EXP': 8.4,
         'BAT_MID': 4.2, 'BAT_N': 0.1, 'PWR_EN': 8.4, '+5V_AUX': 5.0, '+5V_ENC': 5.0, 'CHG_REGN': 5.0, '+3V8_RF': 3.9,
         '+3V3': 3.4, '+3V3A': 3.4, '+3V3_RF': 3.4, '+3V3_PLLT': 3.4, '+3V3_PLLL': 3.4, '+3V3_CLK': 3.4,
         '+3V3_GNSS': 3.4, '+3V3_AON': 3.4, '+3V3_ACC': 3.4, '+3V3_EXP': 3.4}
# nets named by KiCad after a pin (charger switch nodes / bootstraps, balancer VDD): worst-case voltage by (value, pin)
PIN_V = {('BQ25792RQMR', '28'): 21.0, ('BQ25792RQMR', '26'): 8.4,
         ('BQ29209DRBR', '7'): 8.4, ('BQ29209DRBR', '1'): 8.4,
         ('BQ29209DRBR', '2'): 4.2, ('STUSB4500QTR', '24'): 21.0, ('TPS259621DDAR', '4'): 8.4}

# curated manufacturer part numbers (ICs, modules, connectors, magnetics, special parts)
MPN = {
    'STM32H723ZGT6': ('STMicroelectronics', 'STM32H723ZGT6', 12.2),
    'ESP32-S3-WROOM-1-N16R8': ('Espressif', 'ESP32-S3-WROOM-1-N16R8', 6.6),
    'ZED-F9P-05B': ('u-blox', 'ZED-F9P-05B', 128.0),
    'ADF4351BCPZ': ('Analog Devices', 'ADF4351BCPZ', 25.2),
    # Tube SKU only, and only on DigiKey US; the reel is dry and the factory lead is 41 weeks.
    # Forward-buy 50 with the first order - see docs/16_mixer_alternatives.md.
    'LT5560EDD#PBF': ('Analog Devices', 'LT5560EDD#PBF', 6.13),
    'PE4312C-Z': ('pSemi (Murata)', 'PE4312C-Z', 6.1),
    'TRF37A73IDSGR': ('Texas Instruments', 'TRF37A73IDSGR', 1.4),
    'AS179-92LF': ('Skyworks', 'AS179-92LF', 0.8),
    'THS4521IDGK': ('Texas Instruments', 'THS4521IDGKR', 3.8),
    'BQ25792RQMR': ('Texas Instruments', 'BQ25792RQMR', 4.9),
    'STUSB4500QTR': ('STMicroelectronics', 'STUSB4500QTR', 2.4),
    'BQ34Z100PWR-R2': ('Texas Instruments', 'BQ34Z100PWR-R2', 5.2),
    'BQ29209DRBR': ('Texas Instruments', 'BQ29209DRBR', 1.3),
    'CSD17581Q3A': ('Texas Instruments', 'CSD17581Q3AT', 0.75),
    'DMP3013SFV': ('Diodes Inc', 'DMP3013SFV-7', 0.55),
    'BSS138': ('onsemi', 'BSS138', 0.12),
    'SMF20A': ('Littelfuse', 'SMF20A', 0.35), 'SMF18A': ('Littelfuse', 'SMF18A', 0.35),
    '10k NTC': ('Murata', 'NCP18XH103F03RB', 0.1),
    'NetTie_2': ('-', 'PCB net tie (no part)', 0.0),
    'SN74LVC2G157DCUR': ('Texas Instruments', 'SN74LVC2G157DCUR', 0.45),
    'SN74LVC1G125DBVR': ('Texas Instruments', 'SN74LVC1G125DBVR', 0.3),
    'SN74LVC1G17DBVR': ('Texas Instruments', 'SN74LVC1G17DBVR', 0.3),
    'TLV3501AIDBVR': ('Texas Instruments', 'TLV3501AIDBVR', 2.6),
    'TPS259621DDAR': ('Texas Instruments', 'TPS259621DDAR', 1.1),
    'TPD4E05U06DQAR': ('Texas Instruments', 'TPD4E05U06DQAR', 0.45),
    'EXPANSION': ('Samtec', 'FTSH-114-01-L-DV-K', 4.2),
    'RTK_ADDON': ('Samtec', 'FTSH-108-01-L-DV-K', 2.2),     # optional RTK mezzanine header
    'TO_MAIN': ('Samtec', 'CLP-108-02-L-D', 2.5),           # its mate, on the add-on board
    'MEM_ADDON': ('Samtec', 'FTSH-110-01-L-DV-K', 3.4),
    'DC IN': ('CUI Devices', 'PJ-036AH-SMT-TR', 1.1),
    'CLK_IN': ('Amphenol RF', '132289', 8.7), 'CLK_OUT': ('Amphenol RF', '132289', 8.7),
    'TPS62130RGTR': ('Texas Instruments', 'TPS62130RGTR', 2.5),
    'TPS7A2033PDBVR': ('Texas Instruments', 'TPS7A2033PDBVR', 0.45),
    'MCP1703AT-3302E/CB': ('Microchip', 'MCP1703AT-3302E/CB', 0.6),
    'MCP1703AT-5002E/CB': ('Microchip', 'MCP1703AT-5002E/CB', 0.6),
    'ISM330DHCXTR': ('STMicroelectronics', 'ISM330DHCXTR', 6.0),
    'LIS2MDLTR': ('STMicroelectronics', 'LIS2MDLTR', 2.8),
    'ECS-2520MV-250-BN-TR': ('ECS', 'ECS-2520MV-250-BN-TR', 1.6),
    '74LVC3G34DCUR': ('Texas Instruments', 'SN74LVC3G34DCUR', 0.5),
    'SN74LVC2G17DBVR': ('Texas Instruments', 'SN74LVC2G17DBVR', 0.56),
    'SN74LVC1G02DBVR': ('Texas Instruments', 'SN74LVC1G02DBVR', 0.4),
    'USBLC6-2SC6': ('STMicroelectronics', 'USBLC6-2SC6', 0.45),
    'TPS2051CDBVR': ('Texas Instruments', 'TPS2051CDBVR', 0.7),
    'TPS22919DCKR': ('Texas Instruments', 'TPS22919DCKR', 0.4),
    'BAT54C': ('Nexperia', 'BAT54C,215', 0.15),
    'BAT54WS': ('Nexperia', 'BAT54WS,115', 0.15),
    '2N7002': ('Nexperia', '2N7002K,215', 0.15),
    'PGB1010603MR': ('Littelfuse', 'PGB1010603MR', 0.35),
    'ESD9B5.0ST5G': ('onsemi', 'ESD9B5.0ST5G', 0.12),
    'USB-C': ('GCT', 'USB4105-GF-A', 0.8),
    'microSD': ('Hirose', 'DM3AT-SF-PEJM5', 2.8),
    'SWD': ('Samtec', 'FTSH-105-01-L-DV-K', 3.5),
    'ESP_PROG': ('Harwin/generic', '1x06 2.54 mm header (DNP in production)', 0.2),
    'BATTERY 2S': ('JST', 'B4B-XH-A(LF)(SN)', 0.2),
    'WHEEL': ('JST', 'SM04B-GHS-TB(LF)(SN)', 0.6),
    'HANDLE': ('JST', 'SM04B-GHS-TB(LF)(SN)', 0.6),
    'ACC/POD': ('JST', 'SM05B-GHS-TB(LF)(SN)', 0.7),
    'TX_A': ('Amphenol RF', '132289', 8.7), 'TX_B': ('Amphenol RF', '132289', 8.7),
    'RX_A': ('Amphenol RF', '132289', 8.7), 'RX_B': ('Amphenol RF', '132289', 8.7),
    'GNSS_ANT': ('Amphenol RF', '132289', 8.7),
    'CMT-8504-100-SMT': ('CUI Devices', 'CMT-8504-100-SMT', 1.5),
    # Found unpriced when the I/O panel board split these out onto a BOM of their own: both had
    # been sitting at $0.00 in the main-board estimate since the RGB LED blocker was fixed.
    '150141M173100': ('Wuerth Elektronik', '150141M173100', 1.20),
    'SN74LVC1G07DBVR': ('Texas Instruments', 'SN74LVC1G07DBVR', 0.35),
    'IO_PANEL': ('Samtec', 'FTSH-120-01-L-DV-K', 5.20),
    'LED_RGB': ('Kingbright', 'AAA3528ESGCT (common anode)', 0.4),
    '32.768kHz': ('Abracon', 'ABS07-32.768KHZ-7-T', 0.6),
    'POWER': ('E-Switch', 'TL3342F160QG', 0.4), 'SCAN': ('E-Switch', 'TL3342F160QG', 0.4),
    'MARK': ('E-Switch', 'TL3342F160QG', 0.4), 'BOOT': ('E-Switch', 'TL3342F160QG', 0.4),
    'BLM18HE601SN1': ('Murata', 'BLM18HE601SN1D', 0.1),
    'BLM15HB121SH1': ('Murata', 'BLM15HB121SH1D', 0.1),
    'BLM21PG221SN1': ('Murata', 'BLM21PG221SN1D', 0.15),
    '3A hold': ('Littelfuse', '1812L300/16GR', 0.6),
}
INDUCTORS = {  # (value, footprint key) -> MPN
    ('2.2u', 'XAL4020'): ('Coilcraft', 'XAL4020-222MEC', 1.9),
    ('2.2u', 'XAL5030'): ('Coilcraft', 'XAL5030-222MEC', 2.4),
    ('100n', '0603'): ('Coilcraft', '0603CS-R10XJLU', 0.3),
    ('1u', '0805'): ('Murata', 'LQM21PN1R0MC0D', 0.15),
    ('680n', '0805'): ('Coilcraft', '0805CS-681XJLC', 0.35),
    ('47n', '0402'): ('Murata', 'LQG15HS47NJ02D', 0.1),
}
LEDS = {'CHG': ('Lite-On', 'LTST-C170KFKT (amber 0805)', 0.2), 'RTK': ('Lite-On', 'LTST-C170KGKT (green 0805)', 0.2)}
STD_V = [6.3, 10, 16, 25, 50]


def size_of(fp):
    m = re.search(r'_(0402|0603|0805|1206|1812|2512)_', fp)
    return m.group(1) if m else ''


def yageo_code(value):
    """'4.7k' -> '4K7', '10k' -> '10K', '51' -> '51R', '95.3' -> '95R3', '1M' -> '1M'."""
    m = re.match(r'^([0-9]+)(?:\.([0-9]+))?([kM]?)$', value)
    if not m:
        return value
    whole, frac, mult = m.group(1), m.group(2) or '', m.group(3).upper() or 'R'
    return f'{whole}{mult}{frac}'


def resistor_spec(value, fp):
    size = size_of(fp)
    v = val(value)
    tol = '0.1% thin film' if size == '0402' and v is not None and v < 1000 and value not in ('3',) else '1%'
    yageo = {'0402': 'RC0402FR-07', '0603': 'RC0603FR-07', '0805': 'RC0805FR-07', '1206': 'RC1206FR-07',
             '2512': 'RC2512FK-07'}.get(size, '')
    code = yageo_code(value)
    mpn = f'{yageo}{code}L' if yageo and tol == '1%' else ''
    note = 'RF path: thin-film (e.g. Vishay FC0402/Susumu RG1005)' if tol != '1%' else ''
    return f'{size} {tol}', mpn, note


def cap_spec(value, fp, vmax):
    size = size_of(fp)
    c = val(value)
    if c <= 1.1e-9:
        diel = 'C0G/NP0'
    elif c < 1.5e-6:
        diel = 'X7R'
    else:
        diel = 'X7R' if size in ('0805', '1206') and c <= 10e-6 else 'X5R/X7R'
    need = max(2.0 * vmax, 10 if c >= 1e-6 else 16)   # >= 2x working voltage for DC-bias derating
    if c <= 1.1e-9:
        need = max(need, 50)
    rated = next(v for v in STD_V if v >= need)
    return f'{size} {diel} {rated:g} V', rated


# Parts that exist on the PCB but are not bought: test points, fiducials, mounting holes, net ties
# and the power-flag pseudo-symbols. A purchasing BOM that lists them wastes the buyer's time.
SKIP_REFS = ('#', 'TP', 'NT', 'FID', 'H')
SKIP_FP = ('TestPoint', 'Fiducial', 'MountingHole', 'NetTie')

# Ordering: how the sections appear in the document, and what lands in each.
CATEGORIES = [
    ('RF and synthesis', 'the signal chain: synthesisers, mixers, attenuators, amplifiers, switches'),
    ('Processing and memory', 'MCUs, wireless, storage'),
    ('Positioning and sensing', 'GNSS, IMU, magnetometer'),
    ('Power', 'charging, regulation, protection, fuel gauge'),
    ('Interface and protection', 'logic, comparators, ESD, load switches'),
    ('Connectors', ''),
    ('Electromechanical', 'switches, buzzer, LEDs, crystals'),
    ('Passives', 'resistors, capacitors, inductors, ferrites'),
]
CAT_BY_MPN = {
    'ADF4351BCPZ': 'RF and synthesis', 'LT5560EDD#PBF': 'RF and synthesis',
    'PE4312C-Z': 'RF and synthesis', 'TRF37A73IDSGR': 'RF and synthesis',
    'AS179-92LF': 'RF and synthesis', 'THS4521IDGKR': 'RF and synthesis',
    'ECS-2520MV-250-BN-TR': 'RF and synthesis',
    'STM32H723ZGT6': 'Processing and memory', 'ESP32-S3-WROOM-1-N16R8': 'Processing and memory',
    'ZED-F9P-05B': 'Positioning and sensing', 'ISM330DHCXTR': 'Positioning and sensing',
    'LIS2MDLTR': 'Positioning and sensing',
}
CAT_BY_PREFIX = {'R': 'Passives', 'C': 'Passives', 'L': 'Passives', 'FB': 'Passives',
                 'J': 'Connectors', 'SW': 'Electromechanical', 'BZ': 'Electromechanical',
                 'Y': 'Electromechanical', 'TH': 'Passives', 'F': 'Power'}
POWER_HINTS = ('BQ2', 'STUSB', 'TPS6', 'TPS7', 'MCP1703', 'CSD17', 'DMP3013', 'PGB1', '1812L')
IFACE_HINTS = ('74LVC', 'TLV3501', 'TPD4E', 'USBLC6', 'TPS205', 'TPS229', 'TPS259', 'ESD9B',
               'SMF', 'BAT54', '2N7002', 'BSS138')


def categorise(ref, mpn, value):
    if mpn in CAT_BY_MPN:
        return CAT_BY_MPN[mpn]
    pref = re.sub(r'\d+$', '', ref)
    if pref in CAT_BY_PREFIX:
        return CAT_BY_PREFIX[pref]
    tag = (mpn or value or '').upper()
    if any(h.upper() in tag for h in POWER_HINTS):
        return 'Power'
    if any(h.upper() in tag for h in IFACE_HINTS):
        return 'Interface and protection'
    if pref == 'D':
        return 'Interface and protection'
    if pref == 'Q':
        return 'Power'
    return 'Interface and protection'


def merge_key(ref, value, spec, mpn, fp):
    """What makes two parts the same purchase.

    Passives are merged across voltage rating - one 50 V 0402 X7R 100n covers every 100n 0402 X7R
    position on the board, and buying three reels of the same capacitor at different ratings is a
    waste. The merged line keeps the highest rating any position needs. Everything else merges
    only on an identical part number.
    """
    pref = re.sub(r'\d+$', '', ref)
    if pref in ('R', 'C', 'L', 'FB') and spec:
        base = re.sub(r'\s*[\d.]+ V$', '', spec)          # drop the voltage from the spec
        return (pref, value, base, mpn)
    return (pref, value, spec, mpn, fp)


def run(netlist, out_csv, out_md, title='main board', builder='build_gpr.py', doc_no='06 - '):
    comps, pinnet, nets = load(netlist)

    def node_v(n):
        vs = [NET_V.get(n.split('/')[-1], 0)]
        for (r2, p2) in [k for k, nn in pinnet.items() if nn == n]:
            vs.append(PIN_V.get((comps[r2]['value'], p2), 0))
        return max(vs)

    def net_v(ref):
        vs = [0.0]
        for (r, p), n in pinnet.items():
            if r != ref:
                continue
            vs.append(node_v(n))
            # a low-value series resistor (snubber / damping, <= 10 ohm) passes the DC voltage through
            for (r2, p2) in [k for k, nn in pinnet.items() if nn == n and k[0].startswith('R')]:
                if (val(comps[r2]['value']) or 1e9) <= 10:
                    other = [nn for (r3, p3), nn in pinnet.items() if r3 == r2 and p3 != p2]
                    vs += [node_v(o) for o in other]
        return max(vs)

    groups = OrderedDict()
    skipped = 0
    for ref in sorted(comps, key=lambda r: (re.sub(r'\d', '', r), int(re.sub(r'\D', '', r) or 0))):
        c = comps[ref]
        if ref.startswith(SKIP_REFS) or any(k in c['fp'] for k in SKIP_FP):
            skipped += 1
            continue
        value, fp = c['value'], c['fp']
        mfr, mpn, price, spec, note = '', '', 0.0, '', c['props'].get('Note', '')
        rated = 0
        if ref.startswith('R'):
            spec, mpn, n2 = resistor_spec(value, fp)
            mfr = 'Yageo' if mpn else ''
            note = note or n2
            price = 0.02 if '2512' not in fp else 0.3
        elif ref.startswith('C'):
            spec, rated = cap_spec(value, fp, net_v(ref))
            mfr = 'Murata/Samsung/TDK'
            price = 0.03 if val(value) < 1e-6 else 0.12
        elif ref.startswith('L'):
            key = next((k for k in ('XAL4020', 'XAL5030') if k in fp), size_of(fp))
            mfr, mpn, price = INDUCTORS.get((value, key), ('', '', 0.3))
            spec = f'{key} inductor'
        elif ref.startswith('D') and value in LEDS:
            mfr, mpn, price = LEDS[value]
        elif value in MPN:
            mfr, mpn, price = MPN[value]
        elif ref.startswith('FB') and value in MPN:
            mfr, mpn, price = MPN[value]
        key = merge_key(ref, value, spec, mpn, fp)
        g = groups.setdefault(key, dict(refs=[], value=value, fp=fp.split(':')[-1], spec=spec, mfr=mfr, mpn=mpn,
                                        note=note, price=price, rated=0,
                                        cat=categorise(ref, mpn, value)))
        g['refs'].append(ref)
        g['rated'] = max(g['rated'], rated)
        if len(g['spec']) < len(spec):                     # keep the most specific description seen
            g['spec'] = spec
    for g in groups.values():                              # one voltage rating per merged passive line
        if g['rated']:
            g['spec'] = re.sub(r'\s*[\d.]+ V$', '', g['spec']) + f" {g['rated']:g} V"
    rows = list(groups.values())

    def sort_key(g):
        cats = [c for c, _ in CATEGORIES]
        return (cats.index(g['cat']), -g['price'] * len(g['refs']), g['value'])

    rows.sort(key=sort_key)
    with open(out_csv, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Category', 'Qty', 'References', 'Value', 'Spec', 'Manufacturer', 'MPN', 'Footprint',
                    'Note', 'Unit $ (est)', 'Ext $ (est)'])
        for g in rows:
            q = len(g['refs'])
            w.writerow([g['cat'], q, ' '.join(g['refs']), g['value'], g['spec'], g['mfr'], g['mpn'], g['fp'],
                        g['note'], f"{g['price']:.2f}", f"{g['price'] * q:.2f}"])
    total = sum(g['price'] * len(g['refs']) for g in rows)
    nparts = sum(len(g['refs']) for g in rows)

    with open(out_md, 'w') as f:
        f.write(f'# {doc_no}Bill of materials - {title}\n\n')
        f.write(f'Generated from the KiCad netlist by `tools/schgen/bom.py`; regenerate with\n'
                f'`python3 tools/schgen/{builder} --verify --export`.\n\n')
        f.write(f'**{nparts} placed parts in {len(rows)} orderable lines, about ${total:.0f} of components '
                f'per board at 1-10 pcs.** That is components only: the bare PCB, battery, enclosure and '
                f'antenna pod are costed in the README.\n\n')
        f.write('Identical passives are merged into one line at the highest voltage rating any position '
                'needs, so each line is one thing to buy. Capacitor ratings come from the highest-voltage '
                'net the part touches with at least 2x margin for MLCC DC-bias derating; 0402 parts in the '
                'RF path should be C0G and thin-film. Test points, fiducials, mounting holes and net ties '
                f'are not listed ({skipped} placements).\n\n')
        f.write('## Cost by category\n\n| Category | Lines | Parts | Est. $ |\n|---|---|---|---|\n')
        for cat, _ in CATEGORIES:
            sel = [g for g in rows if g['cat'] == cat]
            if sel:
                f.write(f"| {cat} | {len(sel)} | {sum(len(g['refs']) for g in sel)} | "
                        f"{sum(g['price'] * len(g['refs']) for g in sel):.2f} |\n")
        f.write(f'| **Total** | **{len(rows)}** | **{nparts}** | **{total:.2f}** |\n\n')
        for cat, blurb in CATEGORIES:
            sel = [g for g in rows if g['cat'] == cat]
            if not sel:
                continue
            f.write(f'## {cat}\n\n')
            if blurb:
                f.write(f'{blurb}\n\n')
            f.write('| Qty | Value | Spec | Manufacturer | MPN | Refs | Ext $ |\n'
                    '|---|---|---|---|---|---|---|\n')
            for g in sel:
                refs = ' '.join(g['refs'])
                if len(refs) > 48:
                    refs = f"{g['refs'][0]}...{g['refs'][-1]}"
                desc = ' - '.join(x for x in (g['spec'], g['note']) if x)
                f.write(f"| {len(g['refs'])} | {g['value']} | {desc} | {g['mfr']} | {g['mpn']} | "
                        f"{refs} | {g['price'] * len(g['refs']):.2f} |\n")
            f.write('\n')
    print(f'{nparts} parts, {len(rows)} lines, est ${total:.2f} ({skipped} non-purchasable placements skipped)')


if __name__ == '__main__':
    run(*sys.argv[1:4])
