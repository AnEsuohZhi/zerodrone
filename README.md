# zerodrone — 110mm 双方案四旋翼（A: FOC+MPC / B: ESC+PID）

两个**平行**项目，共享同一架 110mm True-X 机体、2.5 英寸桨、2S–3S 电池和 MuJoCo 模型：

- **A — FOC + MPC**：H7 直驱 4 路 FOC（电感编码器 + 相电流），50–100 Hz 带约束 MPC，
  目标低速精确力矩/抗饱和。
- **B — 无感 ESC + 串级 PID**：DShot600 + 15–20 A 四合一电调，无编码器/相电流，
  作为先飞兜底和 A 的对照组。

## 当前状态（2026-12-09）

| 项 | 状态 |
|---|---|
| 共享机体 YAML + MuJoCo 模型 | 完成，140 g / 110 mm |
| A/B 控制器拆分 + 同机对标 | 完成，14 个测试通过 |
| 4 层板框/孔位/IMU 槽/编码器避让几何 | A/B SVG+JSON 已生成；KiCad 闭合轮廓待 pcbnew |
| A/B 固件 C 代码 | 未开始；`fw_*/README.md` 只有接口/任务预算 |
| A/B 原理图/PCB | 未开始；`kicad-cli` 未安装 |
| BOM | 受控模板；料号/封装待核对，**禁止下单** |
| 下一步 | 先打样 B，验证机架/振动/散热；A 等 B 数据后再打板 |

## 目录

```text
AGENTS.md                 双方案规范、红线、频率预算、当前状态
shared/
  airframe_110mm.yaml     共享物理参数
  gen_outline_110mm.py    板框/孔位/IMU 槽/编码器避让几何
  out/outline_A.*          A 变体预览 + 几何 JSON
  out/outline_B.*          B 变体预览 + 几何 JSON
sim/
  drone_110mm.xml         共享 MJCF
  vehicle.py              共享被控对象/气动/传感器/混控/姿态/功耗/调度
  ctrl_foc_mpc.py         A：MPC + FOC + 编码器
  ctrl_esc_pid.py         B：PID + DShot ESC + 陀螺低通
  benchmark_ab.py         一键 A/B 对标
  sweep_params.py         轴距/转速/倾角设计扫描（额外分析）
  test_sim.py             14 个测试
fw_a_foc_mpc/             20k FOC / 1k 姿态 / 50–100 Hz MPC 接口与预算
fw_b_esc_pid/             DShot / 串级 PID / Betaflight 兜底说明
hw_a_foc_mpc/             A 原理图/PCB 约束
hw_b_esc_pid/             B 原理图/PCB 约束
bom/                      bom_a.csv / bom_b.csv / bom_compare.md
```

## 快速开始

Windows 下 `vehicle.py` 会自动把非法的 `MUJOCO_GL=egl` 改为 `disable`，无需手动设置。

```powershell
py -3 -m pytest sim -q
py -3 sim/benchmark_ab.py
py -3 sim/sweep_params.py
py -3 shared/gen_outline_110mm.py --variant A --check
py -3 shared/gen_outline_110mm.py --variant B --check
```

产物：

- `sim/out/benchmark_ab.csv` / `.png`：悬停、阶跃、阵风 × A/B。
- `sim/out/sweep.csv` / `.png`：设计扫描。
- `shared/out/outline_A|B.svg` / `.json`：板框预览与几何基准。

## A/B 对标结果（同机、同限幅）

| 指标 | A: FOC+MPC | B: ESC+PID | 差异 |
|---|---|---|---|
| 悬停 3D RMSE | 26 mm | 39 mm | A 低 32% |
| 阶跃 RMSE | 26 mm | 38 mm | A 低 32% |
| 阶跃调节 | 0.73 s | 0.70 s | B 快 4% |
| 阶跃超调 | 7 mm | 15 mm | A 低 52% |
| 阵风 RMSE | 67 mm | 92 mm | A 低 27% |
| 阵风峰值偏移 | 0.278 m | 0.338 m | A 低 18% |
| 阵风恢复 | 1.39 s | 1.74 s | A 快 20% |
| 阵风最大倾角 | 34.7° | 29.3° | A 用满 35° 包线 |
| 悬停功耗 | 37.3 W | 37.3 W | 模型内相同 |
| 控制求解 | 0.53–0.90 ms | 0.07–0.08 ms | B 低一个数量级 |

结论：A 在阵风鲁棒性/跟踪精度上更好，并通过 ≥15% 门槛；但 B 的阶跃并不慢，且功耗相同、
算力低一个数量级、硬件简单得多。**B 先飞，A 持续迭代**。

## 共享硬件红线

- 4 层、2.0 mm、外层 2 oz / 内层 1 oz、True-X 110 mm、机臂 11 mm、根部 R6。
- 中心 25.5×25.5 mm M2；电机端 9×9 mm M2；XT30；ELRS；VTX SH1.0 + LC；SWD/Type-C。
- **机臂禁止 VBAT+**；只走 U/V/W（A 另加编码器信号）。
- A 的每个电机中心 Ø8 mm、4 层全部 keepout；IMU 放 U 型槽 + 独立 3.3V_IMU LDO。

## 重要边界

- 气动/电机参数是 2.5 寸 / 1103 / 2S 的估算值，BOM 锁定后必须替换。
- B 是“调好的理想无感电调”抽象：无换向失败/低速失步/死区，未实现双向 DShot RPM 滤波；
  对 B 偏乐观。A 的 FOC 是 5 kHz 等效，不是 20 kHz 开关级仿真。
- 悬停功耗相同只代表稳态转速相同；FOC 的静音/低速线性度/换向纹波未建模。
- 轴距扫描只移动电机安装点，机臂质量仍按 110 mm 基准（误差 <3%）。
- 板框脚本输出 SVG/JSON，不是可制造的 `.kicad_pcb`；安装 KiCad 后需做 union + R6 圆角 + DRC。
- `kicad-cli`、`arm-none-eabi-gcc` 未安装；C 编译和 DRC 尚不可执行。

## 下一阶段

1. 安装 KiCad，读取 `shared/out/outline_B.json`，生成 B 的闭合 Edge.Cuts + 原理图 + DRC。
2. 打样 B，测机架强度、IMU 振动、ESC 温度；同时安装 `arm-none-eabi-gcc`。
3. 阶段 2：把 A/B 共用混控/姿态与各自 MPC/PID/FOC 抽成 C，离线回放对齐仿真。
4. B 数据回来后，再启动 A 的 FOC 板（编码器 keepout/相电流/热设计）。
