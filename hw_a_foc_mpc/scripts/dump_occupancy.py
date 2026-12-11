"""用 pcbnew 把「所有占铜的东西」导出成一张占用表：焊盘、走线、过孔。

输出 hw_a_foc_mpc/occupancy.json：
  [{x0,y0,x1,y1,layers:["F"]|["B"]|["F","B"],kind,net}, ...]   页面坐标（mm）
"""

import json
import pathlib

import pcbnew

PROJ = pathlib.Path(r"E:\Robots\zerodrone\hw_a_foc_mpc")
PCB = PROJ / "board_35x35.kicad_pcb"
OUT = PROJ / "occupancy.json"

MM = 1e6


def box(bb):
    return [bb.GetX() / MM, bb.GetY() / MM,
            (bb.GetX() + bb.GetWidth()) / MM,
            (bb.GetY() + bb.GetHeight()) / MM]


def main():
    board = pcbnew.LoadBoard(str(PCB))
    rows = []

    for fp in board.GetFootprints():
        side = "B" if fp.GetLayer() == pcbnew.B_Cu else "F"
        for p in fp.Pads():
            thru = p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
            rows.append(dict(
                x0=box(p.GetBoundingBox())[0], y0=box(p.GetBoundingBox())[1],
                x1=box(p.GetBoundingBox())[2], y1=box(p.GetBoundingBox())[3],
                layers=["F", "B"] if thru else [side],
                kind="pad", net=p.GetNetname(), ref=fp.GetReference()))

    for t in board.GetTracks():
        kind = "via" if isinstance(t, pcbnew.PCB_VIA) else "track"
        lay = t.GetLayer()
        if kind == "via":
            layers = ["F", "B"]
        else:
            layers = ["B"] if lay == pcbnew.B_Cu else ["F"]
        rows.append(dict(x0=box(t.GetBoundingBox())[0], y0=box(t.GetBoundingBox())[1],
                         x1=box(t.GetBoundingBox())[2], y1=box(t.GetBoundingBox())[3],
                         layers=layers, kind=kind, net=t.GetNetname(), ref=""))

    OUT.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8", newline="\n")
    from collections import Counter
    print(f"占用项 {len(rows)}：", dict(Counter(r["kind"] for r in rows)))


if __name__ == "__main__":
    main()
