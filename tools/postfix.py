#!/usr/bin/env python3
"""Clean up autorouter output: vias with < 0.075 mm annular ring get a 0.3 mm drill;
tracks narrower than 0.1 mm are widened to 0.1 mm. Then refill zones."""
import os, pcbnew
from pcbnew import FromMM, ToMM
PCB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fmc_io.kicad_pcb")
b = pcbnew.LoadBoard(PCB)
nv = nt = 0
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA":
        w, d = t.GetWidth(pcbnew.F_Cu), t.GetDrillValue()
        if (w - d) / 2 < FromMM(0.075):
            t.SetDrill(FromMM(0.3)); nv += 1
    elif t.GetWidth() < FromMM(0.1):
        t.SetWidth(FromMM(0.1)); nt += 1
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(PCB, b)
print(f"fixed {nv} vias, {nt} tracks")
