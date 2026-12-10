"""生成裁到板框的 SVG 包装（预览页用），避免整页 A4 里板子太小。"""

import pathlib

DOCS = pathlib.Path(r"E:\Robots\zerodrone\hw_a_foc_mpc\docs\pcb")

# 板子占 A4 页面的范围（mm）：board 35 x 46，板心在页面 (150,150)
X0, Y0, W, H = 132.5, 121.5, 35.0, 46.0
PAGE_W, PAGE_H = 297.0022, 210.0072

for src, dst, scale in (("top.svg", "top_crop.svg", 9), ("bottom.svg", "bottom_crop.svg", 9)):
    text = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
     viewBox="{X0} {Y0} {W} {H}" width="{W * scale:.0f}" height="{H * scale:.0f}">
  <image x="0" y="0" width="{PAGE_W}" height="{PAGE_H}" xlink:href="{src}"/>
</svg>
'''
    (DOCS / dst).write_text(text, encoding="utf-8", newline="\n")
    print("写入", dst)
