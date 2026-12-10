# hw_b_esc_pid — 方案 B 硬件（无感 ESC + PID）

共享机架几何来自 `shared/airframe_105mm.yaml` 与 `shared/gen_outline_105mm.py --variant B`。
当前目录**没有 KiCad 工程/原理图/PCB**；B 的首选是中心叠装现成 AIO ESC，机臂 PCB 只做无源三相转接。

## 板级参数

- 与 A 完全相同的 4 层 2.0 mm / 2 oz 外 / 1 oz 内、105 mm True-X、10 mm 机臂、R6、25.5/9 mm 孔位。
- **无编码器、无 MT6701 避让**；机臂只走 U/V/W 粗铜皮。
- 中心叠装 15–20 A 微型四合一电调（或后续集成 4×STM32G071 + MOSFET，刷 AM32）。
- 主控 **STM32H743VIT6**；DShot600；母线 **2 mΩ 2512 + INA180A1**。

## 关键布局红线

1. 机臂禁止 VBAT+；只走三相，相线尽量宽、成对靠近，降低环路电感。
2. AIO ESC 叠装在中心 25.5×25.5 孔位上方，留出 XT30 与电容高度；避免与 IMU 孤岛共振。
3. 母线电流采样放在总回流，开尔文走线；TVS + 固态电容在 XT30 入口。
4. IMU 仍放在 U 型槽 + 独立 LDO；B 没有编码器，但仍需远离 ESC 开关噪声。
5. 机臂末端只保留 9×9 M2 电机孔与三相焊盘；不要给 MT6701 留无铜区（B 用不到）。

## 接口

与 A 相同：XT30、ELRS UART、VTX SH1.0、SWD、Type-C。

## 状态

- [x] 共享 YAML + B 变体 outline SVG/JSON（`shared/out/outline_B.*`）
- [x] `board_105mm.kicad_pcb` 直出 + 静态检查（105mm/20 NPTH/无 keepout/Edge.Cuts 闭合）
- [ ] KiCad 打开确认封装语法并跑 DRC
- [ ] AIO ESC 选型/高度/电流能力核对
- [ ] KiCad 原理图（电源、MCU、DShot 排针、IMU、接口）
- [ ] PCB 布局/布线（无源机臂、ESC 叠装、IMU 孤岛）
- [ ] `kicad-cli pcb drc` 0 short
- [ ] Gerber/钻孔/STEP
- [ ] BOM 与 `bom/bom_b.csv` 位号一一对应
