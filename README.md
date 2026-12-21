# FMC-IO: HDMI (video + audio) + 2× USB 2.0 mezzanine for the ALINX AXKU3

> **Not built yet.** Read "Before you order" below.

KiCad 10 project for a VITA 57.1 **single-width LPC** FMC card that plugs into the AXKU3's
FMC HPC socket and adds:

| Function | Implementation | FPGA interface |
|---|---|---|
| Video + audio out, HDMI type-A | ADI **ADV7513** HDMI 1.4 transmitter (up to 165 MHz pixel clock, 1080p60) | 24-bit RGB + DE/HS/VS + pixel clock, 3-wire I2S, I2C + interrupt, 1.8 V |
| 2× USB-A host (keyboard, mouse, hub…) | 2× Microchip **USB3320C** ULPI PHYs (low/full/high speed), TPS2051C 0.5 A power switch per port. **The host controller is FPGA logic** | 12-pin ULPI bus per port (60 MHz), shared reset, over-current per port, 1.8 V |
| Debug/expansion | 7 unused LA signals on a 2×5 2.54 mm header (1.8 V) | — |

![FMC-IO board, 3D render](docs/board_iso.png)

| Top | Bottom (FMC connector side, faces the carrier) |
|---|---|
| ![top](docs/board_top.png) | ![bottom](docs/board_bottom.png) |

*KiCad 3D renders (`tools/render.py`), shown with a black solder mask. The FMC connector, ADV7513 and stacked USB-A
have no 3D models in the KiCad library, so they appear as bare pads/outlines. The HDMI
connector and the other ICs are modelled. Front panel = right-hand edge in the top view.*

Everything talks to the FPGA at **1.8 V** (VADJ). That matches the AXKU3, whose LA pins
sit in HP banks 64/65 and can't run above 1.8 V. So the board needs no level shifters
on the fast paths.

## Files

| Path | What |
|---|---|
| `fmc_io.kicad_pro/.kicad_sch/.kicad_pcb` | KiCad project (root sheet + FMC, Power, HDMI, USB sheets) |
| `fmc_io.kicad_sym`, `sym-lib-table` | Project symbol library (custom ADV7513 + USB3320C + FMC LPC symbols, plus copies of the KiCad symbols used) |
| `fmc_io_bom.csv` | Grouped BOM with MPNs for the ICs/connectors |
| `FPGA_PINOUT.md` | Signal ↔ FMC pin ↔ AXKU3 ball table, spare-header pinout |
| `fpga/axku3_fmc_io.xdc` | Vivado constraints for the AXKU3 |
| `tools/` | Generators. `design.py` is the single source of truth for parts and nets |
| `jlcpcb/` | JLCPCB order package: Gerber/drill zip, BOM, CPL and order notes (`tools/jlc_export.py`) |

Regenerate after editing `tools/design.py`:

```sh
python3 tools/gen_sch.py          # schematic + symbol lib
python3 tools/gen_pcb.py          # board: outline, rules, placement (overwrites routing!)
python3 tools/critical_routes.py  # hand-planned TMDS and USB pairs, bypass parts, 5 V converter copper, locked
FR_ARGS="--router.optimizer.max_passes=3" \
  python3 tools/route.py ~/.local/share/freerouting/freerouting-2.6.0.jar 25   # autoroute + GND pours (~16 min)
python3 tools/postfix.py          # fix via annular rings / necked tracks left by the autorouter
FINISH_KEEPOUT="149.1,131.4,160.6,138.0" python3 tools/finish_route.py   # join what is left, stitch GND islands
python3 tools/widen_power.py      # widen supply tracks the autorouter necked down, where clearance allows
python3 tools/silk_art.py fmc_io.kicad_pcb fmc_io.kicad_pcb   # silkscreen art, name and date
python3 tools/tidy_refs.py fmc_io.kicad_pcb fmc_io.kicad_pcb  # move part labels to clear spots (needs numpy)
python3 tools/gen_fpga.py         # XDC + FPGA_PINOUT.md
python3 tools/jlc_export.py       # jlcpcb/ (LCSC numbers from tools/lcsc.csv)
python3 tools/render.py           # docs/board_*.png, shown with a black solder mask
```

The board here also has hand edits between the autorouter and `finish_route.py`, because the router
left both USB3320 STP pins (pin 29, between two VADJ pins) unrouted:

* a 0.45/0.3 mm via 0.6 mm above pin 29 of U9 and of U12, so STP leaves on the inner layers;
* beside U12 that spot was taken by USB_REF1 on In2.Cu, so that track's straight run moved 0.45 mm
  down, under the chip.

Once you start editing by hand in KiCad, stop regenerating. Use *Update PCB from
Schematic* as usual. The footprints are linked to the schematic symbols, and parity was
checked as 0 issues.

## Key design decisions

* **LPC connector (Samtec ASP-134604-01) on an HPC socket.** The AXKU3 only routes LA00–LA33
  (plus clocks and GTY lanes). All of those are in the LPC rows C/D/G/H, and an LPC
  mezzanine mates with an HPC carrier. Its position was cross-checked: the pad and guide-hole
  coordinates match a fit-tested public LPC template (michael-betz/fmc_lpc_template) to
  within 0.01 mm. The generator re-checks this every run.
* **Pinout sources.** VITA 57.1 LPC pinout from Xilinx UG810 fig. B-2. AXKU3 ball map from the
  AXKU3 manual table 14. ADV7513 and USB3320 connections follow their
  datasheets (pin tables were read from the PDFs, not from memory).
* **HDMI with audio.** The ADV7513 takes 24-bit RGB (`D[23:16]` = R) and I2S, at 1.8 V logic (VIH 1.35 V).
  It sends nothing until its registers are set over I2C (7-bit address 0x39, PD/AD strapped low). DDC
  and HPD are 5 V tolerant and go straight to the connector; the chip reads the EDID itself.
  Its 1.8 V comes from its own LDO (U4) through a 10 µH inductor per supply, and its 3.3 V pin has one too,
  as ADI's hardware guide shows. R_EXT (887 Ω 1%), the grounded CEC pins, the 10k HPD pull-down, the
  open-drain INT (pulled up to VADJ) and the PD/AD strap (0x72/0x39) were checked against that guide.
  Its bypass capacitors and R_EXT sit 1.2–2.1 mm from their pins, except the two AVDD pins between the
  TMDS pairs (3.4 and 5.3 mm).
* **USB PHYs, with the host controller in the FPGA.** An OHCI controller (low/full speed; SpinalHDL's
  `UsbOhci`, which Linux's standard OHCI driver runs) can use the PHYs through their 6-pin FS/LS serial
  mode. The same board can do 480 Mb/s if the FPGA gets a high-speed (EHCI) controller.
  Both ULPI buses are in bank 64, with the 60 MHz clocks on clock-capable pins (LA17, LA18).
  VBUS is off until the link sets DrvVbus. The PHYs stay in reset until the FPGA drives `USB_RES_N`.
* **One 12 MHz oscillator** is the reference of both USB3320s (REFSEL = 010; 3.3 V on REFCLK is allowed).
* **Power.** 12P0V → TPS62130 buck → 5 V for USB VBUS and HDMI +5V (about 0.55 A from
  12 V worst case; FMC allows 1 A). The 3P3V rail feeds the USB3320s and the ADV7513. Solder jumper JP1 can switch the 5 V rail to the
  EXT_5V header if your carrier doesn't supply 12P0V. **Check that the AXKU3 actually
  puts 12 V on FMC pins C35/C37** before relying on the buck.
  The buck's EN pin is driven by the carrier's power-good signal, PG_C2M (FMC pin D1), so 5 V comes up only
  once the carrier reports its supplies good. R3 (100k) pulls it up to 3P3V, so the buck still starts on a
  carrier that leaves D1 open. Never pull this net up to 12 V: it goes straight to the carrier.
* **Test points.** Nine bare 1.5 mm pads on top, labelled on the silkscreen: 12V, 5V, 3V3, VADJ, 1V8 (the ADV7513's
  LDO), 3V3AUX, PG (PG_C2M) and two GND. 5V is after JP1. There is nothing to fit, so they are not in the BOM.
* **FMC housekeeping.** PRSNT_M2C_L grounded. TDI–TDO looped so the carrier's JTAG chain isn't
  broken. FRU EEPROM (M24C02) on 3P3VAUX at 0x50 + GA[1:0], as VITA 57.1 requires.
  The I2C pull-ups are fitted DNP.

## Board

* 76.5 × 69 mm VITA 57.1 single-width outline with the stepped front section. 4 M2.5
  plated mounting holes, plus the FMC connector's 2 guide holes.
* 4 layers: F.Cu signal / **In1.Cu solid GND** / In2.Cu signal + GND fill / B.Cu signal + GND
  fill. FMC connector on the bottom (carrier side), everything else on top.
* Net classes: `TMDS_100R` (0.15/0.20 mm pair), `USB_90R` (0.20/0.20 mm pair), `Power` (0.5 mm),
  Default 0.15 mm track / 0.127 mm clearance, 0.3/0.55 mm vias. **The pair widths are estimates for a
  JLC04161H-7628-style stack-up.** Run them through your fab's impedance calculator and
  update the net classes before routing.

## Verification done

* ERC: no problems beyond footprint libraries missing from the KiCad setup it ran on.
* Netlist cross-check (`tools/check_netlist.py`): every pin lands on the intended net in KiCad's own netlist.
* PCB DRC (all severities): **0 errors, 0 unconnected items, 0 schematic-parity issues**. The remaining
  warnings are the J5 outline reaching the board edge and eight footprints differing from KiCad's library copy.
* Every one of the 626 connected pads is on the net `tools/design.py` gives it.
* Bypass capacitors and bias/reference resistors measured from their pins (see Key design decisions).
* Supply resistance along the copper: 5 V jumper to the far USB switch 9.5 mΩ, FMC 12 V to the
  converter 6 mΩ, USB switches to the sockets under 4 mΩ (from `tools/widen_power.py`'s widths).
* FMC connector registration vs. the fit-tested template: pads and guide holes within 0.02 mm.
* Not simulated or measured, and no Vivado build with the pinout yet.

## Routing

* **TMDS:** F.Cu only, no vias, straight through the ESD arrays. Every P = 17.80 mm, every N = 17.59 mm.
* **USB:** F.Cu only, no vias, 18.9 to 26.2 mm. The sockets have D+ and D- the other way round from the PHYs, so
  one line of each pair goes round its partner's pad: 5.5 to 5.8 mm of skew.
* **5 V converter:** laid out by hand (input capacitors at PVIN, short SW node).
* **Everything else:** Freerouting, then `finish_route.py` and the hand edits above. The router necks supply
  tracks down to 0.15 mm where it is short of room; `widen_power.py` takes them back to the widest
  width that clears (mostly 0.5 mm). The 0.15 mm pieces that are left are short branches.

## Before you order — please review

1. **Check the pair widths against your fab's stack-up.** They are estimates (see Board). The TMDS and USB
   pairs are drawn by `tools/critical_routes.py`.
2. **Refill zones (`B`) and re-run DRC** after any hand edit.
3. **Mechanical.** VITA 57.1 itself is paywalled. The outline, connector and front-hole
   positions come from public templates that agree with each other. The two holes near the
   connector differ by 0.3 mm between public sources (±31.19 used here). Check them against
   a real FMC card or the AXKU3 standoffs. The stacked USB-A (about 15.6 mm tall) is taller
   than a standard FMC bezel: fine on a bench, not in a chassis.
4. **Silkscreen** has cosmetic overlaps (reference designators). Tidy them before
   ordering. They don't affect fabrication.
5. **Parts.** Every BOM line has an LCSC number (`tools/lcsc.csv`, which also gives each choice's
   rating). Stock changes daily, so check it in JLC's BOM matcher before you pay. At the last check
   the tightest were J1 (FMC connector, 54), U3 (ADV7513, 272), U4 (355) and C41/C50 (475).
   Substitutes for parts LCSC doesn't stock: L2–L5 TDK MLP2520S100MT0S1, L1 Sumida
   0412CDMCCDS-2R2MC, X1 Abracon ASEMB-12.000MHZ-LC-T (MEMS, same pinout), J5 Molex 67298-3090
   (same land pattern as the Würth 61400826021 the footprint is named after; Foxconn UB1112C-8FDE-4F, C2761534, also fits).
6. **Build the pinout in Vivado** (`fpga/axku3_fmc_io.xdc`), and measure VADJ and 12 V on the AXKU3's FMC connector.

## License

MIT. See [LICENSE](LICENSE). The KiCad library symbols and footprints copied into this project
keep their own licence (CC-BY-SA 4.0 with the KiCad library exception).
