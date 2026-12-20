#!/usr/bin/env python3
"""Finish the connections the autorouter left open.

For each net with more than one connected cluster, a grid A* search (0.05 mm, layers
F.Cu / In2.Cu / B.Cu, vias allowed) joins the clusters with 0.25 mm tracks while keeping
`CLR` clearance to every other-net pad, track, via and hole.  GND clusters are joined by
a short stub to a new via into the solid In1.Cu GND plane.  Afterwards every GND pour
island on F/In2/B gets a stitching via if it has none.
"""
import heapq, json, math, os, sys
import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_pcb import OUTLINE, OX, OY

PCB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fmc_io.kicad_pcb")
G = 0.05                       # grid, mm
TW = 0.25                      # new track width
VIA_D, VIA_DR = 0.55, 0.3
CLR = 0.2                      # clearance used for every check (Power class value)
EDGE = 0.4
LAYERS = [pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
VIA_COST = 1.0 / G             # a via costs the same as 1 mm of track
# FINISH_KEEPOUT="x0,y0,x1,y1;...": boxes (mm) kept free of new F.Cu tracks and vias, e.g. the TMDS lanes
KEEPOUT = [tuple(map(float, k.split(","))) for k in os.environ.get("FINISH_KEEPOUT", "").split(";") if k]


def mm(v): return ToMM(v) - 0.0


def all_pads(board):
    return [p for fp in board.GetFootprints() for p in fp.Pads()]


def dist_seg(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def inside_board(x, y, margin):
    poly = [(OX + a, OY + b) for a, b in OUTLINE]
    ins = False
    for i in range(len(poly)):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            ins = not ins
    if not ins: return False
    return all(dist_seg(x, y, *poly[i], *poly[(i + 1) % len(poly)]) >= margin for i in range(len(poly)))


class Arr:
    """minimal 2-D / 3-D boolean array (bytearray backed) with tuple indexing"""
    def __init__(self, shape):
        self.shape = shape
        n = 1
        for k in shape: n *= k
        self.d = bytearray(n)

    def _i(self, k):
        if len(self.shape) == 2:
            return k[0] * self.shape[1] + k[1]
        return (k[0] * self.shape[1] + k[1]) * self.shape[2] + k[2]

    def __getitem__(self, k):
        if len(self.shape) == 3 and isinstance(k, int):
            return _View(self, k)
        return self.d[self._i(k)] != 0

    def __setitem__(self, k, v):
        if isinstance(k[0], slice):          # [:, iy, ix]
            for l in range(self.shape[0]): self.d[self._i((l, k[1], k[2]))] = 1 if v else 0
        else:
            self.d[self._i(k)] = 1 if v else 0


class _View:
    def __init__(self, a, l): self.a, self.l = a, l
    def __getitem__(self, k): return self.a[(self.l,) + k]
    def __setitem__(self, k, v): self.a[(self.l,) + k] = v


class Grid:
    def __init__(self, board, net, box):
        self.b, self.net = board, net
        mine = [p for p in all_pads(board) if p.GetNetCode() == net.GetNetCode()]
        self.own_clr = max(0.127, ToMM(mine[0].GetOwnClearance(pcbnew.F_Cu))) if mine else CLR
        x0, y0, x1, y1 = box
        self.x0, self.y0 = x0, y0
        self.nx, self.ny = int((x1 - x0) / G) + 1, int((y1 - y0) / G) + 1
        self.blockT = Arr((3, self.ny, self.nx))
        self.blockV = Arr((self.ny, self.nx))
        for iy in range(self.ny):
            for ix in range(self.nx):
                x, y = self.xy(ix, iy)
                if not inside_board(x, y, EDGE + TW / 2):
                    self.blockT[:, iy, ix] = True
                if not inside_board(x, y, EDGE + VIA_D / 2):
                    self.blockV[iy, ix] = True
                for kx0, ky0, kx1, ky1 in KEEPOUT:      # no F.Cu tracks and no vias in here
                    if kx0 - TW / 2 - CLR <= x <= kx1 + TW / 2 + CLR and ky0 - TW / 2 - CLR <= y <= ky1 + TW / 2 + CLR:
                        self.blockT[0, iy, ix] = True
                    if kx0 - VIA_D / 2 - CLR <= x <= kx1 + VIA_D / 2 + CLR and ky0 - VIA_D / 2 - CLR <= y <= ky1 + VIA_D / 2 + CLR:
                        self.blockV[iy, ix] = True
        items = list(all_pads(board)) + list(board.GetTracks())
        for it in items:
            if it.GetNetCode() == net.GetNetCode() and it.GetNetCode() != 0:
                continue
            bb = it.GetBoundingBox()
            if ToMM(bb.GetRight()) < x0 - 2 or ToMM(bb.GetLeft()) > x1 + 2 or \
               ToMM(bb.GetBottom()) < y0 - 2 or ToMM(bb.GetTop()) > y1 + 2:
                continue
            for li, L in enumerate(LAYERS):
                if it.IsOnLayer(L):
                    c = max(self.own_clr, ToMM(it.GetOwnClearance(L)))
                    self._stamp(it.GetEffectiveShape(L), c + TW / 2, self.blockT[li])
                    self._stamp(it.GetEffectiveShape(L), c + VIA_D / 2, self.blockV)
            hole = None
            if it.GetClass() == "PCB_VIA" or (it.GetClass() == "PAD" and it.GetDrillSize().x > 0):
                hole = it.GetEffectiveHoleShape()
            if hole is not None:
                for li in range(3):
                    self._stamp(hole, CLR + TW / 2, self.blockT[li])
                self._stamp(hole, 0.25 + VIA_DR / 2 + 0.1, self.blockV)

    def xy(self, ix, iy):
        return self.x0 + ix * G, self.y0 + iy * G

    def cell(self, x, y):
        return int(round((x - self.x0) / G)), int(round((y - self.y0) / G))

    def _stamp(self, shape, r, arr):
        bb = shape.BBox()
        ax0, ay0 = self.cell(ToMM(bb.GetLeft()) - r, ToMM(bb.GetTop()) - r)
        ax1, ay1 = self.cell(ToMM(bb.GetRight()) + r, ToMM(bb.GetBottom()) + r)
        ax0, ay0 = max(ax0, 0), max(ay0, 0)
        ax1, ay1 = min(ax1, self.nx - 1), min(ay1, self.ny - 1)
        R = FromMM(r)
        for iy in range(ay0, ay1 + 1):
            for ix in range(ax0, ax1 + 1):
                if arr[iy, ix]: continue
                x, y = self.xy(ix, iy)
                if shape.Collide(VECTOR2I(FromMM(x), FromMM(y)), R):
                    arr[iy, ix] = True

    def copper_cells(self, items):
        """cells lying on the copper of `items` (per layer), not blocked"""
        out = set()
        for it in items:
            if it.GetClass() == "ZONE": continue
            for li, L in enumerate(LAYERS):
                if not it.IsOnLayer(L): continue
                sh = it.GetEffectiveShape(L)
                bb = sh.BBox()
                ax0, ay0 = self.cell(ToMM(bb.GetLeft()), ToMM(bb.GetTop()))
                ax1, ay1 = self.cell(ToMM(bb.GetRight()), ToMM(bb.GetBottom()))
                for iy in range(max(ay0, 0), min(ay1, self.ny - 1) + 1):
                    for ix in range(max(ax0, 0), min(ax1, self.nx - 1) + 1):
                        x, y = self.xy(ix, iy)
                        if not self.blockT[li, iy, ix] and sh.Collide(VECTOR2I(FromMM(x), FromMM(y)), 0):
                            out.add((li, iy, ix))
        return out

    def route(self, starts, goals=None, via_goal=False):
        """Dijkstra from starts to goals (set of (layer,iy,ix)); if via_goal, any via-legal cell is a goal."""
        dist = {}
        prev = {}
        pq = []
        for s in starts:
            dist[s] = 0; heapq.heappush(pq, (0, s))
        nbr = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142)]
        while pq:
            d, s = heapq.heappop(pq)
            if d > dist.get(s, 1e18): continue
            li, iy, ix = s
            if (goals and s in goals and s not in starts) or (via_goal and not self.blockV[iy, ix] and d > 0):
                path = [s]
                while path[-1] in prev: path.append(prev[path[-1]])
                return path[::-1]
            for dx, dy, c in nbr:
                jx, jy = ix + dx, iy + dy
                if 0 <= jx < self.nx and 0 <= jy < self.ny and not self.blockT[li, jy, jx]:
                    t = (li, jy, jx); nd = d + c
                    if nd < dist.get(t, 1e18):
                        dist[t] = nd; prev[t] = s; heapq.heappush(pq, (nd, t))
            if not self.blockV[iy, ix]:
                for lj in range(3):
                    if lj != li and not self.blockT[lj, iy, ix]:
                        t = (lj, iy, ix); nd = d + VIA_COST
                        if nd < dist.get(t, 1e18):
                            dist[t] = nd; prev[t] = s; heapq.heappush(pq, (nd, t))
        return None


def add_via(board, net, x, y):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(VECTOR2I(FromMM(x), FromMM(y)))
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetWidth(pcbnew.F_Cu, FromMM(VIA_D))
    v.SetDrill(FromMM(VIA_DR))
    v.SetNet(net)
    board.Add(v)
    return v


def commit_path(board, net, grid, path, end_via):
    added = 0
    # split into same-layer runs, put vias at layer changes
    runs, cur = [], [path[0]]
    for s in path[1:]:
        if s[0] != cur[-1][0]:
            runs.append(cur); cur = [s]
            x, y = grid.xy(s[2], s[1]); add_via(board, net, x, y); added += 1
        else:
            cur.append(s)
    runs.append(cur)
    for run in runs:
        if len(run) < 2: continue
        # collapse collinear points
        pts = [run[0]]
        for k in range(1, len(run) - 1):
            a, b, c = pts[-1], run[k], run[k + 1]
            if (b[1] - a[1]) * (c[2] - b[2]) != (c[1] - b[1]) * (b[2] - a[2]):
                pts.append(b)
        pts.append(run[-1])
        for a, b in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(board)
            ax, ay = grid.xy(a[2], a[1]); bx, by = grid.xy(b[2], b[1])
            t.SetStart(VECTOR2I(FromMM(ax), FromMM(ay))); t.SetEnd(VECTOR2I(FromMM(bx), FromMM(by)))
            t.SetLayer(LAYERS[a[0]]); t.SetWidth(FromMM(TW)); t.SetNet(net)
            board.Add(t); added += 1
    if end_via:
        e = path[-1]; x, y = grid.xy(e[2], e[1]); add_via(board, net, x, y); added += 1
    return added


def bbox_of(items, m):
    xs, ys = [], []
    for it in items:
        if it.GetClass() == "ZONE": continue
        b = it.GetBoundingBox()
        xs += [ToMM(b.GetLeft()), ToMM(b.GetRight())]; ys += [ToMM(b.GetTop()), ToMM(b.GetBottom())]
    return min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m


def clusters(board, net):
    conn = board.GetConnectivity()
    items = [p for p in all_pads(board) if p.GetNetCode() == net.GetNetCode()] + \
            [t for t in board.GetTracks() if t.GetNetCode() == net.GetNetCode()]
    seen, out = set(), []
    for it in items:
        if it.m_Uuid.AsString() in seen: continue
        grp = [it] + [x for x in conn.GetConnectedItems(it) if x.GetNetCode() == net.GetNetCode()]
        grp = [g for g in grp if g.GetClass() != "ZONE"] + [g for g in grp if g.GetClass() == "ZONE"]
        ids = {g.m_Uuid.AsString() for g in grp}
        seen |= ids
        out.append(grp)
    return out


def rip_gnd_tracks(board, grp, r):
    gnd = board.FindNet("GND")
    victims = []
    for t in board.GetTracks():
        if t.IsLocked() or t.GetClass() != "PCB_TRACK" or t.GetNetCode() != gnd.GetNetCode(): continue
        sh = t.GetEffectiveShape(t.GetLayer())
        for g in grp:
            if g.GetClass() == "ZONE": continue
            if any(g.IsOnLayer(L) and sh.Collide(g.GetEffectiveShape(L), FromMM(r)) for L in LAYERS):
                victims.append(t); break
    for t in victims: board.Remove(t)
    return len(victims)


PROTECTED = ("TMDS", "USB0_D", "USB1_D", "USB0_CLK", "USB1_CLK", "HDMI_D", "HDMI_CLK", "GND")


def rip_blockers(board, grp, own, r):
    """remove only the track/via segments of slow nets lying within r mm of grp; returns net names"""
    victims, names = [], set()
    for t in board.GetTracks():
        nm = t.GetNetname()
        if t.IsLocked() or nm == own or any(k in nm for k in PROTECTED): continue
        for g in grp:
            if g.GetClass() == "ZONE": continue
            if any(g.IsOnLayer(L) and t.IsOnLayer(L) and
                   t.GetEffectiveShape(L).Collide(g.GetEffectiveShape(L), FromMM(r)) for L in LAYERS):
                victims.append(t); names.add(nm); break
    for t in victims: board.Remove(t)
    return sorted(names)


def refill(board):
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.BuildConnectivity()


def plane_connected(grp):
    return any(g.GetClass() == "ZONE" and g.GetLayer() == pcbnew.In1_Cu for g in grp) or \
           any(g.GetClass() == "PCB_VIA" for g in grp)


THIN = {"/HDMI/ADV_AVDD": 0.15, "/HDMI/ADV_PVDD": 0.15, "/HDMI/ADV_DVDD": 0.15}   # low-current supplies at 0.5 mm pitch pins


SMALL_VIA = {"/HDMI/ADV_AVDD": (0.45, 0.2)}


def main():
    global TW, VIA_D, VIA_DR
    failed_gnd, gnd_skip = set(), set()
    board = pcbnew.LoadBoard(PCB)
    refill(board)
    print("unconnected before:", board.GetConnectivity().GetUnconnectedCount(True))
    extra = [n for n in os.environ.get("FINISH_EXTRA", "").split(",") if n]
    nets = sorted({p.GetNetname() for p in all_pads(board)} - {"", "GND"} - set(extra))
    still_open = [n for n in nets if len(clusters(board, board.FindNet(n))) > 1]
    print("open nets:", ", ".join(still_open + extra) or "none (but GND)")
    for name in still_open + extra + ["GND"]:
        net = board.FindNet(name)
        pads0 = [p for p in all_pads(board) if p.GetNetname() == name]
        is_power = bool(pads0) and ToMM(pads0[0].GetOwnClearance(pcbnew.F_Cu)) >= 0.199
        TW = THIN.get(name, 0.25 if is_power else 0.15)
        VIA_D, VIA_DR = SMALL_VIA.get(name, (0.55, 0.3))
        for attempt in range(40):
            net = board.FindNet(name)
            cl = clusters(board, net)
            if name == "GND":
                todo = [g for g in cl if not plane_connected(g)
                        and not any(x.m_Uuid.AsString() in gnd_skip for x in g if x.GetClass() == "PAD")]
                if not todo: break
                grp = todo[0]
                anchored = [g for c in cl if plane_connected(c) for g in c if g.GetClass() != "ZONE"]
                path = None
                for TW, (VIA_D, VIA_DR) in ((0.25, (0.55, 0.3)), (0.15, (0.55, 0.3)), (0.15, (0.45, 0.2))):
                    for margin in (3.0, 6.0):
                        grid = Grid(board, net, bbox_of(grp, margin))
                        x0, y0 = grid.x0, grid.y0
                        x1, y1 = grid.xy(grid.nx - 1, grid.ny - 1)
                        near = [g for g in anchored if (lambda bb: ToMM(bb.GetRight()) > x0 and ToMM(bb.GetLeft()) < x1
                                and ToMM(bb.GetBottom()) > y0 and ToMM(bb.GetTop()) < y1)(g.GetBoundingBox())]
                        path = grid.route(grid.copper_cells(grp), goals=grid.copper_cells(near), via_goal=True)
                        if path: break
                    if path: break
                if not path:
                    what = ", ".join(f"{g.GetParentFootprint().GetReference()}.{g.GetNumber()}" for g in grp if g.GetClass() == "PAD")
                    print(f"  GND {what}: NO ROUTE - left for manual finishing")
                    failed_gnd.add(tuple(sorted(g.m_Uuid.AsString() for g in grp if g.GetClass() == "PAD")))
                    gnd_skip.update(g.m_Uuid.AsString() for g in grp if g.GetClass() == "PAD")
                    continue
                end_via = path is not None and not (path[-1] in grid.copper_cells(near))
                if False: raise SystemExit(f"GND: no route for {[g.GetParentFootprint().GetReference() if g.GetClass()=='PAD' else g.GetClass() for g in grp][:3]}")
                n = commit_path(board, net, grid, path, end_via=end_via)
                what = ", ".join(f"{g.GetParentFootprint().GetReference()}.{g.GetNumber()}" for g in grp if g.GetClass() == "PAD")
                print(f"  GND {what}: {'stub + via' if end_via else 'joined to grounded copper'} ({len(path) * G:.1f} mm)")
            else:
                if len(cl) <= 1: break
                cl.sort(key=len, reverse=True)
                main_c, grp = cl[0], cl[-1]
                path = None
                for rip in (0.0, 1.0):
                    if rip:
                        stages = json.loads(os.environ.get("FINISH_STAGES", "{}"))
                        st = stages.get(name, 0)
                        plan = [("gnd", 1.2), ("slow", 0.9), ("gnd", 2.0), ("slow", 1.5), ("slow", 2.5)]
                        if st >= len(plan): raise SystemExit(f"{name}: still blocked after all rip-up stages")
                        kind, r = plan[st]
                        if kind == "gnd":
                            n_rip = rip_gnd_tracks(board, grp, r)
                            print(f"  {name}: blocked - ripped up {n_rip} GND track(s) within {r} mm (GND re-stitched later)")
                        else:
                            ripped = rip_blockers(board, grp, name, r)
                            ex = [n for n in os.environ.get("FINISH_EXTRA", "").split(",") if n]
                            os.environ["FINISH_EXTRA"] = ",".join(ex + [n for n in ripped if n not in ex])
                            print(f"  {name}: blocked - ripped up nearby segments of {', '.join(ripped) or 'nothing'} within {r} mm")
                        stages[name] = st + 1
                        os.environ["FINISH_STAGES"] = json.dumps(stages)
                        pcbnew.SaveBoard(PCB, board)
                        sys.stdout.flush()
                        os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)])
                    for margin in (2.5, 6.0, 12.0):
                        grid = Grid(board, net, bbox_of(grp + main_c, margin))
                        path = grid.route(grid.copper_cells(grp), goals=grid.copper_cells(main_c))
                        if path: break
                    if path: break
                if not path: raise SystemExit(f"{name}: no route")
                n = commit_path(board, net, grid, path, end_via=False)
                vias = sum(1 for a, b in zip(path, path[1:]) if a[0] != b[0])
                print(f"  {name}: joined {len(grp)}-item cluster, {len(path) * G:.1f} mm, {vias} via(s)")
            refill(board)
    TW, (VIA_D, VIA_DR) = 0.25, (0.55, 0.3)
    # stitch every GND pour island on F/In2/B to the plane
    gnd = board.FindNet("GND")
    for z in list(board.Zones()):
        if z.GetNetCode() != gnd.GetNetCode() or z.GetLayer() == pcbnew.In1_Cu: continue
        L = z.GetLayer()
        polys = z.GetFilledPolysList(L)
        for i in range(polys.OutlineCount()):
            ol = polys.Outline(i)
            single = pcbnew.SHAPE_POLY_SET(); single.AddOutline(ol)
            anchors = [v.GetPosition() for v in board.GetTracks() if v.GetClass() == "PCB_VIA" and v.GetNetCode() == gnd.GetNetCode()]
            anchors += [p.GetPosition() for p in all_pads(board) if p.GetNetCode() == gnd.GetNetCode() and p.GetDrillSize().x > 0]
            if any(single.Contains(a) for a in anchors): continue
            bb = ol.BBox()
            box = (ToMM(bb.GetLeft()), ToMM(bb.GetTop()), ToMM(bb.GetRight()), ToMM(bb.GetBottom()))
            if (box[2] - box[0]) * (box[3] - box[1]) < 0.5: continue
            grid = Grid(board, gnd, box)
            spot = None
            for iy in range(grid.ny):
                for ix in range(grid.nx):
                    x, y = grid.xy(ix, iy)
                    if not grid.blockV[iy, ix] and single.Contains(VECTOR2I(FromMM(x), FromMM(y))):
                        spot = (x, y); break
                if spot: break
            if spot:
                add_via(board, gnd, *spot)
                print(f"  stitched GND island on {board.GetLayerName(L)} at ({spot[0]-OX:.1f}, {spot[1]-OY:.1f})")
    refill(board)
    conn = board.GetConnectivity()
    print("unconnected after:", conn.GetUnconnectedCount(True))
    pcbnew.SaveBoard(PCB, board)




def cleanup(path=PCB):
    """drop vias that collide with another hole, and track ends left dangling by rip-up"""
    board = pcbnew.LoadBoard(path)
    holes = [(p.GetPosition(), max(p.GetDrillSize().x, p.GetDrillSize().y) / 2)
             for fp in board.GetFootprints() for p in fp.Pads() if p.GetDrillSize().x > 0]
    dead = []
    for v in board.GetTracks():
        if v.GetClass() != "PCB_VIA" or v.IsLocked(): continue
        r = v.GetDrillValue() / 2
        for (q, rq) in holes:
            if (v.GetPosition() - q).EuclideanNorm() < r + rq + FromMM(0.25):
                dead.append(v); break
    for v in dead: board.Remove(v)
    print(f"cleanup: removed {len(dead)} via(s) on top of existing holes")
    pcbnew.SaveBoard(path, board)
    removed = 0
    while True:
        board = pcbnew.LoadBoard(path)
        pads = [p for fp in board.GetFootprints() for p in fp.Pads()]
        tracks = list(board.GetTracks())
        def touched(pt, net, me, layer):
            for p in pads:
                if p.GetNetCode() == net and p.IsOnLayer(layer) and p.GetEffectiveShape(layer).Collide(pt, 1): return True
            for t in tracks:
                if t is me or t.GetNetCode() != net: continue
                if t.GetClass() == "PCB_VIA":
                    if (t.GetPosition() - pt).EuclideanNorm() <= t.GetWidth(pcbnew.F_Cu) / 2: return True
                elif t.GetLayer() == layer and (t.GetStart() == pt or t.GetEnd() == pt or
                                                t.GetEffectiveShape(layer).Collide(pt, 1)): return True
            for z in board.Zones():
                if z.GetNetCode() == net and z.IsOnLayer(layer) and z.GetFilledPolysList(layer).Contains(pt): return True
            return False
        dangling = [t for t in tracks if t.GetClass() == "PCB_TRACK" and
                    not (touched(t.GetStart(), t.GetNetCode(), t, t.GetLayer()) and touched(t.GetEnd(), t.GetNetCode(), t, t.GetLayer()))]
        if not dangling: break
        for t in dangling: board.Remove(t)
        removed += len(dangling)
        refill(board)
        pcbnew.SaveBoard(path, board)
    board = pcbnew.LoadBoard(path); refill(board); pcbnew.SaveBoard(path, board)
    print(f"cleanup: removed {removed} dangling track segment(s)")


if __name__ == "__main__":
    if "--cleanup-only" not in sys.argv:
        main()
    cleanup()
