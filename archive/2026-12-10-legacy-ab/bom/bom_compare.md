# BOM A/B 对照（105mm / 2 寸 / 2S / 65g）

核心料号/封装已按 `bom/parts_db.yaml` 锁定；**KiCad 库与封装仍需在原理图阶段逐一核对**，
未完成封装核对前禁止下单。

| 项目 | 方案 A：FOC+MPC | 方案 B：ESC+PID |
|---|---|---|
| 主控 | STM32H743VIT6 (LQFP-100) | STM32H743VIT6 (LQFP-100) |
| 电机驱动 | 4× DRV8316RRGFR (VQFN-40) | 1× 15–20A AIO ESC (25.5 叠装) |
| 相电流 | 4 路（DRV8316R 内置 CSA） | 无 |
| 编码器 | 4× MT6701QT-STD (QFN-16) | 无 |
| 母线电流 | 可选（A 未放 shunt） | 2mΩ 2512 + INA180A1 |
| 机臂走线 | U/V/W + MT6701 SPI | 仅 U/V/W |
| 电池 | 2S 350–450mAh XT30 | 2S 350–450mAh XT30 |
| 轴距/桨 | 105mm / 51mm | 105mm / 51mm |
| 单轴峰值 | 6A（DRV8316R 8A 峰值降额） | AIO ESC 15–20A |
| 装配/维修 | 高难度、成本高 | 低难度、可替换 |
| 仿真基线 | `ctrl_foc_mpc.py` | `ctrl_esc_pid.py` |
| 硬件状态 | 几何/约束，未画板 | 几何/约束，未画板 |

## 关键差异

- A 的 4×DRV8316R + 4×MT6701 是成本/装配/炸机维修的主要来源；换来阵风峰值 −19%、
  恢复 −36%（105mm/2S/65g 仿真口径：A 0.319m/1.02s vs B 0.395m/1.59s）。
- B 的 AIO ESC 把功率级变成可替换模块，机臂只做无源铜皮；机械验证优先走 B。
- 两套共用 H743VIT6、XT30、ELRS/VTX/SWD/Type-C 与 34×34 中心板。

## 待办

- [ ] 在 KiCad 中核对 `bom/parts_db.yaml` 的每个 footprint（尤其 DRV8316R QFN 散热焊盘、
      MT6701 QFN-16、XT30PW-M 自定义封装）。
- [ ] 原理图锁定后展开 0402 阻容、TVS、LDO 外围与 DShot 排针。
- [ ] 加入价格/替代料列；BOM 的 `status=locked` 只代表选型锁定，不代表封装已验证。
