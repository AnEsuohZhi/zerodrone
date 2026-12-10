# B0 105mm 机架 3D 堆叠检查

日期：2026-12-09  
方法：KiCad 10 导出 STEP → CadQuery/OCP 读取；bbox + 布尔相交检查  
输入：

- `hw_b0/frame_105mm/build/board_105mm_b0.step`（机架，board-only + tracks + pads）
- `hw_b0/openesc/build/4in1-mini.step`（OpenESC，含本地 3D 模型）
- `hw_b0/openfc/build/OpenFC.step`（OpenFC，含本地 3D 模型）

> OpenFC/OpenESC 的 3D 模型只用于本次检查，未提交；需要时从 `refs/opendrone/.../hardware` 取回后重导。

## 1. 坐标系与堆叠

- 机架 STEP：Z 0..1.93mm（2.0mm 标称板厚，含铜）。
- OpenESC STEP：板体 Z 0..1.53mm；底部器件最低 −3.08mm；顶部器件最高 +3.25mm。
- OpenFC STEP：板体 Z 0..0.91mm；底部器件最低 −3.385mm；顶部器件最高 +1.995mm。

堆叠假设：

```
机架顶 z=1.93
  + h1（frame→ESC）
OpenESC 板底 z=1.93+h1
  + 1.53 + h2（ESC→FC）
OpenFC 板底 z=1.93+h1+1.53+h2
```

## 2. 结果

### 2.1 尾部扎带孔

- 初版孔 at (±5, −14.5) 位于 OpenESC 36×36 投影内：扎带会被 ESC 板/底部器件挡住。
- 改为 **6mm 尾部 tab + 孔 at (±4, −20)** 后，复检 ESC 实体与 3.2mm 孔的 bbox 重叠：**0 个**。
- 结论：采用 tab 版；孔在 ESC 投影外，扎带可固定 XT30 尾线。

### 2.2 ESC→FC 间距

| h2 | FC 底部最低 z | ESC 顶部最高 z | 间隙 |
|---|---|---|---|
| 5.0mm | 10.075 | 10.180 | **−0.105mm（干涉）** |
| 5.3mm | 10.375 | 10.180 | +0.195mm |
| 6.0mm | 11.075 | 10.180 | +0.895mm |
| **6.6mm** | 11.675 | 10.180 | **+1.495mm** |

结论：**ESC→FC 用 6.6mm M2 硅胶 grommet**；5mm 铜柱会顶到 FC 底部器件。

### 2.3 frame→ESC 间距

- h1=5mm：ESC 底部最低 z=3.85；机架顶 1.93 → **+1.92mm**。
- h1=6.6mm：**+3.52mm**。
- 结论：5mm 高度够；但同一套 6.6mm grommet 更简单，且给底部器件更多余量。

### 2.4 20×20 固定柱/胶圈

- 5mm 外径铜柱在 ±10 位置会与 ESC 底部小器件/铜皮产生 0.2–0.35mm³ 小重叠。
- 结论：不要用 5mm 外径铜柱；用参考套件的 **M2 硅胶 grommet，OD ≤4.5mm**。若用 5mm 外径，需把 frame→ESC 抬到 6.6mm 并确认底部器件避让。

### 2.5 相线焊盘

- 中心侧 r=25mm 在 OpenESC 36×36 板角（r≈22.7mm）之外；焊盘在 z=1.93，ESC 底部器件最低 z≈3.85，无垂直重叠。
- 电机侧 r=44mm 在电机 M2 孔（r=48/57mm）之前；DRC 0 error。
- 结论：相线焊盘/走线布局可制造。

## 3. 最终 B0 装配建议

- M2 **6.6mm 硅胶 grommet ×8**（frame→ESC 4 + ESC→FC 4），M2 螺钉固定。
- 尾部 6mm tab + 2× Ø3.2 扎带孔；XT30 尾线焊 OpenESC 后用扎带固定。
- 相线：每臂 3×1.5mm 走线，中心/电机侧各 3 焊盘；20AWG 短线上锡。
- 机架 2 层 2.0mm/2oz；DRC 0E/30W/0 unconnected。

## 4. 复现

```powershell
$kc = "$env:LOCALAPPDATA\Programs\KiCad\10.0\bin\kicad-cli.exe"
& $kc pcb export step -o hw_b0/frame_105mm/build/board_105mm_b0.step --force --board-only --include-tracks --include-pads hw_b0/frame_105mm/board_105mm_b0.kicad_pcb
& $kc pcb export step -o hw_b0/openesc/build/4in1-mini.step --force --subst-models --include-tracks --include-pads hw_b0/openesc/hardware/4in1-mini.kicad_pcb
& $kc pcb export step -o hw_b0/openfc/build/OpenFC.step --force --subst-models --include-tracks --include-pads hw_b0/openfc/hardware/OpenFC.kicad_pcb
```

> 后两个需要本地 3D shapes（`openfc/hardware/lib.3dshapes`、`openesc/hardware/4in1ESC.3dshapes`）；
> 为控制仓库体积未提交，可从 `refs/opendrone` 复制回来。
