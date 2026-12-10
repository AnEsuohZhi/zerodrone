"""
hw_a 符号库生成器（供 gen_sch_hw_a.py 使用）。

设计原则
--------
1. **不依赖 KiCad 官方库的运行时解析**：所有符号都在这里显式定义，
   引脚编号逐个对照数据手册，避免 ``extends`` 派生符号带来的展平问题。
2. 引脚坐标与 .kicad_sym 里完全一致，原理图生成器用同一份数据算 stub/标签位置。
3. 库坐标：+y 向上（KiCad 符号编辑器约定）；页面坐标 +y 向下，实例化时由生成器翻转。
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ---------------------------------------------------------------- 几何工具

PITCH = 2.54
PIN_LEN = 2.54


@dataclass
class Pin:
    num: str
    name: str
    etype: str
    x: float
    y: float
    angle: int
    length: float = PIN_LEN

    @property
    def out_page(self) -> tuple[float, float]:
        """页面上从引脚连接点指向外部的单位向量（页面 y 向下）。"""
        return {0: (-1.0, 0.0), 90: (0.0, -1.0), 180: (1.0, 0.0), 270: (0.0, 1.0)}[
            self.angle % 360
        ]


def _line(x1, y1, x2, y2, width=0.254):
    return (f"(polyline (pts (xy {x1:g} {y1:g}) (xy {x2:g} {y2:g})) "
            f"(stroke (width {width:g}) (type default)) (fill (type none)))")


def _rect(w, h, fill="none", width=0.254):
    return (f"(rectangle (start {-w / 2:g} {h / 2:g}) (end {w / 2:g} {-h / 2:g}) "
            f"(stroke (width {width:g}) (type default)) (fill (type {fill})))")


def _circle(x, y, r, fill="none"):
    return (f"(circle (center {x:g} {y:g}) (radius {r:g}) "
            f"(stroke (width 0.254) (type default)) (fill (type {fill})))")


def side_pins(items, side, w, h, length=PIN_LEN):
    """items: [(num, name, etype), ...]；按给定顺序沿该边等距排布。"""
    n = len(items)
    span = (n - 1) * PITCH
    out: list[Pin] = []
    for i, (num, name, etype) in enumerate(items):
        t = -span / 2 + i * PITCH
        if side == "left":
            out.append(Pin(num, name, etype, -w / 2 - length, t, 0, length))
        elif side == "right":
            out.append(Pin(num, name, etype, w / 2 + length, -t, 180, length))
        elif side == "top":
            out.append(Pin(num, name, etype, t, h / 2 + length, 270, length))
        elif side == "bottom":
            out.append(Pin(num, name, etype, t, -h / 2 - length, 90, length))
        else:
            raise ValueError(side)
    return out


@dataclass
class Sym:
    name: str                 # hw_a 库内名字
    ref_prefix: str
    default_value: str
    footprint: str
    pins: list[Pin]
    w: float
    h: float
    graphics: str = ""
    power: bool = False
    hide_pin_numbers: bool = True
    pin_name_offset: float = 0.508
    datasheet: str = ""
    description: str = ""
    value_at: tuple[float, float] = (0, 0)

    def pin(self, num: str) -> Pin:
        for p in self.pins:
            if p.num == str(num):
                return p
        raise KeyError(f"{self.name}: 没有引脚 {num}")

    # ------------------------------------------------------------ 导出
    def sexpr(self) -> str:
        lib_id = f"hw_a:{self.name}"
        head = [f'(symbol "{lib_id}"']
        if self.power:
            head.append("(power global)")
        if self.hide_pin_numbers:
            head.append("(pin_numbers (hide yes))")
        head.append(f"(pin_names (offset {self.pin_name_offset:g}))")
        head += [
            "(exclude_from_sim no)",
            f"(in_bom {'no' if self.power else 'yes'})",
            "(on_board yes)",
            "(in_pos_files yes)",
            "(duplicate_pin_numbers_are_jumpers no)",
        ]
        props = [
            ("Reference", self.ref_prefix, 0, self.h / 2 + 3.81, True),
            ("Value", self.default_value, self.value_at[0], self.value_at[1], False),
            ("Footprint", self.footprint, 0, 0, True),
            ("Datasheet", self.datasheet, 0, 0, True),
            ("Description", self.description, 0, 0, True),
        ]
        for key, val, px, py, hide in props:
            h = "(hide yes)" if hide else ""
            head.append(
                f'(property "{key}" "{val}" (at {px:g} {py:g} 0) '
                f"(show_name no) (do_not_autoplace no) {h} "
                f"(effects (font (size 1.27 1.27))))"
            )
        body = [f'(symbol "{self.name}_0_1"', self.graphics or _rect(self.w, self.h), ")"]
        pins = [f'(symbol "{self.name}_1_1"']
        for p in self.pins:
            # 注意：KiCad 的 pin 语法里没有 (hide yes)；电源符号用 angle 90 + length 0 即可
            pins.append(
                f'(pin {p.etype} line (at {p.x:g} {p.y:g} {p.angle}) (length {p.length:g}) '
                f'(name "{p.name}" (effects (font (size 1.27 1.27)))) '
                f'(number "{p.num}" (effects (font (size 1.27 1.27)))))'
            )
        pins.append(")")
        return "\n\t".join([*head, *body, *pins, "(embedded_fonts no)", ")"])


# ---------------------------------------------------------------- 通用符号

def _r_symbol():
    g = _rect(2.032, 5.08, width=0.2032)
    return Sym("R", "R", "R", "Resistor_SMD:R_0402_1005Metric",
               [Pin("1", "", "passive", 0, 3.81, 270, 1.27),
                Pin("2", "", "passive", 0, -3.81, 90, 1.27)],
               2.032, 5.08, g, value_at=(1.27, 0))


def _c_symbol(polarized=False):
    g = _line(-2.032, 0.762, 2.032, 0.762, 0.508)
    if polarized:
        g += _line(-2.032, -0.762, 2.032, -0.762, 0.508)
        g += "(arc (start 1.905 -2.032) (mid 0 -1.27) (end -1.905 -2.032) " \
             "(stroke (width 0.3) (type default)) (fill (type none)))"
        g += "(polyline (pts (xy -1.397 2.159) (xy -1.397 1.016)) (stroke (width 0.3) (type default)) (fill (type none)))" \
             "(polyline (pts (xy -1.905 1.588) (xy -0.889 1.588)) (stroke (width 0.3) (type default)) (fill (type none)))"
    else:
        g = _line(-2.032, 0.762, 2.032, 0.762, 0.508) + _line(-2.032, -0.762, 2.032, -0.762, 0.508)
    return Sym("CP" if polarized else "C", "C", "C", "Capacitor_SMD:C_0402_1005Metric",
               [Pin("1", "", "passive", 0, 3.81, 270, 2.794),
                Pin("2", "", "passive", 0, -3.81, 90, 2.794)],
               4.064, 3.81, g, value_at=(1.905, 0))


def _l_symbol():
    g = "".join(_circle(0, y, 0.635, "none") for y in (2.54, 1.27, 0, -1.27, -2.54))
    return Sym("L", "L", "L", "Inductor_SMD:L_0805_2012Metric",
               [Pin("1", "", "passive", 0, 3.81, 270, 1.27),
                Pin("2", "", "passive", 0, -3.81, 90, 1.27)],
               1.27, 6.35, g, value_at=(1.905, 0))


def _diode_symbol(name="D", value="D", fp="Diode_SMD:D_SOD-123", tvS=False):
    if tvS:
        g = _line(-3.81, 0, -1.905, 0) + _line(1.905, 0, 3.81, 0)
        g += ("(polyline (pts (xy -1.905 1.905) (xy -1.905 -1.905)) "
              "(stroke (width 0.254) (type default)) (fill (type none)))")
        g += ("(polyline (pts (xy 1.905 1.905) (xy 1.905 -1.905)) "
              "(stroke (width 0.254) (type default)) (fill (type none)))")
        g += ("(polyline (pts (xy -0.635 1.27) (xy 0.635 -1.27)) "
              "(stroke (width 0.254) (type default)) (fill (type none)))")
        g += ("(polyline (pts (xy -0.635 -1.27) (xy 0.635 1.27)) "
              "(stroke (width 0.254) (type default)) (fill (type none)))")
    else:
        g = _line(-3.81, 0, 3.81, 0)
        g += ("(polyline (pts (xy 1.905 1.27) (xy 1.905 -1.27) (xy 1.905 0)) "
              "(stroke (width 0.254) (type default)) (fill (type none)))")
    return Sym(name, "D", value, fp,
               [Pin("1", "A1" if tvS else "A", "passive", -3.81, 0, 0),
                Pin("2", "A2" if tvS else "K", "passive", 3.81, 0, 180)],
               7.62, 3.81, g, value_at=(0, 2.54))


def _led_symbol():
    g = _line(-3.81, 0, 3.81, 0)
    g += ("(polyline (pts (xy -1.905 1.27) (xy -1.905 -1.27) (xy -1.905 0)) "
          "(stroke (width 0.254) (type default)) (fill (type none)))")
    g += ("(polyline (pts (xy 1.905 1.905) (xy 1.905 -1.905)) "
          "(stroke (width 0.254) (type default)) (fill (type none)))")
    g += ("(polyline (pts (xy 0.762 2.54) (xy 2.286 2.54) (xy 1.524 1.27)) "
          "(stroke (width 0.254) (type default)) (fill (type none)))")
    g += ("(polyline (pts (xy 2.286 3.81) (xy 3.81 3.81) (xy 3.048 2.54)) "
          "(stroke (width 0.254) (type default)) (fill (type none)))")
    return Sym("LED", "D", "LED", "LED_SMD:LED_0603_1608Metric",
               [Pin("1", "K", "passive", -3.81, 0, 0),
                Pin("2", "A", "passive", 3.81, 0, 180)],
               7.62, 3.81, g, value_at=(0, 5.08))


def _crystal_symbol():
    g = _line(-3.81, 0, -1.905, 0) + _line(1.905, 0, 3.81, 0)
    g += _rect(2.54, 5.08, width=0.508)
    g += _line(-1.905, 2.54, -1.905, -2.54, 0.508) + _line(1.905, 2.54, 1.905, -2.54, 0.508)
    return Sym("Crystal", "Y", "25MHz", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
               [Pin("1", "1", "passive", -3.81, 0, 0),
                Pin("2", "2", "passive", 3.81, 0, 180)],
               7.62, 5.08, g, value_at=(0, 4.445))


def _sw_symbol():
    g = _line(-2.54, 0, -0.762, 0) + _line(0.762, 0, 2.54, 0)
    g += _circle(-0.762, 0, 0.508) + _circle(0.762, 0, 0.508)
    g += _line(-0.508, 1.905, 1.524, 1.905, 0.254)
    return Sym("SW_Push", "SW", "BOOT0", "Button_Switch_SMD:SW_SPST_PTS645Sx43SMTR92",
               [Pin("1", "1", "passive", -2.54, 0, 0),
                Pin("2", "2", "passive", 2.54, 0, 180)],
               5.08, 3.81, g, value_at=(0, 3.175))


def _conn_symbol(n, name=None):
    name = name or f"Conn_01x{n:02d}"
    h = n * PITCH + 2.54
    pins = side_pins([(str(i + 1), str(i + 1), "passive") for i in range(n)], "left", 5.08, h)
    g = _rect(5.08, h) + "".join(
        _line(-2.54, p.y, -2.54 + 1.27, p.y, 0.2032) for p in pins)
    return Sym(name, "J", name, "hw_a:Pad_Row_%dx1.6mm" % n,
               pins, 5.08, h, g, value_at=(0, h / 2 + 2.54))


def _nettie_symbol():
    g = _line(-2.54, 0, 2.54, 0, 0.508) + _circle(0, 0, 0.381, "outline")
    return Sym("NetTie_2", "NT", "NetTie_2", "hw_a:NetTie_2",
               [Pin("1", "1", "passive", -2.54, 0, 0),
                Pin("2", "2", "passive", 2.54, 0, 180)],
               5.08, 1.27, g, value_at=(0, 2.54))


def _power_symbol(net: str):
    if net in ("PGND", "AGND"):
        g = _line(0, 0, 0, -1.27) + ("(polyline (pts (xy -1.905 -1.27) (xy 1.905 -1.27) "
                                     "(xy 0 -3.175) (xy -1.905 -1.27)) "
                                     "(stroke (width 0.254) (type default)) (fill (type none)))")
    else:
        g = _line(0, 0, 0, 1.27) + ("(polyline (pts (xy -1.27 1.27) (xy 0 2.54) (xy 1.27 1.27)) "
                                    "(stroke (width 0.254) (type default)) (fill (type none)))")
    s = Sym(net, "#PWR" if net != "PWR_FLAG" else "#FLG", net,
            "", [Pin("1", "" if net == "PWR_FLAG" else net,
                     "power_in" if net != "PWR_FLAG" else "power_out", 0, 0, 90, 0)],
            2.54, 2.54, g, power=True, hide_pin_numbers=True,
            value_at=(0, -3.81 if net in ("PGND", "AGND") else 3.81),
            description=f"Power symbol creates a global label with name {net}")
    if net == "PWR_FLAG":
        s.graphics = _line(0, 0, 0, 1.27) + ("(polyline (pts (xy 0 1.27) (xy -1.27 2.54) "
                                             "(xy 1.27 2.54) (xy 0 1.27)) "
                                             "(stroke (width 0.254) (type default)) (fill (type none)))")
        s.value_at = (0, 4.445)
    return s


# ---------------------------------------------------------------- 器件符号

def _mcu_symbol(pin_table):
    """pin_table: [(num, name, etype), ...] 1..100"""
    W = H = 68.58          # 27 x 2.54：保证半宽是 1.27 的整数倍，引脚落在 50mil 栅格
    idx = {n: (n, name, et) for n, name, et in pin_table}
    left = [idx[str(i)] for i in range(1, 26)]
    bottom = [idx[str(i)] for i in range(26, 51)]
    right = [idx[str(i)] for i in range(51, 76)][::-1]
    top = [idx[str(i)] for i in range(76, 101)][::-1]
    pins = (side_pins(left, "left", W, H) + side_pins(bottom, "bottom", W, H)
            + side_pins(right, "right", W, H) + side_pins(top, "top", W, H))
    g = _rect(W, H, width=0.381)
    g += _rect(W - 1.27, H - 1.27, width=0.127)
    return Sym("STM32H743VITx", "U", "STM32H743VIT6",
               "Package_QFP:LQFP-100_14x14mm_P0.5mm", pins, W, H, g,
               pin_name_offset=1.016, value_at=(0, H / 2 + 6.35),
               datasheet="https://www.st.com/resource/en/datasheet/stm32h743vi.pdf",
               description="ARM Cortex-M7 MCU, 2MB flash, 1MB RAM, 480MHz, LQFP-100")


DRV_PINS = [
    ("1", "NC", "no_connect"),
    ("2", "AGND", "power_in"),
    ("3", "FB_BK", "input"),
    ("4", "GND_BK", "power_in"),
    ("5", "SW_BK", "passive"),
    ("6", "CPL", "passive"),
    ("7", "CPH", "passive"),
    ("8", "CP", "passive"),
    ("9", "VM", "power_in"),
    ("10", "VM", "power_in"),
    ("11", "VM", "power_in"),
    ("12", "PGND", "power_in"),
    ("13", "OUTA", "passive"),
    ("14", "OUTA", "passive"),
    ("15", "PGND", "power_in"),
    ("16", "OUTB", "passive"),
    ("17", "OUTB", "passive"),
    ("18", "PGND", "power_in"),
    ("19", "OUTC", "passive"),
    ("20", "OUTC", "passive"),
    ("21", "DRVOFF", "input"),
    ("22", "nFAULT", "open_collector"),
    ("23", "nSLEEP", "input"),
    ("24", "NC", "no_connect"),
    ("25", "AVDD", "power_out"),
    ("26", "AGND", "power_in"),
    ("27", "INHA", "input"),
    ("28", "INLA", "input"),
    ("29", "INHB", "input"),
    ("30", "INLB", "input"),
    ("31", "INHC", "input"),
    ("32", "INLC", "input"),
    ("33", "SDO", "tri_state"),
    ("34", "SDI", "input"),
    ("35", "SCLK", "input"),
    ("36", "nSCS", "input"),
    ("37", "VREF/ILIM", "power_in"),
    ("38", "SOC", "output"),
    ("39", "SOB", "output"),
    ("40", "SOA", "output"),
    ("41", "PAD", "passive"),
]


def _drv_symbol():
    W, H = 38.1, 40.64
    idx = {n: (n, nm, et) for n, nm, et in DRV_PINS}
    left = [idx[str(i)] for i in range(1, 14)] + [idx["41"]]
    bottom = [idx[str(i)] for i in range(14, 27)]
    right = [idx[str(i)] for i in range(27, 41)][::-1]
    pins = (side_pins(left, "left", W, H) + side_pins(bottom, "bottom", W, H)
            + side_pins(right, "right", W, H))
    g = _rect(W, H, width=0.381)
    g += _rect(W - 1.27, H - 1.27, width=0.127)
    return Sym("DRV8316R", "U", "DRV8316RRGFR",
               "hw_a:DRV8316R_RGF_VQFN-40_5x7mm_P0.5mm_EP3.6x5.6mm",
               pins, W, H, g, pin_name_offset=0.762, value_at=(0, H / 2 + 6.35),
               datasheet="https://www.ti.com/lit/ds/symlink/drv8316.pdf",
               description="3-phase 40V 8A driver with integrated FETs and CSA, SPI, VQFN-40")


def _icm_symbol():
    left = [("1", "AP_SDO/AD0", "bidirectional"), ("2", "RESV", "no_connect"),
            ("3", "RESV", "no_connect"), ("4", "INT1", "output"),
            ("5", "VDDIO", "power_in"), ("6", "GND", "power_in"),
            ("7", "RESV_GND", "power_in")]
    right = [("8", "VDD", "power_in"), ("9", "INT2/FSYNC", "bidirectional"),
             ("10", "RESV", "no_connect"), ("11", "RESV", "no_connect"),
             ("12", "AP_CS", "input"), ("13", "AP_SCLK", "input"),
             ("14", "AP_SDIO", "bidirectional")]
    W, H = 20.32, 20.32
    pins = side_pins(left, "left", W, H) + side_pins(right[::-1], "right", W, H)
    g = _rect(W, H, width=0.381)
    return Sym("ICM-42688-P", "U", "ICM-42688-P", "hw_a:InvenSense_ICM-42688-P_LGA-14_2.5x3mm_P0.5mm",
               pins, W, H, g, pin_name_offset=0.762, value_at=(0, H / 2 + 6.35),
               datasheet="https://product.tdk.com/system/files/dam/doc/product/sensor/"
                         "mortion-inertial/imu/data_sheet/ds-000347-icm-42688-p-v1.6.pdf",
               description="6-axis IMU, 2.5x3mm LGA-14, SPI/I2C/I3C")


def _flash_symbol():
    left = [("1", "~{CS}", "input"), ("2", "DO/IO1", "bidirectional"),
            ("3", "~{WP}/IO2", "bidirectional"), ("4", "GND", "power_in")]
    right = [("5", "DI/IO0", "bidirectional"), ("6", "CLK", "input"),
             ("7", "~{HOLD}/IO3", "bidirectional"), ("8", "VCC", "power_in")]
    W, H = 17.78, 12.7
    pins = side_pins(left, "left", W, H) + side_pins(right[::-1], "right", W, H)
    g = _rect(W, H, width=0.381)
    return Sym("W25Q128JVS", "U", "W25Q128JVSIQ", "Package_SO:SOIC-8_5.3x5.3mm_P1.27mm",
               pins, W, H, g, pin_name_offset=0.762, value_at=(0, H / 2 + 6.35),
               datasheet="https://www.winbond.com/resource-files/w25q128jv_dtr%20revc%2003272018%20plus.pdf",
               description="128Mbit QSPI flash, SOIC-8")


def _tps54302_symbol():
    left = [("1", "GND", "power_in"), ("3", "VIN", "power_in"), ("5", "EN", "input")]
    right = [("2", "SW", "power_out"), ("4", "FB", "input"), ("6", "BOOT", "passive")]
    W, H = 17.78, 15.24
    pins = side_pins(left, "left", W, H) + side_pins(right[::-1], "right", W, H)
    g = _rect(W, H, width=0.381)
    return Sym("TPS54302", "U", "TPS54302DDCR", "Package_TO_SOT_SMD:SOT-23-6",
               pins, W, H, g, pin_name_offset=0.762, value_at=(0, H / 2 + 6.35),
               datasheet="https://www.ti.com/lit/ds/symlink/tps54302.pdf",
               description="3A 28V synchronous buck converter, SOT-23-6")


def _ldo_symbol(name, value, desc):
    left = [("1", "IN", "power_in"), ("3", "EN", "input"), ("4", "NC", "no_connect")]
    right = [("2", "GND", "power_in"), ("5", "OUT", "power_out")]
    W, H = 15.24, 12.7
    pins = side_pins(left, "left", W, H) + side_pins(right[::-1], "right", W, H)
    g = _rect(W, H, width=0.381)
    return Sym(name, "U", value, "Package_TO_SOT_SMD:SOT-23-5",
               pins, W, H, g, pin_name_offset=0.762, value_at=(0, H / 2 + 6.35),
               description=desc)


def _usb_c_symbol():
    left = [("A4", "VBUS", "power_in"), ("A9", "VBUS", "power_in"),
            ("B4", "VBUS", "power_in"), ("B9", "VBUS", "power_in"),
            ("A5", "CC1", "bidirectional"), ("A6", "D+", "bidirectional"),
            ("A7", "D-", "bidirectional"), ("A8", "SBU1", "bidirectional")]
    right = [("B5", "CC2", "bidirectional"), ("B6", "D+", "bidirectional"),
             ("B7", "D-", "bidirectional"), ("B8", "SBU2", "bidirectional")]
    bottom = [("A1", "GND", "power_in"), ("A12", "GND", "power_in"),
              ("B1", "GND", "power_in"), ("B12", "GND", "power_in"),
              ("SH", "SHIELD", "passive")]
    W, H = 33.02, 27.94
    pins = (side_pins(left, "left", W, H) + side_pins(right[::-1], "right", W, H)
            + side_pins(bottom, "bottom", W, H))
    g = _rect(W, H, width=0.381)
    g += _line(-W / 2, H / 2 - 2.54, W / 2, H / 2 - 2.54, 0.2032)
    return Sym("USB_C_16P", "J", "USB_C_Receptacle_USB2.0_16P",
               "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
               pins, W, H, g, pin_name_offset=0.762, value_at=(0, H / 2 + 6.35),
               datasheet="https://www.usb.org/sites/default/files/documents/usb_type-c.zip",
               description="USB 2.0 Type-C receptacle, 16 pin, SMD")


def _xt30_symbol():
    W, H = 15.24, 10.16
    pins = [Pin("1", "+", "passive", -W / 2 - PIN_LEN, 2.54, 0),
            Pin("2", "-", "passive", -W / 2 - PIN_LEN, -2.54, 0)]
    g = _rect(W, H, width=0.381)
    g += _circle(-2.54, 2.54, 1.27, "none") + _circle(-2.54, -2.54, 1.27, "none")
    return Sym("XT30", "J", "XT30PW-M", "hw_a:Pad_Power_2x",
               pins, W, H, g, value_at=(0, H / 2 + 6.35),
               description="Amass XT30PW-M power connector")


def _motor_symbol(n):
    h = 3 * PITCH + 2.54
    pins = side_pins([("1", "A", "passive"), ("2", "B", "passive"), ("3", "C", "passive")],
                     "left", 7.62, h)
    g = _rect(7.62, h) + "".join(_line(-3.81, p.y, -2.54, p.y, 0.2032) for p in pins)
    return Sym(f"Motor_{n}", "J", f"MOTOR{n}", "hw_a:Pad_Motor_3x1.6mm",
               pins, 7.62, h, g, value_at=(0, h / 2 + 5.08),
               description="3 x reinforced plated motor phase pad")


# ---------------------------------------------------------------- 组装

def build_library(pin_table):
    syms: list[Sym] = []
    syms.append(_r_symbol())
    syms.append(_c_symbol(False))
    syms.append(_c_symbol(True))
    syms.append(_l_symbol())
    syms.append(_diode_symbol("D", "D", "Diode_SMD:D_SOD-123"))
    syms.append(_diode_symbol("D_TVS", "SMBJ15CA", "Diode_SMD:D_SMB", tvS=True))
    syms.append(_led_symbol())
    syms.append(_crystal_symbol())
    syms.append(_sw_symbol())
    syms.append(_conn_symbol(2))
    syms.append(_conn_symbol(3))
    syms.append(_conn_symbol(4))
    syms.append(_conn_symbol(5))
    syms.append(_xt30_symbol())
    syms.append(_nettie_symbol())
    syms.append(_usb_c_symbol())
    syms.append(_tps54302_symbol())
    syms.append(_ldo_symbol("AP2112K-3.3", "AP2112K-3.3TRG1",
                            "600mA LDO 3.3V, SOT-23-5, digital rail"))
    syms.append(_ldo_symbol("TPS7A2033", "TPS7A2033PDBVR",
                            "300mA ultra-low-noise LDO 3.3V, SOT-23-5, analog rail"))
    syms.append(_flash_symbol())
    syms.append(_icm_symbol())
    syms.append(_drv_symbol())
    syms.append(_mcu_symbol(pin_table))
    for n in (1, 2, 3, 4):
        syms.append(_motor_symbol(n))
    for net in ("PGND", "AGND", "+5V", "+3V3_DIG", "+3V3_ANA", "VBAT", "VBUS_5V", "PWR_FLAG"):
        syms.append(_power_symbol(net))
    return syms
