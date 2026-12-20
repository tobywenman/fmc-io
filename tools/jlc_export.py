#!/usr/bin/env python3
"""Build the JLCPCB fabrication + assembly package into jlcpcb/.

  jlcpcb/fmc_io_gerbers.zip   Gerbers (Protel extensions) + Excellon drill (PTH / NPTH separate)
  jlcpcb/fmc_io_bom_jlc.csv   BOM: Comment, Designator, Footprint, LCSC Part #, MPN
  jlcpcb/fmc_io_cpl_jlc.csv   CPL: Designator, Mid X, Mid Y, Layer, Rotation

Mounting holes, the solder jumper and DNP parts are left out of BOM and CPL.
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
    zpath = os.path.join(OUT, "fmc_io_gerbers.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(g)):
            z.write(os.path.join(g, f), f)
    print(zpath, sorted(zipfile.ZipFile(zpath).namelist()))

# ---------------------------------------------------------------- BOM + CPL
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
    if fp.IsDNP() or a & pcbnew.FP_EXCLUDE_FROM_BOM or a & pcbnew.FP_EXCLUDE_FROM_POS_FILES:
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


groups = {}
for p in parts:
    groups.setdefault((p["value"], p["fpname"], p["mpn"], p["lcsc"]), []).append(p["ref"])
bom = os.path.join(OUT, "fmc_io_bom_jlc.csv")
with open(bom, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "MPN", "Quantity"])
    for (val, fpn, m, l), refs in sorted(groups.items(), key=lambda kv: refkey(sorted(kv[1], key=refkey)[0])):
        refs.sort(key=refkey)
        w.writerow([m or val, ",".join(refs), fpn, l, m, len(refs)])

cpl = os.path.join(OUT, "fmc_io_cpl_jlc.csv")
with open(cpl, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for p in sorted(parts, key=lambda p: refkey(p["ref"])):
        w.writerow([p["ref"], f"{p['x']:.4f}mm", f"{p['y']:.4f}mm", p["layer"], f"{p['rot']:g}"])
print(bom, len(groups), "lines;", cpl, len(parts), "parts")
