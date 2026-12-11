"""
一键自动布线：DSN 导出 -> Freerouting CLI -> SES 导入 -> 铺铜 -> DRC。

用 KiCad 自带的 python 运行（需要 pcbnew）：

  "C:\\Users\\AnEsuoh\\AppData\\Local\\Programs\\KiCad\\10.0\\bin\\python.exe" scripts\\autoroute.py [--passes 30]

freerouting-cli.exe 位置可用环境变量 FREEROUTING 覆盖。
"""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import time

import pcbnew

PROJ = pathlib.Path(r"E:\Robots\zerodrone\hw_a_foc_mpc")
PCB = PROJ / "board_35x35.kicad_pcb"
DSN = PROJ / "autoroute.dsn"
SES = PROJ / "autoroute.ses"
FR = pathlib.Path(os.environ.get("FREEROUTING",
                                 r"E:\Robots\zerodrone\.tools\freerouting\freerouting-cli.exe"))
KC = pathlib.Path(r"C:\Users\AnEsuoh\AppData\Local\Programs\KiCad\10.0\bin\kicad-cli.exe")


def main():
    passes = "30"
    if "--passes" in sys.argv:
        passes = sys.argv[sys.argv.index("--passes") + 1]

    print("== 1/4 导出 DSN")
    board = pcbnew.LoadBoard(str(PCB))
    n_before = len(list(board.GetTracks()))
    ok = pcbnew.ExportSpecctraDSN(board, str(DSN))
    print(f"   ExportSpecctraDSN={ok}, 已有走线 {n_before} 段, dsn={DSN.stat().st_size // 1024} kB")
    if not ok and not DSN.exists():
        sys.exit("DSN 导出失败")

    print(f"== 2/4 Freerouting（max_passes={passes}）")
    t0 = time.time()
    r = subprocess.run([str(FR), "-de", str(DSN), "-do", str(SES),
                        f"--router.autorouter.max_passes={passes}",
                        "--gui.enabled=false"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    dt = time.time() - t0
    tail = [ln for ln in (r.stdout or "").splitlines() if ln.strip()][-12:]
    print("\n".join("   " + ln for ln in tail))
    print(f"   耗时 {dt:.0f} s，返回码 {r.returncode}，ses={'有' if SES.exists() else '无'}")
    if not SES.exists():
        print((r.stderr or "")[-1500:])
        sys.exit("Freerouting 没有输出 SES")

    print("== 3/4 导入 SES + 铺铜")
    board = pcbnew.LoadBoard(str(PCB))
    ok = pcbnew.ImportSpecctraSES(board, str(SES))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(PCB), board)
    n_after = len(list(board.GetTracks()))
    print(f"   ImportSpecctraSES={ok}, 走线 {n_before} -> {n_after}")

    print("== 4/4 DRC")
    rpt = PROJ / "drc.rpt"
    subprocess.run([str(KC), "pcb", "drc", "--severity-all", "--output", str(rpt), str(PCB)],
                   capture_output=True, text=True)
    import collections
    import re
    t = rpt.read_text(encoding="utf-8", errors="replace")
    c = collections.Counter()
    for b in re.split(r"\n(?=\[)", t):
        m = re.match(r"\[([^\]]+)\]", b.strip())
        if m:
            c[m.group(1)] += 1
    for k, v in c.most_common():
        print(f"   {v:5d}  {k}")


if __name__ == "__main__":
    main()
