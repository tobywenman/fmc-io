#!/usr/bin/env python3
"""Move reference designators on the silkscreen to clear positions beside their parts.

usage: tidy_refs.py IN.kicad_pcb OUT.kicad_pcb
Labels keep off pads, part bodies, silkscreen lines, the art, each other and the board edge.
Run after silk_art.py.  Needs numpy.  Text is 1.0 mm high where it fits, 0.8 mm at the smallest.
"""
import sys
import numpy as np
import pcbnew

MM = 1e6
GAP = 0.12                  # clearance around obstacles, mm
EDGE = 0.4                  # clearance to the board outline, mm
SIZES = (1.0, 0.9, 0.8)
REACH = 4.0                 # furthest a label may sit from its part, mm

def box(r, g=0.0):
    return (r.GetLeft()/MM-g, r.GetTop()/MM-g, r.GetRight()/MM+g, r.GetBottom()/MM+g)

def hits(a, b):
    """a: (n,4) boxes, b: (m,4) boxes -> (n,m) overlap matrix"""
    a = a[:, None, :]; b = b[None, :, :]
    return ((a[..., 0] < b[..., 2]) & (a[..., 2] > b[..., 0]) &
            (a[..., 1] < b[..., 3]) & (a[..., 3] > b[..., 1]))

def dist(a, b):
    """gap between boxes, (n,4) x (m,4) -> (n,m)"""
    a = a[:, None, :]; b = b[None, :, :]
    dx = np.maximum(0, np.maximum(b[..., 0]-a[..., 2], a[..., 0]-b[..., 2]))
    dy = np.maximum(0, np.maximum(b[..., 1]-a[..., 3], a[..., 1]-b[..., 3]))
    return np.hypot(dx, dy)

def body(fp, fab):
    bs = [box(p.GetBoundingBox()) for p in fp.Pads()]
    bs += [box(g.GetBoundingBox()) for g in fp.GraphicalItems()
           if g.GetLayer() == fab and g.GetClass() == "PCB_SHAPE"]
    a = np.array(bs)
    return (a[:, 0].min(), a[:, 1].min(), a[:, 2].max(), a[:, 3].max())

def shape_boxes(s, g):
    """bounding boxes of a silkscreen shape; long slanted lines are cut into short pieces"""
    if s.GetClass() == "PCB_SHAPE" and s.GetShape() == pcbnew.SHAPE_T_SEGMENT:
        a, b, w = s.GetStart(), s.GetEnd(), s.GetWidth()/2/MM+g
        n = max(1, int(np.hypot(a.x-b.x, a.y-b.y)/MM/0.5))
        t = np.linspace(0, 1, n+1)
        x, y = (a.x+(b.x-a.x)*t)/MM, (a.y+(b.y-a.y)*t)/MM
        return [(min(x[i], x[i+1])-w, min(y[i], y[i+1])-w, max(x[i], x[i+1])+w, max(y[i], y[i+1])+w)
                for i in range(n)]
    return [box(s.GetBoundingBox(), g)]

def side(b, silk, copper, mask, fab):
    fps = [f for f in b.GetFootprints()]
    todo = [f for f in fps if f.Reference().GetLayer() == silk and f.Reference().IsVisible()]
    if not todo:
        return
    obs = []
    for f in fps:
        for p in f.Pads():
            if p.IsOnLayer(mask) or p.IsOnLayer(copper) or p.GetDrillSize().x:
                obs.append(box(p.GetBoundingBox(), GAP))
        if f.GetLayer() == copper:
            obs.append(tuple(np.array(body(f, fab))+(-GAP, -GAP, GAP, GAP)))
        for g in list(f.GraphicalItems())+[f.Value()]:
            if g.GetLayer() == silk and (g.GetClass() == "PCB_SHAPE" or g.IsVisible()):
                obs += shape_boxes(g, GAP)
    for d in b.GetDrawings():
        if d.GetLayer() == silk:
            obs += shape_boxes(d, GAP)
        if d.GetLayer() == pcbnew.Edge_Cuts:
            obs += shape_boxes(d, EDGE)
    obs = np.array(obs)
    outline = pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(outline, False)
    bodies = {f.GetReference(): body(f, fab) for f in fps if f.GetLayer() == copper}
    names = list(bodies); allb = np.array([bodies[n] for n in names])

    cand, meta = [], []
    for f in todo:
        t, bd = f.Reference(), bodies[f.GetReference()]
        cx, cy = (bd[0]+bd[2])/2, (bd[1]+bd[3])/2
        boxes, info, cost = [], [], []
        m = REACH+6             # only what is near this part matters
        zone = np.array([[bd[0]-m, bd[1]-m, bd[2]+m, bd[3]+m]])
        nobs = obs[hits(zone, obs)[0]]
        other = allb[hits(zone, allb)[0] & (np.array(names) != f.GetReference())]
        for size in SIZES:
            for ang in (0, 90):
                t.SetTextSize(pcbnew.VECTOR2I(int(size*MM), int(size*MM)))
                t.SetTextThickness(int(0.15*MM)); t.SetKeepUpright(True)
                t.SetTextAngle(pcbnew.EDA_ANGLE(ang, pcbnew.DEGREES_T))
                r = box(t.GetEffectiveTextShape().BBox()); p = t.GetPosition()
                off = (r[0]-p.x/MM, r[1]-p.y/MM); w, h = r[2]-r[0], r[3]-r[1]
                xs = np.arange(bd[0]-w-REACH, bd[2]+REACH, 0.15)
                ys = np.arange(bd[1]-h-REACH, bd[3]+REACH, 0.15)
                X, Y = [v.ravel() for v in np.meshgrid(xs, ys)]
                bb = np.stack([X, Y, X+w, Y+h], 1)
                own = dist(bb, np.array([bd]))[:, 0]
                bb, own = bb[own <= REACH], own[own <= REACH]
                ok = ~np.concatenate([hits(c, nobs).any(1) for c in np.array_split(bb, 20)])
                bb, own = bb[ok], own[ok]
                if not len(bb):
                    continue
                near = dist(bb, other).min(1) if len(other) else np.full(len(bb), 9.0)
                mx, my = (bb[:, 0]+bb[:, 2])/2-cx, (bb[:, 1]+bb[:, 3])/2-cy
                c = own + 0.3*np.minimum(abs(mx), abs(my)) + 2.0*np.maximum(0, own-near+0.1) \
                    + 4*(1.0-size) + (0.3 if ang else 0)
                keep = np.argsort(c)[:1500]
                for i in keep:
                    x, y = (bb[i, 0]+bb[i, 2])/2, (bb[i, 1]+bb[i, 3])/2
                    if outline.Contains(pcbnew.VECTOR2I(int(x*MM), int(y*MM))):
                        boxes.append(bb[i]); cost.append(c[i])
                        info.append((bb[i, 0]-off[0], bb[i, 1]-off[1], size, ang))
        cand.append((np.array(boxes).reshape(-1, 4), np.array(cost))); meta.append(info)

    # start with everybody's best spot, then re-seat labels while overlaps are priced up
    n = len(todo); pick = [int(c[1].argmin()) if len(c[1]) else -1 for c in cand]
    rng = np.random.default_rng(1); best = None
    pad = np.array([-GAP/2, -GAP/2, GAP/2, GAP/2])
    def state():
        P = np.array([cand[i][0][pick[i]]+pad if pick[i] >= 0 else (0, 0, 0, 0) for i in range(n)])
        clash = int(np.triu(hits(P, P), 1).sum())
        return clash, sum(cand[i][1][pick[i]] for i in range(n) if pick[i] >= 0)
    for sweep in range(80):
        price = min(1+sweep*0.5, 30)
        for i in rng.permutation(n):
            if pick[i] < 0:
                continue
            P = np.array([cand[j][0][pick[j]]+pad for j in range(n) if j != i and pick[j] >= 0])
            k = hits(cand[i][0]+pad, P).sum(1) if len(P) else 0
            pick[i] = int((cand[i][1]+price*k).argmin())
        s = state()
        if best is None or s < best[0]:
            best = (s, list(pick))
    pick = best[1]
    for i, f in enumerate(todo):
        if pick[i] < 0:
            print("no clear spot for", f.GetReference()); continue
        x, y, size, ang = meta[i][pick[i]]; t = f.Reference()
        t.SetTextSize(pcbnew.VECTOR2I(int(size*MM), int(size*MM)))
        t.SetTextAngle(pcbnew.EDA_ANGLE(ang, pcbnew.DEGREES_T))
        t.SetPosition(pcbnew.VECTOR2I(int(round(x*MM)), int(round(y*MM))))
    own = [dist(cand[i][0][pick[i]][None], np.array([bodies[f.GetReference()]]))[0, 0]
           for i, f in enumerate(todo) if pick[i] >= 0]
    refs = [f.GetReference() for i, f in enumerate(todo) if pick[i] >= 0]
    print(b.GetLayerName(silk), n, "labels, overlaps left:", best[0][0],
          "| furthest:", sorted(((round(float(o), 1), r) for o, r in zip(own, refs)), reverse=True)[:8])

if __name__ == "__main__":
    b = pcbnew.LoadBoard(sys.argv[1])
    side(b, pcbnew.F_SilkS, pcbnew.F_Cu, pcbnew.F_Mask, pcbnew.F_Fab)
    side(b, pcbnew.B_SilkS, pcbnew.B_Cu, pcbnew.B_Mask, pcbnew.B_Fab)
    pcbnew.SaveBoard(sys.argv[2], b)
