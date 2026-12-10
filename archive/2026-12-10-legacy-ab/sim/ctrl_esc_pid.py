"""
方案 B：无感 ESC + 串级 PID。

本文件只包含 B 路线：
  * 50 Hz 位置 PID（与 A 相同的倾角/垂向限幅，但无 MPC 预测）
  * 1 kHz 姿态环复用 vehicle.AttitudeController（PD + 积分配平）
  * 5 kHz 无感 ESC 抽象：DShot 2 ms 延迟 + 3 ms 转速跟踪 + 物理力矩/电压限幅
  * 250 Hz 陀螺一阶低通由本控制器在 prepare() 中完成

B 没有编码器/相电流环；ESC 内部使用自己的转速观测器（仿真中直接读真实转速，
这是对 B 偏乐观的假设，见 README）。
"""
from __future__ import annotations

import math
import time

import numpy as np

from vehicle import Config, G, rotor_dof, spin_sign


class PIDPosition:
    """串级 PID 的位置外环；输出与 MPC 相同的世界系加速度指令。"""

    def __init__(self, cfg: Config, mass: float, thrust_max_total: float):
        self.cfg = cfg
        self.mass = mass
        self.kp, self.kd = cfg.pid_kp, cfg.pid_kd
        self.a_h = G * math.tan(math.radians(cfg.tilt_max_deg)) * cfg.tilt_cmd_margin
        self.a_z_min = max(-cfg.a_down_max, -G * 0.98)
        self.a_z_max = min(cfg.a_up_max, thrust_max_total / mass - G)

    def solve(self, p, v, ref_p, ref_v, ref_a):
        u = self.kp * (ref_p - p) + self.kd * (ref_v - v) + ref_a
        h = math.hypot(u[0], u[1])
        if h > self.a_h:
            u[0] *= self.a_h / h
            u[1] *= self.a_h / h
        u[2] = float(np.clip(u[2], self.a_z_min, self.a_z_max))
        return u, {"iters": 0, "residual": 0.0, "u_max": float(np.max(np.abs(u)))}


class ESCMotor:
    """DShot 油门 -> 一阶转速跟踪 + 物理力矩限幅；不含换向纹波。"""

    def __init__(self, cfg: Config, rotor_inertia: float,
                 delay_s: float = 0.002, lag_s: float = 0.005):
        self.cfg = cfg
        self.J = float(rotor_inertia)
        self.tau_s = max(float(lag_s), 1e-4)
        self.delay_steps = max(1, int(round(delay_s / cfg.physics_dt)))
        self.buf = [0.0] * self.delay_steps
        self.w_max = cfg.v_bus / max(cfg.k_e, 1e-9)
        self.w_max = min(self.w_max,
                         math.sqrt(cfg.tau_max / max(cfg.k_m, 1e-12)))
        if cfg.rpm_cap > 0:
            self.w_max = min(self.w_max, cfg.rpm_cap * 2.0 * math.pi / 60.0)
        self.tau = 0.0

    def reset(self):
        self.buf = [0.0] * self.delay_steps
        self.tau = 0.0

    def update(self, throttle: float, omega: float, dt: float, spin: float = 1.0) -> float:
        cfg = self.cfg
        self.buf.append(float(np.clip(throttle, 0.0, 1.0)))
        thr = self.buf.pop(0)
        w_des = self.w_max * thr * spin
        alpha = 1.0 - math.exp(-dt / self.tau_s)
        w_next = omega + (w_des - omega) * alpha
        tau_ff = self.J * (w_next - omega) / dt + cfg.k_m * omega * abs(omega)

        back_emf = cfg.k_e * abs(omega)
        tau_avail = cfg.tau_max
        if back_emf < cfg.v_bus:
            tau_avail = min(tau_avail, cfg.k_t * (cfg.v_bus - back_emf) / cfg.r_motor)
        else:
            tau_avail = 0.0
        self.tau = float(np.clip(tau_ff, -tau_avail, tau_avail))
        return self.tau


class ESCPIDController:
    inner = "esc"
    name = "pid"

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.pid = None
        self.esc = []
        self.a_cmd = np.zeros(3)
        self.thrust_cmd = np.zeros(4)
        self.esc_cmd = np.zeros(4)
        self.sat = 1.0
        self.gyro_f = np.zeros(3)
        self.mpc_ms = 0.0
        self.mpc_iters = 0

    def bind(self, vehicle):
        self.pid = PIDPosition(self.cfg, vehicle.mass, 4.0 * vehicle.thrust_max)
        self.esc = [ESCMotor(self.cfg, vehicle.rotor_inertia[i],
                             delay_s=self.cfg.esc_delay_s,
                             lag_s=self.cfg.esc_lag_s) for i in range(4)]

    def reset(self, vehicle):
        for esc in self.esc:
            esc.reset()
        self.a_cmd[:] = 0.0
        self.thrust_cmd[:] = 0.0
        self.esc_cmd[:] = 0.0
        self.sat = 1.0
        self.gyro_f[:] = 0.0
        self.mpc_ms = 0.0
        self.mpc_iters = 0

    def prepare(self, state, dt):
        p, v, R, omega = state
        if self.cfg.gyro_lpf_hz > 0.0:
            alpha = 1.0 - math.exp(-2.0 * math.pi * self.cfg.gyro_lpf_hz * dt)
            self.gyro_f += alpha * (omega - self.gyro_f)
            omega = self.gyro_f.copy()
        return (p, v, R, omega)

    def outer(self, vehicle, t, state):
        p, v, R, omega = state
        t0 = time.perf_counter()
        u, info = self.pid.solve(p, v, vehicle.ps[0], vehicle.vs[0], vehicle.As[0])
        self.mpc_ms = (time.perf_counter() - t0) * 1e3
        self.mpc_iters = 0
        self.a_cmd = np.asarray(u, dtype=float)

    def attitude(self, vehicle, t, state):
        thrusts, sat = vehicle.attitude_command(state, self.a_cmd)
        self.thrust_cmd = thrusts
        self.sat = sat
        t_full = self.cfg.k_f * vehicle.w_cap * vehicle.w_cap
        self.esc_cmd = np.sqrt(np.clip(thrusts, 0.0, t_full) / t_full)

    def inner_step(self, vehicle, state, dt):
        for i in range(4):
            w_true = float(vehicle.data.qvel[rotor_dof(vehicle.model, i)])
            vehicle.data.ctrl[i] = self.esc[i].update(
                self.esc_cmd[i], w_true, dt, spin_sign(i))
