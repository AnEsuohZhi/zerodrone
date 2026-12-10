"""
方案 A：FOC + 带约束 MPC。

本文件只包含 A 路线的控制算法：
  * 50 Hz 带约束 MPC（位置/速度双积分，盒约束，FISTA-QP）
  * 5 kHz FOC 等效转速/力矩内环（编码器量化 + 母线电压/电流限幅）
  * 1 kHz 姿态/混控使用 vehicle.py 中的共享 AttitudeController + Mixer

与方案 B 的唯一接口是 vehicle.Sim：
  bind(vehicle) / reset(vehicle) / outer(vehicle,t,state)
  attitude(vehicle,t,state) / inner_step(vehicle,state,dt)
"""
from __future__ import annotations

import math
import time

import numpy as np

from vehicle import Config, G, rotor_dof, solve_box_qp, spin_sign


class MPC:
    def __init__(self, cfg: Config, mass: float, thrust_max_total: float):
        self.cfg = cfg
        self.N = int(cfg.horizon)
        self.dt = float(cfg.mpc_dt)
        self.mass = float(mass)

        self.a_h = G * math.tan(math.radians(cfg.tilt_max_deg)) * cfg.tilt_cmd_margin
        self.a_z_min = max(-cfg.a_down_max, -G * 0.98)
        self.a_z_max = min(cfg.a_up_max, thrust_max_total / self.mass - G)

        A = np.eye(6)
        A[:3, 3:] = np.eye(3) * self.dt
        B = np.zeros((6, 3))
        B[:3, :] = np.eye(3) * (0.5 * self.dt * self.dt)
        B[3:, :] = np.eye(3) * self.dt
        self.A, self.B = A, B

        Phi = np.zeros((6 * self.N, 6))
        Gamma = np.zeros((6 * self.N, 3 * self.N))
        A_pow = [np.eye(6)]
        for _ in range(self.N):
            A_pow.append(A @ A_pow[-1])
        for k in range(self.N):
            Phi[6 * k:6 * k + 6, :] = A_pow[k + 1]
            for j in range(k + 1):
                Gamma[6 * k:6 * k + 6, 3 * j:3 * j + 3] = A_pow[k - j] @ B
        self.Phi, self.Gamma = Phi, Gamma

        Q = np.diag([cfg.q_pos] * 3 + [cfg.q_vel] * 3)
        Qf = cfg.q_terminal * Q
        qbar = np.tile(np.diag(Q), self.N)
        qbar[-6:] = np.diag(Qf)
        self.qbar = qbar
        self.R = float(cfg.r_acc)
        self.H = Gamma.T @ (qbar[:, None] * Gamma) + self.R * np.eye(3 * self.N)
        self.step = 1.0 / max(float(np.linalg.eigvalsh(self.H)[-1]), 1e-9)
        self.lo = np.tile([-self.a_h, -self.a_h, self.a_z_min], self.N)
        self.hi = np.tile([self.a_h, self.a_h, self.a_z_max], self.N)
        self.warm = np.zeros(3 * self.N)

    def reset(self):
        self.warm[:] = 0.0

    def solve(self, p, v, ps, vs, As):
        x0 = np.concatenate([np.asarray(p, float), np.asarray(v, float)])
        Xref = np.empty(6 * self.N)
        Xref[0::6], Xref[1::6], Xref[2::6] = ps[:, 0], ps[:, 1], ps[:, 2]
        Xref[3::6], Xref[4::6], Xref[5::6] = vs[:, 0], vs[:, 1], vs[:, 2]
        Uref = np.asarray(As, float).reshape(3 * self.N)
        f = self.Gamma.T @ (self.qbar * (self.Phi @ x0 - Xref)) - self.R * Uref
        U, info = solve_box_qp(self.H, f, self.lo, self.hi, self.warm,
                               iters=self.cfg.mpc_iters, step=self.step)
        self.warm = np.concatenate([U[3:], U[-3:]])
        u = U[:3].copy()
        info["u_max"] = float(np.max(np.abs(u)))
        return u, info


class MotorLoop:
    """FOC 转速/力矩内环：编码器测速 -> 速度 PI -> 力矩/电压限幅 -> 一阶电流环滞后。"""

    def __init__(self, cfg: Config, rotor_inertia: float):
        self.cfg = cfg
        self.J = float(rotor_inertia)
        self.reset()

    def reset(self):
        self.integ = 0.0
        self.tau = 0.0

    def thrust_max(self) -> float:
        w_max = self.cfg.v_bus / max(self.cfg.k_e, 1e-9)
        return self.cfg.k_f * w_max * w_max

    def update(self, thrust_cmd: float, omega: float, dt: float, spin: float = 1.0) -> float:
        cfg = self.cfg
        w_max = cfg.v_bus / max(cfg.k_e, 1e-9)
        if cfg.rpm_cap > 0:
            w_max = min(w_max, cfg.rpm_cap * 2.0 * math.pi / 60.0)
        w_des = math.sqrt(max(0.0, min(thrust_cmd, cfg.k_f * w_max * w_max)) / cfg.k_f) * spin
        err = w_des - omega
        self.integ += cfg.speed_ki * err * dt
        self.integ = float(np.clip(self.integ, -cfg.tau_max, cfg.tau_max))
        tau_ff = spin * cfg.k_m * w_des * w_des
        tau_cmd = tau_ff + cfg.speed_kp * err + self.integ

        back_emf = cfg.k_e * abs(omega)
        tau_avail = cfg.tau_max
        if back_emf < cfg.v_bus:
            tau_avail = min(tau_avail, cfg.k_t * (cfg.v_bus - back_emf) / cfg.r_motor)
        else:
            tau_avail = 0.0
        tau_cmd = float(np.clip(tau_cmd, -tau_avail, tau_avail))

        alpha = 1.0 - math.exp(-dt / max(cfg.tau_lag, 1e-9))
        self.tau += (tau_cmd - self.tau) * alpha
        return self.tau


class Encoder:
    """12-bit 电感编码器测速：位置量化 + 一阶低通。"""

    def __init__(self, cfg: Config):
        self.step = 2.0 * math.pi / (1 << int(cfg.encoder_bits))
        self.tau = float(cfg.speed_lpf)
        self.prev = None
        self.w = 0.0

    def reset(self):
        self.prev = None
        self.w = 0.0

    def update(self, q: float, dt: float) -> float:
        qq = round(q / self.step) * self.step
        if self.prev is None:
            self.prev = qq
            return self.w
        dq = qq - self.prev
        dq = (dq + math.pi) % (2.0 * math.pi) - math.pi
        self.prev = qq
        raw = dq / dt
        alpha = 1.0 - math.exp(-dt / max(self.tau, 1e-9))
        self.w += alpha * (raw - self.w)
        return self.w


class FOCMPCController:
    inner = "foc"
    name = "mpc"

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.mpc = None
        self.motors = []
        self.encoders = []
        self.a_cmd = np.zeros(3)
        self.thrust_cmd = np.zeros(4)
        self.sat = 1.0
        self.mpc_ms = 0.0
        self.mpc_iters = 0

    def bind(self, vehicle):
        self.mpc = MPC(self.cfg, vehicle.mass, 4.0 * vehicle.thrust_max)
        self.motors = [MotorLoop(self.cfg, vehicle.rotor_inertia[i]) for i in range(4)]
        self.encoders = [Encoder(self.cfg) for _ in range(4)]

    def reset(self, vehicle):
        self.mpc.reset()
        for motor in self.motors:
            motor.reset()
        for enc in self.encoders:
            enc.reset()
        self.a_cmd[:] = 0.0
        self.thrust_cmd[:] = 0.0
        self.sat = 1.0
        self.mpc_ms = 0.0
        self.mpc_iters = 0

    def prepare(self, state, dt):
        return state

    def outer(self, vehicle, t, state):
        p, v, R, omega = state
        t0 = time.perf_counter()
        u, info = self.mpc.solve(p, v, vehicle.ps, vehicle.vs, vehicle.As)
        self.mpc_ms = (time.perf_counter() - t0) * 1e3
        self.mpc_iters = int(info["iters"])
        self.a_cmd = np.asarray(u, dtype=float)

    def attitude(self, vehicle, t, state):
        thrusts, sat = vehicle.attitude_command(state, self.a_cmd)
        self.thrust_cmd = thrusts
        self.sat = sat

    def inner_step(self, vehicle, state, dt):
        for i in range(4):
            w_meas = self.encoders[i].update(vehicle.data.qpos[vehicle.joint_qadr[i]], dt)
            vehicle.data.ctrl[i] = self.motors[i].update(
                self.thrust_cmd[i], w_meas, dt, spin_sign(i))
