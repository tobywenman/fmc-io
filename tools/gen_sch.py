#!/usr/bin/env python3
"""Generate the KiCad 10 hierarchical schematic + project symbol library from design.py."""
import copy, json, os, re, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexp import parse, dump, Str, find, find1, flatten_symbol, pins as sym_pins, prop
import design

PROJ = "fmc_io"
OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NS = uuid.UUID("6b1d6a52-1f43-4c55-9a37-0f6c3a1e0c11")


def U(*k):
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


ROOT_UUID = U("root")
SHORT = {"fmc": "FMC", "power": "Power", "hdmi": "HDMI", "usb": "USB"}
PAPER = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420)}

# ---------------------------------------------------------------- symbol helpers
def rename_symbol(sym, new):
    sym = copy.deepcopy(sym)
    old = sym[1]
    sym[1] = Str(new)
    for sub in find(sym, "symbol"):
        m = re.search(r"_(\d+)_(\d+)$", sub[1])
        sub[1] = Str(new.split(":")[-1] + m.group(0))
    return sym


def eff(size=1.27, hide=False, justify=None):
    e = ["effects", ["font", ["size", size, size]]]
    if justify: e.append(["justify"] + justify.split())
    if hide: e.append(["hide", "yes"])
    return e


def sym_prop(name, value, at=(0, 0, 0), hide=False, justify=None):
    return ["property", Str(name), Str(value), ["at", *at], eff(hide=hide, justify=justify)]


def pin_sx(typ, x, y, ang, name, num, length=2.54):
    return ["pin", typ, "line", ["at", x, y, ang], ["length", length],
            ["name", Str(name), eff()], ["number", Str(num), eff()]]


def make_box_symbol(name, ref, units, descr, fp="", datasheet=""):
    """units: list of dicts {left:[(num,name,type)], right:[...], bottom:[...], width, title}"""
    s = ["symbol", Str(name), ["pin_names", ["offset", 1.016]], ["exclude_from_sim", "no"],
         ["in_bom", "yes"], ["on_board", "yes"],
         sym_prop("Reference", ref, (0, 2.54, 0)), sym_prop("Value", name, (0, 0, 0)),
         sym_prop("Footprint", fp, (0, 0, 0), hide=True), sym_prop("Datasheet", datasheet, (0, 0, 0), hide=True),
         sym_prop("Description", descr, (0, 0, 0), hide=True)]
    for ui, u in enumerate(units, 1):
        L, Rr, B = u.get("left", []), u.get("right", []), u.get("bottom", [])
        n = max(len(L), len(Rr), 1)
        w = u.get("width", 25.4)
        top = 2.54 * (n // 2 + 1)
        bot = top - 2.54 * (n + 1)
        body = ["symbol", Str(f"{name}_{ui}_1"),
                ["rectangle", ["start", -w / 2, top], ["end", w / 2, bot],
                 ["stroke", ["width", 0.254], ["type", "default"]], ["fill", ["type", "background"]]]]
        if u.get("title"):
            body.append(["text", Str(u["title"]), ["at", 0, top + 1.27, 0], eff()])
        for i, (num, pn, typ) in enumerate(L):
            if num: body.append(pin_sx(typ, -w / 2 - 5.08, top - 2.54 * (i + 1), 0, pn, num, 5.08))
        for i, (num, pn, typ) in enumerate(Rr):
            if num: body.append(pin_sx(typ, w / 2 + 5.08, top - 2.54 * (i + 1), 180, pn, num, 5.08))
        for i, (num, pn, typ) in enumerate(B):
            x = -2.54 * (len(B) - 1) / 2 + 2.54 * i
            body.append(pin_sx(typ, round(x / 1.27) * 1.27, bot - 5.08, 90, pn, num, 5.08))
        s.append(body)
    return s


def usb3320():
    I, O, B, PW, P_, NC = "input", "output", "bidirectional", "power_in", "passive", "no_connect"
    left = [("1", "CLKOUT", O), ("31", "DIR", O), ("2", "NXT", O), ("29", "STP", I)]
    left += [(str(p), f"DATA{i}", B) for i, p in enumerate([3, 4, 5, 6, 7, 9, 10, 13])]
    left += [("", "", ""), ("27", "~{RESET}", I), ("26", "REFCLK", I), ("25", "XO", O),
             ("8", "REFSEL0", I), ("11", "REFSEL1", I), ("14", "REFSEL2", I)]
    right = [("32", "VDDIO", PW), ("28", "VDD18", PW), ("30", "VDD18", PW), ("21", "VBAT", PW), ("20", "VDD33", P_),
             ("", "", ""), ("18", "DP", B), ("19", "DM", B), ("22", "VBUS", P_), ("23", "ID", I), ("17", "CPEN", O),
             ("", "", ""), ("24", "RBIAS", P_), ("15", "SPK_L", P_), ("16", "SPK_R", P_), ("12", "NC", NC)]
    return make_box_symbol("USB3320C", "U", [dict(left=left, right=right, bottom=[("33", "GND", PW)], width=25.4)],
                           "Hi-Speed USB 2.0 ULPI transceiver, QFN-32 (pinout per Microchip DS00001792E table 2-1)",
                           "Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm_EP3.3x3.3mm_ThermalVias",
                           "https://ww1.microchip.com/downloads/en/DeviceDoc/00001792E.pdf")


def adv7513():
    I, B, PW, P_ = "input", "bidirectional", "power_in", "passive"
    dpins = [62, 61, 60, 59, 58, 57, 56, 55, 54, 52, 50, 49] + list(range(48, 36, -1))
    left = [("53", "CLK", I), ("63", "DE", I), ("64", "HSYNC", I), ("2", "VSYNC", I)]
    left += [(str(p), f"D{i}", I) for i, p in enumerate(dpins)]
    left += [("", "", ""), ("9", "SCLK", I), ("10", "LRCLK", I), ("5", "I2S0", I), ("6", "I2S1", I), ("7", "I2S2", I),
             ("8", "I2S3", I), ("3", "SPDIF", I), ("4", "MCLK", I)]
    right = [("1", "DVDD", PW), ("11", "DVDD", PW), ("31", "DVDD", PW), ("51", "DVDD", PW), ("15", "AVDD", PW),
             ("19", "AVDD", PW), ("25", "AVDD", PW), ("12", "PVDD", PW), ("13", "BGVDD", PW), ("29", "DVDD_3V", PW),
             ("", "", ""), ("18", "TXC+", "output"), ("17", "TXC-", "output"), ("21", "TX0+", "output"),
             ("20", "TX0-", "output"), ("24", "TX1+", "output"), ("23", "TX1-", "output"), ("27", "TX2+", "output"),
             ("26", "TX2-", "output"), ("", "", ""), ("33", "DDCSCL", B), ("34", "DDCSDA", B), ("16", "HPD", I),
             ("30", "CEC", P_), ("32", "CEC_CLK", I), ("", "", ""), ("35", "SCL", I), ("36", "SDA", B),
             ("28", "INT", "open_collector"), ("22", "PD/AD", I), ("14", "R_EXT", P_)]
    return make_box_symbol("ADV7513", "U", [dict(left=left, right=right, bottom=[("65", "EPAD", PW)], width=30.48)],
                           "165 MHz HDMI 1.4 transmitter, 24-bit video + I2S audio, LQFP-64-EP (pinout per ADI data sheet Rev. 0)",
                           "Package_QFP:LQFP-64-1EP_10x10mm_P0.5mm_EP5x5mm_ThermalVias",
                           "https://www.analog.com/media/en/technical-documentation/data-sheets/ADV7513.pdf")


def fmc_lpc():
    lpc = json.load(open(os.path.join(os.path.dirname(__file__), "fmc_lpc.json")))
    units = []
    for row in "CDGH":
        pins_ = [(f"{row}{i:02d}", lpc[f"{row}{i:02d}"], "passive") for i in range(1, 41)]
        units.append(dict(right=pins_, width=22.86, title=f"Row {row}"))
    s = make_box_symbol("FMC_LPC", "J", units,
                        "VITA 57.1 FMC LPC mezzanine connector (rows C,D,G,H). Pinout from Xilinx UG810 fig B-2.",
                        "Connector_Samtec:Samtec_FMC_ASP-134604-01_4x40_Vertical",
                        "https://suddendocs.samtec.com/prints/asp-134604-01-mkt.pdf")
    return s


def power_sym(name):
    base = flatten_symbol("power", "+3V3")
    s = rename_symbol(base, name)
    for p in find(s, "property"):
        if p[1] == "Value": p[2] = Str(name)
        if p[1] == "Description": p[2] = Str(f'Power symbol creates a global label with name "{name}"')
    for sub in find(s, "symbol"):
        for pn in find(sub, "pin"):
            find1(pn, "name")[1] = Str(name)
    return s


CUSTOM = {"fmc_io:USB3320C": usb3320, "fmc_io:ADV7513": adv7513, "fmc_io:FMC_LPC": fmc_lpc}


def get_libsym(lib_id):
    """returns symbol s-expr named with bare name (for project lib)"""
    lib, name = lib_id.split(":")
    if lib_id in CUSTOM:
        return CUSTOM[lib_id]()
    if lib == "power" and name in ("VADJ", "+3V3_AUX"):
        return power_sym(name)
    s = flatten_symbol(lib, name)
    return rename_symbol(s, name)


# ---------------------------------------------------------------- geometry
def xf(px, py, rot):
    vx, vy = px, -py
    for _ in range((rot // 90) % 4):
        vx, vy = vy, -vx
    return vx, vy


def R2(v):
    return round(v, 4)


# ---------------------------------------------------------------- main
def main():
    parts = design.build()
    used = {}            # lib_id -> sym (bare named)
    POWER_LIB = {"GND": "power:GND", "+12V": "power:+12V", "+3V3": "power:+3V3", "+5V": "power:+5V",
                 "VADJ": "power:VADJ", "+3V3_AUX": "power:+3V3_AUX"}

    def need(lib_id):
        local = "fmc_io:" + lib_id.split(":")[1]
        if local not in used:
            used[local] = get_libsym(lib_id)
        return local

    # nets per sheet -> global vs local
    net_sheets = {}
    for p in parts:
        for n in p.nets.values():
            if n: net_sheets.setdefault(n, set()).add(p.sheet)

    sheet_items = {s[0]: [] for s in design.SHEETS}
    sheet_libs = {s[0]: set() for s in design.SHEETS}
    pwr_count = [0]
    expected = {}   # (ref, pin) -> net
    sheet_uuid = {s[0]: U("sheet", s[0]) for s in design.SHEETS}

    for p in parts:
        lid = need(p.sym)
        sym = used[lid]
        sheet_libs[p.sheet].add(lid)
        X, Y = (round(round(v / 1.27) * 1.27, 4) for v in p.pos)
        p.pos = (X, Y)
        pins_ = [q for q in sym_pins(sym) if q["unit"] in (0, p.unit)]
        pinnums = {q["num"] for q in pins_}
        for k in p.nets:
            if k not in pinnums:
                raise SystemExit(f"{p.ref} ({p.sym}) has no pin {k} in unit {p.unit}")
        is_pwrflag = p.sym == "power:PWR_FLAG"
        uid = U("sym", p.ref, p.unit)
        fp = p.fp or prop(sym, "Footprint") or ""
        if not fp and not p.ref.startswith("#"):
            raise SystemExit(f"{p.ref} has no footprint")
        p.fp = fp
        props = [
            sym_prop("Reference", p.ref, (X, Y - 3, 0), hide=p.ref.startswith("#")),
            sym_prop("Value", p.value, (X, Y + 3, 0), hide=is_pwrflag),
            sym_prop("Footprint", fp, (X, Y, 0), hide=True),
            sym_prop("Datasheet", prop(sym, "Datasheet") or "", (X, Y, 0), hide=True),
        ]
        for k, v in p.fields.items():
            props.append(sym_prop(k, v, (X, Y, 0), hide=True))
        inst = ["instances", ["project", Str(PROJ), ["path", Str(f"/{ROOT_UUID}/{sheet_uuid[p.sheet]}"),
                                                    ["reference", Str(p.ref)], ["unit", p.unit]]]]
        item = ["symbol", ["lib_id", Str(lid)], ["at", X, Y, p.rot], ["unit", p.unit], ["body_style", 1],
                ["exclude_from_sim", "no"], ["in_bom", "no" if p.ref.startswith(("#", "H", "JP", "TP")) else "yes"],
                ["on_board", "no" if p.ref.startswith("#") else "yes"], ["in_pos_files", "yes"],
                ["dnp", "yes" if p.dnp else "no"], ["uuid", uid]] + props + \
               [["pin", Str(q["num"]), ["uuid", U("pin", p.ref, q["num"])]] for q in pins_] + [inst]
        sheet_items[p.sheet].append(item)
        p.uuid = uid

        done_pts = {}
        for q in pins_:
            num = q["num"]
            if num not in p.nets:
                if q["type"] == "no_connect":
                    continue
                raise SystemExit(f"{p.ref} pin {num} ({q['name']}) unassigned")
            net = p.nets[num]
            expected[(p.ref, num)] = net
            dx, dy = xf(q["x"], q["y"], p.rot)
            px, py = R2(X + dx), R2(Y + dy)
            out = int((q["a"] + 180 + p.rot) % 360)
            key = (px, py)
            if key in done_pts:
                if done_pts[key] != net:
                    raise SystemExit(f"{p.ref}: stacked pins at {key} with different nets")
                continue
            done_pts[key] = net
            if is_pwrflag:
                # PWR_FLAG pin sits at symbol origin; attach power symbol / label at same point
                pass
            if net is None:
                sheet_items[p.sheet].append(["no_connect", ["at", px, py], ["uuid", U("nc", p.ref, num)]])
            elif net in design.POWER_NETS:
                plid = need(POWER_LIB[net])
                sheet_libs[p.sheet].add(plid)
                pwr_count[0] += 1
                pref = f"#PWR{pwr_count[0]:03d}"
                gnd = net == "GND"
                prot = (out - (270 if gnd else 90)) % 360
                ps = ["symbol", ["lib_id", Str(plid)], ["at", px, py, prot], ["unit", 1], ["body_style", 1],
                      ["exclude_from_sim", "no"], ["in_bom", "yes"], ["on_board", "yes"], ["in_pos_files", "yes"],
                      ["dnp", "no"], ["uuid", U("pwr", p.ref, num)],
                      sym_prop("Reference", pref, (px, py, 0), hide=True),
                      sym_prop("Value", net, (px, py + (3.5 if gnd else -3.5), 0), hide=False),
                      sym_prop("Footprint", "", (px, py, 0), hide=True),
                      sym_prop("Datasheet", "", (px, py, 0), hide=True),
                      ["pin", Str("1"), ["uuid", U("pwrpin", p.ref, num)]],
                      ["instances", ["project", Str(PROJ), ["path", Str(f"/{ROOT_UUID}/{sheet_uuid[p.sheet]}"),
                                                            ["reference", Str(pref)], ["unit", 1]]]]]
                sheet_items[p.sheet].append(ps)
            else:
                just = "left" if out in (0, 90) else "right"
                if len(net_sheets[net]) > 1:
                    lab = ["global_label", Str(net), ["shape", "passive"], ["at", px, py, out],
                           ["fields_autoplaced", "yes"], eff(justify=just), ["uuid", U("gl", p.ref, num)],
                           ["property", Str("Intersheetrefs"), Str("${INTERSHEET_REFS}"), ["at", px, py, 0],
                            eff(hide=True)]]
                else:
                    lab = ["label", Str(net), ["at", px, py, out], eff(justify=just + " bottom"),
                           ["uuid", U("lb", p.ref, num)]]
                sheet_items[p.sheet].append(lab)

    # ---- write project symbol library
    lib = ["kicad_symbol_lib", ["version", 20251024], ["generator", Str("fmc_io_gen")], ["generator_version", Str("10.0")]]
    for lid, s in sorted(used.items()):
        lib.append(s)
    open(os.path.join(OUT, f"{PROJ}.kicad_sym"), "w").write(dump(lib) + "\n")

    def lib_symbols(lids):
        out = ["lib_symbols"]
        for lid in sorted(lids):
            s = copy.deepcopy(used[lid])
            s[1] = Str(lid)
            out.append(s)
        return out

    notes = NOTES
    # ---- sub-sheets
    for page, (name, title, paper) in enumerate(design.SHEETS, start=2):
        W, H = PAPER[paper]
        sch = ["kicad_sch", ["version", 20260306], ["generator", Str("eeschema")], ["generator_version", Str("10.0")],
               ["uuid", U("file", name)], ["paper", Str(paper)],
               ["title_block", ["title", Str(title)], ["date", Str("2026-12-15")], ["rev", Str("A")],
                ["company", Str("FMC-IO for ALINX AXKU3")]],
               lib_symbols(sheet_libs[name])]
        sch += sheet_items[name]
        if name in notes:
            sch.append(["text", Str(notes[name]), ["exclude_from_sim", "no"], ["at", 15, H - 15 - 4 * notes[name].count("\n"), 0],
                        ["effects", ["font", ["size", 1.8, 1.8]], ["justify", "left", "bottom"]], ["uuid", U("note", name)]])
        sch.append(["embedded_fonts", "no"])
        open(os.path.join(OUT, f"{name}.kicad_sch"), "w").write(dump(sch) + "\n")

    # ---- root sheet
    root = ["kicad_sch", ["version", 20260306], ["generator", Str("eeschema")], ["generator_version", Str("10.0")],
            ["uuid", ROOT_UUID], ["paper", Str("A4")],
            ["title_block", ["title", Str("FMC-IO: HDMI (video + audio) + 2x USB 2.0 mezzanine")], ["date", Str("2026-12-15")],
             ["rev", Str("A")], ["company", Str("for ALINX AXKU3 (VADJ = 1.8 V)")]],
            ["lib_symbols"]]
    for i, (name, title, paper) in enumerate(design.SHEETS):
        x, y = 20 + (i % 3) * 90, 30 + (i // 3) * 45
        root.append(["sheet", ["at", x, y], ["size", 70, 25], ["exclude_from_sim", "no"], ["in_bom", "yes"],
                     ["on_board", "yes"], ["dnp", "no"], ["fields_autoplaced", "yes"],
                     ["stroke", ["width", 0.1524], ["type", "solid"]], ["fill", ["color", 0, 0, 0, 0.0]],
                     ["uuid", sheet_uuid[name]],
                     ["property", Str("Sheetname"), Str(SHORT[name]), ["at", x, y - 0.7, 0], eff(justify="left bottom")],
                     ["property", Str("Sheetfile"), Str(f"{name}.kicad_sch"), ["at", x, y + 25.6, 0],
                      eff(justify="left top", hide=False)],
                     ["instances", ["project", Str(PROJ), ["path", Str(f"/{ROOT_UUID}"), ["page", Str(str(i + 2))]]]]])
    root.append(["text", Str(NOTES["root"]), ["exclude_from_sim", "no"], ["at", 20, 125, 0],
                 ["effects", ["font", ["size", 1.8, 1.8]], ["justify", "left", "top"]], ["uuid", U("note", "root")]])
    root.append(["sheet_instances", ["path", Str("/"), ["page", Str("1")]]])
    root.append(["embedded_fonts", "no"])
    open(os.path.join(OUT, f"{PROJ}.kicad_sch"), "w").write(dump(root) + "\n")

    json.dump({f"{r}|{p}": n for (r, p), n in expected.items()}, open(os.path.join(OUT, "tools", "expected_nets.json"), "w"),
              indent=0)
    print(f"{len(parts)} symbol units, {len(expected)} pins assigned, {pwr_count[0]} power symbols")


NOTES = {
    "root": "Design notes\n"
            "- Mezzanine for any VITA 57.1 carrier with VADJ = 1.8 V (ALINX AXKU3 default; HP banks 64/65).\n"
            "- Uses the LPC subset only (LA00-LA33), which is all the AXKU3 routes; plugs into its HPC socket.\n"
            "- Front panel (61 mm edge): HDMI type A, 2x stacked USB-A.\n"
            "- HDMI: ADV7513 transmitter, 24-bit RGB up to 165 MHz (1080p60) with I2S audio. It needs register\n"
            "  setup over I2C (7-bit address 0x39) before it sends any picture.\n"
            "- USB: a USB3320C ULPI PHY (LS/FS/HS) per port; the host controller is in the FPGA.\n"
            "- Power: 12P0V -> TPS62130 -> 5 V (USB VBUS 0.5 A/port, HDMI +5V); 3P3V for the USB PHYs and the ADV7513 (1.8 V LDO).\n"
            "- See FPGA_PINOUT.md for the LA pin <-> FPGA ball map for the AXKU3.",
    "hdmi": "ADV7513: video and I2S inputs are 1.8 V logic straight from the FPGA. D[23:16]=R, D[15:8]=G, D[7:0]=B.\n"
            "Registers over I2C (HDMI_SCL/SDA, 1.8 V) at 7-bit address 0x39 (PD/AD low). INT is open-drain, active low.\n"
            "DDC and HPD are 5 V tolerant and connect straight to the sink; EDID is read through the chip's registers.\n"
            "TMDS pairs: 100 ohm differential, length-matched within pair (<0.1 mm) and between pairs (<2 mm).",
    "usb": "USB3320C ULPI PHYs; the host controller is FPGA logic. VDDIO = VDD18 = VADJ (1.8 V), 12 MHz reference (REFSEL = 010).\n"
           "CLKOUT is 60 MHz to a clock-capable pin. VBUS is off until the link sets DrvVbus (CPEN drives the TPS2051C).\n"
           "Port over-current (TPS2051C FLT#) goes to the FPGA. D+/D-: 90 ohm differential, short, no series resistors.",
    "power": "5 V source select JP1: default 1-2 = on-board buck from 12P0V. Cut and bridge 2-3 to use EXT_5V instead.\n"
             "Budget: 2x USB 0.5 A + HDMI 55 mA ~ 1.1 A @ 5 V ~ 0.55 A from 12P0V (FMC allows 1 A).",
    "fmc": "Uses VITA 57.1 LPC rows C/D/G/H. PRSNT_M2C_L grounded. TDI-TDO looped so the carrier JTAG chain is not broken.\n"
           "FRU EEPROM at I2C 0x50 + GA[1:0], powered from 3P3VAUX. SPARE header I/O are 1.8 V only.",
}

if __name__ == "__main__":
    main()
