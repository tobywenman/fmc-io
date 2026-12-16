#!/usr/bin/env python3
"""One-shot rework of the HDMI (TMDS) routing on fmc_io.kicad_pcb.

The autorouter split TMDS P/N halves across layers and wandered under the ESD arrays.
This script:
  * swaps U4 (SN74LVC1T45 -> SC-70 DCK) and U8 (PCA9306 -> VSSOP-8 DCU) to the smaller
    packages now in design.py, and moves them, R15 and C21 out of the TMDS corridor;
  * moves the ESD arrays so U5 (D2/D1) and U6 (D0/CK) line up with the TFP410 pins, and
    gives their NC pads the net of the line that crosses them (TI flow-through layout);
  * deletes every TMDS track/via, plus any F.Cu copper in the corridor and around the
    moved parts;
  * draws the four pairs on F.Cu (over the solid In1 GND plane): straight, no vias,
    0.15 mm / 0.2 mm gap between the TFP410 and the ESD arrays, flow-through across
    U5/U6, then a short 45-degree fan-out onto the HDMI connector pads;
  * adds GND vias for the TFP410 GND pins and the ESD GND pins between the pairs, and
    TVDD stub + via for TFP410 pins 23/29.
Afterwards run finish_route.py with FINISH_EXTRA set to the nets this prints, to reconnect
what was ripped up.
"""
import os, sys
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, "..", "fmc_io.kicad_pcb")
FPLIB = "/usr/share/kicad/footprints"

# load library footprints first: after FootprintLoad the SWIG wrappers of objects fetched earlier go stale
NEWFP = {k: pcbnew.FootprintLoad(os.path.join(FPLIB, k[0] + ".pretty"), k[1])
         for k in [("Package_TO_SOT_SMD", "SOT-363_SC-70-6"), ("Package_SO", "VSSOP-8_2.3x2mm_P0.5mm")]}
b = pcbnew.LoadBoard(PCB)
P = lambda x, y: VECTOR2I(FromMM(x), FromMM(y))
net = lambda n: b.FindNet(n)


def seg_hits_box(ax, ay, bx, by, box, m):
    """Liang-Barsky: does segment a-b come within m of the axis-aligned box?"""
    x0, y0, x1, y1 = box[0] - m, box[1] - m, box[2] + m, box[3] + m
    t0, t1, dx, dy = 0.0, 1.0, bx - ax, by - ay
    for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
        if p == 0:
            if q < 0: return False
        else:
            t = q / p
            if p < 0: t0 = max(t0, t)
            else: t1 = min(t1, t)
            if t0 > t1: return False
    return True


def fp_box(fp):
    bb = fp.GetBoundingBox(False)
    return ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom())


# ---------------------------------------------------------------- parts
rip_boxes = []
MOVES = {   # ref: (x, y, rot, new footprint or None, new value)
    "U4": (151.6, 126.2, 0, ("Package_TO_SOT_SMD", "SOT-363_SC-70-6"), "SN74LVC1T45DCK"),
    "U8": (158.5, 134.75, 0, ("Package_SO", "VSSOP-8_2.3x2mm_P0.5mm"), "PCA9306DCUR"),
    "R15": (154.55, 125.6, 90, None, None),
    "C21": (149.53, 135.35, 270, None, None),
    "C20": (151.5, 135.75, 90, None, None),
    "U9": (161.0, 125.05, 90, None, None),
    "U5": (161.5, 128.75, 0, None, None),
    "U6": (161.5, 131.75, 0, None, None),
}
FPS = {fp.GetReference(): fp for fp in b.GetFootprints() if fp.GetReference() in MOVES}
rip_boxes += [fp_box(FPS[r]) for r in MOVES]
info = {r: dict(nets={p.GetNumber(): p.GetNetname() for p in FPS[r].Pads()}, path=FPS[r].GetPath().AsString(),
                sheetname=FPS[r].GetSheetname(), sheetfile=FPS[r].GetSheetfile(), attr=FPS[r].GetAttributes(),
                fields={f.GetName(): f.GetText() for f in FPS[r].GetFields()}) for r in MOVES}
dead = []
for ref, (x, y, rot, newfp, val) in MOVES.items():
    if newfp:
        d = info[ref]
        fp = NEWFP[newfp]
        fp.SetFPID(pcbnew.LIB_ID(newfp[0], newfp[1]))
        fp.SetReference(ref); fp.SetValue(val)
        fp.SetPath(pcbnew.KIID_PATH(d["path"]))
        fp.SetSheetname(d["sheetname"]); fp.SetSheetfile(d["sheetfile"]); fp.SetAttributes(d["attr"])
        for k in ("Datasheet", "Description"):
            if k in d["fields"] and fp.HasField(k): fp.GetField(k).SetText(d["fields"][k])
        if ref == "U8": fp.GetField("Datasheet").SetText("http://www.ti.com/lit/ds/symlink/pca9306.pdf")
        fp.SetOrientationDegrees(rot); fp.SetPosition(P(x, y))
        dead.append(FPS[ref])
        b.Add(fp)
        for p in fp.Pads(): p.SetNet(b.FindNet(d["nets"][p.GetNumber()]))
        if ref == "U8":   # VSSOP-8 pads are 0.15 mm apart; GND (Power class) would want 0.2 mm next to pin 2
            [p for p in fp.Pads() if p.GetNumber() == "1"][0].SetLocalClearance(FromMM(0.15))
    else:
        FPS[ref].SetOrientationDegrees(rot); FPS[ref].SetPosition(P(x, y))
for fp in dead: b.Remove(fp)
pcbnew.SaveBoard(PCB, b)
b = pcbnew.LoadBoard(PCB)          # fresh wrappers
rip_boxes += [fp_box(b.FindFootprintByReference(r)) for r in MOVES]

# ESD flow-through: NC pad gets the net of the IO pad opposite it
for ref in ("U5", "U6"):
    fp = b.FindFootprintByReference(ref)
    pads = {p.GetNumber(): p for p in fp.Pads()}
    for io, nc in (("1", "10"), ("2", "9"), ("4", "7"), ("5", "6")):
        pads[nc].SetNetCode(pads[io].GetNetCode())

# ---------------------------------------------------------------- rip-up
XV, XG = 149.3, 158.9                   # via columns: TFP410 GND/TVDD escapes, ESD GND
NEW_VIAS = [(XV, y) for y in (127.25, 128.75, 130.25, 131.75, 133.25)] + [(XG, 128.75), (XG, 131.75)]
X_U3, X_J4 = 147.675, 165.14          # pad centres
CORRIDOR = (148.45, 126.9, 163.84, 133.5)
rip_boxes.append(CORRIDOR)
ripped_nets, n_rip = set(), 0
for t in list(b.GetTracks()):
    nm = t.GetNetname()
    if "TMDS" in nm:
        b.Remove(t); n_rip += 1; continue
    if t.GetClass() == "PCB_VIA":
        x, y = ToMM(t.GetPosition().x), ToMM(t.GetPosition().y)
        hit = any(seg_hits_box(x, y, x, y, bx, ToMM(t.GetWidth(pcbnew.F_Cu)) / 2 + 0.2) for bx in rip_boxes)
    elif t.GetLayer() == pcbnew.F_Cu:
        s, e = t.GetStart(), t.GetEnd()
        hit = any(seg_hits_box(ToMM(s.x), ToMM(s.y), ToMM(e.x), ToMM(e.y), bx, ToMM(t.GetWidth()) / 2 + 0.2)
                  for bx in rip_boxes)
    else:
        hit = False
    if not hit:   # anything, on any layer, where a new via goes
        if t.GetClass() == "PCB_VIA":
            s_ = e_ = t.GetPosition(); w = ToMM(t.GetWidth(pcbnew.F_Cu))
        else:
            s_, e_, w = t.GetStart(), t.GetEnd(), ToMM(t.GetWidth())
        hit = any(seg_hits_box(ToMM(s_.x), ToMM(s_.y), ToMM(e_.x), ToMM(e_.y), (vx, vy, vx, vy), 0.275 + w / 2 + 0.2)
                  for vx, vy in NEW_VIAS) and t.GetNetname() != "GND"
    if hit:
        ripped_nets.add(nm); b.Remove(t); n_rip += 1

# ---------------------------------------------------------------- new copper
W, GAP = 0.15, 0.2
NECK = (0.5 - (W + GAP)) / 2           # 0.075: pin pitch 0.5 -> pair pitch 0.35
XN0, XN1 = 148.6, 159.4                 # neck region (coupled 0.15/0.2)
X_ESD_L, X_ESD_R = 161.5 - 0.385, 161.5 + 0.385
XJ = 162.3                              # start of fan-out to the connector
PAIRS = [  # name, pin y at TFP410/ESD (P, N), connector pad y (P, N)
    ("D2", (127.75, 128.25), (127.1, 128.1)),
    ("D1", (129.25, 129.75), (128.6, 129.6)),
    ("D0", (130.75, 131.25), (130.1, 131.1)),
    ("CK", (132.25, 132.75), (131.6, 132.6)),
]


def track(pts, netname, w, layer=pcbnew.F_Cu):
    n = net(netname)
    assert n, netname
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(P(ax, ay)); t.SetEnd(P(bx, by))
        t.SetLayer(layer); t.SetWidth(FromMM(w)); t.SetNet(n)
        b.Add(t)


def via(x, y, netname, d, dr):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(P(x, y)); v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetWidth(pcbnew.F_Cu, FromMM(d)); v.SetDrill(FromMM(dr)); v.SetNet(net(netname))
    b.Add(v)


for name, (yp, yn), (jp, jn) in PAIRS:
    for pol, y, yj, sgn in (("P", yp, jp, +1), ("N", yn, jn, -1)):
        yc = y + sgn * NECK               # P moves down, N moves up, toward the pair centre
        dj = abs(yj - y)
        pts = [(X_U3, y), (XN0, y), (XN0 + NECK, yc), (XN1, yc), (XN1 + NECK, y),
               (X_ESD_L, y), (X_ESD_R, y), (XJ, y), (XJ + dj, yj), (X_J4, yj)]
        track(pts, f"/HDMI/TMDS_{name}_{pol}", W)

# TFP410 GND pins 32/26/20 and TVDD pins 29/23 escape between the pairs
for y, nm in ((127.25, "GND"), (130.25, "GND"), (133.25, "GND")):
    track([(X_U3, y), (XV, y)], nm, 0.2); via(XV, y, nm, 0.55, 0.3)
for y in (128.75, 131.75):
    track([(X_U3, y), (XV, y)], "/HDMI/TFP_TVDD", 0.15); via(XV, y, "/HDMI/TFP_TVDD", 0.45, 0.2)
# ESD GND: pin 3 <-> pin 8 under the body, via between the pairs in the coupled region
for y in (128.75, 131.75):
    track([(XG, y), (X_ESD_L, y), (X_ESD_R, y)], "GND", 0.2); via(XG, y, "GND", 0.55, 0.3)

pcbnew.SaveBoard(PCB, b)
ripped_nets -= {"GND", ""}
print(f"ripped {n_rip} items")
print("FINISH_EXTRA=" + ",".join(sorted(ripped_nets)))
