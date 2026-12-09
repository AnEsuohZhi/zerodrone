# OpenFC-Lite-Mini B0 固件/配置

## 1. 刷写

- 固件镜像：`firmware/OpenFC-Lite-Mini-rev3.3_betaflight_2026.6.3-d6939ca_cfg-3b9d568_OPENFC_LITE_MINI.uf2`
  （以 `firmware/` 目录实际文件名为准）。
- 方法：按住 BOOT，插 USB-C，电脑出现 `RP2350` U 盘；把 `.uf2` 拷进去，板子自动重启。
- 用 **2026.6.3 稳定镜像**，不要用 `archive/` 里的 2026.12 alpha。
- 首次刷完先 `diff all` 备份，再改配置。

## 2. Betaflight 关键配置

> OpenFC 的 target 已经带了板级默认值；下面是 B0 必须核对的项。

| 项 | 值/说明 |
|---|---|
| 接收机 | ELRS CRSF，UART1 |
| 电机协议 | DShot600 |
| 双向 DShot | 开（ESC 遥测走双向 DShot，不依赖 8-pin pin 4） |
| 电流计 | OpenESC 20mV/A → 50 A/V；`current_meter = ADC`，用电流表校准 |
| 电压 | 2S：3.2V 最低 / 3.4V 警告 / 4.2V 最高每 cell |
| 黑匣子 | microSD，SPI 模式；确认能记录 |
| OSD | 模拟/数字按图传选；VTX 在 UART0 |
| 失控保护 | Betaflight failsafe + ELRS failsafe；油门超时 |
| PID/滤波 | 2 寸/2S 基线；4k/4k；动态陷波；双向 DShot RPM 滤波 |
| 气压计 | OpenFC 没有；B0 不做定高 |

## 3. 注意

- 2S 下 10V VTX 轨跟随电池电压；**VTX 用 5V**，不要用 9V/10V 图传。
- 只有 3 个 UART：ELRS + VTX + ESC 遥测；B0 不接 GPS。
- IMU 是 BMI270；和 A 的 ICM42688P 不是同一颗，振动数据只能做趋势参考。
- 刷完先台架：拆桨、限流电源、检查 5V/10V、IMU 方向、ELRS、failsafe、黑匣子。
