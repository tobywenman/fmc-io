"""
FMC-IO mezzanine: HDMI (DVI-compatible TMDS via TFP410), 2x USB host (MAX3421E),
stereo audio out (PCM5102A + TPA6132A2), for an FMC LPC/HPC carrier with VADJ = 1.8 V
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
    # ---- HDMI / TFP410 (24-bit single edge, differential IDCK)
    "HDMI_CLK_P": "LA00_P_CC", "HDMI_CLK_N": "LA00_N_CC",
    "HDMI_D0": "LA02_P", "HDMI_D1": "LA02_N", "HDMI_D2": "LA03_P", "HDMI_D3": "LA03_N",
    "HDMI_D4": "LA04_P", "HDMI_D5": "LA04_N", "HDMI_D6": "LA07_P", "HDMI_D7": "LA07_N",
    "HDMI_D8": "LA08_P", "HDMI_D9": "LA08_N", "HDMI_D10": "LA11_P", "HDMI_D11": "LA11_N",
    "HDMI_D12": "LA12_P", "HDMI_D13": "LA12_N", "HDMI_D14": "LA15_P", "HDMI_D15": "LA15_N",
    "HDMI_D16": "LA16_P", "HDMI_D17": "LA16_N", "HDMI_D18": "LA19_P", "HDMI_D19": "LA19_N",
    "HDMI_D20": "LA20_P", "HDMI_D21": "LA20_N", "HDMI_D22": "LA21_P", "HDMI_D23": "LA21_N",
    "HDMI_DE": "LA22_P", "HDMI_HSYNC": "LA22_N", "HDMI_VSYNC": "LA24_P",
    "HDMI_PD_N": "LA24_N", "HDMI_HPD": "LA25_P", "HDMI_SCL": "LA25_N", "HDMI_SDA": "LA28_P",
    # ---- Audio (I2S, 3-wire; DAC PLL runs from BCK)
    "I2S_BCK": "LA28_N", "I2S_LRCK": "LA29_P", "I2S_DIN": "LA29_N", "AUDIO_EN": "LA30_P",
    # ---- USB host controllers (shared SPI)
    "USB_SCLK": "LA01_P_CC", "USB_MOSI": "LA01_N_CC", "USB_MISO": "LA05_P", "USB_RES_N": "LA05_N",
    "USB_SS0_N": "LA06_P", "USB_INT0": "LA06_N", "USB_SS1_N": "LA09_P", "USB_INT1": "LA09_N",
}
SPARE_LA = ["LA10_P", "LA10_N", "LA13_P", "LA13_N", "LA14_P", "LA14_N", "LA17_P_CC", "LA17_N_CC",
            "LA18_P_CC", "LA18_N_CC", "LA23_P", "LA23_N", "LA26_P", "LA26_N", "LA27_P", "LA27_N",
            "LA30_N", "LA31_P", "LA31_N", "LA32_P", "LA32_N", "LA33_P", "LA33_N"]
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


def column(items, sheet, x, y, dy=7.62):
    """items: list of (kind, value, net_left, net_right).  Places horizontal 2-pin parts in a column."""
    for i, (kind, value, a, b) in enumerate(items):
        {"R": R, "C": C, "FB": lambda v, a, b, s, p: FBEAD(a, b, s, p)}[kind](value, a, b, sheet, (x, y + i * dy))


# ================================================================= FMC sheet
def fmc_sheet():
    S = "fmc"
    lpc = json.load(open(os.path.join(HERE, "fmc_lpc.json")))
    inv = {v: k for k, v in FMC_MAP.items()}
    fixed = {"GND": "GND", "12P0V": "+12V", "3P3V": "+3V3", "VADJ": "VADJ", "3P3VAUX": "+3V3_AUX",
             "PRSNT_M2C_L": "GND", "GA0": "FMC_GA0", "GA1": "FMC_GA1", "SCL": "FMC_SCL", "SDA": "FMC_SDA",
             "TDI": "FMC_TDI_TDO", "TDO": "FMC_TDI_TDO"}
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
                nets[pin] = None   # unused: DP0, GBTCLK0, CLK0/1_M2C, PG_C2M, VREF_A_M2C, TCK, TMS, TRST_L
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
    P("J", "Connector_Generic:Conn_02x13_Odd_Even", "SPARE_IO_1V8",
      "Connector_PinHeader_2.54mm:PinHeader_2x13_P2.54mm_Vertical", nets, S, (330, 200))

    # mounting holes, plated, to GND
    for i in range(4):
        P("H", "Mechanical:MountingHole_Pad", "M2.5", "MountingHole:MountingHole_2.7mm_M2.5_Pad",
          {"1": "GND"}, S, (200 + i * 15, 250))


# ================================================================= Power sheet
def power_sheet():
    S = "power"
    # 12 V -> 5 V / 3 A buck for USB VBUS and HDMI +5V
    P("U", "Regulator_Switching:TPS62130", "TPS62130RGT", None,
      {"10": "+12V", "11": "+12V", "12": "+12V", "13": "BUCK_EN", "1": "BUCK_SW", "2": "BUCK_SW",
       "3": "BUCK_SW", "14": "+5V_BUCK", "5": "BUCK_FB", "4": None, "7": "GND", "8": "GND",
       "9": "BUCK_SS", "6": "GND", "15": "GND", "16": "GND", "17": "GND"},
      S, (80, 80), fields={"MPN": "TPS62130RGTR"})
    P("L", "Device:L", "2.2uH 4A", "Inductor_SMD:L_Vishay_IHLP-1616", {"1": "BUCK_SW", "2": "+5V_BUCK"},
      S, (150, 60), rot=90, fields={"MPN": "IHLP1616BZER2R2M11"})
    column([("C", "10uF 25V", "+12V", "GND"),
            ("C", "10uF 25V", "+12V", "GND"),
            ("C", "100nF", "+12V", "GND"),
            ("R", "100k", "+12V", "BUCK_EN"),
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


# ================================================================= HDMI sheet
def hdmi_sheet():
    S = "hdmi"
    nets = {"1": "TFP_DVDD", "12": "TFP_DVDD", "33": "TFP_DVDD", "18": "TFP_PVDD", "23": "TFP_TVDD",
            "29": "TFP_TVDD", "16": "GND", "48": "GND", "64": "GND", "17": "GND", "20": "GND", "26": "GND",
            "32": "GND", "65": "GND", "2": "HDMI_DE", "4": "HDMI_HSYNC", "5": "HDMI_VSYNC", "3": "TFP_VREF",
            "6": "GND", "7": "GND", "8": "GND", "9": "TFP_EDGE", "10": "TFP_PD_N", "11": "TFP_MSEN",
            "13": "TFP_ISEL", "14": "TFP_DSEL", "15": "TFP_BSEL", "19": "TFP_TFADJ", "34": "GND", "35": "GND",
            "49": None, "56": "HDMI_CLK_N", "57": "HDMI_CLK_P",
            "25": "TMDS_D0_P", "24": "TMDS_D0_N", "28": "TMDS_D1_P", "27": "TMDS_D1_N",
            "31": "TMDS_D2_P", "30": "TMDS_D2_N", "22": "TMDS_CK_P", "21": "TMDS_CK_N"}
    for i in range(12):
        nets[str(47 - i)] = f"HDMI_D{12 + i}"          # DATA12..23 = pins 47..36
    lo = [63, 62, 61, 60, 59, 58, 55, 54, 53, 52, 51, 50]  # DATA0..11
    for i, pin in enumerate(lo):
        nets[str(pin)] = f"HDMI_D{i}"
    P("U", "Video:TFP410PAP", "TFP410PAP", None, nets, S, (90, 110), fields={"MPN": "TFP410PAP"})

    # supplies: ferrite + 22uF + 10nF per pin (TI SLDS145 7.3)
    column([("FB", "", "+3V3", "TFP_DVDD"), ("C", "22uF", "TFP_DVDD", "GND"),
            ("C", "10nF", "TFP_DVDD", "GND"), ("C", "10nF", "TFP_DVDD", "GND"), ("C", "10nF", "TFP_DVDD", "GND"),
            ("FB", "", "+3V3", "TFP_PVDD"), ("C", "22uF", "TFP_PVDD", "GND"),
            ("C", "10nF", "TFP_PVDD", "GND"), ("C", "10nF", "TFP_PVDD", "GND"), ("C", "10nF", "TFP_PVDD", "GND"),
            ("FB", "", "+3V3", "TFP_TVDD"), ("C", "22uF", "TFP_TVDD", "GND"),
            ("C", "10nF", "TFP_TVDD", "GND"), ("C", "10nF", "TFP_TVDD", "GND")], S, 30, 200)
    for n in ["TFP_DVDD", "TFP_PVDD", "TFP_TVDD"]:
        pass
    # straps (ISEL=0 strap mode, BSEL=1 24-bit, EDGE=1 rising, DSEL=1 differential clock)
    column([("R", "1.1k 1%", "VADJ", "TFP_VREF"), ("R", "1.0k 1%", "TFP_VREF", "GND"),
            ("C", "100nF", "TFP_VREF", "GND"),
            ("R", "10k", "TFP_DVDD", "TFP_EDGE"), ("R", "10k", "TFP_DVDD", "TFP_BSEL"),
            ("R", "10k", "TFP_DVDD", "TFP_DSEL"), ("R", "10k", "TFP_ISEL", "GND"),
            ("R", "4.7k", "TFP_DVDD", "TFP_MSEN"), ("R", "510R 1%", "TFP_TVDD", "TFP_TFADJ")], S, 110, 200)

    # PD: 1.8 V FPGA -> 3.3 V LVTTL (TFP410 VIH = 0.7*DVDD)
    # SC-70 (DCK) rather than SOT-23: the board has no room for the larger package beside the TMDS lanes
    P("U", "Logic_LevelTranslator:SN74LVC1T45DCK", "SN74LVC1T45DCK", None,
      {"1": "VADJ", "2": "GND", "3": "HDMI_PD_N", "4": "TFP_PD_N", "5": "VADJ", "6": "+3V3"}, S, (200, 60))
    column([("R", "100k", "HDMI_PD_N", "GND"), ("C", "100nF", "VADJ", "GND"), ("C", "100nF", "+3V3", "GND")],
           S, 200, 80)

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

    # DDC 5 V <-> 1.8 V
    # TI PCA9306DCUR, VSSOP-8 2.3x2 mm (same pinout as the SO-8), small enough to sit beside the TMDS lanes
    P("U", "Interface:PCA9306", "PCA9306DCUR", "Package_SO:VSSOP-8_2.3x2mm_P0.5mm",
      {"1": "GND", "2": "VADJ", "3": "HDMI_SCL", "4": "HDMI_SDA", "5": "DDC_SDA_5V", "6": "DDC_SCL_5V",
       "7": "PCA_VREF2", "8": "PCA_VREF2"}, S, (200, 190))
    column([("R", "200k", "HDMI_5V", "PCA_VREF2"), ("C", "100nF", "PCA_VREF2", "GND"),
            ("R", "2.2k", "VADJ", "HDMI_SCL"), ("R", "2.2k", "VADJ", "HDMI_SDA"),
            ("R", "1.8k", "HDMI_5V", "DDC_SCL_5V"), ("R", "1.8k", "HDMI_5V", "DDC_SDA_5V")], S, 200, 215)
    P("U", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", None,
      {"1": "DDC_SCL_5V", "6": "DDC_SCL_5V", "3": "DDC_SDA_5V", "4": "DDC_SDA_5V", "2": "GND", "5": "HDMI_5V"},
      S, (370, 190))
    P("#FLG", "power:PWR_FLAG", "PWR_FLAG", None, {"1": "PCA_VREF2"}, S, (250, 260))

    # HPD 5 V -> 1.8 V (DIR low = B to A)
    P("U", "Logic_LevelTranslator:SN74LVC1T45DBV", "SN74LVC1T45DBV", None,
      {"1": "VADJ", "2": "GND", "3": "HDMI_HPD", "4": "HPD_5V_R", "5": "GND", "6": "+5V"}, S, (370, 260))
    column([("R", "1k", "HPD_5V", "HPD_5V_R"), ("R", "100k", "HPD_5V", "GND"),
            ("C", "100nF", "VADJ", "GND"), ("C", "100nF", "+5V", "GND")], S, 370, 285)
    for n in ["TFP_DVDD", "TFP_PVDD", "TFP_TVDD"]:
        P("#FLG", "power:PWR_FLAG", "PWR_FLAG", None, {"1": n}, S, (30 + 25 * ["TFP_DVDD", "TFP_PVDD", "TFP_TVDD"].index(n), 320))


# ================================================================= Audio sheet
def audio_sheet():
    S = "audio"
    P("U", "Audio:PCM5102A", "PCM5102A", None,
      {"1": "AUD_3V3", "2": "DAC_CAPP", "3": "GND", "4": "DAC_CAPM", "5": "DAC_VNEG", "6": "DAC_OUTL",
       "7": "DAC_OUTR", "8": "AUD_3V3", "9": "GND", "10": "GND", "11": "GND", "12": "GND",
       "13": "I2S_BCK", "14": "I2S_DIN", "15": "I2S_LRCK", "16": "GND", "17": "AUDIO_EN",
       "18": "VADJ", "19": "GND", "20": "VADJ"}, S, (70, 80), fields={"MPN": "PCM5102APWR"})
    column([("FB", "", "+3V3", "AUD_3V3"), ("C", "10uF", "AUD_3V3", "GND"),
            ("C", "100nF", "AUD_3V3", "GND"), ("C", "100nF", "AUD_3V3", "GND"),
            ("C", "100nF", "VADJ", "GND"), ("C", "1uF", "VADJ", "GND"),
            ("C", "2.2uF", "DAC_CAPP", "DAC_CAPM"), ("C", "2.2uF", "DAC_VNEG", "GND"),
            ("R", "100k", "AUDIO_EN", "GND")], S, 30, 140)
    # output filter (470R/2.2nF per TI), then 33k into the amp's 26.4k R_IN (-6 dB) ~ 0.44x
    column([("R", "470R", "DAC_OUTL", "DAC_LF"), ("C", "2.2nF", "DAC_LF", "GND"),
            ("R", "33k", "DAC_LF", "AMP_INL_AC"), ("C", "1uF", "AMP_INL_AC", "AMP_INL"),
            ("R", "470R", "DAC_OUTR", "DAC_RF"), ("C", "2.2nF", "DAC_RF", "GND"),
            ("R", "33k", "DAC_RF", "AMP_INR_AC"), ("C", "1uF", "AMP_INR_AC", "AMP_INR")], S, 130, 140)
    P("U", "Amplifier_Audio:TPA6132A2RTE", "TPA6132A2RTE", None,
      {"1": "AMP_INL", "2": "GND", "3": "GND", "4": "AMP_INR", "5": "HP_R", "6": "GND", "7": "GND",
       "8": "AMP_HPVSS", "9": "AMP_CPN", "10": "GND", "11": "AMP_CPP", "12": "AMP_HPVDD", "13": "AUDIO_EN",
       "14": "AUD_3V3", "15": "GND", "16": "HP_L", "17": "GND"}, S, (200, 80), fields={"MPN": "TPA6132A2RTER"})
    column([("C", "2.2uF", "AUD_3V3", "GND"), ("C", "1uF", "AMP_CPP", "AMP_CPN"),
            ("C", "2.2uF", "AMP_HPVDD", "GND"), ("C", "2.2uF", "AMP_HPVSS", "GND")], S, 230, 140)
    P("J", "Connector_Audio:AudioJack3", "PHONES", "Connector_Audio:Jack_3.5mm_CUI_SJ-3523-SMT_Horizontal",
      {"T": "HP_L", "R": "HP_R", "S": "GND"}, S, (290, 80), fields={"MPN": "CUI SJ-3523-SMT-TR"})
    for k, n in enumerate(["AUD_3V3", "AMP_HPVDD", "AMP_HPVSS"]):
        P("#FLG", "power:PWR_FLAG", "PWR_FLAG", None, {"1": n}, S, (300 + 20 * k, 140))


# ================================================================= USB sheet
def usb_sheet():
    S = "usb"
    P("X", "Oscillator:ASE-xxxMHz", "ASE-12.000MHz", None,
      {"1": "+3V3", "2": "GND", "3": "USB_CLK12", "4": "+3V3"}, S, (40, 60), fields={"MPN": "ASE-12.000MHZ-LC-T"})
    column([("C", "100nF", "+3V3", "GND"), ("R", "33R", "USB_CLK12", "USB_XI0"), ("R", "33R", "USB_CLK12", "USB_XI1"),
            ("R", "10k", "VADJ", "USB_RES_N"), ("R", "10k", "VADJ", "USB_SS0_N"), ("R", "10k", "VADJ", "USB_SS1_N"),
            ("R", "10k", "VADJ", "USB_INT0"), ("R", "10k", "VADJ", "USB_INT1"),
            ("R", "100k", "VADJ", "USB0_FLT_N"), ("R", "100k", "VADJ", "USB1_FLT_N")], S, 40, 90)
    usbpins = {}
    for i in range(2):
        x0 = 140 + i * 170
        n = {"2": "VADJ", "3": "GND", "19": "GND", "23": "+3V3", "24": f"USB_XI{i}", "25": None,
             "13": "USB_SCLK", "14": f"USB_SS{i}_N", "15": "USB_MISO", "16": "USB_MOSI", "17": None,
             "18": f"USB_INT{i}", "12": "USB_RES_N", "20": f"USB{i}_DM_IC", "21": f"USB{i}_DP_IC",
             "22": f"VBUS{i}", "26": f"USB{i}_FLT_N"}
        for p in [27, 28, 29, 30, 31, 32, 1]:
            n[str(p)] = None   # GPIN1..7 (internal pull-ups)
        for p in range(4, 12):
            n[str(p)] = None   # GPOUT0..7
        P("U", "fmc_io:MAX3421E", "MAX3421EEHJ+", "Package_QFP:TQFP-32_7x7mm_P0.8mm", n, S, (x0, 70),
          fields={"MPN": "MAX3421EEHJ+"})
        column([("C", "1uF", "+3V3", "GND"), ("C", "100nF", "+3V3", "GND"), ("C", "100nF", "VADJ", "GND"),
                ("C", "1uF", f"VBUS{i}", "GND"),
                ("R", "33R 1%", f"USB{i}_DP_IC", f"USB{i}_DP"), ("R", "33R 1%", f"USB{i}_DM_IC", f"USB{i}_DM")],
               S, x0, 130)
        P("U", "Power_Management:TPS2051CDBV", "TPS2051CDBV", None,
          {"5": "+5V", "4": "+5V", "1": f"VBUS{i}", "2": "GND", "3": f"USB{i}_FLT_N"}, S, (x0 + 60, 140))
        column([("C", "100nF", "+5V", "GND"), ("C", "100uF 6.3V", f"VBUS{i}", "GND"),
                ("C", "100nF", f"VBUS{i}", "GND")], S, x0 + 60, 165)
        P("U", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", None,
          {"1": f"USB{i}_DP", "6": f"USB{i}_DP", "3": f"USB{i}_DM", "4": f"USB{i}_DM", "2": "GND", "5": f"VBUS{i}"},
          S, (x0 + 60, 210))
    P("J", "Connector:USB_A_Stacked", "USB_A_x2", "Connector_USB:USB_A_Wuerth_61400826021_Horizontal_Stacked",
      {"1": "VBUS0", "2": "USB0_DM", "3": "USB0_DP", "4": "GND", "5": "VBUS1", "6": "USB1_DM", "7": "USB1_DP",
       "8": "GND", "SH": "GND"}, S, (500, 80), fields={"MPN": "Wurth 61400826021"})


def build():
    PARTS.clear()
    fmc_sheet(); power_sheet(); hdmi_sheet(); audio_sheet(); usb_sheet()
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
    ("hdmi", "HDMI / DVI output (TFP410)", "A2"),
    ("audio", "Stereo audio output (PCM5102A + TPA6132A2)", "A4"),
    ("usb", "2x USB host (MAX3421E)", "A2"),
]
