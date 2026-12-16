#!/usr/bin/env python3
"""Autoroute fmc_io.kicad_pcb with Freerouting, then pour GND and fill zones.

usage: route.py /path/to/freerouting.jar [max_passes]
"""
import os, subprocess, sys
import pcbnew
from pcbnew import FromMM

HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.abspath(os.path.join(HERE, ".."))
PCB = os.path.join(PRJ, "fmc_io.kicad_pcb")
JAR = sys.argv[1]
PASSES = sys.argv[2] if len(sys.argv) > 2 else "40"
WORK = os.environ.get("ROUTE_WORK", HERE)

board = pcbnew.LoadBoard(PCB)
board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)      # solid GND reference plane, no signals
board.SetLayerName(pcbnew.In1_Cu, "In1.Cu")
dsn = os.path.join(WORK, "fmc_io.dsn"); ses = os.path.join(WORK, "fmc_io.ses")
if not pcbnew.ExportSpecctraDSN(board, dsn):
    raise SystemExit("DSN export failed")
print("exported", dsn)
r = subprocess.run(["java", "-jar", JAR, "-de", dsn, "-do", ses, "-mp", PASSES, "-mt", "4",
                    "--gui.enabled=false"] + os.environ.get("FR_ARGS", "").split(), cwd=WORK)
if r.returncode != 0 or not os.path.exists(ses):
    raise SystemExit("freerouting failed")
if not pcbnew.ImportSpecctraSES(board, ses):
    raise SystemExit("SES import failed")

# GND pours on the remaining copper layers (In1 already has the full plane)
gnd = board.FindNet("GND")
outline = None
for z in list(board.Zones()):
    if z.GetLayer() == pcbnew.In1_Cu:
        outline = z.Outline()
for layer, prio in ((pcbnew.F_Cu, 0), (pcbnew.B_Cu, 0), (pcbnew.In2_Cu, 0)):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer); z.SetNet(gnd); z.SetAssignedPriority(prio)
    z.Outline().AddOutline(outline.Outline(0))
    z.SetLocalClearance(FromMM(0.25)); z.SetMinThickness(FromMM(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(FromMM(0.25)); z.SetThermalReliefSpokeWidth(FromMM(0.3))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    board.Add(z)
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
pcbnew.SaveBoard(PCB, board)
print("routed + filled:", PCB)
