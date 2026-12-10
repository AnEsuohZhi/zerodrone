# AGENTS.md — 105mm 微型四旋翼双方案并行工程（A：FOC+MPC / B：ESC+PID）

> **2026-12-10 状态**：旧 A（FOC+MPC+MT6701）、旧 B（ESC+PID）与 B0 已整体归档到
> `archive/2026-12-10-legacy-ab/`，不再维护。方案 A 改为**无感 FOC**（4×DRV8316R，一轴一颗，
> 4 颗接 H743VIT6；无编码器、无 BEMF 过零分压，只保留母线电压采样 + 三相低边电流采样）。
> 本文第 1、4、5、6 节描述的是归档前的旧方案，**在新架构定稿前不作为当前依据**；
> 第 3 节的共享硬件与安全红线（4 层板厚、机臂禁走 VBAT+、IMU 孤岛、XT30/TVS 等）继续有效。

## 1. 项目概述与双轨架构
本仓库并行开发与对比两套 **105mm 对角线轴距** 的微型穿越机方案（共享 **2.0 英寸 / 51mm** 螺旋桨、**2S** 锂聚合物电池、一体化 4 层 PCB 机架及 MuJoCo 物理机身模型）：

- **方案 A（自研高精路线：`FOC + MPC`）**：`STM32H743VIT6` 直接驱动 4 路 FOC（4×`DRV8316R` + 4×`MT6701` 磁编码器 + 相电流采样），外环运行带物理约束的 MPC，用于低速精确力矩、防饱和与抗阵风。
- **方案 B（主流基线路线：`无感 ESC + 串级 PID`）**：同一 `H743VIT6` + DShot600 + 15–20A 四合一 AIO ESC，无编码器/相电流，作为先飞兜底与 A 的对照组。

默认交流与注释语言：**简体中文**（代码标识符、物理量单位与通用术语可使用英文/国际单位制）。

---

## 2. 仓库目录规范
- `AGENTS.md` — 本规范与双方案约束。
- `shared/`
  - `airframe_105mm.yaml` — 共享物理参数（105mm、51mm 桨、65g、2S、限幅）。
  - `gen_outline_105mm.py` — 直出 KiCad 8/9 `.kicad_pcb`（`--scheme a|b`、`--check`）。
  - `gen_preview_105mm.py` — SVG/JSON 预览与尺寸检查（`--variant A|B`）。
  - `out/outline_A|B.{json,svg}` — 几何评审件。
- `sim/`
  - `drone_105mm.xml` — 共享 MJCF。
  - `vehicle.py` — A/B 共享被控对象/气动/传感器/混控/姿态/功耗/调度。
  - `ctrl_foc_mpc.py` — A：带约束 MPC + FOC + MT6701。
  - `ctrl_esc_pid.py` — B：PID + DShot ESC + 陀螺低通。
  - `benchmark_ab.py` — 同机 A/B 对标。
  - `sweep_params.py` / `test_sim.py` — 额外设计扫描与 14 个测试。
- `fw_a_foc_mpc/` — A 固件接口/任务预算（20 kHz FOC / 1 kHz 姿态 / 50–100 Hz MPC）。
- `fw_b_esc_pid/` — B 固件接口（DShot / 串级 PID / Betaflight 兜底）。
- `hw_a_foc_mpc/` / `hw_b_esc_pid/` — 各自原理图/PCB 约束与 `build/`。
- `bom/` — `parts_db.yaml`、`bom_a.csv`、`bom_b.csv`、`bom_compare.md`。

---

## 3. 共享硬件与安全红线（A/B 均须遵守）
1. **4 层 PCB 机架**：
   - 板厚 **2.0 mm**、外层 **2 oz** / 内层 **1 oz**、True-X、对角线 **105 mm**（电机中心到原点 52.5 mm）。
   - 中心主板 **34×34 mm**，四角 45° 倒角；机臂宽 **10 mm**、根部 **R6**。
   - 中心 **25.5×25.5 mm** M2；电机端 **9×9 mm** M2。
   - 2 寸桨 **51 mm**；相邻桨尖净空 **23.2 mm**。
2. **电气安全**：
   - **机臂严禁走 VBAT+**；机臂只走 U/V/W（A 另加 MT6701 信号），断臂不引爆电池。
   - 入口 TVS `SMBJ15CA` + 低 ESR 固态电容；单轴峰值 **6 A**。
3. **IMU**：
   - `ICM-42688-P` 置于 **8×8 mm** U 型槽孤岛，槽宽 **1.2 mm**，颈部 **2.5 mm**；
     蛇形跨槽，独立 `3.3V_IMU` LDO（`LP5907`）。
4. **接口**：XT30（`Amass XT30PW-M`）、ELRS UART、VTX SH1.0 + LC、SWD/Type-C。

---

## 4. 双方案独立约束

### 4.1 方案 A：FOC + MPC
- 主控 **STM32H743VIT6**；4× **DRV8316RRGFR**（3-PWM + 内置 CSA）；4× **MT6701QT-STD**（QFN-16，SPI）。
- **编码器避让**：MT6701 贴机臂末端 B.Cu，中心 **Ø4×1.5 mm** 径向磁铁；只做 **Ø5 mm 局部** 铺铜/走线避让，
  **不再要求旧版 Ø8 四层大挖空**。
- 频率：20 kHz FOC/编码器/SVPWM/过流；1 kHz 姿态/混控；50–100 Hz 带约束 MPC。
- 6 A/轴、`tau_max=0.0072 N*m`；MPC 需含电流/力矩、倾角、增量平滑约束。

### 4.2 方案 B：无感 ESC + PID
- 主控 **STM32H743VIT6**（与 A 共用）；DShot600 对接 15–20A 25.5×25.5 AIO ESC。
- 无编码器、无相电流；机臂只走 U/V/W；母线 **2 mΩ 2512 shunt + INA180A1**。
- `1–4 kHz` 串级 PID + 前馈 + 陀螺低通/动态陷波；可直接 Betaflight。

---

## 5. 仿真接口与工作流
1. 统一 SI 量纲（`rad`、`rad/s`、`A`、`N*m`、`N`、`V`、`s`）；高层不读寄存器/ADC 原始值。
2. 小步快跑；每次修改后运行 Python 测试/仿真、C 编译或 `kicad-cli pcb drc` 并汇报。
3. 禁止虚构未核实封装/料号；以 `bom/parts_db.yaml` 为准，原理图/PCB/BOM 位号一一对应。
4. 覆盖 Gerber/BOM 或改共享接口前先确认。

---

## 6. 本机环境与当前状态（2026-12-09）

### 6.1 环境
- `py -3`（Python 3.11.9）；MuJoCo 3.3.3、numpy 2.4.6、scipy 1.17.1、matplotlib、PyYAML 6.0.3。
- Windows 的 `MUJOCO_GL=egl` 非法；`sim/vehicle.py` 自动改 `disable`。
- `kicad-cli` **10.0.8 已安装**（per-user）；`arm-none-eabi-gcc` **14.3.1 在 STM32CubeIDE 内**，尚未进 PATH；C 编译/DRC 可执行。

### 6.2 当前实现
- `sim/vehicle.py`：共享底座（MJCF、气动、传感器、混控、姿态、参考、功耗、调度）。
- `sim/ctrl_foc_mpc.py` / `ctrl_esc_pid.py`：A/B 控制器。
- `sim/benchmark_ab.py`：A/B 对标，输出 `sim/out/benchmark_ab.{csv,png}`。
- `sim/test_sim.py`：14 个测试；`sweep_params.py`：可选设计扫描。
- `shared/gen_outline_105mm.py`：直出 A/B `.kicad_pcb`；静态检查括号/20 NPTH/A 4 keepout/Edge.Cuts 闭合。
  `gen_preview_105mm.py` 仍输出 SVG/JSON。KiCad DRC/STEP 待 `kicad-cli`。

### 6.3 A/B 基线（同一架 105mm、65g、51mm 桨、2S）
同一 `k_f=1e-7`、`k_m=8e-10`、`tau_max=0.0072`、`i_max=6A`、`thrust_max=0.90 N/轴`；B 含 2 ms DShot + 8 ms 转速跟踪 + 250 Hz 陀螺低通；功耗同一模型。

- A：悬停 RMSE **7.8 mm**，阶跃 **10.5 mm / 0.79 s / 1.5 mm 超调**，阵风 **67.3 mm / 0.319 m / 1.02 s**，求解 **0.5–0.9 ms**。
- B：悬停 **15.6 mm**，阶跃 **17.4 mm / 0.76 s / 2.6 mm**，阵风 **97.7 mm / 0.395 m / 1.59 s**，求解 **0.07–0.08 ms**。
- 悬停功耗均 **13.4 W**；A 阵风峰值 **−19%**、恢复 **−36%**，通过 ≥15% 门槛。
- **结论：B 先打样；A 等 B 机架/振动数据后再打板。**

### 6.4 产物
- `sim/out/` 已 gitignore；`shared/out/` 的 SVG/JSON 提交；`hw_a_foc_mpc/board_105mm.kicad_pcb` 与
  `hw_b_esc_pid/board_105mm.kicad_pcb` 提交；`hw_*/build/` 只放 KiCad/Gerber/STEP 产物。
- `hw_b0/`：B0 参考工程（OpenFC/OpenESC）+ 文档；`hw_b0/*/build/` 已 gitignore；
  `bom/bom_b0.csv` 是 B0 采购 BOM。

### 6.5 B0 首飞原型（OpenFC + OpenESC，进行中）
- **B0 ≠ B1**：B0 用 `refs/opendrone` 的 OpenFC-Lite-Mini（RP2354A/BMI270）+ OpenESC-20x20
  （4×AT32F421/AM32，2–6S），走 Betaflight/AM32，用于首飞/机架/振动/热数据；B1 仍是自绘 H743。
- 机架：105mm、**2 层 2.0mm/2oz**、**仅 20×20 Ø3.2 孔**、无 25.5 双孔、无 IMU U 槽、
  无机架 ELRS/VTX；机臂 U/V/W 2oz + 每臂 2×3 相线焊盘；6mm 尾部 tab + 2×Ø3.2 扎带孔；
  XT30+TVS+470µF 直接焊 OpenESC。
- 质量预期 **75–85g**（视是否带图传；95g 红线）；65g 是 A/B1 的设计目标，不是 B0。
- B0-0（导入/许可/文档/ERC-DRC/Gerber-BOM）已完成；B0-1 机架已生成
  `hw_b0/frame_105mm/board_105mm_b0.kicad_pcb`（22 NPTH，DRC 0E/30W，STEP 已导出）。
- 3D 堆叠检查（CadQuery + STEP）：尾部孔改 tab 后 0 重叠；ESC→FC 用 **6.6mm M2 硅胶 grommet**
  （5mm 会 −0.105mm 干涉；6.6mm 留 +1.495mm）；5mm 外径铜柱会压 ESC 底部器件，用 OD≤4.5mm 胶圈。
- 待打样称重；Fusion 360 可用导出的 STEP 复核。
- 参考工程 ERC/DRC 为**原样导入**结果，见 `hw_b0/ERC-DRC.md`；不等于 0 error；B0 机架 DRC 0 error。
