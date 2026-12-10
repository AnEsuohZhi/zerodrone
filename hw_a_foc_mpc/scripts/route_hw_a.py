"""
grid A* 布线器：给 board_35x35.kicad_pcb 补走线。

策略
----
* 走线层：F.Cu / B.Cu（0.2 mm 栅格、8 方向、0.25 mm 线宽、0.2 mm 间距）
* 平面层：In1=PGND / In2=VBAT，不布线；电源网络用「焊盘 -> 就近合法过孔」接平面
* 每个网络按 MST 顺序连接；已连通的子树继续向外长
* 布线顺序：电机相线 -> 电源 -> 短信号 -> 其余

用法
----
  py -3 route_hw_a.py            # 布线并写回 board_35x35.kicad_pcb
  py -3 route_hw_a.py --dry      # 只统计可行性，不写文件
"""

from __future__ import annotations

import heapq
import math
import pathlib
import re
import sys
import uuid

PCB = pathlib.Path(r"E:\Robots\zerodrone\hw_a_foc_mpc\board_35x35.kicad_pcb")

RES = 0.2                 # 栅格 mm
W_SIG = 0.20              # 信号线宽
W_PWR = 0.5               # 功率线宽
CLEAR = 0.2               # 间距
VIA_D, VIA_DRILL = 0.6, 0.3
VIA_COST = 14             # 换层代价（栅格步数）
HALO = 2                  # 焊盘光晕（格）
HALO_TRACE = 3            # 走线光晕：0.5 线宽时 0.25+0.2 -> 3 格

HALF = 17.5
Y_TOP = 28.5
CX = CY = 150.0
HOLE_XY = 12.75
KEEPOUT_R = 2.25

PLANE_NETS = {"PGND", "VBAT"}
POWER_NETS = {"+5V", "+3V3_DIG", "+3V3_ANA", "VBUS_5V"}
MOTOR = {f"M{m}_{p}" for m in range(1, 5) for p in "ABC"}

X0, Y0 = CX - HALF - 1.0, CY - Y_TOP - 1.0
NX = int((2 * HALF + 2.0) / RES) + 1
NY = int((Y_TOP + HALF + 2.0) / RES) + 1
LAYERS = ("F.Cu", "B.Cu")
L = {name: i for i, name in enumerate(LAYERS)}


def to_grid(x, y):
    """页面坐标 -> 栅格"""
    return int(round((x - X0) / RES)), int(round((y - Y0) / RES))


def to_page(gx, gy):
    return X0 + gx * RES, Y0 + gy * RES


# ---------------------------------------------------------------- 解析
PAD_RE = re.compile(
    r'\(pad "([^"]*)" (smd|thru_hole|np_thru_hole) \w+\s*\n\s*'
    r'\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)\s*\n\s*'
    r'\(size ([-0-9.]+) ([-0-9.]+)\)')
NET_RE = re.compile(r'\(net (\d+) "([^"]*)"\)')


def parse_pads(text):
    """优先读 pcbnew 导出的 pads.json（绝对坐标，唯一真值）。"""
    import json
    pj = PCB.parent / "pads.json"
    if pj.exists():
        data = json.loads(pj.read_text(encoding="utf-8"))
        for p in data:
            p["ang"] = 0.0            # 已按轴对齐矩形处理（见下）
        return data
    return _parse_pads_text(text)


def _parse_pads_text(text):
    pads = []
    for fm in re.finditer(r'\(footprint "([^"]+)"\s*\(layer "(F|B)\.Cu"\)\s*'
                          r'\(uuid "[^"]*"\)\s*\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)', text):
        body_end = text.find("\n  (footprint ", fm.end())
        body = text[fm.end():body_end if body_end > 0 else len(text)]
        rm = re.search(r'\(property "Reference" "([^"]+)"', body)
        ref = rm.group(1) if rm else "?"
        rot = float(fm.group(5) or 0)
        fx, fy = float(fm.group(3)), float(fm.group(4))
        for pm in re.finditer(r'\(pad "([^"]*)" (smd|thru_hole|np_thru_hole) \w+\s*'
                              r'\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)\s*'
                              r'\(size ([-0-9.]+) ([-0-9.]+)\)', body):
            num, kind = pm.group(1), pm.group(2)
            lx, ly = float(pm.group(3)), float(pm.group(4))
            w, h = float(pm.group(6)), float(pm.group(7))
            # 位置按封装旋转，形状角度用 pad 自己写的绝对角（KiCad 的约定）
            ang = float(pm.group(5) or 0)
            cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            px = fx + lx * cr - ly * sr
            py = fy + lx * sr + ly * cr
            tail = body[pm.end():pm.end() + 200]
            nm = NET_RE.search(tail)
            net = nm.group(2) if nm else ""
            pads.append(dict(ref=ref, num=num, net=net, x=px, y=py,
                             w=w, h=h, ang=ang, thru=kind != "smd", side=fm.group(2)))
    return pads


# ---------------------------------------------------------------- 栅格
class Grid:
    def __init__(self):
        # owner[layer][i] = 净名（"" 空，None = 被别的网络占住）
        self.owner = [[""] * (NX * NY) for _ in range(2)]
        self.hard = [bytearray(NX * NY) for _ in range(2)]
        self._mark_edge()

    def _mark_edge(self):
        for gy in range(NY):
            for gx in range(NX):
                x, y = to_page(gx, gy)
                bx, by = x - CX, CY - y
                if not (-HALF + 0.55 <= bx <= HALF - 0.55 and -HALF + 0.55 <= by <= Y_TOP - 0.55):
                    for l in range(2):
                        self.hard[l][gy * NX + gx] = 1
                    continue
                if min(math.hypot(bx - hx, by - hy) for hx in (-HOLE_XY, HOLE_XY)
                       for hy in (-HOLE_XY, HOLE_XY)) < KEEPOUT_R + 0.15:
                    for l in range(2):
                        self.hard[l][gy * NX + gx] = 1

    def mark_rect(self, x0, y0, x1, y1, net, halo, layers=(0, 1), hard=False):
        gx0, gy0 = to_grid(min(x0, x1), min(y0, y1))
        gx1, gy1 = to_grid(max(x0, x1), max(y0, y1))
        for l in layers:
            for gy in range(max(0, gy0 - halo), min(NY, gy1 + halo + 1)):
                row = gy * NX
                for gx in range(max(0, gx0 - halo), min(NX, gx1 + halo + 1)):
                    i = row + gx
                    if self.hard[l][i]:
                        continue
                    if hard:
                        self.hard[l][i] = 1
                    else:
                        cur = self.owner[l][i]
                        if cur == "":
                            self.owner[l][i] = net
                        elif cur != net:
                            self.owner[l][i] = None      # 两种网络抢同一格 -> 谁都不能用

    def usable(self, l, gx, gy, net):
        if gx < 0 or gy < 0 or gx >= NX or gy >= NY:
            return False
        i = gy * NX + gx
        if self.hard[l][i]:
            return False
        o = self.owner[l][i]
        return o in ("", net)

    def via_ok(self, gx, gy, net):
        if gx < 2 or gy < 2 or gx >= NX - 2 or gy >= NY - 2:
            return False
        for l in range(2):
            for dy in range(-HALO, HALO + 1):
                for dx in range(-HALO, HALO + 1):
                    if not self.usable(l, gx + dx, gy + dy, net):
                        return False
        return True


# ---------------------------------------------------------------- A*
DIRS = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
        (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]


def astar(grid, sources, targets, net):
    """sources/targets: [(layer, gx, gy)]；返回 [(layer, gx, gy), ...] 或 None。"""
    tset = {(l, x, y) for l, x, y in targets}
    if not tset:
        return None
    # 目标包围盒，用于启发式
    txs = [t[1] for t in tset]
    tys = [t[2] for t in tset]

    def h(l, x, y):
        return min(abs(x - tx) + abs(y - ty) for tx, ty in zip(txs, tys)) * 0.98

    start = [(l, x, y) for l, x, y in sources if grid.usable(l, x, y, net)]
    if not start:
        return None
    dist = {}
    prev = {}
    pq = []
    for s in start:
        dist[s] = 0.0
        heapq.heappush(pq, (h(*s), 0.0, s))
    seen = set()
    while pq:
        f, g, cur = heapq.heappop(pq)
        if cur in seen:
            continue
        seen.add(cur)
        if cur in tset:
            path = [cur]
            while cur in prev:
                cur = prev[cur]
                path.append(cur)
            return path[::-1]
        l, x, y = cur
        for dx, dy, w in DIRS:
            nx_, ny_ = x + dx, y + dy
            if not grid.usable(l, nx_, ny_, net):
                continue
            nxt = (l, nx_, ny_)
            ng = g + w
            if ng < dist.get(nxt, 1e18) - 1e-9:
                dist[nxt] = ng
                prev[nxt] = cur
                heapq.heappush(pq, (ng + h(*nxt), ng, nxt))
        # 换层
        l2 = 1 - l
        if grid.via_ok(x, y, net) and grid.usable(l2, x, y, net):
            nxt = (l2, x, y)
            ng = g + VIA_COST
            if ng < dist.get(nxt, 1e18) - 1e-9:
                dist[nxt] = ng
                prev[nxt] = cur
                heapq.heappush(pq, (ng + h(*nxt), ng, nxt))
    return None


# ---------------------------------------------------------------- 主流程
NETNO_BY_ID = {}
NETNO_BY_ID_INV = {}




def _emit_run(out, run, net, num, width, uid):
    """把同层的连续栅格点合成折线（合并共线点后逐段输出）。"""
    if len(run) < 2:
        return
    pts = [run[0]]
    for i in range(1, len(run) - 1):
        a, b, c = pts[-1], run[i], run[i + 1]
        if (b[1] - a[1], b[2] - a[2]) == (c[1] - b[1], c[2] - b[2]):
            continue
        pts.append(b)
    pts.append(run[-1])
    layer = LAYERS[run[0][0]]
    for a, b in zip(pts, pts[1:]):
        x1, y1 = to_page(a[1], a[2])
        x2, y2 = to_page(b[1], b[2])
        if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:
            continue
        out.append(f'  (segment (start {x1:.4f} {y1:.4f}) (end {x2:.4f} {y2:.4f}) '
                   f'(width {width:g}) (layer "{layer}") (net {num}) '
                   f'(uuid "{uid("seg", net, round(x1, 3), round(y1, 3), round(x2, 3), round(y2, 3), layer)}"))')


def main():
    text = PCB.read_text(encoding="utf-8")
    for nm in re.finditer(r'\n  \(net (\d+) "([^"]*)"\)', text):
        NETNO_BY_ID[nm.group(1)] = nm.group(2)
        NETNO_BY_ID_INV[nm.group(2)] = nm.group(1)
    pads = parse_pads(text)
    nets = {}
    for p in pads:
        if p["net"]:
            nets.setdefault(p["net"], []).append(p)

    grid = Grid()

    # 已有走线也要占位（PGND 短桩等），否则新线会压上去
    for sm in re.finditer(r'\(segment \(start ([-0-9.]+) ([-0-9.]+)\) \(end ([-0-9.]+) ([-0-9.]+)\) '
                          r'\(width ([-0-9.]+)\) \s*\(layer "([^"]+)"\) \s*\(net (\d+)\)', text):
        x1, y1, x2, y2, w = (float(sm.group(i)) for i in range(1, 6))
        layer = sm.group(6)
        lay = L.get(layer)
        if lay is None:
            continue
        nm = NETNO_BY_ID.get(sm.group(7), "")
        half = max(x1, x2) - min(x1, x2), max(y1, y2) - min(y1, y2)
        grid.mark_rect(min(x1, x2) - w / 2, min(y1, y2) - w / 2,
                       max(x1, x2) + w / 2, max(y1, y2) + w / 2, nm, HALO, layers=(lay,))

    # 所有焊盘先占位
    for p in pads:
        net = p["net"] or None
        if "x0" in p:                      # pcbnew 导出的包围盒
            x0, y0, x1, y1 = p["x0"], p["y0"], p["x1"], p["y1"]
            lyr = (0, 1) if p["thru"] else ((0,) if p["layer"] == "F.Cu" else (1,))
        else:
            hw, hh = p["w"] / 2, p["h"] / 2
            r = math.radians(p["ang"])
            c, s = abs(math.cos(r)), abs(math.sin(r))
            ex, ey = hw * c + hh * s, hw * s + hh * c
            x0, y0, x1, y1 = p["x"] - ex, p["y"] - ey, p["x"] + ex, p["y"] + ey
            lyr = (0, 1) if p["thru"] else ((0,) if p["side"] == "F" else (1,))
        if net is None:
            grid.mark_rect(x0, y0, x1, y1, "", HALO, layers=lyr, hard=True)
        else:
            grid.mark_rect(x0, y0, x1, y1, net, HALO, layers=lyr)

    print(f"焊盘 {len(pads)}，有网焊盘 {sum(1 for p in pads if p['net'])}，网络 {len(nets)}")
    only = None
    if "--only" in sys.argv:
        only = set(sys.argv[sys.argv.index("--only") + 1].split(","))
    sig = sorted([n for n in nets if n not in MOTOR | POWER_NETS | PLANE_NETS],
                 key=lambda n: len(nets[n]))
    # 每颗 DRV 先走最外侧的 C 相，再 B、A：C 相路径最长、最容易先被堵死
    motor_order = [f"M{m}_{ph}" for m in range(1, 5) for ph in "CBA"
                   if f"M{m}_{ph}" in nets]
    order = (motor_order +
             [n for n in nets if n in POWER_NETS] + sig)
    if only is not None:
        order = [n for n in order if n in only]

    routed, failed = [], []
    for net in order:
        ps = nets[net]
        if len(ps) < 2:
            continue
        pts = [(to_grid(p["x"], p["y"]), p) for p in ps]
        # Prim
        remaining = list(range(len(pts)))
        tree = [remaining.pop(0)]
        while remaining:
            best = None
            for a in tree:
                for b in remaining:
                    d = abs(pts[a][0][0] - pts[b][0][0]) + abs(pts[a][0][1] - pts[b][0][1])
                    if best is None or d < best[0]:
                        best = (d, a, b)
            _, a, b = best
            src = [(l, *pts[a][0]) for l in range(2) if grid.usable(l, *pts[a][0], net)]
            tgt = [(l, *pts[b][0]) for l in range(2) if grid.usable(l, *pts[b][0], net)]
            path = astar(grid, src, tgt, net)
            if path is None:
                failed.append((net, pts[b][1]["ref"], pts[b][1]["num"]))
            else:
                routed.append((net, path))
                for l, x, y in path:
                    grid.mark_rect(*to_page(x, y), *to_page(x, y), net, HALO_TRACE, layers=(l,))
                # 换层点打过孔，也要占位
                for prev, cur in zip(path, path[1:]):
                    if cur[0] != prev[0]:
                        grid.mark_rect(*to_page(prev[1], prev[2]), *to_page(prev[1], prev[2]),
                                       net, HALO_TRACE, layers=(0, 1))
            tree.append(b)
            remaining.remove(b)
    print(f"走通 {len(routed)} 段，失败 {len(failed)} 段")
    for f in failed[:24]:
        print("   失败:", f)
    if "--dry" in sys.argv:
        return

    out = []
    n_via = 0

    def width_of(net):
        return W_PWR if (net in MOTOR or net in POWER_NETS) else W_SIG

    def uid(*k):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, "route/" + "/".join(map(str, k))))

    for net, path in routed:
        w = width_of(net)
        num = NETNO_BY_ID_INV[net]
        run = [path[0]]
        for prev, cur in zip(path, path[1:]):
            if cur[0] != prev[0]:                 # 换层：收线 + 打过孔
                _emit_run(out, run, net, num, w, uid)
                x, y = to_page(prev[1], prev[2])
                out.append(f'  (via (at {x:.4f} {y:.4f}) (size {VIA_D:g}) (drill {VIA_DRILL:g}) '
                           f'(layers "F.Cu" "B.Cu") (net {num}) '
                           f'(uuid "{uid("via", net, round(x, 3), round(y, 3))}"))')
                n_via += 1
                run = [cur]
            else:
                run.append(cur)
        _emit_run(out, run, net, num, w, uid)

    text2 = text.rstrip()
    assert text2.endswith(")")
    text2 = text2[:-1] + "\n".join(out) + "\n)\n"
    PCB.write_text(text2, encoding="utf-8", newline="\n")
    print(f"写入 {len(routed)} 条网络走线、{n_via} 个过孔")


if __name__ == "__main__":
    main()
