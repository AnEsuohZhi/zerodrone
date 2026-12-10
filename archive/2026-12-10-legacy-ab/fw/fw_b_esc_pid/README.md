# fw_b_esc_pid — 方案 B 固件（DShot + 串级 PID）

目标 MCU：**STM32H743VIT6**（与 A 共用）。当前目录只有接口与任务预算，
**尚未写 C 代码**；参考实现是 `sim/ctrl_esc_pid.py`。B 的首选落地是直接使用
Betaflight + 现成 AIO ESC，本目录保留自写极简飞控的接口。

## 两条落地路径

1. **Betaflight 兜底（优先）**：H743VIT6 飞控板 + 4-in-1 15–20 A ESC，DShot600；
   只维护 target 配置、滤波/ PID 参数与 failsafe，不重复造飞控。
2. **自写极简飞控（后续）**：DShot600 驱动 + 1–4 kHz 串级 PID + 前馈 + 陀螺低通/
   动态陷波；用于和 A 做同代码结构的对照。

## 任务/频率预算

| 优先级 | 周期 | 任务 |
|---|---|---|
| 高 | 250 µs–1 ms | 陀螺读取、滤波、角速度 PID、混控、DShot 发送 |
| 中 | 1–4 ms | 姿态/位置外环、遥控解析、遥测 |
| 低 | 事件 | 日志、参数、LED |

## 模块划分（自写路径）

```
fw_b_esc_pid/
  main.c         时钟/定时器/DMA
  dshot.c/.h     DShot600 编解码、双向遥测（可选）
  pid.c/.h       串级 PID + 前馈 + 抗积分饱和
  filters.c/.h   陀螺低通、动态陷波、RPM 滤波（可选）
  mixer.c/.h     与 A 相同的饱和混控
  rx.c/.h        ELRS/CRSF、failsafe
```

## 安全

- 单向 DShot 也必须实现油门超时（>100 ms 无包 → 0 油门）。
- 母线电流采样用于过流告警；B 没有相电流，不能做逐相 FOC 保护。
- 解锁前检查：陀螺静止、加速度计水平、电池电压在 2S 范围（6.6–8.4 V）。

## 状态

- [ ] Betaflight target 配置与试飞参数
- [ ] 自写 DShot600 驱动（逻辑分析仪验证）
- [ ] 1 kHz 串级 PID 离线回放（与 `sim/ctrl_esc_pid.py` 对比）
- [ ] 失控保护/油门超时
