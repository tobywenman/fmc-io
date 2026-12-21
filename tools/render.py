#!/usr/bin/env python3
"""Render docs/board_{top,bottom,iso}.png with a black solder mask.

usage: render.py [IN.kicad_pcb [OUT_DIR]]
The colour is set on a temporary copy; the board file and its fabrication settings are not changed.
"""
import os, shutil, subprocess, sys, tempfile

PRJ = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
MASK, SILK = "Black", "White"
VIEWS = {"top": ["--side", "top"], "bottom": ["--side", "bottom"],
         "iso": ["--perspective", "--rotate", "320,0,330", "--zoom", "0.9"]}

def layer(name, kind, *props):
    return f'(layer "{name}" (type "{kind}") {" ".join(props)})'

def stackup():
    cu = "(thickness 0.035)"; fr4 = '(material "FR4") (epsilon_r 4.4) (loss_tangent 0.02)'
    mask, silk = f'(color "{MASK}") (thickness 0.01)', f'(color "{SILK}")'
    return "(stackup " + " ".join([
        layer("F.SilkS", "Top Silk Screen", silk), layer("F.Paste", "Top Solder Paste"),
        layer("F.Mask", "Top Solder Mask", mask), layer("F.Cu", "copper", cu),
        layer("dielectric 1", "prepreg", "(thickness 0.2)", fr4), layer("In1.Cu", "copper", cu),
        layer("dielectric 2", "core", "(thickness 1.04)", fr4), layer("In2.Cu", "copper", cu),
        layer("dielectric 3", "prepreg", "(thickness 0.2)", fr4), layer("B.Cu", "copper", cu),
        layer("B.Mask", "Bottom Solder Mask", mask), layer("B.Paste", "Bottom Solder Paste"),
        layer("B.SilkS", "Bottom Silk Screen", silk),
        '(copper_finish "None") (dielectric_constraints no)']) + ")\n"

pcb = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PRJ, "fmc_io.kicad_pcb")
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(PRJ, "docs")
with tempfile.TemporaryDirectory() as tmp:
    s = open(pcb).read()
    if "(stackup" in s or s.count("\t(setup\n") != 1:
        sys.exit("the board now has its own stackup: set the mask colour there and drop stackup() here")
    copy = os.path.join(tmp, "fmc_io.kicad_pcb")
    open(copy, "w").write(s.replace("\t(setup\n", "\t(setup\n" + stackup()))
    shutil.copy(os.path.join(PRJ, "fmc_io.kicad_pro"), tmp)
    jobs = [subprocess.Popen(["kicad-cli", "pcb", "render", "--use-board-stackup-colors", "--quality", "high",
                              "--background", "opaque", "-w", "1568", "-h", "872", *args,
                              "-o", os.path.join(out, f"board_{name}.png"), copy], stdout=subprocess.DEVNULL)
            for name, args in VIEWS.items()]
    if any([j.wait() for j in jobs]):
        sys.exit("render failed")
