"""
FMC-IO mezzanine: HDMI with audio (ADV7513) and 2x USB 2.0 port (USB3320 ULPI PHYs, host
controller in the FPGA), for an FMC LPC/HPC carrier with VADJ = 1.8 V
(written for the ALINX AXKU3, whose LA bank is 1.8 V HP I/O).

This file is the single source of truth for the design.  gen_sch.py turns it into
the KiCad schematic, gen_pcb.py into the board.

Every part is P(ref_prefix, symbol, value, footprint, {pin_number: net}, sheet, (x, y), rot)
A net of None means "no connect" (an X flag is drawn on the pin).
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- nets
POWER_NETS = {"GND", "+12V", "+3V3", "+3V3_AUX", "VADJ", "+5V"}

# FPGA-facing signal -> FMC LA pin.  All LA pins are LVCMOS18 (VADJ = 1.8 V).
FMC_MAP = {
    # ---- HDMI / ADV7513 (24-bit RGB 4:4:4, single-ended pixel clock)
    "HDMI_CLK": "LA00_P_CC",
    "HDMI_D0": "LA02_P", "HDMI_D1": "LA02_N", "HDMI_D2": "LA03_P", "HDMI_D3": "LA03_N",
    "HDMI_D4": "LA04_P", "HDMI_D5": "LA04_N", "HDMI_D6": "LA07_P", "HDMI_D7": "LA07_N",
    "HDMI_D8": "LA08_P", "HDMI_D9": "LA08_N", "HDMI_D10": "LA11_P", "HDMI_D11": "LA11_N",
    "HDMI_D12": "LA12_P", "HDMI_D13": "LA12_N", "HDMI_D14": "LA15_P", "HDMI_D15": "LA15_N",
    "HDMI_D16": "LA16_P", "HDMI_D17": "LA16_N", "HDMI_D18": "LA19_P", "HDMI_D19": "LA19_N",
    "HDMI_D20": "LA20_P", "HDMI_D21": "LA20_N", "HDMI_D22": "LA21_P", "HDMI_D23": "LA21_N",
    "HDMI_DE": "LA22_P", "HDMI_HSYNC": "LA22_N", "HDMI_VSYNC": "LA24_P",
    "HDMI_INT_N": "LA25_P", "HDMI_SCL": "LA25_N", "HDMI_SDA": "LA28_P",
    # ---- HDMI audio (I2S to the ADV7513)
    "I2S_BCK": "LA28_N", "I2S_LRCK": "LA29_P", "I2S_DIN": "LA29_N",
    # ---- USB: one ULPI bus per port, all in bank 64.  CLK (60 MHz from the PHY) on a clock-capable pin.
    "USB0_CLK": "LA18_P_CC", "USB0_DIR": "LA27_P", "USB0_NXT": "LA27_N", "USB0_STP": "LA26_P",
    "USB0_D0": "LA30_P", "USB0_D1": "LA30_N", "USB0_D2": "LA31_P", "USB0_D3": "LA31_N",
    "USB0_D4": "LA32_P", "USB0_D5": "LA32_N", "USB0_D6": "LA33_P", "USB0_D7": "LA33_N",
    "USB1_CLK": "LA17_P_CC", "USB1_DIR": "LA18_N_CC", "USB1_NXT": "LA26_N", "USB1_STP": "LA17_N_CC",
    "USB1_D0": "LA05_P", "USB1_D1": "LA05_N", "USB1_D2": "LA13_P", "USB1_D3": "LA13_N",
    "USB1_D4": "LA14_P", "USB1_D5": "LA14_N", "USB1_D6": "LA23_P", "USB1_D7": "LA23_N",
    "USB_RES_N": "LA10_N", "USB0_FLT_N": "LA09_P", "USB1_FLT_N": "LA09_N",
}
SPARE_LA = ["LA01_P_CC", "LA01_N_CC", "LA06_P", "LA06_N", "LA10_P", "LA24_N", "LA00_N_CC"]
for la in SPARE_LA:
    FMC_MAP["SPARE_" + la.replace("_CC", "")] = la

# ---------------------------------------------------------------- footprints
FP = dict(
    R="Resistor_SMD:R_0603_1608Metric",
    C="Capacitor_SMD:C_0603_1608Metric",
    C0805="Capacitor_SMD:C_0805_2012Metric",
    C1206="Capacitor_SMD:C_1206_3216Metric",
    C1210="Capacitor_SMD:C_1210_3225Metric",
    FB="Inductor_SMD:L_0805_2012Metric",
    L10="Inductor_SMD:L_1008_2520Metric",
    R0402="Resistor_SMD:R_0402_1005Metric",      # right beside the IC pins they serve
    C0402="Capacitor_SMD:C_0402_1005Metric",
    LED="LED_SMD:LED_0603_1608Metric",
)

PARTS = []


class P:
    def __init__(self, prefix, sym, value, fp, nets, sheet, pos, rot=0, unit=1, dnp=False,
                 fields=None, ref=None):
        self.prefix, self.sym, self.value, self.fp = prefix, sym, value, fp
        self.nets, self.sheet, self.pos, self.rot, self.unit = nets, sheet, pos, rot, unit
        self.dnp, self.fields, self.ref = dnp, fields or {}, ref
        PARTS.append(self)


def cap_fp(value):
    v = value.split()[0]
    if v.endswith("uF"):
        f = float(v[:-2])
        if f >= 47: return FP["C1210"]
        if f >= 22: return FP["C1206"]
        if f >= 2.2: return FP["C0805"]
    return FP["C"]


def R(value, a, b, sheet, pos, dnp=False, rot=90):
    return P("R", "Device:R", value, FP["R"], {"1": a, "2": b}, sheet, pos, rot, dnp=dnp)


def C(value, a, b, sheet, pos, rot=90):
    return P("C", "Device:C", value, cap_fp(value), {"1": a, "2": b}, sheet, pos, rot)


def FBEAD(a, b, sheet, pos):
    return P("FB", "Device:FerriteBead", "600R@100MHz 2A", FP["FB"], {"1": a, "2": b}, sheet, pos, 90,
             fields={"MPN": "BLM21PG601SN1D"})


def L10(a, b, sheet, pos):
    """10 uH supply filter (ADV7513 hardware guide, fig. 21); TDK MLP2520S100MT0S1, 0.364 ohm max"""
    return P("L", "Device:L", "10uH", FP["L10"], {"1": a, "2": b}, sheet, pos, 90,
             fields={"MPN": "MLP2520S100MT0S1"})


def TP(label, net, sheet, pos):
    """bare 1.5 mm probe pad; the label is printed on the silkscreen.  Nothing to fit or buy."""
    return P("TP", "Connector:TestPoint", label, "TestPoint:TestPoint_Pad_D1.5mm", {"1": net}, sheet, pos)


def small(kind, value, a, b, sheet, pos):
    """0402 part placed at its pin by gen_pcb.py"""
    q = {"R4": R, "C4": C}[kind](value, a, b, sheet, pos)
    q.fp = FP[{"R4": "R0402", "C4": "C0402"}[kind]]
    return q


def column(items, sheet, x, y, dy=7.62):
    """items: list of (kind, value, net_left, net_right).  Places horizontal 2-pin parts in a column."""
    for i, (kind, value, a, b) in enumerate(items):
        {"R": R, "C": C, "FB": lambda v, a, b, s, p: FBEAD(a, b, s, p),
         "L10": lambda v, a, b, s, p: L10(a, b, s, p),
         "R4": lambda *q: small("R4", *q), "C4": lambda *q: small("C4", *q)}[kind](value, a, b, sheet, (x, y + i * dy))


# ================================================================= FMC sheet
def fmc_sheet():
    S = "fmc"
    lpc = json.load(open(os.path.join(HERE, "fmc_lpc.json")))
    inv = {v: k for k, v in FMC_MAP.items()}
    fixed = {"GND": "GND", "12P0V": "+12V", "3P3V": "+3V3", "VADJ": "VADJ", "3P3VAUX": "+3V3_AUX",
             "PRSNT_M2C_L": "GND", "GA0": "FMC_GA0", "GA1": "FMC_GA1", "SCL": "FMC_SCL", "SDA": "FMC_SDA",
             "TDI": "FMC_TDI_TDO", "TDO": "FMC_TDI_TDO", "PG_C2M": "PG_C2M"}
    for ui, row in enumerate("CDGH"):
        nets = {}
        for i in range(1, 41):
            pin = f"{row}{i:02d}"
            name = lpc[pin]
            if name in fixed:
                nets[pin] = fixed[name]
            elif name in inv:
                nets[pin] = inv[name]
            else:
                nets[pin] = None   # unused: DP0, GBTCLK0, CLK0/1_M2C, VREF_A_M2C, TCK, TMS, TRST_L
        P("J", "fmc_io:FMC_LPC", "FMC_LPC_Mezzanine", "Connector_Samtec:Samtec_FMC_ASP-134604-01_4x40_Vertical",
          nets, S, (30 + ui * 95, 35), unit=ui + 1, ref="J1",
          fields={"MPN": "Samtec ASP-134604-01"})

    # IPMI FRU EEPROM required by VITA 57.1 (address from GA0/GA1)
    P("U", "Memory_EEPROM:M24C02-WMN", "M24C02-WMN", None,
      {"1": "FMC_GA0", "2": "FMC_GA1", "3": "GND", "4": "GND", "5": "FMC_SDA", "6": "FMC_SCL",
       "7": "GND", "8": "+3V3_AUX"}, S, (60, 190), fields={"MPN": "M24C02-WMN6TP"})
    column([("C", "100nF", "+3V3_AUX", "GND"),
            ("R", "4.7k", "+3V3_AUX", "FMC_SCL"),
            ("R", "4.7k", "+3V3_AUX", "FMC_SDA")], S, 60, 215)
    # the I2C pull-ups normally live on the carrier
    PARTS[-1].dnp = PARTS[-2].dnp = True

    # bulk decoupling at the connector
    column([("C", "10uF 25V", "+12V", "GND"),
            ("C", "100nF", "+12V", "GND"),
            ("C", "22uF", "+3V3", "GND"),
            ("C", "100nF", "+3V3", "GND"),
            ("C", "10uF", "VADJ", "GND"),
            ("C", "100nF", "VADJ", "GND"),
            ("C", "1uF", "+3V3_AUX", "GND")], S, 135, 190)

    # power flags: these rails are driven by the carrier through J1
    for i, n in enumerate(["GND", "+12V", "+3V3", "VADJ", "+3V3_AUX"]):
        P("#FLG", "power:PWR_FLAG", "PWR_FLAG", None, {"1": n}, S, (200 + i * 20, 200))

    # spare LA I/O header (1.8 V!)
    nets = {}
    sp = ["SPARE_" + la.replace("_CC", "") for la in SPARE_LA]
    sig = sp + ["VADJ", "GND", "GND"]
    for i, n in enumerate(sig):
        nets[str(i + 1)] = n
    P("J", "Connector_Generic:Conn_02x05_Odd_Even", "SPARE_IO_1V8",
      "Connector_PinHeader_2.54mm:PinHeader_2x05_P2.54mm_Vertical", nets, S, (330, 200))

    # mounting holes, plated, to GND
    for i in range(4):
        P("H", "Mechanical:MountingHole_Pad", "M2.5", "MountingHole:MountingHole_2.7mm_M2.5_Pad",
          {"1": "GND"}, S, (200 + i * 15, 250))

    TP("3V3AUX", "+3V3_AUX", S, (270, 250))


# ================================================================= Power sheet
def power_sheet():
    S = "power"
    # 12 V -> 5 V / 3 A buck for USB VBUS and HDMI +5V
    P("U", "Regulator_Switching:TPS62130", "TPS62130RGT", None,
      {"10": "+12V", "11": "+12V", "12": "+12V", "13": "PG_C2M", "1": "BUCK_SW", "2": "BUCK_SW",
       "3": "BUCK_SW", "14": "+5V_BUCK", "5": "BUCK_FB", "4": None, "7": "GND", "8": "GND",
       "9": "BUCK_SS", "6": "GND", "15": "GND", "16": "GND", "17": "GND"},
      S, (80, 80), fields={"MPN": "TPS62130RGTR"})
    P("L", "Device:L", "2.2uH 4A", "Inductor_SMD:L_Vishay_IHLP-1616", {"1": "BUCK_SW", "2": "+5V_BUCK"},
      S, (150, 60), rot=90, fields={"MPN": "0412CDMCCDS-2R2MC"})
    column([("C", "10uF 25V", "+12V", "GND"),
            ("C", "10uF 25V", "+12V", "GND"),
            ("C", "100nF", "+12V", "GND"),
            ("R", "100k", "+3V3", "PG_C2M"),    # EN = carrier power good (3.3 V, so never pull it up to 12 V)
            ("C", "3.3nF", "BUCK_SS", "GND"),
            ("R", "523k 1%", "+5V_BUCK", "BUCK_FB"),
            ("R", "100k 1%", "BUCK_FB", "GND"),
            ("C", "22uF", "+5V_BUCK", "GND"),
            ("C", "22uF", "+5V_BUCK", "GND"),
            ], S, 150, 75)
    # 5 V source select: buck (default) or external 5 V header
    P("JP", "Jumper:SolderJumper_3_Bridged12", "5V_SRC", "Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm",
      {"1": "+5V_BUCK", "2": "+5V", "3": "+5V_EXT"}, S, (230, 80))
    P("J", "Connector_Generic:Conn_01x02", "EXT_5V", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
      {"1": "+5V_EXT", "2": "GND"}, S, (230, 120))
    column([("C", "47uF", "+5V", "GND"),
            ("R", "2.2k", "+5V", "LED_PWR_A")], S, 230, 150)
    P("D", "Device:LED", "GREEN", FP["LED"], {"2": "LED_PWR_A", "1": "GND"}, S, (260, 157.48), rot=0)
    P("#FLG", "power:PWR_FLAG", "PWR_FLAG", None, {"1": "+5V"}, S, (280, 80))

    for i, (label, net) in enumerate([("12V", "+12V"), ("5V", "+5V"), ("3V3", "+3V3"), ("VADJ", "VADJ"),
                                      ("PG", "PG_C2M"), ("GND", "GND"), ("GND", "GND")]):
        TP(label, net, S, (30 + i * 15, 165))


# ================================================================= HDMI sheet
def hdmi_sheet():
    S = "hdmi"
    # ADV7513 (ADI data sheet Rev. 0, table 3).  Its video/audio inputs take 1.8 V logic (VIH 1.35 V,
    # VIL 0.7 V); DDC and HPD are 5 V tolerant, so the sink's signals need no level shifters.
    nets = {"1": "ADV_DVDD", "11": "ADV_DVDD", "31": "ADV_DVDD", "51": "ADV_DVDD",
            "15": "ADV_AVDD", "19": "ADV_AVDD", "25": "ADV_AVDD", "12": "ADV_PVDD", "13": "ADV_PVDD",
            "29": "ADV_3V3", "65": "GND", "14": "ADV_REXT", "22": "ADV_PD",
            "64": "HDMI_HSYNC", "2": "HDMI_VSYNC", "63": "HDMI_DE", "53": "HDMI_CLK",
            "9": "I2S_BCK", "10": "I2S_LRCK", "5": "I2S_DIN",
            # unused: S/PDIF, MCLK (not needed for I2S), I2S1-3, CEC and its clock
            "3": "GND", "4": "GND", "6": "GND", "7": "GND", "8": "GND", "30": "GND", "32": "GND",
            "35": "HDMI_SCL", "36": "HDMI_SDA", "28": "HDMI_INT_N",
            "33": "DDC_SCL_5V", "34": "DDC_SDA_5V", "16": "HPD_5V_R",
            "17": "TMDS_CK_N", "18": "TMDS_CK_P", "20": "TMDS_D0_N", "21": "TMDS_D0_P",
            "23": "TMDS_D1_N", "24": "TMDS_D1_P", "26": "TMDS_D2_N", "27": "TMDS_D2_P"}
    dpins = [62, 61, 60, 59, 58, 57, 56, 55, 54, 52, 50, 49] + list(range(48, 36, -1))   # D0..D23
    for i, pin in enumerate(dpins):
        nets[str(pin)] = f"HDMI_D{i}"
    P("U", "fmc_io:ADV7513", "ADV7513BSWZ", None, nets, S, (90, 110), fields={"MPN": "ADV7513BSWZ"})

    # quiet 1.8 V for the transmitter (256 mW at 1080p = 142 mA), not the carrier's VADJ
    P("U", "Regulator_Linear:TLV70018_SOT23-5", "TLV70018DDC", None,
      {"1": "+3V3", "2": "GND", "3": "+3V3", "4": None, "5": "ADV_1V8"}, S, (200, 60),
      fields={"MPN": "TLV70018DDCR"})
    column([("C", "1uF", "+3V3", "GND"), ("C", "1uF", "ADV_1V8", "GND")], S, 200, 80)

    # supplies, as in the hardware guide's figure 21: 10uH + 10uF per domain, 100nF at each pin
    # (pins 12/13 share one).  gen_pcb.py places the 100nF in this order.
    column([("L10", "", "ADV_1V8", "ADV_DVDD"), ("C", "10uF", "ADV_DVDD", "GND"),
            ("C4", "100nF", "ADV_DVDD", "GND"), ("C4", "100nF", "ADV_DVDD", "GND"),      # pins 1, 11
            ("C4", "100nF", "ADV_DVDD", "GND"), ("C4", "100nF", "ADV_DVDD", "GND"),      # pins 31, 51
            ("L10", "", "ADV_1V8", "ADV_AVDD"), ("C", "10uF", "ADV_AVDD", "GND"),
            ("C4", "100nF", "ADV_AVDD", "GND"), ("C4", "100nF", "ADV_AVDD", "GND"), ("C4", "100nF", "ADV_AVDD", "GND"),
            ("L10", "", "ADV_1V8", "ADV_PVDD"), ("C", "10uF", "ADV_PVDD", "GND"),
            ("C4", "100nF", "ADV_PVDD", "GND"),
            ("L10", "", "+3V3", "ADV_3V3"), ("C", "10uF", "ADV_3V3", "GND"),
            ("C4", "100nF", "ADV_3V3", "GND")], S, 30, 200)
    # PD/AD low: I2C address 0x72 (7-bit 0x39); power-down is by register
    column([("R4", "887R 1%", "ADV_REXT", "GND"), ("R", "2.2k", "ADV_PD", "GND"),
            ("R", "2.2k", "VADJ", "HDMI_INT_N"), ("R", "2.2k", "VADJ", "HDMI_SCL"),
            ("R", "2.2k", "VADJ", "HDMI_SDA")], S, 110, 200)

    # TMDS ESD.  NC pins 10/9/7/6 sit opposite IO pins 1/2/4/5 and are tied to the same
    # net so each TMDS line runs straight across the package (TI flow-through layout).
    P("U", "Power_Protection:TPD4E05U06DQA", "TPD4E05U06DQA", None,
      {"1": "TMDS_D2_P", "2": "TMDS_D2_N", "3": "GND", "4": "TMDS_D1_P", "5": "TMDS_D1_N",
       "6": "TMDS_D1_N", "7": "TMDS_D1_P", "8": "GND", "9": "TMDS_D2_N", "10": "TMDS_D2_P"}, S, (290, 60))
    P("U", "Power_Protection:TPD4E05U06DQA", "TPD4E05U06DQA", None,
      {"1": "TMDS_D0_P", "2": "TMDS_D0_N", "3": "GND", "4": "TMDS_CK_P", "5": "TMDS_CK_N",
       "6": "TMDS_CK_N", "7": "TMDS_CK_P", "8": "GND", "9": "TMDS_D0_N", "10": "TMDS_D0_P"}, S, (290, 110))

    # HDMI connector
    P("J", "Connector:HDMI_A", "HDMI_A", "Connector_Video:HDMI_A_Molex_208658-1001_Horizontal",
      {"1": "TMDS_D2_P", "2": "GND", "3": "TMDS_D2_N", "4": "TMDS_D1_P", "5": "GND", "6": "TMDS_D1_N",
       "7": "TMDS_D0_P", "8": "GND", "9": "TMDS_D0_N", "10": "TMDS_CK_P", "11": "GND", "12": "TMDS_CK_N",
       "13": None, "14": None, "15": "DDC_SCL_5V", "16": "DDC_SDA_5V", "17": "GND", "18": "HDMI_5V",
       "19": "HPD_5V", "SH": "GND"}, S, (400, 90), fields={"MPN": "Molex 2086581001"})

    # +5 V to the sink, current limited (HDMI: >=55 mA, <=0.5 A)
    P("U", "Power_Management:TPS2051CDBV", "TPS2051CDBV", None,
      {"5": "+5V", "4": "+5V", "1": "HDMI_5V", "2": "GND", "3": None}, S, (290, 190))
    column([("C", "100nF", "+5V", "GND"), ("C", "10uF", "HDMI_5V", "GND")], S, 290, 215)

    # DDC goes straight to the ADV7513, which reads the EDID itself
    column([("R", "1.8k", "HDMI_5V", "DDC_SCL_5V"), ("R", "1.8k", "HDMI_5V", "DDC_SDA_5V")], S, 200, 215)
    P("U", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", None,
      {"1": "DDC_SCL_5V", "6": "DDC_SCL_5V", "3": "DDC_SDA_5V", "4": "DDC_SDA_5V", "2": "GND", "5": "HDMI_5V"},
      S, (370, 190))
    column([("R", "1k", "HPD_5V", "HPD_5V_R"), ("R", "10k", "HPD_5V", "GND")], S, 370, 285)
    for i, n in enumerate(["ADV_DVDD", "ADV_AVDD", "ADV_PVDD", "ADV_3V3"]):
        P("#FLG", "power:PWR_FLAG", "PWR_FLAG", None, {"1": n}, S, (30 + 25 * i, 335))

    TP("1V8", "ADV_1V8", S, (235, 60))


# ================================================================= USB sheet
def usb_sheet():
    """One USB3320C ULPI transceiver per port (Microchip DS00001792E, figure 8-3: host, ULPI output clock).
    The host controller is in the FPGA."""
    S = "usb"
    P("X", "Oscillator:ASE-xxxMHz", "ASE-12.000MHz", None,
      {"1": "+3V3", "2": "GND", "3": "USB_CLK12", "4": "+3V3"}, S, (40, 60), fields={"MPN": "ASEMB-12.000MHZ-LC-T"})
    column([("C", "100nF", "+3V3", "GND"), ("R", "33R", "USB_CLK12", "USB_REF0"), ("R", "33R", "USB_CLK12", "USB_REF1"),
            ("R", "10k", "USB_RES_N", "GND"),      # PHYs held in reset until the FPGA drives it
            ("R", "10k", "VADJ", "USB0_FLT_N"), ("R", "10k", "VADJ", "USB1_FLT_N")], S, 40, 90)
    for i in range(2):
        x0 = 140 + i * 170
        u = f"USB{i}_"
        n = {"1": u + "CLK_IC", "2": u + "NXT", "31": u + "DIR", "29": u + "STP", "27": "USB_RES_N",
             "28": "VADJ", "30": "VADJ", "32": "VADJ", "20": "+3V3", "21": "+3V3",   # external 3.3 V: VBAT = VDD33
             "8": "GND", "11": "VADJ", "14": "GND",                                   # REFSEL = 010: 12 MHz
             "26": f"USB_REF{i}", "25": None, "12": None, "15": None, "16": None,
             "24": u + "RBIAS", "23": "GND", "22": u + "VBUS_SNS", "17": u + "PWR_EN",
             "18": u + "DP", "19": u + "DM", "33": "GND"}
        for k, pin in enumerate([3, 4, 5, 6, 7, 9, 10, 13]):
            n[str(pin)] = f"{u}D{k}"
        P("U", "fmc_io:USB3320C", "USB3320C-EZK", None, n, S, (x0, 70), fields={"MPN": "USB3320C-EZK-TR"})
        column([("C", "2.2uF", "+3V3", "GND"), ("C4", "100nF", "+3V3", "GND"),
                ("C4", "100nF", "VADJ", "GND"), ("C4", "100nF", "VADJ", "GND"),
                ("C4", "100nF", "VADJ", "GND"), ("C4", "100nF", "VADJ", "GND"),    # pins 28, 30, 32, 11
                ("R4", "8.06k 1%", u + "RBIAS", "GND"), ("R", "33R", u + "CLK_IC", u + "CLK"),
                ("R", "10k", f"VBUS{i}", u + "VBUS_SNS"), ("R", "100k", u + "PWR_EN", "GND")], S, x0, 130)
        # port power, switched by the PHY's CPEN (ULPI OTG Control: DrvVbus)
        P("U", "Power_Management:TPS2051CDBV", "TPS2051CDBV", None,
          {"5": "+5V", "4": u + "PWR_EN", "1": f"VBUS{i}", "2": "GND", "3": u + "FLT_N"}, S, (x0 + 60, 140))
        column([("C", "100nF", "+5V", "GND"), ("C", "100uF 6.3V", f"VBUS{i}", "GND"),
                ("C", "100nF", f"VBUS{i}", "GND")], S, x0 + 60, 165)
        P("U", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", None,
          {"1": u + "DM", "6": u + "DM", "3": u + "DP", "4": u + "DP",   # in the order of the PHY's pins
           "2": "GND", "5": f"VBUS{i}"},
          S, (x0 + 60, 210))
    P("J", "Connector:USB_A_Stacked", "USB_A_x2", "Connector_USB:USB_A_Wuerth_61400826021_Horizontal_Stacked",
      {"1": "VBUS0", "2": "USB0_DM", "3": "USB0_DP", "4": "GND", "5": "VBUS1", "6": "USB1_DM", "7": "USB1_DP",
       "8": "GND", "SH": "GND"}, S, (500, 80), fields={"MPN": "0672983090"})  # Molex 67298-3090; same land pattern as Wurth 61400826021


def build():
    PARTS.clear()
    fmc_sheet(); power_sheet(); hdmi_sheet(); usb_sheet()
    # reference designators
    counters = {}
    reserved = {p.ref for p in PARTS if p.ref}
    for p in PARTS:
        if p.ref is None:
            while True:
                counters[p.prefix] = counters.get(p.prefix, 0) + 1
                ref = f"{p.prefix}{counters[p.prefix]}"
                if ref not in reserved: break
            p.ref = ref
    # duplicate check (multi-unit symbols share a ref, one entry per unit)
    seen = {}
    for p in PARTS:
        key = (p.ref, p.unit)
        if key in seen and not p.ref.startswith("#"):
            raise SystemExit(f"duplicate reference {p.ref}")
        seen[key] = p
        units_syms = {q.sym for q in PARTS if q.ref == p.ref}
        if len(units_syms) > 1:
            raise SystemExit(f"reference {p.ref} used by different symbols {units_syms}")
    return PARTS


SHEETS = [  # name, title, paper
    ("fmc", "FMC LPC connector, FRU EEPROM, spare I/O", "A3"),
    ("power", "Power: 12 V -> 5 V buck", "A4"),
    ("hdmi", "HDMI output with audio (ADV7513)", "A2"),
    ("usb", "2x USB 2.0 port (USB3320 ULPI PHYs)", "A2"),
]
