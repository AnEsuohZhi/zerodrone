# B 项目硬件报告 — B0 模块化首飞原型 / B1 整板计划

**版本**：2026-12-10  
**范围**：105mm True-X、2 寸 51mm 桨、2S、B 方案（无感 ESC + PID）  
**状态标记**：✅ 已验证/已生成 · 📐 估算 · ⚠️ 未定 · 🧪 未测

> 本报告只覆盖 **B 项目**。A（FOC + MPC）只在涉及共享机架/A-B 对照时提及。  
> B0 是“先飞、拿机架/振动/热数据”的模块化原型；B1 才是最终与 A 对照的整块 H743 板。

---

## 0. 摘要

B0 目前是 **3 块 PCB + 1 根 8-pin 排线 + 4 组短相线** 的模块化 2S 首飞原型：

- **105mm 机架 PCB**：2 层 2.0mm/2oz，纯无源；20×20 孔、22 NPTH、6mm 尾部 tab、机臂 U/V/W 铜皮。
- **OpenFC-Lite-Mini 20×20**：RP2354A + BMI270 + microSD + USB-C + OSD + 5V/10V 电源。
- **OpenESC-20x20**：4×AT32F421 + AM32 + 24 颗 MOSFET + 165A 电流采样。

已完成：选型、参考工程导入、ERC/DRC、机架生成、3D 堆叠检查、Gerber/BOM/STEP 导出。  
未完成：打样、称重、推力/电流/热/振动测试、首飞；B1 尚未画原理图/PCB。

---

## 1. B 项目的两条硬件线

![B0 vs B1](images/b0_vs_b1.png)

| | **B0：现在这套** | **B1：计划中的整块板** |
|---|---|---|
| 形态 | 3 块 PCB 叠装：105mm 机架 + OpenFC + OpenESC | 1 块 105mm 4 层 PCB，H743/IMU/电源都在机架上 |
| MCU | RP2354A（OpenFC） | STM32H743VIT6 |
| 电调 | OpenESC 20×20，4×AT32F421 + AM32 | 25.5×25.5 AIO ESC（型号未定） |
| 飞控固件 | Betaflight 2026.6.3 | Betaflight 或自写 PID |
| 用途 | 先飞、机架/振动/热/电流数据 | 最终 A/B 对照 |
| 状态 | 板卡/机架已选型，未打样 | 只有板框/BOM 核心，未画原理图 |

> **B0 不是最终 B**；它用现成开源模块先把机架和飞行数据跑通。B1 才是和 A 做最终对照的 B。

---

## 2. B0 系统架构

![B0 系统框图](images/b0_block.png)

### 2.1 三块 PCB

1. **105mm 机架 PCB**：2 层 2.0mm/2oz，纯无源，负责结构、机臂相线、焊盘、20×20 安装孔、尾部扎带 tab。
2. **OpenFC-Lite-Mini**：20×20 飞控，RP2354A + BMI270 + microSD + USB-C + OSD + 5V/10V 电源。
3. **OpenESC-20x20**：20×20 四合一电调，4×AT32F421 + AM32 + 24 颗 MOSFET + 165A 电流采样。

### 2.2 连线

| 连接 | 线/连接器 | 说明 |
|---|---|---|
| 电池 → OpenESC | XT30 尾线 + `SMBJ15CA` + 470µF | 直接焊 OpenESC 电源焊盘；不绕机架 |
| OpenFC ↔ OpenESC | **1× 8-pin JST SH** | +BATT/GND/电流/4×DShot；双向 DShot 遥测 |
| OpenESC → 机架 | 4 组短 20AWG 相线 | 每组 3 根，焊到机架中心 4×3 焊盘 |
| 机架 → 电机 | 机臂 U/V/W 2oz 铜皮 | 长距离走 PCB，不是飞线 |
| ELRS RX → OpenFC | 3 根（5V/GND/CRSF） | UART1 |
| VTX → OpenFC | 5V/GND/视频/UART | 6-pin JST SH；2S 用 5V |
| USB-C | 直接插 OpenFC | 配置/刷机 |
| OpenESC 刷机 | ST-LINK pogo/SWD | 4 颗 AT32，独立 |
| 机架尾部 | 6mm tab + 2 扎带孔 | XT30 尾线应力释放 |

**明确：B0 有连线，但不是一堆散线。** 最长的 12 根电机相线被机架 PCB 铜皮替代；剩下的是 1 根 8-pin 排线、4 组短相线、RX/VTX 线。

---

## 3. B0-1：105mm 机架 PCB

![B0 机架顶视](images/b0_frame_top.png)

| 项 | 参数 | 状态 |
|---|---|---|
| 轴距 | 105mm True-X，电机中心半径 52.5mm | ✅ 已生成 |
| 中心板 | 34×34mm，四角 45° 倒角 | ✅ |
| 机臂 | 10mm 宽，根部 R6 | ✅ |
| 叠构 | **2 层，2.0mm，外层 2oz**，ENIG | ✅ |
| 中心孔 | **仅 20×20mm，4× Ø3.2mm** | ✅ |
| 25.5 孔 | **没有**（避免与 20×20 孔壁厚 1.19mm） | ✅ |
| IMU 槽 | **没有**（IMU 在 OpenFC 上） | ✅ |
| NPTH | **22 个**：16 电机 + 4 中心 + 2 尾部 tab | ✅ |
| 尾部 | 6mm tab，2× Ø3.2mm 扎带孔 at (±4,−20) | ✅ |
| 机臂铜皮 | 每臂 3×1.5mm U/V/W，2oz，6A/轴 | ✅ |
| 相线焊盘 | 每臂 2 组 3 焊盘：中心侧 r=25mm、电机侧 r=44mm；±3.2mm；1.6/1.8mm 方盘 | ✅ |
| 电源/接口 | 机架不放 XT30/TVS/电容/ELRS/VTX | ✅ |
| 质量 | 裸板估算 **~11g** | 📐 估算，未称重 |
| DRC | **0 errors / 30 warnings / 0 unconnected** | ✅ |
| 30 warnings | 22× MountingHole 库副本差异 + 8× B0 自定义 footprint 库缺失 | ✅ 不影响制造 |
| 文件 | `hw_b0/frame_105mm/board_105mm_b0.kicad_pcb` | ✅ |
| 制造文件 | STEP/Gerber/钻孔在 `build/`（gitignore） | ✅ |

### 3.1 机架设计要点

- **只打 20×20 孔**：20×20（±10,±10）与 25.5（±12.75,±12.75）孔心距仅 3.89mm，扣除 Ø3.2/Ø2.2 半径后板壁只剩 1.19mm；且 M2 胶圈外翻边 Ø5–6mm 会盖住 25.5 孔。B0 是便宜的 2 层板，只保留 20×20 单组孔。
- **去掉 IMU U 型槽/孤岛**：B0 用 OpenFC 自带 BMI270，机架开槽没有隔离对象，只剩削弱中心板。
- **尾部 6mm tab**：初版扎带孔在 OpenESC 投影内，扎带会被 ESC 挡住；改为 tab + 孔 at (±4,−20)，在 ESC 投影外。
- **相线布局**：中心侧 r=25mm（OpenESC 36×36 板角约 r=22.7mm 之外）；电机侧 r=44mm（电机 M2 孔 r=48/57mm 之前）；焊盘/走线都在 10mm 机臂内。
- **没有原理图**：相线焊盘/走线由 `gen_outline_105mm.py --scheme b0` 直出；不要在 KiCad 里跑 “Update PCB from Schematic”，否则会删掉焊盘/走线。

### 3.2 3D 堆叠检查

![B0 堆叠侧视](images/b0_stack_side.png)

| 检查 | 结果 |
|---|---|
| 尾部扎带孔 | 初版在 OpenESC 投影内；改 6mm tab + (±4,−20) 后，**0 个 ESC 实体与孔重叠** |
| ESC→FC 5.0mm | **−0.105mm 干涉** |
| ESC→FC 5.3mm | +0.195mm |
| ESC→FC 6.0mm | +0.895mm |
| **ESC→FC 6.6mm** | **+1.495mm** |
| frame→ESC 5mm | +1.92mm |
| frame→ESC 6.6mm | +3.52mm |
| 5mm 外径铜柱 | 与 ESC 底部器件/铜皮有 0.2–0.35mm³ 小重叠 |
| 相线焊盘 r=25 | 在 ESC 板角外，z 方向不重叠 |

**结论**：用 **6.6mm M2 硅胶 grommet ×8**（frame→ESC 4 + ESC→FC 4），OD ≤4.5mm；不要用 5mm 外径铜柱。完整报告见 `hw_b0/frame_105mm/3D-CHECK.md`。

---

## 4. B0-2：OpenFC-Lite-Mini 飞控

![OpenFC 正面](images/openfc_front.png)

![OpenFC 背面](images/openfc_back.png)

| 项 | 参数 |
|---|---|
| MCU | **RP2354A**，双核 Cortex-M33，2MB in-package flash，12MHz 晶振 |
| IMU | **BMI270**，SPI1，独立 1.8V 模拟 LDO；LGA-14 兼容 ICM-4xxxx/ST LSM6D 封装，但固件 target 是 BMI270 |
| 黑匣子 | **microSD**，SPI0；无板载 flash |
| OSD | 模拟 PIO framebuffer OSD + 数字 OSD；无专用 OSD 芯片 |
| 气压计 | **没有** |
| 磁罗盘 | **没有** |
| UART | **3 个**：UART0（VTX）、UART1（ELRS/CRSF）、PIO UART（ESC 遥测） |
| USB | USB-C，UF2/BOOTSEL 刷机；配置用 Betaflight |
| 电源 | 5V 3A BEC + 10V 可开关 VTX 轨；3.3V/1.8V LDO |
| 2S 注意 | 2S 下 10V 轨跟随电池电压；**VTX 用 5V** |
| 电流采样 | ESC 电流进 ADC2；OpenESC 20mV/A → Betaflight 50 A/V；需校准 |
| 电压采样 | 100k/10k 分压 + 100nF |
| 尺寸/安装 | **26.9×26.9mm，20×20mm，3.0mm 孔** |
| PCB | 6 层，1.6mm |
| 重量 | **约 4–5g**（估算，未称） |
| 固件 | Betaflight 2026.6.3，target `OPENFC_LITE_MINI` |
| 许可 | CERN-OHL-S-2.0 |

### 4.1 接口/引脚

| 接口 | 引脚 |
|---|---|
| ESC 8-pin JST SH | 1 +BATT，2 GND，3 电流，4 ESC 遥测（可不用），5–8 M1–M4 DShot |
| VTX 6-pin JST SH | 1 +10V，2 GND，3 UART0 TX，4 UART0 RX，5 GND，6 UART1 RX |
| USB-C | 配置/刷机 |
| 焊盘 | 5V、3.3V、4.5V、LED、蜂鸣器、I2C、UART、BOOT 等 |

### 4.2 限制

- 没有气压计 → B0 不能定高；要定高需外接 I2C 气压计。
- 只有 3 个 UART → ELRS + VTX + ESC 遥测占满，没有 GPS 余量。
- 没有 SWD 调试口（参考工程以 USB/BOOTSEL 为主）；刷机不依赖 SWD。
- BMI270 与 A 的 **ICM-42688-P 不是同款**，振动数据只能做趋势参考，不能直接对齐。
- 没有反接保护/输入 TVS（TVS 放在机架线束上）。
- 没有逐电机电流/温度；只有板级电流。
- 实际重量、5V/10V 负载能力、USB/黑匣子实测都未做。

---

## 5. B0-3：OpenESC-20x20 四合一电调

![OpenESC 正面](images/openesc_front.png)

![OpenESC 背面](images/openesc_back.png)

| 项 | 参数 |
|---|---|
| 拓扑 | 4 个独立通道；每通道 1×AT32F421G8U7 + 1×NSG2065Q + 6×DOY180N03T |
| MOSFET | 24× DOY180N03T，30V，PowerDI3333-8 |
| 连续电流 | **40A/通道**（2S 下严重过剩；实际 6A/轴） |
| 输入 | **2–6S**（2S 是标称支持，但 gate drive 余量比 3S 小） |
| 协议 | AM32，DShot150/300/600/1200，双向 DShot，扩展遥测 |
| 电流采样 | 板级 0.2mΩ 2512 + INA186A3（100V/V）→ **20mV/A，165A 满量程** |
| BEC | **无**；5V/10V 由 OpenFC 提供 |
| 连接器 | JST SH 8-pin：1 +BATT，2 GND，3 CURR，4 未接，5–8 M1–M4 |
| 尺寸/安装 | **31.2×33.0mm，20×20mm，3.0mm 孔** |
| PCB | 6 层，1.6mm，2oz 外层 / 1oz 内层 |
| 重量 | **7.5g（官方估算）** |
| 固件 | AM32，target `OPENESC_20_F421` |
| 刷机 | ST-LINK + pogo 夹具，4 颗 AT32 逐个刷 bootloader/firmware |
| 许可 | CERN-OHL-S-2.0 |

### 5.1 限制

- 2S 下 gate driver VCC 低于 3S；需要示波器看 gate 波形/温度，不能只看“标称 2–6S”。
- 只有板级总电流，没有每通道电流/温度；不能做逐相 FOC 保护。
- 没有 BEC；没有反接保护；Rev3 去掉了输入 TVS（机架线束补 SMBJ15CA）。
- 40A/通道是器件的，不是 2S 电池能供的；实际受电池/电机限制。
- 24 颗 MOSFET + 4 颗 QFN MCU，**不适合手工焊**；优先买组装板。
- 实际重量/热/2S 效率/换向余量未测。

---

## 6. B0 电源、电流、热

| 项 | 值/状态 |
|---|---|
| 电池 | 2S 350–450mAh，6.6–8.4V，XT30 |
| 单轴峰值 | 6A（设计上限） |
| 整机峰值 | 约 24A（4×6A，理论） |
| ESC 连续 | 40A/通道，远大于需求 |
| 5V 轨 | OpenFC 5V 3A；ELRS/VTX/接收机 |
| 10V 轨 | OpenFC 可开关；2S 下跟随电池，不能当 10V 用 |
| 电流计 | 20mV/A，50 A/V；需用电流表校准 |
| 电压计 | 100k/10k 分压；2S 阈值 3.2/3.4/4.2V 每 cell |
| TVS | `SMBJ15CA` 在 XT30 入口 |
| 电容 | 470µF 低 ESR，焊 OpenESC 电源焊盘 |
| 热 | **未测**；2S 下 OpenESC 40A 余量大，但 gate drive/MOSFET 温升要台架确认 |
| 续航 | **未测**；2S 450mAh 按 15–18W 粗算约 8–12 分钟理论，实际 5–8 分钟量级 |

---

## 7. B0 机械、堆叠、质量

| 项 | 值 |
|---|---|
| 堆叠 | 机架 → 4×6.6mm grommet → OpenESC → 4×6.6mm grommet → OpenFC |
| 总高 | **约 18.4mm**（2.0+6.6+1.6+6.6+1.6） |
| 固定 | M2×6.6 硅胶 grommet ×8，M2×8 螺钉 ×8；grommet OD ≤4.5mm |
| 质量预算 | 机架 ~11g + OpenFC ~4–5g + OpenESC 7.5g + 电机 14g + 桨 4g + 电池 26–28g + RX/线/电容 ~7g = **75–85g** |
| 红线 | **95g** |
| 65g | 是 A/B1 的目标，不是 B0 |

**未做**：实际称重、CG、电池安装位置、桨尖净空、机架共振、grommet 压缩量；没有电池/电机/桨/图传的 3D 模型，整机 STEP 不完整。

---

## 8. B0 BOM/采购

| 项 | 型号/规格 | 状态 |
|---|---|---|
| 飞控 | OpenFC-Lite-Mini rev3.3，20×20 | 优先买组装板（参考价 €29） |
| 电调 | OpenESC-20x20 rev3.3，20×20 | 优先买组装板（参考价 €49） |
| 机架 | 105mm 2L 2.0mm/2oz | Gerber 已生成，待打样 |
| 电池 | 2S 350–450mAh XT30 | **未定型号** |
| 电机 | 1102/1103 8000–10000KV | **未定型号** |
| 桨 | 2 寸 51mm | **未定型号** |
| ELRS | 2.4GHz CRSF | **未定型号** |
| VTX | 5V 模拟/数字 | 可选，**未定** |
| 结构 | M2×6.6 grommet ×8、M2×8 螺钉 ×8 | 规格已定，供应商未定 |
| 电源 | XT30、SMBJ15CA、470µF、20AWG 线 | 规格已定 |
| 工具 | ST-LINK + pogo、Betaflight/AM32 Configurator、ELRS Configurator | 部分未购 |

**未定**：实际价格、库存、交期、替代料、SMT 贴片费、钢网费、组装良率。

---

## 9. B0 固件/配置

| 项 | 值 |
|---|---|
| OpenFC | Betaflight 2026.6.3，target `OPENFC_LITE_MINI`，UF2 |
| OpenESC | AM32，target `OPENESC_20_F421`，ST-LINK 刷 bootloader+firmware |
| 接收机 | ELRS CRSF，UART1 |
| 电机协议 | DShot600，双向 DShot |
| 电流计 | 50 A/V（20mV/A），需校准 |
| 黑匣子 | microSD，SPI |
| OSD | 模拟/数字；VTX UART0 |
| 气压计 | 无，B0 不做定高 |
| 失控保护 | Betaflight + ELRS failsafe；油门超时 |
| PID/滤波 | 2 寸/2S 基线；4k/4k；动态陷波；RPM 滤波 |
| 版本注意 | 用 2026.6.3 稳定镜像，不用 2026.12 alpha |

**未定**：完整 CLI diff、PID 初值、滤波参数、failsafe 阈值、黑匣子采样率、ELRS 固件版本/绑定、AM32 具体电流/温度限制。

---

## 10. B0 制造、文件、许可

| 项 | 状态 |
|---|---|
| 机架 | 2L 2.0mm/2oz，Gerber/钻孔/STEP 已导出 |
| OpenFC | 6L 1.6mm，Gerber/BOM 已导出；3D 模型未提交 |
| OpenESC | 6L 1.6mm 2oz，Gerber/BOM 已导出；3D 模型未提交 |
| 贴片 | 6 层、0201、QFN、24 MOSFET → 建议 SMT 代工/买组装板 |
| 刷机 | OpenFC USB UF2；OpenESC ST-LINK pogo ×4 |
| 许可 | 硬件 CERN-OHL-S-2.0；固件 Betaflight/AM32 上游许可 |
| 3D | 机架 STEP 有；OpenFC/OpenESC STEP 在 `build/`（gitignore）；整机装配 STEP 无 |

**未做**：板厂叠构确认、SMT 首件检验、ICT/飞针、三防漆、包装、备件、维修流程。

---

## 11. B0 测试状态

| 项 | 状态 |
|---|---|
| 14 个 sim 测试 | ✅ 通过 |
| A/B 板框静态检查 | ✅ 通过 |
| OpenFC/OpenESC ERC/DRC | ✅ 原样跑通；OpenFC 8E/161W ERC、3E/18W DRC；OpenESC 28E/313W ERC、0E/399W DRC |
| B0 机架 DRC | ✅ 0E/30W/0 unconnected |
| 3D 堆叠检查 | ✅ CadQuery/STEP；尾部 tab、6.6mm grommet |
| 打样 | ❌ 未打样 |
| 称重 | ❌ 未称 |
| 推力/电流/RPM | ❌ 未测 |
| 热/振动/续航 | ❌ 未测 |
| 首飞 | ❌ 未飞 |

---

## 12. B0 风险清单

| 风险 | 影响 | 应对 |
|---|---|---|
| 重量 75–85g | 悬停功率/续航比 65g 目标差 | 打样称重；2 层机架；减少线束/扎带 |
| OpenFC 2S 10V 轨跟随电池 | 9V VTX 欠压 | 用 5V VTX |
| OpenESC 2S gate drive 余量 | 低压/大电流可能丢波 | 示波器看 gate；好电池；降电流 |
| BMI270 vs A 的 ICM42688P | 振动数据不能直接对齐 | 只做趋势参考；要严格对比可换 ICM42688P + 改 target |
| 5mm 外径铜柱压 ESC 器件 | 装配干涉/长期磨损 | 6.6mm 硅胶 grommet，OD≤4.5mm |
| 6 层 0201/QFN SMT | 手工焊困难/良率 | 买组装板或 SMT 代工 |
| 20×20 堆叠高 18.4mm | 机壳/电池空间 | 5mm frame→ESC + 6.6mm ESC→FC 可降 1.6mm |
| 尾部 tab 与电池/XT30 | 干涉/受力 | 实物装配确认；扎带固定 |
| CERN-OHL-S-2.0 | 修改后发布要开源 | 保留 LICENSE/attribution；修改版同许可 |
| Betaflight RP2354A target 较新 | 版本敏感 | 用 2026.6.3 稳定镜像，不用 alpha |
| 无气压计/3 UART | 不能定高/GPS | B0 不需要；要定高加 I2C 气压计，要 GPS 换方案 |

---

## 13. B1 硬件（计划，未设计）

| 项 | 参数 |
|---|---|
| 形态 | 1 块 105mm 4 层 2.0mm/2oz 机架 PCB |
| MCU | STM32H743VIT6，LQFP-100 |
| IMU | ICM-42688-P，8×8 U 型槽孤岛，独立 3.3V_IMU |
| 电调 | 15–20A 25.5×25.5 AIO ESC（**型号未定**） |
| 协议 | DShot600 |
| 电流采样 | 2mΩ 2512 + INA180A1 |
| 机臂 | 只走 U/V/W；无编码器/相电流 |
| 控制 | 1–4kHz 串级 PID + 前馈 + 陀螺低通/动态陷波；Betaflight 或自写 |
| 电源 | TPS54302 5V buck + LP5907×2 3.3V LDO |
| 接口 | XT30、ELRS UART、VTX SH1.0、SWD、USB-C |
| 状态 | **未画原理图/PCB**；BOM 核心在 `bom/bom_b.csv` |
| 缺口 | BOM 没有 HSE 晶振、blackbox flash/SD、按键/LED；AIO ESC 未选型；封装未核对 |

---

## 14. 还没说/未定/未测的完整清单

### 14.1 未定型号/供应商

- 电机、桨、2S 电池、ELRS 接收机、VTX、B1 的 AIO ESC、grommet 供应商、螺钉、线材/连接器、SD 卡。

### 14.2 未测数据

- 机架/OpenFC/OpenESC 实际重量；整机 75–85g 是否成立。
- 推力-油门-电流-RPM；`k_f`/`k_m` 实测。
- 悬停功率、续航、ESC/FC/电机温升。
- 振动频谱；BMI270 与 A 的 ICM42688P 对比。
- 2S gate 波形、母线纹波、电流计校准。
- failsafe/失控保护、ELRS 距离、黑匣子实际记录。
- PID/滤波首飞调参。

### 14.3 未做的工程文件

- B1 原理图/PCB/DRC/Gerber/STEP。
- B0 整机装配 STEP（电池/电机/桨/图传模型）。
- B0 打样/贴片/装配说明（含扭矩、螺纹胶、应力释放）。
- B0 完整采购包（价格/库存/替代料/交期）。
- 根仓库 LICENSE（参考硬件是 CERN-OHL-S-2.0；B0 机架自身许可未声明）。

### 14.4 未做的验证

- 机架 tab 抗拉、grommet 压缩、堆叠在机壳内的实际高度。
- 尾部 tab 与电池/XT30 的干涉（3D 只查了 ESC）。
- 机臂铜皮 6A 压降/温升。
- OpenESC 2S 长期可靠性。
- 整机 EMC/天线布局/图传干扰。

---

## 15. 附录

### 15.1 文件位置

| 内容 | 路径 |
|---|---|
| B0 总说明 | `hw_b0/README.md` |
| 来源/许可 | `hw_b0/SOURCE.md` |
| ERC/DRC 记录 | `hw_b0/ERC-DRC.md` |
| 机架 3D 检查 | `hw_b0/frame_105mm/3D-CHECK.md` |
| 机架板 | `hw_b0/frame_105mm/board_105mm_b0.kicad_pcb` |
| OpenFC 工程 | `hw_b0/openfc/hardware/OpenFC.kicad_pro` |
| OpenESC 工程 | `hw_b0/openesc/hardware/4in1-mini.kicad_pro` |
| B0 BOM | `bom/bom_b0.csv` |
| 机架生成器 | `shared/gen_outline_105mm.py` |
| 机架预览 | `hw_b0/frame_105mm/build/b0_frame_preview.html` |
| 展示页 | `hw_b0/frame_105mm/build/b0_showcase.html` |

### 15.2 提交记录

| 提交 | 内容 |
|---|---|
| `e6776f0` | 导入 OpenFC/OpenESC 参考硬件 + B0 文档 |
| `5528a20` | 生成 2L 105mm B0 机架 + 相线焊盘 |
| `6bda088` | 6mm 尾部 tab + 3D 堆叠检查 + 6.6mm grommet 结论 |
| 本报告 | `docs/b0/B0-REPORT.md` / `.html` / `.pdf`（含全部图） |

### 15.3 术语

- **B0**：模块化首飞原型（OpenFC + OpenESC）。
- **B1**：整块 105mm 4 层 H743 板（计划）。
- **OpenFC**：OpenFC-Lite-Mini 20×20 飞控。
- **OpenESC**：OpenESC-20x20 四合一 AM32 电调。
- **grommet**：M2 硅胶减震圈，6.6mm 高。
- **NPTH**：非金属化孔。
- **DRC/ERC**：设计规则检查/电气规则检查。

---

## 16. 结论

B0 已经具备“打样 + 装配 + 台架 + 首飞”的完整硬件定义：

- 机架：2L 2.0mm/2oz、20×20、22 NPTH、6mm 尾部 tab、U/V/W 相线。
- 飞控：OpenFC-Lite-Mini（RP2354A/BMI270/microSD/3 UART/5V+10V）。
- 电调：OpenESC-20x20（4×AT32/AM32/40A/165A 采样）。
- 结构：6.6mm M2 硅胶 grommet ×8，总高约 18.4mm。
- 质量：75–85g（估），95g 红线。
- 已完成：ERC/DRC、3D 堆叠、Gerber/BOM/STEP。
- 下一步：打样/买组装板、称重、台架、首飞；B1 之后再画。
