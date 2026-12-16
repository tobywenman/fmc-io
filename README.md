# FMC-IO: HDMI + 2× USB host + audio mezzanine for the ALINX AXKU3

KiCad 10 project for a VITA 57.1 **single-width LPC** FMC card that plugs into the AXKU3's
FMC HPC socket and adds:

| Function | Implementation | FPGA interface |
|---|---|---|
| Video out, HDMI type-A | TI **TFP410** TMDS transmitter (DVI 1.0 signalling, up to 165 MHz pixel clock, 1080p60) | 24-bit RGB + DE/HS/VS + differential pixel clock, 1.8 V |
| 2× USB-A host (keyboard, mouse, hub…) | 2× Maxim **MAX3421E** USB host controllers, TPS2051C 0.5 A power switch per port | shared SPI (≤26 MHz) + SS/INT per chip, 1.8 V |
| 3.5 mm headphone/line out | TI **PCM5102A** I2S DAC → **TPA6132A2** ground-centred headphone amp | 3-wire I2S + enable, 1.8 V |
| Debug/expansion | 23 unused LA signals on a 2×13 2.54 mm header (1.8 V) | — |

![FMC-IO board, 3D render](docs/board_iso.png)

| Top | Bottom (FMC connector side, faces the carrier) |
|---|---|
| ![top](docs/board_top.png) | ![bottom](docs/board_bottom.png) |

*KiCad 3D renders (`kicad-cli pcb render`). The FMC connector, stacked USB-A and 3.5 mm jack
have no 3D models in the KiCad library, so they appear as bare pads/outlines. The HDMI
connector and all ICs are modelled. Front panel = right-hand edge in the top view.*

Everything talks to the FPGA at **1.8 V** (VADJ). That matches the AXKU3, whose LA pins
sit in HP banks 64/65 and can't run above 1.8 V. So the board needs no level shifters
on the fast paths.

## Files

| Path | What |
|---|---|
| `fmc_io.kicad_pro/.kicad_sch/.kicad_pcb` | KiCad project (root sheet + FMC, Power, HDMI, Audio, USB sheets) |
| `fmc_io.kicad_sym`, `sym-lib-table` | Project symbol library (custom MAX3421E + FMC LPC symbols, plus copies of the KiCad symbols used) |
| `fmc_io_bom.csv` | Grouped BOM with MPNs for the ICs/connectors |
| `FPGA_PINOUT.md` | Signal ↔ FMC pin ↔ AXKU3 ball table, spare-header pinout |
| `fpga/axku3_fmc_io.xdc` | Vivado constraints for the AXKU3 |
| `tools/` | Generators. `design.py` is the single source of truth for parts and nets |
| `jlcpcb/` | JLCPCB order package: Gerber/drill zip, BOM, CPL and order notes (`tools/jlc_export.py`) |

Regenerate after editing `tools/design.py`:

```sh
python3 tools/gen_sch.py      # schematic + symbol lib
python3 tools/gen_pcb.py      # board: outline, rules, placement (overwrites routing!)
FR_ARGS="--router.optimizer.max_passes=3" \
  python3 tools/route.py ~/.local/share/freerouting/freerouting-2.6.0.jar 20   # autoroute + GND pours (~35 min)
python3 tools/postfix.py      # fix via annular rings / necked tracks left by the autorouter
python3 tools/finish_route.py # finish leftover power/GND connections, stitch islands (~10 min)
python3 tools/hdmi_reroute.py # hand-planned TMDS lanes (see "HDMI routing"); then re-run finish_route.py with
                              # FINISH_EXTRA=<nets it prints> FINISH_KEEPOUT="149.6,127.5,160.6,133.0"
python3 tools/gen_fpga.py     # XDC + FPGA_PINOUT.md
```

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
  AXKU3 manual table 14. TFP410, MAX3421E, PCM5102A and TPA6132A2 connections follow their
  datasheets (pin tables were read from the PDFs, not from memory).
* **HDMI is DVI-signalling.** The TFP410 sends standard TMDS video, which every HDMI monitor/TV
  accepts on an HDMI connector. It cannot send HDMI audio or InfoFrames, so audio goes to the
  3.5 mm jack instead. Configuration is by strap pins (no I2C needed): 24-bit, rising
  edge, differential IDCK. VREF = 0.857 V (low-swing 1.8 V mode).
* **USB uses two MAX3421E, not four.** The 61 mm front panel fits a 3.5 mm jack + HDMI + one
  stacked dual USB-A (about 46 mm of connectors between the front mounting holes), but not a
  second stacked USB-A. For more ports, plug in a USB hub: the MAX3421E supports
  low-speed devices behind a full-speed hub (HUBPRE). The SPI interface works with
  existing host stacks (e.g. the USB Host Shield 2.0 library) on a soft CPU.
* **Small packages beside the HDMI lanes.** U4 (PD level shifter) is an SN74LVC1T45**DCK** (SC-70-6)
  and U8 (DDC level shifter) a PCA9306**DCUR** (TI VSSOP-8 2.3 × 2 mm). Both have the same pinout as
  the SOT-23 / SO-8 parts first used, but the larger packages sat across the straight TMDS path
  and there was nowhere else for them. U8's pin 1 (GND) has a 0.15 mm local pad clearance,
  because the VSSOP pads are 0.15 mm apart and the GND net class asks for 0.2 mm.
* **One 12 MHz oscillator drives both MAX3421E XI pins** (allowed by the datasheet; XO left open).
* **Audio level.** The DAC gives 2.1 Vrms. A 33 kΩ series resistor into the amp's 26.4 kΩ input
  (gain −6 dB) keeps the amp input under its 1.8 V limit. That gives about 7 mW into 32 Ω
  headphones; set the volume digitally.
* **Power.** 12P0V → TPS62130 buck → 5 V for USB VBUS and HDMI +5V (about 0.55 A from
  12 V worst case; FMC allows 1 A). The 3P3V rail feeds the TFP410, MAX3421E and audio,
  each with ferrite-filtered supplies. Solder jumper JP1 can switch the 5 V rail to the
  EXT_5V header if your carrier doesn't supply 12P0V. **Check that the AXKU3 actually
  puts 12 V on FMC pins C35/C37** before relying on the buck.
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

* ERC: 0 errors / 0 warnings.
* Netlist cross-check (`tools/check_netlist.py`): all 728 assigned pins land on the intended
  net in KiCad's own exported netlist.
* PCB ↔ schematic parity (`kicad-cli pcb drc --schematic-parity`): 0 issues.
* FMC connector registration vs. the fit-tested template: pads and both guide holes within
  0.01 mm.
* PCB DRC after routing: **0 electrical violations and 0 unconnected items** (clearance, width, annular ring, holes).
  The only remaining items are cosmetic silkscreen overlaps, plus 4 notes saying the
  mounting-hole pads were resized from the library version.

## Routing status

Autorouted with Freerouting 2.6.0 (20 routing passes + 3 optimiser passes), cleaned up by
`tools/postfix.py`, then finished by `tools/finish_route.py`. That last script is a small
grid router: it joins each net's loose pieces on F/In2/B, ties each GND pad and every
GND pour island to the In1 plane with a via, and moves low-speed tracks aside if they're in
the way. It never touches TMDS or USB pairs. It then deletes redundant vias and dangling stubs.
`FINISH_KEEPOUT` keeps its new F.Cu tracks and vias out of given boxes.

**All connections are made** (DRC: 0 unconnected, 0 electrical violations, 0 schematic-parity issues).

### HDMI routing

The autorouter's TMDS routing (P/N halves on different layers, wandering under the ESD
arrays) was replaced by hand-planned lanes, drawn by `tools/hdmi_reroute.py`:

* All four pairs run on **F.Cu only, over the solid In1 GND plane, with no vias**. The TFP410's TMDS
  pins, the ESD arrays and the HDMI connector are in the same order, so nothing crosses.
* Between the TFP410 and the ESD arrays the pairs are straight and coupled, at 0.15 mm width and
  0.2 mm gap (the `TMDS_100R` class), 1.5 mm pair pitch.
* **Flow-through ESD.** U5 (D2/D1) and U6 (D0/CK) sit in line with the TFP410 pins. Each line runs
  straight across its TPD4E05U06 from IO pad to the NC pad opposite (1→10, 2→9, 4→7, 5→6), as in
  TI's layout guide. The NC pins are tied to that line's net in the schematic, so DRC and
  parity agree. Each array's GND pins 3 and 8 are joined under the body and go to a GND via
  between the pairs.
* A short 45° fan-out takes each pair from 0.5 mm pitch onto the connector pads, which have a
  GND pin between P and N.
* Lengths: every P = 17.80 mm and every N = 17.59 mm. Pair-to-pair matching is exact. The
  0.21 mm intra-pair difference (about 1.4 ps) comes from the connector fan-out.
* The TFP410's GND pins 20/26/32 and TVDD pins 23/29 between the TMDS pins escape to vias
  in the gaps between pairs, right at the chip. Apart from those and the ESD GND vias, the lane
  area holds no other copper on F.Cu and no other vias.

## Before you order — please review

1. **Check the HDMI lanes against your fab's stack-up.** The pair widths are estimates (see
   Board). If your fab's calculator gives a different width/gap for 100 Ω, the lanes are drawn
   by `tools/hdmi_reroute.py` (`W`, `GAP`). Look over the USB pairs the same way, and the 1.8 V
   parallel bus to the TFP410 (≤ 148.5 MHz), which is the other timing-sensitive group.
2. **Refill zones (`B`) and re-run DRC** after any hand edit.
3. **Mechanical.** VITA 57.1 itself is paywalled. The outline, connector and front-hole
   positions come from public templates that agree with each other. The two holes near the
   connector differ by 0.3 mm between public sources (±31.19 used here). Check them against
   a real FMC card or the AXKU3 standoffs. The stacked USB-A (about 15.6 mm tall) is taller
   than a standard FMC bezel: fine on a bench, not in a chassis.
4. **Silkscreen** has cosmetic overlaps (reference designators). Tidy them before
   ordering. They don't affect fabrication.
5. **Capacitor voltage ratings.** Use ≥10 V X5R/X7R on 5 V nets, 25 V on 12 V (marked), and
   check DC-bias derating on the 22 µF/100 µF parts.

## License

MIT. See [LICENSE](LICENSE). The KiCad library symbols and footprints copied into this project
keep their own licence (CC-BY-SA 4.0 with the KiCad library exception).
