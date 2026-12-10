"""
画 35x35 板放不下 16P Type-C 座子的原因图。

输出 hw_a_foc_mpc/docs/usb_conflict.svg：
  A 板面：板框 + 遮挡物 + Ø4.5 孔禁布 + 最大空白 + USB-C 的三个候选位置（红斜纹 = 打架）
  B 尺寸账：需要多少 / 实际有多少
  C 可行方案：4 pad 焊接排

同时打印：最大连续空白正方形、USB-C 合法中心点数量（自证「真的放不下」）。
"""

from __future__ import annotations

import math
import pathlib

HALF = 17.5
CORNER_R = 2.0
HOLE = 12.75
KEEPOUT_R = 2.25

# 正面遮挡物（板内坐标，+y 向上）：(x1, y1, x2, y2)
RECTS = {
    "MCU": (-8.73, -8.73, 8.73, 8.73),
    "DRV上": (-2.65, 8.88, 2.65, 16.18),
    "DRV下": (-2.65, -16.18, 2.65, -8.88),
    "DRV右": (8.88, -2.65, 16.18, 2.65),
    "DRV左": (-16.18, -2.65, -8.88, 2.65),
    "XT30": (-9.5, 13.9, -2.9, 16.5),
    "SWD": (-16.5, -11.2, -15.5, -4.8),
    "ELRS": (3.9, -17.1, 10.1, -15.3),
    "UART3": (-16.9, -17.1, -10.3, -15.3),
    "电机": (-0.0, -0.0, 0.0, 0.0),   # 占位，下面单独画
}
MOTORS = [(4.75, 15.2, 9.25, 16.8), (-9.25, -16.8, -4.75, -15.2),
          (15.2, -9.25, 16.8, -4.75), (-16.8, -4.75, -15.2, 9.25)]

USBC = (10.64, 9.42)      # 本体（含固定脚）
USBC_PAD = (9.64, 6.12)   # 仅焊盘


def rect_gap(a, b):
    return max(b[0] - a[2], a[0] - b[2]), max(b[1] - a[3], a[1] - b[3])


def disc_gap(r, cx, cy):
    dx = max(r[0] - cx, 0, cx - r[2])
    dy = max(r[1] - cy, 0, cy - r[3])
    return math.hypot(dx, dy)


def legal(cx, cy, rot):
    w, h = USBC if rot % 180 == 0 else (USBC[1], USBC[0])
    r = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    if r[0] < -HALF + 0.25 or r[1] < -HALF + 0.25 or r[2] > HALF - 0.25 or r[3] > HALF - 0.25:
        return False
    for hx in (-HOLE, HOLE):
        for hy in (-HOLE, HOLE):
            if disc_gap(r, hx, hy) < KEEPOUT_R:
                return False
    for rr in list(RECTS.values()) + MOTORS:
        gx, gy = rect_gap(r, rr)
        if gx < 0.2 and gy < 0.2:
            return False
    return True


def best_candidate():
    best = None
    for rot in (0, 90, 180, 270):
        w, h = USBC if rot % 180 == 0 else (USBC[1], USBC[0])
        x = -HALF + w / 2
        while x <= HALF - w / 2:
            y = -HALF + h / 2
            while y <= HALF - h / 2:
                r = (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
                worst = min(
                    [r[0] + HALF, HALF - r[2], r[1] + HALF, HALF - r[3]]
                    + [disc_gap(r, hx, hy) - KEEPOUT_R
                       for hx in (-HOLE, HOLE) for hy in (-HOLE, HOLE)]
                    + [min(rect_gap(r, rr)) for rr in list(RECTS.values()) + MOTORS])
                if best is None or worst > best[0]:
                    best = (worst, x, y, rot)
                y += 0.25
            x += 0.25
    return best


def largest_empty_rect():
    step = 0.1
    n = int(2 * HALF / step)
    grid = [[True] * n for _ in range(n)]
    for i in range(n):
        x = -HALF + (i + 0.5) * step
        for j in range(n):
            y = -HALF + (j + 0.5) * step
            if any(r[0] <= x <= r[2] and r[1] <= y <= r[3]
                   for r in list(RECTS.values()) + MOTORS):
                grid[i][j] = False
            elif min(math.hypot(x - hx, y - hy)
                     for hx in (-HOLE, HOLE) for hy in (-HOLE, HOLE)) < KEEPOUT_R:
                grid[i][j] = False
            elif abs(x) > HALF - 0.6 or abs(y) > HALF - 0.6:
                grid[i][j] = False
            elif (abs(x) > HALF - CORNER_R and abs(y) > HALF - CORNER_R
                  and math.hypot(abs(x) - (HALF - CORNER_R),
                                 abs(y) - (HALF - CORNER_R)) > CORNER_R):
                grid[i][j] = False

    dp = [[0] * n for _ in range(n)]
    best = (0, 0, 0)
    for i in range(n):
        for j in range(n):
            if grid[i][j]:
                dp[i][j] = 1 + min(dp[i - 1][j] if i else 0,
                                   dp[i][j - 1] if j else 0,
                                   dp[i - 1][j - 1] if i and j else 0)
                if dp[i][j] > best[0]:
                    best = (dp[i][j], i, j)
    side, i, j = best
    x1 = -HALF + (i - side + 1) * step
    y1 = -HALF + (j - side + 1) * step
    return side * step, (x1, y1, x1 + side * step, y1 + side * step)


# ---------------------------------------------------------------- SVG 小工具
def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text(x, y, s, size=2.0, anchor="start", fill="#111", weight="normal"):
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" text-anchor="{anchor}" '
            f'fill="{fill}" font-weight="{weight}" '
            f'font-family="Microsoft YaHei, PingFang SC, Segoe UI, sans-serif">{esc(s)}</text>')


def rect(x1, y1, x2, y2, fill="none", stroke="#333", w=0.25, dash=None, op=1.0):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<rect x="{min(x1, x2):.2f}" y="{min(y1, y2):.2f}" width="{abs(x2 - x1):.2f}" '
            f'height="{abs(y2 - y1):.2f}" fill="{fill}" stroke="{stroke}" stroke-width="{w}" '
            f'opacity="{op}"{d}/>')


def circle(cx, cy, r, fill="none", stroke="#333", w=0.25, dash=None, op=1.0):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r:.2f}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{w}" opacity="{op}"{d}/>')


def poly(pts, fill="none", stroke="#c00", w=0.3, dash=None, op=1.0):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    s = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)
    return (f'<polygon points="{s}" fill="{fill}" stroke="{stroke}" stroke-width="{w}" '
            f'opacity="{op}"{d}/>')


def main():
    W, H = 232.0, 152.0
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
           f'width="{W * 4:.0f}" height="{H * 4:.0f}">',
           '<defs>'
           '<pattern id="hatch" width="3" height="3" patternUnits="userSpaceOnUse" '
           'patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="3" stroke="#e53935" '
           'stroke-width="0.7"/></pattern>'
           '<marker id="ar" viewBox="0 0 6 6" refX="3" refY="3" markerWidth="4" markerHeight="4" '
           'orient="auto"><path d="M0 0 L6 3 L0 6 z" fill="#1565c0"/></marker>'
           '</defs>',
           f'<rect width="{W}" height="{H}" fill="#fbfbfb"/>']

    gap, gap_rect = largest_empty_rect()
    best = best_candidate()
    n_legal = 0
    for rot in (0, 90, 180, 270):
        w, h = USBC if rot % 180 == 0 else (USBC[1], USBC[0])
        x = -HALF + w / 2
        while x <= HALF - w / 2:
            y = -HALF + h / 2
            while y <= HALF - h / 2:
                n_legal += legal(x, y, rot)
                y += 0.25
            x += 0.25

    # ---------------- A 面板
    S = 2.3
    ox, oy = 44.0, 62.0

    def m(x, y):
        return ox + x * S, oy - y * S

    out.append(text(6, 10, "A  板面 35 x 35（俯视，+y 朝上）", 3.4, weight="bold"))

    p = [m(-15.5, -17.5), m(15.5, -17.5), m(17.5, -15.5), m(17.5, 15.5), m(15.5, 17.5),
         m(-15.5, 17.5), m(-17.5, 15.5), m(-17.5, -15.5)]
    out.append(poly(p, "#ffffff", "#111", 0.5))

    for hx in (-HOLE, HOLE):
        for hy in (-HOLE, HOLE):
            cx, cy = m(hx, hy)
            out.append(circle(cx, cy, KEEPOUT_R * S, "#ffe3e3", "#e53935", 0.35, "2,1.2", 0.95))
            out.append(circle(cx, cy, 1.1 * S, "#dcdcdc", "#777", 0.25))

    for name, r in RECTS.items():
        if name == "电机":
            continue
        color = "#c8e6c9" if name == "MCU" else "#bbdefb"
        edge = "#2e7d32" if name == "MCU" else "#1565c0"
        out.append(rect(*m(r[0], r[3]), *m(r[2], r[1]), color, edge, 0.25))
    for r in MOTORS:
        out.append(rect(*m(r[0], r[3]), *m(r[2], r[1]), "#e1bee7", "#6a1b9a", 0.25))

    out.append(text(*m(0, 0), "MCU 焊盘 ±8.73", 1.9, "middle", "#1b5e20"))
    out.append(text(*m(0, 12.5), "DRV", 1.9, "middle", "#0d47a1"))
    out.append(text(*m(0, -12.5), "DRV", 1.9, "middle", "#0d47a1"))
    out.append(text(*m(12.5, 0), "DRV", 1.9, "middle", "#0d47a1"))
    out.append(text(*m(-12.5, 0), "DRV", 1.9, "middle", "#0d47a1"))
    out.append(text(*m(-12.75, -12.75), "Ø4.5", 1.5, "middle", "#c62828"))
    out.append(text(*m(12.75, 12.75), "Ø4.5", 1.5, "middle", "#c62828"))
    out.append(text(*m(-6.2, 15.2), "XT30", 1.5, "middle", "#4a148c"))
    out.append(text(*m(-16.0, -8.0), "SWD", 1.5, "middle", "#4a148c"))

    # 最大空白
    out.append(rect(*m(gap_rect[0], gap_rect[3]), *m(gap_rect[2], gap_rect[1]),
                    "none", "#f9a825", 0.5, "3,2"))

    # 三个候选位置
    cands = [("①", 0.0, 17.5 - 9.42 / 2, 0, "贴边中段"),
             ("③", 17.5 - 4.8, -17.5 + 4.8, 45, "角落 45°"),
             ("②", 8.4, 6.0, 0, "背面象限")]
    for mark, x, y, rot, _label in cands:
        w, h = USBC
        pts = []
        r = math.radians(rot)
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            dx, dy = sx * w / 2, sy * h / 2
            pts.append(m(x + dx * math.cos(r) - dy * math.sin(r),
                         y + dx * math.sin(r) + dy * math.cos(r)))
        out.append(poly(pts, "url(#hatch)", "#c62828", 0.5, "3,1.5", op=0.75))
        tx, ty = m(x, y)
        out.append(text(tx, ty + 1.4, mark, 4.6, "middle", "#b71c1c", "bold"))

    # 尺寸
    x1, y1 = m(-17.5, -17.5)
    x2, _ = m(17.5, -17.5)
    out.append(f'<path d="M{x1:.1f} {y1 + 9:.1f} L{x2:.1f} {y1 + 9:.1f}" stroke="#1565c0" '
               f'stroke-width="0.3" marker-start="url(#ar)" marker-end="url(#ar)"/>')
    out.append(text((x1 + x2) / 2, y1 + 7.6, "35.0", 2.0, "middle", "#1565c0"))
    hx = m(-HOLE, 0)[0]
    hx2 = m(HOLE, 0)[0]
    out.append(f'<path d="M{hx:.1f} {y1 + 18:.1f} L{hx2:.1f} {y1 + 18:.1f}" stroke="#1565c0" '
               f'stroke-width="0.3" marker-start="url(#ar)" marker-end="url(#ar)"/>')
    out.append(text((hx + hx2) / 2, y1 + 16.6, "25.5（孔距）", 2.0, "middle", "#1565c0"))

    # 图例
    ly = y1 + 22.0
    out.append(rect(8, ly - 3.0, 15, ly - 0.6, "url(#hatch)", "#c62828", 0.3))
    out.append(text(16.5, ly - 0.9, "16P Type-C 座子本体 10.64 x 9.42", 1.85, fill="#333"))
    out.append(rect(8, ly + 2.0, 15, ly + 4.4, "none", "#f9a825", 0.4, "3,2"))
    out.append(text(16.5, ly + 4.1, f"最大连续空白 {gap:.1f} x {gap:.1f}", 1.85, fill="#333"))
    out.append(circle(11.5, ly + 9.0, 2.1, "#ffe3e3", "#e53935", 0.35, "2,1.2"))
    out.append(text(16.5, ly + 9.7, "Ø4.5 安装孔全层禁布（4 处）", 1.85, fill="#333"))

    # ---------------- B 面板
    tx = 96.0
    out.append(text(tx, 12, "B  尺寸账（mm）", 3.4, weight="bold"))
    rows = [
        ("Type-C 座子本体", "10.64 x 9.42"),
        ("Type-C 焊盘", "9.64 x 6.12"),
        ("板内最大连续空白", f"{gap:.1f} x {gap:.1f}"),
        ("还差", f"{10.64 - gap:.1f}（宽） / {9.42 - gap:.1f}（深）"),
        ("边中段可用深度", "1.32（DRV 焊盘到板边）"),
        ("四角可用", "≈ 4.7 x 4.7 三角"),
        ("全板合法中心点", f"{n_legal} 个"),
    ]
    for i, (k, v) in enumerate(rows):
        y = 18 + i * 6.0
        out.append(text(tx, y, k, 2.1, fill="#333"))
        out.append(text(tx + 100, y, v, 2.1, "end",
                        "#c62828" if k in ("还差", "全板合法中心点") else "#111",
                        "bold" if k in ("还差", "全板合法中心点") else "normal"))
        out.append(f'<path d="M{tx} {y + 1.6} L{tx + 100} {y + 1.6}" stroke="#e0e0e0" stroke-width="0.2"/>')

    out.append(text(tx, 66, "三个候选位置为什么都不行", 2.4, weight="bold"))
    why = [
        ("①", "上/下边中段：座子要 9.42 深，DRV 焊盘离板边只有 1.32。"),
        ("②", "背面象限：最大空白 7.9 x 7.9，比焊盘 9.64 窄 1.7；"),
        ("", "      而且插口朝板内，插不进线。"),
        ("③", "角落 45°：对角线要 14.3，R2 圆角 + Ø4.5 孔后只剩 6.6。"),
    ]
    for i, (mark, s) in enumerate(why):
        y = 72 + i * 6.0
        if mark:
            out.append(text(tx, y, mark, 2.4, fill="#b71c1c", weight="bold"))
        out.append(text(tx + 5 if mark else tx + 5, y, s, 2.05, fill="#333"))

    out.append(text(tx, 100, f"最优尝试仍重叠 {abs(best[0]):.1f} mm（负间隙 = 打架）",
                    2.1, fill="#c62828", weight="bold"))

    # ---------------- C 面板
    out.append(text(tx, 110, "C  可行：4 pad 焊接排（VBUS / D- / D+ / GND）", 2.4, weight="bold"))
    bx, by = tx + 2, 116
    out.append(rect(bx, by, bx + 52, by + 13, "#ffffff", "#111", 0.4))
    for i, nm in enumerate(("GND", "D+", "D-", "VBUS")):
        px = bx + 8 + i * 12
        out.append(circle(px, by + 6, 2.2, "#ffe082", "#f57f17", 0.35))
        out.append(circle(px, by + 6, 0.9, "#ffffff", "#f57f17", 0.25))
        out.append(text(px, by + 12.2, nm, 1.9, "middle", "#6d4c41"))

    out.append("</svg>")

    dst = pathlib.Path(r"E:\Robots\zerodrone\hw_a_foc_mpc\docs\usb_conflict.svg")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(out), encoding="utf-8", newline="\n")

    print(f"最大空白正方形: {gap:.2f} mm @ {tuple(round(v, 1) for v in gap_rect)}")
    print(f"USB-C 合法中心点: {n_legal} 个（0 = 全板放不下）")
    print(f"最优尝试: 间隙 {best[0]:+.2f} mm @ ({best[1]:.1f},{best[2]:.1f}) rot={best[3]}")
    print("写入", dst)


if __name__ == "__main__":
    main()
