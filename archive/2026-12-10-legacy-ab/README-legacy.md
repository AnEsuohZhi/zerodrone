# zerodrone — 105mm 双方案四旋翼（A: FOC+MPC / B: ESC+PID）

两个**平行**项目，共享同一架 **105mm True-X / 2 寸 51mm 桨 / 2S / 65g** 机体和 MuJoCo 模型：

- **A — FOC + MPC**：`STM32H743VIT6` + 4×`DRV8316R` + 4×`MT6701` 磁编码器 + 相电流，
  20 kHz FOC、1 kHz 姿态、50–100 Hz 带约束 MPC。
- **B — 无感 ESC + 串级 PID**：同一 `H743VIT6` + DShot600 + 15–20A AIO ESC，
  无编码器/相电流，作为先飞兜底和 A 的对照组。

## 当前状态（2026-12-09）

| 项 | 状态 |
|---|---|
| 105mm / 51mm / 65g 共享 YAML + MJCF | 完成 |
| A/B 控制器拆分 + 同机对标 | 完成，14 个测试通过 |
| 4 层板框/孔位/IMU 槽/MT6701 局部避让 | A/B `.kicad_pcb` 直出 + 静态闭合检查；KiCad 10.0.8 已装，A/B DRC/STEP 待跑 |
| A/B 固件 C 代码 | 未开始；`fw_*/README.md` 是接口/任务预算 |
| A/B 原理图/PCB | 板框 `.kicad_pcb` 已生成；原理图/DRC 未开始 |
| **B0 首飞原型** | `hw_b0/`：OpenFC-Lite-Mini + OpenESC-20x20（2S/20×20，KiCad 10）；B0-0 完成；B0-1 机架 `board_105mm_b0.kicad_pcb`（22 NPTH，DRC 0E/30W，STEP/Gerber）；3D 检查完成：尾部 tab + 6.6mm grommet；待打样/称重 |
| BOM | 核心料号/封装已锁定；B0 采购见 `bom/bom_b0.csv`；A/B 0402/外围待原理图展开，**暂不可下单** |
| 下一步 | B0-1：105mm 2 层机架（仅 20×20 孔、无 IMU 槽）；B0 首飞后 A 再打板 |

## 目录

```text
AGENTS.md                 双方案规范、红线、频率预算、当前状态
shared/
  airframe_105mm.yaml     105mm / 51mm 桨 / 65g / 2S / 限幅
  gen_outline_105mm.py    直出 KiCad 8/9 `.kicad_pcb`（--scheme a|b）
  gen_preview_105mm.py    SVG/JSON 预览与尺寸检查（--variant A|B）
  out/outline_A.*         A 变体（Ø5mm B.Cu 局部避让）
  out/outline_B.*         B 变体（无编码器避让）
bom/
  parts_db.yaml           锁定的 MPN + KiCad 封装字典
  bom_a.csv / bom_b.csv   位号/封装/数量
  bom_b0.csv              B0（买组装板）采购 BOM
  bom_compare.md          A/B 对照
hw_b0/                    B0 首飞原型（OpenFC + OpenESC，KiCad 10）
  openfc/  openesc/       参考工程 + 本地许可/固件说明
  README.md  SOURCE.md  ERC-DRC.md
  frame_105mm/            B0 机架（已生成）+ 3D-CHECK.md
docs/b0/
  B0-REPORT.md/.html/.pdf B 项目完整硬件报告（含全部图）
sim/
  drone_105mm.xml         共享 MJCF（65g）
  vehicle.py              共享被控对象/气动/传感器/混控/姿态/功耗/调度
  ctrl_foc_mpc.py         A：MPC + FOC + MT6701
  ctrl_esc_pid.py         B：PID + DShot ESC + 陀螺低通
  benchmark_ab.py         同机 A/B 对标
  sweep_params.py         可选设计扫描
  test_sim.py             14 个测试
fw_a_foc_mpc/  fw_b_esc_pid/   接口/任务预算/安全约束
hw_a_foc_mpc/  hw_b_esc_pid/   原理图/PCB 红线
```

## 快速开始

Windows 下 `vehicle.py` 会自动把非法的 `MUJOCO_GL=egl` 改为 `disable`，无需手动设置。

```powershell
py -3 -m pytest sim -q
py -3 sim/benchmark_ab.py
py -3 sim/sweep_params.py
py -3 shared/gen_outline_105mm.py --scheme a --check
py -3 shared/gen_outline_105mm.py --scheme b --check
py -3 shared/gen_preview_105mm.py --variant A --check
py -3 shared/gen_preview_105mm.py --variant B --check
```

产物：

- `sim/out/benchmark_ab.csv` / `.png`：悬停、阶跃、阵风 × A/B。
- `sim/out/sweep.csv` / `.png`：轴距/转速/倾角设计扫描。
- `hw_a_foc_mpc/board_105mm.kicad_pcb` / `hw_b_esc_pid/board_105mm.kicad_pcb`：KiCad 8/9 板框。
- `shared/out/outline_A|B.svg` / `.json`：SVG/JSON 预览与几何评审件。

## A/B 对标结果（同机、同限幅、2S）

| 指标 | A: FOC+MPC | B: ESC+PID | 差异 |
|---|---|---|---|
| 悬停 3D RMSE | 7.8 mm | 15.6 mm | A 低 50% |
| 阶跃 RMSE | 10.5 mm | 17.4 mm | A 低 40% |
| 阶跃调节 | 0.79 s | 0.76 s | B 快 4% |
| 阶跃超调 | 1.5 mm | 2.6 mm | A 低 44% |
| 阵风 RMSE | 67.3 mm | 97.7 mm | A 低 31% |
| 阵风峰值偏移 | 0.319 m | 0.395 m | A 低 19% |
| 阵风恢复 | 1.02 s | 1.59 s | A 快 36% |
| 阵风最大倾角 | 33.9° | 30.7° | A 用更多包线 |
| 悬停功耗 | 13.4 W | 13.4 W | 模型内相同 |
| 控制求解 | 0.5–0.9 ms | 0.07–0.08 ms | B 低一个数量级 |

结论：A 在阵风峰值/恢复上分别好 **19%/36%**，通过 ≥15% 门槛；B 阶跃稍快、超调更大，
硬件/算力低一个数量级。**B 先飞，A 持续迭代**。

## 共享硬件红线

- 4 层、2.0 mm、外层 2 oz / 内层 1 oz、True-X 105 mm（电机中心半径 52.5 mm）。
- 中心板 34×34 mm、四角 45° 倒角；机臂 10 mm、R6；中心 25.5、电机 9 mm M2。
- **机臂禁止 VBAT+**；只走 U/V/W（A 另加 MT6701 SPI）。
- A：每个电机中心 **Ø5 mm B.Cu 局部避让** + Ø4×1.5 mm 径向磁铁；不再要求 Ø8 四层大挖空。
- IMU `ICM-42688-P`：8×8 mm 孤岛、1.2 mm U 槽、2.5 mm 颈部、独立 3.3V_IMU。
- 单轴峰值 **6 A**；入口 `SMBJ15CA` + 470 µF 低 ESR 固态电容。

## 重要边界

- 气动/电机参数是 2 寸 / 1102-1103 8000-10000KV / 2S 的估算值；BOM 锁定后仍需用实测替换。
- B 是“调好的理想无感电调”抽象：无换向失败/低速失步/死区，未实现双向 DShot RPM 滤波；
  对 B 偏乐观。A 的 FOC 是 5 kHz 等效，不是 20 kHz 开关级仿真。
- 悬停功耗相同只代表稳态转速相同；静音/低速线性度/换向纹波未建模。
- `.kicad_pcb` 已直出并通过静态检查（括号/20 NPTH/A 4 keepout/Edge.Cuts 端点闭合），但**未做 KiCad DRC/STEP**；
  `MountingHole` 引用、keepout zone 语法等仍需 KiCad 8/9 打开确认。
- `kicad-cli`、`arm-none-eabi-gcc` 未安装；C 编译和 DRC 尚不可执行。
- BOM 的 `status=locked` 只代表选型锁定；DRV8316R/MT6701/XT30 等封装仍需在 KiCad 中核对。

## 下一阶段

1. 安装 KiCad，打开 `hw_b_esc_pid/board_105mm.kicad_pcb` 做 B 的原理图 + DRC + STEP。
2. 打样 B，测机架强度、IMU 振动、ESC 温度；同时装 `arm-none-eabi-gcc`。
3. 阶段 2：A/B 共用混控/姿态 + 各自 MPC/PID/FOC 抽成 C，离线回放对齐。
4. B 数据回来后启动 A 的 FOC 板（DRV8316R 热设计/MT6701 磁铁/相电流）。
