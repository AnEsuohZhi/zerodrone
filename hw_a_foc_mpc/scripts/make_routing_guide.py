"""
生成交互布线指南：ROUTING.md + routing_priority.csv

数据来源：pads.json（pcbnew 导出的焊盘绝对坐标，唯一真值）
"""

from __future__ import annotations

import csv
import json
import math
import pathlib
import re

PROJ = pathlib.Path(r"E:\Robots\zerodrone\hw_a_foc_mpc")
PADS = PROJ / "pads.json"
OUT_MD = PROJ / "ROUTING.md"
OUT_CSV = PROJ / "routing_priority.csv"

CX = CY = 150.0

# (优先级, 类别, 匹配规则, 建议层, 线宽, 备注)
RULES = [
    (1, "电机相线", r"^M[1-4]_[ABC]$", "F.Cu", "0.5",
     "贴片盘正对 DRV 的 OUT，直连 <1 mm；不要绕"),
    (2, "电源主干", r"^\+5V$|^\+3V3_DIG$|^\+3V3_ANA$|^VBUS_5V$", "F.Cu", "0.4",
     "Buck/LDO 输出到负载，宽线；3V3 在 MCU 下方补过孔"),
    (3, "DRV 内部电源", r"^M[1-4]_(FB_BK|SW_BK|CP|CPH|CPL|AVDD)$", "F.Cu", "0.25",
     "电荷泵/Buck 自举，环路越小越好，先走再让信号"),
    (4, "电流采样模拟", r"^M[1-4]_SO[ABC]_RAW$", "B.Cu", "0.2",
     "12 根，≤20 mm，远离 SW_BK 和电感；只在 B.Cu 走，两侧包 AGND"),
    (5, "QSPI Flash", r"^QSPI_", "B.Cu", "0.2",
     "6 根 25 MHz，等长不严但必须连续参考平面；整组贴着 U4-U6 走"),
    (6, "IMU SPI", r"^SPI1_", "B.Cu", "0.2",
     "IMU 在背面，直接 B.Cu，长度 <15 mm"),
    (7, "DRV 控制", r"^M[1-4]_(PWM_[ABC]|nCS|nSLEEP)$", "F.Cu", "0.2",
     "12 根 PWM + 4 根 CS + 4 根 SLEEP，从 MCU 四边分头扇出"),
    (8, "共用控制", r"^DRV_EN$|^DRV_FAULT$", "F.Cu", "0.2",
     "DRV_EN 一拖四、nFAULT 线与，走最外层，注意上拉位置"),
    (9, "USB", r"^USB_", "F.Cu", "0.2",
     "D+/D− 差分不用控阻抗，但要并排等长；CC 电阻靠近座子"),
    (10, "串口/接收机", r"^(USART2_|USART3_|ELRS)", "F.Cu", "0.2",
     "ELRS 从板下边 J3 进 MCU"),
    (11, "调试", r"^SWDIO$|^SWCLK$|^NRST$|^BOOT0$", "F.Cu", "0.2",
     "SWD 从左边 J4 进；NRST 加 100nF 到地"),
    (12, "时钟/内核", r"^HSE_|^VCAP", "F.Cu", "0.2",
     "晶振回路最短；VCAP 两颗 2.2 µF 就近"),
    (13, "电压采样", r"^ADC_VBUS$|^VBAT_DIV$", "F.Cu", "0.2",
     "分压在 XT30 旁，串 100R + 100nF 到 ADC"),
    (14, "指示", r"^LED_|^STATUS", "F.Cu", "0.2", "就近"),
]

PLANES = {"PGND", "VBAT"}


def classify(net):
    for pri, cat, pat, layer, w, note in RULES:
        if re.search(pat, net):
            return pri, cat, layer, w, note
    return 99, "通用/其他", "F.Cu", "0.2", "按最近距离走，避开上面几类"


def main():
    pads = json.loads(PADS.read_text(encoding="utf-8"))
    placed = {p["ref"] for p in pads}
    bom = list(csv.DictReader((PROJ / "bom_hw_a.csv").open(encoding="utf-8")))
    missing = [r for r in bom if r["Designator"] not in placed]
    nets = {}
    for p in pads:
        if p["net"]:
            nets.setdefault(p["net"], []).append(p)

    # MCU 扇出方向
    mcu = {}
    for p in pads:
        if p["ref"] == "U4" and p["net"]:
            mcu.setdefault(p["net"], []).append((p["x"] - CX, CY - p["y"]))

    rows = []
    for net, ps in nets.items():
        if net in PLANES:
            rows.append((0, "平面", net, len(ps), 0.0, "In" + ("1" if net == "PGND" else "2"),
                         "-", "焊盘打过孔到平面，不走线"))
            continue
        pri, cat, layer, w, note = classify(net)
        xs = [p["x"] for p in ps]
        ys = [p["y"] for p in ps]
        span = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
        # 扇出方向
        dirs = set()
        for dx, dy in mcu.get(net, []):
            if abs(dx) > abs(dy):
                dirs.add("右" if dx > 0 else "左")
            else:
                dirs.add("上" if dy > 0 else "下")
        if len(ps) < 2:
            note = "⚠️ 只有 1 个焊盘：对应无源器件还没摆放，走不了"
        rows.append((pri, cat, net, len(ps), span, layer, "/".join(sorted(dirs)) or "—", note))

    rows.sort(key=lambda r: (r[0], -r[3], r[2]))

    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["优先级", "类别", "网络", "焊盘数", "跨度mm", "建议层", "MCU扇出", "备注"])
        for r in rows:
            wr.writerow([r[0], r[1], r[2], r[3], f"{r[4]:.1f}", r[5], r[6], r[7]])

    # ---- Markdown
    lines = ["# 布线优先级与分层建议", "",
             "> 由 `scripts/make_routing_guide.py` 从 `pads.json` 自动生成。",
             "> 按这个顺序走，前面的网络占好位置后，后面的才有通道。", "",
             "## 分层规划", "",
             "| 层 | 用途 |", "|---|---|",
             "| F.Cu (2 oz) | 电机相线、电源主干、DRV 控制、串口/调试 |",
             "| In1.Cu (1 oz) | **PGND 整面**，不布线 |",
             "| In2.Cu (1 oz) | **VBAT 整面**，不布线 |",
             "| B.Cu (2 oz) | 电流采样模拟、QSPI、IMU SPI、USB |", "",
             "## 走线顺序（数字小的先走）", "",
             "| 优先级 | 类别 | 网络数 | 典型跨度 | 建议层 | 要点 |", "|---|---|---|---|---|---|"]

    agg = {}
    for pri, cat, net, n, span, layer, d, note in rows:
        a = agg.setdefault((pri, cat, layer), [0, 0.0, note])
        a[0] += 1
        a[1] = max(a[1], span)
    for (pri, cat, layer), (cnt, span, note) in sorted(agg.items()):
        lines.append(f"| {pri} | {cat} | {cnt} | {span:.1f} mm | {layer} | {note} |")

    lines += ["", "## 逐网络清单", "",
              "| 优先级 | 网络 | 焊盘 | 跨度 mm | 层 | MCU 扇出 |",
              "|---|---|---|---|---|---|"]
    for pri, cat, net, n, span, layer, d, note in rows:
        if pri == 0:
            continue
        lines.append(f"| {pri} | `{net}` | {n} | {span:.1f} | {layer} | {d} |")

    lines += ["", "## 布线前必须先做的事：放完剩余的 " + str(len(missing)) + " 个器件", "",
              "现在板上只摆了 23 个锚点器件，**" + str(len(missing)) + " 个无源/接插件还没放**，",
              "其中很多网络只有一个焊盘（比如 DRV 的 CPL/CPH 电容、反馈电阻、AVDD 电容），",
              "不摆器件就没法布线。", "",
              "| 位号 | 值 | 封装 | 所属块 |", "|---|---|---|---|"]
    for r in missing[:200]:
        lines.append(f"| {r['Designator']} | {r['Value']} | {r['Footprint']} | {r['Block']} |")
    if len(missing) > 200:
        lines.append(f"| … | 共 {len(missing)} 个 | | |")

    lines += ["", "## MCU 扇出提示", "",
              "- LQFP-100 是 0.5 mm 脚距：**脚间不能穿线**（0.2 线 + 0.2 间距要 0.6 mm），",
              "  每个脚只能沿径向外逃，到焊盘外 0.3 mm 处再转弯。",
              "- 四条边的可用空间：上边（朝 USB 延长段）最宽；下边被 J8/U9 夹住，只能短距离；",
              "  左右两边在 DRV 与 MCU 之间有 1.3 mm 环带，适合打孔换层。",
              "- 建议：**每 4 个脚一组**先外逃，组内打孔下 B.Cu，再在 B.Cu 上横向排开。", "",
              "## 必须留意的 5 个点", "",
              "1. **电流采样 12 根**（`M*_SO[ABC]_RAW`）是模拟线，走 B.Cu，两侧用 AGND 包地，",
              "   不要跨过 `M*_SW_BK` 或 L1；长度 ≤20 mm。",
              "2. **QSPI 6 根**走 B.Cu，整组相邻，参考平面连续（In1 PGND 在下面一层，可以）。",
              "3. **PWM 12 根**尽量走 F.Cu 且远离模拟区；到 DRV 前用最短路径进脚。",
              "4. **DRV_EN / nFAULT** 是跨四颗 DRV 的长线，先走它们再走别的信号。",
              "5. **电机相线**现在正对 OUT 排，直连即可；不要为了绕开焊盘把它拉长。", ""]

    OUT_MD.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"网络 {len(rows)}，写入 {OUT_MD.name} / {OUT_CSV.name}")


if __name__ == "__main__":
    main()
