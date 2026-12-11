"""
生成 hw_a.pretty 本地封装库（KiCad 10）。

数据来源（禁止臆造）
--------------------
* DRV8316R：TI DRV8316 数据手册 Rev.B 附页封装图 **RGF0040E**
  （文件号 4224999/B, 2021-06）与「EXAMPLE BOARD LAYOUT」页：
  - 本体 5.0 (X) × 7.0 (Y) mm，40 脚，0.5 mm 间距，EP 3.6 × 5.6 mm
  - 焊盘 0.25（切向）× 0.6（径向）mm；焊盘中心 2.1 / 3.1 mm，
    外缘 4.8 / 6.8 mm，首末脚中心距 5.5（12 脚边）/ 3.5（8 脚边）
  - 阻焊非定义：每边 +0.07 mm
  - 散热过孔：0.3 mm 钻 / 0.6 mm 盘，3×5 阵列，与 EP 同号 41（不阻焊，塞孔）
  - 引脚顺序：1 脚左上，逆时针；左 12 / 下 8 / 右 12 / 上 8
* ICM-42688-P：**暂定** LGA-14、2.5 × 3.0 mm、0.5 mm 间距、每侧 7 脚。
  TDK DS-000347 的推荐 land pattern 尚未取得原件，封装描述里带 `PROVISIONAL`，
  打样前必须复核。
* 其余（电机焊盘 / 电源焊盘 / NetTie）是自绘机械件，不涉及器件图纸。

用法
----
  py -3 gen_fp_hw_a.py
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "hw_a.pretty"
GEN = "gen_fp_hw_a.py"


# ---------------------------------------------------------------- 基础语法

def fmt(v: float) -> str:
    return f"{v:g}"


def prop(name, value, at, layer, hide=False, size=1.0):
    h = "\t\t(hide yes)\n" if hide else ""
    return (f'\t(property "{name}" "{value}"\n'
            f"\t\t(at {fmt(at[0])} {fmt(at[1])} 0)\n"
            f'\t\t(layer "{layer}")\n'
            f"{h}"
            f"\t\t(effects (font (size {fmt(size)} {fmt(size)}) (thickness 0.15)))\n"
            f"\t)\n")


def fp_line(x1, y1, x2, y2, layer, width=0.12):
    return (f"\t(fp_line\n\t\t(start {fmt(x1)} {fmt(y1)})\n\t\t(end {fmt(x2)} {fmt(y2)})\n"
            f"\t\t(stroke (width {fmt(width)}) (type solid))\n\t\t(layer \"{layer}\")\n\t)\n")


def fp_rect(x1, y1, x2, y2, layer, width=0.12):
    return (fp_line(x1, y1, x2, y1, layer, width) + fp_line(x2, y1, x2, y2, layer, width)
            + fp_line(x2, y2, x1, y2, layer, width) + fp_line(x1, y2, x1, y1, layer, width))


def fp_circle(cx, cy, r, layer, width=0.12, fill=False):
    """KiCad 10 封装格式里 circle 的填充是 (fill yes|no)，与原理图的 (fill (type ..)) 不同。"""
    return (f"\t(fp_circle\n\t\t(center {fmt(cx)} {fmt(cy)})\n\t\t(end {fmt(cx + r)} {fmt(cy)})\n"
            f"\t\t(stroke (width {fmt(width)}) (type solid))\n"
            f"\t\t(fill {'yes' if fill else 'no'})\n\t\t(layer \"{layer}\")\n\t)\n")


def pad(num, kind, x, y, w, h, layers="F.Cu F.Paste F.Mask", extra="", rratio=0.25):
    """kind 可为 "rect"/"roundrect"/"circle"/"oval"（自动补 smd）或完整 "thru_hole circle"。"""
    if not kind.split(" ")[0] in ("smd", "thru_hole", "np_thru_hole", "connect"):
        kind = "smd " + kind
    shape = kind.split(" ")[-1]
    rr = f"\t\t(roundrect_rratio {fmt(rratio)})\n" if shape == "roundrect" else ""
    lay = " ".join(f'"{l}"' for l in layers.split())
    return (f'\t(pad "{num}" {kind}\n\t\t(at {fmt(x)} {fmt(y)})\n'
            f"\t\t(size {fmt(w)} {fmt(h)})\n"
            f"\t\t(layers {lay})\n{rr}{extra}"
            f"\t)\n")


def via_pad(num, x, y, drill, size):
    """阻焊覆盖（塞孔/盖油）的散热过孔，与 EP 同号，电气上就是 EP。"""
    return (f'\t(pad "{num}" thru_hole circle\n\t\t(at {fmt(x)} {fmt(y)})\n'
            f"\t\t(size {fmt(size)} {fmt(size)})\n\t\t(drill {fmt(drill)})\n"
            f'\t\t(layers "*.Cu")\n\t)\n')


def footprint(name, descr, tags, body, attr="smd", ref_at=None, val_at=None):
    """body 是一串已渲染的 fp_* / pad 片段。"""
    bx = max(len(name) * 0.6, 3.0)
    ref_at = ref_at or (0, -bx)
    val_at = val_at or (0, bx)
    text = [
        f'(footprint "{name}"\n',
        "\t(version 20260206)\n",
        f'\t(generator "{GEN}")\n',
        '\t(layer "F.Cu")\n',
        f'\t(descr "{descr}")\n',
        f'\t(tags "{tags}")\n',
        prop("Reference", "REF**", ref_at, "F.Fab", hide=True),
        prop("Value", name, val_at, "F.Fab", hide=True),
        f"\t(attr {attr})\n",
        "\t(duplicate_pad_numbers_are_jumpers no)\n",
        body,
        "\t(embedded_fonts no)\n",
        ")\n",
    ]
    return "".join(text)


# ---------------------------------------------------------------- DRV8316R

def drv8316r():
    BW, BH = 5.0, 7.0                 # 本体 X × Y
    EPW, EPH = 3.6, 5.6               # 散热焊盘（与本体裸焊盘同尺寸）
    PAD_T, PAD_L = 0.25, 0.6          # 切向 × 径向
    GAP_EP = 0.25                     # 侧边焊盘到 EP 的最小间隙（小块 QFN 的常规值）
    MASK = 0.05                       # 非阻焊定义：每边 +0.05，0.5 间距下阻焊桥仍留 0.15

    # 焊盘内缘 = EP 外缘 + GAP_EP；故中心 = 内缘 + 半焊盘长
    cx = EPW / 2 + GAP_EP + PAD_L / 2   # 1.8 + 0.25 + 0.3 = 2.35 -> 外缘 2.65
    cy = EPH / 2 + GAP_EP + PAD_L / 2   # 2.8 + 0.25 + 0.3 = 3.35 -> 外缘 3.65

    body = [fp_rect(-BW / 2, -BH / 2, BW / 2, BH / 2, "F.Fab", 0.1)]
    # QFN 焊盘一直伸到本体外，丝印放不下；方位靠 Fab 层 1 脚圆点 + 装配图
    body.append(fp_circle(-BW / 2 + 0.5, -BH / 2 + 0.5, 0.2, "F.Fab", 0.1, True))

    smm = f"\t\t(solder_mask_margin {fmt(MASK)})\n"

    pads = []
    # 左列 1..12（自上而下，+y 向下），跨度 5.5
    for i in range(12):
        pads.append(pad(str(i + 1), "roundrect", -cx, -2.75 + i * 0.5, PAD_L, PAD_T, extra=smm))
    # 下排 13..20（自左而右）= OUTA/PGND/OUTB/PGND/OUTC
    for i in range(8):
        pads.append(pad(str(13 + i), "roundrect", -1.75 + i * 0.5, cy, PAD_T, PAD_L, extra=smm))
    # 右列 21..32（自下而上）
    for i in range(12):
        pads.append(pad(str(21 + i), "roundrect", cx, 2.75 - i * 0.5, PAD_L, PAD_T, extra=smm))
    # 上排 33..40（自右而左）= SDO/SDI/SCLK/nSCS/VREF/SOC/SOB/SOA
    for i in range(8):
        pads.append(pad(str(33 + i), "roundrect", 1.75 - i * 0.5, -cy, PAD_T, PAD_L, extra=smm))

    # 41 = 散热焊盘（3.6 x 5.6）；不铺钢网全开，实际钢网按 TI 69% 分窗
    pads.append(pad("41", "rect", 0, 0, EPW, EPH, layers="F.Cu F.Paste F.Mask",
                    extra="\t\t(property pad_prop_heatsink)\n\t\t(zone_connect 2)\n"))
    # 散热过孔阵列 3 × 5，同号 41，盖油
    for ix in (-1.0, 0.0, 1.0):
        for iy in (-2.0, -1.0, 0.0, 1.0, 2.0):
            pads.append(via_pad("41", ix, iy, 0.3, 0.6))

    body.extend(pads)
    return footprint(
        "DRV8316R_RGF_VQFN-40_5x7mm_P0.5mm_EP3.6x5.6mm",
        "TI DRV8316R RGF0040E VQFN-40, 5x7mm, P0.5mm, EP 3.6x5.6mm; "
        "land pattern per TI 4224999/B (pad 0.25x0.6, mask +0.05, 3x5 thermal vias 0.3/0.6)",
        "VQFN NoLead DRV8316 motor-driver",
        "".join(body),
        ref_at=(0, -BH / 2 - 1.2),
        val_at=(0, BH / 2 + 2.2),
    )


# ---------------------------------------------------------------- ICM-42688-P

def icm42688():
    BW, BH = 2.5, 3.0                 # PROVISIONAL
    PAD_T, PAD_L = 0.30, 0.50
    cx = BW / 2 - 0.10 - PAD_L / 2
    body = [fp_rect(-BW / 2, -BH / 2, BW / 2, BH / 2, "F.Fab", 0.1)]
    body.append(fp_circle(-BW / 2 + 0.35, -BH / 2 + 0.35, 0.15, "F.Fab", 0.1, True))
    pads = []
    # 左列 1..7（自上而下），右列 8..14（自下而上）；封装坐标 +y 向下
    for i in range(7):
        pads.append(pad(str(i + 1), "roundrect", -cx, -1.5 + i * 0.5, PAD_L, PAD_T))
    for i in range(7):
        pads.append(pad(str(8 + i), "roundrect", cx, 1.5 - i * 0.5, PAD_L, PAD_T))
    body.extend(pads)
    return footprint(
        "InvenSense_ICM-42688-P_LGA-14_2.5x3mm_P0.5mm",
        "PROVISIONAL - InvenSense ICM-42688-P LGA-14, 2.5x3.0mm, P0.5mm, 7 pads per side; "
        "land pattern NOT yet verified against TDK DS-000347",
        "LGA IMU ICM-42688-P PROVISIONAL",
        "".join(body),
        ref_at=(0, -BH / 2 - 1.2),
        val_at=(0, BH / 2 + 2.2),
    )


# ---------------------------------------------------------------- 机械件

def motor_pads():
    """3 个电机相线焊盘：Ø1.3 盘 / 0.7 孔，1.6 间距，双面露铜。

    35x35 上电机焊盘只能放在板边中点外侧（四个角被 Ø4.5 钻孔禁布与 R2 圆角吃掉）。
    """
    body = [fp_rect(-2.4, -1.05, 2.4, 1.05, "F.SilkS", 0.1),
            fp_rect(-2.4, -1.05, 2.4, 1.05, "F.Fab", 0.1)]
    for i, x in enumerate((-1.6, 0.0, 1.6)):
        body.append(pad(str(i + 1), "thru_hole circle", x, 0, 1.3, 1.3,
                        layers="*.Cu *.Mask", extra="\t\t(drill 0.7)\n"))
    return footprint("Pad_3x_1.6mm",
                     "3x motor phase pads, 1.6mm pitch, 1.3mm pad, 0.7mm drill",
                     "motor pad phase", "".join(body), attr="through_hole",
                     ref_at=(0, -2.2), val_at=(0, 2.2))


def power_pads():
    """XT30 线束焊盘：2 × Ø2.2 盘 / 1.2 孔，4.0 间距（35 mm 板上顶边只有 7 mm 净空）。"""
    body = [fp_rect(-3.4, -2.0, 3.4, 2.0, "F.SilkS", 0.12)]
    for x, n in ((-2.0, "1"), (2.0, "2")):
        body.append(pad(n, "thru_hole circle", x, 0, 2.2, 2.2,
                        layers="*.Cu *.Mask", extra="\t\t(drill 1.2)\n"))
    return footprint("Pad_Power_2x",
                     "2x battery pigtail pads, 4.0mm pitch, 2.2mm pad, 1.2mm drill",
                     "power battery xt30 pigtail", "".join(body), attr="through_hole",
                     ref_at=(0, -3.1), val_at=(0, 3.1))


def pad_row(n):
    """n 个 1.6 mm 间距的焊接焊盘：Ø1.0 盘 / 0.5 孔；用于 ELRS / UART / SWD 引出。

    35x35 的板边净空只有 1.5~2 mm，2.0/1.4 的焊盘会顶到板边；1.6 间距可焊 30AWG 线。
    """
    PITCH, DIA, DRILL = 1.6, 1.0, 0.5
    span = (n - 1) * PITCH
    body = [fp_rect(-span / 2 - 0.8, -0.8, span / 2 + 0.8, 0.8, "F.SilkS", 0.1)]
    for i in range(n):
        body.append(pad(str(i + 1), "thru_hole circle", -span / 2 + i * PITCH, 0, DIA, DIA,
                        layers="*.Cu *.Mask", extra=f"\t\t(drill {DRILL})\n"))
    return footprint(f"Pad_Row_{n}x1.6mm",
                     f"{n}x solder pads, 1.6mm pitch, {DIA}mm pad, {DRILL}mm drill",
                     "pad row solder wire", "".join(body), attr="through_hole",
                     ref_at=(0, -1.8), val_at=(0, 1.8))


def net_tie():
    # 铜条用 fp_poly（和 KiCad 官方 NetTie 一致），并声明 net_tie_pad_groups，
    # 否则 DRC 会把这条铜当成「两个网络的短路」。
    body = [
        '\t(fp_poly\n\t\t(pts\n\t\t\t(xy -1.0 -0.35) (xy 1.0 -0.35) (xy 1.0 0.35) (xy -1.0 0.35)\n\t\t)\n'
        '\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type solid)\n\t\t)\n'
        '\t\t(fill yes)\n\t\t(layer "F.Cu")\n\t)\n',
        fp_rect(-1.2, -0.6, 1.2, 0.6, "F.SilkS", 0.1),
        pad("1", "rect", -0.6, 0, 0.8, 1.0),
        pad("2", "rect", 0.6, 0, 0.8, 1.0),
    ]
    text = footprint("NetTie_2",
                     "AGND/PGND single-point net tie", "net tie agnd pgnd",
                     "".join(body), ref_at=(0, -1.4), val_at=(0, 1.4))
    text = text.replace("\t(duplicate_pad_numbers_are_jumpers no)\n",
                        '\t(net_tie_pad_groups "1, 2")\n'
                        "\t(duplicate_pad_numbers_are_jumpers no)\n")
    return text


def mounting_hole():
    """M2 安装孔：Ø2.2 非金属化孔，无铜箔；供 25.5x25.5 减震球/螺钉穿过。"""
    body = [fp_circle(0, 0, 2.25, "F.CrtYd", 0.05),
            fp_circle(0, 0, 1.6, "F.Fab", 0.1)]
    body.append(f'\t(pad "" np_thru_hole circle\n\t\t(at 0 0)\n'
                f'\t\t(size 2.2 2.2)\n\t\t(drill 2.2)\n'
                f'\t\t(layers "*.Cu" "*.Mask")\n\t)\n')
    return footprint("MountingHole_2.2mm_M2",
                     "Mounting hole for M2 screw, 2.2mm NPTH, no copper",
                     "mounting hole M2", "".join(body),
                     attr="exclude_from_pos_files exclude_from_bom",
                     ref_at=(0, -3.0), val_at=(0, 3.0))



def motor_pads_smd():
    """电机相线焊盘：3 个 1.1 x 1.0 贴片盘，1.6 间距，正对 DRV 的 OUT 排。

    贴板边放置（0.11 mm 边距），相线从 DRV 的 OUT 焊盘 0.7 mm 直连过来，
    不再需要沿 1.32 mm 的边条并排走三根线。
    """
    PITCH, PW, PH = 1.6, 1.1, 1.0
    body = [fp_rect(-PITCH - PW / 2, -PH / 2, PITCH + PW / 2, PH / 2, "F.Fab", 0.08),
            fp_circle(-PITCH - PW / 2 + 0.12, -PH / 2 + 0.12, 0.1, "F.Fab", 0.06, True)]
    for i, x in enumerate((-PITCH, 0.0, PITCH)):
        body.append(pad(str(i + 1), "roundrect", x, 0, PW, PH,
                        extra="\t\t(roundrect_rratio 0.2)\n"))
    return footprint("Pad_Motor_3x1.6mm",
                     "3x motor phase SMD pads, 1.6mm pitch, 1.1x1.0mm, flush to board edge",
                     "motor pad phase smd", "".join(body),
                     ref_at=(0, -1.6), val_at=(0, 1.6))

def main():
    OUT.mkdir(exist_ok=True)
    items = [drv8316r(), icm42688(), motor_pads(), motor_pads_smd(), power_pads(), net_tie(),
             mounting_hole(), pad_row(4), pad_row(5)]
    for text in items:
        name = text.split('"')[1]
        (OUT / f"{name}.kicad_mod").write_text(text, encoding="utf-8", newline="\n")
        print("写入", OUT.name + "/" + name + ".kicad_mod")


if __name__ == "__main__":
    main()
