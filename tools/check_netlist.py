#!/usr/bin/env python3
"""Compare KiCad-exported netlist with design.py intent (every pin, every net)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexp import parse, find, find1
net = parse(open(sys.argv[1]).read())[0]
exp = {tuple(k.split("|")): v for k, v in json.load(open(os.path.join(os.path.dirname(__file__), "expected_nets.json"))).items()}
got = {}
for n in find(find1(net, "nets"), "net"):
    name = find1(n, "name")[1].split("/")[-1]
    for node in find(n, "node"):
        got[(find1(node, "ref")[1], find1(node, "pin")[1])] = name
bad = 0
groups = {}
for (ref, pin), want in exp.items():
    if ref.startswith("#"): continue
    g = got.get((ref, pin))
    if want is None:
        if g and not g.startswith("unconnected-"):
            print("expected NC", ref, pin, "got", g); bad += 1
        continue
    if g is None:
        print("missing", ref, pin, want); bad += 1; continue
    groups.setdefault(want, set()).add(g)
for want, gs in groups.items():
    if len(gs) != 1 or list(gs)[0] != want:
        print("net mismatch", want, gs); bad += 1
print("pins checked:", len(exp), "nets:", len(groups), "problems:", bad)
sys.exit(1 if bad else 0)
