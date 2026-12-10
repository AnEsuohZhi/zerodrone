# fw_a_foc_mpc — 方案 A 固件（FOC + MPC）

目标 MCU：**STM32H743VIT6**（LQFP-100）。当前目录只有接口与任务预算，**尚未写 C 代码**；
参考实现是 `sim/ctrl_foc_mpc.py` 与 `sim/vehicle.py`。需要 `arm-none-eabi-gcc`
后才能编译/验证，禁止在没有编译结果的情况下声称“已实现”。

## 任务/频率预算

| 优先级 | 周期 | 任务 | 预算 |
|---|---|---|---|
| 最高 | 50 µs (20 kHz) | 4×FOC 电流/位置环、编码器 SPI、SVPWM、硬件过流 | ≤ 35 µs，无 malloc/浮点矩阵 |
| 中 | 1 ms (1 kHz) | IMU 姿态解算、混控、电机推力→转速指令 | ≤ 300 µs |
| 低 | 10–20 ms (50–100 Hz) | 带约束 MPC（20 步，盒约束 QP） | ≤ 5 ms（H7 @480 MHz 目标） |
| 后台 | 事件 | 日志、参数、失效保护 | 不得阻塞前两级 |

## 模块划分

```
fw_a_foc_mpc/
  main.c            时钟/外设/中断优先级
  foc.c/.h          电流环、SVPWM、母线电压/电流限幅
  encoder.c/.h      4× MT6701 磁编码器 SPI + 角度零位/滤波
  attitude.c/.h     共享姿态环（对应 vehicle.AttitudeController）
  mixer.c/.h        总推力优先的饱和混控（对应 vehicle.Mixer）
  mpc.c/.h          QP 预计算、FISTA、热启动、倾角/推力约束
  safety.c/.h       过流、堵转、失控、超温、看门狗
  params.h          所有 SI 参数与编译期常量
```

## 接口约定

- 所有跨模块量：`rad`、`rad/s`、`A`、`N*m`、`N`、`V`、`s`。
- `foc.c` 只接受 `tau_cmd[N*m]` 与 `omega_cmd[rad/s]`，不读 MPC 结构体。
- `mpc.c` 只输出世界系加速度 `a_cmd[m/s^2]` 与偏航角，不碰 ADC/定时器寄存器。
- `mixer.c` 输出 4 路推力 `N`，再由 `foc.c` 转成转速/力矩。
- 20 kHz 中断内禁止：`malloc/free`、文件 I/O、`printf`、动态矩阵、阻塞 I2C/SPI。

## 安全

- 单电机 `i_max=6 A`、`tau_max=0.0072 N*m`（DRV8316R 6A/轴降额）；母线过压/欠压、堵转、看门狗。
- 遥控失控：0.5 s 内降到安全推力并锁定；MPC 输出斜率限幅。
- 上电顺序：先母线采样自检 → MT6701 零位/磁铁检查 → 电流零漂 → 允许解锁。

## 状态

- [ ] `arm-none-eabi-gcc` 工具链
- [ ] `foc.c` 单元测试（离线电流环阶跃）
- [ ] `mpc.c` 离线回放（与 `sim/ctrl_foc_mpc.py` 对比）
- [ ] 20 kHz 中断最坏耗时实测
- [ ] H7 目标板 bring-up
