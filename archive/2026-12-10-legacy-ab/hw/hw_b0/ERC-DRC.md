# B0-0 ERC/DRC 记录

环境：KiCad **10.0.8**，`kicad-cli`（per-user 安装）  
日期：2026-12-09  
对象：`hw_b0/openfc/hardware/OpenFC.kicad_pcb`、`hw_b0/openesc/hardware/4in1-mini.kicad_pcb`

> 说明：参考工程原样导入，**没有修改任何网络/布局**。下面是“原样跑”的结果，
> 不是“已清零”。上游 AGENTS 允许已有已知项存在；新类型/数量增加才需要评审。

## 1. 命令

```powershell
$kc = "$env:LOCALAPPDATA\Programs\KiCad\10.0\bin\kicad-cli.exe"
& $kc sch erc -o hw_b0/openfc/build/erc.rpt --severity-all hw_b0/openfc/hardware/OpenFC.kicad_sch
& $kc pcb drc -o hw_b0/openfc/build/drc.rpt --schematic-parity --refill-zones --severity-all hw_b0/openfc/hardware/OpenFC.kicad_pcb
& $kc sch erc -o hw_b0/openesc/build/erc.rpt --severity-all hw_b0/openesc/hardware/4in1-mini.kicad_sch
& $kc pcb drc -o hw_b0/openesc/build/drc.rpt --schematic-parity --refill-zones --severity-all hw_b0/openesc/hardware/4in1-mini.kicad_pcb
```

## 2. OpenFC-Lite-Mini

### ERC

- **8 errors / 161 warnings**
- 主要类型：
  - `power_pin_not_driven` ×8：电源输入脚没有 `PWR_FLAG`/power output 驱动；
  - `pin_to_pin` 大量：Unspecified/Passive/Power input 引脚互连（连接关系本身是设计意图）；
  - `lib_symbol_mismatch`：本地库符号与原理图缓存符号有差异（不影响网表）；
  - `unconnected_wire_endpoint` ×3、`multiple_net_names` 少量。

### DRC

- **3 errors / 18 warnings；0 unconnected pads；17 footprint parity warnings**
- 4 条 DRC 违规：
  1. `hole_clearance`：L4 Pad1 与 USB1 NPTH 间距 0.01mm（要求 0.2mm）；
  2. `clearance`：U18 Pad5/Pad2 间距 0.09mm（要求 0.1mm）；
  3. `nonmirrored_text_on_back_layer`：B.Cu 文本 `B = SIGNAL`（warning）；
  4. `clearance`：`/OSD/OSD_LVL` 与 C39 GND 0.0975mm（已 excluded）。
- 17 条 footprint parity：MPN/Manufacturer 字段空、USB1 A8/B8 无对应焊盘、U7/U12 pin 2 未找到。
- 0 unconnected pads：网络连接完整。

## 3. OpenESC-20x20

### ERC

- **28 errors / 313 warnings**
- 主要类型：
  - `pin_not_driven` ×24、`power_pin_not_driven` ×3：电源/输入脚没有驱动源；
  - `lib_symbol_issues`：`ESCLibrary`、`PCM_Transistor_MOSFET_AKL`、`PCM_Resistor_AKL` 不在
    `sym-lib-table`（符号已缓存在原理图里，网表/PCB 不受影响）；
  - `footprint_link_issues`：`Capacitor_SMD:C_0402_WIDE` 在官方库里没有（板内 footprint 已存在）；
  - `pin_to_pin` 大量、`endpoint_off_grid` ×15。

### DRC

- **0 errors / 399 warnings；0 unconnected pads；184 footprint parity warnings**
- 主要类型：
  - `solder_mask_bridge` ×109：B.Cu 阻焊开窗与不同网络相邻（2oz/密排焊盘）；
  - `via_dangling` ×57：phase 网络 stitching via 单层连接（可能由 zone 填充/网表引起）；
  - `footprint_symbol_field_mismatch`：Manufacturer/MPN 字段空；
  - `lib_footprint_mismatch`：PowerDI3333-8、QFN-28、QFN-24 与本地库副本差异；
  - `extra_footprint` ×21：板内去耦/测试点等 PCB-only 器件（上游有意为之）。
- 0 unconnected pads。

## 4. 结论

| 项目 | ERC | DRC | 未连接 | 判断 |
|---|---|---|---|---|
| OpenFC | 8E / 161W | 3E / 18W | 0 | 原样可跑；连接完整；电源脚/PWR_FLAG 需评审 |
| OpenESC | 28E / 313W | 0E / 399W | 0 | 原样可跑；无 DRC error；大量已知 warning |

- **B0-0 的“跑 ERC/DRC”已完成**；没有声称“0 error”。
- 这些结果与上游“已有已知项”一致，暂不修改参考设计（AGENTS 规定 agent 不改连接/布局）。
- 如果要在打样前清零，建议只做两类“不改变连接”的修正：
  1. 加 `PWR_FLAG` / 电源输出符号，消除 `power_pin_not_driven`；
  2. 补 `ESCLibrary`/`PCM_*`/`C_0402_WIDE` 的本地库条目（或在项目表中加别名）。
  这两类修改要单独提交、重新 ERC/DRC，不能和 B0-1 机架混在一起。
- OpenFC 的 4 条 DRC 违规里，L4/USB1 孔距和 U18 间距是真实几何问题；打样前建议让上游确认是否已有 wafer/装配补偿，或按上游 release 的 DRC 基线接受。

## 5. B0 105mm 机架（B0-1）

- 文件：`hw_b0/frame_105mm/board_105mm_b0.kicad_pcb`
- 规格：2 层 2.0mm/2oz；仅 20×20 Ø3.2；无 25.5；无 IMU 槽；
  22 NPTH（16 电机 + 4 中心 + 2 尾部 tab 扎带孔）。
- KiCad 10 DRC：**0 errors / 30 warnings / 0 unconnected**。
- 30 warnings：16 个 `MountingHole_2.2mm_M2` 库副本差异、6 个 `MountingHole_3.2mm_M3` 库副本差异、
  8 个 `B0` 自定义 footprint 库缺失；焊盘/走线已嵌入板内，不影响制造。
- STEP：`hw_b0/frame_105mm/build/board_105mm_b0.step`（`--board-only --include-tracks --include-pads`）。
- SVG/PNG 预览：`hw_b0/frame_105mm/build/b0_preview.svg` / `.png`。
- 相线：每臂 3 条 1.5mm 走线；中心侧 r=25mm、电机侧 r=44mm；中心 1.6mm 方盘、电机 1.8mm 方盘；
  与 20×20 铜柱、电机 M2 孔均留出间隙。
- 尾部：6mm tab，2× Ø3.2 扎带孔 at (±4,−20)，在 OpenESC 投影外。
- 3D 堆叠检查（CadQuery + OpenFC/OpenESC STEP）：
  - 初版尾部孔在 OpenESC 投影内 → 改 tab 后 **0 个 ESC 实体与扎带孔重叠**；
  - ESC→FC 5mm 间距 **−0.105mm 干涉**；6.6mm 间距 **+1.495mm** → 用 **6.6mm M2 硅胶 grommet**；
  - 5mm 外径铜柱会压 ESC 底部器件（0.2–0.35mm³ 小重叠）→ 用 **OD ≤4.5mm 胶圈**，或 frame→ESC 抬到 6.6mm。
- 待办：打样称重；Fusion 360 可用 STEP 复核。

## 6. 产物

- ERC/DRC 原始报告：`hw_b0/openfc/build/*.rpt`、`hw_b0/openesc/build/*.rpt`、`hw_b0/frame_105mm/build/*.rpt`（gitignore）
- Gerber/钻孔：`hw_b0/openfc/build/gerbers/`（30 个文件）、`hw_b0/openesc/build/gerbers/`（28 个文件）
- BOM：`hw_b0/openfc/build/bom.csv`、`hw_b0/openesc/build/bom.csv`
- B0 机架 STEP/SVG/PNG：`hw_b0/frame_105mm/build/`（gitignore）
- B0 机架 Gerber/钻孔：`hw_b0/frame_105mm/build/gerbers/`（14 个文件）
- 这些 build 产物只用于打样/SMT 备份，不提交；需要时重新导出。
