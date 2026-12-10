# 归档：旧 A/B 双方案（2026-12-10）

## 为什么归档

方案 A 改为**无感 FOC**：4× `DRV8316R`，一轴一颗，去掉 MT6701 磁编码器；
方案 B（无感 ESC + 串级 PID）暂停。旧的 A（FOC + MPC + MT6701）、B（ESC + PID）
以及 B0 首飞原型整体冻结，不再维护、不再作为当前依据。

## 内容

| 路径 | 说明 |
|---|---|
| `hw/hw_a_foc_mpc/` | 旧 A：4×DRV8316R + 4×MT6701 板框、布局红线 |
| `hw/hw_b_esc_pid/` | 旧 B：DShot + AIO ESC 板框 |
| `hw/hw_b0/` | B0 首飞原型（OpenFC-Lite-Mini + OpenESC-20x20，KiCad 10） |
| `docs/b0/` | B0 硬件报告（md / html / pdf + 图片） |
| `fw/fw_a_foc_mpc/` | 旧 A 固件接口与任务预算 |
| `fw/fw_b_esc_pid/` | 旧 B 固件接口 |
| `sim/` | `ctrl_foc_mpc.py`、`ctrl_esc_pid.py`、`benchmark_ab.py`、`sweep_params.py`、`test_sim.py`，以及 `out/` 产物 |
| `bom/` | `bom_a.csv`、`bom_b.csv`、`bom_b0.csv`、`bom_compare.md` |
| `plan-legacy.md` | 旧 A/B 分阶段计划 |
| `README-legacy.md` | 旧根 README（含 A/B 对标数据与结论） |

## 仍保留在根目录

- `shared/airframe_105mm.yaml`、`gen_outline_105mm.py`、`gen_preview_105mm.py`、`out/`
- `sim/vehicle.py`、`sim/drone_105mm.xml` —— 与方案无关的共享被控对象
- `bom/parts_db.yaml` —— 已核实的 MPN/封装字典（其中 `scheme_a_foc_mpc` 段待按新架构重写）
- `refs/` —— Betaflight / AM32 / OpenDrone / Arduino-FOC 等外部参考（本地，不入库）

## 恢复

git 历史完整，按目录取回即可，例如：

```powershell
git mv archive/2026-12-10-legacy-ab/hw/hw_a_foc_mpc .
```

注意 `sim/out/` 与各级 `build/` 是生成产物，已在 `.gitignore` 中排除。
