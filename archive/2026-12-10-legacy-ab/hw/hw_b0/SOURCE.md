# B0 参考工程来源与许可

本目录的 OpenFC/OpenESC 硬件来自 OpenDrone（incutec）开源项目，均为 **CERN-OHL-S-2.0**。
`refs/` 是本地参考仓库（已 gitignore）；`hw_b0/` 是可提交的 B0 工作副本。

## OpenFC-Lite-Mini

| 项 | 内容 |
|---|---|
| 上游 | <https://github.com/OpenDrone-hw/OpenFC-Lite-Mini> |
| 复制时 commit | `1d524905eef09899f59a0fd615aef98741ebb52f`（2026-12-04） |
| 许可 | CERN-OHL-S-2.0（见 `openfc/LICENSE`） |
| 复制路径 | `hardware/`、`firmware/`、`docs/`、`README.md`、`AGENTS.md`、`CHANGELIST.md`、`CONTRIBUTING.md` |
| 修改 | 硬件/固件未修改；仅补齐本地 `hardware/KiCad-Library` 的 symbol/footprint |
| 说明 | Rev2 已飞，Rev3.3 导出；Betaflight target `OPENFC_LITE_MINI` |

## OpenESC-20x20

| 项 | 内容 |
|---|---|
| 上游 | <https://github.com/OpenDrone-hw/OpenESC-20x20> |
| 复制时 commit | `2fa6e936d45ab49b9333e130092d8dda491d3a0e`（2026-12-04） |
| 许可 | CERN-OHL-S-2.0（见 `openesc/LICENSE`） |
| 复制路径 | `hardware/`、`README.md`、`AGENTS.md`、`CHANGELIST.md`、`CONTRIBUTING.md` |
| 修改 | 硬件未修改；仅补齐本地 `hardware/KiCad-Library` 的 symbol/footprint |
| 说明 | Rev2 已验证，Rev3.3 导出；AM32 target `OPENESC_20_F421` |

## KiCad-Library

| 项 | 内容 |
|---|---|
| 上游 | <https://github.com/OpenDrone-hw/KiCad-Library> |
| submodule commit | `a0173b7d0da858393d75821ce3bcb744eac48778` |
| 许可 | CERN-OHL-S-2.0 |
| 复制内容 | `symbol/OpenDrone.kicad_sym`、`footprint/OpenDrone.pretty/`、README、PARTS-USED、LICENSE |
| 未复制 | `3dmodel/`（≈217MB）、`datasheet/`（≈84MB）——ERC/DRC 不需要；STEP/3D 查看时再从 `refs/opendrone/KiCad-Library` 取或初始化 submodule |

> 另外未复制硬件本地 3D 模型：`openfc/hardware/lib.3dshapes`（≈42MB）、
> `openesc/hardware/4in1ESC.3dshapes`（≈27MB）。ERC/DRC/Gerber/BOM 不需要；
> B0-1 做 STEP/装配检查时再从 `refs/opendrone/.../hardware` 取回。

## 修改与发布

- 参考硬件：未改电路/布局；如后续修改，按 CERN-OHL-S-2.0 发布修改后的设计文件并保留 attribution。
- 105mm B0 机架：本项目原创，尚未声明独立许可；如对外发布，建议在根仓库补 LICENSE 并明确。
- 固件：Betaflight / AM32 保持各自上游许可。

## 为什么不用 OpenAIO

OpenAIO 是 25.5×25.5 一体板，但 `research/INPUT_RANGE.md` 明确 **2S 不支持**：
NSG2065Q gate driver VCC 在 2S 下低于 8V，bootstrap 电容也按 ~10V 选型，属于硬件限制，
不是改固件能解决。B0 是 2S，故不采用 OpenAIO。
