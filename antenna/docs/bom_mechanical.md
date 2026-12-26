# Mechanical BOM — antenna pod U500

Everything needed to build the cavity, shield, absorber stack and skid plate for one
U500 pod. Element PCBs, SMA connectors, coax, loading resistors and the ID board are on
the electrical BOM and are **not** repeated here.

Quantities are for the current geometry: cavity 300 x 355 x 70, element boards 280 x 160
on a 175 mm pitch, four nylon fixings per element, and **two** cable glands. No mechanical
line changed when J1 became a vertical jack, so the totals are the same as the previous
revision — but see the connector cross-reference below, which takes money off the
*electrical* BOM.

Prices are 1-off list, September 2026, converted to USD at **1 GBP = 1.27 USD** (rate
assumed, *unverified*). Every line is marked **V** (part number and price both checked
against the supplier listing) or **U** (*unverified — check before ordering*). No part
number here was invented; **U** means the price, pack size or cut-to-size quote could not
be confirmed, not that the part does not exist.

DigiKey's product pages sit behind bot protection and could not be opened directly;
DigiKey prices below come from indexed listing data and should be re-checked in the cart.

## Table

| # | Item | Spec | Qty | Supplier / part no. | Unit | Line (USD) | |
|---|---|---|---|---|---|---|---|
| 1 | Birch plywood | 6 mm BB/BB, 600 x 600 | 1 sheet | cutmy.co.uk / woodsheets.com, cut to size | £13.50 | 17.14 | U |
| 2 | Pine cleat | 20 x 20 mm PSE, 2.4 m length | 1 | Wickes / general timber merchant | £4.00 | 5.08 | U |
| 3 | Aluminium foil tape | 50 mm x 45 m, self-adhesive, Class O | 1 roll | Screwfix **35529** | £4.99 | 6.34 | V |
| 4 | Conductive foil tape | 3M 1170, Al foil, conductive acrylic adhesive, 12.7 mm x 16.5 m | 1 roll | DigiKey **3M158380-ND** (3M `1170-1/2"X18YD`) | $38.00 | 38.00 | U |
| 5 | Aluminium sheet, septum | 1.0 mm, 300 x 300 (300 x 70 used) | 1 | metals4U / Aluminium Warehouse | £6.00 | 7.62 | U |
| 6 | Absorber | Laird Eccosorb **LS-26**, 610 x 610 x 6.35 mm | 1 sheet | DigiKey **903-1507-ND**, MPN **78136073** | $65.58 | 65.58 | V |
| 7 | Skid plate | HDPE natural (PE300), 500 x 500 x 3 mm | 1 | Direct Plastics **PENAS03005** | £9.96 ex VAT | 12.65 | V |
| 8 | Nylon standoff | M3 threaded hex, 8.0 mm, nylon | 8 | DigiKey **392815**, Essentra **MTS-8** | $1.13 | 9.04 | V |
| 9 | Nylon screw | M3 x 16 slotted countersunk, nylon, pack 25 | 1 pack | Accu **SFK-M3-16-N-BL** | £6.00 | 7.62 | U |
| 10 | Nylon nut | M3 hex, nylon | 8 | DigiKey **4499297**, Keystone **4688** | $0.14 | 1.12 | V |
| 11 | Nylon washer | M3 flat, nylon | 16 | DigiKey **4105389**, Essentra **MFW030A** | $0.10 | 1.60 | U |
| 12 | Stainless screw | A2 M4 x 25 countersunk woodscrew, box 100 (16 used) | 1 box | Screwfix / Accu, general | £5.50 | 6.99 | U |
| 13 | Cable gland | M20 x 1.5, nickel-plated brass, IP68, 5–10 mm clamp | **2** | DigiKey **11200239**, LAPP SKINTOP MSR-M **53112120** | $11.20 | 22.40 | U |
| 14 | Spiral wrap | 6 mm, 2 m | 1 | general electrical | £3.00 | 3.81 | U |
| 15 | PU wood glue | Gorilla Wood Glue, 236 ml | 1 | Screwfix **43424** | £6.79 | 8.62 | V |
| 16 | Spray contact adhesive | 3M Super 77, 500 ml | 1 can | RS **1548156** | £19.11 ex VAT | 24.27 | V |
| 17 | Foam gasket tape | neoprene, 10 x 3 mm, 5 m, skid-plate seal | 1 roll | general | £4.50 | 5.71 | U |

**Total, first pod (all consumables bought outright): $243.59**

**Marginal cost of each additional pod: ~$164** — the ply, cleat, aluminium sheet, absorber
sheet, skid plate, nylon hardware and both glands are consumed per pod; the two tapes, both
adhesives, the stainless screws and the gasket tape are good for five or more pods.

Change against the previous revision: **none**. The cavity lost 5 mm in Y and J1 became a
vertical jack; neither moves a mechanical line item. The connector change does save money,
but on the electrical BOM — see below.

The absorber sheet is **40 % of the marginal cost**. Above ten pods, DigiKey's 10-off break
($54.27) takes about $11 off each pod. See the note on line 6 — dropping to a single
absorber layer would take about $33 off instead, and that decision is open.

## Connector cross-reference (electrical BOM, not counted here)

J1 changed from an edge-mount to a vertical jack, and the vertical part is cheaper:

| Part | Description | Supplier | Unit | |
|---|---|---|---|---|
| Amphenol RF **132134** | SMA jack, straight, through-hole PCB mount — **current** | DigiKey **1011907** | $6.97 | V |
| Amphenol RF 132289 | SMA end-launch bulkhead jack — superseded | DigiKey 1989875 | $8.70 | V |

Two per pod, so **−$3.46 per pod on the electrical BOM**. Neither is counted in the
mechanical total above. Note that the repo's main-board BOM (`docs/06_bom.md`) uses 132289
for the mainframe RF ports; only the element boards change.

## Optional / variant lines

| Item | Spec | Supplier / part no. | Price | |
|---|---|---|---|---|
| Skid plate, stiffer | HDPE natural, 500 x 500 x **6 mm** | Direct Plastics **PENAS06005** | £19.92 ex VAT ($25.30) | V |
| Septum, plywood variant | uses P6 from `cavity_panels.dxf` + foil both faces | — | ~£2 of sheet | U |

The 6 mm skid is **+£9.96 over the 3 mm** and cuts plate bow by a factor of eight. It is
not currently recommended — see `02_build.md` §9, the septum bears on the plate and does
most of the stiffening — and it is not a free swap, because it moves the copper from 11 mm
to 14 mm above the ground unless the air gap is reduced to compensate.

## Notes per line

**1 — plywood.** All six panels nest inside one 600 x 600 sheet; the nest reaches
557 x 537, leaving about 45 mm spare each way. See `cad/cavity_panels.dxf`. Birch is
specified for void-free edges — merchant-grade softwood ply will delaminate at the 6 mm
wall edges. `cutmy.co.uk` quotes 6 mm birch "from £2.00" cut to size, so £13.50 is a
conservative placeholder for one 600 x 600 piece plus cutting. Get a real quote.

**3 and 4 — the two tapes are not interchangeable.** Item 3 is ordinary HVAC foil tape with
non-conductive acrylic adhesive and does the bulk lining (about 0.21 m² of internal face
area per pod, so one roll does many pods). That is deliberate: with a 20 mm overlap the
seam capacitance is of the order of 3 nF, under 0.2 Ω at 250 MHz, so an overlapped acrylic
seam is an RF short across the whole working band even though it is a DC open. Item 4 is
3M 1170 with conductive adhesive and is used only where a real DC bond is wanted — the
three septum-to-lining joints and the two gland flanges. One 12.7 mm roll is far more than
a pod needs. The 50 mm conductive version (`1170-2"X18YD`) lists around $255 and is not
worth buying for this.

**5 — septum.** 1.0 mm aluminium is the baseline, cut 300 x 70. Any 0.8–1.5 mm sheet will
do; it needs to take solder or a screw clamp on the three buried edges. Hold the 70 mm
height to ±0.3 mm — the septum bears on the skid plate and stiffens it, so a short one
costs stiffness as well as isolation.

**6 — absorber.** DigiKey 78136073 is the LS-**26** grade at 6.35 mm in the 610 x 610
sheet. Four blanks of 280 x 160 are needed and six nest on one sheet, so **one sheet per
pod with two blanks spare** — unchanged by the connector move, since the 18 mm J1 relief is
a hole inside the blank rather than a bite out of its edge. LS-26 is the highest-loss grade in the LS family, but Laird's
published attenuation data starts at 0.5 GHz: 12.7 mm earns its place over roughly the top
octave of the 250–1200 MHz band and does very little at the bottom, where back-lobe control
comes from the resistive loading on the element. **Whether the second layer is worth $11 a
pod is an open question** — `02_build.md` §13 recommends building one pod each way and
measuring before it becomes standard.

**7 — skid plate.** HDPE PE300 over UHMW-PE on cost: the nearest verified UHMW sheet
(BearingBoys **BB-46634**, 1000 x 500 x 6 mm) is £96.63 ex VAT. UHMW wears better and is
the right choice if pods are dragged over abrasive ground all day; swap the line and accept
roughly £30–40 more for a cut-to-size 3 mm piece. Both are hard to bond, so the plate is
mechanically fixed only — there is no adhesive in that joint anywhere in this design. The
352 x 407 plate fits the 500 x 500 sheet with 93 mm to spare.

**8 to 11 — nylon only.** These are the *only* fasteners inside the cavity, and there are
now four per element rather than five, because the fabricated board carries exactly four
mounting holes. Each M3 x 16 screw passes from outside, countersunk through the skid plate,
through the MTS-8 standoff used as a plain spacer, through the PCB, and takes a washer and
nut on the back. Keystone **29344** (M3 x 12 nylon pan head, $0.25, verified) is a drop-in
if the stack is shortened, but it is too short for 3 + 8 + 1.6 + nut as drawn.

**12 — stainless is allowed here and nowhere else.** These screws go through the skid plate
into the *external* pine cleats, entirely outside the foil lining. That is why the cleats
are on the outside of the box.

**13 — two glands, not one.** One gland per cavity half, so neither pigtail crosses the
septum and the septum has no holes in it. A single gland would force one coax through the
one component whose entire purpose is isolation; the second gland costs about £9 and
removes the penetration. Where a gland carries two cables (the Tx half also takes the ID
cable), spiral-wrap them (item 14) into one round profile before tightening the seal. Fit
the far-end SMA plugs after the cables are through. A DigiKey price could not be read
directly; $11.20 is another distributor's listing for the same LAPP part number.

**16 — adhesive.** Super 77 bonds the absorber to the back of the element and to itself,
and tacks the foil lining at awkward corners. Mist it — soaking the foam changes its loss.
Not used in the skid-plate joint.

## Not in this BOM

Element PCBs and their loading resistors, J1 and the coax pigtails, the ID board and its
cable, and the pod-to-mainframe cable assembly. Also excluded: tools, and any handle, mount
or tow fitting, which depend on the cart.

J1's mounting arrangement is now settled (`02_build.md` §13, O1 closed): a vertical jack
on the board, fitted from the back, with the pigtail running up through the absorber relief
into the dead air and across to the gland in its own half. Both glands above are therefore
needed. One artwork item is outstanding — the footprint is on the wrong copper side — see
O6 in the same section.

## Sources

- [Screwfix aluminium foil tape 50mm x 45m (35529)](http://www.screwfix.com/p/aluminium-foil-tape-silver-aluminium-50mm-x-45m/35529)
- [DigiKey 78136073 — Laird Eccosorb LS-26 610 x 610 x 6.35](https://www.digikey.com/en/products/detail/laird-technologies-emi/78136073/4399699)
- [RS Online 78136073 grade confirmation (LS-26 .25X24X24)](https://us.rs-online.com/product/laird-performance-materials/78136073/73248029/)
- [DigiKey 3M 1170-1/2"X18YD (3M158380-ND)](https://www.digikey.com/en/products/detail/3m/1170-1-2-X18YD/3M158380-ND/3863729)
- [DigiKey 3M 1170-2-18, 50 mm roll, for price comparison](https://www.digikey.com/en/products/detail/3m-tc/3M-1170-2-X-18YD/3M156563-ND/3881019)
- [Direct Plastics HDPE natural sheet 500 x 500 x 3 mm (PENAS03005)](https://www.directplastics.co.uk/hdpe-natural-sheet-500-x-500-x-3mm)
- [Direct Plastics HDPE natural sheet 500 x 500 x 6 mm (PENAS06005)](https://www.directplastics.co.uk/hdpe-natural-sheet-500-x-500-x-6mm)
- [BearingBoys UHMWPE sheet 1000 x 500 x 6 mm (BB-46634)](https://www.bearingboys.co.uk/UHMWPE-/UHMWPE-Natural-Sheet-1000-x-500-x-6mm--46634-p)
- [DigiKey Essentra MTS-8 nylon M3 standoff, 8 mm](https://www.digikey.com/en/products/detail/essentra-components/MTS-8/392815)
- [DigiKey Keystone 4688 nylon M3 hex nut](https://www.digikey.com/en/products/detail/keystone-electronics/4688/4499297)
- [DigiKey Keystone 29344 nylon M3 x 12 machine screw](https://www.digikey.com/en/products/detail/keystone-electronics/29344/1532217)
- [DigiKey Essentra MFW030A nylon M3 washer](https://www.digikey.com/en/products/detail/essentra-components/MFW030A/4105389)
- [Accu SFK-M3-16-N-BL nylon M3 x 16 slotted countersunk](https://accu-components.com/us/countersunk-flat-head-screws/497270-SFK-M3-16-N-BL)
- [DigiKey LAPP 53112120 SKINTOP MSR-M M20 x 1.5 gland](https://www.digikey.com/en/products/detail/lapp/53112120/11200239)
- [DigiKey Amphenol RF 132134 — SMA straight PCB jack (current J1)](https://www.digikey.com/en/products/detail/amphenol-rf/132134/1011907)
- [Amphenol RF 132134 product page](https://www.amphenolrf.com/132134.html)
- [Amphenol RF 132289 — superseded edge-launch bulkhead jack](https://www.amphenolrf.com/en-us/part/132289/1030/)
- [Screwfix Gorilla Wood Glue 236 ml (43424)](https://www.screwfix.com/p/gorilla-glue-wood-glue-236ml/43424)
- [RS Online 3M Super 77, 500 ml (1548156)](https://uk.rs-online.com/web/p/adhesives/1548156)
- [cutmy.co.uk 6 mm birch plywood cut to size](https://www.cutmy.co.uk/wood/plywood-sheets/birch/6mm/)
