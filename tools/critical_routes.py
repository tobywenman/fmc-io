#!/usr/bin/env python3
"""Hand-planned differential pairs and converter copper, drawn and locked before autorouting (run after gen_pcb.py).

All on F.Cu over the solid In1 GND plane (the pairs without vias):
  * TMDS: ADV7513 -> flow-through ESD arrays -> HDMI connector, 0.15 mm / 0.2 mm gap, plus the
    escapes of the pins between the pairs (AVDD 19/25, PD 22) and the ESD GND vias;
  * USB: USB3320 -> USBLC6 -> stacked USB-A, 0.2 mm / 0.2 mm gap.  The sockets have D+ and D- the
    other way round from the PHY, so one line of each pair goes round its partner's pad.
Coordinates are board-relative (gen_pcb.py's frame).
"""
import math, os
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, "..", "fmc_io.kicad_pcb")
b = pcbnew.LoadBoard(PCB)
P = lambda x, y: VECTOR2I(FromMM(100 + x), FromMM(100 + y))
LEN = {}


def net(n):
    r = b.FindNet(n)
    assert r, n
    return r


def track(pts, name, w, layer=pcbnew.F_Cu):
    for p, q in zip(pts, pts[1:]):
        if p == q: continue
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(P(*p)); t.SetEnd(P(*q)); t.SetLayer(layer); t.SetWidth(FromMM(w)); t.SetNet(net(name))
        t.SetLocked(True); b.Add(t)
        LEN[name] = LEN.get(name, 0) + math.dist(p, q)


def via(x, y, name, d=0.55, dr=0.3):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(P(x, y)); v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetWidth(pcbnew.F_Cu, FromMM(d)); v.SetDrill(FromMM(dr)); v.SetNet(net(name)); v.SetLocked(True); b.Add(v)


def pad(ref, num):
    p = [q for q in b.FindFootprintByReference(ref).Pads() if q.GetNumber() == num][0].GetPosition()
    return round(ToMM(p.x) - 100, 3), round(ToMM(p.y) - 100, 3)


def ref_of(value, k=0):
    return sorted((f.GetReference() for f in b.GetFootprints() if f.GetValue() == value), key=lambda r: int(r[1:]))[k]


for t in [t for t in b.GetTracks() if t.IsLocked()]: b.Remove(t)      # so it can be run again

# ---------------------------------------------------------------- TMDS
U, J = ref_of("ADV7513BSWZ"), ref_of("HDMI_A")
E21, E0C = ref_of("TPD4E05U06DQA", 0), ref_of("TPD4E05U06DQA", 1)
W, NECK, XN0, XN1, XJ = 0.15, 0.075, 48.6, 59.4, 62.3
for name, up, un, e, ep, en, jp, jn in [("D2", "27", "26", E21, "1", "2", "1", "3"), ("D1", "24", "23", E21, "4", "5", "4", "6"),
                                        ("D0", "21", "20", E0C, "1", "2", "7", "9"), ("CK", "18", "17", E0C, "4", "5", "10", "12")]:
    for pol, upin, epin, jpin, s in (("P", up, ep, jp, 1), ("N", un, en, jn, -1)):
        (xu, y), (xe, ye), (xj, yj) = pad(U, upin), pad(e, epin), pad(J, jpin)
        assert abs(y - ye) < 0.01, (name, pol, y, ye)
        yc, dj = y + s * NECK, abs(yj - y)
        track([(xu, y), (XN0, y), (XN0 + NECK, yc), (XN1, yc), (XN1 + NECK, y), (XJ, y), (XJ + dj, yj), (xj, yj)],
              f"/HDMI/TMDS_{name}_{pol}", W)
XV, XG = 49.3, 58.9
for pin, name in (("25", "/HDMI/ADV_AVDD"), ("22", "/HDMI/ADV_PD"), ("19", "/HDMI/ADV_AVDD")):
    x, y = pad(U, pin)
    track([(x, y), (XV, y)], name, 0.15); via(XV, y, name, 0.45, 0.3)
for e in (E21, E0C):
    (xl, y), (xr, _) = pad(e, "3"), pad(e, "8")
    track([(XG, y), (xl, y), (xr, y)], "GND", 0.2); via(XG, y, "GND")

# ---------------------------------------------------------------- USB
JU = ref_of("USB_A_x2")
phys = [ref_of("USB3320C-EZK", k) for k in (0, 1)]
esds = sorted((f.GetReference() for f in b.GetFootprints() if f.GetValue() == "USBLC6-2SC6" and f.GetSheetname() == "USB"),
              key=lambda r: int(r[1:]))
W = 0.2
for i, (u, e) in enumerate(zip(phys, esds)):
    (xp, ydp), (_, ydm) = pad(u, "18"), pad(u, "19")
    yc = (ydp + ydm) / 2
    dm, dp = f"/USB/USB{i}_DM", f"/USB/USB{i}_DP"
    for nm, y0, s, a, z in ((dm, ydm, -1, "1", "6"), (dp, ydp, 1, "3", "4")):
        (xa, ye), (xz, _) = pad(e, a), pad(e, z)
        assert abs(ye - (yc + s * 0.95)) < 0.01
        track([(xp, y0), (46.1, y0), (46.15, yc + s * 0.2), (50.4, yc + s * 0.2), (51.15, ye), (xz, ye)], nm, W)
    # ESD GND and VBUS pins lie between the two lines
    x, y = pad(e, "2"); track([(x, y), (51.75, y)], "GND", 0.3); via(51.75, y, "GND")
    x, y = pad(e, "5"); track([(x, y), (56.25, y)], f"VBUS{i}" if b.FindNet(f"VBUS{i}") else f"/USB/VBUS{i}", 0.3)
    via(56.25, y, f"VBUS{i}" if b.FindNet(f"VBUS{i}") else f"/USB/VBUS{i}")
    xz, ym, yp = pad(e, "6")[0], pad(e, "6")[1], pad(e, "4")[1]
    if i == 0:        # sockets' first row: DM passes above the DP pad and comes back to its own
        (xd, yd), (xm, yy) = pad(JU, "3"), pad(JU, "2")
        track([(xz, ym), (57.2, ym), (57.9, ym + 0.7), (57.9, 15.85), (58.5, 16.45), (61.65, 16.45), (62.15, 16.95),
               (62.15, yy - 0.5), (61.65, yy), (xm, yy)], dm, W)
        track([(xz, yp), (57.0, yp), (57.5, yp + 0.5), (57.5, yd - 0.5), (58.0, yd), (xd, yd)], dp, W)
    else:             # second row: between the pads of the first, then DP round the DM pad
        (xd, yd), (xm, yy) = pad(JU, "7"), pad(JU, "6")
        y1, y2 = 20.755, 21.145
        track([(xz, ym), (56.8, ym), (56.8 + y1 - ym, y1), (xm - (y1 - yy), y1), (xm, yy)], dm, 0.18)
        track([(xz, yp), (56.8, yp), (56.8 + yp - y2, y2), (64.4, y2), (64.75, y2 - 0.35), (64.75, yd + 0.5),
               (64.25, yd), (xd, yd)], dp, 0.18)
# ---------------------------------------------------------------- bypass capacitors and reference resistors
def mate(pin_ref, num, value, net_name):
    """the small part with this value and net nearest to a pin"""
    at = pad(pin_ref, num)
    c = [f.GetReference() for f in b.GetFootprints() if f.GetValue() == value
         and net_name in [q.GetNetname() for q in f.Pads()] and "0402" in f.GetFPIDAsString()]
    return min(c, key=lambda r: math.dist(at, pad(r, "1")))


def local(pin, value, name, pts, gvia, w=0.25, ref=None, share=None):
    """pin -> pts -> pad 1 of its part; GND via at pad 2 + gvia, or (share) a GND track to another part's via"""
    ref = ref or U
    m = mate(ref, pin, value, name)
    track([pad(ref, pin)] + pts + [pad(m, "1")], name, w)
    x, y = pad(m, "2")
    if share:
        track([(x, y), share], "GND", 0.3)
        return
    track([(x, y), (x + gvia[0], y + gvia[1])], "GND", 0.3); via(x + gvia[0], y + gvia[1], "GND")


DV, AV, PV, A3 = "/HDMI/ADV_DVDD", "/HDMI/ADV_AVDD", "/HDMI/ADV_PVDD", "/HDMI/ADV_3V3"
DOWN, RIGHT = (0, 0.72), (0.72, 0)
local("1", "100nF", DV, [(38.25, 40.3), (37.9, 40.65)], DOWN)
local("11", "100nF", DV, [(43.25, 40.3), (42.95, 40.6)], DOWN)
local("12", "100nF", PV, [(43.75, 40.3), (43.9, 40.45)], DOWN)
track([pad(U, "13"), (44.25, 40.2), (43.9, 40.55)], PV, 0.25)
local("14", "887R 1%", "/HDMI/ADV_REXT", [(44.75, 40.3), (44.85, 40.4)], DOWN, 0.15)
local("15", "100nF", AV, [(45.25, 40.25), (45.75, 40.75)], DOWN)
local("31", "100nF", DV, [(48.6, 30.25), (48.75, 30.1)], RIGHT)
local("29", "100nF", A3, [(48.6, 31.25), (48.8, 31.05)], RIGHT)
local("51", "100nF", DV, [], (-0.72, 0), 0.15)
H = [f.GetReference() for f in b.GetFootprints() if f.GetValue() == "1k"][0]
track([pad(U, "16"), (45.75, 39.95), (46.0, 40.2), (46.575, 40.2), pad(H, "2")], "/HDMI/HPD_5V_R", 0.15)
track([pad(U, "28"), (46.2, 31.75)], "HDMI_INT_N", 0.15)   # the autorouter carries on from here
# AVDD 19 and 25 sit between the TMDS pairs: under them on B.Cu (In1 GND plane between) to capacitors beside the lanes
for at, (xv, yv), (pin_y) in (("N", (52.52, 31.72), 33.25), ("S", (49.1, 38.9), 36.25)):
    m = min((f.GetReference() for f in b.GetFootprints() if f.GetValue() == "100nF" and AV in [q.GetNetname() for q in f.Pads()]),
            key=lambda r: math.dist((xv, yv), pad(r, "1")))
    track([(xv, yv), pad(m, "1")], AV, 0.3); via(xv, yv, AV, 0.45, 0.3)
    track([(XV, pin_y), (xv, yv)], AV, 0.4, pcbnew.B_Cu)
    x, y = pad(m, "2"); track([(x, y), (x + 0.72, y)], "GND", 0.3); via(x + 0.72, y, "GND")
track([(XV, 36.25), (50.1, 35.45), (50.1, 34.05), (XV, 33.25)], AV, 0.4, pcbnew.B_Cu)
for i, u in enumerate(phys):
    yc = (pad(u, "18")[1] + pad(u, "19")[1]) / 2 - 1.0
    for pin, xc in (("28", 43.35), ("30", 42.2), ("32", 41.0)):
        local(pin, "100nF", "VADJ", [(pad(u, pin)[0], yc - 3.1), (xc, yc - 3.1 - abs(xc - pad(u, pin)[0]))], (0, -0.72), ref=u)
    # the first PHY's pin-11 capacitor faces the second PHY's pin-30 capacitor: their GND vias would be
    # 0.13 mm apart (hole to hole), so it shares that one
    share = None
    if i == 0 and len(phys) > 1:
        sx, sy = pad(mate(phys[1], "30", "100nF", "VADJ"), "2")
        share = (sx, sy - 0.72)
    local("11", "100nF", "VADJ", [(42.25, yc + 3.1), (42.35, yc + 3.2)], DOWN, ref=u, share=share)
    local("20", "100nF", "+3V3", [(46.0, yc + 0.25), (46.35, yc - 0.1)], RIGHT, ref=u)
    track([pad(u, "21"), (46.2, yc - 0.25), (46.35, yc - 0.1)], "+3V3", 0.25)
    local("24", "8.06k 1%", f"/USB/USB{i}_RBIAS", [], (0.1, -0.75), 0.15, ref=u)
    r33 = [f.GetReference() for f in b.GetFootprints() if f.GetValue() == "33R"
           and f"/USB/USB{i}_CLK_IC" in [q.GetNetname() for q in f.Pads()]][0]
    x, y = pad(r33, "1")
    xp, yp = pad(u, "1")
    track([(xp, yp), (40.0, yp), (40.0 - (yp - y), y), (x, y)], f"/USB/USB{i}_CLK_IC", 0.15)
# ---------------------------------------------------------------- 12 V -> 5 V converter (TPS62130)
V5, V12, SW, FB, SS, EN = "/Power/+5V_BUCK", "+12V", "/Power/BUCK_SW", "/Power/BUCK_FB", "/Power/BUCK_SS", "PG_C2M"
for y in (53.25, 53.75, 54.25): track([(43.54, y), (41.39, y)], SW, 0.25)
track([(42.7, 53.75), (41.39, 53.75)], SW, 0.8)
track([(37.61, 53.75), (35.27, 53.75)], V5, 1.2)
track([(35.27, 52.5), (35.27, 55.1), (35.27, 60.2), (36.3, 60.2)], V5, 0.8)
track([(45.25, 52.54), (45.25, 51.4), (44.9, 51.05), (35.8, 51.05), (35.27, 51.58), (35.27, 52.5)], V5, 0.25)   # VOS sense
track([(41.38, 57.6), (35.27, 57.6)], V5, 0.25)
for y in (53.25, 53.75, 54.25): track([(46.46, y), (48.15, y)], V12, 0.25)
track([(48.15, 55.0), (48.15, 51.3)], V12, 0.8)
track([(48.15, 51.3), (48.27, 51.18), (48.27, 49.1), (48.15, 48.9)], V12, 0.6)   # clears R3's 3.3 V pad
track([(48.35, 50.5), (49.02, 50.5)], V12, 0.5)
via(48.15, 48.9, V12, 0.8, 0.4)
track([(44.25, 55.46), (44.25, 57.6)], FB, 0.15); track([(43.02, 57.6), (44.48, 57.6)], FB, 0.15)
track([(46.46, 54.75), (47.0, 54.75), (47.0, 55.62), (48.3, 56.92)], SS, 0.15)
track([(45.75, 52.54), (45.75, 50.2)], EN, 0.15)
track([(44.75, 52.54), (44.75, 53.4)], "GND", 0.25); track([(44.25, 52.4), (44.75, 52.4)], "GND", 0.25)
for x in (44.75, 45.25): track([(x, 55.46), (x, 54.6)], "GND", 0.25)
track([(45.25, 55.6), (45.75, 55.6)], "GND", 0.25)
for pts in [((32.33, 52.5), (31.2, 52.5)), ((32.33, 55.1), (31.2, 55.1)), ((32.33, 52.5), (32.33, 53.8)),
            ((50.05, 52.8), (51.2, 52.8)), ((50.05, 55.0), (51.2, 55.0)), ((50.05, 52.8), (50.05, 53.9))]:
    track(pts, "GND", 0.5); via(*pts[1], "GND")
track([(37.6, 60.2), (37.6, 61.6), (40.83, 61.6)], "+5V", 0.8)

pcbnew.SaveBoard(PCB, b)
for k, v in LEN.items():
    if "TMDS" in k or "USB" in k and "_D" in k: print(f"{k}: {v:.2f} mm")
