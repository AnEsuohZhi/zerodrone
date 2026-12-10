# plan.md — 方案 A 无感 FOC（2026-12-10 重置）

## 已完成

- [x] 旧 A（FOC+MPC+MT6701）、旧 B（ESC+PID）、B0 首飞原型归档到 `archive/2026-12-10-legacy-ab/`
- [x] 保留 `shared/` 机架几何、`sim/vehicle.py` + `sim/drone_105mm.xml`、`bom/parts_db.yaml`
- [x] 核实 DRV8316 关键参数：3-PWM 模式下 `INLx` 仅作使能；CSA 增益 0.15/0.3/0.6/1.2 V/A，
  输出以 `VREF/2` 为中点（0.3 V/A 仅 ±5.5 A，6 A/轴须用 0.15 V/A）；三路均为**低边采样**

## 待架构定稿（等用户给完整方案 A 架构）

- [ ] 电源树：2S → 5 V（TPS54302）→ 3.3 V_DIG / 3.3 V_IMU（LP5907）
- [ ] 四轴 PWM 分配：每轴 3 路，共 12 路；ADC 触发源只认 TIM1/2/3/4/6/8/15
- [ ] 四轴电流采样：3× SOx/轴 → ADC1/2/3 同步注入组，中点触发；低占空比窗口约束
- [ ] 母线电压采样：10k/3.3k 分压（8.4 V → 2.08 V）+ 100 nF
- [ ] 保护：入口 TVS、母线欠压、`nFAULT`、`DRVOFF`、过流档位（16/24 A）
- [ ] SPI 总线：4 颗 DRV8316 共用 SPI2 + 4 个独立 `nSCS`

## 待执行

- [ ] 引脚分配表（按 STM32H743VIT6 LQFP-100 数据手册逐脚核对）
- [ ] 更新 `shared/airframe_105mm.yaml`：删除 MT6701 避让/磁铁
- [ ] 重写 `bom/parts_db.yaml` 的 `scheme_a_foc_mpc` 段
- [ ] KiCad 10 原理图 → PCB 布局 → `kicad-cli pcb drc` → Gerber/STEP
- [ ] 仿真：`sim/vehicle.py` 的无感磁链观测器内环（替换旧编码器内环）

## 沿用约束

- 105mm 轴距、51mm 桨、2S、65g 目标、单轴 6 A / 0.90 N / 0.0072 N·m
- 4 层、2.0 mm、外 2 oz / 内 1 oz；机臂禁走 VBAT+；中心 34×34 mm
- IMU `ICM-42688-P` 孤岛、独立 3.3 V_IMU
