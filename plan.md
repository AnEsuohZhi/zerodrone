# plan.md — 方案 A 无感 FOC（2026-12-10 重置）

## 已完成

- [x] 旧 A（FOC+MPC+MT6701）、旧 B（ESC+PID）、B0 首飞原型归档到 `archive/2026-12-10-legacy-ab/`
- [x] 保留 `shared/` 机架几何、`sim/vehicle.py` + `sim/drone_105mm.xml`、`bom/parts_db.yaml`
- [x] 核实 DRV8316 关键参数：3-PWM 模式下 `INLx` 仅作使能；CSA 增益 0.15/0.3/0.6/1.2 V/A，
  输出以 `VREF/2` 为中点（0.3 V/A 仅 ±5.5 A，6 A/轴须用 0.15 V/A）；三路均为**低边采样**

## 架构已定稿（2026-12-10）

- [x] 电源树：3S 9.9–12.6 V → TPS54302 5 V → AP2112K 3V3_DIG / TPS7A2033 3V3_ANA
- [x] 四轴 PWM：12 路，TIM1 (PA8/9/10)、TIM8 (PC6/7/8)、TIM3 (PA6/7/PB0)、TIM4 (PB6/7/8)
- [x] 三路全采：ADC1/2/3 各 4 通道注入，TIM1_TRGO 谷底触发；VBUS 移 ADC1 常规组（PA5）
- [x] 母线分压：10k/3.0k（12.6 V → 2.91 V）
- [x] 保护：入口 SMBJ15CA、`nFAULT` 线与（PD0）、`DRV_EN`（PD1）、CSA 0.15 V/A
- [x] SPI2 共用 + 4 个独立 CS（PE4/PE7/PE8/PE9）
- [x] 引脚表与 `board_pins.h`：`hw_a_foc_mpc/pinout_h743.*`

## 待执行

- [ ] 核对 TIM8/TIM3/TIM4 的 ITR 从模式映射（RM0433）
- [ ] KiCad 10 原理图（电源树 → MCU 最小系统 → IMU/Flash/接口 → 4×DRV8316）→ ERC
- [ ] PCB 35×35 板框 + 25.5 孔位 + 4 层规则 + 四角预摆放 → DRC
- [ ] `bom/bom_hw_a.csv`（含 LCSC 编号）
- [ ] 更新 `shared/airframe_105mm.yaml`：删除 MT6701 避让/磁铁
- [ ] 重写 `bom/parts_db.yaml` 的 `scheme_a_foc_mpc` 段
- [ ] 仿真：`sim/vehicle.py` 无感磁链观测器内环

## 沿用约束

- 105mm 轴距、51mm 桨、2S、65g 目标、单轴 6 A / 0.90 N / 0.0072 N·m
- 4 层、2.0 mm、外 2 oz / 内 1 oz；机臂禁走 VBAT+；中心 34×34 mm
- IMU `ICM-42688-P` 孤岛、独立 3.3 V_IMU
