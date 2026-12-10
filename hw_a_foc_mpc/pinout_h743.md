# STM32H743VIT6 (LQFP-100) 引脚分配 — 方案 A 无感 FOC AIO

依据：`docs/HW_A_SPEC.md`；引脚/复用功能取自 STM32H743VI LQFP100 引脚表（ST 数据手册 / CubeMX 6.18）。
生成日期：2026-12-10。**本表只选引脚，未做 KiCad ERC/DRC。**

## 1. 结论摘要

| 项 | 数量 | 说明 |
|---|---|---|
| 4×3-PWM | 12 | TIM1 (PA8/9/10)、TIM8 (PC6/7/8)、TIM3 (PA6/7/PB0)、TIM4 (PB6/7/8) |
| 相电流采样 | 12 | ADC1/2/3 各 4 通道注入，三路全采（SOA/SOB/SOC） |
| 母线电压 | 1 | ADC1 常规组 + DMA：PA5 |
| SPI1（IMU） | 4 | PB3/PB4/PB5 + PA15(CS) |
| SPI2（4×DRV） | 7 | PB13/PB14/PB15 + 4 个 CS |
| QUADSPI | 6 | PB2(CLK)、PB10(NCS)、PD11/PD12/PE2/PD13(IO0-3) |
| 串口 | 4 | USART2 = ELRS，USART3 = 调试 |
| 其他 | — | USB_FS、SWD、BOOT0、nFAULT、DRV_EN、IMU_INT、LED |

无引脚复用冲突（同一引脚未分配给两个外设）。

## 2. 与规格书的偏离（都是硬件约束造成的，请确认）

### 2.1 三路全采（已确认）

LQFP-100 上 **ADC3 只有 4 个模拟引脚**：`PC0`(INP10)、`PC1`(INP11)、`PC2_C`(INP0)、`PC3_C`(INP1)。
4 路 SOC 占满 ADC3 后，**VBUS 没有 ADC3 通道可用**，因此：

| 组 | 通道 | 引脚 |
|---|---|---|
| ADC1 注入 | M1..M4 的 SOA | PA0 / PA1 / PA2 / PA3 |
| ADC2 注入 | M1..M4 的 SOB | PC4 / PC5 / PB1 / PA4 |
| ADC3 注入 | M4 / M3 / M2 / M1 的 SOC | PC0 / PC3_C / PC2_C / PC1 |
| ADC1 常规 + DMA | ADC_VBUS | PA5 (ADC1_INP19) |

- 三路 ADC 都由 `TIM1_TRGO` 触发，各自注入序列 4 个转换；
- `PC2_C`/`PC3_C` 是带模拟开关的 C 焊盘，配置成模拟输入后 `PC2/PC3` 的数字功能不可用（本板不用）；
- 取消原 NTC 通道；电池温度如需监控，下一版再单独引出。

**代价（必须接受）**：ADC3 的四个脚全在板子左边，东北角/东南角两路的 SOC 约 22–25 mm，超出你批准的 ≤20 mm。
缓解：这两路走 L2 内层、上下用地铜包夹；或把右上驱动沿对角线内收 2–3 mm。

### 2.1.1 三路全采的固件约束

SVM 在某些扇区会把某一相钳在 100% 占空比，该相下桥在整个周期内都不导通，谷底采不到电流。
因此必须二选一：**插入最小脉宽**（min-pulse，每相至少 2 µs 低边导通），或把调制比上限压到 0.86 左右。
这只影响软件，不影响引脚表。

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

### 2.6 已确认的布局决策

1. **驱动器四角对称摆放**，模拟线放宽到 **≤20 mm**；东北/东南两路 SOC 约 22–25 mm，走 L2 内层 + 地铜包夹。
2. **35×35 面积评估**：MCU 14×14 = 196 mm²，4×DRV8316 (5×7) = 140 mm²，470 µF 固态 ≈ 64 mm²，
   XT30 + Type-C + Flash + 电源树 ≈ 200 mm²，再扣 4 个 4.5 mm 安装孔禁布区，剩余布线空间很紧，
   小型阻容全部放 L4。
3. **25.5 孔位与四角驱动**：孔心 (±12.75, ±12.75)、禁布半径 2.25 mm，驱动器沿对角线内收，避免压孔。
4. **3S + 5000–6000KV**（已确认）：1103 在该 KV 段少见，BOM 阶段按 1104/1105 4500–5500KV 或 1204 5000KV 选型；
   DRV8316 连续电流 3–5 A（散热决定），8 A 仅为峰值。
5. **AGND/PGND 全板单点汇合**（已确认）：不建议每颗驱动各自单点；在 XT30 回流区附近设唯一汇合点。

## 3. 定时器 / ADC 映射

| 电机 | PWM 定时器 | 引脚 (AF) | SOA | SOB | SOC | 备注 |
|---|---|---|---|---|---|---|
| M1 | TIM1 CH1/2/3 | PA8/PA9/PA10 (AF1) | PA0 (ADC1_INP16) | PC4 (ADC2_INP4) | PC1 (ADC3_INP11) | TIM1 = 主，TRGO 触发三路 ADC |
| M2 | TIM8 CH1/2/3 | PC6/PC7/PC8 (AF3) | PA1 (ADC1_INP17) | PC5 (ADC2_INP8) | PC2_C (ADC3_INP0) | 从 |
| M3 | TIM4 CH1/2/3 | PB6/PB7/PB8 (AF2) | PA2 (ADC1_INP14) | PB1 (ADC2_INP5) | PC3_C (ADC3_INP1) | 从 |
| M4 | TIM3 CH1/2/3 | PA6/PA7/PB0 (AF2) | PA3 (ADC1_INP15) | PA4 (ADC2_INP18) | PC0 (ADC3_INP10) | 从 |

- ADC1 注入序列：SOA_M1, SOA_M2, SOA_M3, SOA_M4
- ADC2 注入序列：SOB_M1, SOB_M2, SOB_M3, SOB_M4
- ADC3 注入序列：SOC_M1, SOC_M2, SOC_M3, SOC_M4
- ADC1 常规组（DMA 循环）：`ADC_VBUS` = PA5 (ADC1_INP19)
- 采样时刻：TIM1 计数谷底（中心对齐，三下桥同时导通）
- 转换时间：每路注入 4 × ~0.25 µs ≈ 1 µs，需落在谷底低边窗口内
- 占空比上限：≤ 92% 且必须做 min-pulse（见 2.1.1）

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
| 15 | PC0 | M4_SOC | ADC3_INP10 | 西北角，最近 |
| 16 | PC1 | M1_SOC | ADC3_INP11 | 东北角，约 25 mm，走 L2 |
| 17 | PC2_C | M2_SOC | ADC3_INP0 | 东南角，约 22 mm，走 L2 |
| 18 | PC3_C | M3_SOC | ADC3_INP1 | 西南角 |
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
| 29 | PA5 | ADC_VBUS | ADC1_INP19（常规组 + DMA） | 10k/3.0k 分压 |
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

统计：已分配 54 个 IO（另 BOOT0 1 个专用脚），预留 28 个，电源/地/复位/晶振 18 个。
