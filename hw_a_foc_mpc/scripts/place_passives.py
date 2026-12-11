"""
计算 BOM 里还没上板的无源器件的摆放位置（纯 Python，不依赖 pcbnew 对象绑定）。

输出 hw_a_foc_mpc/passives.json：[[ref, x, y, rot, side], ...]（板内坐标，+y 上）

规则
----
* 两引脚器件：取两网络之间最近的一对焊盘，放在中点附近，朝向沿连线
* 先放背面（正面被 MCU/DRV 占满）；找不到再放正面（USB 延长段一侧还空着）
* 多轮迭代：串联器件（LED+限流电阻）在第二轮才找得到对端
* 避让：焊盘包围盒 +0.35 mm、Ø4.5 孔禁布、板边 0.4 mm
"""

from __future__ import annotations

import csv
import json
import math
import pathlib
import re

PROJ = pathlib.Path(r"E:\Robots\zerodrone\hw_a_foc_mpc")
KFP = pathlib.Path(r"C:\Users\AnEsuoh\AppData\Local\Programs\KiCad\10.0\share\kicad\footprints")

CX = CY = 150.0
HALF = 17.5
Y_TOP = 28.5
HOLE = 12.75
KEEPOUT = 2.25
GAP = 0.85

PAD_RE = re.compile(
    r'\(pad "([^"]*)" (?:smd|thru_hole|np_thru_hole) \w+\s*\n\s*'
    r'\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)\s*\n\s*'
    r'\(size ([-0-9.]+) ([-0-9.]+)\)')


def resolve(fp: str) -> pathlib.Path:
    lib, _, name = fp.partition(":")
    if lib == "hw_a":
        return PROJ / "hw_a.pretty" / f"{name}.kicad_mod"
    return KFP / f"{lib}.pretty" / f"{name}.kicad_mod"


def fp_pads(path: pathlib.Path):
    out = []
    for m in PAD_RE.finditer(path.read_text(encoding="utf-8")):
        out.append((m.group(1), float(m.group(2)), float(m.group(3)),
                    float(m.group(5)), float(m.group(6))))
    return out


def rotate(x, y, deg):
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return x * c + y * s, x * s - y * c


def placed_rects(fp, cx, cy, rot, mirrored):
    out = []
    for pin, x, y, w, h in fp:
        if mirrored:
            x = -x
        hw, hh = w / 2, h / 2
        pts = [rotate(px, py, rot) for px in (x - hw, x + hw) for py in (y - hh, y + hh)]
        out.append((pin,
                    min(p[0] for p in pts) + cx, min(p[1] for p in pts) + cy,
                    max(p[0] for p in pts) + cx, max(p[1] for p in pts) + cy))
    return out


def inside_panel(x0, y0, x1, y1, m=0.4):
    if x0 < -HALF + m or x1 > HALF - m or y0 < -HALF + m or y1 > Y_TOP - m:
        return False
    for hx in (-HOLE, HOLE):
        for hy in (-HOLE, HOLE):
            dx = max(x0 - hx, 0, hx - x1)
            dy = max(y0 - hy, 0, hy - y1)
            if math.hypot(dx, dy) < KEEPOUT + m:
                return False
    return True


def overlap(a, b, gap=GAP):
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0]
                or a[3] + gap <= b[1] or b[3] + gap <= a[1])


def main():
    # 上一次算出的无源器件位置要先排除，否则会把它们当成已有器件（越摆越挤）
    pj_old = PROJ / "passives.json"
    skip_refs = set()
    if pj_old.exists():
        skip_refs = {r[0] for r in json.loads(pj_old.read_text(encoding="utf-8"))}

    occ_path = PROJ / "occupancy.json"
    rows = json.loads(occ_path.read_text(encoding="utf-8"))

    net_pads, occupied, placed = {}, [], set()
    for r in rows:
        if r["ref"] in skip_refs:
            continue
        if r["ref"]:
            placed.add(r["ref"])
        # 页面坐标 -> 板内坐标（+y 上）
        bx0, by0 = r["x0"] - CX, CY - r["y1"]
        bx1, by1 = r["x1"] - CX, CY - r["y0"]
        occupied.append((bx0, by0, bx1, by1, set(r["layers"])))
        if r["kind"] == "pad" and r["net"]:
            net_pads.setdefault(r["net"], []).append(
                ((bx0 + bx1) / 2, (by0 + by1) / 2))

    pin_net = {}
    with (PROJ / "netlist_hw_a.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            for item in row["pins"].split():
                ref, pin = item.rsplit(".", 1)
                pin_net[(ref, pin)] = row["net"]

    bom = {r["Designator"]: r for r in csv.DictReader((PROJ / "bom_hw_a.csv").open(encoding="utf-8"))}
    pending = [r for r in bom if r not in placed]
    result = []

    for _pass in range(4):
        still = []
        for ref in sorted(pending):
            row = bom[ref]
            path = resolve(row["Footprint"])
            if not path.exists():
                still.append(ref)
                continue
            fp = fp_pads(path)
            pins = [(pin, pin_net.get((ref, pin))) for pin, *_ in fp]
            pins = [(pin, net) for pin, net in pins if net]
            if len(pins) < 2:
                still.append(ref)
                continue

            max_r = 15.0
            if len(pins) == 2:
                a_list = net_pads.get(pins[0][1], [])
                b_list = net_pads.get(pins[1][1], [])
                if not a_list and not b_list:
                    still.append(ref)
                    continue
                if not a_list or not b_list:
                    # 只有一端已有焊盘（串联器件/分压）：贴着那一端放，下一轮再补另一端
                    anchor = (a_list or b_list)[0]
                    mid, ang, max_r = anchor, 0.0, 1.6
                else:
                    best = None
                    for a in a_list:
                        for b in b_list:
                            d = math.hypot(a[0] - b[0], a[1] - b[1])
                            if best is None or d < best[0]:
                                best = (d, a, b)
                    _, pa, pb = best
                    mid = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
                    ang = math.degrees(math.atan2(pb[1] - pa[1], pb[0] - pa[0]))
            else:
                pts = [q for net in {n for _, n in pins} for q in net_pads.get(net, [])]
                if not pts:
                    still.append(ref)
                    continue
                mid = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
                ang = 0.0

            done = False
            for side in ("B", "F"):
                mirr = side == "B"
                for rot_extra in (0, 90, 45, 135):
                    rot = ang + rot_extra
                    for r in [0.0] + [0.25 * k for k in range(1, int(max_r / 0.25) + 1)]:
                        for k in range(16 if r > 0 else 1):
                            a = 2 * math.pi * k / 16
                            x = mid[0] + r * math.cos(a)
                            y = mid[1] + r * math.sin(a)
                            rects = placed_rects(fp, x, y, rot, mirr)
                            good = True
                            for _, x0, y0, x1, y1 in rects:
                                if not inside_panel(x0, y0, x1, y1):
                                    good = False
                                    break
                                for ox0, oy0, ox1, oy1, lays in occupied:
                                    if side in lays and overlap((x0, y0, x1, y1),
                                                                (ox0, oy0, ox1, oy1)):
                                        good = False
                                        break
                                if not good:
                                    break
                            if good:
                                result.append([ref, round(x, 2), round(y, 2), round(rot, 1), side])
                                for _, x0, y0, x1, y1 in rects:
                                    occupied.append((x0, y0, x1, y1, {side}))
                                for pin, net in pins:
                                    net_pads.setdefault(net, []).append((x, y))
                                done = True
                                break
                        if done:
                            break
                    if done:
                        break
                if done:
                    break
            if not done:
                still.append(ref)
        pending = still
        if not pending:
            break

    (PROJ / "passives.json").write_text(json.dumps(result, ensure_ascii=False, indent=0),
                                        encoding="utf-8", newline="\n")
    print(f"摆放 {len(result)} 个，剩余 {len(pending)} 个未放下: {pending}")


if __name__ == "__main__":
    main()
