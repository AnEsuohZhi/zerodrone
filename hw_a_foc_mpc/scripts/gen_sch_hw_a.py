"""
生成 hw_a 35x35mm 无感 FOC AIO 的原理图（KiCad 10）。

输出
----
  hw_a.kicad_sym             自包含符号库（DRV8316R / H743 / ICM-42688-P ...）
  board_35x35.kicad_sch      单页扁平原理图，全部互连用「引脚 stub + 网络标签」表达
  netlist_hw_a.csv           网络 → 引脚清单（便于人工核对，不参与 KiCad 流程）
  bom_hw_a.csv               物料清单（LCSC 列留空，需在立创商城核对后填写）

用法
----
  py -3 gen_sch_hw_a.py            # 生成
  py -3 gen_sch_hw_a.py --check    # 只做一致性检查

设计约定
--------
* 每颗 DRV8316R 工作在 3-PWM 模式：INHx = PWM，INLx = DRV_EN（高使能）。
* 电流采样三路全采：SOx -> 100R -> 1nF/AGND -> ADC。
* BUCK 不用但 SW_BK/FB_BK/GND_BK 不能悬空：22R + 1uF 必接，固件置 BUCK_DIS=1。
* AGND 与 PGND 在原理图上用 NetTie 单点汇合，PCB 上只允许这一个连接点。
"""

from __future__ import annotations

import argparse
import csv
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from hw_a_lib import PIN_LEN, PITCH, Sym, build_library

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LIB_OUT = ROOT / "hw_a.kicad_sym"
SCH_OUT = ROOT / "board_35x35.kicad_sch"
NETLIST_OUT = ROOT / "netlist_hw_a.csv"
BOM_OUT = ROOT / "bom_hw_a.csv"

NS = uuid.UUID("6f1d3c2a-8c1e-4f3b-9b6a-0d5c1e2f3a4b")
ROOT_UUID = str(uuid.uuid5(NS, "hw_a_root"))
PROJECT = "hw_a_foc_mpc"

POWER_NETS = ("PGND", "AGND", "+5V", "+3V3_DIG", "+3V3_ANA", "VBAT", "VBUS_5V")
STUB = 2.54
NC = "<NC>"          # 显式 no_connect 标记


def uid(*parts: str) -> str:
    return str(uuid.uuid5(NS, "/".join(parts)))


# ---------------------------------------------------------------- 元件表


@dataclass
class Comp:
    ref: str
    sym: Sym
    value: str
    fp: str
    nets: dict[str, str | None]     # pin -> net（None / 缺省 = 悬空）
    group: str
    mpn: str = ""
    note: str = ""
    dnp: bool = False


def cue(sym: Sym, ref: str, value: str, fp: str, nets: dict[str, str | None],
        group: str, mpn: str = "", note: str = "") -> Comp:
    return Comp(ref, sym, value, fp, nets, group, mpn, note)


def load_pin_table():
    rows = list(csv.reader((ROOT / "pinout_h743.csv").open(encoding="utf-8")))[1:]
    table = []
    for pin, name, func, af, _, _, _ in rows:
        if name in ("VSS", "VSSA"):
            etype = "power_in"
        elif name in ("VDD", "VDDA", "VREF+", "VBAT"):
            etype = "power_in"
        elif name == "VCAP":
            etype = "passive"
        elif name in ("NRST", "BOOT0", "PH0", "PH1"):
            etype = "input"
        else:
            etype = "bidirectional"
        table.append((pin, name, etype))
    return table, rows


# H743 引脚 -> 网络
MCU_FIXED = {
    "VSS": "PGND", "VSSA": "AGND",
    "VDD": "+3V3_DIG", "VBAT": "+3V3_DIG",
    "VDDA": "+3V3_ANA", "VREF+": "+3V3_ANA",
}


def mcu_nets(rows):
    nets: dict[str, str | None] = {}
    for pin, name, func, af, _, _, _ in rows:
        if name in MCU_FIXED:
            net = MCU_FIXED[name]
        elif name == "VCAP":
            net = "VCAP1" if pin == "48" else "VCAP2"
        elif func in ("reserved", "-", ""):
            net = NC
        elif func == "nFAULT":
            net = "DRV_FAULT"
        elif func.startswith("DRV_CS"):
            net = f"M{func[-1]}_nCS"
        elif func == "BOOT0":
            net = "BOOT0"
        elif func == "HSE_IN":
            net = "HSE_IN"
        elif func == "HSE_OUT":
            net = "HSE_OUT"
        elif func == "NRST":
            net = "NRST"
        elif func == "SWDIO":
            net = "SWDIO"
        elif func == "SWCLK":
            net = "SWCLK"
        elif func == "STATUS_LED":
            net = "LED_K"
        else:
            net = func
        nets[pin] = net
    return nets


def build_components(syms: dict[str, Sym], rows) -> list[Comp]:
    C = []
    g = "01 电源输入"

    # ---------------- 电源输入 / 保护 ----------------
    C += [
        cue(syms["XT30"], "J1", "XT30PW-M", syms["XT30"].footprint,
            {"1": "VBAT", "2": "PGND"}, g, "Amass XT30PW-M"),
        cue(syms["D_TVS"], "D1", "SMBJ15CA", syms["D_TVS"].footprint,
            {"1": "VBAT", "2": "PGND"}, g, "SMBJ15CA"),
        cue(syms["CP"], "C1", "470uF/25V", "Capacitor_SMD:CP_Elec_8x10",
            {"1": "VBAT", "2": "PGND"}, g, "25SVT470M 或同级固态"),
        cue(syms["C"], "C2", "10uF/25V", "Capacitor_SMD:C_1206_3216Metric",
            {"1": "VBAT", "2": "PGND"}, g),
        cue(syms["C"], "C3", "100nF/50V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "VBAT", "2": "PGND"}, g),
    ]

    # ---------------- 3S -> 5V ----------------
    g = "02 3S->5V Buck"
    C += [
        cue(syms["TPS54302"], "U2", "TPS54302DDCR", syms["TPS54302"].footprint,
            {"1": "PGND", "2": "SW_5V", "3": "VBAT", "4": "FB_5V",
             "5": "EN_5V", "6": "BOOT_5V"}, g, "TPS54302DDCR"),
        cue(syms["L"], "L1", "10uH/3A", "Inductor_SMD:L_6.3x6.3_H3",
            {"1": "SW_5V", "2": "+5V"}, g, "XAL6060-103"),
        cue(syms["C"], "C4", "100nF/25V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "BOOT_5V", "2": "SW_5V"}, g),
        cue(syms["C"], "C5", "22uF/25V", "Capacitor_SMD:C_1206_3216Metric",
            {"1": "+5V", "2": "PGND"}, g),
        cue(syms["C"], "C6", "22uF/25V", "Capacitor_SMD:C_1206_3216Metric",
            {"1": "+5V", "2": "PGND"}, g),
        cue(syms["C"], "C7", "100nF/25V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+5V", "2": "PGND"}, g),
        cue(syms["R"], "R1", "73.2k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "+5V", "2": "FB_5V"}, g),
        cue(syms["R"], "R2", "10k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "FB_5V", "2": "PGND"}, g),
        cue(syms["R"], "R3", "100k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "VBAT", "2": "EN_5V"}, g),
        cue(syms["R"], "R4", "22k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "EN_5V", "2": "PGND"}, g),
    ]

    # ---------------- 3V3 数字 / 模拟 ----------------
    g = "03 3V3 数字/模拟 LDO"
    C += [
        cue(syms["AP2112K-3.3"], "U3", "AP2112K-3.3TRG1", syms["AP2112K-3.3"].footprint,
            {"1": "+5V", "2": "PGND", "3": "+5V", "4": None, "5": "+3V3_DIG"}, g,
            "AP2112K-3.3TRG1"),
        cue(syms["C"], "C8", "1uF/10V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+5V", "2": "PGND"}, g),
        cue(syms["C"], "C9", "1uF/10V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+3V3_DIG", "2": "PGND"}, g),
        cue(syms["C"], "C10", "100nF/16V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+3V3_DIG", "2": "PGND"}, g),
        cue(syms["TPS7A2033"], "U4", "TPS7A2033PDBVR", syms["TPS7A2033"].footprint,
            {"1": "+5V", "2": "PGND", "3": "+5V", "4": None, "5": "+3V3_ANA"}, g,
            "TPS7A2033PDBVR"),
        cue(syms["C"], "C11", "1uF/10V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+5V", "2": "PGND"}, g),
        cue(syms["C"], "C12", "1uF/10V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+3V3_ANA", "2": "PGND"}, g),
        cue(syms["C"], "C13", "10nF/16V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+3V3_ANA", "2": "PGND"}, g),
    ]

    # ---------------- USB ----------------
    g = "04 USB Type-C"
    C += [
        cue(syms["USB_C_16P"], "J2", "USB_C_16P", syms["USB_C_16P"].footprint,
            {"A4": "VBUS_5V", "A9": "VBUS_5V", "B4": "VBUS_5V", "B9": "VBUS_5V",
             "A5": "USB_CC1", "A6": "USB_DP", "A7": "USB_DM", "A8": NC,
             "B5": "USB_CC2", "B6": "USB_DP", "B7": "USB_DM", "B8": NC,
             "A1": "PGND", "A12": "PGND", "B1": "PGND", "B12": "PGND",
             "SH": "PGND"}, g),
        cue(syms["R"], "R5", "5.1k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "USB_CC1", "2": "PGND"}, g),
        cue(syms["R"], "R6", "5.1k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "USB_CC2", "2": "PGND"}, g),
        cue(syms["D"], "D2", "SS14", "Diode_SMD:D_SMA",
            {"1": "VBUS_5V", "2": "+5V"}, g, "SS14"),
        cue(syms["C"], "C14", "4.7uF/10V", "Capacitor_SMD:C_0805_2012Metric",
            {"1": "VBUS_5V", "2": "PGND"}, g),
    ]

    # ---------------- MCU ----------------
    g = "05 STM32H743 最小系统"
    C += [cue(syms["STM32H743VITx"], "U1", "STM32H743VIT6",
              syms["STM32H743VITx"].footprint, mcu_nets(rows), g, "STM32H743VIT6")]
    C += [
        cue(syms["Crystal"], "Y1", "25MHz", syms["Crystal"].footprint,
            {"1": "HSE_IN", "2": "HSE_OUT"}, g, "X322525MOB4SI"),
        cue(syms["C"], "C15", "10pF/50V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "HSE_IN", "2": "PGND"}, g),
        cue(syms["C"], "C16", "10pF/50V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "HSE_OUT", "2": "PGND"}, g),
        cue(syms["R"], "R7", "10k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "NRST", "2": "+3V3_DIG"}, g),
        cue(syms["C"], "C17", "100nF/16V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "NRST", "2": "PGND"}, g),
        cue(syms["SW_Push"], "SW1", "BOOT0", syms["SW_Push"].footprint,
            {"1": "BOOT0", "2": "+3V3_DIG"}, g),
        cue(syms["R"], "R8", "10k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "BOOT0", "2": "PGND"}, g),
        cue(syms["C"], "C18", "2.2uF/10V", "Capacitor_SMD:C_0603_1608Metric",
            {"1": "VCAP1", "2": "PGND"}, g),
        cue(syms["C"], "C19", "2.2uF/10V", "Capacitor_SMD:C_0603_1608Metric",
            {"1": "VCAP2", "2": "PGND"}, g),
    ]
    for i, ref in enumerate(("C20", "C21", "C22", "C23")):
        C.append(cue(syms["C"], ref, "100nF/16V", "Capacitor_SMD:C_0402_1005Metric",
                     {"1": "+3V3_DIG", "2": "PGND"}, g))
    C += [
        cue(syms["C"], "C24", "4.7uF/10V", "Capacitor_SMD:C_0805_2012Metric",
            {"1": "+3V3_DIG", "2": "PGND"}, g),
        cue(syms["C"], "C25", "1uF/10V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+3V3_ANA", "2": "AGND"}, g),
        cue(syms["C"], "C26", "10nF/16V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+3V3_ANA", "2": "AGND"}, g),
        cue(syms["C"], "C27", "1uF/10V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+3V3_ANA", "2": "AGND"}, g),
        cue(syms["C"], "C28", "100nF/16V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+3V3_ANA", "2": "AGND"}, g),
        cue(syms["R"], "R9", "1k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "LED_A", "2": "+3V3_DIG"}, g),
        cue(syms["LED"], "D3", "LED_GREEN", "LED_SMD:LED_0603_1608Metric",
            {"1": "LED_K", "2": "LED_A"}, g),
    ]

    # ---------------- IMU / Flash ----------------
    g = "06 IMU + QSPI Flash"
    C += [
        cue(syms["ICM-42688-P"], "U5", "ICM-42688-P", syms["ICM-42688-P"].footprint,
            {"1": "SPI1_MISO", "2": None, "3": None, "4": "IMU_INT",
             "5": "+3V3_DIG", "6": "AGND", "7": "AGND",
             "8": "+3V3_ANA", "9": NC, "10": None, "11": None,
             "12": "IMU_CS", "13": "SPI1_SCK", "14": "SPI1_MOSI"}, g,
            "ICM-42688-P（9 脚 INT2 未用：push-pull 输出不能接地，打 NC）"),
        cue(syms["C"], "C29", "100nF/16V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+3V3_ANA", "2": "AGND"}, g),
        cue(syms["C"], "C30", "2.2uF/10V", "Capacitor_SMD:C_0603_1608Metric",
            {"1": "+3V3_ANA", "2": "AGND"}, g),
        cue(syms["C"], "C31", "10nF/16V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+3V3_DIG", "2": "AGND"}, g),
        cue(syms["W25Q128JVS"], "U6", "W25Q128JVSIQ", syms["W25Q128JVS"].footprint,
            {"1": "QSPI_NCS", "2": "QSPI_IO1", "3": "QSPI_IO2", "4": "PGND",
             "5": "QSPI_IO0", "6": "QSPI_CLK", "7": "QSPI_IO3", "8": "+3V3_DIG"}, g,
            "W25Q128JVSIQ"),
        cue(syms["C"], "C32", "100nF/16V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "+3V3_DIG", "2": "PGND"}, g),
    ]

    # ---------------- 连接器 ----------------
    g = "07 外部接口"
    C += [
        cue(syms["Conn_01x04"], "J3", "ELRS", syms["Conn_01x04"].footprint,
            {"1": "+5V", "2": "PGND", "3": "UART2_TX", "4": "UART2_RX"}, g,
            note="ELRS 2.4G：5V/GND/TX/RX"),
        cue(syms["Conn_01x05"], "J4", "SWD", syms["Conn_01x05"].footprint,
            {"1": "+3V3_DIG", "2": "PGND", "3": "SWDIO", "4": "SWCLK", "5": "NRST"}, g,
            note="调试/烧录焊盘"),
        cue(syms["Conn_01x04"], "J5", "UART3", syms["Conn_01x04"].footprint,
            {"1": "+3V3_DIG", "2": "PGND", "3": "UART3_TX", "4": "UART3_RX"}, g,
            note="调试串口"),
    ]
    for m in range(1, 5):
        C.append(cue(syms[f"Motor_{m}"], f"J{5 + m}", f"MOTOR{m}", syms[f"Motor_{m}"].footprint,
                     {"1": f"M{m}_A", "2": f"M{m}_B", "3": f"M{m}_C"}, g,
                     note="机臂三相焊盘"))

    # ---------------- 四路 DRV8316R ----------------
    for m in range(1, 5):
        g = f"08.{m} DRV8316R M{m}"
        refs = iter(range(1, 40))
        C.append(cue(syms["DRV8316R"], f"U{5 + m}", "DRV8316RRGFR", syms["DRV8316R"].footprint,
                     {"1": None, "2": "AGND", "3": f"M{m}_FB_BK", "4": "PGND",
                      "5": f"M{m}_SW_BK", "6": f"M{m}_CPL", "7": f"M{m}_CPH",
                      "8": f"M{m}_CP", "9": "VBAT", "10": "VBAT", "11": "VBAT",
                      "12": "PGND", "13": f"M{m}_A", "14": f"M{m}_A", "15": "PGND",
                      "16": f"M{m}_B", "17": f"M{m}_B", "18": "PGND",
                      "19": f"M{m}_C", "20": f"M{m}_C", "21": "PGND",
                      "22": "DRV_FAULT", "23": f"M{m}_nSLEEP", "24": None,
                      "25": f"M{m}_AVDD", "26": "AGND",
                      "27": f"M{m}_PWM_A", "28": "DRV_EN", "29": f"M{m}_PWM_B",
                      "30": "DRV_EN", "31": f"M{m}_PWM_C", "32": "DRV_EN",
                      "33": "SPI2_MISO", "34": "SPI2_MOSI", "35": "SPI2_SCK",
                      "36": f"M{m}_nCS", "37": "+3V3_ANA",
                      "38": f"M{m}_SOC_RAW", "39": f"M{m}_SOB_RAW", "40": f"M{m}_SOA_RAW",
                      "41": "AGND"},
                     g, "DRV8316RRGFR"))
        # 每个驱动的外围
        base = 9 + (m - 1) * 20
        per = [
            ("C", f"C{base + 0}", "10uF/25V", "Capacitor_SMD:C_0805_2012Metric",
             {1: "VBAT", 2: "PGND"}, "VM 储能"),
            ("C", f"C{base + 1}", "100nF/25V", "Capacitor_SMD:C_0402_1005Metric",
             {1: "VBAT", 2: "PGND"}, "VM 高频"),
            ("C", f"C{base + 2}", "1uF/16V", "Capacitor_SMD:C_0402_1005Metric",
             {1: f"M{m}_CP", 2: "VBAT"}, "CP-VM"),
            ("C", f"C{base + 3}", "47nF/25V", "Capacitor_SMD:C_0402_1005Metric",
             {1: f"M{m}_CPH", 2: f"M{m}_CPL"}, "CPH-CPL 飞电容"),
            ("C", f"C{base + 4}", "1uF/10V", "Capacitor_SMD:C_0402_1005Metric",
             {1: f"M{m}_AVDD", 2: "AGND"}, "AVDD"),
            ("C", f"C{base + 5}", "100nF/16V", "Capacitor_SMD:C_0402_1005Metric",
             {1: "+3V3_ANA", 2: "AGND"}, "VREF 基准"),
            ("R", f"R{base + 0}", "22R 1%", "Resistor_SMD:R_0603_1608Metric",
             {1: f"M{m}_SW_BK", 2: f"M{m}_FB_BK"}, "BUCK 必须接（DI 置 BUCK_DIS=1）"),
            ("C", f"C{base + 6}", "1uF/10V", "Capacitor_SMD:C_0402_1005Metric",
             {1: f"M{m}_FB_BK", 2: "PGND"}, "CBK"),
            ("R", f"R{base + 1}", "10k 1%", "Resistor_SMD:R_0402_1005Metric",
             {1: f"M{m}_nSLEEP", 2: "+3V3_DIG"}, "nSLEEP 上拉"),
            ("C", f"C{base + 7}", "100nF/16V", "Capacitor_SMD:C_0402_1005Metric",
             {1: f"M{m}_nSLEEP", 2: "PGND"}, "nSLEEP 延时"),
            ("R", f"R{base + 2}", "100R 1%", "Resistor_SMD:R_0402_1005Metric",
             {1: f"M{m}_SOA_RAW", 2: f"M{m}_SOA"}, "SOA 串阻"),
            ("R", f"R{base + 3}", "100R 1%", "Resistor_SMD:R_0402_1005Metric",
             {1: f"M{m}_SOB_RAW", 2: f"M{m}_SOB"}, "SOB 串阻"),
            ("R", f"R{base + 4}", "100R 1%", "Resistor_SMD:R_0402_1005Metric",
             {1: f"M{m}_SOC_RAW", 2: f"M{m}_SOC"}, "SOC 串阻"),
            ("C", f"C{base + 8}", "1nF/50V C0G", "Capacitor_SMD:C_0402_1005Metric",
             {1: f"M{m}_SOA", 2: "AGND"}, "SOA 滤波"),
            ("C", f"C{base + 9}", "1nF/50V C0G", "Capacitor_SMD:C_0402_1005Metric",
             {1: f"M{m}_SOB", 2: "AGND"}, "SOB 滤波"),
            ("C", f"C{base + 10}", "1nF/50V C0G", "Capacitor_SMD:C_0402_1005Metric",
             {1: f"M{m}_SOC", 2: "AGND"}, "SOC 滤波"),
        ]
        for symname, ref, val, fp, nets, note in per:
            C.append(cue(syms[symname], ref, val, fp,
                         {str(k): v for k, v in nets.items()}, g, note=note))

    # ---------------- 公共：nFAULT 上拉 / MISO 上拉 / 地汇合 ----------------
    g = "09 公共偏置 / 地汇合"
    C += [
        cue(syms["R"], "R51", "10k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "DRV_FAULT", "2": "+3V3_DIG"}, g, note="4 颗 nFAULT 线与上拉（规格书 10k）"),
        cue(syms["R"], "R52", "10k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "SPI2_MISO", "2": "+3V3_DIG"}, g, note="4 颗 SDO 共享 MISO 上拉"),
        cue(syms["R"], "R53", "3.0k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "VBAT_DIV", "2": "AGND"}, g, note="母线分压下臂 3.0k（12.6V->2.91V）"),
        cue(syms["R"], "R54", "10k 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "VBAT", "2": "VBAT_DIV"}, g, note="母线分压上臂 10k"),
        cue(syms["R"], "R55", "100R 1%", "Resistor_SMD:R_0402_1005Metric",
            {"1": "VBAT_DIV", "2": "ADC_VBUS"}, g, note="ADC 串阻，与 C52 组成 rc 滤波"),
        cue(syms["C"], "C52", "100nF/16V", "Capacitor_SMD:C_0402_1005Metric",
            {"1": "ADC_VBUS", "2": "AGND"}, g, note="母线采样滤波（fc≈1.3kHz）"),
        cue(syms["NetTie_2"], "NT1", "AGND-PGND", syms["NetTie_2"].footprint,
            {"1": "AGND", "2": "PGND"}, g, note="全板唯一 AGND/PGND 汇合点"),
    ]
    # +3V3_DIG / +3V3_ANA 由 LDO 的 power_out 直接驱动，不需要 PWR_FLAG
    for net, ref in (("VBAT", "#FLG01"), ("+5V", "#FLG02"),
                     ("PGND", "#FLG05"), ("AGND", "#FLG06"),
                     ("VBUS_5V", "#FLG07"), ("EN_5V", "#FLG08")):
        C.append(Comp(ref, syms["PWR_FLAG"], "PWR_FLAG", "", {"1": net},
                      "10 电源标志", note="ERC 电源驱动标志"))
    return C


# ---------------------------------------------------------------- 布局


@dataclass
class Placed:
    comp: Comp
    x: float
    y: float
    cell: tuple[float, float, float, float] = (0, 0, 0, 0)


def text_w(s: str) -> float:
    return max(6.0, len(s) * 1.05 + 2.0)


GRID = 1.27          # 原理图连接栅格 50 mil


def snap(v: float, grid: float = GRID) -> float:
    """把坐标吸附到 50 mil 栅格；所有符号尺寸都是 GRID 的整数倍。"""
    return round(v / grid) * grid


def cell_size(sym: Sym, nets: dict[str, str | None]):
    lw = rw = th = bh = 0.0
    for p in sym.pins:
        net = nets.get(p.num)
        if net is None:
            continue
        w = text_w(net)
        if p.angle == 0:
            lw = max(lw, w)
        elif p.angle == 180:
            rw = max(rw, w)
        elif p.angle == 270:
            th = max(th, w)
        else:
            bh = max(bh, w)
    w = sym.w + 2 * (PIN_LEN + STUB) + lw + rw + 10
    h = sym.h + 2 * (PIN_LEN + STUB) + th + bh + 12
    return w, h


def layout(comps: list[Comp], page_w: float, page_h: float):
    margin = 20.0
    placed: list[Placed] = []
    x = margin
    y = margin + 8
    row_h = 0.0
    group = None
    group_box: dict[str, list[float]] = {}
    for c in comps:
        if c.group != group:
            if group is not None:
                # 组间换行
                y += row_h + 10
                x = margin
                row_h = 0.0
            group = c.group
            y += 6  # 组标题行
        w, h = cell_size(c.sym, c.nets)
        if x + w > page_w - margin:
            y += row_h + 8
            x = margin
            row_h = 0.0
        ox = x + PIN_LEN + STUB + text_w(max([c.nets.get(p.num) or "" for p in c.sym.pins
                                              if p.angle == 0] or [""], key=len)) + 6 + c.sym.w / 2
        oy = y + 6 + c.sym.h / 2
        ox, oy = snap(ox), snap(oy)
        p = Placed(c, ox, oy, (x, y, w, h))
        placed.append(p)
        b = group_box.setdefault(c.group, [x, y, x + w, y + h])
        b[0] = min(b[0], x)
        b[1] = min(b[1], y)
        b[2] = max(b[2], x + w)
        b[3] = max(b[3], y + h)
        x += w + 4
        row_h = max(row_h, h)
    max_y = max(p.cell[1] + p.cell[3] for p in placed)
    return placed, group_box, max_y


# ---------------------------------------------------------------- 原理图输出

F = "(effects (font (size 1.27 1.27)))"


def q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def emit_schematic(placed: list[Placed], group_box, paper: str,
                   lib_syms: dict[str, Sym]) -> str:
    out: list[str] = []
    out.append("(kicad_sch")
    out.append("\t(version 20250610)")
    out.append('\t(generator "gen_sch_hw_a.py")')
    out.append('\t(generator_version "1.0")')
    out.append(f'\t(uuid "{ROOT_UUID}")')
    out.append(f"\t(paper {paper})")
    out.append("\t(title_block")
    out.append('\t\t(title "105mm Quad - Solution A: sensorless FOC AIO 35x35")')
    out.append('\t\t(date "2026-12-10")')
    out.append('\t\t(rev "A0")')
    out.append('\t\t(comment 1 "4x DRV8316R 3-PWM, H743, 3-shunt sensing, 3S")')
    out.append("\t)")

    # ---- lib_symbols
    used: dict[str, Sym] = {}
    for p in placed:
        used[p.comp.sym.name] = p.comp.sym
    # 电源符号是随引脚即时生成的实例，必须显式登记进 lib_symbols，
    # 否则 KiCad 会把它当成"库中缺失的符号"，引脚被解析为 Unspecified。
    for name in (*POWER_NETS, "PWR_FLAG"):
        if name in lib_syms:
            used[name] = lib_syms[name]
    out.append("\t(lib_symbols")
    for sym in used.values():
        body = sym.sexpr()
        out.append("\t\t" + body.replace("\n\t", "\n\t\t"))
    out.append("\t)")

    # ---- 图形（分组框 + 标题）
    for name, (x1, y1, x2, y2) in group_box.items():
        out.append("\t(rectangle")
        out.append(f"\t\t(start {x1 - 4:g} {y1 - 10:g})")
        out.append(f"\t\t(end {x2 + 4:g} {y2 + 4:g})")
        out.append("\t\t(stroke (width 0.1524) (type dash))")
        out.append("\t\t(fill (type none))")
        out.append(f'\t\t(uuid "{uid("box", name)}")')
        out.append("\t)")
        out.append("\t(text")
        out.append(f"\t\t{ q(name) }")
        out.append("\t\t(exclude_from_sim no)")
        out.append(f"\t\t(at {x1 - 2:g} {y1 - 11:g} 0)")
        out.append("\t\t(effects (font (size 2.0 2.0) (thickness 0.4)) (justify left bottom))")
        out.append(f'\t\t(uuid "{uid("title", name)}")')
        out.append("\t)")

    # ---- 元件实例 + 引脚 stub / 标签 / 电源符号
    for p in placed:
        c, X, Y = p.comp, p.x, p.y
        out.append("\t(symbol")
        out.append(f'\t\t(lib_id "hw_a:{c.sym.name}")')
        out.append(f"\t\t(at {X:g} {Y:g} 0)")
        out.append("\t\t(unit 1)")
        out.append("\t\t(exclude_from_sim no)")
        out.append(f"\t\t(in_bom {'no' if c.sym.power else 'yes'})")
        out.append("\t\t(on_board yes)")
        out.append(f"\t\t(dnp {'yes' if c.dnp else 'no'})")
        out.append(f'\t\t(uuid "{uid("sym", c.ref)}")')
        props = [
            ("Reference", c.ref, X, Y - c.sym.h / 2 - 1.6, False),
            ("Value", c.value, X, Y + c.sym.h / 2 + 1.6, False),
            ("Footprint", c.fp, X, Y, True),
            ("Datasheet", c.sym.datasheet, X, Y, True),
            ("Description", c.sym.description, X, Y, True),
        ]
        for key, val, px, py, hide in props:
            h = "(hide yes) " if hide else ""
            out.append(f'\t\t(property "{key}" {q(val)} (at {px:g} {py:g} 0) '
                       f"{h}{F})")
        for pin in c.sym.pins:
            out.append(f'\t\t(pin "{pin.num}" (uuid "{uid("pin", c.ref, pin.num)}"))')
        out.append("\t\t(instances")
        out.append(f'\t\t\t(project "{PROJECT}"')
        out.append(f'\t\t\t\t(path "/{ROOT_UUID}"')
        out.append(f'\t\t\t\t\t(reference "{c.ref}")')
        out.append("\t\t\t\t\t(unit 1)")
        out.append("\t\t\t\t)")
        out.append("\t\t\t)")
        out.append("\t\t)")
        out.append("\t)")

        for pin in c.sym.pins:
            net = c.nets.get(pin.num)
            px, py = X + pin.x, Y - pin.y
            if net == NC:
                out.append(f'\t(no_connect (at {px:g} {py:g}) (uuid "{uid("nc", c.ref, pin.num)}"))')
                continue
            if net is None:
                if pin.etype not in ("no_connect", "power_out") and not c.sym.power:
                    out.append(f'\t(no_connect (at {px:g} {py:g}) (uuid "{uid("nc", c.ref, pin.num)}"))')
                continue
            ox, oy = pin.out_page
            ex, ey = px + ox * STUB, py + oy * STUB
            out.append("\t(wire")
            out.append(f"\t\t(pts (xy {px:g} {py:g}) (xy {ex:g} {ey:g}))")
            out.append("\t\t(stroke (width 0) (type default))")
            out.append(f'\t\t(uuid "{uid("wire", c.ref, pin.num)}")')
            out.append("\t)")
            if net in POWER_NETS or net == "PWR_FLAG":
                ang = {(-1, 0): 90, (1, 0): 270, (0, -1): 180, (0, 1): 0}[(ox, oy)]
                ref = c.ref if c.sym.power else f"#PWR_{c.ref}_{pin.num}"
                out.append("\t(symbol")
                out.append(f'\t\t(lib_id "hw_a:{net}")')
                out.append(f"\t\t(at {ex:g} {ey:g} {ang})")
                out.append("\t\t(unit 1)")
                out.append("\t\t(exclude_from_sim no)")
                out.append("\t\t(in_bom no)")
                out.append("\t\t(on_board yes)")
                out.append("\t\t(dnp no)")
                out.append(f'\t\t(uuid "{uid("pwr", c.ref, pin.num)}")')
                out.append(f'\t\t(property "Reference" "{ref}" (at {ex:g} {ey:g} 0) (hide yes) {F})')
                out.append(f'\t\t(property "Value" "{net}" (at {ex:g} {ey:g} 0) {F})')
                out.append(f'\t\t(property "Footprint" "" (at {ex:g} {ey:g} 0) (hide yes) {F})')
                out.append(f'\t\t(property "Datasheet" "" (at {ex:g} {ey:g} 0) (hide yes) {F})')
                out.append(f'\t\t(property "Description" "Power symbol {net}" (at {ex:g} {ey:g} 0) (hide yes) {F})')
                out.append(f'\t\t(pin "1" (uuid "{uid("pwrpin", c.ref, pin.num)}"))')
                out.append("\t\t(instances")
                out.append(f'\t\t\t(project "{PROJECT}"')
                out.append(f'\t\t\t\t(path "/{ROOT_UUID}" (reference "{ref}") (unit 1))')
                out.append("\t\t\t)")
                out.append("\t\t)")
                out.append("\t)")
            else:
                ang = 180 if pin.angle == 0 else 0 if pin.angle == 180 else 90 if pin.angle == 270 else 270
                just = ("right bottom" if pin.angle == 0 else
                        "left bottom" if pin.angle == 180 else
                        "left bottom" if pin.angle == 270 else "right bottom")
                out.append("\t(label")
                out.append(f"\t\t{q(net)}")
                out.append(f"\t\t(at {ex:g} {ey:g} {ang})")
                out.append(f"\t\t(effects (font (size 1.27 1.27)) (justify {just}))")
                out.append(f'\t\t(uuid "{uid("label", c.ref, pin.num)}")')
                out.append("\t)")

    out.append(f'\t(sheet_instances (path "/" (page "1")))')
    out.append(")")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- 检查 / 报表


def renumber(comps: list[Comp]):
    counters: dict[str, int] = {}
    for c in comps:
        if c.ref.startswith("#"):
            continue
        prefix = c.sym.ref_prefix
        counters[prefix] = counters.get(prefix, 0) + 1
        c.ref = f"{prefix}{counters[prefix]}"


def check(comps: list[Comp]):
    errs: list[str] = []
    refs = [c.ref for c in comps]
    dup = {r for r in refs if refs.count(r) > 1}
    if dup:
        errs.append(f"重复位号: {sorted(dup)}")

    net_pins: dict[str, list[tuple[str, str]]] = {}
    for c in comps:
        for pin in c.sym.pins:
            net = c.nets.get(pin.num)
            if net and net != NC:
                net_pins.setdefault(net, []).append((c.ref, pin.num))
            elif net != NC and pin.etype not in ("no_connect", "power_out") and not c.sym.power:
                errs.append(f"{c.ref} 引脚 {pin.num} ({pin.name}) 未连接且不是 no_connect")
    for net, plist in net_pins.items():
        if len(plist) < 2 and not net.startswith("#"):
            errs.append(f"网络 {net} 只有 1 个引脚: {plist}")
    return errs, net_pins


def write_netlist(net_pins):
    with NETLIST_OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["net", "pins", "count"])
        for net in sorted(net_pins):
            pins = " ".join(f"{r}.{p}" for r, p in net_pins[net])
            w.writerow([net, pins, len(net_pins[net])])


# 已按 lcsc.com 核对的料号（MPN 必须一致；没核对的一律留空，不猜编号）
LCSC = {
    "U4": ("C114409", "STM32H743VIT6"),
    "U5": ("C1850418", "ICM-42688-P"),
    "U1": ("C311983", "TPS54302DDCR"),
    "U2": ("C51118", "AP2112K-3.3TRG1"),
    "U3": ("C2862740", "TPS7A2033PDBVR"),
    "Y1": ("C9006", "X322525MOB4SI"),
    "D1": ("C135047", "SMBJ15CA-13-F"),
    "U7": ("C5218861", "DRV8316RRGFR"),
    "U8": ("C5218861", "DRV8316RRGFR"),
    "U9": ("C5218861", "DRV8316RRGFR"),
    "U10": ("C5218861", "DRV8316RRGFR"),
}


def write_bom(comps: list[Comp]):
    rows = []
    for c in comps:
        if c.sym.power:
            continue
        lcsc, mpn = LCSC.get(c.ref, ("待核对", c.mpn))
        if c.ref in LCSC:
            mpn = LCSC[c.ref][1]
        rows.append([c.ref, c.value, mpn, c.fp or c.sym.footprint, "1", c.group, c.note, lcsc])
    with BOM_OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Value", "MPN", "Footprint", "Qty", "Block", "Note", "LCSC"])
        w.writerows(sorted(rows, key=lambda r: (r[0][0], r[0])))


def write_library(syms: dict[str, Sym]):
    lines = ["(kicad_symbol_lib", "\t(version 20251024)",
             '\t(generator "gen_sch_hw_a.py")', '\t(generator_version "1.0")']
    for s in syms.values():
        lines.append("\t" + s.sexpr().replace("\n\t", "\n\t\t"))
    lines.append(")")
    LIB_OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- main


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只做一致性检查")
    args = ap.parse_args()

    pin_table, rows = load_pin_table()
    syms = {s.name: s for s in build_library(pin_table)}
    comps = build_components(syms, rows)
    renumber(comps)
    errs, net_pins = check(comps)

    print(f"元件 {len(comps)} 个，网络 {len(net_pins)} 个")
    if errs:
        print("!! 检查失败:")
        for e in errs[:40]:
            print("  -", e)
        raise SystemExit(1)
    print("检查通过：位号唯一、无单引脚网络、无漏接引脚")

    if args.check:
        return

    # 固定 1200mm 宽排版，纸张高度按内容自动扩展（KiCad User 纸张）
    PW = 1200.0
    placed, group_box, max_y = layout(comps, PW, 1e9)
    max_x = max(p.cell[0] + p.cell[2] for p in placed)
    paper_w = snap(max(max_x + 10, 300.0), 12.7)
    paper_h = snap(max(max_y + 10, 200.0), 12.7)
    paper = f'"User" {paper_w:g} {paper_h:g}'
    print(f"版面 User {paper_w:g}x{paper_h:g} mm（{len(placed)} 个元件）")

    write_library(syms)
    SCH_OUT.write_text(emit_schematic(placed, group_box, paper, syms), encoding="utf-8")
    write_netlist(net_pins)
    write_bom(comps)
    print(f"写入 {LIB_OUT.name} / {SCH_OUT.name} / {NETLIST_OUT.name} / {BOM_OUT.name}")


if __name__ == "__main__":
    main()
