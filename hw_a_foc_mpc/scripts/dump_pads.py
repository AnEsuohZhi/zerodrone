"""用 pcbnew 导出每个焊盘的绝对包围盒（唯一真值），供布线器使用。

输出 hw_a_foc_mpc/pads.json：
  [{ref, num, net, x, y, x0, y0, x1, y1, layer, thru}, ...]
  x/y 为焊盘中心，x0..y1 为包围盒（页面坐标，毫米，+y 向下）
"""

import json
import pathlib

import pcbnew

PCB = pathlib.Path(r"E:\Robots\zerodrone\hw_a_foc_mpc\board_35x35.kicad_pcb")
OUT = pathlib.Path(r"E:\Robots\zerodrone\hw_a_foc_mpc\pads.json")

b = pcbnew.LoadBoard(str(PCB))
rows = []
for fp in b.GetFootprints():
    ref = fp.GetReference()
    for p in fp.Pads():
        pos = p.GetPosition()
        bb = p.GetBoundingBox()
        rows.append(dict(
            ref=ref,
            num=p.GetNumber(),
            net=p.GetNetname(),
            x=pos.x / 1e6,
            y=pos.y / 1e6,
            x0=bb.GetX() / 1e6,
            y0=bb.GetY() / 1e6,
            x1=(bb.GetX() + bb.GetWidth()) / 1e6,
            y1=(bb.GetY() + bb.GetHeight()) / 1e6,
            layer="B.Cu" if p.GetLayer() == pcbnew.B_Cu else "F.Cu",
            thru=p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH,
        ))

OUT.write_text(json.dumps(rows, indent=0, ensure_ascii=False), encoding="utf-8")
print(f"焊盘 {len(rows)} 个 -> {OUT.name}")
