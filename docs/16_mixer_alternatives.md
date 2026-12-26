# 16 — Mixer alternatives to the LT5560

> **Conclusion, 19 September 2026: keep the LT5560 and buy the stock that exists today.**
>
> An earlier check found the LT5560 out of stock. That has changed: `LT5560EDD#PBF` is
> **PRODUCTION** at ADI and DigiKey is showing **284 pieces in a tube SKU with a minimum order
> quantity of 1**, at $6.13/1, $4.698/10, $4.3408/25, $3.905/121. That is 142 boards' worth of
> the only device in this survey that is simultaneously 3.3 V, single-ended on both RF and LO,
> −2 dBm LO drive, 10 mA, and documented by its own manufacturer in exactly the 200 Ω pull-up
> low-IF configuration `rfblocks.mixer()` draws. Buy 50 now (~$217, 25 boards with spares); buy
> the tube of 121 (~$472) if more than about 30 boards are planned.
>
> | | Part | What it costs you |
> |---|---|---|
> | **First choice** | `LT5560EDD#PBF` ×2, bought forward | nothing — no schematic change |
> | **Second source to design in now** | `ADL5801ACPZ-R7` ×2 | a 5 V rail, an inverted enable, new IF pull-ups, a `rfblocks` variant |
> | **Fallback if the active parts all go** | `SYM-63LH+` ×2 + 2 LO gain blocks | ~$48/board, an LNA change, an IF diplexer, single-ended IF |
>
> Every alternative needs more than a footprint swap in `rf_rx.py`. There is no drop-in.

Survey written against `tools/schgen/sheets/rf_rx.py`, `rfblocks.mixer()`,
[04 §4](04_block_design.md) and [03 §2](03_system_spec.md). Distributor figures were taken on
**19 September 2026** (2026-09-20 04:25 UTC) — see §7 for what could and could not be verified.

---

## 1. What the circuit actually demands

From `rfblocks.mixer()` and the RX level plan, in the order that kills candidates:

| # | Requirement | Where it comes from |
|---|---|---|
| 1 | **IF works at 200 kHz**, into a resistive load, DC-referenced | `04 §4`: LO = TX + 200 kHz. `mixer()` fits 200 Ω pull-ups to `+3V3_RF` on the open-collector outputs and AC-couples into the THS4521 |
| 2 | **RF 35 MHz – 3 GHz** in one part, **single-ended drive** | `03 §2` synthesis span 35 MHz–4.4 GHz, usable band 50 MHz–3.0 GHz. `mixer()` drives `IN+` with `IN−` AC-grounded; no balun covers this span |
| 3 | **Two identical parts that track** | MEAS/REF ratio is the calibration. Unit-to-unit spread does not cancel |
| 4 | LO drive about −2 dBm, from an ADF4351 programmable −4…+5 dBm | `04 §2`, `mixer()` 1 nF + 75 Ω shunt |
| 5 | Single 3.3 V supply, ~10 mA | `+3V3_RF` is a TPS7A2033 carrying the whole front end at ≈140 mA |
| 6 | +2.5 dB conversion gain, ≈10.5 dB SSB NF | `04 §4` cascade → 8.2 dB system NF, −124 dBm/step |
| 7 | Hand-assemblable | DFN-8 3×3 today |

Requirement 1 is the one that does the work. Most integrated mixers specify the IF port from
1 MHz, 5 MHz or 10 MHz up, because the port is transformer-coupled or the open collectors carry
too much DC to pull up with a sane resistor. Requirement 2 kills most of the rest.

**LT5560 baseline, from the datasheet.** 0.01 MHz to 4 GHz; conversion gain 2.4 dB typ; NF 9.3 dB
at 900 MHz; IIP3 +9 dBm at ICC = 10 mA; adjustable supply current 4–13.4 mA; LO drive −2 dBm;
single-ended or differential LO; single 2.7–5 V supply; 3 mm × 3 mm DFN-8. Figures 21/22 are the
low-IF application: *"Pull-up resistors R3 and R4 are used at the open-collector IF outputs instead
of large inductors… This IF interface circuit can be used for signals up to 1 MHz."* Its Table 8
gives 450 kHz output performance for the whole Figure 21 circuit including its LT6202 IF stage:
9 dB conversion gain and 11.6 dB DSB NF from a 200 MHz input, **6.8 dB and 22 dB DSB NF from a
90 MHz input**. See §6 — that VHF figure is a problem for the level plan whichever mixer is fitted.

---

## 2. LT5560 supply position, re-checked

| Source | SKU | Stock | Price |
|---|---|---|---|
| DigiKey | `505-LT5560EDD#PBF-ND`, TUBE, MOQ 1 | **284** | $6.13/1 · $4.698/10 · $4.3408/25 · $3.905/121 · $3.697/363 |
| Richardson RFPD | `LT5560EDD#PBF`, TUBE (121) | 0 (1 on order) | $3.10 @121 |
| Newark | `51AK8947` | 0 | $6.01/1 |
| ADI direct | `LT5560EDD#PBF` | 0 | $6.13/1 · $2.51 @1k |
| Any distributor | `LT5560EDD#TRPBF` (reel) | **0 everywhere** | — |
| Mouser | — | **no authorised inventory listed** | — |

So: the tube part is buyable, the reel part is not, and 284 pieces is the entire authorised world
supply. The 41-week lead and the 2028 restock from 09 §1.3 still govern everything beyond those
284. Findchips additionally shows five independent listings at 5,000–12,500 pieces and $11–12 —
the same grey-market signature 09 §2 flagged for the AS179-92LF, and not counted here.

This is a forward-buy decision, not a redesign decision. The redesign work below is insurance.

---

## 3. ADL5801 — the second source to design in

**`ADL5801ACPZ-R7`, Analog Devices. Status: RECOMMENDED FOR NEW DESIGNS (analog.com, 19 Sep 2026),
1ku list from $8.01.**

| Stock, 19 Sep 2026 | Qty | 1 | 10 | 25 |
|---|---|---|---|---|
| Mouser `584-ADL5801ACPZ-R7` | **1,549** | $17.84 | $14.14 | $13.21 |
| DigiKey `505-ADL5801ACPZ-R7CT-ND` | **3,778** | $17.56 | $13.944 | $13.0416 |
| Newark `53AK9256RL` | **4,510** | — | $9.76 @11 | $9.13 @26 |

TrustedParts scores it lifecycle risk *Low*, supply chain risk *Low*. There is no supply problem
here at all: about 10,000 pieces across three authorised distributors, against 284 for the LT5560.

**Specification.** RF 10–6000 MHz. LO 10–6000 MHz, typical drive 0 dBm (−10…+10 dBm allowed).
**IF frequency range: Table 1 gives the minimum as literally "LF", maximum 600 MHz, "can be matched
externally to 3000 MHz".** SSB NF 9.75 dB at 900 MHz, 11.5 dB at 1900 MHz, 10.6 dB at 2500 MHz
(VSET = 2.0 V). Power conversion gain 1.8 dB. IIP3 +28.5 dBm, IP1dB +13.3 dBm. Supply 4.75–5.25 V,
quiescent 130 mA typ (200 max), resistor-programmable through VSET. 24-lead LFCSP, 4 mm × 4 mm,
exposed paddle.

**The 200 kHz question, answered explicitly by the datasheet.** Rev F p.33,
*Downconverting to Low Frequencies*: *"For downconversion to lower frequencies, the device should
be biased at the output with a resistor. The common-mode voltage at the IF output of the device
should be 3.75 V… In the setup depicted in Figure 101, the output of the device is biased with
50 Ω resistors. In this mode of operation, the device exhibits 2.0 dB of conversion gain when a
signal at 500 MHz was downcoverted to a 100 kHz, 10 kHz or 1 kHz."* 200 kHz sits inside that. This
is the same architectural idea as LT5560 Figure 21 — open collectors, resistive pull-up, AC-couple
into an amplifier — with the conversion gain landing within 0.5 dB of the LT5560's.

**Single-ended drive is supported.** Rev F p.35: *"The RF and LO ports of the active mixer can be
driven single-ended without baluns… the unused RF and LO ports should be ac grounded using a 1 nF
capacitor."* And RFIN/RFIP are *"internally matched to 50 Ω differential input impedance. Must be
ac-coupled"* — no external DC return, so the `BLM18HE601SN1` + 680 nH + 3 Ω network in
`rfblocks.mixer()` disappears entirely.

### What has to change

| Item | Change |
|---|---|
| **Supply** | Needs 5 V. `+5V_AUX` is an MCP1703-5.0 LDO from VSYS sized for the wheel encoder and the RGB LED; it cannot carry 260 mA at a 3 V drop. Add a third TPS62130 on the power sheet for `+5V_RF`, enabled by `RF_EN`. Retuning the existing `+3V8_RF` buck to 5 V instead pushes 1.7 V × 140 mA into the `+3V3_RF` TPS7A2033 and 1.7 V × 150 mA into each PLL LDO — do not do that |
| **Enable polarity inverts** | ENBL **high = disable** (2.5–5 V), **low = enable** (0–1.8 V). `MIX_EN` becomes active-low. Abs max on ENBL is 5.5 V so a 3.3 V GPIO is safe, and the 1 kΩ series resistor 09 §2 asks for still applies |
| **No real shutdown** | Disable current is **50 mA**, not microamps. Power gating has to be done by the rail, as the design already does with `RF_EN` |
| **VSET** | A divider to ≈2.0 V (the NF-optimum, where the 9.75 dB figure is specified). Use **one divider shared by both mixers**, not two — anything that sets bias independently per channel becomes MEAS/REF mismatch. DETO left open |
| **IF pull-ups** | 50 Ω 1 % to +5 V in place of 200 Ω to `+3V3_RF`, trimmed so the IF common mode lands at 3.75 V at the chosen VSET (the IF pins carry the collector current, so the resistor and the bias point track each other) |
| **THS4521** | Source impedance falls from ≈170 Ω to ≈36 Ω/side, so G = Rf/(Rg+Rs) rises from 10 to ≈13.6. Change Rg 330 Ω → 464 Ω (E96) to hold G = 10, or accept +2.7 dB of gain and a clip point 2.7 dB lower. 09 §3's warning about 1 % parts on the pull-ups applies unchanged |
| **Footprint** | LFCSP-24 4×4 with a paddle. Cannot share a land pattern with DFN-8 3×3 |
| **Power budget** | +1.3 W worst case (2 × 130 mA × 5 V) against a 4.0 W board, i.e. 12 h → ~9 h. At VSET ≈ 2.0 V the datasheet Figure 5 curve is far lower — read off a graph, not a table, so treat it as indicative |

**Level plan.** 2.0 dB conversion gain against the 2.5 dB assumed, and 9.75–11.5 dB SSB NF against
the 10.5 dB assumed: both within the error of the existing cascade, so §04's 8.2 dB system NF and
−124 dBm/step survive unchanged. IIP3 rises from +9 to +28.5 dBm and IP1dB from about +2 to
+13.3 dBm, which is 11 dB more headroom on the direct wave than the LT5560 has — a genuine
improvement, and it relaxes 09 §1.2's REF-channel clip problem.

Because the schematic is generated, the cost of holding this in reserve is one function. Write
`mixer_adl5801()` beside `mixer()` in `rfblocks.py` and select it from `rf_rx.build()` with a
flag. The sheet, the netlist and the BOM all fall out of the generator, so the second source can
sit unfitted and tested-by-generation until it is needed.

---

## 4. SYM-63LH+ — the passive fallback, assessed properly

**`SYM-63LH+`, Mini-Circuits, level 10 double-balanced surface-mount mixer.**

| Stock, 19 Sep 2026 | Qty | Price |
|---|---|---|
| DigiKey `3157-SYM-63LH+CT-ND` | **264** | $23.58/1 · $19.2625/500 |
| Mouser `139-SYM-63LH` | **105** | $22.71/1 · $21.91/100 |
| Mini-Circuits direct | **>1,000** | $26.94/10 · $25.64/100 |

**Specification.** LO/RF **1–6000 MHz**, IF **DC–1000 MHz**; the datasheet's own feature bullet is
*"IF response to DC"*. Conversion loss 7.5 dB typ mid-band, **σ = 0.15 dB unit-to-unit**, 9.5 dB
max mid-band / 10.8 dB max over the full range. LO +10 dBm. Input P1dB +3 dBm, IIP3 +14 dBm.
LO-RF isolation 65/35/29 dB typ (low/mid/upper); LO-IF 60/25/19 dB. IF current rating 40 mA, RF
power 50 mW max. Case TTT166, 9.65 × 12.70 mm, 6 leads — the easiest part here to hand-solder and
four times the board area of the DFN-8. Typical conversion loss at 30 MHz IF: 6.21 dB at 100 MHz,
6.65 dB at 1 GHz, 7.31 dB at 1.5 GHz, 6.87 dB at 2 GHz, 8.60 dB at 3 GHz.

This is the only part in the survey that covers the whole 35 MHz–3 GHz span with a DC-coupled IF,
and its **σ = 0.15 dB is the best tracking number available anywhere here**: no bias, no supply, no
enable, no 1/f noise, and a published unit-to-unit spread. For a ratio receiver that matters.

### What has to change

| Item | Change |
|---|---|
| **LO level** | −2 dBm → +10 dBm. One TRF37A73 gain block per LO path on the synth sheet (12 dB, OP1dB +14.5 dBm, 55 mA, already in the BOM at $1.53): +5 dBm PLL → +17 dBm → 6 dB pad → about +11 dBm, ~3.5 dB below OP1dB. Two of them put `+3V3_RF` at ≈250 mA against a 300 mA TPS7A2033 — too close, so the LO amplifiers need their own LDO |
| **IF becomes single-ended** | One IF pin, not a differential pair. The THS4521 will do SE→diff, but the common-mode rejection of the differential mixer output is lost, and LO-IF isolation is only 19 dB typ at the top of the band — about **−9 dBm of LO on the IF pin at 3 GHz**, arriving single-ended at the FDA input. The existing 1 µF + 330 Ω is not a termination at those frequencies |
| **IF diplexer** | The IF port wants a broadband 50 Ω termination at RF/LO frequencies or conversion loss and IP2 both degrade. A diplexer per channel: a 50 Ω high-pass leg to ground for the GHz products, a low-pass leg carrying 200 kHz to the FDA. This is new circuitry on the RX sheet, not a component swap |
| **Noise figure** | −7.5 dB in place of +2.5 dB is 10 dB less gain ahead of the FDA. With today's 12 dB LNA the cascade goes 8.2 dB → **≈10.6 dB**, which costs 2.4 dB of sensitivity. The fix is free: **TRF37D73** is the 20 dB member of the same family in the same footprint. With 20 dB of LNA the cascade comes back to **≈7.8 dB**, slightly better than today, at the cost of 8 dB of headroom — clip point −14 dBm → −22 dBm at 0 dB DSA, which the 31.5 dB RX DSA absorbs. This assumes the D-part's NF is close to the A-part's 4.5 dB; confirm before committing |
| **REF pad** | 09 §1.2's 20 dB π pad drops to about 10 dB, because the REF mixer now loses 7.5 dB instead of gaining 2.5 dB |
| **Cost** | ~$45–48 per board for the mixer pair plus two LO amplifiers and pads, against $8.70 for two LT5560s. On a $260 board that is an 18 % increase |

**Unverified and important:** conversion loss is specified *at 30 MHz IF*, and the datasheet
carries no variable-IF curve below that. Its close relative SYM-25DHW+ carries the footnote
*"Conversion loss increases up to 6 dB higher as IF frequency decreases from 5 MHz to DC."* Assume
the same for SYM-63LH+ — i.e. plan for 7.5–13 dB at a 200 kHz IF — until a bench measurement says
otherwise. That uncertainty alone is why this is third choice and not second.

---

## 5. Assessed and rejected

### Fails on the 200 kHz IF

| Part | IF low-frequency limit, as published | Note |
|---|---|---|
| **LTC5510** | *Output Frequency Range 1 to 6000 MHz.* OUT± *"must be connected to a DC supply through impedance matching inductors and/or a transformer center-tap"*, **32 mA per output pin** — a 200 Ω pull-up would need 6.4 V of headroom | Also 105 mA at 3.3 V each; two would be 210 mA on a rail budgeted at 140 mA for the entire front end. Out |
| **LTC5567** | *IF Output Frequency Range … 5 to 2500 MHz* | 89 mA, 4×4 QFN. Out |
| **MAX2680/2681/2682** | *IF Frequency Range 10 to 500 MHz* | RF/LO also only 400–2500 MHz, so it fails requirement 2 as well. Out |
| **ADL5350** | RF and IF are **the same pin**: *"These nodes are internally tied together. RF and IF port separation is achieved using external tuning networks"* | With LO only 200 kHz from RF there is no network that separates them at the RF end. Characterised over 750–975 MHz and 1800–2050 MHz only. Out |

### Fails on RF range

| Part | RF range | Note |
|---|---|---|
| **HMC213BMS8E** | 1.5–4.5 GHz | IF is *DC to 1.5 GHz* and the IF pin is dc-coupled — exactly the right IF behaviour, 30× too high an RF floor. Out |
| **HMC220BMS8GE** | 5–12 GHz | Same story, further out. Out |
| **LTC5549** | 2–14 GHz | Out |
| **AD8343** | DC–2.5 GHz (DigiKey's own description is "0 Hz–2.5 GHz") | IF is fine; tops out 500 MHz below the band edge. 5 V at 50 mA, and *"strongly recommended that differential signals be presented"* — single-ended costs 6 dB of signal capacity and wrecks IP2. Out |
| **SA612A / NE602 class** | *"signal frequencies to 500 MHz and local oscillator frequencies as high as 200 MHz"* | 4.5–8 V supply. Out by an order of magnitude |

### Quadrature demodulators and integrated I/Q receivers

**ADL5387**: RF 30 MHz–2 GHz, needs an external 2 × fLO input, 5 V — fails the top of the band.
**ADRF6820**: 695–2700 MHz — fails the bottom. Beyond the frequency mismatch, both double the ADC
channel count from two to four; `04 §5` pairs MEAS on ADC2 and REF on ADC1 in dual regular
simultaneous mode precisely so that the two channels are sampled on the same clock edge, and the
STM32H723 has no third simultaneous pair. Low IF at 200 kHz already recovers I and Q from a single
real channel with a Goertzel bin (`04 §1`), so an I/Q front end buys nothing and costs the
architecture. Out.

### LT5512 — the near miss

`LT5512EUF#PBF` is **PRODUCTION**, 1ku from $6.51, and its published ports are better than anything
else here: *RF Input Frequency Range 0.001 to 3000 MHz, LO Input Frequency Range 0.001 to
3000 MHz, **IF Output Frequency Range 0.001 to 2000 MHz***. Conversion gain 1 dB, SSB NF 10.3 dB at
140/450 MHz rising to 14 dB at 1900 MHz, IIP3 >+20 dBm below 900 MHz, LO drive −11…+1 dBm,
4.5–5.25 V at 56 mA, QFN-16 4×4.

It is rejected on the RF port: *"These pins must be driven with a differential signal. Each pin
must be connected to a DC ground capable of sinking 15 mA (30 mA total)."* Unlike the LT5560 and
the ADL5801, no single-ended option is offered, and no single balun covers 35 MHz–3 GHz. The IF
pins carry the remaining ~30 mA (VCC1 22 mA + VCC2 4 mA of the 56 mA total), so 200 Ω pull-ups
from 5 V would leave 2.0 V at each pin — arithmetically fine, but it is not a configuration the
datasheet shows, unlike LT5560 Figure 21 and ADL5801 Figure 101. The band also ends at exactly
3 GHz with nothing in hand.

Supply is no better either: Arrow 160 ($8.58 @25), Newark 118 ($14.26/1, $11.22/10), Mouser 36
($15.05/1, $11.79/10), DigiKey 18 ($14.55/1, $11.487/10) — about 330 authorised pieces, the same
order as the LT5560's 284. It buys a balun problem and no supply margin. Out.

---

## 6. A finding that applies whichever mixer is fitted

`04 §4` assumes a flat **10.5 dB SSB NF** for the mixer at a 200 kHz IF. **No datasheet in this
survey supports that at 200 kHz, including the LT5560's.** Active Gilbert-cell mixers have flicker
noise, and 200 kHz is close enough to the corner that the number is not the 900 MHz small-signal
figure. The LT5560's own Table 8, for the 450 kHz low-IF circuit of Figure 21, gives 11.6 dB DSB
NF from a 200 MHz input and **22 dB DSB NF from a 90 MHz input**. If that trend holds, the system
noise floor at the bottom of the band is several dB worse than the −124 dBm/step in `03 §2`, and
the 50 MHz end of the usable band is the worst case.

Two consequences:

* Measure SSB NF at 200 kHz IF at 50 MHz, 500 MHz and 2.5 GHz RF on the first board, before
  trusting the sensitivity figures in `03` and `07`.
* This is an argument in the passive mixer's favour that is not visible in the headline numbers:
  a diode ring has essentially no flicker noise, so the SYM-63LH+'s conversion loss is the same at
  200 kHz as at 30 MHz apart from whatever the balun does (§4, unverified). If the LT5560 turns
  out to be noisy at VHF with a 200 kHz IF, the passive option moves up the list on merit rather
  than on availability.

---

## 7. What was and was not verified

**Verified.** All datasheet quotations are from the manufacturers' own PDFs:
LT5560 (Fig. 20–22, Table 8), LTC5510 (5510fa), LTC5567 (5567f), ADL5801 (Rev. F), ADL5350
(Rev. A), AD8343, ADL5387 (Rev. C), HMC213B, HMC220B, MAX2680-MAX2682, LT5512 (5512fa), SA612A
(Rev. 3), and the Mini-Circuits datasheets for SYM-63LH+, SYM-25DHW+, ADE-25MH+, ADE-30W+,
ADEX-10L+, SIM-83LH+, SIM-153LH+, MAC-60LH+, SYM-30DHW+, ADE-35MH+. Lifecycle status for LT5560,
LT5512 and ADL5801 was read from each part's page on analog.com.

**Not verified directly.** **mouser.com and digikey.com both refused automated access** — Mouser
returned an Akamai edge error on `.com` and `.co.uk`, DigiKey a Cloudflare interstitial that never
cleared. Octopart served a CAPTCHA and was not used. Every stock and price figure above therefore
comes from **TrustedParts.com** (ECIA authorised-inventory feed, which is where the Mouser numbers
come from) and **Findchips.com**, both of which read the distributors' own feeds. Where both were
available they agreed to the cent — the LT5560 DigiKey break table in §2 is identical on the two
sites. Treat them as good to a business day, not as a live quote; confirm on the distributor's own
page before ordering.

**Not verified at all.**

* SYM-63LH+ conversion loss at 200 kHz IF (§4). Specified at 30 MHz; "IF response to DC" is a
  feature bullet, not a curve.
* ADL5801 supply current at VSET ≈ 2.0 V (§3). Read from Figure 5, not from a table. The 130 mA
  quiescent number is at VSET = 3.6 V.
* TRF37D73 noise figure (§4). Assumed close to the TRF37A73's 4.5 dB because they are the same
  family in the same footprint; not confirmed against the D-variant's own data.
* SSB NF of any of these parts at a 200 kHz IF (§6).
* No figure anywhere in this document is taken from a broker or an unauthorised listing.

---

## 8. Recommendation

1. **Order 50 × `LT5560EDD#PBF` from DigiKey now**, at the 25-piece break (~$217). That is
   25 boards with spares and it closes 09 §1.3 today. Go to the full tube of 121 (~$472, $3.905
   each) only if more than about 30 boards are planned. Order against the tube SKU with MOQ 1 —
   the reel SKU is zero everywhere and Mouser does not stock the part.
2. **Add `mixer_adl5801()` to `rfblocks.py`** behind a flag in `rf_rx.build()`, so the second
   source is generated, netlisted and costed rather than being a paragraph in a document. It is
   not a footprint swap: DFN-8 3×3 against LFCSP-24 4×4, a 5 V rail, an inverted enable, 50 Ω IF
   pull-ups and a THS4521 Rg change. The upside is real — ~10,000 pieces in stock against 284, and
   11 dB more input headroom.
3. **Do not build the passive variant unless you have to**, but keep SYM-63LH+ on file as the
   design that survives both active parts disappearing, and revisit it if §6's noise measurement
   goes badly.
4. **Do not respin `rf_rx.py` for this now.** The LT5560 is the right part for this circuit and it
   is purchasable this week. The work worth doing is the forward buy and the generator variant,
   not a redesign.
