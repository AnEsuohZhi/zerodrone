"""
105mm 4 层 PCB 机架板框/孔位/避让区生成器（A/B 共享几何）。

当前输出：
  * shared/out/outline_<A|B>.json   — 可被 KiCad 脚本/评审工具消费的几何基准
  * shared/out/outline_<A|B>.svg    — 俯视预览图

说明：
  * 机臂/中心板/电机焊盘用布尔并集才是真正的板框；本脚本先输出 primitives，
    避免在未安装 pcbnew 的机器上伪造一个不可制造的 .kicad_pcb。
  * 安装 KiCad 后，用 pcbnew 读取 JSON 的 primitives，做 union + R6 圆角，
    再写 Edge.Cuts；`--check` 会先验证所有关键尺寸。
  * A 变体在 4 个电机中心加 Ø5 mm、仅 B.Cu 的 MT6701 局部避让；B 变体没有该避让区。

运行：
    py -3 shared/gen_outline_105mm.py --variant A --check
    py -3 shared/gen_outline_105mm.py --variant B
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
AIRFRAME = ROOT / "shared" / "airframe_105mm.yaml"
OUT_DIR = ROOT / "shared" / "out"


def geometry(airframe: dict, variant: str) -> dict:
    a = airframe["airframe"]
    board = a["board"]
    mount = a["mounting"]
    wb = float(a["wheelbase_mm"])
    half_diag = wb / (2.0 * math.sqrt(2.0))
    centers = [
        [half_diag, -half_diag],   # m0 front-right
        [-half_diag, -half_diag],  # m1 rear-right
        [-half_diag, half_diag],   # m2 rear-left
        [half_diag, half_diag],    # m3 front-left
    ]
    center_half = float(mount["center_hole_pitch_mm"]) / 2.0
    motor_half = float(mount["motor_hole_pitch_mm"]) / 2.0
    hole_d = float(mount["center_hole_diameter_mm"])

    holes = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            holes.append({"x": sx * center_half, "y": sy * center_half,
                          "d": hole_d, "kind": "center_m2"})
    for cx, cy in centers:
        for sx in (-1, 1):
            for sy in (-1, 1):
                holes.append({"x": cx + sx * motor_half, "y": cy + sy * motor_half,
                              "d": hole_d, "kind": "motor_m2"})

    enc = None
    if variant == "A":
        d = float(a["variants"]["A"]["encoder_keepout_diameter_mm"])
        enc = {"diameter_mm": d, "layers": a["variants"]["A"]["encoder_keepout_layers"],
               "centers": centers}

    iw, ih = (float(v) for v in a["imu"]["island_mm"])
    slot_off = iw / 2.0 + 1.5
    u_slot_path = [[-slot_off, slot_off], [-slot_off, -slot_off],
                   [slot_off, -slot_off], [slot_off, slot_off]]

    return {
        "name": f"{a['name']}-{variant}",
        "variant": variant,
        "units": "mm",
        "wheelbase_mm": wb,
        "prop_diameter_mm": float(a["prop_diameter_mm"]),
        "stackup": {
            "layers": int(board["layers"]),
            "thickness_mm": float(board["thickness_mm"]),
            "copper_outer_oz": float(board["copper_outer_oz"]),
            "copper_inner_oz": float(board["copper_inner_oz"]),
            "material": board["material"],
        },
        "center_plate": {"size_mm": [float(a["center_plate_mm"]),
                                     float(a["center_plate_mm"])],
                         "chamfer_mm": float(a["center_plate_chamfer_mm"])},
        "motor_centers": centers,
        "arms": [
            {"center": [cx, cy], "width_mm": float(a["arm_width_mm"]),
             "root_fillet_mm": float(a["arm_root_radius_mm"]),
             "motor_pad_radius_mm": 9.0}
            for cx, cy in centers
        ],
        "holes": holes,
        "imu": {
            "island_mm": [iw, ih],
            "slot_width_mm": float(a["imu"]["slot_width_mm"]),
            "neck_mm": float(a["imu"]["neck_mm"]),
            "u_slot_path": u_slot_path,
            "open_side": "+y",
        },
        "encoder_keepouts": enc,
        "notes": [
            "SVG/JSON 为几何基准；Edge.Cuts 需在 KiCad 中用 pcbnew 做 union + R6 圆角。",
            "机臂上禁止 VBAT+；A 的三相线/编码器线、B 的三相线均走机臂。",
        ],
    }


def check_geometry(geo: dict, airframe: dict) -> None:
    a = airframe["airframe"]
    wb = float(a["wheelbase_mm"])
    d = math.dist(geo["motor_centers"][0], geo["motor_centers"][2])
    assert abs(d - wb) < 0.05, f"diagonal wheelbase {d} != {wb}"
    assert abs(d - 105.0) < 0.5
    assert geo["stackup"]["layers"] == 4
    assert abs(geo["stackup"]["thickness_mm"] - 2.0) < 1e-9
    centers = {(round(h["x"], 3), round(h["y"], 3)) for h in geo["holes"]}
    half_diag = wb / (2.0 * math.sqrt(2.0))
    center_half = float(a["mounting"]["center_hole_pitch_mm"]) / 2.0
    motor_half = float(a["mounting"]["motor_hole_pitch_mm"]) / 2.0
    for sx in (-1, 1):
        for sy in (-1, 1):
            assert (sx * center_half, sy * center_half) in centers, "center hole missing"
            assert (round(half_diag + sx * motor_half, 3),
                    round(-half_diag + sy * motor_half, 3)) in centers, "motor hole missing"
    if geo["variant"] == "A":
        assert geo["encoder_keepouts"]["diameter_mm"] == 5.0
        assert geo["encoder_keepouts"]["layers"] == 1
    else:
        assert geo["encoder_keepouts"] is None
    assert geo["imu"]["slot_width_mm"] > 0
    keepout = ("5 mm B.Cu" if geo["encoder_keepouts"] else "none")
    print(f"check OK: {geo['name']}  wheelbase={d:.2f} mm  "
          f"stackup={geo['stackup']['layers']}L/{geo['stackup']['thickness_mm']} mm  "
          f"holes={len(geo['holes'])}  keepout={keepout}")


def to_svg(geo: dict) -> str:
    scale = 4.0
    pad = 10.0
    wb = geo["wheelbase_mm"]
    half = wb / math.sqrt(2.0) + pad
    w = 2 * half * scale
    h = 2 * half * scale

    def X(x):
        return (x + half) * scale

    def Y(y):
        return (half - y) * scale

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" '
        f'viewBox="0 0 {w:.0f} {h:.0f}">',
        '<rect width="100%" height="100%" fill="#101418"/>',
        '<g stroke="#5ad18a" stroke-width="0.8" fill="#1f7a4d" fill-opacity="0.55">',
    ]
    cp = geo["center_plate"]["size_mm"]
    ch = geo["center_plate"]["chamfer_mm"]
    hp = cp[0] / 2.0
    octagon = [
        (-hp + ch, -hp), (hp - ch, -hp), (hp, -hp + ch), (hp, hp - ch),
        (hp - ch, hp), (-hp + ch, hp), (-hp, hp - ch), (-hp, -hp + ch),
    ]
    pts = " ".join(f"{X(x):.2f},{Y(y):.2f}" for x, y in octagon)
    parts.append(f'<polygon points="{pts}"/>')
    for arm in geo["arms"]:
        cx, cy = arm["center"]
        r = math.hypot(cx, cy)
        ux, uy = cx / r, cy / r
        vx, vy = -uy, ux
        r0, r1 = hp, r
        hw = arm["width_mm"] / 2.0
        pts = [
            (ux * r0 + vx * hw, uy * r0 + vy * hw),
            (ux * r1 + vx * hw, uy * r1 + vy * hw),
            (ux * r1 - vx * hw, uy * r1 - vy * hw),
            (ux * r0 - vx * hw, uy * r0 - vy * hw),
        ]
        pstr = " ".join(f"{X(x):.2f},{Y(y):.2f}" for x, y in pts)
        parts.append(f'<polygon points="{pstr}"/>')
        parts.append(f'<circle cx="{X(cx):.2f}" cy="{Y(cy):.2f}" '
                     f'r="{arm["motor_pad_radius_mm"]*scale:.2f}"/>')
    parts.append("</g>")

    parts.append('<g fill="#101418" stroke="#e6e6e6" stroke-width="0.6">')
    for hole in geo["holes"]:
        parts.append(f'<circle cx="{X(hole["x"]):.2f}" cy="{Y(hole["y"]):.2f}" '
                     f'r="{hole["d"]/2*scale:.2f}"/>')
    parts.append("</g>")

    imu = geo["imu"]
    path = " ".join(("M" if i == 0 else "L") + f"{X(x):.2f},{Y(y):.2f}"
                    for i, (x, y) in enumerate(imu["u_slot_path"]))
    parts.append(f'<path d="{path}" fill="none" stroke="#101418" '
                 f'stroke-width="{imu["slot_width_mm"]*scale:.2f}" stroke-linejoin="round"/>')
    iw, ih = imu["island_mm"]
    parts.append(f'<rect x="{X(-iw/2):.2f}" y="{Y(ih/2):.2f}" width="{iw*scale:.2f}" '
                 f'height="{ih*scale:.2f}" fill="none" stroke="#f0c419" stroke-width="0.6" '
                 f'stroke-dasharray="3,3"/>')

    if geo["encoder_keepouts"]:
        k = geo["encoder_keepouts"]
        parts.append(f'<g fill="none" stroke="#ff5a5a" stroke-width="0.8" '
                     f'stroke-dasharray="3,3">')
        for cx, cy in k["centers"]:
            parts.append(f'<circle cx="{X(cx):.2f}" cy="{Y(cy):.2f}" '
                         f'r="{k["diameter_mm"]/2*scale:.2f}"/>')
        parts.append("</g>")

    parts.append(f'<text x="12" y="22" fill="#e6e6e6" font-family="monospace" '
                 f'font-size="13">{geo["name"]}  wheelbase {geo["wheelbase_mm"]:.1f} mm  '
                 f'{geo["stackup"]["layers"]}L/{geo["stackup"]["thickness_mm"]} mm</text>')
    parts.append(f'<text x="12" y="40" fill="#9aa4ad" font-family="monospace" '
                 f'font-size="10">green=board  white=M2  yellow=IMU island  '
                 f'red=A encoder keepout</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=["A", "B"], default="A")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    args = ap.parse_args()

    with open(AIRFRAME, "r", encoding="utf-8") as f:
        air = yaml.safe_load(f)
    geo = geometry(air, args.variant)
    if args.check:
        check_geometry(geo, air)

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"outline_{args.variant}.json"
    svg_path = out / f"outline_{args.variant}.svg"
    json_path.write_text(json.dumps(geo, ensure_ascii=False, indent=2), encoding="utf-8")
    svg_path.write_text(to_svg(geo), encoding="utf-8")
    print(f"wrote {json_path}")
    print(f"wrote {svg_path}")
    if not args.check:
        print("note: run with --check for dimensional assertions")


if __name__ == "__main__":
    main()
