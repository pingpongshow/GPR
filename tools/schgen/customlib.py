"""Generate the project symbol library (hardware/GPR-main/lib/GPR.kicad_sym)
for parts that are not in the stock KiCad libraries.

Each symbol is a simple rectangle; pins are declared per side from datasheet
pin tables (source noted in the Description/Datasheet fields).
"""
import os

from sexpr import Atom as A, dump

YES, NO = A('yes'), A('no')
PL = 2.54  # pin length


def _eff(size=1.27, hide=False, just=None):
    e = [A('effects'), [A('font'), [A('size'), size, size]]]
    if just:
        e.append([A('justify')] + [A(j) for j in just])
    if hide:
        e.append([A('hide'), YES])
    return e


def _prop(k, v, x, y, hide=False, just=None):
    return [A('property'), k, v, [A('at'), x, y, 0], [A('show_name'), NO], [A('do_not_autoplace'), NO],
            _eff(hide=hide, just=just)]


def box_symbol(name, ref, value, footprint, datasheet, description, left=(), right=(), top=(), bottom=(),
               width=15.24, keywords=''):
    """Pins: list of (number, name, etype, hidden?) ; None entries leave a gap."""
    rows = max(len(left), len(right))
    h = max(rows + 1, 4) * 2.54
    hw = width / 2
    top_y = round(((rows + 1) // 2) * 2.54 + 2.54, 4)
    bot_y = round(top_y - h, 4)
    cols = max(len(top), len(bottom))
    if cols * 2.54 + 2.54 > width:
        hw = ((cols + 1) * 2.54) / 2
        hw = round(round(hw / 1.27) * 1.27, 4)
    pins = []

    def pin(num, pname, etype, x, y, ang, hidden=False):
        n = [A('pin'), A(etype), A('line'), [A('at'), round(x, 4), round(y, 4), ang], [A('length'), PL]]
        if hidden:
            n.append([A('hide'), YES])
        n += [[A('name'), pname, _eff()], [A('number'), str(num), _eff()]]
        pins.append(n)

    for i, p in enumerate(left):
        if p:
            pin(p[0], p[1], p[2], -hw - PL, top_y - 2.54 * (i + 1), 0, len(p) > 3 and p[3])
    for i, p in enumerate(right):
        if p:
            pin(p[0], p[1], p[2], hw + PL, top_y - 2.54 * (i + 1), 180, len(p) > 3 and p[3])
    x0 = -((len(top) - 1) * 2.54) / 2
    for i, p in enumerate(top):
        if p:
            pin(p[0], p[1], p[2], round(round((x0 + 2.54 * i) / 1.27) * 1.27, 4), top_y + PL, 270, len(p) > 3 and p[3])
    x0 = -((len(bottom) - 1) * 2.54) / 2
    for i, p in enumerate(bottom):
        if p:
            pin(p[0], p[1], p[2], round(round((x0 + 2.54 * i) / 1.27) * 1.27, 4), bot_y - PL, 90, len(p) > 3 and p[3])
    body = [A('symbol'), f'{name}_0_1',
            [A('rectangle'), [A('start'), -hw, top_y], [A('end'), hw, bot_y],
             [A('stroke'), [A('width'), 0.254], [A('type'), A('default')]], [A('fill'), [A('type'), A('background')]]]]
    unit = [A('symbol'), f'{name}_1_1'] + pins
    return [A('symbol'), name, [A('exclude_from_sim'), NO], [A('in_bom'), YES], [A('on_board'), YES],
            [A('in_pos_files'), YES], [A('duplicate_pin_numbers_are_jumpers'), NO],
            _prop('Reference', ref, -hw, top_y + 1.27, just=['left', 'bottom']),
            _prop('Value', value, hw + 0.635, bot_y - 1.27, just=['left', 'top']),
            _prop('Footprint', footprint, 0, bot_y - 5, hide=True),
            _prop('Datasheet', datasheet, 0, bot_y - 7, hide=True),
            _prop('Description', description, 0, bot_y - 9, hide=True),
            _prop('ki_keywords', keywords, 0, 0, hide=True),
            body, unit, [A('embedded_fonts'), NO]]


def build():
    syms = []
    # ------------------------------------------------------------ pSemi PE4312
    syms.append(box_symbol(
        'PE4312', 'U', 'PE4312C-Z', 'Package_DFN_QFN:QFN-20-1EP_4x4mm_P0.5mm_EP2.5x2.5mm',
        'https://www.psemi.com/pdf/datasheets/pe4312ds.pdf',
        '6-bit 31.5 dB RF digital step attenuator, 1 MHz-4 GHz, serial/parallel, 20L 4x4 QFN',
        left=[(2, 'RF1', 'passive'), None, (3, 'DATA', 'input'), (4, 'CLOCK', 'input'), (5, 'LE', 'input'),
              (13, 'P/S', 'input'), None, (7, 'PUP1', 'input'), (8, 'PUP2', 'input')],
        right=[(14, 'RF2', 'passive'), None, (1, 'C16', 'input'), (15, 'C8', 'input'), (16, 'C4', 'input'),
               (17, 'C2', 'input'), (19, 'C1', 'input'), (20, 'C0.5', 'input')],
        top=[(6, 'VDD', 'power_in'), (9, 'VDD', 'power_in')],
        bottom=[(10, 'GND', 'power_in'), (11, 'GND', 'power_in'), (12, 'VSS_EXT', 'power_in'),
                (18, 'GND', 'power_in'), (21, 'EP', 'power_in')],
        width=17.78, keywords='attenuator DSA RF'))
    # ------------------------------------------------------------ Wuerth 150141M173100 RGB LED
    # The stock Device:LED_ARGB is A/RK/GK/BK on pins 1/2/3/4. This part is NOT that: the datasheet
    # (WL-SFTW 150141M173100, rev 002.011) shows common anode on 1 but BLUE on 2, RED on 3 and
    # GREEN on 4. Pairing it with the stock symbol would have permuted the colours - the same class
    # of invisible symbol-versus-footprint error that put the wrong LED on this board in the first
    # place. Vf: red 2.0 V typ / 2.4 max, green and blue 3.2 V typ / 3.6 max, 30 mA continuous.
    syms.append(box_symbol(
        'LED_RGB_150141M173100', 'D', '150141M173100',
        'LED_SMD:LED_RGB_Wuerth-PLCC4_3.2x2.8mm_150141M173100',
        'https://www.we-online.com/katalog/datasheet/150141M173100.pdf',
        'RGB LED, PLCC-4 3.2x2.8 mm, common anode. Vf 2.0 V red, 3.2 V green/blue',
        left=[(1, 'A', 'passive')],
        right=[(3, 'RK', 'passive'), (4, 'GK', 'passive'), (2, 'BK', 'passive')],
        width=15.24, keywords='LED RGB indicator'))
    # ------------------------------------------------------------ TI BQ34Z100-R2 (SLUSF37, Table 5-1)
    syms.append(box_symbol(
        'BQ34Z100-R2', 'U', 'BQ34Z100PWR-R2', 'Package_SO:TSSOP-14_4.4x5mm_P0.65mm',
        'https://www.ti.com/lit/ds/symlink/bq34z100-r2.pdf',
        'Impedance Track fuel gauge, 1-16S Li-ion (external divider), I2C 0x55, TSSOP-14',
        left=[(4, 'BAT', 'input'), None, (9, 'SRP', 'input'), (10, 'SRN', 'input'), None, (11, 'P6/TS', 'input'),
              (5, 'CE', 'input')],
        right=[(14, 'P3/SDA', 'bidirectional'), (13, 'P4/SCL', 'input'), (12, 'P5/HDQ', 'bidirectional'), None,
               (2, 'VEN', 'passive'), (3, 'P1', 'passive'), (1, 'P2', 'passive')],
        top=[(6, 'REGIN', 'power_in'), (7, 'REG25', 'power_out')],
        bottom=[(8, 'VSS', 'power_in')],
        width=17.78, keywords='fuel gauge gas gauge battery'))
    # ------------------------------------------------------------ TI BQ29209 (SLUSA52C, DRB pin functions)
    syms.append(box_symbol(
        'BQ29209', 'U', 'BQ29209DRBR', 'Package_DFN_QFN:Texas_DRB0008A',
        'https://www.ti.com/lit/ds/symlink/bq29209.pdf',
        '2-series Li-ion overvoltage protector (4.30 V) with automatic cell balancing, VSON-8',
        left=[(1, 'VC2', 'input'), (2, 'VC1', 'input'), (3, 'VC1_CB', 'input'), (4, 'CD', 'passive')],
        right=[(8, 'OUT', 'output'), None, (6, 'CB_EN', 'input')],
        top=[(7, 'VDD', 'power_in')],
        bottom=[(5, 'GND', 'power_in'), (9, 'EP', 'passive')],
        width=12.7, keywords='cell balance overvoltage 2S'))
    return syms


def write(path):
    lib = [A('kicad_symbol_lib'), [A('version'), 20251024], [A('generator'), 'gpr_schgen'],
           [A('generator_version'), '10.0']] + build()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w').write(dump(lib) + '\n')


if __name__ == '__main__':
    write(os.path.join(os.path.dirname(__file__), '..', '..', 'hardware', 'GPR-main', 'lib', 'GPR.kicad_sym'))
