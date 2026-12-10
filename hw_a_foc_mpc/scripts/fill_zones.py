"""用 pcbnew 给板子铺铜并保存（kicad-cli 的 --refill-zones 对空 zone 不生效）。"""

import sys

import pcbnew

path = sys.argv[1]
b = pcbnew.LoadBoard(path)
zones = b.Zones()
print("zone 数:", len(list(zones)))
filler = pcbnew.ZONE_FILLER(b)
filler.Fill(zones)
b.BuildConnectivity()
pcbnew.SaveBoard(path, b)

t = open(path, encoding="utf-8").read()
print("filled_polygon:", t.count("filled_polygon"))
