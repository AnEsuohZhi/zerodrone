# OpenESC-20x20 B0 固件/配置

## 1. 固件

- 固件：**AM32**，target `OPENESC_20_F421`。
- target 定义在 `refs/AM32/Inc/targets.h`（`OPENESC_20_F421`）；本目录不复制整个 AM32 仓库。
- 刷写：先 ST-LINK 刷 AM32 bootloader，再刷 firmware；4 颗 AT32F421 逐个刷。
  `hardware/flash_openesc20.sh` 是上游的 pogo 夹具脚本，使用前设置 `AM32_UNLOCKER_DIR` / `AM32_DIR`。
- 如果买 opendrone.be 的组装板，通常已预刷 AM32；仍要用 AM32 Configurator 核对 target/版本。

## 2. AM32 配置

| 项 | 值/说明 |
|---|---|
| 协议 | DShot600 |
| 双向 DShot | 开（遥测/ RPM） |
| 电机方向 | 逐通道确认；必要时反转 |
| 电流限制 | 按 2S/2 寸电机设置；首飞保守 |
| 温度保护 | 开；台架确认阈值 |
| 低压保护 | 按 2S 设置 |
| PWM 频率 | 按 AM32 默认/台架测试选；先不追高 |

## 3. 台架顺序

1. 拆桨，限流电源，烟雾保护器；
2. 逐个通道确认电机转向/怠速/线性度；
3. 看 gate 波形（2S 下余量比 3S 小）和 OpenESC 温度；
4. 电流计与 OpenFC 读数对齐；
5. 确认双向 DShot 遥测有 RPM；
6. 装桨前再做一次 failsafe/油门超时。

## 4. 注意

- OpenESC 标称 2–6S；2S 下 gate drive 余量较小，首飞前务必看波形/温度。
- 电流计在 OpenESC 上（165A 分流 + INA186），不要绕过它直接从 XT30 给电机供电。
- XT30 尾线 + TVS + 470µF 直接焊在 OpenESC 电源焊盘，机架尾部扎带做应力释放。
