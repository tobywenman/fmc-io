#!/usr/bin/env python3
"""Draw the impedance-control requirements JLCPCB asks for (signal layer, reference layer, target,
trace width and gap, and where the traces are) as a JPG.  jlc_export.py puts it in the Gerber zip.

usage: impedance_note.py [out.jpg]
"""
import json, os, sys
import pcbnew
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.normpath(os.path.join(HERE, ".."))
PCB = os.path.join(PRJ, "fmc_io.kicad_pcb")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PRJ, "jlcpcb", "impedance.jpg")

CLASSES = [  # (net class, target, colour, nets matched by)
    ("TMDS_100R", "100 ohm differential", (200, 30, 30), lambda n: "TMDS_" in n),
    ("USB_90R", "90 ohm differential", (20, 90, 220), lambda n: n.endswith(("_DP", "_DM")) and "USB" in n),
]

b = pcbnew.LoadBoard(PCB)
mm = pcbnew.ToMM
ns = {c["name"]: c for c in json.load(open(os.path.join(PRJ, "fmc_io.kicad_pro")))["net_settings"]["classes"]}
bb = b.GetBoardEdgesBoundingBox()
x0, y0, x1, y1 = mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())

K = 14                                   # px per mm
M = 30                                   # margin
TW = 1260                                # table width
W, H = int((x1 - x0) * K) + 2 * M + TW, max(int((y1 - y0) * K) + 2 * M, 900)
img = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(img)
f = lambda s: ImageFont.load_default(size=s)
P = lambda x, y: (M + (x - x0) * K, M + (y - y0) * K)

outline = pcbnew.SHAPE_POLY_SET()       # board outline
b.GetBoardPolygonOutlines(outline, False)
for k in range(outline.OutlineCount()):
    o = outline.Outline(k)
    pts = [P(mm(o.CPoint(i).x), mm(o.CPoint(i).y)) for i in range(o.PointCount())]
    d.line(pts + pts[:1], fill="black", width=2)
for fp in b.GetFootprints():             # top-side pads, faint
    for p in fp.Pads():
        if p.IsOnLayer(pcbnew.F_Cu):
            sh = p.GetEffectivePolygon(pcbnew.F_Cu).Outline(0)
            d.polygon([P(mm(sh.CPoint(i).x), mm(sh.CPoint(i).y)) for i in range(sh.PointCount())], fill=(215, 215, 215))
for t in b.GetTracks():                  # all top-layer tracks faint, controlled ones in colour
    if t.GetClass() == "PCB_VIA" or t.GetLayer() != pcbnew.F_Cu:
        continue
    n = t.GetNetname().split("/")[-1]
    col = next((c for _, _, c, m in CLASSES if m(n)), (200, 200, 200))
    w = max(2, int(mm(t.GetWidth()) * K)) if col != (200, 200, 200) else 1
    d.line([P(mm(t.GetStart().x), mm(t.GetStart().y)), P(mm(t.GetEnd().x), mm(t.GetEnd().y))], fill=col, width=w)
for fp in b.GetFootprints():             # label the parts the pairs run between
    if fp.GetReference() in ("U3", "U5", "U6", "J4", "U9", "U12", "U11", "U14", "J5") and not fp.IsFlipped():
        q = fp.GetPosition()
        d.text(P(mm(q.x), mm(q.y)), fp.GetReference(), fill="black", font=f(22), anchor="mm")

tx = int((x1 - x0) * K) + 2 * M + 20
y = M
d.text((tx, y), "FMC-IO (fmc_io) - impedance control requirements", fill="black", font=f(30)); y += 50
d.text((tx, y), "Stack-up JLC04161H-7628, 1.6 mm, 4 layers. Top view (F.Cu).", fill="black", font=f(22)); y += 34
d.text((tx, y), "Please adjust trace width/gap to meet the targets and send for confirmation.", fill="black", font=f(22)); y += 50
rows = [("Traces", "Signal layer", "Reference layer", "Target", "Width / gap (mm)")]
for name, target, col, _ in CLASSES:
    c = ns[name]
    nets = "TMDS D0-D2, CK (P/N)" if "TMDS" in name else "USB0, USB1 D+/D-"
    rows.append((nets, "L1 top (F.Cu)", "L2 (In1.Cu, solid GND)", target, f"{c['diff_pair_width']} / {c['diff_pair_gap']}"))
cols = [0, 270, 450, 700, 930]
for i, r in enumerate(rows):
    for j, v in enumerate(r):
        colr = "black" if i == 0 or j else CLASSES[i - 1][2]
        d.text((tx + cols[j], y), v, fill=colr, font=f(22 if i else 21))
    y += 38
y += 20
for line in [
    "Red: HDMI TMDS pairs, U3 (ADV7513) -> U5/U6 (ESD) -> J4 (HDMI connector).",
    "Blue: USB pairs, U9/U12 (USB3320) -> U11/U14 (ESD) -> J5 (USB-A).",
    "All controlled traces are on the top layer only, with no vias.",
    "Where a USB trace is 0.18 mm it is necked down beside a pad; keep that as it is.",
]:
    d.text((tx, y), line, fill="black", font=f(22)); y += 34
img.save(OUT, quality=92)
print(OUT)
