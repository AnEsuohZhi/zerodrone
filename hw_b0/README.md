# B0 — OpenFC-Lite-Mini + OpenESC-20x20 首飞原型

> 状态：B0-0（参考工程入库/许可/文档/ERC-DRC）进行中；B0-1（105mm 机架）待启动。
> 本目录是 **B0 专用**，不影响 A / B1 的自绘 H743 方案。

## 1. 边界

B0 只做：

- 105mm True-X 无源机架（2 层 2.0mm / 2oz）；
- OpenFC-Lite-Mini 20×20 Betaflight 飞控；
- OpenESC-20x20 20×20 四合一 AM32 电调；
- 2S 电池、ELRS 2.4G、5V 图传（可选）；
- 台架/首飞/振动/热/推力数据。

B0 **不做**：

- 自绘 H743 B1 板；
- A 的 FOC/MPC 板；
- 4 层机架、IMU U 型槽、25.5×25.5 孔；
- 机架上的 ELRS/VTX 接口。

## 2. 机架规格（已按评审修正）

| 项 | 规格 |
|---|---|
| 轴距 | 105mm True-X（电机中心半径 52.5mm） |
| 中心板 | 34×34mm，四角 45° 倒角 |
| 机臂 | 10mm 宽，根部 R6 |
| 叠构 | **2 层，2.0mm，外层 2oz** |
| 中心孔 | **仅 20×20mm，4× Ø3.2mm**；**不做 25.5×25.5 孔** |
| IMU | **不做 U 型槽/孤岛**（IMU 在 OpenFC 上） |
| NPTH | 20 个（16 电机孔 + 4 中心 20×20 孔） |
| 机臂铜皮 | U/V/W，2oz，10mm 宽，6A/轴 |
| 中心焊盘 | 4×3 电机相线焊盘，接 OpenESC 输出；避开 OpenESC 底部器件与 5mm 铜柱 |
| 电源 | **机架不放 XT30/TVS/电容**；XT30 尾线 + TVS + 470µF 直接焊 OpenESC 电源焊盘 |
| 固定 | 机架尾部留 2 个扎带孔，固定 XT30 尾线防拉扯 |
| 接口 | **机架不放 ELRS/VTX**；ELRS 接 OpenFC UART1，VTX 接 OpenFC UART0 |

> 取消 25.5 孔的原因：20×20 孔（±10,±10）与 25.5 孔（±12.75,±12.75）孔心距仅 3.89mm，
> 扣除 Ø3.2/Ø2.2 半径后板壁只剩 1.19mm；且 M2 胶圈外翻边 Ø5–6mm 会盖住 25.5 孔。
> B0 是便宜的 2 层板，只保留 20×20 单组孔。

## 3. 质量预算（修正）

| 项 | 估计 |
|---|---|
| 2 层 2.0mm 裸板 | ~11g |
| OpenFC + OpenESC + 铜柱/排线 | ~14–16g |
| 4× 1102/1103 电机 + 2 寸桨 | ~17g |
| 2S 350–450mAh 电池 | ~26–28g |
| 接收机/线材/电容/扎带 | ~7g |
| **无图传全重** | **~75–80g** |
| 加模拟图传 | ~85g |
| 红线 | **95g** |

B0 不再声称 65g；65g 是 A/B1 的设计目标。B0 打样后以实测称重为准，并把实测值回灌 `sim/`。

## 4. 电气连接

```text
2S LiPo ── XT30 尾线 ── TVS(SMBJ15CA) + 470µF ── OpenESC +BATT/GND
                                                   │
                                         8-pin JST SH（+BATT/GND/CURR/M1-M4）
                                                   │
                                               OpenFC
                                                   │
                                    ELRS UART1 / VTX UART0 / USB-C
```

- **XT30/TVS/电容在 OpenESC 电源焊盘上**，不要绕过 OpenESC 的电流计；尾线用机架尾部扎带孔做应力释放。
- OpenESC 电机输出 → 机架中心 4×3 焊盘 → 机臂 U/V/W → 电机焊盘；也可以用 20AWG 硅胶线直接连电机，机架只做结构。
- OpenFC 的 8-pin 接 OpenESC；ELRS 接 UART1；VTX 接 UART0。
- 2S 下 OpenFC 的 10V VTX 轨跟随电池电压，**VTX 用 5V**。
- 电流计：OpenESC 20mV/A → Betaflight `CURRENT_METER_SCALE = 50`，首飞前用电流表校准。

## 5. 固件

- OpenFC：`firmware/OpenFC-Lite-Mini-rev3.3_betaflight_2026.6.3-...uf2`，Betaflight 2026.6.3，
  target `OPENFC_LITE_MINI`；配置见 [`openfc/FIRMWARE.md`](openfc/FIRMWARE.md)。
- OpenESC：AM32 target `OPENESC_20_F421`；ST-LINK + pogo 夹具刷 4 颗 AT32F421；
  配置见 [`openesc/FIRMWARE.md`](openesc/FIRMWARE.md)。
- 用稳定 2026.6.3，不用 2026.12 alpha。

## 6. 来源与许可

- OpenFC-Lite-Mini：<https://github.com/OpenDrone-hw/OpenFC-Lite-Mini>，commit `1d52490`，CERN-OHL-S-2.0。
- OpenESC-20x20：<https://github.com/OpenDrone-hw/OpenESC-20x20>，commit `2fa6e93`，CERN-OHL-S-2.0。
- KiCad-Library：submodule commit `a0173b7`，CERN-OHL-S-2.0；本目录只复制 `symbol/` + `footprint/`（3D 模型/数据手册体积大，未复制）。
- 详见 [`SOURCE.md`](SOURCE.md)。修改后的硬件如对外发布，按 CERN-OHL-S-2.0 共享；固件保持 Betaflight/AM32 上游许可。

## 7. B0-0 验收

- [x] 参考工程复制到 `hw_b0/openfc` / `hw_b0/openesc`
- [x] 保留 LICENSE / README / AGENTS / CHANGELIST
- [x] KiCad-Library 的 symbol/footprint 本地化（ERC/DRC 需要）
- [x] `bom/bom_b0.csv` 按“买组装板”建好
- [x] `kicad-cli sch erc` / `pcb drc` 结果记录（见 `hw_b0/ERC-DRC.md`）
- [x] Gerber/BOM 导出到 `hw_b0/*/build/`（gitignore）

## 8. 下一步（B0-1）

1. `gen_outline_105mm.py` 加 `b0`：2 层、20×20 Ø3.2、无 25.5、无 IMU 槽、20 NPTH。
2. 生成 `hw_b0/frame_105mm/board_105mm_b0.kicad_pcb`，画机臂 U/V/W/中心焊盘。
3. KiCad 10 DRC + STEP + Fusion 360 干涉检查。
