#!/usr/bin/env python3
"""Draw the corridor-shooter silkscreen art (with name and date) on the board.

usage: silk_art.py IN.kicad_pcb OUT.kicad_pcb [preview.png]
Re-running replaces the previous art (it lives in a group called "silk_art").
"""
import sys
from PIL import Image, ImageDraw

PX = 0.25                 # mm per pixel; above JLCPCB's 0.15 mm minimum silk line
W, H = 112, 132           # 28 x 33 mm
X0, Y0 = 100.6, 109.0     # top-left corner on the board, mm
NAME, DATE = "TOBY WENMAN", "DEC 2026"
VIEW = 92                 # rows used by the 3D view; the status bar is below

FONT = {
 "A":"0110 1001 1001 1111 1001 1001 1001", "B":"1110 1001 1001 1110 1001 1001 1110",
 "C":"0111 1000 1000 1000 1000 1000 0111", "D":"1110 1001 1001 1001 1001 1001 1110",
 "E":"1111 1000 1000 1110 1000 1000 1111", "H":"1001 1001 1001 1111 1001 1001 1001",
 "L":"1000 1000 1000 1000 1000 1000 1111", "M":"10001 11011 10101 10101 10001 10001 10001",
 "N":"10001 11001 11001 10101 10011 10011 10001", "O":"0110 1001 1001 1001 1001 1001 0110",
 "T":"11111 00100 00100 00100 00100 00100 00100", "W":"10001 10001 10001 10101 10101 11011 10001",
 "Y":"10001 10001 01010 00100 00100 00100 00100", " ":"00 00 00 00 00 00 00",
 "0":"0110 1001 1001 1001 1001 1001 0110", "1":"010 110 010 010 010 010 111",
 "2":"0110 1001 0001 0010 0100 1000 1111", "5":"1111 1000 1110 0001 0001 1001 0110",
 "6":"0110 1000 1000 1110 1001 1001 0110", "%":"11001 11001 00010 00100 01000 10011 10011",
}
# Left halves, mirrored about the right-hand edge.
DEMON = """
..#.............
.##.............
.##.............
.###............
.####.....######
..####..########
...#############
....############
.....###########
.....##..#######
.....##...######
.....###...#####
......##########
......#######..#
.......#########
.......##.......
.......##.#..#..
...###..#.#..#..
.#######.#######
#########.######
##########.#####
####.######.####
####.###########
####..#######.##
####..######.###
.###...#########
.####..######.##
..###...####.###
..####..########
.#####..########
.#.#.#.#########
.#.#.#.#########
.......#######..
.......######...
.......#####....
........####....
........####....
.......#####....
......######....
"""
FACE = """
...#######
..########
.#########
.##.......
.#........
.#..###...
##........
##..###...
.#..#.#...
.#........
.#.......#
.#......##
.#........
.##..#####
..#...####
..##......
...##.....
....######
"""

def text(im, x, y, s, scale=1):
    for ch in s:
        rows = FONT[ch].split()
        for j, r in enumerate(rows):
            for i, c in enumerate(r):
                if c == "1":
                    im.paste(1, (x+i*scale, y+j*scale, x+(i+1)*scale, y+(j+1)*scale))
        x += (len(rows[0])+1)*scale

def width(s, scale=1):
    return (sum(len(FONT[c].split()[0])+1 for c in s)-1)*scale

def centred(im, cx, y, s, scale=1):
    text(im, round(cx-width(s, scale)/2), y, s, scale)

def mirrored(im, x, y, art):
    rows = art.strip("\n").split("\n")
    n = len(rows[0])
    for j, r in enumerate(rows):
        assert len(r) == n, (j, r)
        for i, c in enumerate(r):
            if c == "#":
                im.putpixel((x+i, y+j), 1)
                im.putpixel((x+2*n-1-i, y+j), 1)

def draw():
    im = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(im)
    # corridor: far wall rectangle and the lines running to it
    fx0, fy0, fx1, fy1 = 34, 20, 77, 64
    top, bot = 2, VIEW-3
    def edge(t):     # t=0 near, 1 far -> left x, ceiling y, floor y
        return 2+(fx0-2)*t, top+(fy0-top)*t, bot+(fy1-bot)*t
    ts = [0, .38, .68, 1]
    for a, b in zip(ts, ts[1:]):
        xa, ca, fa = edge(a); xb, cb, fb = edge(b)
        for k in range(6):                     # brick courses
            u = k/5
            for m in (0, 1):
                p = [(xa, ca+(fa-ca)*u), (xb, cb+(fb-cb)*u)]
                d.line([(W-1-x, y) if m else (x, y) for x, y in p], fill=1)
        for k in range(5):                     # staggered brick joints
            t = b if k % 2 else (a+b)/2
            x, c, f = edge(t)
            y0, y1 = c+(f-c)*k/5, c+(f-c)*(k+1)/5
            d.line([(x, y0), (x, y1)], fill=1)
            d.line([(W-1-x, y0), (W-1-x, y1)], fill=1)
    for t in (.38, .68):                       # floor and ceiling tiles
        x, c, f = edge(t)
        d.line([(x, f), (W-1-x, f)], fill=1)
        d.line([(x, c), (W-1-x, c)], fill=1)
    for u in (1/3, 2/3):
        d.line([(2+(W-5)*u, bot), (fx0+(fx1-fx0)*u, fy1)], fill=1)
    for a, b in ((.12, .3), (.48, .62)):       # ceiling lamps
        _, ca, _ = edge(a); _, cb, _ = edge(b)
        wa, wb = 13*(1-a)+4, 13*(1-b)+4
        c = (W-1)/2
        d.polygon([(c-wa, ca), (c+wa, ca), (c+wb, cb), (c-wb, cb)], fill=1)
    d.rectangle((fx0, fy0, fx1, fy1), outline=1, fill=0)
    # demon, with a dark halo so it separates from the corridor
    spr = Image.new("1", (W, H), 0)
    mirrored(spr, 40, 28, DEMON)
    halo(im, spr)
    # shotgun, seen from behind
    gun = Image.new("1", (W, H), 0)
    g = ImageDraw.Draw(gun)
    c = 55
    g.polygon([(c-6, 69), (c+7, 69), (c+9, VIEW), (c-8, VIEW)], fill=1)
    g.rectangle((c-9, 80, c+10, VIEW), fill=1)
    g.polygon([(c-19, VIEW), (c-17, 85), (c-10, 82), (c-10, VIEW)], fill=1)
    g.polygon([(c+20, VIEW), (c+18, 85), (c+11, 82), (c+11, VIEW)], fill=1)
    halo(im, gun)
    d.rectangle((c-4, 71, c-1, 74), fill=0)    # muzzles
    d.rectangle((c+2, 71, c+5, 74), fill=0)
    d.line([(c, 76), (c, VIEW)], fill=0); d.line([(c+1, 76), (c+1, VIEW)], fill=0)
    for y in (82, 85, 88):
        d.line([(c-7, y), (c-2, y)], fill=0); d.line([(c+3, y), (c+8, y)], fill=0)
    # frame and status bar
    d.rectangle((0, 0, W-1, H-1), outline=1); d.rectangle((1, 1, W-2, H-2), outline=1)
    d.rectangle((2, VIEW-1, W-3, H-3), fill=0)
    d.rectangle((0, VIEW-1, W-1, VIEW), fill=1)
    d.rectangle((0, 118, W-1, 118), fill=1)
    for x in (40, 70):
        d.rectangle((x, VIEW, x+1, 118), fill=1)
    centred(im, 21, 94, "50", 2);   centred(im, 21, 110, "AMMO")
    centred(im, 91, 94, "100%", 2) if width("100%", 2) <= 36 else centred(im, 91, 97, "100%")
    centred(im, 91, 110, "HEALTH")
    mirrored(im, 46, 96, FACE)
    text(im, 5, 121, NAME); text(im, W-5-width(DATE), 121, DATE)
    return im

def halo(im, spr):
    px = spr.load()
    for y in range(H):
        for x in range(W):
            if px[x, y]:
                for j in (-1, 0, 1):
                    for i in (-1, 0, 1):
                        if 0 <= x+i < W and 0 <= y+j < H:
                            im.putpixel((x+i, y+j), 0)
    im.paste(1, (0, 0), spr)

def place(im, src, dst):
    import pcbnew
    mm = pcbnew.FromMM
    b = pcbnew.LoadBoard(src)
    for g in list(b.Groups()):
        if g.GetName() == "silk_art":
            for it in list(g.GetItems()):
                b.Delete(it)
            b.Delete(g)
    ps = pcbnew.SHAPE_POLY_SET()
    for y in range(H):
        x = 0
        while x < W:
            if not im.getpixel((x, y)):
                x += 1; continue
            s = x
            while x < W and im.getpixel((x, y)):
                x += 1
            ps.NewOutline()
            for i, j in ((s, y), (x, y), (x, y+1), (s, y+1)):
                ps.Append(mm(X0+i*PX), mm(Y0+j*PX))
    ps.Simplify(); ps.Fracture()
    grp = pcbnew.PCB_GROUP(b); grp.SetName("silk_art"); b.Add(grp)
    for i in range(ps.OutlineCount()):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_POLY)
        s.SetLayer(pcbnew.F_SilkS); s.SetFilled(True); s.SetWidth(0)
        s.SetPolyShape(pcbnew.SHAPE_POLY_SET(ps.Outline(i)))
        b.Add(s); grp.AddItem(s)
    pcbnew.SaveBoard(dst, b)
    print(ps.OutlineCount(), "silk polygons")

if __name__ == "__main__":
    art = draw()
    if len(sys.argv) > 3:
        art.resize((W*8, H*8), 0).convert("L").save(sys.argv[3])
    place(art, sys.argv[1], sys.argv[2])
