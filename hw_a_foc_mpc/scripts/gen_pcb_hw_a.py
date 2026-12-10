"""
生成 hw_a_foc_mpc/board_35x35.kicad_pcb（KiCad 10，4 层 1.6 mm）。

本脚本只做「板框 + 叠层 + 孔位 + 关键器件预摆放」：
  * 35 x 35 mm 板框，四角 R2
  * 4 x Ø2.2 mm NPTH @ 25.5 x 25.5（M2 减震球）
  * 每个孔 Ø4.5 mm 全层禁布（keepout zone）
  * 4 层：外 2 oz / 内 1 oz，总厚 1.6 mm
  * 锚点器件：MCU、4 x DRV8316R、IMU、晶振、Flash、Buck、电感、LDO、
    XT30、TVS、470µF、ELRS/UART3/SWD 焊盘排、4 角电机焊盘
  * 摆放前自动做三项检查：出板、钻孔禁布、器件铜箔互相干涉

其余 100+ 只阻容与按键、LED、USB-C 由人工/自动布线阶段补放，
区域预算见 hw_a_foc_mpc/PLACEMENT.md。

用法
----
  py -3 gen_pcb_hw_a.py            # 生成 + 检查
  py -3 gen_pcb_hw_a.py --check    # 只检查，不写文件
"""

from __future__ import annotations

import csv
import json
import math
import re
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
KFP = Path(r"C:\Users\AnEsuoh\AppData\Local\Programs\KiCad\10.0\share\kicad\footprints")

OUT = PROJ / "board_35x35.kicad_pcb"
NETLIST = PROJ / "netlist_hw_a.csv"
BOM = PROJ / "bom_hw_a.csv"

# ---------------------------------------------------------------- 板参数
BOARD = 35.0                    # 板宽（X）
BOARD_H = 46.0                  # 板高（Y）：35 方体 + 11 顶部延长段
HALF = BOARD / 2.0
Y_TOP = -HALF + BOARD_H         # 28.5，延长段顶边
CX = CY = 150.0                 # 板心在图纸上的位置
HOLE_XY = 12.75                 # 25.5 / 2
HOLE_DRILL = 2.2
KEEPOUT_R = 2.25                # Ø4.5 全层禁布
CORNER_R = 2.0

# Type-C 座子放在顶部延长段上，插口朝 +y 出板
J2_AT = (0.0, 23.3)

# 叠层：0.07 + 0.10 + 0.035 + 1.19 + 0.035 + 0.10 + 0.07 = 1.6 mm
STACKUP = [
    ("F.Cu", "copper", 0.07),
    ("dielectric 1", "prepreg", 0.10),
    ("In1.Cu", "copper", 0.035),
    ("dielectric 2", "core", 1.19),
    ("In2.Cu", "copper", 0.035),
    ("dielectric 3", "prepreg", 0.10),
    ("B.Cu", "copper", 0.07),
]

# ---------------------------------------------------------------- 预摆放
# 坐标：板内 +y 向上，原点在板心。旋转角为 KiCad 屏幕逆时针角。
#
# 旋转角约定：DRV8316R 的 OUTA/B/C 在封装下排（13..20 脚），
# 因此 0° / 180° / 270° / 90° 分别把 OUT 指向 -y / +y / +x / -x。
#
# 约束来源：MCU 焊盘实际占到 ±8.73 mm；4 颗 DRV 只能贴四条边的中点
# （本体 5x7，45° 放角上会与 Ø4.5 钻孔禁布冲突）。检查是「焊盘级」的，
# 器件本体可以压到别面或伸出板外，只要焊盘不撞。
ANCHORS = [
    ("U4",   0.00,   0.00,   0, "F"),   # STM32H743 LQFP-100
    ("U7",   0.00,  12.53, 180, "F"),   # DRV8316R 上（OUT 朝 +y）
    ("U9",   0.00, -12.53,   0, "F"),   # DRV8316R 下（OUT 朝 -y）
    ("U8",  12.53,   0.00, 270, "F"),   # DRV8316R 右（OUT 朝 +x）
    ("U10",-12.53,   0.00,  90, "F"),   # DRV8316R 左（OUT 朝 -x）
    ("J1",  -6.20,  15.20,   0, "F"),   # XT30 线束焊盘（上边左）
    ("J4", -16.00,  -8.00,  90, "F"),   # SWD 5 pad（左边下，竖排）
    ("J6",   0.00,  16.89, 180, "F"),   # 电机相线：正面贴片，正对 U7 的 OUT
    ("J3",   7.00, -16.00,   0, "F"),   # ELRS 4 pad（下边右）
    ("J5", -13.60, -16.00,   0, "F"),   # UART3 4 pad（下边左）
    ("J8",   0.00, -16.89,   0, "F"),   # 电机相线：正对 U9
    ("J7",  16.89,   0.00,  90, "F"),   # 电机相线：正对 U8
    ("J9", -16.89,   0.00, 270, "F"),   # 电机相线：正对 U10
]

# 需要自动搜位的器件：(位号, 面, 偏好目标点, 旋转)
# 正面被 MCU（焊盘到 ±8.73、外框到 ±9.15）和 4 颗 DRV 占满，只剩 2.4 mm 宽的边条，
# 所以除对外焊盘外，全部小器件放背面（4 个象限，避开 4 条 DRV 散热过孔带）。
AUTO = [
    ("U5", "B", (-9.5, 6.0), 0),     # ICM-42688-P：背面左下象限
    ("Y1", "B", (-9.5, -2.0), 0),    # 25 MHz
    ("U6", "B", (9.5, -6.5), 0),     # W25Q128：背面右下象限
    ("U1", "B", (9.5, 8.5), 0),      # TPS54302
    ("L1", "B", (4.5, 11.0), 0),     # 10 µH（Buck 电感）
    ("U2", "B", (-4.5, -11.0), 0),   # AP2112K
    ("U3", "B", (2.0, -9.0), 0),     # TPS7A2033
    ("D1", "B", (11.0, 2.0), 90),    # SMBJ15CA
    ("C1", "B", (0.0, -4.0), 0),     # 470 µF/25V：背面中央偏下
]

GRID = 0.1
GAP = 0.30          # 同面焊盘最小间距
GAP_TH = 0.60       # 跨面通孔焊盘间距（近似 courtyard 宽度）
EDGE = 0.40         # 焊盘到板边
HOLE_GAP = 0.35     # 焊盘到 Ø4.5 禁布圆的额外余量（覆盖 courtyard）


def _valid(pads, crtyd, others, side):
    for _n, x0, y0, x1, y1, _t in pads:
        if not inside_board(x0, y0, x1, y1, EDGE):
            return False
        for hx in (-HOLE_XY, HOLE_XY):
            for hy in (-HOLE_XY, HOLE_XY):
                dx = max(x0 - hx, 0, hx - x1)
                dy = max(y0 - hy, 0, hy - y1)
                if math.hypot(dx, dy) < KEEPOUT_R + HOLE_GAP:
                    return False

    cx0, cy0, cx1, cy1 = crtyd
    for _n, x0, y0, x1, y1, _t in pads:
        for oside, opads, ocrt in others:
            same = oside == side
            for _m, ox0, oy0, ox1, oy1, ot in opads:
                gap = GAP
                if not same:
                    if not ot:
                        continue        # 别面的贴片焊盘与本器件无关
                    gap = GAP_TH
                if max(ox0 - x1, x0 - ox1) < gap and max(oy0 - y1, y0 - oy1) < gap:
                    return False
            if same:
                # 外框不能重叠（KiCad 的 courtyards_overlap）
                if max(ocrt[0] - cx1, cx0 - ocrt[2]) < 0 and \
                        max(ocrt[1] - cy1, cy0 - ocrt[3]) < 0:
                    return False
            else:
                # 别面的通孔焊盘不能落进本器件的外框（pth_inside_courtyard）
                for _m, ox0, oy0, ox1, oy1, ot in opads:
                    if not ot:
                        continue
                    if max(ox0 - cx1, cx0 - ox1) < 0 and max(oy0 - cy1, cy0 - oy1) < 0:
                        return False
    return True


def solve(bom, pads_cache):
    """固定锚点 + 按目标点半径递增的贪心搜位；返回 (placement, sides, pads_by_ref)。"""
    placement = []
    sides = {}
    pads_by_ref = {}
    crt_by_ref = {}

    def commit(ref, x, y, rot, side):
        mir = side == "B"
        placement.append((ref, float(x), float(y), rot, side))
        sides[ref] = side
        pads_by_ref[ref] = placed_pads(pads_cache[ref], x, y, rot, mirrored=mir)
        crt_by_ref[ref] = placed_courtyard(pads_cache[ref], x, y, rot, mirrored=mir)

    for ref, x, y, rot, side in ANCHORS:
        commit(ref, x, y, rot, side)

    for ref, side, (tx, ty), rot in AUTO:
        others = [(sides[r], pads_by_ref[r], crt_by_ref[r]) for r in pads_by_ref]
        best = None
        r = 0.0
        while r <= 26.0 and best is None:
            steps = 1 if r == 0 else max(8, int(2 * math.pi * r / GRID))
            for k in range(steps):
                ang = 2 * math.pi * k / steps
                x = round((tx + r * math.cos(ang)) / GRID) * GRID
                y = round((ty + r * math.sin(ang)) / GRID) * GRID
                mir = side == "B"
                pads = placed_pads(pads_cache[ref], x, y, rot, mirrored=mir)
                crt = placed_courtyard(pads_cache[ref], x, y, rot, mirrored=mir)
                if _valid(pads, crt, others, side):
                    best = (round(x, 1), round(y, 1))
                    break
            r += GRID
        if best is None:
            raise RuntimeError(f"{ref} 在 35x35 上找不到合法位置")
        commit(ref, best[0], best[1], rot, side)

    # Type-C 座子放在顶部延长段上（不走方形区的搜位，手动定）
    commit("J2", J2_AT[0], J2_AT[1], 180, "F")

    # 114 个无源器件：位置由 place_passives.py 算好（纯几何 + 网表），这里直接落板
    pj = PROJ / "passives.json"
    if pj.exists():
        for ref, x, y, rot, side in json.loads(pj.read_text(encoding="utf-8")):
            commit(ref, x, y, rot, side)

    return placement, sides, pads_by_ref


# ---------------------------------------------------------------- 网络
def load_nets():
    """net -> [(ref, pin)]  与  ref -> {pin: net}。"""
    net_pins: dict[str, list[tuple[str, str]]] = {}
    ref_pin_net: dict[tuple[str, str], str] = {}
    with NETLIST.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            pins = row["pins"].split()
            net_pins[row["net"]] = [tuple(p.rsplit(".", 1)) for p in pins]
            for ref, pin in net_pins[row["net"]]:
                ref_pin_net[(ref, pin)] = row["net"]
    return net_pins, ref_pin_net


def load_bom():
    out = {}
    with BOM.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            out[row["Designator"]] = (row["Value"], row["Footprint"])
    return out


# ---------------------------------------------------------------- 封装
def fp_paths():
    """lib 名 -> 目录（项目表 + 全局表）。"""
    import os
    libs = {}
    tables = [PROJ / "fp-lib-table",
              Path(os.environ["APPDATA"]) / "kicad" / "10.0" / "fp-lib-table"]
    for table in tables:
        if not table.exists():
            continue
        for name, uri in re.findall(r'\(name "([^"]+)"\)\s*\(type "KiCad"\)\s*\(uri "([^"]+)"\)',
                                    table.read_text(encoding="utf-8-sig")):
            libs[name] = Path(uri.replace("${KIPRJMOD}", str(PROJ)))
    return libs


LIBS = fp_paths()


def resolve(fp: str) -> Path:
    lib, _, name = fp.partition(":")
    root = LIBS.get(lib)
    if root is None:
        raise KeyError(f"封装库未注册: {lib}")
    return root / f"{name}.kicad_mod"


PAD_RE = re.compile(
    r'\(pad "([^"]*)" (?:smd|thru_hole|np_thru_hole) \w+\s*\n\s*'
    r'\(at ([-0-9.]+) ([-0-9.]+)[^)]*\)\s*\n\s*\(size ([-0-9.]+) ([-0-9.]+)\)')


def pad_rects(text: str):
    """每个焊盘的铜箔矩形（封装坐标，+y 向下）：[(num, x0, y0, x1, y1, thru)]。"""
    out = []
    for m in PAD_RE.finditer(text):
        num = m.group(1)
        x, y, w, h = (float(g) for g in m.groups()[1:])
        thru = "thru_hole" in m.group(0)
        out.append((num, x - w / 2, y - h / 2, x + w / 2, y + h / 2, thru))
    return out


def pad_bbox(text: str):
    """只按焊盘铜箔算外框（封装坐标，+y 向下）。"""
    xs, ys = [], []
    for m in PAD_RE.finditer(text):
        x, y, w, h = (float(g) for g in m.groups()[1:])
        xs += [x - w / 2, x + w / 2]
        ys += [y - h / 2, y + h / 2]
    if not xs:
        raise ValueError("封装里没有焊盘")
    return min(xs), min(ys), max(xs), max(ys)


def rotate(x, y, deg):
    """封装局部坐标（+y 向下）-> 板内坐标（+y 向上）的旋转。

    实测校验（pcbnew 读回 board_35x35）：
      U7  rot 0   : (x, y) -> (x, -y)
      U10 rot 270 : (x, y) -> (-y, -x)
    即先翻转 y，再按 θ 逆时针旋转。
    """
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return x * c + y * s, x * s - y * c


def placed_pads(fp_text, cx, cy, rot, mirrored=False):
    """器件在板内坐标（+y 上）的焊盘矩形：[(refpin, x0, y0, x1, y1, thru)]。"""
    out = []
    for num, x0, y0, x1, y1, thru in pad_rects(fp_text):
        if mirrored:
            x0, x1 = -x1, -x0
        pts = [rotate(px, py, rot) for px in (x0, x1) for py in (y0, y1)]
        out.append((num,
                    min(p[0] for p in pts) + cx, min(p[1] for p in pts) + cy,
                    max(p[0] for p in pts) + cx, max(p[1] for p in pts) + cy,
                    thru))
    return out


def placed_bbox(fp_text, cx, cy, rot):
    """器件在板内坐标（+y 上）的铜箔外框。"""
    x0, y0, x1, y1 = pad_bbox(fp_text)
    pts = [rotate(px, py, rot) for px in (x0, x1) for py in (y0, y1)]
    return (min(p[0] for p in pts) + cx, min(p[1] for p in pts) + cy,
            max(p[0] for p in pts) + cx, max(p[1] for p in pts) + cy)


CRTYD_RE = re.compile(
    r"\(fp_(?:line|rect)[\s\S]{0,200}?\(layer \"F\.CrtYd\"\)|"
    r"\(fp_rect\s*\n\s*\(start ([-0-9.]+) ([-0-9.]+)\)\s*\n\s*\(end ([-0-9.]+) ([-0-9.]+)\)"
    r"[\s\S]{0,200}?\(layer \"F\.CrtYd\"\)")


def placed_courtyard(fp_text, cx, cy, rot, mirrored=False):
    """器件外框（F.CrtYd 的包围盒；没有 courtyard 就用焊盘外框 +0.25）。"""
    xs, ys = [], []
    for m in re.finditer(r"\(fp_line\s*\n\s*\(start ([-0-9.]+) ([-0-9.]+)\)\s*\n"
                         r"\s*\(end ([-0-9.]+) ([-0-9.]+)\)[\s\S]{0,160}?\(layer \"F\.CrtYd\"\)", fp_text):
        x1, y1, x2, y2 = map(float, m.groups())
        xs += [x1, x2]
        ys += [y1, y2]
    for m in re.finditer(r"\(fp_rect\s*\n\s*\(start ([-0-9.]+) ([-0-9.]+)\)\s*\n"
                         r"\s*\(end ([-0-9.]+) ([-0-9.]+)\)[\s\S]{0,160}?\(layer \"F\.CrtYd\"\)", fp_text):
        x1, y1, x2, y2 = map(float, m.groups())
        xs += [x1, x2]
        ys += [y1, y2]
    if not xs:
        x0, y0, x1, y1 = pad_bbox(fp_text)
        xs, ys = [x0 - 0.25, x1 + 0.25], [y0 - 0.25, y1 + 0.25]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    if mirrored:
        x0, x1 = -x1, -x0
    pts = [rotate(px, py, rot) for px in (x0, x1) for py in (y0, y1)]
    return (min(p[0] for p in pts) + cx, min(p[1] for p in pts) + cy,
            max(p[0] for p in pts) + cx, max(p[1] for p in pts) + cy)


# ---------------------------------------------------------------- 检查
def check(pads_by_ref, sides, margin=0.20):
    """焊盘级检查：出板 / 钻孔禁布 / 同面焊盘间距。

    通孔焊盘贯穿全板，所以与两面都要比。
    """
    problems = []
    edge = 0.25

    for ref, pads in pads_by_ref.items():
        edge_m = 0.10 if ref in ("J6", "J7", "J8", "J9") else 0.25
        for num, x0, y0, x1, y1, _thru in pads:
            if not inside_board(x0, y0, x1, y1, edge_m):
                problems.append(
                    f"出板 {ref}.{num}: x[{x0:.2f},{x1:.2f}] y[{y0:.2f},{y1:.2f}]")
                break

    for ref, pads in pads_by_ref.items():
        for num, x0, y0, x1, y1, _thru in pads:
            for hx in (-HOLE_XY, HOLE_XY):
                for hy in (-HOLE_XY, HOLE_XY):
                    dx = max(x0 - hx, 0, hx - x1)
                    dy = max(y0 - hy, 0, hy - y1)
                    if math.hypot(dx, dy) < KEEPOUT_R:
                        problems.append(
                            f"侵入 Ø4.5 禁布 {ref}.{num}: 距孔({hx:+.2f},{hy:+.2f}) "
                            f"{math.hypot(dx, dy):.2f} mm")

    refs = sorted(pads_by_ref)
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            if sides[a] != sides[b] and not (
                    any(p[5] for p in pads_by_ref[a]) or any(p[5] for p in pads_by_ref[b])):
                continue
            for na, ax0, ay0, ax1, ay1, athru in pads_by_ref[a]:
                for nb, bx0, by0, bx1, by1, bthru in pads_by_ref[b]:
                    if not (athru or bthru) and sides[a] != sides[b]:
                        continue
                    gx = max(bx0 - ax1, ax0 - bx1)
                    gy = max(by0 - ay1, ay0 - by1)
                    if gx < margin and gy < margin:
                        problems.append(
                            f"焊盘太近 {a}.{na}/{b}.{nb}: "
                            f"横向 {gx:+.2f} mm, 纵向 {gy:+.2f} mm")
    return problems


# ---------------------------------------------------------------- 写 PCB
def smooth_rect():
    """35x35 圆角矩形边线（板内坐标，+y 上）。"""
    a = HALF - CORNER_R
    segs = []
    for sx, sy, ax, ay, bx, by in (
            (1, 0, a, HALF, -a, None), (0, -1, None, None, None, None)):
        pass
    # 直接给出 4 段直线 + 4 段圆弧（起点/中点/终点）
    return [
        ("line", (-a, HALF), None, (a, HALF)),
        ("arc", (a, HALF), None, None),   # 占位，下面单独算
    ]


def outline_segments():
    """板框：35 x BOARD_H 的圆角矩形（R2 四角）。"""
    a = HALF - CORNER_R
    t = Y_TOP - CORNER_R
    r = CORNER_R
    k = r / math.sqrt(2.0)          # 45° 圆弧中点：圆心 + k（x/y 同号）
    return [
        ("line", (-a, Y_TOP), None, (a, Y_TOP)),
        ("arc", (a, Y_TOP), (a + k, t + k), (HALF, t)),
        ("line", (HALF, t), None, (HALF, -a)),
        ("arc", (HALF, -a), (a + k, -a - k), (a, -HALF)),
        ("line", (a, -HALF), None, (-a, -HALF)),
        ("arc", (-a, -HALF), (-a - k, -a - k), (-HALF, -a)),
        ("line", (-HALF, -a), None, (-HALF, t)),
        ("arc", (-HALF, t), (-a - k, t + k), (-a, Y_TOP)),
    ]


def inside_board(x0, y0, x1, y1, m=0.25):
    """矩形是否落在板内（含顶部延长段）。"""
    return (x0 >= -HALF + m and x1 <= HALF - m
            and y0 >= -HALF + m and y1 <= Y_TOP - m)


def outline_polygon(inset: float, step: float = 1.0):
    """板框内缩后的闭合多边形（页面坐标），用于铺铜。

    inset 为负表示外扩；四角按 R 内缩后仍是圆角。
    """
    hx = HALF + inset            # 半宽
    y0 = -HALF - inset           # 底边（板内坐标）
    y1 = Y_TOP + inset           # 顶边
    r = max(0.2, CORNER_R + inset)
    pts = []

    def arc(cx, cy, a0, a1):
        n = max(3, int(abs(math.radians(a1 - a0)) * r / step) + 1)
        for i in range(n + 1):
            ang = math.radians(a0 + (a1 - a0) * i / n)
            bx, by = cx + r * math.cos(ang), cy + r * math.sin(ang)
            pts.append((CX + bx, CY - by))

    # 逆时针（板内坐标 +y 上）：底边 -> 右下角 -> 右边 -> 右上 -> 顶边 -> 左上 -> 左边 -> 左下
    arc(hx - r, y0 + r, -90, 0)          # 右下角
    arc(hx - r, y1 - r, 0, 90)           # 右上角
    arc(-hx + r, y1 - r, 90, 180)        # 左上角
    arc(-hx + r, y0 + r, 180, 270)       # 左下角
    return pts


def newton_uuid(*parts):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "hw_a/" + "/".join(map(str, parts))))


def drop_fp_text(text: str) -> str:
    """删掉封装里的 (fp_text ...) 图元（背面封装不需要，且会触发非镜像文字告警）。"""
    out = []
    i = 0
    key = "\t(fp_text"
    while True:
        j = text.find(key, i)
        if j < 0:
            out.append(text[i:])
            break
        out.append(text[i:j])
        depth, k = 0, j
        while True:
            ch = text[k]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        i = k + 1
        while i < len(text) and text[i] == "\n":
            i += 1
            break
    return "".join(out)


def flip_to_back(text: str) -> str:
    """把封装整体镜像到背面：x -> -x，F.* 层换 B.*。

    KiCad 的「翻面」就是关于 Y 轴镜像，配合 (layer "B.Cu")。
    """
    t = text
    # 焊盘 / 图形 / 文本的 x 取反
    t = re.sub(r"\(at ([-0-9.]+) ([-0-9.]+)( [0-9.]+)?\)",
               lambda m: f"(at {-float(m.group(1)):g} {m.group(2)}{m.group(3) or ''})", t)
    t = re.sub(r"\(start ([-0-9.]+) ([-0-9.]+)\)",
               lambda m: f"(start {-float(m.group(1)):g} {m.group(2)})", t)
    t = re.sub(r"\(end ([-0-9.]+) ([-0-9.]+)\)",
               lambda m: f"(end {-float(m.group(1)):g} {m.group(2)})", t)
    t = re.sub(r"\(mid ([-0-9.]+) ([-0-9.]+)\)",
               lambda m: f"(mid {-float(m.group(1)):g} {m.group(2)})", t)
    t = re.sub(r"\(center ([-0-9.]+) ([-0-9.]+)\)",
               lambda m: f"(center {-float(m.group(1)):g} {m.group(2)})", t)
    t = re.sub(r"\(xy ([-0-9.]+) ([-0-9.]+)\)",
               lambda m: f"(xy {-float(m.group(1)):g} {m.group(2)})", t)
    # 层名
    for a, b in (("F.Cu", "B.Cu"), ("F.Paste", "B.Paste"), ("F.Mask", "B.Mask"),
                 ("F.SilkS", "B.SilkS"), ("F.Fab", "B.Fab"), ("F.CrtYd", "B.CrtYd")):
        t = t.replace(f'"{a}"', f'"{b}"')
    # 背面文字要镜像，否则 kicad-cli 报 nonmirrored_text_on_back_layer
    t = re.sub(r"\(effects \(font \(size ([-0-9.]+) ([-0-9.]+)\) \(thickness ([-0-9.]+)\)\)\)",
               r"(effects (font (size \1 \2) (thickness \3)) (justify mirror))", t)
    return t


def hide_text(body: str) -> str:
    """把 Reference / Value 挪到 Fab 层并隐藏。

    35 mm 板上没有放位号丝印的空间，位号留给装配图（Fab 层）。
    """
    for key in ("Reference", "Value"):
        i = body.find(f'(property "{key}"')
        if i < 0:
            continue
        j = body.find("(layer ", i)
        if j < 0:
            continue
        k = body.find(")", j) + 1
        body = body[:j] + '(layer "F.Fab")\n\t\t(hide yes)' + body[k:]
    return body


def strip_fp(text: str):
    """把 .kicad_mod 变成可嵌入 pcb 的 footprint 主体。"""
    body = text
    body = re.sub(r'^\(footprint "[^"]*"\n', "", body)
    body = re.sub(r"^\s*\(version [^)]*\)\n", "", body, flags=re.M)
    body = re.sub(r'^\s*\(generator "[^"]*"\)\n', "", body, flags=re.M)
    body = re.sub(r"^\s*\(embedded_fonts no\)\n", "", body, flags=re.M)
    body = body.rstrip()
    assert body.endswith(")"), "封装主体没有闭合"
    return body[:-1]


def inject_pads(body: str, ref: str, ref_pin_net, rot: float = 0) -> str:
    """给每个 pad 加角度、net 与 uuid。

    KiCad 的 pad (at x y) 里 x/y 是封装局部坐标（实例旋转时由 KiCad 旋转位置），
    但**焊盘形状的角度是绝对的**：封装转 90°，每个 pad 也必须写 90。
    """
    out = []
    i = 0
    while True:
        m = re.compile(r'\t\(pad "([^"]*)"').search(body, i)
        if not m:
            out.append(body[i:])
            break
        out.append(body[i:m.start()])
        # 找该 pad 块的闭合括号
        depth = 0
        j = m.start()
        while True:
            ch = body[j]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        block = body[m.start():j + 1]
        num = m.group(1)
        net = ref_pin_net.get((ref, num)) if num else None
        if rot:
            block = re.sub(r"\(at ([-0-9.]+) ([-0-9.]+)\)",
                           lambda mm: f"(at {mm.group(1)} {mm.group(2)} {rot:g})",
                           block, count=1)
        extra = f'\n\t\t(uuid "{newton_uuid("pad", ref, num, m.start())}")'
        if net is not None:
            extra += f'\n\t\t(net {NETNO[net]} "{net}")'
        out.append(block[:-1].rstrip("\n\t") + extra + "\n\t)")
        i = j + 1
    return "".join(out)


NETNO: dict[str, int] = {}


def emit(bom, ref_pin_net, net_pins, placement):
    lines = []
    a = lines.append

    a("(kicad_pcb")
    a("  (version 20240108)")
    a('  (generator "gen_pcb_hw_a.py")')
    a("  (general")
    a("    (thickness 1.6)")
    a("    (legacy_teardrops no)")
    a("  )")
    a('  (paper "A4")')
    a("  (layers")
    a('    (0 "F.Cu" signal)')
    a('    (1 "In1.Cu" power)')
    a('    (2 "In2.Cu" power)')
    a('    (31 "B.Cu" signal)')
    a('    (36 "B.SilkS" user "B.Silkscreen")')
    a('    (37 "F.SilkS" user "F.Silkscreen")')
    a('    (38 "B.Mask" user)')
    a('    (39 "F.Mask" user)')
    a('    (44 "Edge.Cuts" user)')
    a('    (48 "B.Fab" user)')
    a('    (49 "F.Fab" user)')
    a("  )")
    a("  (setup")
    a("    (stackup")
    for name, kind, th in STACKUP:
        if kind == "copper":
            a(f'      (layer "{name}" (type "copper") (thickness {th:g}))')
        else:
            a(f'      (layer "{name}" (type "{kind}") (thickness {th:g}) (material "FR4"))')
    a('      (copper_finish "ENIG")')
    a("    )")
    a("    (pad_to_mask_clearance 0)")
    a("  )")

    a('  (net 0 "")')
    for i, net in enumerate(sorted(net_pins), start=1):
        NETNO[net] = i
        a(f'  (net {i} "{net}")')

    # 板框
    for kind, p0, pmid, p1 in outline_segments():
        x0, y0 = CX + p0[0], CY - p0[1]
        x1, y1 = CX + p1[0], CY - p1[1] if p1 else (0, 0)
        u = newton_uuid("edge", kind, p0)
        if kind == "line":
            a(f'  (gr_line (start {x0:g} {y0:g}) (end {x1:g} {y1:g}) '
              f'(stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{u}"))')
        else:
            mx, my = CX + pmid[0], CY - pmid[1]
            a(f'  (gr_arc (start {x0:g} {y0:g}) (mid {mx:g} {my:g}) (end {x1:g} {y1:g}) '
              f'(stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{u}"))')

    # 电源/地平面：In1 = PGND，In2 = VBAT（整板，孔禁布区自动挖掉）
    for layer, net, inset in (("In1.Cu", "PGND", 0.40), ("In2.Cu", "VBAT", 0.60)):
        pts = outline_polygon(-inset)
        a(f'  (zone (net {NETNO[net]}) (net_name "{net}") (layer "{layer}") '
          f'(uuid "{newton_uuid("plane", layer, net)}")')
        a("    (hatch edge 0.5)")
        a("    (connect_pads yes (clearance 0.25))")
        a("    (min_thickness 0.25)")
        a("    (fill (thermal_gap 0.35) (thermal_bridge_width 0.4))")
        a("    (polygon (pts")
        for px, py in pts:
            a(f"      (xy {px:.4f} {py:.4f})")
        a("    ))")
        a("  )")

    # 钻孔禁布（Ø4.5，全层）
    for hx in (-HOLE_XY, HOLE_XY):
        for hy in (-HOLE_XY, HOLE_XY):
            pts = []
            for k in range(24):
                ang = 2 * math.pi * k / 24
                pts.append((CX + hx + KEEPOUT_R * math.cos(ang),
                            CY - hy - KEEPOUT_R * math.sin(ang)))
            a(f'  (zone (net 0) (net_name "") (layers "F.Cu" "In1.Cu" "In2.Cu" "B.Cu") '
              f'(uuid "{newton_uuid("ko", hx, hy)}")')
            a("    (hatch edge 0.5)")
            a("    (connect_pads (clearance 0))")
            a("    (min_thickness 0.25)")
            a("    (keepout (tracks not_allowed) (vias not_allowed) (pads allowed) "
              "(copperpour not_allowed) (footprints allowed))")
            a("    (polygon (pts")
            for px, py in pts:
                a(f"      (xy {px:.4f} {py:.4f})")
            a("    ))")
            a("  )")

    # 安装孔：直接嵌入 hw_a.pretty 里的同一个封装，避免 lib_footprint_issues
    hole_fp = resolve("hw_a:MountingHole_2.2mm_M2")
    hole_text = hole_fp.read_text(encoding="utf-8")
    for n, (hx, hy) in enumerate(((-HOLE_XY, -HOLE_XY), (HOLE_XY, -HOLE_XY),
                                  (HOLE_XY, HOLE_XY), (-HOLE_XY, HOLE_XY)), start=1):
        X, Y = CX + hx, CY - hy
        body = strip_fp(hole_text)
        body = body.replace('(property "Reference" "REF**"',
                            f'(property "Reference" "H{n}"')
        a(f'  (footprint "hw_a:MountingHole_2.2mm_M2" (layer "F.Cu") '
          f'(uuid "{newton_uuid("mh", n)}")')
        a(f"    (at {X:g} {Y:g})")
        a(body)
        a("  )")

    # 器件
    for ref, x, y, rot, side in placement:
        value, fp = bom[ref]
        path = resolve(fp)
        text = path.read_text(encoding="utf-8")
        body = strip_fp(text)
        if side == "B":
            body = flip_to_back(body)
            body = drop_fp_text(body)
        body = hide_text(body)
        body = inject_pads(body, ref, ref_pin_net, rot)
        body = body.replace('(property "Reference" "REF**"', f'(property "Reference" "{ref}"')
        body = body.replace(f'(property "Value" "{path.stem}"', f'(property "Value" "{value}"')
        X, Y = CX + x, CY - y
        layer = "B.Cu" if side == "B" else "F.Cu"
        a(f'  (footprint "{fp}" (layer "{layer}") (uuid "{newton_uuid("fp", ref)}")')
        a(f"    (at {X:g} {Y:g} {rot})")
        a(body)
        a("  )")

    # DRV8316R 的 PGND 引脚（12/15/18/21）用短铜皮并到散热焊盘，
    # 散热焊盘上已有 15 个通孔过孔直达 In1 的 PGND 平面。
    PGND_TIES = [((-2.35, 2.75), (-1.65, 2.75)),    # 12
                 ((-0.75, 3.35), (-0.75, 2.65)),    # 15
                 ((0.75, 3.35), (0.75, 2.65)),      # 18
                 ((2.35, 2.75), (1.65, 2.75))]      # 21
    for ref, x, y, rot, side in placement:
        if not ref.startswith("U") or ref in ("U1", "U2", "U3", "U4", "U5", "U6"):
            continue
        c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        for (lx0, ly0), (lx1, ly1) in PGND_TIES:
            pts = []
            for lx, ly in ((lx0, ly0), (lx1, ly1)):
                bx, by = lx * c + ly * s, lx * s - ly * c
                pts.append((CX + x + bx, CY - (y + by)))
            a(f'  (segment (start {pts[0][0]:.4f} {pts[0][1]:.4f}) '
              f'(end {pts[1][0]:.4f} {pts[1][1]:.4f}) (width 0.2) '
              f'(layer "F.Cu") (net {NETNO["PGND"]}) '
              f'(uuid "{newton_uuid("pgnd", ref, lx0, ly0)}"))')

    a(")")
    return "\n".join(lines) + "\n"


def main():
    net_pins, ref_pin_net = load_nets()
    bom = load_bom()

    pads_cache, missing = {}, []
    refs = [a[0] for a in ANCHORS] + [a[0] for a in AUTO] + ["J2"]
    pj = PROJ / "passives.json"
    if pj.exists():
        refs += [r[0] for r in json.loads(pj.read_text(encoding="utf-8"))]
    for ref in refs:
        value, fp = bom[ref]
        path = resolve(fp)
        if not path.exists():
            missing.append((ref, fp, path))
            continue
        pads_cache[ref] = resolve(fp).read_text(encoding="utf-8")

    if missing:
        print("缺少封装文件：")
        for ref, fp, p in missing:
            print(f"  {ref:4s} {fp:56s} -> {p}")
        return 1

    placement, sides, pads_by_ref = solve(bom, pads_cache)

    print(f"预摆放 {len(placement)} 个器件")
    problems = check(pads_by_ref, sides)
    if problems:
        print(f"\n检查发现 {len(problems)} 条问题：")
        for p in problems:
            print("  " + p)
    else:
        print("检查通过：无出板、无钻孔禁布侵入、无焊盘干涉")

    for ref, x, y, rot, side in placement:
        print(f"  {ref:4s} {side}  ({x:+7.2f}, {y:+7.2f})  rot={rot:3.0f}")

    if "--check" in sys.argv:
        return 0 if not problems else 1

    text = emit(bom, ref_pin_net, net_pins, placement)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"\n写入 {OUT.name}（{len(text) / 1024:.1f} kB）")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
