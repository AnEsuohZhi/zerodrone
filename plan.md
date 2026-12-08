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

## 阶段 3B — B 硬件先打样（下一步，阻塞：KiCad）

- [x] `hw_b_esc_pid/board_105mm.kicad_pcb` 直出 + 静态闭合检查（非 DRC）
- [ ] KiCad 打开确认封装/keepout 语法，补 R6 圆角/原理图
- [ ] 原理图：H743VIT6、TPS54302、LP5907×2、IMU 孤岛、DShot 排针、AIO ESC 叠装
- [ ] `kicad-cli pcb drc` 0 short；Gerber/钻孔/STEP
- [ ] 打样 + 机架强度/IMU 振动/ESC 温度
- 门槛：B 能稳定悬停/阶跃/抗风，机架无共振，ESC 不过温。

## 阶段 3A — A 硬件（B 数据回来后）

- [ ] 4×DRV8316R 热设计 + 相电流/开尔文
- [ ] 4×MT6701 + Ø4×1.5 磁铁 + Ø5mm B.Cu 避让
- [ ] H743VIT6 + 编码器 SPI + 20kHz FOC
- [ ] DRC/Gerber；单路台架 → 四路 → 整机
- 门槛：单路 FOC 零位/电流环稳定，四路不超 6A/轴，MPC 上机不超时。

## 阻塞项

- `kicad-cli` 未安装 → 不能生成/验证 PCB。
- `arm-none-eabi-gcc` 未安装 → 不能编译/验证 C。
- BOM 的 `locked` 只代表选型锁定，封装仍需 KiCad 核对；禁止直接下单。
