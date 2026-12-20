#!/usr/bin/env python3
"""Widen Power and Quiet class tracks that the autorouter necked down, each to the widest of
0.5 / 0.4 / 0.3 / 0.25 / 0.2 mm (up to its class width) that still keeps clearance. Locked tracks
and GND are left alone. Refills zones and saves.  usage: widen_power.py [board.kicad_pcb]"""
import os,pcbnew,fnmatch,json,sys,collections
from pcbnew import FromMM as F, ToMM as mm
PRJ=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),".."))
pcb=sys.argv[1] if len(sys.argv)>1 else os.path.join(PRJ,"fmc_io.kicad_pcb"); pro=os.path.join(PRJ,"fmc_io.kicad_pro")
b=pcbnew.LoadBoard(pcb)
p=json.load(open(pro))['net_settings']; W={c['name']:c['track_width'] for c in p['classes']}
CLR={c['name']:c.get('clearance',0.127) for c in p['classes']}
def cls(n):
    for a in p['netclass_patterns']:
        if fnmatch.fnmatchcase(n,a['pattern']): return a['netclass']
    return 'Default'
EDGE=F(0.3)
edges=[d for d in b.GetDrawings() if d.GetLayer()==pcbnew.Edge_Cuts]
pads=[q for f in b.GetFootprints() for q in f.Pads()]
def others(t):
    bb=t.GetBoundingBox(); bb.Inflate(F(1.0))
    out=[]
    for it in list(pads)+list(b.GetTracks()):
        if it is t or (it.GetNetCode()==t.GetNetCode() and it.GetNetCode()!=0): continue
        if bb.Intersects(it.GetBoundingBox()): out.append(it)
    return out
def ok(t,L):
    sh=t.GetEffectiveShape(L)
    for it in others(t):
        if not it.IsOnLayer(L): continue
        c=max(F(CLR[cls(t.GetNetname())]),F(CLR[cls(it.GetNetname())]))
        if sh.Collide(it.GetEffectiveShape(L),c): return False
    # holes (any layer)
    for it in others(t):
        if it.GetClass() in ('PAD','PCB_VIA') and it.HasHole() and sh.Collide(it.GetEffectiveHoleShape(),F(0.25)): return False
    for e in edges:
        if sh.Collide(e.GetEffectiveShape(),EDGE): return False
    return True
res=collections.Counter(); tot=collections.Counter()
for t in list(b.GetTracks()):
    if t.GetClass()=='PCB_VIA' or t.IsLocked(): continue
    n=t.GetNetname(); k=cls(n)
    if k not in('Power','Quiet') or n=='GND': continue
    w0=t.GetWidth(); want=W[k]
    if mm(w0)+1e-6>=want: continue
    L=t.GetLayer(); best=w0
    for w in sorted({want,0.4,0.3,0.25,0.2},reverse=True):
        if w>want or F(w)<=w0: continue
        t.SetWidth(F(w))
        if ok(t,L): best=F(w); break
    t.SetWidth(best); res[(n,round(mm(w0),2),round(mm(best),2))]+=round(mm(t.GetLength()),2)
for k,v in sorted(res.items()): print(k,round(v,1),'mm')
pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard(pcb,b)
