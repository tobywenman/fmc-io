#!/usr/bin/env python3
"""Build the JLCPCB fabrication + assembly package into jlcpcb/.

  jlcpcb/fmc_io_gerbers.zip   Gerbers (Protel extensions) + Excellon drill (PTH / NPTH separate)
                              + impedance_requirements.jpg (tools/impedance_note.py) when JLC_IMPEDANCE=1 is set
  jlcpcb/fmc_io_bom_jlc.csv   BOM: Comment, Designator, Footprint, LCSC Part #, MPN
  jlcpcb/fmc_io_cpl_jlc.csv   CPL: Designator, Mid X, Mid Y, Layer, Rotation

Mounting holes, the solder jumper, DNP parts and the hand-soldered through-hole parts (DIY: J2, J3, J5)
are left out of BOM and CPL.
LCSC part numbers come from tools/lcsc.csv (by value and footprint); lines marked "ask" there are
proposed substitutes and stay blank until approved.
"""
import csv, os, shutil, subprocess, sys, tempfile, zipfile
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.normpath(os.path.join(HERE, ".."))
PCB = os.path.join(PRJ, "fmc_io.kicad_pcb")
OUT = os.path.join(PRJ, "jlcpcb")
LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"


def run(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{' '.join(cmd)}\n{r.stdout}\n{r.stderr}")
    return r.stdout


os.makedirs(OUT, exist_ok=True)

# ---------------------------------------------------------------- gerbers + drill
with tempfile.TemporaryDirectory() as tmp:
    g = os.path.join(tmp, "gerber") + os.sep
    run("kicad-cli", "pcb", "export", "gerbers", "--layers", LAYERS, "--subtract-soldermask",
        "--check-zones", "--no-netlist", "-o", g, PCB)
    run("kicad-cli", "pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
        "--excellon-zeros-format", "decimal", "--excellon-oval-format", "alternate",
        "--drill-origin", "absolute", "--excellon-separate-th", "--generate-map", "--map-format", "gerberx2",
        "-o", g, PCB)
    if os.environ.get("JLC_IMPEDANCE"):   # only when ordering impedance control
        run(sys.executable, os.path.join(HERE, "impedance_note.py"), os.path.join(g, "impedance_requirements.jpg"))
    zpath = os.path.join(OUT, "fmc_io_gerbers.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(g)):
            z.write(os.path.join(g, f), f)
    print(zpath, sorted(zipfile.ZipFile(zpath).namelist()))

# ---------------------------------------------------------------- BOM + CPL
# Through-hole parts soldered by hand after delivery: no hand-soldering fee or through-hole fixture, and
# JLC needs no model for the USB socket.  Order them from LCSC (numbers in tools/lcsc.csv); LCSC can
# combine that order's shipping with the JLCPCB one at checkout.  Order them separately: LCSC numbers in tools/lcsc.csv.
DIY = {"J2", "J3", "J5"}
with open(os.path.join(HERE, "lcsc.csv")) as f:
    LCSC = {(r["Value"], r["Footprint"]): r["LCSC"] for r in csv.DictReader(f) if r["Status"] == "ok"}
mpn = {}
with open(os.path.join(PRJ, "fmc_io_bom.csv")) as f:
    for row in csv.DictReader(f):
        for r in row["Refs"].split(","):
            mpn[r] = row.get("MPN", "")

board = pcbnew.LoadBoard(PCB)
parts = []
for fp in board.GetFootprints():
    a = fp.GetAttributes()
    if fp.IsDNP() or a & pcbnew.FP_EXCLUDE_FROM_BOM or a & pcbnew.FP_EXCLUDE_FROM_POS_FILES or fp.GetReference() in DIY:
        continue
    ref = fp.GetReference()
    pos = fp.GetPosition()
    parts.append(dict(ref=ref, value=fp.GetValue(), fpname=str(fp.GetFPID().GetLibItemName()),
                      x=pcbnew.ToMM(pos.x), y=-pcbnew.ToMM(pos.y),   # KiCad Y grows down; CPL Y grows up
                      layer="Bottom" if fp.IsFlipped() else "Top",
                      rot=fp.GetOrientationDegrees() % 360,
                      mpn=mpn.get(ref, ""), lcsc=LCSC.get((fp.GetValue(), str(fp.GetFPID().GetLibItemName())), "")))


def refkey(r):
    i = len(r.rstrip("0123456789"))
    return r[:i], int(r[i:] or 0)


# One line per LCSC part: JLCPCB refuses to place a part number that appears on two lines
# (10uF and 10uF25V, 100k and 100k1% are the same part).  The line keeps the most specific value.
merged = {}
for p in parts:
    k = (p["lcsc"], p["fpname"]) if p["lcsc"] else (p["value"], p["fpname"], p["mpn"])
    g = merged.setdefault(k, dict(value=p["value"], mpn=p["mpn"], refs=[]))
    if len(p["value"]) > len(g["value"]):
        g["value"], g["mpn"] = p["value"], p["mpn"] or g["mpn"]
    g["refs"].append(p["ref"])
groups = {(g["value"], k[1], g["mpn"], k[0] if len(k) == 2 else ""): g["refs"] for k, g in merged.items()}
bom = os.path.join(OUT, "fmc_io_bom_jlc.csv")
with open(bom, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "MPN", "Quantity"])
    for (val, fpn, m, l), refs in sorted(groups.items(), key=lambda kv: refkey(sorted(kv[1], key=refkey)[0])):
        refs.sort(key=refkey)
        w.writerow([m or val, ",".join(refs), fpn, l, m, len(refs)])

# JLCPCB's part models are not always drawn the way KiCad's footprints are; add this to the rotation.
# J1: JLC's ASP-134604-01 runs its 40 pins along X, ours along Y (checked in JLC's placement viewer:
# the model's pin marker must sit on the off-centre alignment hole at the C40/H40 end).
JLC_ROT = {"J1": 270}
for p in parts:
    p["rot"] = (p["rot"] + JLC_ROT.get(p["ref"], 0)) % 360

cpl = os.path.join(OUT, "fmc_io_cpl_jlc.csv")
with open(cpl, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for p in sorted(parts, key=lambda p: refkey(p["ref"])):
        w.writerow([p["ref"], f"{p['x']:.4f}mm", f"{p['y']:.4f}mm", p["layer"], f"{p['rot']:g}"])
print(bom, len(groups), "lines;", cpl, len(parts), "parts")
