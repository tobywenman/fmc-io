#!/usr/bin/env python3
"""Build fmc_io.kicad_pcb: outline, stack-up, rules, placement, nets (from the KiCad netlist).

Board frame (mm): origin = rear corner on the notched long edge; +X towards the front panel
(76.5 mm deep), +Y across the 69 mm width.  Geometry from VITA 57.1 single-width LPC
(cross-checked against the fit-tested michael-betz/fmc_lpc_template and FMCHUB drawings).
"""
import json, math, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
from pcbnew import VECTOR2I, FromMM, ToMM
from sexp import parse, find, find1
import design
import gen_sch

HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.abspath(os.path.join(HERE, ".."))
OX, OY = 100.0, 100.0
FPLIB = "/usr/share/kicad/footprints"


def V(x, y):
    return VECTOR2I(FromMM(OX + x), FromMM(OY + y))


# ------------------------------------------------------------------ outline
OUTLINE = [  # (x, y) polygon with concave corners filleted r=1 below
    (0, 0), (54.2, 0), (54.2, 2.6), (65.0, 2.6), (65.0, 4.7), (76.5, 4.7), (76.5, 65.7), (49.4, 65.7),
    (49.4, 69.0), (0, 69.0)]
CONCAVE = {(54.2, 2.6), (65.0, 4.7), (49.4, 65.7)}


def point_in_poly(x, y, poly=OUTLINE):
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xi: inside = not inside
    return inside


def add_outline(board):
    pts = OUTLINE
    n = len(pts)
    segs = []
    r = 1.0
    # build list of (start, end) with fillets at concave corners
    trimmed = []
    for i, p in enumerate(pts):
        prev, nxt = pts[i - 1], pts[(i + 1) % n]
        if p in CONCAVE:
            def toward(a, b, d):
                dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy)
                return (a[0] + dx / L * d, a[1] + dy / L * d)
            a = toward(p, prev, r); b = toward(p, nxt, r)
            trimmed.append((p, a, b))
        else:
            trimmed.append((p, p, p))
    for i in range(n):
        _, _, start = trimmed[i]
        _, end, _ = trimmed[(i + 1) % n]
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(V(*start)); s.SetEnd(V(*end)); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(FromMM(0.1))
        board.Add(s)
    for p, a, b in trimmed:
        if a == b: continue
        # arc centre: concave corner -> centre is offset diagonally outward of the board
        cx = a[0] + b[0] - p[0]; cy = a[1] + b[1] - p[1]
        mx = cx + (p[0] - cx) / math.hypot(p[0] - cx, p[1] - cy) * r
        my = cy + (p[1] - cy) / math.hypot(p[0] - cx, p[1] - cy) * r
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_ARC)
        s.SetArcGeometry(V(*a), V(mx, my), V(*b)); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(FromMM(0.1))
        board.Add(s)


# ------------------------------------------------------------------ helpers
def load_fp(fpid):
    lib, name = fpid.split(":")
    fp = pcbnew.FootprintLoad(f"{FPLIB}/{lib}.pretty", name)
    if fp is None:
        raise SystemExit(f"footprint not found: {fpid}")
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def bbox(fp, layers=("F.Courtyard", "B.Courtyard")):
    xs, ys = [], []
    for g in fp.GraphicalItems():
        if g.GetLayerName() in layers:
            b = g.GetBoundingBox()
            xs += [b.GetLeft(), b.GetRight()]; ys += [b.GetTop(), b.GetBottom()]
    if not xs:
        b = fp.GetBoundingBox(False)
        xs = [b.GetLeft(), b.GetRight()]; ys = [b.GetTop(), b.GetBottom()]
    return (ToMM(min(xs)) - OX, ToMM(min(ys)) - OY, ToMM(max(xs)) - OX, ToMM(max(ys)) - OY)


def is_tht(fp):
    return any(p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) for p in fp.Pads())


def overlap(a, b, m=0.0):
    return not (a[2] + m <= b[0] or b[2] + m <= a[0] or a[3] + m <= b[1] or b[3] + m <= a[1])


# ------------------------------------------------------------------ main
def main():
    parts = design.build()
    # make sure schematic (and its UUIDs) are current, then take nets from KiCad's own netlist
    gen_sch.main()
    netfile = os.path.join(HERE, "fmc_io.net")
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", netfile,
                    os.path.join(PRJ, "fmc_io.kicad_sch")], check=True, capture_output=True)
    nl = parse(open(netfile).read())[0]
    padnet = {}
    for n in find(find1(nl, "nets"), "net"):
        name = find1(n, "name")[1]
        for node in find(n, "node"):
            padnet[(find1(node, "ref")[1], find1(node, "pin")[1])] = name

    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)
    ds = board.GetDesignSettings()
    ds.m_TrackMinWidth = FromMM(0.1)
    ds.m_MinClearance = FromMM(0.1)
    ds.m_ViasMinSize = FromMM(0.45)
    ds.m_MinThroughDrill = FromMM(0.2)
    ds.m_HoleToHoleMin = FromMM(0.25)
    ds.m_CopperEdgeClearance = FromMM(0.3)
    add_outline(board)

    nets = {}
    def net(name):
        if name not in nets:
            ni = pcbnew.NETINFO_ITEM(board, name); board.Add(ni); nets[name] = ni
        return nets[name]

    # ---------------------------------------------- create footprints
    by_ref = {}
    seen = set()
    for p in parts:
        if p.ref.startswith("#") or p.ref in seen: continue
        seen.add(p.ref)
        fp = load_fp(p.fp)
        fp.SetReference(p.ref); fp.SetValue(p.value)
        sheet_uuid = gen_sch.U("sheet", p.sheet)
        fp.SetPath(pcbnew.KIID_PATH(f"/{sheet_uuid}/{gen_sch.U('sym', p.ref, 1)}"))
        fp.SetSheetname(gen_sch.SHORT[p.sheet]); fp.SetSheetfile(f"{p.sheet}.kicad_sch")
        if p.dnp: fp.SetDNP(True)
        ds_url = gen_sch.prop(gen_sch.get_libsym(p.sym), "Datasheet") or ""
        if ds_url and ds_url != "~": fp.SetField("Datasheet", ds_url)
        for k, v in p.fields.items():
            fp.SetField(k, v)
        for pad in fp.Pads():
            nn = padnet.get((p.ref, pad.GetNumber()))
            if nn: pad.SetNet(net(nn))
        board.Add(fp)
        by_ref[p.ref] = (fp, p)

    def find_ref(sym, k=0):
        refs = [r for r, (f, p) in by_ref.items() if p.sym == sym]
        return refs[k]

    placed = []          # (bbox, side, tht)

    def put(ref, x, y, rot=0, bottom=False):
        fp = by_ref[ref][0]
        fp.SetPosition(V(x, y)); fp.SetOrientationDegrees(rot)
        if bottom:
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        b = bbox(fp)
        if ref[0] in "U" and not bottom:   # keep a fan-out ring free around fixed ICs
            b = (b[0] - 1.0, b[1] - 1.0, b[2] + 1.0, b[3] + 1.0)
        placed.append((b, "B" if bottom else "F", is_tht(fp), ref))
        return fp

    def put_front(ref, opening, yc, overhang=0.0):
        """opening: local direction of the connector mouth ('+x','+y','-y'); place it flush with X=76.5"""
        rot = {"+x": 0, "+y": 90, "-y": 270}[opening]
        fp = by_ref[ref][0]
        fp.SetPosition(V(0, 0)); fp.SetOrientationDegrees(rot)
        b = bbox(fp, ("F.Fab",))
        x = 76.5 + overhang - b[2]
        y = yc - (b[1] + b[3]) / 2
        return put(ref, x, y, rot)

    # ---- mechanical
    put("J1", 8.90, 34.45, 180, bottom=True)
    holes = [r for r in by_ref if r.startswith("H")]
    for r, (x, y) in zip(holes, [(10.9, 3.26), (10.9, 65.64), (65.5, 6.9), (65.5, 63.45)]):
        for pad in by_ref[r][0].Pads():
            pad.SetSize(pcbnew.F_Cu, VECTOR2I(FromMM(3.6), FromMM(3.6)))
            pad.SetSize(pcbnew.B_Cu, VECTOR2I(FromMM(3.6), FromMM(3.6)))
        put(r, x, y)
    # ---- front panel (61 mm edge, Y 4.7 .. 65.7)
    J_AUD = find_ref("Connector_Audio:AudioJack3")
    J_HDMI = find_ref("Connector:HDMI_A")
    J_USB = find_ref("Connector:USB_A_Stacked")
    put_front(J_AUD, "-y", 16.0)
    put_front(J_HDMI, "+x", 31.6)
    put_front(J_USB, "+y", 51.2)
    # ---- main ICs
    U_TFP = find_ref("Video:TFP410PAP")
    U_DAC = find_ref("Audio:PCM5102A")
    U_AMP = find_ref("Amplifier_Audio:TPA6132A2RTE")
    U_MAX0 = find_ref("fmc_io:MAX3421E", 0)
    U_MAX1 = find_ref("fmc_io:MAX3421E", 1)
    U_BUCK = find_ref("Regulator_Switching:TPS62130")
    U_EE = find_ref("Memory_EEPROM:M24C02-WMN")
    L_BUCK = find_ref("Device:L")
    J_SPARE = find_ref("Connector_Generic:Conn_02x13_Odd_Even")
    J_EXT = find_ref("Connector_Generic:Conn_01x02")
    put(U_TFP, 42.0, 31.0, 90)
    put(U_DAC, 36.0, 13.0, 0)
    put(U_AMP, 49.0, 13.0, 0)
    put(U_MAX0, 33.0, 52.0, 90)
    put(U_MAX1, 45.0, 52.0, 90)
    put(U_BUCK, 22.0, 9.0, 0)
    put(L_BUCK, 22.0, 15.5, 0)
    put(U_EE, 23.0, 25.0, 0)
    put(J_SPARE, 19.0, 64.6, 90)       # 2x13 along X near the Y=69 edge
    put(J_EXT, 27.0, 2.6, 90)

    # ---------------------------------------------- greedy placement of everything else
    def fp_centre(ref):
        b = bbox(by_ref[ref][0]); return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)

    seq = [p for p in parts if not p.ref.startswith("#")]
    uniq = []
    for p in seq:
        if p.ref not in [q.ref for q in uniq]: uniq.append(p)
    seq = uniq
    placed_refs = lambda: {x[3] for x in placed}

    def owner_of(p):
        sig = {n for n in p.nets.values() if n and n not in design.POWER_NETS}
        best, score = None, 0
        for q in seq:
            if q.ref == p.ref or q.ref[0] not in "UXJ" or q.ref == "J1" or q.ref not in placed_refs(): continue
            sc = len(sig & {n for n in q.nets.values() if n})
            if sc > score: best, score = q.ref, sc
        if best: return best
        # decoupling: nearest preceding IC on the same sheet in design order
        prev = None
        for q in seq:
            if q.ref == p.ref: break
            if q.sheet == p.sheet and q.ref[0] in "UX" and q.ref in placed_refs(): prev = q.ref
        return prev or U_TFP

    anchors = {find_ref("Interface:PCA9306D"): J_HDMI, find_ref("Oscillator:ASE-xxxMHz"): U_MAX0,
               find_ref("Jumper:SolderJumper_3_Bridged12"): U_BUCK, find_ref("Device:LED"): U_BUCK}
    for r, (f, p) in by_ref.items():
        if p.sym == "Power_Protection:TPD4E05U06DQA": anchors[r] = J_HDMI

    def place_near(ref, anchor):
        fp = by_ref[ref][0]
        ax, ay = fp_centre(anchor)
        for ring in range(0, 160):
            rad = 1.5 + ring * 0.4
            nstep = max(8, int(2 * math.pi * rad / 0.6))
            for k in range(nstep):
                ang = 2 * math.pi * k / nstep
                x, y = round((ax + rad * math.cos(ang)) * 4) / 4, round((ay + rad * math.sin(ang)) * 4) / 4
                for rot in (0, 90):
                    fp.SetPosition(V(x, y)); fp.SetOrientationDegrees(rot)
                    b = bbox(fp)
                    if not all(point_in_poly(cx, cy) for cx, cy in
                               [(b[0] - 0.6, b[1] - 0.6), (b[2] + 0.6, b[1] - 0.6), (b[0] - 0.6, b[3] + 0.6),
                                (b[2] + 0.6, b[3] + 0.6)]):
                        continue
                    if any(overlap(b, pb, 0.3) for pb, side, tht, _ in placed if side == "F" or tht):
                        continue
                    placed.append((b, "F", is_tht(fp), ref))
                    return
        raise SystemExit(f"could not place {ref}")

    # pass 1: remaining ICs / misc parts, pass 2: passives
    for p in seq:
        if p.ref in placed_refs() or p.ref[0] in "RCL" or p.ref.startswith("FB"): continue
        place_near(p.ref, anchors.get(p.ref) or owner_of(p))
    for p in seq:
        if p.ref in placed_refs(): continue
        place_near(p.ref, owner_of(p))

    # ---------------------------------------------- planes
    def zone(netname, layer, prio=0):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer); z.SetNet(net(netname)); z.SetAssignedPriority(prio)
        poly = z.Outline(); poly.NewOutline()
        for x, y in OUTLINE: poly.Append(FromMM(OX + x), FromMM(OY + y))
        z.SetLocalClearance(FromMM(0.2)); z.SetMinThickness(FromMM(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(FromMM(0.25)); z.SetThermalReliefSpokeWidth(FromMM(0.3))
        board.Add(z); return z
    zone("GND", pcbnew.In1_Cu)

    # verify connector registration against the fit-tested template
    j1 = by_ref["J1"][0]
    ref_pts = {"C01": (5.73, 59.22), "H01": (12.07, 59.22), "C40": (5.73, 9.68), "H40": (12.07, 9.68)}
    for pad in j1.Pads():
        if pad.GetNumber() in ref_pts:
            q = pad.GetPosition(); got = (round(ToMM(q.x) - OX, 2), round(ToMM(q.y) - OY, 2))
            if max(abs(a - b) for a, b in zip(got, ref_pts[pad.GetNumber()])) > 0.02:
                raise SystemExit(f"J1 pad {pad.GetNumber()} at {got}, expected {ref_pts[pad.GetNumber()]}")
    npth = sorted((round(ToMM(p.GetPosition().x) - OX, 2), round(ToMM(p.GetPosition().y) - OY, 2))
                  for p in j1.Pads() if p.GetNumber() == "")
    assert all(max(abs(a - b) for a, b in zip(g, w)) <= 0.02 for g, w in zip(npth, [(8.9, 61.64), (11.95, 7.26)])), npth
    print("J1 registration OK:", npth)

    write_project()
    out = os.path.join(PRJ, "fmc_io.kicad_pcb")
    board.Save(out)
    print("saved", out, "footprints:", len(by_ref), "nets:", len(nets))


def write_project():
    """Design rules (JLCPCB 4-layer capable) and net classes.  Impedance widths are for a
    JLC04161H-7628-like stack-up (L1/L4 over 0.21 mm prepreg) - confirm with your fab's calculator."""
    cls = lambda name, tw, clr, via, drill, dpw=0.15, dpg=0.2, prio=0: {
        "name": name, "track_width": tw, "clearance": clr, "via_diameter": via, "via_drill": drill,
        "diff_pair_width": dpw, "diff_pair_gap": dpg, "diff_pair_via_gap": 0.25, "microvia_diameter": 0.3,
        "microvia_drill": 0.1, "bus_width": 12, "wire_width": 6, "line_style": 0, "priority": prio,
        "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"}
    pro = {
        "meta": {"filename": "fmc_io.kicad_pro", "version": 3},
        "board": {"design_settings": {
            "rules": {"min_clearance": 0.1, "min_track_width": 0.1, "min_via_diameter": 0.45,
                      "min_via_annular_width": 0.1, "min_through_hole_diameter": 0.2, "min_hole_to_hole": 0.25,
                      "min_hole_clearance": 0.2, "min_copper_edge_clearance": 0.3, "min_connection": 0.1,
                      "min_microvia_diameter": 0.2, "min_microvia_drill": 0.1, "min_resolved_spokes": 1,
                      "min_silk_clearance": 0.0, "min_text_height": 0.6, "min_text_thickness": 0.08,
                      "max_error": 0.005, "solder_mask_to_copper_clearance": 0.0, "use_height_for_length_calcs": True,
                      "min_groove_width": 0.0},
            "track_widths": [0.0, 0.15, 0.2, 0.3, 0.5, 0.8],
            "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.55, "drill": 0.3},
                               {"diameter": 0.8, "drill": 0.4}],
            "diff_pair_dimensions": [{"gap": 0.0, "via_gap": 0.0, "width": 0.0},
                                     {"gap": 0.2, "via_gap": 0.25, "width": 0.15},
                                     {"gap": 0.2, "via_gap": 0.25, "width": 0.2}]}},
        "net_settings": {
            "classes": [cls("Default", 0.15, 0.127, 0.55, 0.3, prio=2147483647),
                        cls("Power", 0.5, 0.2, 0.8, 0.4, prio=0),
                        cls("TMDS_100R", 0.15, 0.2, 0.55, 0.3, dpw=0.15, dpg=0.2, prio=1),
                        cls("USB_90R", 0.2, 0.2, 0.55, 0.3, dpw=0.2, dpg=0.2, prio=2)],
            "meta": {"version": 4},
            "net_colors": None, "netclass_assignments": None,
            "netclass_patterns": [{"netclass": "Power", "pattern": p} for p in
                                  ["+12V", "+5V", "/Power/+5V_BUCK", "/Power/+5V_EXT", "/Power/BUCK_SW", "VBUS*",
                                   "/USB/VBUS*", "HDMI_5V", "/HDMI/HDMI_5V", "+3V3",
                                   "GND"]] +
                                 [{"netclass": "TMDS_100R", "pattern": "*TMDS_*"},
                                  {"netclass": "USB_90R", "pattern": "*USB?_D[MP]"}]},
        "sheets": [[gen_sch.ROOT_UUID, "Root"]] + [[gen_sch.U("sheet", n), gen_sch.SHORT[n]] for n, _, _ in design.SHEETS],
        "boards": [], "text_variables": {},
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
    }
    json.dump(pro, open(os.path.join(PRJ, "fmc_io.kicad_pro"), "w"), indent=2)


if __name__ == "__main__":
    main()
