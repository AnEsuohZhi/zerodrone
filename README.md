# zerodrone — 105mm 微型四旋翼（方案 A：无感 FOC）

105mm 对角线 / 2 寸 51mm 桨 / 2S / 65g 目标。机架几何与共享被控对象沿用旧版。

## 当前状态（2026-12-10）

**方案重置期。** 旧的 A（FOC + MPC + MT6701）与 B（无感 ESC + 串级 PID）、B0 首飞原型
已整体归档到 `archive/2026-12-10-legacy-ab/`，不再维护。

方案 A 改为**无感 FOC**：每轴一颗 `DRV8316R`，共 4 颗，接 `STM32H743VIT6`；
编码器与 BEMF 过零分压电路全部去掉，只保留母线电压采样 + 三相低边电流采样。
完整架构待定稿后写入 `AGENTS.md`。

## 仍在维护

```text
shared/
  airframe_105mm.yaml     105mm / 51mm 桨 / 65g / 2S / 限幅
  gen_outline_105mm.py    直出 KiCad 板框（已验证）
  gen_preview_105mm.py    SVG/JSON 预览与尺寸检查
  out/                    几何评审件
sim/
  drone_105mm.xml         共享 MJCF
  vehicle.py              共享被控对象/气动/传感器/混控/姿态/功耗/调度
bom/
  parts_db.yaml           已核实的 MPN + KiCad 封装字典
archive/2026-12-10-legacy-ab/   旧 A/B 全部冻结资料
```

## 待办

- [ ] 方案 A 无感架构定稿（电源树、四轴 PWM/ADC/SPI 分配、保护）
- [ ] `shared/airframe_105mm.yaml`：删除 MT6701 局部避让与磁铁条目
- [ ] `bom/parts_db.yaml`：重写 `scheme_a_foc_mpc` 段（去掉 MT6701，补 CSA 增益/采样配置）
- [ ] 原理图（KiCad 10）→ PCB 布局 → `kicad-cli pcb drc` → Gerber/STEP

## 历史

旧 A/B 的仿真对标数据、B0 报告与采购 BOM 都在 `archive/2026-12-10-legacy-ab/README.md` 有索引。
