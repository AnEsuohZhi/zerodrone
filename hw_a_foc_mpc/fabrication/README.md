# fabrication/ —— 方案 A 35×46 主板的制板文件

> **⚠️ 现在还不能投产。**
> 板子只完成了：板框、叠层、铺铜平面（In1=PGND / In2=VBAT）、DRV 接地、电机焊盘。
> **还有 158 个网络没有布线**（信号为主），Gerber 里的走线是不完整的。
> 这份包用于评审、拼版试算、阻抗/工艺核对，不能直接下单。

## 内容

| 文件 | 说明 |
|---|---|
| `board_35x35-F_Cu.gtl` | 顶层铜（2 oz） |
| `board_35x35-In1_Cu.g1` | 内层 1：PGND 平面 |
| `board_35x35-In2_Cu.g2` | 内层 2：VBAT 平面 |
| `board_35x35-B_Cu.gbl` | 底层铜（2 oz） |
| `board_35x35-F_Mask.gts` / `B_Mask.gbs` | 阻焊 |
| `board_35x35-F_Silkscreen.gto` / `B_Silkscreen.gbo` | 丝印 |
| `board_35x35-Edge_Cuts.gm1` | 板框（35 × 46，四角 R2） |
| `board_35x35.drl` | Excellon 钻孔 |
| `board_35x35-job.gbrjob` | Gerber 作业文件 |
| `board_35x35-pos.csv` | 贴片坐标（mm） |
| `../bom_hw_a.csv` | BOM（11 颗主要料号已核对 LCSC，其余待核对） |

## 工艺参数（下单时照这个填）

- 尺寸 **35.0 × 46.0 mm**，4 层，板厚 **1.6 mm**
- 外层 **2 oz**、内层 **1 oz**，表面处理 **ENIG**
- 最小线宽/间距：**0.2 / 0.2 mm**（信号）、**0.5 / 0.2 mm**（功率）
- 最小孔径：**0.3 mm**（过孔 0.6/0.3）、**0.5 mm**（焊盘排）、**0.7 mm**（电机盘旧版已废）
- 安装孔：4 × Ø2.2 NPTH @ 25.5 × 25.5
- 阻抗：不控阻抗（无高速差分；USB D+/D− 走 0.2 mm 短段即可）

## 已知 DRC 项目（投产前必须处理）

1. **158 个未连接网络** —— 需要布线。
2. **9 条 `copper_edge_clearance`**：电机贴片盘按 AIO 惯例贴板边（距边 0.11 mm）。
   已在 `../board_35x35.kicad_dru` 写了放宽规则，但 kicad-cli 未读取；
   在 KiCad 里把这 9 条标记为「排除」即可。
3. 9 条 `lib_footprint_mismatch` 属正常（板内封装带网表，与库副本必然不同）。
