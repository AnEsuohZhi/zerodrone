#!/usr/bin/env python3
"""
105mm True-X 微型四旋翼 4 层 PCB 机架板框生成器（纯 Python，直出 KiCad 8/9 .kicad_pcb）。

规格：
- 轴距 105.0 mm（电机中心半径 52.5 mm）
- 中心板 34.0 x 34.0 mm，机臂宽 10.0 mm，根部 R6.0
- 中心 25.5 x 25.5 mm / 电机 9.0 x 9.0 mm，M2 Ø2.2 NPTH
- IMU 8.0 x 8.0 mm 孤岛，1.2 mm U 型槽，2.5 mm 颈部
- A：MT6701 3x3 mm 底层丝印 + Ø5 mm 仅 B.Cu 局部避让（按锁定规范，不是旧版 2.2/4L）
- B：无编码器避让

输出：
  hw_a_foc_mpc/board_105mm.kicad_pcb
  hw_b_esc_pid/board_105mm.kicad_pcb

运行：
    py -3 shared/gen_outline_105mm.py --scheme a --check
    py -3 shared/gen_outline_105mm.py --scheme b --check

`--check` 只做静态检查：括号配平、20 个 NPTH、A 4 个 keepout、Edge.Cuts 端点闭合。
KiCad 的 DRC/STEP 必须在安装 `kicad-cli` 后另行执行，禁止用本检查代替 DRC。
"""
from __future__ import annotations

import argparse
import collections
import math
import re
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ORIGIN_X = 100.0
ORIGIN_Y = 100.0
WHEELBASE = 105.0
MOTOR_RADIUS = WHEELBASE / 2.0
CENTER_HALF = 17.0
ARM_HALF_W = 5.0
FILLET_R = 6.0
MOTOR_PAD_R = 7.8
CENTER_MOUNT_HALF = 12.75
MOTOR_MOUNT_R = 4.5
M2_DRILL = 2.2
IMU_CENTER_X = 0.0
IMU_CENTER_Y = 10.5
IMU_ISLAND_W = 8.0
IMU_ISLAND_H = 8.0
IMU_SLOT_W = 1.2
IMU_NECK_W = 2.5
MT6701_SIZE = 3.0


def uid() -> str:
    return str(uuid.uuid4())


def to_board(x: float, y: float) -> tuple[float, float]:
    return (round(ORIGIN_X + x, 4), round(ORIGIN_Y + y, 4))


def rot(x: float, y: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return (x * c - y * s, x * s + y * c)


def gr_line(p1, p2, layer="Edge.Cuts", width=0.15) -> str:
    x1, y1 = to_board(*p1)
    x2, y2 = to_board(*p2)
    return (f'  (gr_line (start {x1} {y1}) (end {x2} {y2}) '
            f'(stroke (width {width}) (type solid)) (layer "{layer}") (uuid "{uid()}"))')


def gr_arc(p_start, p_mid, p_end, layer="Edge.Cuts", width=0.15) -> str:
    xs, ys = to_board(*p_start)
    xm, ym = to_board(*p_mid)
    xe, ye = to_board(*p_end)
    return (f'  (gr_arc (start {xs} {ys}) (mid {xm} {ym}) (end {xe} {ye}) '
            f'(stroke (width {width}) (type solid)) (layer "{layer}") (uuid "{uid()}"))')


def gr_text(text: str, pos, layer="B.SilkS", size=1.0) -> str:
    x, y = to_board(*pos)
    mirror = " (justify mirror)" if layer.startswith("B.") else ""
    return (f'  (gr_text "{text}" (at {x} {y} 0) (layer "{layer}") (uuid "{uid()}")\n'
            f'    (effects (font (size {size} {size}) (thickness 0.15)){mirror})\n'
            f'  )')


def npth_hole(pos, drill=M2_DRILL, ref="H") -> str:
    x, y = to_board(*pos)
    return (f'  (footprint "MountingHole:MountingHole_{drill:.1f}mm_M2" (layer "F.Cu") (uuid "{uid()}")\n'
            f'    (at {x} {y})\n'
            f'    (property "Reference" "{ref}" (at 0 -2.5 0) (layer "F.Fab") (hide yes) (uuid "{uid()}")\n'
            f'      (effects (font (size 1 1) (thickness 0.15))))\n'
            f'    (pad "" np_thru_hole circle (at 0 0) (size {drill} {drill}) (drill {drill}) '
            f'(layers "*.Cu" "*.Mask") (uuid "{uid()}"))\n'
            f'  )')


def keepout_circle(center, radius, layers=("B.Cu",), no_vias=True, no_tracks=False, no_pour=False) -> str:
    pts = []
    for i in range(32):
        ang = 2 * math.pi * i / 32
        px, py = to_board(center[0] + radius * math.cos(ang),
                          center[1] + radius * math.sin(ang))
        pts.append(f"(xy {px} {py})")
    layer_str = " ".join(f'"{l}"' for l in layers)
    return (f'  (zone (net 0) (net_name "") (layers {layer_str}) (uuid "{uid()}")\n'
            f'    (hatch edge 0.5)\n'
            f'    (connect_pads (clearance 0))\n'
            f'    (min_thickness 0.25)\n'
            f'    (keepout (tracks {"not_allowed" if no_tracks else "allowed"}) '
            f'(vias {"not_allowed" if no_vias else "allowed"}) '
            f'(pads allowed) (copperpour {"not_allowed" if no_pour else "allowed"}) (footprints allowed))\n'
            f'    (polygon (pts {" ".join(pts)}))\n'
            f'  )')


def build_outer_outline() -> list[str]:
    elements = []
    sqrt2 = math.sqrt(2.0)
    u_corner = CENTER_HALF * sqrt2 - ARM_HALF_W
    y_corner = (u_corner - ARM_HALF_W) / sqrt2
    tan_half = math.tan(math.radians(22.5))
    d_trim = FILLET_R * tan_half
    y_trim = y_corner - d_trim
    u_arm_start = u_corner + d_trim
    du_pad = math.sqrt(MOTOR_PAD_R ** 2 - ARM_HALF_W ** 2)
    u_arm_end = MOTOR_RADIUS - du_pad
    fc_x, fc_y = CENTER_HALF + FILLET_R, y_trim
    f_mid_x = fc_x + FILLET_R * math.cos(math.radians(157.5))
    f_mid_y = fc_y + FILLET_R * math.sin(math.radians(157.5))

    def uv_to_xy(u, v):
        return ((u - v) / sqrt2, (u + v) / sqrt2)

    p_edge_start = (CENTER_HALF, 0.0)
    p_edge_end = (CENTER_HALF, y_trim)
    p_fillet_mid = (f_mid_x, f_mid_y)
    p_arm_start = uv_to_xy(u_arm_start, -ARM_HALF_W)
    p_arm_end = uv_to_xy(u_arm_end, -ARM_HALF_W)
    p_arm_end_top = (p_arm_end[1], p_arm_end[0])
    p_arm_start_top = (p_arm_start[1], p_arm_start[0])
    p_fillet_mid_top = (p_fillet_mid[1], p_fillet_mid[0])
    p_edge_end_top = (p_edge_end[1], p_edge_end[0])
    p_edge_start_top = (0.0, CENTER_HALF)
    p_pad_tip = uv_to_xy(MOTOR_RADIUS + MOTOR_PAD_R, 0.0)

    for deg in (0, 90, 180, 270):
        elements.append(gr_line(rot(*p_edge_start, deg), rot(*p_edge_end, deg)))
        elements.append(gr_arc(rot(*p_edge_end, deg), rot(*p_fillet_mid, deg),
                               rot(*p_arm_start, deg)))
        elements.append(gr_line(rot(*p_arm_start, deg), rot(*p_arm_end, deg)))
        elements.append(gr_arc(rot(*p_arm_end, deg), rot(*p_pad_tip, deg),
                               rot(*p_arm_end_top, deg)))
        elements.append(gr_line(rot(*p_arm_end_top, deg), rot(*p_arm_start_top, deg)))
        elements.append(gr_arc(rot(*p_arm_start_top, deg), rot(*p_fillet_mid_top, deg),
                               rot(*p_edge_end_top, deg)))
        elements.append(gr_line(rot(*p_edge_end_top, deg), rot(*p_edge_start_top, deg)))
    return elements


def build_imu_slot() -> list[str]:
    cx, cy = IMU_CENTER_X, IMU_CENTER_Y
    iw, ih = IMU_ISLAND_W / 2.0, IMU_ISLAND_H / 2.0
    sw = IMU_SLOT_W
    nw = IMU_NECK_W / 2.0
    pts = [
        (cx - nw, cy - ih), (cx - iw, cy - ih), (cx - iw, cy + ih),
        (cx + iw, cy + ih), (cx + iw, cy - ih), (cx + nw, cy - ih),
        (cx + nw, cy - ih - sw), (cx + iw + sw, cy - ih - sw),
        (cx + iw + sw, cy + ih + sw), (cx - iw - sw, cy + ih + sw),
        (cx - iw - sw, cy - ih - sw), (cx - nw, cy - ih - sw),
    ]
    elements = []
    for i in range(len(pts)):
        elements.append(gr_line(pts[i], pts[(i + 1) % len(pts)], layer="Edge.Cuts"))
    elements.append(gr_text("IMU_ISLAND", (cx, cy), layer="F.Fab", size=0.8))
    return elements


def build_holes_and_sensors(scheme: str) -> list[str]:
    elements = []
    for idx, (sx, sy) in enumerate([(-1, -1), (1, -1), (1, 1), (-1, 1)], 1):
        elements.append(npth_hole((sx * CENTER_MOUNT_HALF, sy * CENTER_MOUNT_HALF),
                                  M2_DRILL, f"HC{idx}"))

    motor_angles = [45, 135, 225, 315]
    for m_idx, deg in enumerate(motor_angles, 1):
        mx, my = rot(MOTOR_RADIUS, 0.0, deg)
        for h_idx, h_deg in enumerate((0, 90, 180, 270), 1):
            hx, hy = rot(MOTOR_MOUNT_R, 0.0, deg + h_deg)
            elements.append(npth_hole((mx + hx, my + hy), M2_DRILL, f"HM{m_idx}_{h_idx}"))
        if scheme == "a":
            half = MT6701_SIZE / 2.0
            corners = [(-half, -half), (half, -half), (half, half), (-half, half)]
            for i in range(4):
                p1 = (mx + corners[i][0], my + corners[i][1])
                p2 = (mx + corners[(i + 1) % 4][0], my + corners[(i + 1) % 4][1])
                elements.append(gr_line(p1, p2, layer="B.Fab", width=0.12))
            elements.append(gr_line((mx - 1.0, my), (mx + 1.0, my), layer="B.SilkS", width=0.12))
            elements.append(gr_line((mx, my - 1.0), (mx, my + 1.0), layer="B.SilkS", width=0.12))
            elements.append(gr_text(f"MT6701_M{m_idx}", (mx, my + 2.6), layer="B.SilkS", size=0.8))
            # 锁定规范：Ø5 mm、仅 B.Cu 局部避让（不是旧的 2.2mm 四层大挖空）
            elements.append(keepout_circle((mx, my), radius=2.5, layers=("B.Cu",), no_vias=True))
    return elements


def generate_kicad_pcb(output_path: Path, scheme: str) -> None:
    header = """(kicad_pcb
  (version 20240108)
  (generator "gen_outline_105mm.py")
  (generator_version "1.1")
  (general
    (thickness 2.0)
    (legacy_teardrops no)
  )
  (paper "A4")
  (layers
    (0 "F.Cu" signal)
    (1 "In1.Cu" signal)
    (2 "In2.Cu" signal)
    (31 "B.Cu" signal)
    (36 "B.SilkS" user "B.Silkscreen")
    (37 "F.SilkS" user "F.Silkscreen")
    (38 "B.Mask" user)
    (39 "F.Mask" user)
    (44 "Edge.Cuts" user)
    (48 "B.Fab" user)
    (49 "F.Fab" user)
  )
  (setup
    (stackup
      (layer "F.Cu" (type "copper") (thickness 0.07))
      (layer "dielectric 1" (type "prepreg") (thickness 0.2) (material "FR4"))
      (layer "In1.Cu" (type "copper") (thickness 0.035))
      (layer "dielectric 2" (type "core") (thickness 1.39) (material "FR4"))
      (layer "In2.Cu" (type "copper") (thickness 0.035))
      (layer "dielectric 3" (type "prepreg") (thickness 0.2) (material "FR4"))
      (layer "B.Cu" (type "copper") (thickness 0.07))
      (copper_finish "ENIG")
    )
  )
  (net 0 "")
"""
    body = []
    body.extend(build_outer_outline())
    body.extend(build_imu_slot())
    body.extend(build_holes_and_sensors(scheme))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(header + "\n".join(body) + "\n)\n", encoding="utf-8")
    print(f"[OK] 已生成 105mm 4 层板框 (方案 {scheme.upper()}): {output_path}")


def check_board(path: Path, scheme: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert text.count("(") == text.count(")"), "unbalanced parentheses"
    assert "(thickness 2.0)" in text
    assert text.count("np_thru_hole") == 20, "expected 20 NPTH"
    expected_keepout = 4 if scheme == "a" else 0
    assert text.count("(keepout") == expected_keepout, "keepout count mismatch"

    pts = []
    for m in re.finditer(
            r'\(gr_line \(start ([\d.\-]+) ([\d.\-]+)\) \(end ([\d.\-]+) ([\d.\-]+)\).*?'
            r'\(layer "Edge.Cuts"\)', text):
        pts += [(float(m.group(1)), float(m.group(2))),
                (float(m.group(3)), float(m.group(4)))]
    for m in re.finditer(
            r'\(gr_arc \(start ([\d.\-]+) ([\d.\-]+)\) \(mid [\d.\-]+ [\d.\-]+\) '
            r'\(end ([\d.\-]+) ([\d.\-]+)\).*?\(layer "Edge.Cuts"\)', text):
        pts += [(float(m.group(1)), float(m.group(2))),
                (float(m.group(3)), float(m.group(4)))]
    counts = collections.Counter(pts)
    bad = {k: v for k, v in counts.items() if v != 2}
    assert pts and not bad, f"Edge.Cuts not closed: {bad}"
    print(f"check OK: {path.name}  wheelbase={WHEELBASE:.1f} mm  "
          f"stackup=4L/2.0 mm  NPTH=20  keepout={expected_keepout}  "
          f"edge_endpoints={len(pts)} (each x2)")


def main():
    parser = argparse.ArgumentParser(description="生成 105mm True-X 4 层 PCB 机架板框")
    parser.add_argument("--scheme", choices=["a", "b"], default=None,
                        help="a=FOC+MPC/MT6701, b=ESC+PID")
    parser.add_argument("--variant", choices=["A", "B"], default=None,
                        help="旧参数别名；与 --scheme 等价")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--check", action="store_true",
                        help="静态检查括号/孔数/keepout/Edge.Cuts 闭合；不等于 DRC")
    args = parser.parse_args()

    scheme = args.variant.lower() if args.variant else (args.scheme or "a")
    if args.out is None:
        sub = "hw_a_foc_mpc" if scheme == "a" else "hw_b_esc_pid"
        out_file = ROOT / sub / "board_105mm.kicad_pcb"
    else:
        out_file = args.out

    generate_kicad_pcb(out_file, scheme)
    if args.check:
        check_board(out_file, scheme)
    else:
        print("note: run with --check; KiCad DRC/STEP still requires kicad-cli")


if __name__ == "__main__":
    main()
