"""
从 board_35x35.kicad_pcb 直接算焊盘坐标，画「飞线图」（未布线网络的连接关系）。

PCB 还没布线，所以这张图 = 布线前必须连的东西：
  * 每颗焊盘按网络做最小生成树（MST），线越短越好读
  * 电源/地加粗，信号细线
  * 背面器件用空心点标记

输出 hw_a_foc_mpc/docs/pcb/ratsnest.svg
"""

from __future__ import annotations

import math
import pathlib
import re

PCB = pathlib.Path(r"E:\Robots\zerodrone\hw_a_foc_mpc\board_35x35.kicad_pcb")
OUT = pathlib.Path(r"E:\Robots\zerodrone\hw_a_foc_mpc\docs\pcb\ratsnest.svg")

HALF = 17.5
CX = CY = 150.0   # board_35x35.kicad_pcb 的板心在页面 150,150

FP_RE = re.compile(
    r'\(footprint "([^"]+)" \(layer "(F|B)\.Cu"\) \(uuid "[^"]*"\)\s*\n\s*'
    r'\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)')

PAD_RE = re.compile(
    r'\(pad "([^"]*)" (?:smd|thru_hole|np_thru_hole) \w+\s*\n\s*'
    r'\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)\s*\n\s*'
    r'\(size ([-0-9.]+) ([-0-9.]+)\)[\s\S]{0,400?}?')

NET_RE = re.compile(r'\(net (\d+) "([^"]*)"\)')

POWER = {"VBAT", "PGND", "AGND", "+5V", "+3V3_DIG", "+3V3_ANA", "VBUS_5V"}
COLORS = {
    "VBAT": "#d32f2f", "PGND": "#212121", "AGND": "#616161",
    "+5V": "#f57c00", "+3V3_DIG": "#2e7d32", "+3V3_ANA": "#00838f",
    "VBUS_5V": "#ad1457",
}


def parse():
    text = PCB.read_text(encoding="utf-8")
    pads = []          # (ref, num, net, x, y, w, h, thru)
    # 逐个 footprint 扫描
    for m in re.finditer(r'\n  \(footprint "([^"]+)" \(layer "(F|B)\.Cu"\) \(uuid "[^"]*"\)\s*\n\s*'
                         r'\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)', text):
        ref = None
        body_start = m.end()
        body_end = text.find("\n  (footprint ", body_start)
        if body_end < 0:
            body_end = len(text)
        body = text[body_start:body_end]
        rm = re.search(r'\(property "Reference" "([^"]+)"', body)
        ref = rm.group(1) if rm else "?"
        rot = float(m.group(5) or 0)
        X, Y = float(m.group(3)), float(m.group(4))
        side = m.group(2)
        c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        for pm in re.finditer(r'\(pad "([^"]*)" (smd|thru_hole|np_thru_hole) \w+\s*\n\s*'
                              r'\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)\s*\n\s*'
                              r'\(size ([-0-9.]+) ([-0-9.]+)\)', body):
            num, kind = pm.group(1), pm.group(2)
            lx, ly = float(pm.group(3)), float(pm.group(4))
            w, h = float(pm.group(6)), float(pm.group(7))
            if side == "B":
                lx = -lx
            px = X + lx * c + ly * s
            py = Y - lx * s + ly * c
            net = ""
            tail = body[pm.end():pm.end() + 200]
            nm = NET_RE.search(tail)
            if nm:
                net = nm.group(2)
            pads.append(dict(ref=ref, num=num, net=net, x=px, y=py, w=w, h=h,
                             thru=kind != "smd", side=side))
    return pads


def mst(points):
    """Prim：返回 [(i, j)] 下标对。"""
    n = len(points)
    if n < 2:
        return []
    used = [False] * n
    used[0] = True
    edges = []
    for _ in range(n - 1):
        best = None
        for i in range(n):
            if not used[i]:
                continue
            for j in range(n):
                if used[j]:
                    continue
                d = (points[i][0] - points[j][0]) ** 2 + (points[i][1] - points[j][1]) ** 2
                if best is None or d < best[0]:
                    best = (d, i, j)
        if best is None:
            break
        used[best[2]] = True
        edges.append((best[1], best[2]))
    return edges


def main():
    pads = parse()
    nets = {}
    for p in pads:
        if p["net"]:
            nets.setdefault(p["net"], []).append(p)

    S = 9.0                       # px per mm
    BH = 46.0                     # 板高：35 方体 + 11 延长段
    W = 35 * S + 80
    H = BH * S + 150
    ox, oy = 40 + 17.5 * S, 40 + BH / 2 * S

    YC = CY + (HALF - (BH - HALF)) / 2      # 板高中心在页面上的 y（121.5..167.5 -> 144.5）

    def m(x, y):
        # 入参是 board_35x35.kicad_pcb 的页面坐标（+y 向下），直接平移
        return ox + (x - CX) * S, oy + (y - YC) * S

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
           f'width="{W * 2:.0f}" height="{H * 2:.0f}">',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
           '<defs><marker id="a" viewBox="0 0 6 6" refX="3" refY="3" markerWidth="3.5" '
           'markerHeight="3.5" orient="auto"><path d="M0 0 L6 3 L0 6 z" fill="#1565c0"/></marker></defs>']

    # 板框（圆角矩形，35 x 35，R2）
    Y_TOP = 28.5                       # 板高 46：35 方体 + 11 延长段
    x0, y0 = m(CX - HALF, CY - Y_TOP)      # 顶边（页面 y 更小）
    x1, y1 = m(CX + HALF, CY + HALF)       # 底边
    out.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{x1 - x0:.1f}" '
               f'height="{y1 - y0:.1f}" rx="{2.0 * S:.1f}" ry="{2.0 * S:.1f}" '
               f'fill="#fcfcfc" stroke="#111" stroke-width="1.8"/>')

    # 飞线
    for net, ps in nets.items():
        if len(ps) < 2:
            continue
        color = COLORS.get(net, "#90a4ae")
        w = 1.5 if net in POWER else 0.55
        op = 0.9 if net in POWER else 0.55
        pts2 = [m(p["x"], p["y"]) for p in ps]
        for i, j in mst(pts2):
            out.append(f'<line x1="{pts2[i][0]:.1f}" y1="{pts2[i][1]:.1f}" '
                       f'x2="{pts2[j][0]:.1f}" y2="{pts2[j][1]:.1f}" '
                       f'stroke="{color}" stroke-width="{w}" opacity="{op}"/>')

    # 焊盘（EP 过孔画小点，避免盖住飞线）
    for p in pads:
        x, y = m(p["x"], p["y"])
        if p["num"] == "41":
            r = 1.2
        else:
            r = max(1.2, min(4.2, min(p["w"], p["h"]) * S / 2))
        if p["net"]:
            color = COLORS.get(p["net"], "#455a64")
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{color}" '
                       f'stroke="#fff" stroke-width="0.3"/>')
        else:
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="#fff" '
                       f'stroke="#9e9e9e" stroke-width="0.5"/>')

    # 安装孔
    for hx in (-12.75, 12.75):
        for hy in (-12.75, 12.75):
            x, y = m(CX + hx, CY + hy)
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{2.25 * S:.1f}" fill="#eeeeee" '
                       f'stroke="#bdbdbd" stroke-width="1" stroke-dasharray="4,3"/>')
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{1.1 * S:.1f}" fill="#fff" '
                       f'stroke="#9e9e9e" stroke-width="0.8"/>')

    # 标题与图例
    out.append(f'<text x="20" y="24" font-size="15" font-weight="bold" '
               f'font-family="Microsoft YaHei, sans-serif">'
               f'飞线图（未布线）：{len(pads)} 个焊盘 / {len(nets)} 个网络</text>')
    out.append(f'<text x="20" y="{H - 74}" font-size="11" fill="#555" '
               f'font-family="Microsoft YaHei, sans-serif">'
               f'每条线 = 同一网络必须连通的两个焊盘（最小生成树，不代表实际走线路径）</text>')
    lx = 20
    for name, color in (("VBAT", COLORS["VBAT"]), ("PGND", COLORS["PGND"]),
                        ("AGND", COLORS["AGND"]), ("+5V", COLORS["+5V"]),
                        ("3V3_DIG", COLORS["+3V3_DIG"]), ("信号", "#90a4ae")):
        out.append(f'<line x1="{lx}" y1="{H - 34}" x2="{lx + 26}" y2="{H - 34}" '
                   f'stroke="{color}" stroke-width="3"/>')
        out.append(f'<text x="{lx + 30}" y="{H - 29}" font-size="11" fill="#333" '
                   f'font-family="Microsoft YaHei, sans-serif">{name}</text>')
        lx += 92

    out.append("</svg>")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(out), encoding="utf-8", newline="\n")

    stats = sorted(((len(v), k) for k, v in nets.items()), reverse=True)[:8]
    print(f"焊盘 {len(pads)}，网络 {len(nets)}")
    print("节点最多的网络：", ", ".join(f"{k}({n})" for n, k in stats))
    print("写入", OUT)


if __name__ == "__main__":
    main()
