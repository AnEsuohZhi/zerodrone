# B0 105mm 机架（B0-1 已生成）

## 规格（已按评审修正）

| 项 | 值 |
|---|---|
| 轴距 | 105mm True-X（电机中心半径 52.5mm） |
| 中心板 | 34×34mm，四角 45° 倒角 |
| 机臂 | 10mm 宽，根部 R6 |
| 叠构 | **2 层，2.0mm，外层 2oz** |
| 中心孔 | **仅 20×20mm，4× Ø3.2mm** |
| 25.5 孔 | **不做**（与 20×20 孔壁厚仅 1.19mm，且 M2 胶圈干涉） |
| IMU | **不做 U 型槽/孤岛** |
| NPTH | **22 个**（16 电机孔 + 4 中心 20×20 孔 + 2 尾部扎带孔） |
| 机臂铜皮 | U/V/W，2oz，10mm 宽，6A/轴；3 条 1.5mm 走线/臂 |
| 相线焊盘 | 每臂 2 组 3 焊盘：中心侧 r=25mm、电机侧 r=44mm；±3.2mm；中心 1.6mm 方盘、电机 1.8mm 方盘 |
| 电源 | 机架不放 XT30/TVS/电容；尾线直接焊 OpenESC，机架尾部 6mm tab + 2×Ø3.2 扎带孔 at (±4,−20) 固定 |
| 接口 | 机架不放 ELRS/VTX；接 OpenFC |

## 状态（B0-1）

- [x] `shared/gen_outline_105mm.py` 增加 `b0` 变体（2 层、20×20、无 25.5、无 IMU 槽、22 NPTH）。
- [x] 生成 `board_105mm_b0.kicad_pcb`：4 臂 ×3 相走线 + 8 组 3 相焊盘 + 6mm 尾部 tab + 2 扎带孔。
- [x] KiCad 10 DRC：**0 errors / 30 warnings / 0 unconnected**（warning 为 MountingHole 库副本差异 + B0 自定义 footprint 库缺失，焊盘已嵌入）。
- [x] STEP 导出：`build/board_105mm_b0.step`（gitignore）。
- [x] Gerber/钻孔：`build/gerbers/`（14 个文件，gitignore）。
- [x] 3D 堆叠检查（CadQuery + OpenFC/OpenESC STEP）：
  - 初版尾部孔在 OpenESC 投影内；已改 **6mm tab + 孔 at (±4,−20)**，复检 **0 个 ESC 实体与扎带孔重叠**。
  - ESC→FC 5mm 间距 **−0.105mm 干涉**；6.6mm 间距 **+1.495mm** → 用 **6.6mm M2 硅胶 grommet**。
  - 5mm 外径铜柱会压 ESC 底部器件；用 **OD ≤4.5mm 的 M2 硅胶圈**，或 frame→ESC 也抬到 6.6mm。
  - 完整报告：[`3D-CHECK.md`](3D-CHECK.md)。
- [ ] 打样后称重，回填 75–85g 预算。

> 焊盘布局：中心侧 r=25mm（OpenESC 36×36 板角约 r=22.7mm 之外），
> 电机侧 r=44mm（电机 M2 孔 r=48/57mm 之前），走线/焊盘均在 10mm 机臂内。

> **B0 机架没有原理图**：它是无源载板，相线焊盘/走线由 `gen_outline_105mm.py` 直出。
> 不要在 KiCad 里对它跑 “Update PCB from Schematic”，否则会把焊盘/走线删掉；
> 要改布局就改生成器后重跑 `--scheme b0`。

## 参考

- `hw_b0/README.md`：B0 总说明。
- `hw_b0/openfc` / `hw_b0/openesc`：20×20 堆栈。
- `hw_b0/ERC-DRC.md`：参考工程 ERC/DRC 原样结果。
