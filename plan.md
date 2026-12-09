# plan.md — 105mm 双方案（A: FOC+MPC / B: ESC+PID）

## 锁定基准（2026-12-09）

- 105mm 对角轴距、2 寸 51mm 桨、2S 350–450mAh、**65g**、4 层 2.0mm / 2oz 外 / 1oz 内。
- 中心板 34×34mm / 25.5 孔位；机臂 10mm / R6；电机端 9×9；IMU 8×8 + 1.2mm U 槽。
- A：H743VIT6 + 4×DRV8316R + 4×MT6701（Ø5mm B.Cu 局部避让，6A/轴，0.90N/轴）。
- B：H743VIT6 + 15–20A AIO ESC + DShot600 + 2mΩ/INA180A1 母线采样。
- 料号/封装：`bom/parts_db.yaml`（locked）；BOM：`bom/bom_a.csv`、`bom_b.csv`。

## 阶段 0 — 目录/共享基准（完成）

- [x] `shared/airframe_105mm.yaml`（105/51/65g/2S/0.90N/限幅）
- [x] `bom/parts_db.yaml`（MPN + KiCad footprint）
- [x] `shared/gen_outline_105mm.py` A/B `.kicad_pcb` 直出，`--scheme a|b --check` 通过
- [x] `shared/gen_preview_105mm.py` A/B SVG+JSON 预览
- [x] `sim/drone_105mm.xml`（65.0g，电机半径 52.5mm）

验证：`gen_outline --scheme a|b --check` 输出 105.00mm、4L/2.0mm、20 NPTH、A 4 keepout、Edge.Cuts 80 端点各两次。

## 阶段 1 — 双方案仿真（完成）

- [x] `sim/vehicle.py` 共享被控对象/气动/传感器/混控/姿态/功耗/调度
- [x] `sim/ctrl_foc_mpc.py`：50Hz MPC + 5kHz FOC + MT6701 等效
- [x] `sim/ctrl_esc_pid.py`：PID + DShot 2ms + 8ms 转速跟踪 + 250Hz 陀螺 LPF
- [x] `sim/benchmark_ab.py`：同机 hover/step/gust × A/B
- [x] `sim/test_sim.py`：14 tests
- [x] `sim/sweep_params.py`：轴距/转速/倾角扫描（额外）

基线：A 悬停 7.8mm、阶跃 10.5mm/0.79s、阵风 0.319m/1.02s；B 15.6mm、17.4mm/0.76s、0.395m/1.59s；
功耗均 13.4W；A 峰值 −19%、恢复 −36%，通过 ≥15% 门槛。

## 阶段 2 — C 控制核心（下一步，阻塞：ARM GCC）

- [ ] `fw_a_foc_mpc/`：20kHz FOC、1kHz 姿态、50–100Hz MPC（20 步）
- [ ] `fw_b_esc_pid/`：DShot600、1–4kHz 串级 PID/前馈/滤波
- [ ] 共用 `mixer/attitude` 抽成 C；离线回放对齐 `sim/out/benchmark_ab.csv`
- [ ] H7 目标板最坏耗时/栈/内存预算
- 门槛：`arm-none-eabi-gcc` 可编译 + 离线回放误差 <5% + 20kHz 中断 ≤35µs。

## 阶段 3B — B 硬件先打样（B0 进行中）

### B0 首飞原型（OpenFC + OpenESC，优先）
- [x] `hw_b0/` 导入 OpenFC-Lite-Mini + OpenESC-20x20（KiCad 10，CERN-OHL-S-2.0）
- [x] 许可/来源/固件说明（`hw_b0/SOURCE.md`、`openfc/FIRMWARE.md`、`openesc/FIRMWARE.md`）
- [x] `bom/bom_b0.csv`（优先买组装板）
- [x] ERC/DRC 原样跑通并记录（`hw_b0/ERC-DRC.md`；非 0 error）
- [x] Gerber/钻孔/BOM 导出到 `hw_b0/*/build/`（gitignore）
- [x] **B0-1**：105mm 2 层 2.0mm/2oz 机架；仅 20×20 Ø3.2 孔；无 25.5、无 IMU 槽、无机架 ELRS/VTX；
      6mm 尾部 tab + 2× Ø3.2 扎带孔（孔在 OpenESC 投影外）
- [x] B0 机架 `hw_b0/frame_105mm/board_105mm_b0.kicad_pcb`：22 NPTH、8 组 3 相焊盘、12 条相线；
      DRC 0E/30W/0 unconnected；STEP 已导出（build/gitignore）
- [x] 3D 堆叠检查（CadQuery + STEP）：尾部孔改 tab 后 0 重叠；ESC→FC 用 **6.6mm M2 硅胶 grommet**
      （5mm 会 −0.105mm 干涉；6.6mm 留 +1.495mm）；5mm 外径铜柱会压 ESC 底部器件，用 OD≤4.5mm 胶圈
- [ ] 打样/组装 + 台架（电机/电流/热/振动/推力）；Fusion 360 复核/称重
- [ ] 首飞 + 数据回灌 sim
- 门槛：B0 稳定悬停；机架无共振；OpenESC 2S 不过温；实测全重 75–85g（95g 红线）。

### B1 自绘 H743（B0 数据回来后）
- [x] `hw_b_esc_pid/board_105mm.kicad_pcb` 直出 + 静态闭合检查（非 DRC）
- [ ] KiCad 打开确认封装/keepout 语法，补 R6 圆角/原理图
- [ ] 原理图：H743VIT6、TPS54302、LP5907×2、IMU 孤岛、DShot 排针、AIO ESC 叠装
- [ ] `kicad-cli pcb drc` 0 short；Gerber/钻孔/STEP
- [ ] 打样 + 机架强度/IMU 振动/ESC 温度
- 门槛：B1 能稳定悬停/阶跃/抗风，机架无共振，ESC 不过温。

## 阶段 3A — A 硬件（B 数据回来后）

- [ ] 4×DRV8316R 热设计 + 相电流/开尔文
- [ ] 4×MT6701 + Ø4×1.5 磁铁 + Ø5mm B.Cu 避让
- [ ] H743VIT6 + 编码器 SPI + 20kHz FOC
- [ ] DRC/Gerber；单路台架 → 四路 → 整机
- 门槛：单路 FOC 零位/电流环稳定，四路不超 6A/轴，MPC 上机不超时。

## 阻塞项

- `kicad-cli` 10.0.8 已安装 → B0 参考工程已跑 ERC/DRC；A/B 自绘板仍未画原理图。
- `arm-none-eabi-gcc` 14.3.1 在 STM32CubeIDE 内，尚未进 PATH → C 可编译，但需指定工具链或 CubeIDE 构建。
- BOM 的 `locked` 只代表选型锁定，A/B 封装仍需 KiCad 核对；B0 采购见 `bom/bom_b0.csv`，优先买组装板。
- B0 ERC/DRC 为原样导入结果（OpenFC 8E/161W ERC、3E/18W DRC；OpenESC 28E/313W ERC、0E/399W DRC），未清零；见 `hw_b0/ERC-DRC.md`。
