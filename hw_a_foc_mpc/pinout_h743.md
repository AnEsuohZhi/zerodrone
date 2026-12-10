# STM32H743VIT6 (LQFP-100) 引脚分配 — 方案 A 无感 FOC AIO

依据：`docs/HW_A_SPEC.md`；引脚/复用功能取自 STM32H743VI LQFP100 引脚表（ST 数据手册 / CubeMX 6.18）。
生成日期：2026-12-10。**本表只选引脚，未做 KiCad ERC/DRC。**

## 1. 结论摘要

| 项 | 数量 | 说明 |
|---|---|---|
| 4×3-PWM | 12 | TIM1 (PA8/9/10)、TIM8 (PC6/7/8)、TIM3 (PA6/7/PB0)、TIM4 (PB6/7/8) |
| 相电流采样 | 8 | ADC1 注入 4 通道（SOA×4）+ ADC2 注入 4 通道（SOB×4）；SOC 由软件重构 |
| 母线/温度 | 2 | ADC3 常规组：PC0 = ADC_VBUS，PC1 = ADC_NTC |
| SPI1（IMU） | 4 | PB3/PB4/PB5 + PA15(CS) |
| SPI2（4×DRV） | 7 | PB13/PB14/PB15 + 4 个 CS |
| QUADSPI | 6 | PB2(CLK)、PB10(NCS)、PD11/PD12/PE2/PD13(IO0-3) |
| 串口 | 4 | USART2 = ELRS，USART3 = 调试 |
| 其他 | — | USB_FS、SWD、BOOT0、nFAULT、DRV_EN、IMU_INT、LED |

无引脚复用冲突（同一引脚未分配给两个外设）。

## 2. 与规格书的偏离（都是硬件约束造成的，请确认）

### 2.1 ADC3 装不下 4 路 SOC + VBUS

LQFP-100 上 **ADC3 只有 4 个模拟引脚**：`PC0`(INP10)、`PC1`(INP11)、`PC2_C`(INP0)、`PC3_C`(INP1)。
规格书要求 ADC3 注入组 4 路 SOC **外加** 常规组 VBUS = 5 个通道，物理上不可能。

**本表采用：2 相采样 + 第三相重构**（`iC = -(iA + iB)`，在计数谷底三下桥同时导通时严格成立）。

- 省 4 个引脚、省 1/3 转换时间；
- 4 路 SOA 落在 PA0–PA3，4 路 SOB 落在 PA4/PC4/PC5/PB1，全部沿板子左/下边，靠近驱动器；
- ADC3 只留 `ADC_VBUS` + `ADC_NTC`。

若必须三路全采：只能把 4 路 SOC 全塞进 `PC0/PC1/PC2_C/PC3_C`（板子左下角），四轴的模拟线都要横穿板子，与「<12mm」直接冲突，不推荐。

### 2.2 母线分压 3.3k 在 3S 满电时过压

`12.6 V × 3.3k / 13.3k = 3.126 V`，距 3.3 V 轨只剩 174 mV，1% 电阻 + 负载误差就会顶到轨。
**改为 `10k / 3.0k`**：满电 `12.6 × 3.0 / 13.0 = 2.908 V`，2S 时 `1.94 V`，两种电池都安全。
`ADC_VBUS` 前串 100 Ω、对 AGND 100 nF（fc ≈ 1.3 kHz）。

### 2.3 串口编号

`PA9/PA10`（USART1）被 TIM1_CH2/CH3 占用，因此：

- ELRS → **USART2**（PD5/PD6）
- 调试/波形 → **USART3**（PD8/PD9）

功能等价，只是外设编号变了。

### 2.4 定时器同步

`TIM1` 作主定时器。`TIM8/TIM3/TIM4` 的从模式触发源（ITR0..3 对应哪个主定时器）**必须按 RM0433 的 TIMx 内部触发表逐条核对**，
本表不臆造映射。若某个从定时器无法用 TIM1_TRGO 做 ITR，则改为主从复位 + 相位差固定，ADC 仍由各自 TRGO 触发。

### 2.5 DRV8316 使能极性

- `INLA/B/C` 并接 `DRV_EN`（高 = 三相使能，低 = Hi-Z）；
- `DRVOFF` 直接接 GND（常使能），`nSLEEP` 10k 上拉到 `3V3_DIG` + 100 nF；
- 4 颗 `nFAULT` 线与后接 `PD0`（10k 上拉到 `3V3_DIG`）。线与后**无法区分是哪颗**，需 SPI 读状态寄存器定位。

### 2.6 尚未闭合的物理问题（需要你拍板）

1. **ADC 引脚全在左/下两边**：LQFP-100 的 ADC 通道只有 PA0–PA7、PB0/PB1、PC0–PC5。四角对称放驱动器时，右上/右下的模拟线必然 >12mm。建议驱动器改为「沿下边一字排开」或把板子放大到 40×40。
2. **35×35 面积**：MCU 14×14 = 196 mm²，4×DRV8316 (5×7) = 140 mm²，470 µF 固态 ≈ 64 mm²，XT30 + Type-C + Flash + 电源树 ≈ 200 mm²，再扣 4 个 4.5 mm 安装孔禁布区，剩余布线空间非常紧。
3. **25.5 孔位与「四角放驱动」直接冲突**：孔心在 (±12.75, ±12.75)，外圈 4.5 mm 禁布区正好压在角上的驱动器位置。
4. **3S + 1103 8000KV 不匹配**：3S 满电 12.6 V 下空载转速 ≈ 100k rpm，桨载下电流会明显超过 6 A/轴；DRV8316 连续电流约 3–5 A（取决于散热），8 A 只是峰值。建议 3S 配 5000–6000KV，或回到 2S + 8000KV。
5. **AGND/PGND**：4 颗驱动各自「散热焊盘单点汇合」会形成 4 个连接点，产生地环路；应为全板唯一单点（建议 XT30 回流处或 L2 主地过孔区）。

## 3. 定时器 / ADC 映射

| 电机 | PWM 定时器 | 引脚 (AF) | SOA | SOB | 备注 |
|---|---|---|---|---|---|
| M1 | TIM1 CH1/2/3 | PA8/PA9/PA10 (AF1) | PA0 (ADC1_INP16) | PC4 (ADC2_INP4) | TIM1 = 主，TRGO 触发三路 ADC |
| M2 | TIM8 CH1/2/3 | PC6/PC7/PC8 (AF3) | PA1 (ADC1_INP17) | PC5 (ADC2_INP8) | 从 |
| M3 | TIM4 CH1/2/3 | PB6/PB7/PB8 (AF2) | PA2 (ADC1_INP14) | PB1 (ADC2_INP5) | 从 |
| M4 | TIM3 CH1/2/3 | PA6/PA7/PB0 (AF2) | PA3 (ADC1_INP15) | PA4 (ADC2_INP18) | 从 |

- ADC1 注入序列：SOA_M1, SOA_M2, SOA_M3, SOA_M4
- ADC2 注入序列：SOB_M1, SOB_M2, SOB_M3, SOB_M4
- ADC3 常规序列（DMA 循环）：ADC_VBUS(PC0), ADC_NTC(PC1)
- 采样时刻：TIM1 计数谷底（中心对齐，三下桥同时导通）
- 占空比上限：建议 ≤ 92%，保证谷底低边窗口 ≥ 2 µs（20 kHz）

## 4. 完整 100 脚分配

| Pin | 端口 | 网络 | 功能 | 备注 |
|---:|---|---|---|---|
| 1 | PE2 | QSPI_IO2 | QUADSPI_BK1_IO2 (AF9) | |
| 2 | PE3 | — | 预留 | |
| 3 | PE4 | DRV_CS1 | GPIO 输出 | M1 片选 |
| 4 | PE5 | — | 预留 | |
| 5 | PE6 | — | 预留 | |
| 6 | VBAT | 3V3_DIG | 备份域供电 | 与 VDD 同电位 |
| 7 | PC13 | — | 预留 | 驱动能力弱，避免大电流 |
| 8 | PC14 | — | 预留 | 不用 LSE |
| 9 | PC15 | — | 预留 | |
| 10 | VSS | GND | 地 | |
| 11 | VDD | 3V3_DIG | 数字电源 | 100 nF/脚 |
| 12 | PH0 | HSE_IN | 25 MHz 晶振 | 负载电容按晶体 CL 定 |
| 13 | PH1 | HSE_OUT | 25 MHz 晶振 | |
| 14 | NRST | NRST | 复位 | 10k 上拉 + 100 nF |
| 15 | PC0 | ADC_VBUS | ADC3_INP10 | 10k/3.0k 分压 |
| 16 | PC1 | ADC_NTC | ADC3_INP11 | 电池/NTC |
| 17 | PC2_C | AGND | 未用模拟输入 | 接地 |
| 18 | PC3_C | AGND | 未用模拟输入 | 接地 |
| 19 | VSSA | AGND | 模拟地 | |
| 20 | VREF+ | 3V3_ANA | ADC 基准 | 100 nF + 1 µF |
| 21 | VDDA | 3V3_ANA | 模拟电源 | 100 nF + 1 µF |
| 22 | PA0 | M1_SOA | ADC1_INP16 | |
| 23 | PA1 | M2_SOA | ADC1_INP17 | |
| 24 | PA2 | M3_SOA | ADC1_INP14 | |
| 25 | PA3 | M4_SOA | ADC1_INP15 | |
| 26 | VSS | GND | 地 | |
| 27 | VDD | 3V3_DIG | 数字电源 | |
| 28 | PA4 | M4_SOB | ADC2_INP18 | |
| 29 | PA5 | — | 预留 | ADC1_INP19 备用 |
| 30 | PA6 | M4_PWM_A | TIM3_CH1 (AF2) | |
| 31 | PA7 | M4_PWM_B | TIM3_CH2 (AF2) | |
| 32 | PC4 | M1_SOB | ADC2_INP4 | |
| 33 | PC5 | M2_SOB | ADC2_INP8 | |
| 34 | PB0 | M4_PWM_C | TIM3_CH3 (AF2) | |
| 35 | PB1 | M3_SOB | ADC2_INP5 | |
| 36 | PB2 | QSPI_CLK | QUADSPI_CLK (AF9) | |
| 37 | PE7 | DRV_CS2 | GPIO 输出 | M2 片选 |
| 38 | PE8 | DRV_CS3 | GPIO 输出 | M3 片选 |
| 39 | PE9 | DRV_CS4 | GPIO 输出 | M4 片选 |
| 40 | PE10 | — | 预留 | |
| 41 | PE11 | — | 预留 | |
| 42 | PE12 | — | 预留 | |
| 43 | PE13 | — | 预留 | |
| 44 | PE14 | — | 预留 | |
| 45 | PE15 | STATUS_LED | GPIO 输出 | 1k 限流 |
| 46 | PB10 | QSPI_NCS | QUADSPI_BK1_NCS (AF9) | |
| 47 | PB11 | — | 预留 | |
| 48 | VCAP | VCAP | 内核稳压 | 2.2 µF 到 GND |
| 49 | VSS | GND | 地 | |
| 50 | VDD | 3V3_DIG | 数字电源 | |
| 51 | PB12 | — | 预留 | |
| 52 | PB13 | SPI2_SCK | SPI2 (AF5) | |
| 53 | PB14 | SPI2_MISO | SPI2 (AF5) | |
| 54 | PB15 | SPI2_MOSI | SPI2 (AF5) | |
| 55 | PD8 | UART3_TX | USART3_TX (AF7) | 调试/波形 |
| 56 | PD9 | UART3_RX | USART3_RX (AF7) | 调试/波形 |
| 57 | PD10 | — | 预留 | |
| 58 | PD11 | QSPI_IO0 | QUADSPI_BK1_IO0 (AF9) | |
| 59 | PD12 | QSPI_IO1 | QUADSPI_BK1_IO1 (AF9) | |
| 60 | PD13 | QSPI_IO3 | QUADSPI_BK1_IO3 (AF9) | |
| 61 | PD14 | — | 预留 | |
| 62 | PD15 | — | 预留 | |
| 63 | PC6 | M2_PWM_A | TIM8_CH1 (AF3) | |
| 64 | PC7 | M2_PWM_B | TIM8_CH2 (AF3) | |
| 65 | PC8 | M2_PWM_C | TIM8_CH3 (AF3) | |
| 66 | PC9 | — | 预留 | |
| 67 | PA8 | M1_PWM_A | TIM1_CH1 (AF1) | |
| 68 | PA9 | M1_PWM_B | TIM1_CH2 (AF1) | |
| 69 | PA10 | M1_PWM_C | TIM1_CH3 (AF1) | |
| 70 | PA11 | USB_DM | USB_OTG_FS_DM (AF10) | |
| 71 | PA12 | USB_DP | USB_OTG_FS_DP (AF10) | |
| 72 | PA13 | SWDIO | DEBUG_JTMS-SWDIO (AF0) | |
| 73 | VCAP | VCAP | 内核稳压 | 2.2 µF 到 GND |
| 74 | VSS | GND | 地 | |
| 75 | VDD | 3V3_DIG | 数字电源 | |
| 76 | PA14 | SWCLK | DEBUG_JTCK-SWCLK (AF0) | |
| 77 | PA15 | IMU_CS | SPI1_NSS (AF5) | |
| 78 | PC10 | — | 预留 | |
| 79 | PC11 | — | 预留 | |
| 80 | PC12 | — | 预留 | |
| 81 | PD0 | nFAULT | EXTI0 | 4 颗线与，10k 上拉 |
| 82 | PD1 | DRV_EN | GPIO 输出 | 4 颗 INLx 并联 |
| 83 | PD2 | IMU_INT | EXTI2 | ICM-42688-P INT1 |
| 84 | PD3 | — | 预留 | |
| 85 | PD4 | — | 预留 | |
| 86 | PD5 | UART2_TX | USART2_TX (AF7) | ELRS |
| 87 | PD6 | UART2_RX | USART2_RX (AF7) | ELRS |
| 88 | PD7 | — | 预留 | |
| 89 | PB3 | SPI1_SCK | SPI1 (AF5) | 需关闭 JTAG |
| 90 | PB4 | SPI1_MISO | SPI1 (AF5) | 需关闭 JTAG |
| 91 | PB5 | SPI1_MOSI | SPI1 (AF5) | |
| 92 | PB6 | M3_PWM_A | TIM4_CH1 (AF2) | |
| 93 | PB7 | M3_PWM_B | TIM4_CH2 (AF2) | |
| 94 | BOOT0 | BOOT0 | 启动选择 | 按键 + 10k 下拉 |
| 95 | PB8 | M3_PWM_C | TIM4_CH3 (AF2) | |
| 96 | PB9 | — | 预留 | |
| 97 | PE0 | — | 预留 | |
| 98 | PE1 | — | 预留 | |
| 99 | VSS | GND | 地 | |
| 100 | VDD | 3V3_DIG | 数字电源 | |

统计：已分配 53 个 IO，预留 29 个，电源/地/复位/晶振 18 个。
