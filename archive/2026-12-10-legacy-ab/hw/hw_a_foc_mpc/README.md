# hw_a_foc_mpc — 方案 A 硬件（FOC + MPC）

共享机架几何来自 `shared/airframe_105mm.yaml` 与 `shared/gen_outline_105mm.py --variant A`。
当前目录**没有 KiCad 工程/原理图/PCB**，只有设计约束；`kicad-cli` 未安装，禁止声称已完成 DRC。

## 板级参数

- 4 层、2.0 mm、外层 2 oz / 内层 1 oz、True-X 105 mm、机臂宽 10 mm、根部 R6。
- 中心板 34×34 mm（四角 45° 倒角）；25.5×25.5 mm M2；电机端 9×9 mm M2；XT30；ELRS UART；VTX SH1.0 + LC；SWD/Type-C。
- 主控 **STM32H743VIT6**；4× **DRV8316RRGFR**（3-PWM + 内置电流采样）；4× **MT6701QT-STD** 磁编码器。

## 关键布局红线

1. **MT6701 避让**：每个电机中心 **Ø5 mm、仅 B.Cu** 局部禁止铺铜/走线；不再要求旧版 Ø8 四层大挖空。
   电机轴底粘 Ø4×1.5 mm 径向磁铁；几何见 `shared/out/outline_A.json` 的 `encoder_keepouts`。
2. **机臂禁止 VBAT+**：机臂只走 U/V/W 与 MT6701 SPI；电池正极只在中心板。
3. **IMU 孤岛**：ICM-42688-P 放在 U 型铣槽内，跨槽蛇形线，独立 3.3V_IMU LDO；
   IMU 下方完整地平面，远离 DC-DC 电感/电机相线。
4. **功率环路**：每路 DRV8316R 的 PVDD 去耦 + 相线等长；母线固态电容靠近 XT30；
   TVS 在入口；相电流采样走差分/开尔文。
5. **热**：4 颗 DRV8316R 分散在机臂根部，避免中心叠热；2 oz 铜 + 过孔阵列。

## 接口

| 接口 | 说明 |
|---|---|
| XT30 | 2S 输入，TVS + 低 ESR 固态电容 |
| ELRS | UART RX/TX + 5V/GND |
| VTX | SH1.0，LC 滤波 5V，可选 OSD UART |
| SWD | TCK/TMS/3V3/GND |
| Type-C | 调试/配置（仅 USB2） |

## 状态

- [x] 共享 YAML + A 变体 outline SVG/JSON（`shared/out/outline_A.*`）
- [x] `board_105mm.kicad_pcb` 直出 + 静态检查（105mm/20 NPTH/4 keepout/Edge.Cuts 闭合）
- [ ] KiCad 打开确认封装/keepout 语法并跑 DRC
- [ ] KiCad 原理图（电源树 → MCU → 4×DRV8316R → MT6701 → IMU → 接口）
- [ ] PCB 布局/布线（MT6701 局部 keepout、功率环路、IMU 孤岛）
- [ ] `kicad-cli pcb drc` 0 short
- [ ] Gerber/钻孔/STEP
- [ ] BOM 与 `bom/bom_a.csv` 位号一一对应
