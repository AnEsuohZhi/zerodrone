"""校验自建封装：引脚 1 必须在左上（封装坐标 +y 向下），引脚行/列方位正确。"""

import re
import pathlib

D = pathlib.Path(r"E:\Robots\zerodrone\hw_a_foc_mpc\hw_a.pretty")


def pads(path):
    text = path.read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r'\(pad "([^"]*)" smd \w+\s*\n\s*\(at ([-0-9.]+) ([-0-9.]+)\)', text):
        num, x, y = m.group(1), float(m.group(2)), float(m.group(3))
        out[num] = (x, y)
    return out


def report(name, expect):
    p = pads(D / f"{name}.kicad_mod")
    print(f"\n== {name}  共 {len(p)} 个 smd 焊盘 ==")
    for pad, (want_x, want_y) in expect.items():
        got = p.get(pad)
        if got is None:
            print(f"  MISS pad {pad}")
            continue
        okx = abs(got[0] - want_x) < 1e-6
        oky = abs(got[1] - want_y) < 1e-6
        flag = "OK " if (okx and oky) else "BAD"
        print(f"  {flag} pad {pad:>3s}  at ({got[0]:+.2f},{got[1]:+.2f})  want ({want_x:+.2f},{want_y:+.2f})")


# DRV8316R: 1 脚左上；12 脚左下；13 左下排;20 右下排;21 右下;32 右上;33 右上排;40 左上排
report("DRV8316R_RGF_VQFN-40_5x7mm_P0.5mm_EP3.6x5.6mm", {
    "1": (-2.1, -2.75), "12": (-2.1, 2.75),
    "13": (-1.75, 3.1), "20": (1.75, 3.1),
    "21": (2.1, 2.75), "32": (2.1, -2.75),
    "33": (1.75, -3.1), "40": (-1.75, -3.1),
})

# ICM-42688-P: 1 脚左上，7 脚左下，8 脚右下，14 脚右上
report("InvenSense_ICM-42688-P_LGA-14_2.5x3mm_P0.5mm", {
    "1": (-0.90, -1.5), "7": (-0.90, 1.5),
    "8": (0.90, 1.5), "14": (0.90, -1.5),
})
