"""Datasheet-driven design rule check on the KiCad-exported netlist.

Every rule is derived from the component datasheets / integration manuals (see docs/04_block_design.md).
Writes a markdown report. Exit code 1 if any rule fails.
"""
import re
import sys

from netreport import load


def val(v):
    """Parse '4.7k', '2.2u', '100n', '51', '1M' -> float."""
    m = re.match(r'^([0-9.]+)\s*([pnumkKMR]?)', str(v))
    if not m:
        return None
    mult = {'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'm': 1e-3, 'k': 1e3, 'K': 1e3, 'M': 1e6, 'R': 1, '': 1}[m.group(2)]
    return float(m.group(1)) * mult


class Checker:
    def __init__(self, path):
        self.comps, self.pinnet, self.nets = load(path)
        self.results = []

    # ---- queries
    def n(self, ref, pin):
        full = self.pinnet.get((ref, str(pin)), '?')
        return full.split('/')[-1] if full.startswith('/') else full

    def full(self, ref, pin):
        return self.pinnet.get((ref, str(pin)), '?')

    def two_pin_between(self, net_a, net_b, prefix=None):
        """2-terminal parts with one pin on each net (full or short names)."""
        out = []
        for ref, c in self.comps.items():
            if prefix and not ref.startswith(prefix):
                continue
            pins = [p for (r, p) in self.pinnet if r == ref]
            if len(pins) != 2:
                continue
            ns = {self.n(ref, pins[0]), self.n(ref, pins[1])}
            fs = {self.full(ref, pins[0]), self.full(ref, pins[1])}
            if ({net_a, net_b} <= ns | fs) and (net_a != net_b):
                out.append(ref)
        return out

    def on_net(self, ref, pin, prefix=None):
        full = self.full(ref, pin)
        return [r for (r, p, f) in self.nets.get(full, []) if (prefix is None or r.startswith(prefix)) and r != ref]

    # ---- assertions
    def ok(self, cond, what, detail=''):
        self.results.append((bool(cond), what, detail))
        return cond

    def net_is(self, ref, pin, expect, what=None):
        got = self.n(ref, pin)
        return self.ok(got == expect, what or f'{ref}.{pin} -> {expect}', f'got {got}')

    def same_q(self, a, b):
        return self.full(*a) == self.full(*b) and self.full(*a) != '?'

    def same(self, a, b, what):
        return self.ok(self.full(*a) == self.full(*b) and self.full(*a) != '?', what,
                       f'{a}={self.full(*a)} {b}={self.full(*b)}')

    def part(self, net_a, net_b, prefix, value, what, tol=0.02):
        refs = self.two_pin_between(net_a, net_b, prefix)
        vals = [self.comps[r]['value'] for r in refs]
        good = [r for r in refs if val(self.comps[r]['value']) is not None and
                abs(val(self.comps[r]['value']) - val(value)) <= tol * val(value)]
        return self.ok(bool(good), what, f'found {list(zip(refs, vals))}')

    def pin_to_part(self, ref, pin, other_net, prefix, value, what):
        return self.part(self.full(ref, pin), other_net, prefix, value, what)


def mcu_pins(xml):
    """STM32 pin name -> package position from ST's open pin database (first occurrence)."""
    x = open(xml).read()
    out = {}
    for m in re.finditer(r'<Pin Name="([^"]+)" Position="(\d+)"', x):
        out.setdefault(m.group(1).split('-')[0].split('(')[0], int(m.group(2)))
    return out


M = mcu_pins(__import__('os').path.join(__import__('os').path.dirname(__file__), 'data', 'STM32H723ZGTx.xml'))


def run(path, out_md):
    c = Checker(path)
    V = c.comps
    note = []   # computed values

    def ref_by_value(v, sheet=None):
        return sorted([r for r, x in V.items() if x['value'] == v and (sheet is None or sheet in x['sheet'])])

    # ================================================================ POWER INPUT / CHARGER (sheet 10)
    bq = ref_by_value('BQ25792RQMR')[0]
    c.net_is(bq, 2, 'VBUS', 'BQ25792 VBUS (2) on the post-FET input bus')
    c.net_is(bq, 3, 'VBUS', 'BQ25792 VBUS (3) tied to pin 2')
    c.net_is(bq, 9, 'VIN_USB', 'BQ25792 VAC1 senses the USB-C input (before ACFET1)')
    c.net_is(bq, 8, 'VIN_DC', 'BQ25792 VAC2 senses the DC-jack input (before ACFET2)')
    c.net_is(bq, 25, 'VSYS', 'BQ25792 SYS = VSYS (NVDC system rail)')
    c.net_is(bq, 22, 'VBAT', 'BQ25792 BAT (22) = pack side VBAT')
    c.net_is(bq, 23, 'VBAT', 'BQ25792 BAT (23) = pack side VBAT')
    c.pin_to_part(bq, 18, 'VBAT', 'R', '100', 'BATP 100R to the battery (Table 7-1)')
    c.pin_to_part(bq, 20, 'GND', 'R', '8.2k', 'PROG 8.2k = 750 kHz / 2S (Table 9-1)')
    c.pin_to_part(bq, 17, 'CHG_REGN', 'R', '47k', 'ILIM_HIZ upper 47k from REGN')
    c.pin_to_part(bq, 17, 'GND', 'R', '100k', 'ILIM_HIZ lower 100k')
    note.append(('BQ25792 hardware input limit', f'V(ILIM) = 5.0 x 100/147 = {5 * 100 / 147:.2f} V -> '
                 f'{(5 * 100 / 147 - 1) / 0.8:.2f} A (VILIM = 1 V + 0.8 ohm x IINDPM)'))
    c.part('CHG_REGN', c.full(bq, 16), 'R', '5.23k', 'TS: 5.23k REGN -> TS (Figure 10-1)')
    c.pin_to_part(bq, 16, 'GND', 'R', '30.1k', 'TS: 30.1k TS -> GND')
    c.net_is(bq, 16, 'BAT_NTC', 'TS node wired to the pack 103AT NTC')
    c.net_is(bq, 5, 'CHG_REGN', 'REGN net')
    c.ok(any(V[x]['value'] == '4.7u' for x in c.on_net(bq, 5, 'C')), 'REGN 4.7 uF (Table 7-1)')
    c.ok(c.two_pin_between(c.full(bq, 4), c.full(bq, 28), 'C'), 'BTST1 47 nF to SW1')
    c.ok(c.two_pin_between(c.full(bq, 19), c.full(bq, 26), 'C'), 'BTST2 47 nF to SW2')
    L1 = c.two_pin_between(c.full(bq, 28), c.full(bq, 26), 'L')
    c.ok(L1 and V[L1[0]]['value'] == '2.2u', 'SW1-SW2 inductor 2.2 uH (750 kHz, 10.2.2.1)', str(L1))
    c.pin_to_part(bq, 24, 'GND', 'C', '1n', 'SDRV 1 nF to GND (no ship FET)')
    capsum = lambda net: sum(val(V[r]['value']) for r in c.two_pin_between(net, 'GND', 'C'))
    for net, need, what in (('VBUS', 20e-6, 'VBUS >= 2x10 uF'), ('CHG_PMID', 30e-6, 'PMID >= 3x10 uF'),
                            ('VSYS', 50e-6, 'SYS >= 5x10 uF'), ('VBAT', 20e-6, 'BAT >= 2x10 uF')):
        c.ok(capsum(net) >= need * 0.99, f'{what} (10.2.2)', f'{capsum(net) * 1e6:.1f} uF')
    c.net_is(bq, 29, 'CHG_PMID', 'PMID net (bank placed at pin 29)')
    ce = c.full(bq, 13)
    c.ok(any(V[r]['value'] == '10k' for r in c.two_pin_between(ce, 'GND', 'R')), '/CE 10k pull-down (charge enabled)')
    c.ok(any(V[r]['value'] == '22k' for r in c.two_pin_between(ce, 'BAL_OVP', 'R')), '/CE <- 22k <- BQ29209 OUT')
    note.append(('/CE on cell OV', f'8.4 V x 10/32 = {8.4 * 10 / 32:.2f} V (> VIH 1.3 V); OUT low -> 0 V'))
    c.net_is(bq, 12, 'CHG_QON_N', '/QON from the power-button FET (ship-mode exit)')
    # input FET pairs
    fets = ref_by_value('CSD17581Q3A')
    c.ok(len(fets) == 4, 'Four input FETs (two ACFET/RBFET pairs)', str(fets))
    for drv, vin in (('ACDRV1', 'VIN_USB'), ('ACDRV2', 'VIN_DC')):
        pair = [f for f in fets if c.n(f, 4) == drv]
        drains = sorted(c.n(f, 5) for f in pair)
        c.ok(len(pair) == 2 and drains == sorted(['VBUS', vin]), f'{drv}: gates of an {vin}/VBUS pair', str(drains))
        if len(pair) == 2:
            c.same((pair[0], 1), (pair[1], 1), f'{drv} pair: common source (back-to-back)')
    c.net_is(bq, 11, 'ACDRV1', 'ACDRV1 pin')
    c.net_is(bq, 10, 'ACDRV2', 'ACDRV2 pin')
    # USB-C / PD
    usb = ref_by_value('USB-C')[0]
    pd = ref_by_value('STUSB4500QTR')[0]
    c.same((usb, 'A5'), (pd, 2), 'USB-C CC1 -> STUSB4500 CC1')
    c.same((usb, 'B5'), (pd, 4), 'USB-C CC2 -> STUSB4500 CC2')
    c.same((pd, 1), (pd, 2), 'CC1DB tied to CC1 (dead-battery Rd)')
    c.same((pd, 5), (pd, 4), 'CC2DB tied to CC2 (dead-battery Rd)')
    c.net_is(pd, 24, 'VIN_USB', 'STUSB4500 VDD from VBUS')
    c.net_is(pd, 22, '+3V3', 'STUSB4500 VSYS from +3V3')
    c.pin_to_part(pd, 18, 'VIN_USB', 'R', '470', 'VBUS_VS_DISCH 470R series (50 mA discharge limit)')
    for p in (21, 23):
        c.ok(any(V[x]['value'] == '1u' for x in c.on_net(pd, p, 'C')), f'STUSB4500 pin {p} regulator 1 uF')
    for p in (6, 12, 13):
        c.net_is(pd, p, 'GND', f'STUSB4500 pin {p} (RESET/ADDR) grounded -> I2C 0x28')
    c.net_is(pd, 19, 'PD_INT_N', 'STUSB4500 ALERT -> PD_INT_N')
    c.net_is(usb, 'A4', 'VIN_USB', 'USB-C VBUS = VIN_USB')
    c.ok(any(V[d]['value'] == 'SMF20A' for d in c.on_net(usb, 'A4', 'D')), 'VIN_USB TVS SMF20A (20 V PD)')
    c.ok(any(V[d]['value'] == 'SMF18A' for d in c.two_pin_between('VIN_DC', 'GND', 'D')), 'VIN_DC TVS SMF18A')
    # battery path
    q = ref_by_value('DMP3013SFV')[0]
    c.net_is(q, 1, 'VBAT', 'Reverse-battery P-FET source = VBAT')
    c.ok(c.two_pin_between(c.full(q, 5), c.full(ref_by_value('BATTERY 2S')[0], 1), 'F'),
         'P-FET drain -> polyfuse -> pack +')
    c.ok(any(V[r]['value'] == '100k' for r in c.two_pin_between(c.full(q, 4), 'GND', 'R')), 'P-FET gate 100k to GND')
    jb = ref_by_value('BATTERY 2S')[0]
    c.net_is(jb, 4, 'BAT_N', 'Pack - on BAT_N (cell side of the shunt)')
    c.net_is(jb, 2, 'BAT_MID', 'Pack midpoint')
    c.net_is(jb, 3, 'BAT_NTC', 'Pack NTC')
    sh = c.two_pin_between('BAT_N', 'GND', 'R')
    c.ok(sh and V[sh[0]]['value'] == '10m', '10 mOhm shunt BAT_N -> GND', str(sh))
    note.append(('Shunt at 5 A', '50 mV (< 125 mV gauge range), 0.25 W in a 1 W 2512'))
    # gauge
    gg = ref_by_value('BQ34Z100PWR-R2')[0]
    c.net_is(gg, 6, '+3V3_AON', 'BQ34Z100 REGIN from +3V3_AON (2.7-4.5 V)')
    c.net_is(gg, 5, '+3V3_AON', 'BQ34Z100 CE high')
    c.ok(any(V[x]['value'] == '1u' for x in c.on_net(gg, 7, 'C')), 'REG25 1 uF')
    c.ok(any(V[x]['value'] == '100n' for x in c.on_net(gg, 6, 'C')), 'REGIN 100 nF')
    c.pin_to_part(gg, 4, 'VBAT', 'R', '165k', 'BAT divider top 165k')
    c.pin_to_part(gg, 4, 'GND', 'R', '16.5k', 'BAT divider bottom 16.5k')
    note.append(('Gauge BAT input', f'8.4 V -> {8.4 * 16.5 / 181.5:.3f} V; full scale (0.9 V) at '
                 f'{0.9 * 181.5 / 16.5:.2f} V'))
    c.pin_to_part(gg, 9, 'SNS_P', 'R', '100', 'SRP 100R to the cell-side Kelvin tap')
    c.pin_to_part(gg, 10, 'SNS_N', 'R', '100', 'SRN 100R to the system-side Kelvin tap')
    c.ok(c.two_pin_between(c.full(gg, 9), c.full(gg, 10), 'C'), 'SRP-SRN 100 nF differential filter')
    for nt in [r for r in V if r.startswith('NT')]:
        ends = {c.n(nt, 1), c.n(nt, 2)}
        c.ok(ends in ({'BAT_N', 'SNS_P'}, {'GND', 'SNS_N'}), f'{nt} Kelvin tie {sorted(ends)}')
    c.net_is(gg, 14, 'SYS_SDA', 'BQ34Z100 SDA')
    c.net_is(gg, 13, 'SYS_SCL', 'BQ34Z100 SCL')
    # balancer
    bal = ref_by_value('BQ29209DRBR')[0]
    c.net_is(bal, 5, 'BAT_N', 'BQ29209 GND on BAT_N (cell negative)')
    c.net_is(bal, 6, 'BAT_N', 'CB_EN low = automatic balancing')
    c.net_is(bal, 8, 'BAL_OVP', 'OUT -> BAL_OVP')
    c.pin_to_part(bal, 7, 'VBAT', 'R', '100', 'VDD RVD 100R (7.6)')
    c.pin_to_part(bal, 1, 'VBAT', 'R', '360', 'VC2 360R from the top cell (RIN 100-1k, RCB 100-4.7k)')
    c.pin_to_part(bal, 2, 'BAT_MID', 'R', '360', 'VC1 360R from the midpoint')
    c.pin_to_part(bal, 3, 'BAT_MID', 'R', '360', 'VC1_CB 360R from the midpoint')
    c.ok(c.two_pin_between(c.full(bal, 1), c.full(bal, 2), 'C'), 'CIN VC2-VC1')
    c.pin_to_part(bal, 2, 'BAT_N', 'C', '100n', 'CIN VC1-GND')
    c.pin_to_part(bal, 4, 'BAT_N', 'C', '330n', 'CD 330 nF (~3 s OV delay)')
    # ================================================================ POWER (sheet 1)
    for ref in ref_by_value('TPS62130RGTR'):
        vin = c.n(ref, 10)
        c.ok(vin == 'VSYS', f'{ref} VIN on VSYS (charger NVDC output)', vin)
        c.net_is(ref, 13, 'PWR_EN', f'{ref} EN = PWR_EN')
        c.net_is(ref, 7, 'GND', f'{ref} FSW low = 2.5 MHz')
        c.net_is(ref, 8, 'GND', f'{ref} DEF low = nominal Vout')
        vos = c.full(ref, 14)
        fb = c.full(ref, 5)
        top = c.two_pin_between(vos, fb, 'R')
        bot = c.two_pin_between(fb, 'GND', 'R')
        if c.ok(top and bot, f'{ref} feedback divider present', f'{top} {bot}'):
            r1, r2 = val(V[top[0]]['value']), val(V[bot[0]]['value'])
            vout = 0.8 * (1 + r1 / r2)
            note.append((f'{ref} output ({c.n(ref, 14)})', f'{vout:.3f} V (0.8 V x (1 + {V[top[0]]["value"]}/{V[bot[0]]["value"]}))'))
            if c.n(ref, 14) == '+3V3':
                c.ok(abs(vout - 3.3) < 0.05, f'{ref} +3V3 within 1.5 %', f'{vout:.3f}')
            else:
                c.ok(3.7 < vout < 3.9, f'{ref} RF pre-regulator 3.7-3.9 V (LDO headroom)', f'{vout:.3f}')
        c.pin_to_part(ref, 9, 'GND', 'C', '3.3n', f'{ref} soft-start 3.3 nF')
        L = c.two_pin_between(c.full(ref, 1), vos, 'L')
        c.ok(L and V[L[0]]['value'] == '2.2u', f'{ref} 2.2 uH inductor SW->VOUT', str(L))
    for ref in ref_by_value('TPS7A2033PDBVR'):
        c.net_is(ref, 1, '+3V8_RF', f'{ref} TPS7A20 input from +3V8_RF')
        out = c.n(ref, 5)
        caps = c.on_net(ref, 5, 'C')
        c.ok(any(val(V[x]['value']) >= 1e-6 for x in caps), f'{ref} ({out}) output cap >= 1 uF', str(caps))
    note.append(('TPS7A20 headroom', '3.79 V in -> 3.30 V out: 0.49 V vs 0.2 V max dropout at 300 mA'))
    aon = [r for r in ref_by_value('MCP1703AT-3302E/CB')][0]
    c.ok('VBAT' in {c.n(aon, p) for p in ('1', '2', '3')}, '+3V3_AON LDO fed from VBAT (alive in ship mode)')
    aux = ref_by_value('MCP1703AT-5002E/CB')[0]
    c.ok('VSYS' in {c.n(aux, p) for p in ('1', '2', '3')}, '+5V_AUX LDO fed from VSYS')
    btn = [r for r in ref_by_value('BAT54C')]
    c.ok(any({c.n(d, 1), c.n(d, 2)} == {'VBAT', 'VSYS'} for d in btn), 'Power button fed from VBAT OR VSYS (BAT54C)')
    qon = ref_by_value('BSS138')[0]
    c.net_is(qon, 3, 'CHG_QON_N', 'BSS138 drain -> charger /QON')
    c.net_is(qon, 1, 'PWR_BTN', 'BSS138 gate on the button sense node')
    note.append(('QON FET gate', f'{6.0 * 47 / 147:.2f} V at 6.0 V pack (BSS138 Vth max 1.5 V)'))
    note.append(('PWR_EN from button', f'{8.4 * 100 / 147 - 0.3:.2f} V at 8.4 V (47k/100k, BAT54C), '
                 f'{6.0 * 100 / 147 - 0.3:.2f} V at 6.0 V; TPS62130 EN VIH 0.9 V'))
    note.append(('PWR_BTN sense', f'{8.4 * 47 / 147:.2f} V max at MCU PC13'))
    note.append(('VBAT_SENSE', f'ratio {330 / 1330:.3f}; 8.4 V -> {8.4 * 330 / 1330:.2f} V; divider draw {8.4 / 1.33:.1f} uA'))
    # ================================================================ MCU (LQFP-144, pins by name from ST open pin data)
    mcu = ref_by_value('STM32H723ZGT6')[0]
    for p in (17, 30, 39, 52, 62, 72, 84, 108, 121, 131, 144):
        c.net_is(mcu, p, '+3V3', f'STM32 VDD pin {p}')
    c.net_is(mcu, 95, '+3V3', 'STM32 VDD33USB (95)')
    c.net_is(mcu, 143, '+3V3', 'STM32 PDR_ON high (143)')
    for p in (16, 38, 51, 61, 83, 94, 107, 120, 130, 31):
        c.net_is(mcu, p, 'GND', f'STM32 VSS/VSSA pin {p}')
    c.net_is(mcu, 33, '+3V3A', 'STM32 VDDA on analog LDO')
    c.net_is(mcu, 32, '+3V3A', 'STM32 VREF+ on analog LDO (= FDA VOCM x2)')
    c.net_is(mcu, 6, '+3V3_AON', 'STM32 VBAT on always-on rail')
    for p in (71, 106):
        c.pin_to_part(mcu, p, 'GND', 'C', '2.2u', f'VCAP pin {p}: 2.2 uF')
    c.pin_to_part(mcu, M['BOOT0'], 'GND', 'R', '10k', 'BOOT0 10k pull-down')
    c.pin_to_part(mcu, M['NRST'], 'GND', 'C', '100n', 'NRST 100 nF')
    c.ok(c.two_pin_between(c.full(mcu, M['PC14']), c.full(mcu, M['PC15']), 'Y'), 'LSE crystal across PC14/PC15')
    c.net_is(mcu, M['PH0'], 'CLK_25M_MCU', 'HSE bypass clock on PH0')
    c.ok(c.two_pin_between(c.full(mcu, M['PA5']), 'RF_SCK', 'R'), 'SPI1 SCK (PA5) -> 330R -> RF_SCK')
    c.ok(c.two_pin_between(c.full(mcu, M['PA7']), 'RF_MOSI', 'R'), 'SPI1 MOSI (PA7) -> 330R -> RF_MOSI')
    c.ok(c.two_pin_between(c.full(mcu, M['PF4']), 'OSPI_CLK', 'R'), 'OCTOSPIM P2 CLK (PF4) -> 22R -> OSPI_CLK')
    decs = c.two_pin_between('+3V3', 'GND', 'C')
    c.ok(sum(1 for r in decs if V[r]['value'] == '100n' and V[r]['sheet'].startswith('MCU')) >= 12,
         'MCU: 100 nF per VDD pin (11) + VDD33USB')
    # ================================================================ CROSS-SHEET BUSES
    panel = ref_by_value('IO_PANEL')[0]     # ESP32 + operator controls moved to a lid panel board
    rtk = ref_by_value('RTK_ADDON')[0]      # RTK GNSS moved to an optional mezzanine
    imu = ref_by_value('ISM330DHCXTR')[0]
    mag = ref_by_value('LIS2MDLTR')[0]
    sd = ref_by_value('microSD')[0]
    pairs = [
        # Lines the panel board drives reach the MCU directly; the ones this board drives go
        # through a 33 R series termination and are checked separately below.
        ('PE13', (panel, 6), 'SPI4_MISO (PE13) <- J701.6 (ESP32 FSPIQ)'),
        ('PE15', (panel, 10), 'ESP handshake -> J701.10 -> PE15 (EXTI)'),
        ('PA10', (panel, 12), 'USART1_RX (PA10) <- J701.12 (ESP32 UART1 TX)'),
        ('PD0', (panel, 16), 'STM32 PD0 -> J701.16 -> ESP32 EN'),
        ('NRST', (panel, 18), 'ESP32 -> J701.18 -> STM32 NRST (OTA)'),
        ('BOOT0', (panel, 20), 'ESP32 -> J701.20 -> STM32 BOOT0 (OTA)'),
        ('PA8', (panel, 32), 'buzzer PWM (PA8, TIM1) -> J701.32'),
        ('PA15', (panel, 26), 'LED_R -> J701.26'),
        ('PB4', (panel, 28), 'LED_G -> J701.28'),
        ('PB5', (panel, 30), 'LED_B -> J701.30'),
        ('PD3', (panel, 34), 'SCAN: J701.34 parallels the handle trigger on TRIG_N (PD3)'),
        ('PD4', (panel, 36), 'MARK: J701.36 parallels the handle trigger on MARK_N (PD4)'),
        ('PA2', (rtk, 4), 'USART2_TX (PA2) -> J801.4 RXD (add-on UART1)'),
        ('PA3', (rtk, 2), 'USART2_RX (PA3) <- J801.2 TXD (add-on UART1)'),
        ('PA0', (rtk, 10), 'add-on TIMEPULSE -> J801.10 -> PA0 (TIM2_CH1 capture)'),
        ('PA1', (rtk, 12), 'PA1 (TIM2_CH2 compare) -> J801.12 EXTINT'),
        ('PD5', (rtk, 14), 'PD5 -> J801.14 RESET_N'),
        ('PD6', (rtk, 16), 'add-on RTK_STAT -> J801.16 -> PD6'),
        ('PB13', (imu, 13), 'SPI2_SCK (PB13) -> IMU SPC'),
        ('PB15', (imu, 14), 'SPI2_MOSI (PB15) -> IMU SDI'),
        ('PB14', (imu, 1), 'SPI2_MISO (PB14) <- IMU SDO'),
        ('PB12', (imu, 12), 'PB12 -> IMU CS'),
        ('PB8', (imu, 4), 'IMU INT1 -> PB8'),
        ('PB6', (mag, 1), 'I2C1_SCL (PB6) -> LIS2MDL SCL'),
        ('PB7', (mag, 4), 'I2C1_SDA (PB7) <-> LIS2MDL SDA'),
        ('PB6', (bq, 14), 'I2C1_SCL -> BQ25792 SCL'),
        ('PB7', (bq, 15), 'I2C1_SDA <-> BQ25792 SDA'),
        ('PB6', (pd, 7), 'I2C1_SCL -> STUSB4500 SCL'),
        ('PB7', (pd, 8), 'I2C1_SDA <-> STUSB4500 SDA'),
        ('PB6', (gg, 13), 'I2C1_SCL -> BQ34Z100 SCL'),
        ('PB7', (gg, 14), 'I2C1_SDA <-> BQ34Z100 SDA'),
        ('PB9', (mag, 7), 'LIS2MDL DRDY -> PB9'),
        ('PC8', (sd, 7), 'SDMMC1_D0 (PC8) <-> DAT0'),
        ('PC9', (sd, 8), 'SDMMC1_D1 (PC9) <-> DAT1'),
        ('PC10', (sd, 1), 'SDMMC1_D2 (PC10) <-> DAT2'),
        ('PC11', (sd, 2), 'SDMMC1_D3 (PC11) <-> DAT3'),
        ('PD2', (sd, 3), 'SDMMC1_CMD (PD2) <-> CMD'),
        ('PD1', (sd, 9), 'card detect -> PD1'),
        ('PD12', (bq, 21), 'BQ25792 /INT -> PD12'),
        ('PD13', (pd, 19), 'STUSB4500 ALERT -> PD13'),
    ]
    for pin, b, what in pairs:
        c.same((mcu, M[pin]), b, what)
    c.ok(c.two_pin_between(c.full(mcu, M['PC12']), c.full(sd, 5), 'R'), 'SDMMC1_CK (PC12) -> 22R -> card CLK')
    # USB
    u101 = ref_by_value('USBLC6-2SC6')[0]
    c.same((mcu, M['PA11']), (u101, 6), 'USB DM (PA11) via USBLC6')
    c.same((mcu, M['PA12']), (u101, 4), 'USB DP (PA12) via USBLC6')
    c.same((usb, 'A7'), (u101, 1), 'USB-C D- (A7/B7) to USBLC6 I/O1')
    c.same((usb, 'A6'), (u101, 3), 'USB-C D+ (A6/B6) to USBLC6 I/O2')
    c.same((bq, 7), (u101, 6), 'BQ25792 D- on the protected USB pair (BC1.2)')
    c.same((bq, 6), (u101, 4), 'BQ25792 D+ on the protected USB pair (BC1.2)')
    c.net_is(u101, 5, '+3V3', 'USBLC6 VBUS reference on +3V3 (VBUS reaches 20 V)')
    # ================================================================ EXPANSION / CLOCK / MEMORY (sheet 11)
    jx = ref_by_value('EXPANSION')[0]
    for pin, mpin in ((5, 'PF7'), (6, 'PF8'), (7, 'PF9'), (9, 'PF6'), (11, 'PF10'), (13, 'PF14'), (14, 'PF15'),
                      (8, 'PG9'), (10, 'PG14'), (17, 'PF12'), (18, 'PF13'), (19, 'PF5'), (20, 'PG4'), (21, 'PG6'),
                      (22, 'PG7')):
        r = c.two_pin_between(c.full(jx, pin), c.full(mcu, M[mpin]), 'R')
        c.ok(r and V[r[0]]['value'] == '33', f'Expansion pin {pin} <- 33R <- {mpin}', str(r))
    for pin, net in ((1, 'VSYS_EXP'), (2, 'VSYS_EXP'), (3, '+3V3_EXP')):
        c.net_is(jx, pin, net, f'Expansion pin {pin} = {net}')
    esd_nets = {c.full(jx, p) for p in range(5, 29) if c.n(jx, p) not in ('GND',)}
    esd_parts = ref_by_value('TPD4E05U06DQAR')
    protected = {c.full(e, p) for e in esd_parts for p in (1, 2, 4, 5)}
    c.ok(esd_nets <= protected, 'Every expansion signal pin has a TPD4E05U06 channel',
         str(sorted(n.split('/')[-1] for n in esd_nets - protected)))
    for pin, mpin in ((27, 'PC2_C'), (28, 'PC3_C')):
        c.ok(c.two_pin_between(c.full(jx, pin), c.full(mcu, M[mpin]), 'R'), f'AIN pin {pin} -> 1k -> {mpin}')
    ef = ref_by_value('TPS259621DDAR')[0]
    c.net_is(ef, 4, 'VSYS', 'eFuse input on VSYS')
    c.net_is(ef, 5, 'VSYS_EXP', 'eFuse output = VSYS_EXP')
    c.pin_to_part(ef, 7, 'GND', 'R', '909', 'ILM 909R = 1.0 A (SLVSET8A)')
    c.same((ef, 3), (mcu, M['PG3']), 'eFuse EN from PG3 (EXP_PWR_EN)')
    ls = [r for r in ref_by_value('TPS22919DCKR') if c.n(r, 6) == '+3V3_EXP'][0]
    c.same((ls, 3), (mcu, M['PG3']), '+3V3_EXP load switch shares EXP_PWR_EN')
    buf = ref_by_value('SN74LVC1G125DBVR')
    c.ok(any(c.same_q((b, 2), (mcu, M['PG13'])) for b in buf), 'SYNC_OUT buffer driven by PG13 (TIM23_CH2)')
    c.ok(any(c.n(b, 2) == 'GNSS_PPS' for b in buf),
         'PPS_OUT buffer driven by the time pulse from the RTK add-on header')
    sin = ref_by_value('SN74LVC1G17DBVR')[0]
    c.same((sin, 4), (mcu, M['PF11']), 'SYNC_IN Schmitt output -> PF11 (TIM24_CH1)')
    cmpr = ref_by_value('TLV3501AIDBVR')[0]
    c.net_is(cmpr, 6, 'GND', 'TLV3501 SHDN low = enabled')
    c.net_is(cmpr, 4, '+3V3_CLK', 'TLV3501 on the clean clock rail')
    mux = ref_by_value('SN74LVC2G157DCUR')[0]
    c.net_is(mux, 2, 'CLK_EXT', 'Reference mux B = squared external clock')
    c.same((mux, 6), (mcu, M['PG5']), 'Reference mux select from PG5 (CLK_SEL)')
    c.ok(any(V[r]['value'] == '10k' for r in c.two_pin_between(c.full(mux, 6), 'GND', 'R')),
         'CLK_SEL 10k pull-down: onboard XO by default')
    c.net_is(mux, 7, 'GND', 'Mux /G low (enabled)')
    xo = ref_by_value('ECS-2520MV-250-BN-TR')[0]
    c.ok(c.two_pin_between(c.full(xo, 3), c.full(mux, 1), 'R'), 'XO -> 22R -> mux A')
    lvc = ref_by_value('74LVC3G34DCUR')[0]
    c.same((mux, 5), (lvc, 1), 'Mux Y drives the 3-way reference buffer')
    c.ok(c.two_pin_between(c.full(cmpr, 5), c.full(mcu, M['PG8']), 'R'), 'CLK_EXT_MON -> PG8 (TIM8_ETR) via 100R')
    jm = ref_by_value('MEM_ADDON')[0]
    for pin, mpin in ((7, 'PG12'), (8, 'PG15'), (9, 'PF0'), (10, 'PF1'), (11, 'PF2'), (12, 'PF3'), (15, 'PG0'),
                      (16, 'PG1'), (17, 'PG10'), (18, 'PG11')):
        c.same((jm, pin), (mcu, M[mpin]), f'Memory header pin {pin} = {mpin} (OCTOSPIM P2)')
    c.net_is(jm, 5, 'OSPI_CLK', 'Memory header CLK')
    for p in (1, 2):
        c.net_is(jm, p, '+3V3', f'Memory header pin {p} +3V3')

    # ================================================================ ADC path
    fda = ref_by_value('THS4521IDGK')
    for f in fda:
        c.net_is(f, 3, '+3V3A', f'{f} VS+ = +3V3A (VOCM default = VREF+/2)')
        c.net_is(f, 6, 'GND', f'{f} VS- = GND')
        c.net_is(f, 7, '+3V3A', f'{f} PD high = enabled')
        c.ok(c.two_pin_between(c.full(f, 5), c.full(f, 8), 'R'), f'{f} Rf OUT- -> IN+')
        c.ok(c.two_pin_between(c.full(f, 4), c.full(f, 1), 'R'), f'{f} Rf OUT+ -> IN-')
        rf = c.two_pin_between(c.full(f, 4), c.full(f, 1), 'R')
        cf = c.two_pin_between(c.full(f, 4), c.full(f, 1), 'C')
        if rf and cf:
            import math
            fc = 1 / (2 * math.pi * val(V[rf[0]]['value']) * val(V[cf[0]]['value']))
            note.append((f'{f} IF bandwidth', f'{fc / 1e3:.0f} kHz (Rf {V[rf[0]]["value"]} || Cf {V[cf[0]]["value"]})'))
            note.append((f'{f} differential gain', f'{val(V[rf[0]]["value"]) / (330 + 171):.1f} V/V '
                         '(Rf / (Rg + mixer 200R||1.2k source))'))
    # ADC routing: find which FDA feeds which ADC pair
    for pin, name in (('PC4', 'ADC_REF_P'), ('PC5', 'ADC_REF_N'), ('PB1', 'ADC_MEAS_P'), ('PB0', 'ADC_MEAS_N')):
        c.net_is(mcu, M[pin], name, f'STM32 {pin} = {name} (ADC differential pair)')
    for f in fda:
        o4 = c.two_pin_between(c.full(f, 4), 'ADC_REF_P', 'R') + c.two_pin_between(c.full(f, 4), 'ADC_MEAS_P', 'R')
        c.ok(o4, f'{f} OUT+ -> 47R -> ADC P input', str(o4))
    # ================================================================ SYNTHESIZERS
    for adf in ref_by_value('ADF4351BCPZ'):
        rail = c.n(adf, 10)
        for p in (6, 16, 17, 28, 32):
            c.net_is(adf, p, rail, f'{adf} pin {p} on {rail} (VP/VVCO/DVDD/SDVDD = AVDD)')
        for p in (8, 9, 11, 18, 21, 27, 31, 33):
            c.net_is(adf, p, 'GND', f'{adf} ground pin {p}')
        c.pin_to_part(adf, 22, 'GND', 'R', '4.7k', f'{adf} RSET 4.7k (ICP 5.4 mA full scale)')
        c.net_is(adf, 4, rail, f'{adf} CE high')
        cp, vt = c.full(adf, 7), c.full(adf, 20)
        c.part(cp, 'GND', 'C', '2.7n', f'{adf} loop filter C1 2.7 nF')
        c.part(cp, vt, 'R', '1k', f'{adf} loop filter R2 1k')
        c.part(vt, 'GND', 'C', '680p', f'{adf} loop filter C3 680 pF')
        r1 = [r for r in c.on_net(adf, 7, 'R') if V[r]['value'] == '360']
        c.ok(r1, f'{adf} loop filter R1 360R (+C2 47 nF)', str(r1))
        for p in (12, 13, 14, 15):
            c.ok(any(V[r]['value'] == '51' for r in c.two_pin_between(c.full(adf, p), rail, 'R')),
                 f'{adf} RFOUT pin {p}: 51R pull-up to VVCO rail')
            c.ok(any(V[x]['value'] == '1n' for x in c.on_net(adf, p, 'C')), f'{adf} RFOUT pin {p}: 1 nF DC block')
        c.ok(any(V[x]['value'] == '1n' for x in c.on_net(adf, 29, 'C')), f'{adf} REFIN AC-coupled 1 nF')
        for p in (19, 23, 24):
            c.ok(any(V[x]['value'] == '100n' for x in c.on_net(adf, p, 'C')), f'{adf} pin {p} 100 nF decoupling')
    tx, lo = ref_by_value('ADF4351BCPZ')
    c.net_is(tx, 26, 'TX_RF_GATE', 'TX PLL PDBRF gated by hardware deadman')
    gate = ref_by_value('SN74LVC1G02DBVR')[0]
    c.same((gate, 1), (mcu, M['PE6']), 'Deadman NOR input A = PE6 (TX_EN_N)')
    c.net_is(gate, 2, 'TRIG_N', 'Deadman NOR input B = SCAN trigger')
    c.ok(c.two_pin_between(c.full(gate, 4), 'TX_RF_GATE', 'R'), 'Deadman output -> 1k -> TX_RF_GATE')
    c.ok(any(V[r]['value'] == '10k' for r in c.two_pin_between(c.full(gate, 1), '+3V3', 'R')),
         'TX_EN_N pulled up (TX off during MCU reset)')
    # ================================================================ RF FRONT END
    dsas = ref_by_value('PE4312C-Z')
    for d in dsas:
        rail = c.n(d, 6)
        c.net_is(d, 9, rail, f'{d} VDD pins tied')
        c.net_is(d, 13, rail, f'{d} P/S high = serial mode')
        c.net_is(d, 12, 'GND', f'{d} VSS_EXT grounded (internal negative supply)')
        c.ok(any(V[r]['value'] == '10k' for r in c.on_net(d, 3, 'R')), f'{d} DATA 10k series (datasheet)')
        c.ok(any(V[r]['value'] == '10k' for r in c.on_net(d, 1, 'R')), f'{d} C16 10k series (datasheet)')
    c.net_is(dsas[0], 15, '+3V3_RF', 'TX DSA powers up at max attenuation (bits high)')
    c.net_is(dsas[1], 15, 'GND', 'RX DSA powers up at 0 dB')
    for a in ref_by_value('TRF37A73IDSGR'):
        c.net_is(a, 1, '+3V3_RF', f'{a} VCC 3.3 V')
        for p in (3, 4, 6, 8, 9):
            c.net_is(a, p, 'GND', f'{a} pin {p} grounded (NC pins tied to GND per datasheet)')
        c.ok(any(V[r]['value'] == '10k' for r in c.two_pin_between(c.full(a, 5), '+3V3_RF', 'R')),
             f'{a} PWDN pulled high (off by default)')
        c.ok(c.on_net(a, 7, 'L'), f'{a} RFOUT bias choke')
        c.ok(any(V[x]['value'] == '1n' for x in c.on_net(a, 2, 'C')), f'{a} RFIN DC block')
    for sw in ref_by_value('AS179-92LF'):
        c.net_is(sw, 2, 'GND', f'{sw} GND')
        c.ok(c.n(sw, 4) != c.n(sw, 6), f'{sw} V1/V2 driven by separate (complementary) lines')
        for p in (1, 3, 5):
            c.ok(any(V[x]['value'] == '1n' for x in c.on_net(sw, p, 'C')), f'{sw} RF port pin {p} DC-blocked')
    for m in ref_by_value('LT5560EDD#PBF'):
        c.net_is(m, 7, '+3V3_RF', f'{m} VCC')
        c.net_is(m, 2, 'MIX_EN', f'{m} EN from MCU')
        c.net_is(m, 9, 'GND', f'{m} exposed pad GND')
        c.ok(any(V[r]['value'] == '3' for r in c.two_pin_between(c.full(m, 4), 'GND', 'R')),
             f'{m} IN- bias return 3R (sets ~10 mA)')
        c.ok(c.on_net(m, 3, 'FB'), f'{m} IN+ DC return via ferrite + inductor')
        for p in (5, 6):
            c.ok(any(V[r]['value'] == '200' for r in c.two_pin_between(c.full(m, p), '+3V3_RF', 'R')),
                 f'{m} OUT pin {p}: 200R pull-up (low-IF load)')
        c.ok(any(V[x]['value'] == '1n' for x in c.on_net(m, 8, 'C')), f'{m} LO+ DC block')
        c.ok(any(V[x]['value'] == '1n' for x in c.on_net(m, 1, 'C')), f'{m} LO- DC block')
    # ================================================================ review fixes, locked in
    # Each of these closes a design-review blocker. They are rules rather
    # than comments so the fix cannot be undone by a later edit without the build failing.

    # Blocker 1: PWR_EN must hold up across an MCU reset, or a watchdog reset powers the unit off.
    pwr_en_caps = [r for r in V if r.startswith('C') and 'PWR_EN' in {c.n(r, '1'), c.n(r, '2')}]
    big = [r for r in pwr_en_caps if (val(V[r]['value']) or 0) >= 2.2e-6]
    c.ok(bool(big), 'PWR_EN has hold-up capacitance (>= 2.2 uF) to ride out an MCU reset',
         f'caps on PWR_EN: {[(r, V[r]["value"]) for r in pwr_en_caps]}')

    # Blocker 2 of the level plan: the REF channel has no DSA, so its pad must be 20 dB not 10.
    ref_pad = [r for r in ref_by_value('249') if r.startswith('R')]
    c.ok(bool(ref_pad), 'REF channel pad is 20 dB (249 R series): it cannot auto-range',
         str(ref_pad))

    # Blocker 5: the deadman must reach something that actually stops RF. PDB_RF mutes to -40 dBm
    # and is not documented as overriding software, so the PA power-down is OR-ed with TRIG_N.
    org = ref_by_value('SN74LVC1G32DBVR')
    c.ok(bool(org), 'PA power-down deadman gate fitted (74LVC1G32)')
    if org:
        g = org[0]
        ins = {c.n(g, '1'), c.n(g, '2')}
        c.ok('TRIG_N' in ins, 'PA deadman gate takes the SCAN trigger', str(ins))
        c.ok(c.n(g, '4') == 'TXAMP_PD', 'PA deadman gate drives the amplifier power-down',
             c.n(g, '4'))

    # Blocker 4 (the RGB status LED) is now checked on the panel board, in run_io() below: the
    # part moved there with the rest of the operator controls. What this board still owes it is
    # the +5V_AUX rail on J701.27, checked with the rest of the header pinout.

    # ================================================================ GNSS / sensors / ESP
    # The RTK add-on header: the module, its LDO, SMA and bias tee are checked in the add-on's own
    # project (tools/schgen/build_rtk.py). Here we only check what the main board owes it.
    c.net_is(rtk, 1, '+3V8_RF', 'RTK header: LDO input rail to the add-on')
    c.net_is(rtk, 5, '+3V3_AON', 'RTK header: always-on backup for hot start')
    for pin in (3, 7, 9, 11, 13, 15):
        c.net_is(rtk, pin, 'GND', f'RTK header pin {pin} is a ground return')
    for pin, net in ((2, 'GNSS_TXD'), (6, 'GNSS_TXD2'), (10, 'GNSS_PPS'), (16, 'GNSS_RTK')):
        pr = c.on_net(rtk, pin, 'R')
        c.ok(bool(pr), f'RTK header {net} is held so it cannot float with no add-on fitted', str(pr))
    # ---------------------------------------------------------------- I/O panel header (J701)
    # The ESP32, the status LED, the buzzer and POWER / SCAN / MARK are on the panel board and are
    # checked in its own project (tools/schgen/build_io.py). Here we check what this board owes it:
    # the pinout, the rails, and the series terminations on the lines this board drives.
    for pin, net in ((1, '+3V3'), (17, '+3V3'), (27, '+5V_AUX')):
        c.net_is(panel, pin, net, f'panel header pin {pin} carries {net}')
    ground_pins = [p for p in range(1, 41, 2) if p not in (1, 17, 27)]
    c.ok(all(c.n(panel, p) == 'GND' for p in ground_pins),
         f'panel header: the other {len(ground_pins)} odd pins are all ground returns',
         'odd pins power/ground, even pins signals - a ground beside every signal')
    c.ok(all(c.n(panel, p) not in ('GND', '+3V3', '+5V_AUX') for p in range(2, 41, 2)),
         'panel header: no even pin carries a rail')
    for pin, mcu_pin, what in ((2, 'PE12', 'SPI4 SCK'), (4, 'PE14', 'SPI4 MOSI'),
                               (8, 'PE11', 'SPI4 NSS'), (14, 'PA9', 'USART1 TX')):
        c.ok(c.two_pin_between(c.full(mcu, M[mcu_pin]), c.full(panel, pin), 'R'),
             f'{what} ({mcu_pin}) -> 33R series termination -> J701.{pin}')
    c.ok(c.two_pin_between(c.full(rtk, 6), c.full(panel, 22), 'R'),
         'RTK GNSS_TXD2 -> 33R -> J701.22 (the ESP32 relays it to the phone)')
    c.same((rtk, 8), (panel, 24), 'ESP32 RTCM3 out -> J701.24 -> J801.8 (ZED-F9P UART2 in)')
    # The POWER button is on the panel too. Its feed must be current limited so a damaged ribbon
    # cannot short the pack: 1 k against 8.4 V is 8.4 mA.
    c.ok(any(V[r]['value'] == '1k' for r in c.on_net(panel, 38, 'R')),
         'POWER button feed is limited by a 1k, so the ribbon cannot short the battery',
         str([(r, V[r]['value']) for r in c.on_net(panel, 38, 'R')]))
    c.ok(any(V[r]['value'] == '47k' for r in c.on_net(panel, 40, 'R')),
         'POWER button return still goes through the 47k into the PWR_EN diode')
    c.ok(len(c.two_pin_between('+3V3', 'GND', 'R')) >= 0 and
         all(c.n(panel, p) != '?' for p in range(1, 41)),
         'panel header: all 40 pins are connected')

    c.net_is(imu, 12, 'IMU_CS', 'ISM330DHCX CS driven (SPI mode)')
    c.net_is(imu, 2, 'GND', 'ISM330DHCX SDx tied (datasheet)')
    c.net_is(imu, 3, 'GND', 'ISM330DHCX SCx tied (datasheet)')
    c.net_is(mag, 3, '+3V3', 'LIS2MDL CS high = I2C')
    c.pin_to_part(mag, 5, 'GND', 'C', '220n', 'LIS2MDL C1 220 nF')

    # ---------------------------------------------------------------- report
    npass = sum(1 for r in c.results if r[0])
    nfail = len(c.results) - npass
    lines = ['# Design Rule Check (datasheet-derived)', '',
             f'Netlist: `{path.split("/")[-1]}` exported by kicad-cli from the generated schematic.', '',
             f'**{npass} passed, {nfail} failed** out of {len(c.results)} checks.', '',
             '## Computed operating points', '', '| Item | Value |', '|---|---|']
    lines += [f'| {a} | {b} |' for a, b in note]
    lines += ['', '## Checks', '', '| Result | Check | Detail |', '|---|---|---|']
    for okk, what, det in c.results:
        lines.append(f'| {"PASS" if okk else "**FAIL**"} | {what} | {det if not okk else ""} |')
    open(out_md, 'w').write('\n'.join(lines) + '\n')
    for okk, what, det in c.results:
        if not okk:
            print('FAIL', what, det)
    print(f'{npass} passed, {nfail} failed')
    for a, b in note:
        print(f'  {a}: {b}')
    return nfail


def run_io(path, out_md):
    """Datasheet rules for the I/O panel board (hardware/GPR-IO).

    These are the rules that used to run against the main board and moved with their parts. They
    are here rather than deleted because a rule that stops running is a rule that stops protecting
    anything -- the RGB LED blocker in particular was found by exactly this check.
    """
    c = Checker(path)
    V = c.comps

    def ref_by_value(v):
        return [r for r, d in V.items() if d['value'] == v]

    esp = ref_by_value('ESP32-S3-WROOM-1-N16R8')[0]
    j = ref_by_value('IO_PANEL')[0]

    # ---- the ribbon back to the main board must mirror J701 exactly
    for pin, net in ((1, '+3V3'), (17, '+3V3'), (27, '+5V_AUX')):
        c.net_is(j, pin, net, f'J101 pin {pin} carries {net}, matching J701')
    ground_pins = [p for p in range(1, 41, 2) if p not in (1, 17, 27)]
    c.ok(all(c.n(j, p) == 'GND' for p in ground_pins),
         f'J101: the other {len(ground_pins)} odd pins are ground returns')
    for pin, net in ((2, 'ESP_SCK'), (4, 'ESP_MOSI'), (6, 'ESP_MISO'), (8, 'ESP_CS'),
                     (10, 'ESP_HS'), (12, 'ESP_TXD'), (14, 'ESP_RXD'), (16, 'ESP_EN'),
                     (18, 'NRST'), (20, 'BOOT0'), (22, 'GNSS_TXD2'), (24, 'GNSS_RXD2'),
                     (26, 'LED_R'), (28, 'LED_G'), (30, 'LED_B'), (32, 'BUZZER'),
                     (34, 'TRIG_N'), (36, 'MARK_N'), (38, 'PWR_BTN_HI'), (40, 'PWR_BTN_LO')):
        c.net_is(j, pin, net, f'J101.{pin} = {net}')

    # ---- series terminations at this end, for the lines this board drives
    for pin, what in ((6, 'ESP_MISO'), (10, 'ESP_HS'), (12, 'ESP_TXD'), (24, 'GNSS_RXD2')):
        rs = [r for r in c.on_net(j, pin, 'R') if V[r]['value'] == '33']
        c.ok(bool(rs), f'{what} is series terminated at its driver (33R on this board)', str(rs))

    # ---- local bulk: the ESP32's transmit bursts cannot be fed down a ribbon alone
    c.ok(any(V[r]['value'] == '22u' for r in c.two_pin_between('+3V3', 'GND', 'C')),
         'ESP32 bulk capacitor is on this board, not across the ribbon')

    # ---- ESP32 itself (unchanged rules, moved with the part)
    c.net_is(esp, 2, '+3V3', 'ESP32 3V3')
    c.ok(any(V[r]['value'] == '10k' for r in c.two_pin_between(c.full(esp, 3), '+3V3', 'R')),
         'ESP32 EN 10k pull-up')
    c.ok(any(V[x]['value'] == '1u' for x in c.on_net(esp, 3, 'C')), 'ESP32 EN 1 uF RC')
    c.ok(any(V[r]['value'] == '10k' for r in c.two_pin_between(c.full(esp, 27), '+3V3', 'R')),
         'ESP32 IO0 pull-up')
    for pnum in (16, 26, 15):
        c.ok(c.n(esp, pnum).startswith('unconnected'), f'ESP32 strap pin {pnum} left at default')
    for pnum in (28, 29, 30):
        c.ok(c.n(esp, pnum).startswith('unconnected'),
             f'ESP32 IO{33 + pnum - 26} (octal PSRAM) unused')

    # ---- the RGB status LED: hardware review blocker 4, still checked
    rgb = ref_by_value('150141M173100')
    c.ok(bool(rgb), 'status LED is a real RGB part, not a red/green bi-colour', str(rgb))
    if rgb:
        c.net_is(rgb[0], 1, '+5V_AUX', 'RGB LED anode on +5V_AUX: green and blue cannot run on 3V3')
    bufs = ref_by_value('SN74LVC1G07DBVR')
    c.ok(len(bufs) == 3, 'three open-drain buffers sink the RGB channels from 5 V', str(bufs))

    # ---- buzzer: a 3.6 V magnetic transducer belongs on +3V3, not on the 5 V LED rail
    bz = ref_by_value('CMT-8504-100-SMT')
    c.ok(bool(bz), 'buzzer present', str(bz))
    if bz:
        c.net_is(bz[0], 1, '+3V3', 'buzzer runs from +3V3 (3.6 V part)')

    # ---- the three operator buttons
    for name in ('POWER', 'SCAN', 'MARK'):
        c.ok(bool(ref_by_value(name)), f'{name} button is on the panel board')
    scan = ref_by_value('SCAN')
    if scan:
        ns = {c.n(scan[0], '1'), c.n(scan[0], '2')}
        c.ok('TRIG_N' in ns and 'GND' in ns, 'SCAN shorts TRIG_N to ground', str(ns))

    npass = sum(1 for r in c.results if r[0])
    nfail = len(c.results) - npass
    lines = ['# I/O panel board - design rule check', '',
             f'Netlist: `{path.split("/")[-1]}`.', '',
             f'**{npass} passed, {nfail} failed** out of {len(c.results)} checks.', '',
             '| Result | Check | Detail |', '|---|---|---|']
    for okk, what, det in c.results:
        lines.append(f'| {"PASS" if okk else "**FAIL**"} | {what} | {det if not okk else ""} |')
    open(out_md, 'w').write('\n'.join(lines) + '\n')
    for okk, what, det in c.results:
        if not okk:
            print('FAIL', what, det)
    print(f'{npass} passed, {nfail} failed')
    return nfail


if __name__ == '__main__':
    sys.exit(1 if run(sys.argv[1], sys.argv[2]) else 0)
