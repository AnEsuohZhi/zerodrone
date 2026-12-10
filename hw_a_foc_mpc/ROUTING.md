# 布线优先级与分层建议

> 由 `scripts/make_routing_guide.py` 从 `pads.json` 自动生成。
> 按这个顺序走，前面的网络占好位置后，后面的才有通道。

## 分层规划

| 层 | 用途 |
|---|---|
| F.Cu (2 oz) | 电机相线、电源主干、DRV 控制、串口/调试 |
| In1.Cu (1 oz) | **PGND 整面**，不布线 |
| In2.Cu (1 oz) | **VBAT 整面**，不布线 |
| B.Cu (2 oz) | 电流采样模拟、QSPI、IMU SPI、USB |

## 走线顺序（数字小的先走）

| 优先级 | 类别 | 网络数 | 典型跨度 | 建议层 | 要点 |
|---|---|---|---|---|---|
| 0 | 平面 | 1 | 0.0 mm | In1 | 焊盘打过孔到平面，不走线 |
| 0 | 平面 | 1 | 0.0 mm | In2 | 焊盘打过孔到平面，不走线 |
| 1 | 电机相线 | 12 | 12.4 mm | F.Cu | 贴片盘正对 DRV 的 OUT，直连 <1 mm；不要绕 |
| 2 | 电源主干 | 4 | 36.7 mm | F.Cu | Buck/LDO 输出到负载，宽线；3V3 在 MCU 下方补过孔 |
| 3 | DRV 内部电源 | 24 | 0.0 mm | F.Cu | ⚠️ 只有 1 个焊盘：对应无源器件还没摆放，走不了 |
| 4 | 电流采样模拟 | 12 | 0.0 mm | B.Cu | ⚠️ 只有 1 个焊盘：对应无源器件还没摆放，走不了 |
| 5 | QSPI Flash | 6 | 24.6 mm | B.Cu | 6 根 25 MHz，等长不严但必须连续参考平面；整组贴着 U4-U6 走 |
| 6 | IMU SPI | 3 | 9.9 mm | B.Cu | IMU 在背面，直接 B.Cu，长度 <15 mm |
| 7 | DRV 控制 | 20 | 20.4 mm | F.Cu | 12 根 PWM + 4 根 CS + 4 根 SLEEP，从 MCU 四边分头扇出 |
| 8 | 共用控制 | 2 | 38.6 mm | F.Cu | DRV_EN 一拖四、nFAULT 线与，走最外层，注意上拉位置 |
| 9 | USB | 4 | 17.6 mm | F.Cu | D+/D− 差分不用控阻抗，但要并排等长；CC 电阻靠近座子 |
| 11 | 调试 | 4 | 26.8 mm | F.Cu | SWD 从左边 J4 进；NRST 加 100nF 到地 |
| 12 | 时钟/内核 | 4 | 5.3 mm | F.Cu | 晶振回路最短；VCAP 两颗 2.2 µF 就近 |
| 13 | 电压采样 | 1 | 0.0 mm | F.Cu | ⚠️ 只有 1 个焊盘：对应无源器件还没摆放，走不了 |
| 14 | 指示 | 1 | 0.0 mm | F.Cu | ⚠️ 只有 1 个焊盘：对应无源器件还没摆放，走不了 |
| 99 | 通用/其他 | 26 | 39.1 mm | F.Cu | 按最近距离走，避开上面几类 |

## 逐网络清单

| 优先级 | 网络 | 焊盘 | 跨度 mm | 层 | MCU 扇出 |
|---|---|---|---|---|---|
| 1 | `M1_A` | 3 | 4.2 | F.Cu | — |
| 1 | `M1_B` | 3 | 7.3 | F.Cu | — |
| 1 | `M1_C` | 3 | 10.4 | F.Cu | — |
| 1 | `M2_A` | 3 | 12.4 | F.Cu | — |
| 1 | `M2_B` | 3 | 10.0 | F.Cu | — |
| 1 | `M2_C` | 3 | 8.0 | F.Cu | — |
| 1 | `M3_A` | 3 | 7.4 | F.Cu | — |
| 1 | `M3_B` | 3 | 7.3 | F.Cu | — |
| 1 | `M3_C` | 3 | 7.2 | F.Cu | — |
| 1 | `M4_A` | 3 | 9.9 | F.Cu | — |
| 1 | `M4_B` | 3 | 10.0 | F.Cu | — |
| 1 | `M4_C` | 3 | 10.0 | F.Cu | — |
| 2 | `+3V3_DIG` | 11 | 33.5 | F.Cu | 上/下/右/左 |
| 2 | `+3V3_ANA` | 8 | 36.7 | F.Cu | 左 |
| 2 | `+5V` | 6 | 30.7 | F.Cu | — |
| 2 | `VBUS_5V` | 4 | 4.9 | F.Cu | — |
| 3 | `M1_AVDD` | 1 | 0.0 | F.Cu | — |
| 3 | `M1_CP` | 1 | 0.0 | F.Cu | — |
| 3 | `M1_CPH` | 1 | 0.0 | F.Cu | — |
| 3 | `M1_CPL` | 1 | 0.0 | F.Cu | — |
| 3 | `M1_FB_BK` | 1 | 0.0 | F.Cu | — |
| 3 | `M1_SW_BK` | 1 | 0.0 | F.Cu | — |
| 3 | `M2_AVDD` | 1 | 0.0 | F.Cu | — |
| 3 | `M2_CP` | 1 | 0.0 | F.Cu | — |
| 3 | `M2_CPH` | 1 | 0.0 | F.Cu | — |
| 3 | `M2_CPL` | 1 | 0.0 | F.Cu | — |
| 3 | `M2_FB_BK` | 1 | 0.0 | F.Cu | — |
| 3 | `M2_SW_BK` | 1 | 0.0 | F.Cu | — |
| 3 | `M3_AVDD` | 1 | 0.0 | F.Cu | — |
| 3 | `M3_CP` | 1 | 0.0 | F.Cu | — |
| 3 | `M3_CPH` | 1 | 0.0 | F.Cu | — |
| 3 | `M3_CPL` | 1 | 0.0 | F.Cu | — |
| 3 | `M3_FB_BK` | 1 | 0.0 | F.Cu | — |
| 3 | `M3_SW_BK` | 1 | 0.0 | F.Cu | — |
| 3 | `M4_AVDD` | 1 | 0.0 | F.Cu | — |
| 3 | `M4_CP` | 1 | 0.0 | F.Cu | — |
| 3 | `M4_CPH` | 1 | 0.0 | F.Cu | — |
| 3 | `M4_CPL` | 1 | 0.0 | F.Cu | — |
| 3 | `M4_FB_BK` | 1 | 0.0 | F.Cu | — |
| 3 | `M4_SW_BK` | 1 | 0.0 | F.Cu | — |
| 4 | `M1_SOA_RAW` | 1 | 0.0 | B.Cu | — |
| 4 | `M1_SOB_RAW` | 1 | 0.0 | B.Cu | — |
| 4 | `M1_SOC_RAW` | 1 | 0.0 | B.Cu | — |
| 4 | `M2_SOA_RAW` | 1 | 0.0 | B.Cu | — |
| 4 | `M2_SOB_RAW` | 1 | 0.0 | B.Cu | — |
| 4 | `M2_SOC_RAW` | 1 | 0.0 | B.Cu | — |
| 4 | `M3_SOA_RAW` | 1 | 0.0 | B.Cu | — |
| 4 | `M3_SOB_RAW` | 1 | 0.0 | B.Cu | — |
| 4 | `M3_SOC_RAW` | 1 | 0.0 | B.Cu | — |
| 4 | `M4_SOA_RAW` | 1 | 0.0 | B.Cu | — |
| 4 | `M4_SOB_RAW` | 1 | 0.0 | B.Cu | — |
| 4 | `M4_SOC_RAW` | 1 | 0.0 | B.Cu | — |
| 5 | `QSPI_CLK` | 2 | 6.9 | B.Cu | 下 |
| 5 | `QSPI_IO0` | 2 | 6.2 | B.Cu | 右 |
| 5 | `QSPI_IO1` | 2 | 6.7 | B.Cu | 右 |
| 5 | `QSPI_IO2` | 2 | 24.6 | B.Cu | 左 |
| 5 | `QSPI_IO3` | 2 | 4.7 | B.Cu | 右 |
| 5 | `QSPI_NCS` | 2 | 9.6 | B.Cu | 下 |
| 6 | `SPI1_MISO` | 2 | 7.6 | B.Cu | 上 |
| 6 | `SPI1_MOSI` | 2 | 8.9 | B.Cu | 上 |
| 6 | `SPI1_SCK` | 2 | 9.9 | B.Cu | 上 |
| 7 | `M1_PWM_A` | 2 | 14.4 | F.Cu | 右 |
| 7 | `M1_PWM_B` | 2 | 13.3 | F.Cu | 右 |
| 7 | `M1_PWM_C` | 2 | 12.4 | F.Cu | 右 |
| 7 | `M1_nCS` | 2 | 8.5 | F.Cu | 左 |
| 7 | `M2_PWM_A` | 2 | 5.6 | F.Cu | 右 |
| 7 | `M2_PWM_B` | 2 | 6.7 | F.Cu | 右 |
| 7 | `M2_PWM_C` | 2 | 7.9 | F.Cu | 右 |
| 7 | `M2_nCS` | 2 | 18.0 | F.Cu | 下 |
| 7 | `M3_PWM_A` | 2 | 20.4 | F.Cu | 上 |
| 7 | `M3_PWM_B` | 2 | 19.6 | F.Cu | 上 |
| 7 | `M3_PWM_C` | 2 | 18.9 | F.Cu | 上 |
| 7 | `M3_nCS` | 2 | 1.5 | F.Cu | 下 |
| 7 | `M4_PWM_A` | 2 | 13.3 | F.Cu | 下 |
| 7 | `M4_PWM_B` | 2 | 14.4 | F.Cu | 下 |
| 7 | `M4_PWM_C` | 2 | 16.2 | F.Cu | 下 |
| 7 | `M4_nCS` | 2 | 18.2 | F.Cu | 下 |
| 7 | `M1_nSLEEP` | 1 | 0.0 | F.Cu | — |
| 7 | `M2_nSLEEP` | 1 | 0.0 | F.Cu | — |
| 7 | `M3_nSLEEP` | 1 | 0.0 | F.Cu | — |
| 7 | `M4_nSLEEP` | 1 | 0.0 | F.Cu | — |
| 8 | `DRV_EN` | 13 | 38.6 | F.Cu | 上 |
| 8 | `DRV_FAULT` | 5 | 36.0 | F.Cu | 上 |
| 9 | `USB_DM` | 3 | 17.6 | F.Cu | 右 |
| 9 | `USB_DP` | 3 | 17.4 | F.Cu | 右 |
| 9 | `USB_CC1` | 1 | 0.0 | F.Cu | — |
| 9 | `USB_CC2` | 1 | 0.0 | F.Cu | — |
| 11 | `NRST` | 2 | 9.4 | F.Cu | 左 |
| 11 | `SWCLK` | 2 | 26.1 | F.Cu | 上 |
| 11 | `SWDIO` | 2 | 26.8 | F.Cu | 右 |
| 11 | `BOOT0` | 1 | 0.0 | F.Cu | 上 |
| 12 | `HSE_IN` | 2 | 4.9 | F.Cu | 左 |
| 12 | `HSE_OUT` | 2 | 5.3 | F.Cu | 左 |
| 12 | `VCAP1` | 1 | 0.0 | F.Cu | 下 |
| 12 | `VCAP2` | 1 | 0.0 | F.Cu | 右 |
| 13 | `ADC_VBUS` | 1 | 0.0 | F.Cu | 下 |
| 14 | `LED_K` | 1 | 0.0 | F.Cu | 下 |
| 99 | `AGND` | 11 | 39.1 | F.Cu | 左 |
| 99 | `SPI2_MISO` | 5 | 36.7 | F.Cu | 右 |
| 99 | `SPI2_MOSI` | 5 | 36.7 | F.Cu | 右 |
| 99 | `SPI2_SCK` | 5 | 36.7 | F.Cu | 右 |
| 99 | `IMU_CS` | 2 | 15.9 | F.Cu | 上 |
| 99 | `IMU_INT` | 2 | 11.2 | F.Cu | 上 |
| 99 | `SW_5V` | 2 | 5.6 | F.Cu | — |
| 99 | `UART2_RX` | 2 | 25.3 | F.Cu | 上 |
| 99 | `UART2_TX` | 2 | 24.6 | F.Cu | 上 |
| 99 | `UART3_RX` | 2 | 22.6 | F.Cu | 右 |
| 99 | `UART3_TX` | 2 | 23.7 | F.Cu | 右 |
| 99 | `BOOT_5V` | 1 | 0.0 | F.Cu | — |
| 99 | `EN_5V` | 1 | 0.0 | F.Cu | — |
| 99 | `FB_5V` | 1 | 0.0 | F.Cu | — |
| 99 | `M1_SOA` | 1 | 0.0 | F.Cu | 左 |
| 99 | `M1_SOB` | 1 | 0.0 | F.Cu | 下 |
| 99 | `M1_SOC` | 1 | 0.0 | F.Cu | 左 |
| 99 | `M2_SOA` | 1 | 0.0 | F.Cu | 左 |
| 99 | `M2_SOB` | 1 | 0.0 | F.Cu | 下 |
| 99 | `M2_SOC` | 1 | 0.0 | F.Cu | 左 |
| 99 | `M3_SOA` | 1 | 0.0 | F.Cu | 左 |
| 99 | `M3_SOB` | 1 | 0.0 | F.Cu | 下 |
| 99 | `M3_SOC` | 1 | 0.0 | F.Cu | 左 |
| 99 | `M4_SOA` | 1 | 0.0 | F.Cu | 左 |
| 99 | `M4_SOB` | 1 | 0.0 | F.Cu | 下 |
| 99 | `M4_SOC` | 1 | 0.0 | F.Cu | 左 |

## 布线前必须先做的事：放完剩余的 114 个器件

现在板上只摆了 23 个锚点器件，**114 个无源/接插件还没放**，
其中很多网络只有一个焊盘（比如 DRV 的 CPL/CPH 电容、反馈电阻、AVDD 电容），
不摆器件就没法布线。

| 位号 | 值 | 封装 | 所属块 |
|---|---|---|---|
| C10 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 03 3V3 数字/模拟 LDO |
| C11 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 03 3V3 数字/模拟 LDO |
| C12 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 03 3V3 数字/模拟 LDO |
| C13 | 10nF/16V | Capacitor_SMD:C_0402_1005Metric | 03 3V3 数字/模拟 LDO |
| C14 | 4.7uF/10V | Capacitor_SMD:C_0805_2012Metric | 04 USB Type-C |
| C15 | 10pF/50V | Capacitor_SMD:C_0402_1005Metric | 05 STM32H743 最小系统 |
| C16 | 10pF/50V | Capacitor_SMD:C_0402_1005Metric | 05 STM32H743 最小系统 |
| C17 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 05 STM32H743 最小系统 |
| C18 | 2.2uF/10V | Capacitor_SMD:C_0603_1608Metric | 05 STM32H743 最小系统 |
| C19 | 2.2uF/10V | Capacitor_SMD:C_0603_1608Metric | 05 STM32H743 最小系统 |
| C2 | 10uF/25V | Capacitor_SMD:C_1206_3216Metric | 01 电源输入 |
| C20 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 05 STM32H743 最小系统 |
| C21 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 05 STM32H743 最小系统 |
| C22 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 05 STM32H743 最小系统 |
| C23 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 05 STM32H743 最小系统 |
| C24 | 4.7uF/10V | Capacitor_SMD:C_0805_2012Metric | 05 STM32H743 最小系统 |
| C25 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 05 STM32H743 最小系统 |
| C26 | 10nF/16V | Capacitor_SMD:C_0402_1005Metric | 05 STM32H743 最小系统 |
| C27 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 05 STM32H743 最小系统 |
| C28 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 05 STM32H743 最小系统 |
| C29 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 06 IMU + QSPI Flash |
| C3 | 100nF/50V | Capacitor_SMD:C_0402_1005Metric | 01 电源输入 |
| C30 | 2.2uF/10V | Capacitor_SMD:C_0603_1608Metric | 06 IMU + QSPI Flash |
| C31 | 10nF/16V | Capacitor_SMD:C_0402_1005Metric | 06 IMU + QSPI Flash |
| C32 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 06 IMU + QSPI Flash |
| C33 | 10uF/25V | Capacitor_SMD:C_0805_2012Metric | 08.1 DRV8316R M1 |
| C34 | 100nF/25V | Capacitor_SMD:C_0402_1005Metric | 08.1 DRV8316R M1 |
| C35 | 1uF/16V | Capacitor_SMD:C_0402_1005Metric | 08.1 DRV8316R M1 |
| C36 | 47nF/25V | Capacitor_SMD:C_0402_1005Metric | 08.1 DRV8316R M1 |
| C37 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 08.1 DRV8316R M1 |
| C38 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 08.1 DRV8316R M1 |
| C39 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 08.1 DRV8316R M1 |
| C4 | 100nF/25V | Capacitor_SMD:C_0402_1005Metric | 02 3S->5V Buck |
| C40 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 08.1 DRV8316R M1 |
| C41 | 1nF/50V C0G | Capacitor_SMD:C_0402_1005Metric | 08.1 DRV8316R M1 |
| C42 | 1nF/50V C0G | Capacitor_SMD:C_0402_1005Metric | 08.1 DRV8316R M1 |
| C43 | 1nF/50V C0G | Capacitor_SMD:C_0402_1005Metric | 08.1 DRV8316R M1 |
| C44 | 10uF/25V | Capacitor_SMD:C_0805_2012Metric | 08.2 DRV8316R M2 |
| C45 | 100nF/25V | Capacitor_SMD:C_0402_1005Metric | 08.2 DRV8316R M2 |
| C46 | 1uF/16V | Capacitor_SMD:C_0402_1005Metric | 08.2 DRV8316R M2 |
| C47 | 47nF/25V | Capacitor_SMD:C_0402_1005Metric | 08.2 DRV8316R M2 |
| C48 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 08.2 DRV8316R M2 |
| C49 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 08.2 DRV8316R M2 |
| C5 | 22uF/25V | Capacitor_SMD:C_1206_3216Metric | 02 3S->5V Buck |
| C50 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 08.2 DRV8316R M2 |
| C51 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 08.2 DRV8316R M2 |
| C52 | 1nF/50V C0G | Capacitor_SMD:C_0402_1005Metric | 08.2 DRV8316R M2 |
| C53 | 1nF/50V C0G | Capacitor_SMD:C_0402_1005Metric | 08.2 DRV8316R M2 |
| C54 | 1nF/50V C0G | Capacitor_SMD:C_0402_1005Metric | 08.2 DRV8316R M2 |
| C55 | 10uF/25V | Capacitor_SMD:C_0805_2012Metric | 08.3 DRV8316R M3 |
| C56 | 100nF/25V | Capacitor_SMD:C_0402_1005Metric | 08.3 DRV8316R M3 |
| C57 | 1uF/16V | Capacitor_SMD:C_0402_1005Metric | 08.3 DRV8316R M3 |
| C58 | 47nF/25V | Capacitor_SMD:C_0402_1005Metric | 08.3 DRV8316R M3 |
| C59 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 08.3 DRV8316R M3 |
| C6 | 22uF/25V | Capacitor_SMD:C_1206_3216Metric | 02 3S->5V Buck |
| C60 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 08.3 DRV8316R M3 |
| C61 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 08.3 DRV8316R M3 |
| C62 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 08.3 DRV8316R M3 |
| C63 | 1nF/50V C0G | Capacitor_SMD:C_0402_1005Metric | 08.3 DRV8316R M3 |
| C64 | 1nF/50V C0G | Capacitor_SMD:C_0402_1005Metric | 08.3 DRV8316R M3 |
| C65 | 1nF/50V C0G | Capacitor_SMD:C_0402_1005Metric | 08.3 DRV8316R M3 |
| C66 | 10uF/25V | Capacitor_SMD:C_0805_2012Metric | 08.4 DRV8316R M4 |
| C67 | 100nF/25V | Capacitor_SMD:C_0402_1005Metric | 08.4 DRV8316R M4 |
| C68 | 1uF/16V | Capacitor_SMD:C_0402_1005Metric | 08.4 DRV8316R M4 |
| C69 | 47nF/25V | Capacitor_SMD:C_0402_1005Metric | 08.4 DRV8316R M4 |
| C7 | 100nF/25V | Capacitor_SMD:C_0402_1005Metric | 02 3S->5V Buck |
| C70 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 08.4 DRV8316R M4 |
| C71 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 08.4 DRV8316R M4 |
| C72 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 08.4 DRV8316R M4 |
| C73 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 08.4 DRV8316R M4 |
| C74 | 1nF/50V C0G | Capacitor_SMD:C_0402_1005Metric | 08.4 DRV8316R M4 |
| C75 | 1nF/50V C0G | Capacitor_SMD:C_0402_1005Metric | 08.4 DRV8316R M4 |
| C76 | 1nF/50V C0G | Capacitor_SMD:C_0402_1005Metric | 08.4 DRV8316R M4 |
| C77 | 100nF/16V | Capacitor_SMD:C_0402_1005Metric | 09 公共偏置 / 地汇合 |
| C8 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 03 3V3 数字/模拟 LDO |
| C9 | 1uF/10V | Capacitor_SMD:C_0402_1005Metric | 03 3V3 数字/模拟 LDO |
| D2 | SS14 | Diode_SMD:D_SMA | 04 USB Type-C |
| D3 | LED_GREEN | LED_SMD:LED_0603_1608Metric | 05 STM32H743 最小系统 |
| NT1 | AGND-PGND | hw_a:NetTie_2 | 09 公共偏置 / 地汇合 |
| R1 | 73.2k 1% | Resistor_SMD:R_0402_1005Metric | 02 3S->5V Buck |
| R10 | 22R 1% | Resistor_SMD:R_0603_1608Metric | 08.1 DRV8316R M1 |
| R11 | 10k 1% | Resistor_SMD:R_0402_1005Metric | 08.1 DRV8316R M1 |
| R12 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 08.1 DRV8316R M1 |
| R13 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 08.1 DRV8316R M1 |
| R14 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 08.1 DRV8316R M1 |
| R15 | 22R 1% | Resistor_SMD:R_0603_1608Metric | 08.2 DRV8316R M2 |
| R16 | 10k 1% | Resistor_SMD:R_0402_1005Metric | 08.2 DRV8316R M2 |
| R17 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 08.2 DRV8316R M2 |
| R18 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 08.2 DRV8316R M2 |
| R19 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 08.2 DRV8316R M2 |
| R2 | 10k 1% | Resistor_SMD:R_0402_1005Metric | 02 3S->5V Buck |
| R20 | 22R 1% | Resistor_SMD:R_0603_1608Metric | 08.3 DRV8316R M3 |
| R21 | 10k 1% | Resistor_SMD:R_0402_1005Metric | 08.3 DRV8316R M3 |
| R22 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 08.3 DRV8316R M3 |
| R23 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 08.3 DRV8316R M3 |
| R24 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 08.3 DRV8316R M3 |
| R25 | 22R 1% | Resistor_SMD:R_0603_1608Metric | 08.4 DRV8316R M4 |
| R26 | 10k 1% | Resistor_SMD:R_0402_1005Metric | 08.4 DRV8316R M4 |
| R27 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 08.4 DRV8316R M4 |
| R28 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 08.4 DRV8316R M4 |
| R29 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 08.4 DRV8316R M4 |
| R3 | 100k 1% | Resistor_SMD:R_0402_1005Metric | 02 3S->5V Buck |
| R30 | 10k 1% | Resistor_SMD:R_0402_1005Metric | 09 公共偏置 / 地汇合 |
| R31 | 10k 1% | Resistor_SMD:R_0402_1005Metric | 09 公共偏置 / 地汇合 |
| R32 | 3.0k 1% | Resistor_SMD:R_0402_1005Metric | 09 公共偏置 / 地汇合 |
| R33 | 10k 1% | Resistor_SMD:R_0402_1005Metric | 09 公共偏置 / 地汇合 |
| R34 | 100R 1% | Resistor_SMD:R_0402_1005Metric | 09 公共偏置 / 地汇合 |
| R4 | 22k 1% | Resistor_SMD:R_0402_1005Metric | 02 3S->5V Buck |
| R5 | 5.1k 1% | Resistor_SMD:R_0402_1005Metric | 04 USB Type-C |
| R6 | 5.1k 1% | Resistor_SMD:R_0402_1005Metric | 04 USB Type-C |
| R7 | 10k 1% | Resistor_SMD:R_0402_1005Metric | 05 STM32H743 最小系统 |
| R8 | 10k 1% | Resistor_SMD:R_0402_1005Metric | 05 STM32H743 最小系统 |
| R9 | 1k 1% | Resistor_SMD:R_0402_1005Metric | 05 STM32H743 最小系统 |
| SW1 | BOOT0 | Button_Switch_SMD:SW_SPST_PTS645Sx43SMTR92 | 05 STM32H743 最小系统 |

## MCU 扇出提示

- LQFP-100 是 0.5 mm 脚距：**脚间不能穿线**（0.2 线 + 0.2 间距要 0.6 mm），
  每个脚只能沿径向外逃，到焊盘外 0.3 mm 处再转弯。
- 四条边的可用空间：上边（朝 USB 延长段）最宽；下边被 J8/U9 夹住，只能短距离；
  左右两边在 DRV 与 MCU 之间有 1.3 mm 环带，适合打孔换层。
- 建议：**每 4 个脚一组**先外逃，组内打孔下 B.Cu，再在 B.Cu 上横向排开。

## 必须留意的 5 个点

1. **电流采样 12 根**（`M*_SO[ABC]_RAW`）是模拟线，走 B.Cu，两侧用 AGND 包地，
   不要跨过 `M*_SW_BK` 或 L1；长度 ≤20 mm。
2. **QSPI 6 根**走 B.Cu，整组相邻，参考平面连续（In1 PGND 在下面一层，可以）。
3. **PWM 12 根**尽量走 F.Cu 且远离模拟区；到 DRV 前用最短路径进脚。
4. **DRV_EN / nFAULT** 是跨四颗 DRV 的长线，先走它们再走别的信号。
5. **电机相线**现在正对 OUT 排，直连即可；不要为了绕开焊盘把它拉长。
