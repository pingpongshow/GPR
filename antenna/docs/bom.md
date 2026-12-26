# Pod U500 - electrical bill of materials

One pod = two element boards (Tx and Rx) + one ID board + cables. Mechanical parts (cavity,
absorber, skid plate, hardware) are in `bom_mechanical.md`.

Prices checked 2026-09-19 in single-unit quantities and rounded up; they move, and several of these
are cheaper in tens. Anything not confirmed from a distributor page is marked **estimate** -
get a real quote before ordering.

## Element boards (quantity 2 per pod)

| Ref | Part | MPN | Supplier | Qty/pod | Unit | Total |
| --- | --- | --- | --- | --- | --- | --- |
| - | PCB, 280 x 160 mm, 2-layer FR4 1.6 mm, HASL | - | JLCPCB | 2 (min order 5) | ~$12 ea **estimate** | ~$60 for 5 |
| T1 | RF transformer, 1:2, 10-4000 MHz, DB1627 | TCM2-43X+ | Mini-Circuits / Mouser | 2 | $2.90 | $5.80 |
| J1 | SMA jack, vertical PCB through-hole, 4-pin flange, 50 ohm | Amphenol RF 132134 | DigiKey | 2 | ~$5.50 | ~$11.00 |
| L1, L2 | Inductor 4.7 nH, 0603, wirewound RF | e.g. Murata LQW18AN4N7G00D | DigiKey/Mouser | 4 | ~$0.35 **estimate** | ~$1.40 |
| R (cut 1) | 130 R, 0805, 1 %, thick film | any | any | 12 | ~$0.02 | ~$0.24 |
| R (cut 2) | 220 R, 0805, 1 % | any | any | 24 | ~$0.02 | ~$0.48 |
| R (cut 3) | 510 R, 0805, 1 % | any | any | 32 | ~$0.02 | ~$0.64 |
| R (cut 4) | 1.5 k, 0805, 1 % | any | any | 40 | ~$0.02 | ~$0.80 |

**108 chip resistors per pod.** Buy 25 % spares; at these prices the postage costs more than the
parts. 1 % tolerance is specified because the loading profile is the whole point of the design, but
5 % parts would shift the ringing figure by well under a dB - use what is in the drawer if you have
to. They must be ordinary thick-film chips: no wirewound, no fusible, no current-sense types.

The SMA is a plain vertical through-hole jack: centre pin plus four ground pins on a 2.54 mm
square. That pattern is close to universal, so almost any 50 ohm vertical SMA jack will drop in -
unlike edge-launch parts, whose land patterns are all different. It is fitted **from the back of
the board** so the body points into the cavity rather than at the ground; see `02_build.md`.

### A note on the element PCB cost

The element boards are 448 cm2 each, which is where most of the money goes and which no amount of
cleverness avoids: the antenna is that big because 250 MHz on soil is that long. Panelising both
elements onto one order is worth doing. If the quote comes back unpleasant, the artwork is plain
2-layer copper with no fine features, so a cheap prototype house or even home etching will work;
the only things that matter are the slot positions and that the copper is continuous.

## ID board (quantity 1 per pod)

| Ref | Part | MPN | Supplier | Qty | Unit | Total |
| --- | --- | --- | --- | --- | --- | --- |
| - | PCB, 40 x 24 mm, 2-layer FR4 1.6 mm | - | JLCPCB | 1 (min 5) | ~$2 for 5 **estimate** | ~$2 |
| U1 | EEPROM 2 kbit I2C with factory EUI-48, SOIC-8 | 24AA025E48-I/SN (or T-I/SN, tape) | DigiKey / LCSC | 1 | $0.37 | $0.37 |
| C1 | 100 nF 50 V X7R, 0603 | any | any | 1 | ~$0.02 | ~$0.02 |
| R1 | 1 k, 0805, 5 % | any | any | 1 | ~$0.02 | ~$0.02 |
| J1 | JST GH 5-way, SMD, side entry | SM05B-GHS-TB | JST / DigiKey | 1 | ~$0.60 **estimate** | ~$0.60 |

`24AA025E48-I/SN` was out of stock at DigiKey when checked; the tape-and-reel `24AA025E48T-I/SN` is
the same die and pinout. **Do not substitute a plain 24AA02/24LC02** - the whole point of this part
is the factory-programmed EUI-48 at 0xFA, which the pod uses as its serial number.

## Cables

| Part | Spec | Qty | Unit | Total |
| --- | --- | --- | --- | --- |
| Coax jumper | RG316, SMA male - SMA male, 300 mm | 2 | ~$5 **estimate** | ~$10 |
| ID cable | JST GH 5-way, 1.25 mm pitch, 300 mm, same-side | 1 | ~$2 **estimate** | ~$2 |

Keep the coax jumpers as short as the cavity allows and identical in length between Tx and Rx: a
length difference shows up directly as a time-zero error, and matched jumpers make it cancel.

## Totals

| Group | Approximate cost per pod |
| --- | --- |
| Element boards (parts only) | ~$21 |
| Element PCBs | ~$25-60 **estimate**, depending on the quote and how many you order |
| ID board (parts + PCB) | ~$3 |
| Cables | ~$12 |
| **Electrical subtotal** | **~$64-99** |

Mechanical parts are the other half of the pod; see `bom_mechanical.md` for the cavity, absorber
and hardware.

## Assembly notes

* The element boards are hand-solderable throughout - 0805 resistors on a 15 mm pitch, one 6-pad
  balun, two 0603 inductors. Assembly houses will also take the position file from
  `build_pod.py --fab`, but 108 cheap resistors is an hour with an iron and a steady hand.
* The balun is polarised: pin 1 is marked by a dot on the top hat, and the silkscreen circle on the
  board marks the same corner. Fitting it 180 degrees out swaps the primary and secondary and the
  antenna will look like a dead short.
* Fit the resistors before the balun and connector; it is easier to work across a bare board.
