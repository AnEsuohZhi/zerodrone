"""
110mm 四旋翼闭环仿真：带约束 MPC（位置外环）→ 姿态/混控（1 kHz）
→ FOC 转速/力矩内环（5 kHz）→ MuJoCo 刚体+气动模型。

运行：
    $env:MUJOCO_GL='disable'
    py -3 sim/mpc_foc_sim.py --scenario all

设计约定：
  * 所有物理量使用 SI：m, m/s, rad, rad/s, N, N*m, A, V, s。
  * 控制器只读取“传感器”接口（姿态、角速度、位置、速度），不碰 qpos 内部布局。
  * 气动推力 T = k_f*w*|w|，阻力矩 Q = k_m*w*|w|，由转子实际转速产生，
    因此内环的转矩限幅、母线电压回落和转子惯量都会真实影响响应。
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

# Windows 上系统环境变量可能是 egl（无 GPU/无 X），必须在 import mujoco 之前覆盖。
# 用户显式设为 glfw 时不改动，便于以后录制视频。
if os.name == "nt" and os.environ.get("MUJOCO_GL", "").lower() in ("", "egl"):
    os.environ["MUJOCO_GL"] = "disable"

import mujoco
import numpy as np

G = 9.81
SIM_DIR = Path(__file__).resolve().parent
XML_PATH = SIM_DIR / "drone_110mm.xml"
OUT_DIR = SIM_DIR / "out"

k_f_default = 1.5e-7      # N/(rad/s)^2
k_m_default = 2.0e-9      # N*m/(rad/s)^2
SPIN = (-1.0, 1.0, -1.0, 1.0)   # m0 右前 CW, m1 右后 CCW, m2 左后 CW, m3 左前 CCW


def spin_sign(i: int) -> float:
    return SPIN[i]


# ----------------------------------------------------------------------------
# 模型与几何
# ----------------------------------------------------------------------------
def load_model(path: Optional[str] = None):
    model = mujoco.MjModel.from_xml_path(str(path or XML_PATH))
    data = mujoco.MjData(model)
    return model, data


def body_id(model, name: str) -> int:
    return mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, name)


def rotor_dof(model, i: int) -> int:
    jid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, f"rotor{i}_joint")
    return int(model.jnt_dofadr[jid])


def total_mass(model) -> float:
    return float(np.sum(model.body_mass))


def system_com(model, data) -> np.ndarray:
    m = total_mass(model)
    return sum(model.body_mass[i] * data.xipos[i] for i in range(model.nbody)) / m


def rotor_xy(model, data) -> np.ndarray:
    com = system_com(model, data)
    return np.array([[*(data.xpos[body_id(model, f"rotor{i}")][:2] - com[:2])]
                     for i in range(4)])


def hover_trim(model, data, k_f: float = k_f_default, k_m: float = k_m_default):
    """求悬停所需四路推力与带符号转速（含 COM 偏置的配平）。"""
    mujoco.mj_forward(model, data)
    m = total_mass(model)
    pos = rotor_xy(model, data)
    c = k_m / k_f
    M = np.array([
        [1.0, 1.0, 1.0, 1.0],
        [pos[0, 1], pos[1, 1], pos[2, 1], pos[3, 1]],
        [-pos[0, 0], -pos[1, 0], -pos[2, 0], -pos[3, 0]],
        [-SPIN[0] * c, -SPIN[1] * c, -SPIN[2] * c, -SPIN[3] * c],
    ])
    thrusts = np.linalg.solve(M, np.array([m * G, 0.0, 0.0, 0.0]))
    omegas = np.sqrt(np.clip(thrusts, 0.0, None) / k_f) * np.array(SPIN)
    return np.clip(thrusts, 0.0, None), omegas


def apply_aero(model, data, k_f: float = k_f_default, k_m: float = k_m_default) -> None:
    """把当前转子转速变成推力/阻力矩；作用在每个 rotor body 上（含力臂）。"""
    data.xfrc_applied[:] = 0.0
    for i in range(4):
        rb = body_id(model, f"rotor{i}")
        w = float(data.qvel[rotor_dof(model, i)])
        R = data.xmat[rb].reshape(3, 3)
        z = R[:, 2]
        thrust = k_f * w * w          # 推力与转向无关，恒为正
        data.xfrc_applied[rb, :3] += z * thrust
        data.xfrc_applied[rb, 3:] += -k_m * w * abs(w) * z


def rot_x(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=float)


def quat_to_mat(q: np.ndarray) -> np.ndarray:
    w, x, y, z = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ])


def euler_from_mat(R: np.ndarray) -> np.ndarray:
    roll = math.atan2(R[2, 1], R[2, 2])
    pitch = math.asin(max(-1.0, min(1.0, -R[2, 0])))
    yaw = math.atan2(R[1, 0], R[0, 0])
    return np.array([roll, pitch, yaw])


def vee(S: np.ndarray) -> np.ndarray:
    return np.array([S[2, 1] - S[1, 2], S[0, 2] - S[2, 0], S[1, 0] - S[0, 1]]) * 0.5


# ----------------------------------------------------------------------------
# 参数
# ----------------------------------------------------------------------------
@dataclass
class Config:
    # 气动
    k_f: float = k_f_default
    k_m: float = k_m_default
    # 电机 / FOC（2S 450mAh 基准；3S 把 v_bus 改 12.6）
    v_bus: float = 8.4
    r_motor: float = 0.22
    k_e: float = 0.0026
    k_t: float = 0.0025
    i_max: float = 12.0
    tau_max: float = 0.030
    tau_lag: float = 1.5e-4
    speed_kp: float = 1.5e-4
    speed_ki: float = 0.02
    rpm_cap: float = 0.0            # 0 = 不限
    encoder_bits: int = 12
    speed_lpf: float = 4e-4
    # 方案 B：无感电调（DShot）+ 串级 PID
    esc_delay_s: float = 0.002
    esc_lag_s: float = 0.003
    gyro_lpf_hz: float = 0.0        # 0 = 不额外滤波（方案 A）
    pid_kp: float = 5.0
    pid_kd: float = 4.0
    # 功耗估算
    i0: float = 0.15                # A，每电机空载电流
    drive_eff: float = 0.97         # 驱动级效率（A/B 取同一值，避免不公平）
    # 姿态/混控
    att_kp: float = 0.020
    att_kd: float = 0.0020
    att_ki: float = 0.010
    att_integ_max: float = 0.6      # rad*s，对应最大配平力矩 ki*integ
    tau_body_max: float = 0.10
    mixer_headroom: float = 0.95
    # MPC
    mpc_dt: float = 0.02
    horizon: int = 20
    q_pos: float = 6.0
    q_vel: float = 1.0
    q_terminal: float = 8.0
    r_acc: float = 0.05
    tilt_max_deg: float = 35.0
    tilt_cmd_margin: float = 0.90   # MPC/PID 的加速度指令留 10% 姿态跟踪裕量
    a_up_max: float = 12.0
    a_down_max: float = 6.0
    mpc_iters: int = 220
    # 参考滤波器
    ref_wn: float = 4.0
    ref_zeta: float = 1.0
    ref_a_max: float = 2.0
    ref_v_max: float = 1.0
    # 传感
    gyro_noise: float = 0.004
    accel_noise: float = 0.05
    ctrl_delay_steps: int = 5
    seed: int = 0
    # 仿真
    duration: float = 12.0
    log_dt: float = 0.001
    physics_dt: float = 2e-4


# ----------------------------------------------------------------------------
# 盒约束 QP：min 1/2 u'Hu + f'u, s.t. lo <= u <= hi
# 用 FISTA + 梯度重启，便于后续 1:1 移植到 C（无第三方求解器）
# ----------------------------------------------------------------------------
def solve_box_qp(H, f, lo, hi, U0=None, iters: int = 220,
                 step: Optional[float] = None, tol: float = 1e-6):
    n = f.size
    lo = np.asarray(lo, dtype=float)
    hi = np.asarray(hi, dtype=float)
    if step is None:
        lam = float(np.linalg.eigvalsh(H)[-1])
        step = 1.0 / max(lam, 1e-9)
    U = np.clip(np.zeros(n) if U0 is None else U0, lo, hi).astype(float)
    Y = U.copy()
    t = 1.0
    res = np.inf
    it = 0
    for it in range(1, iters + 1):
        grad = H @ Y + f
        U_new = np.clip(Y - step * grad, lo, hi)
        t_new = 0.5 * (1.0 + math.sqrt(1.0 + 4.0 * t * t))
        Y_new = U_new + ((t - 1.0) / t_new) * (U_new - U)
        # 梯度重启，抑制 FISTA 在强约束处的振荡
        if float((Y - U_new) @ (U_new - U)) > 0.0:
            t_new = 1.0
            Y_new = U_new.copy()
        res = float(np.max(np.abs(Y_new - np.clip(Y_new - step * (H @ Y_new + f), lo, hi))))
        U, Y, t = U_new, Y_new, t_new
        if res < tol:
            break
    return U, {"iters": it, "residual": res, "step": step}


# ----------------------------------------------------------------------------
# 混控：总推力 + 三轴力矩 -> 四路推力（带饱和优先保持总推力）
# ----------------------------------------------------------------------------
class Mixer:
    def __init__(self, rotor_pos: np.ndarray, thrust_max: float,
                 k_f: float = k_f_default, k_m: float = k_m_default):
        self.pos = np.asarray(rotor_pos, dtype=float)
        self.thrust_max = float(thrust_max)
        c = k_m / k_f
        self.wrench_matrix = np.array([
            [1.0, 1.0, 1.0, 1.0],
            [self.pos[0, 1], self.pos[1, 1], self.pos[2, 1], self.pos[3, 1]],
            [-self.pos[0, 0], -self.pos[1, 0], -self.pos[2, 0], -self.pos[3, 0]],
            [-SPIN[0] * c, -SPIN[1] * c, -SPIN[2] * c, -SPIN[3] * c],
        ])
        self._torque_map = np.linalg.inv(self.wrench_matrix)[:, 1:]

    @classmethod
    def from_model(cls, model, data, k_f=k_f_default, k_m=k_m_default,
                   thrust_max: float = 1.5):
        return cls(rotor_xy(model, data), thrust_max, k_f, k_m)

    def mix(self, thrust: float, torque: np.ndarray):
        thrust = float(np.clip(thrust, 0.0, 4.0 * self.thrust_max))
        base = thrust / 4.0
        d = self._torque_map @ np.asarray(torque, dtype=float)
        s_max = 1.0
        for i in range(4):
            if d[i] > 1e-12:
                s_max = min(s_max, max(0.0, (self.thrust_max - base) / d[i]))
            elif d[i] < -1e-12:
                s_max = min(s_max, max(0.0, (0.0 - base) / d[i]))
        s = float(np.clip(s_max, 0.0, 1.0))
        thrusts = np.clip(base + s * d, 0.0, self.thrust_max)
        wrench = self.wrench_matrix @ thrusts
        return thrusts, wrench, s


# ----------------------------------------------------------------------------
# 姿态控制器：推力矢量 + 偏航角 -> 总推力 + 机体力矩
# ----------------------------------------------------------------------------
class AttitudeController:
    def __init__(self, cfg: Config):
        self.kp = cfg.att_kp
        self.kd = cfg.att_kd
        self.ki = cfg.att_ki
        self.integ_max = cfg.att_integ_max
        self.tau_max = cfg.tau_body_max
        self.integ = np.zeros(3)

    def reset(self):
        self.integ[:] = 0.0

    @staticmethod
    def desired_rotation(f_d: np.ndarray, yaw: float) -> np.ndarray:
        n = np.linalg.norm(f_d)
        b3 = np.array([0.0, 0.0, 1.0]) if n < 1e-9 else f_d / n
        h = np.array([math.cos(yaw), math.sin(yaw), 0.0])
        b1 = h - float(h @ b3) * b3
        if np.linalg.norm(b1) < 1e-6:
            h = np.array([1.0, 0.0, 0.0])
            b1 = h - float(h @ b3) * b3
        b1 = b1 / max(np.linalg.norm(b1), 1e-9)
        b2 = np.cross(b3, b1)
        return np.column_stack((b1, b2, b3))

    def compute(self, R: np.ndarray, omega: np.ndarray,
                f_d: np.ndarray, yaw: float = 0.0, dt: float = 1e-3):
        Rd = self.desired_rotation(f_d, yaw)
        eR = 0.5 * vee(Rd.T @ R - R.T @ Rd)
        tau_pd = -self.kp * eR - self.kd * np.asarray(omega, dtype=float)
        # 积分项配平 COM 偏置/电机安装误差造成的常值力矩；
        # 没有它，PD 必须靠一个稳态倾角产生配平力矩，会带来持续侧向加速度。
        # 仅在线性区积分，避免大机动/饱和时把积分器打满。
        if float(np.max(np.abs(tau_pd))) < 0.9 * self.tau_max:
            self.integ += eR * dt
            self.integ = np.clip(self.integ, -self.integ_max, self.integ_max)
        tau = np.clip(tau_pd - self.ki * self.integ, -self.tau_max, self.tau_max)
        thrust = max(0.0, float(np.asarray(f_d) @ R[:, 2]))
        return thrust, tau


# ----------------------------------------------------------------------------
# FOC 转速/力矩内环
# ----------------------------------------------------------------------------
class MotorLoop:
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


class ESCMotor:
    """方案 B 的无感电调抽象：DShot 油门 → 一阶转速跟踪 + 物理力矩限幅。

    真实 AM32/Bluejay 用反电动势过零换向，没有编码器和相电流环。
    系统级对标里不模拟换向纹波，只保留三个会显著影响响应的因素：
      1. 2 ms DShot 传输延迟；
      2. 电调内部转速环的有限带宽（默认 5 ms 时间常数）；
      3. 母线电压/电流决定的实际可用力矩（与 FOC 相同的物理上限）。
    这样 B 是“正常调好的成熟电调”，而不是被 PI 参数拖累的稻草人。
    """

    def __init__(self, cfg: Config, rotor_inertia: float,
                 delay_s: float = 0.002, lag_s: float = 0.005):
        self.cfg = cfg
        self.J = float(rotor_inertia)
        self.tau_s = max(float(lag_s), 1e-4)
        self.delay_steps = max(1, int(round(delay_s / cfg.physics_dt)))
        self.buf = deque([0.0] * self.delay_steps, maxlen=self.delay_steps)
        self.w_max = cfg.v_bus / max(cfg.k_e, 1e-9)
        if cfg.rpm_cap > 0:
            self.w_max = min(self.w_max, cfg.rpm_cap * 2.0 * math.pi / 60.0)
        self.tau = 0.0

    def reset(self):
        self.buf = deque([0.0] * self.delay_steps, maxlen=self.delay_steps)
        self.tau = 0.0

    def update(self, throttle: float, omega: float, dt: float, spin: float = 1.0) -> float:
        cfg = self.cfg
        self.buf.append(float(np.clip(throttle, 0.0, 1.0)))
        thr = float(self.buf[0])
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


# ----------------------------------------------------------------------------
# 参考轨迹
# ----------------------------------------------------------------------------
class SetpointFilter:
    """二阶限幅设定值滤波器：把阶跃目标变成速度/加速度有界的平滑参考。"""

    def __init__(self, cfg: Config, p0: np.ndarray):
        self.cfg = cfg
        self.p = np.asarray(p0, dtype=float).copy()
        self.v = np.zeros(3)
        self.a = np.zeros(3)
        self.target = self.p.copy()

    def set_target(self, target: np.ndarray):
        self.target = np.asarray(target, dtype=float).copy()

    def reset(self, p0: np.ndarray):
        self.p = np.asarray(p0, dtype=float).copy()
        self.v[:] = 0.0
        self.a[:] = 0.0
        self.target = self.p.copy()

    def update(self, dt: float):
        cfg = self.cfg
        a_cmd = cfg.ref_wn ** 2 * (self.target - self.p) - 2.0 * cfg.ref_zeta * cfg.ref_wn * self.v
        n = np.linalg.norm(a_cmd)
        if n > cfg.ref_a_max:
            a_cmd *= cfg.ref_a_max / n
        v_new = self.v + a_cmd * dt
        nv = np.linalg.norm(v_new)
        if nv > cfg.ref_v_max:
            v_new *= cfg.ref_v_max / nv
        self.a = (v_new - self.v) / max(dt, 1e-9)
        self.p = self.p + v_new * dt
        self.v = v_new

    def predict(self, dt: float, n: int):
        cfg = self.cfg
        p, v = self.p.copy(), self.v.copy()
        ps = np.empty((n, 3))
        vs = np.empty((n, 3))
        As = np.empty((n, 3))
        for k in range(n):
            a_cmd = cfg.ref_wn ** 2 * (self.target - p) - 2.0 * cfg.ref_zeta * cfg.ref_wn * v
            na = np.linalg.norm(a_cmd)
            if na > cfg.ref_a_max:
                a_cmd *= cfg.ref_a_max / na
            v_new = v + a_cmd * dt
            nv = np.linalg.norm(v_new)
            if nv > cfg.ref_v_max:
                v_new *= cfg.ref_v_max / nv
            a = (v_new - v) / max(dt, 1e-9)
            p = p + v_new * dt
            v = v_new
            ps[k], vs[k], As[k] = p, v, a
        return ps, vs, As


class CircleTrajectory:
    """水平圆 + 高度正弦，用于轨迹跟踪验证。"""

    def __init__(self, center=(0.0, 0.0, 1.0), radius=0.4, period=8.0, z_amp=0.08):
        self.center = np.asarray(center, dtype=float)
        self.radius = float(radius)
        self.w = 2.0 * math.pi / float(period)
        self.z_amp = float(z_amp)

    def sample(self, t: float):
        w, r, c = self.w, self.radius, self.center
        p = c + np.array([r * math.cos(w * t), r * math.sin(w * t),
                          self.z_amp * math.sin(2.0 * w * t)])
        v = np.array([-r * w * math.sin(w * t), r * w * math.cos(w * t),
                      2.0 * self.z_amp * w * math.cos(2.0 * w * t)])
        a = np.array([-r * w * w * math.cos(w * t), -r * w * w * math.sin(w * t),
                      -4.0 * self.z_amp * w * w * math.sin(2.0 * w * t)])
        return p, v, a

    def predict(self, t: float, dt: float, n: int):
        ps = np.empty((n, 3))
        vs = np.empty((n, 3))
        As = np.empty((n, 3))
        for k in range(n):
            ps[k], vs[k], As[k] = self.sample(t + (k + 1) * dt)
        return ps, vs, As


# ----------------------------------------------------------------------------
# 带约束 MPC（位置/速度双积分，盒约束）
# ----------------------------------------------------------------------------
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


class PIDPosition:
    """同约束下的 PD 位置控制器，作为 MPC 抗扰对比基线。"""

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


# ----------------------------------------------------------------------------
# 编码器测速（量化 + 一阶低通）
# ----------------------------------------------------------------------------
class Encoder:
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


# ----------------------------------------------------------------------------
# 闭环仿真
# ----------------------------------------------------------------------------
SCENARIO_META = {
    "hover": (10.0, "mpc"),
    "step": (12.0, "mpc"),
    "track": (16.0, "mpc"),
    "disturb": (12.0, "mpc"),
    "disturb_pid": (12.0, "pid"),
}


class Sim:
    def __init__(self, cfg: Optional[Config] = None, arm_mm: Optional[float] = None,
                 inner: str = "foc", controller: Optional[str] = None):
        if inner not in ("foc", "esc"):
            raise ValueError(f"unknown inner loop: {inner}")
        self.cfg = cfg or Config()
        self.inner = inner
        self.controller_override = controller
        self.dt = self.cfg.physics_dt
        self.model, self.data = load_model()
        self.model.opt.timestep = self.cfg.physics_dt
        if arm_mm is not None:
            self.set_arm_length(arm_mm)
        mujoco.mj_forward(self.model, self.data)

        self.mass = total_mass(self.model)
        self.rotor_xy = rotor_xy(self.model, self.data)
        self.frame_id = body_id(self.model, "frame")
        self.rotor_ids = [body_id(self.model, f"rotor{i}") for i in range(4)]
        self.joint_qadr = [
            int(self.model.jnt_qposadr[
                mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_JOINT, f"rotor{i}_joint")])
            for i in range(4)
        ]

        w_cap = self.cfg.v_bus / max(self.cfg.k_e, 1e-9)
        if self.cfg.rpm_cap > 0:
            w_cap = min(w_cap, self.cfg.rpm_cap * 2.0 * math.pi / 60.0)
        self.w_cap = w_cap
        # 留 10% 转速裕量 + 5% 混控裕量，避免 MPC 把不可达推力当成可达
        self.thrust_max = self.cfg.k_f * (0.90 * w_cap) ** 2
        self.mixer = Mixer(self.rotor_xy, self.thrust_max, self.cfg.k_f, self.cfg.k_m)
        self.att = AttitudeController(self.cfg)

        M = np.zeros((self.model.nv, self.model.nv))
        mujoco.mj_fullM(self.model, M, self.data.qM)
        self.rotor_inertia = [
            float(M[rotor_dof(self.model, i), rotor_dof(self.model, i)]) for i in range(4)
        ]
        self.motors = [MotorLoop(self.cfg, self.rotor_inertia[i]) for i in range(4)]
        self.esc = ([ESCMotor(self.cfg, self.rotor_inertia[i],
                              delay_s=self.cfg.esc_delay_s,
                              lag_s=self.cfg.esc_lag_s) for i in range(4)]
                    if inner == "esc" else [])
        self.encoders = ([Encoder(self.cfg) for _ in range(4)]
                         if inner == "foc" else [])
        self.esc_cmd = np.zeros(4)
        self.gyro_f = np.zeros(3)

        self.mpc = MPC(self.cfg, self.mass, 4.0 * self.thrust_max)
        self.pid = PIDPosition(self.cfg, self.mass, 4.0 * self.thrust_max)

        self.sensor = {}
        for name in ("quat", "gyro", "accel", "pos", "vel"):
            sid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_SENSOR, name)
            self.sensor[name] = (int(self.model.sensor_adr[sid]),
                                 int(self.model.sensor_dim[sid]))
        self.rng = np.random.default_rng(self.cfg.seed)
        self.state_hist = deque(maxlen=max(1, self.cfg.ctrl_delay_steps + 1))
        self.thrust_cmd = np.zeros(4)
        self.a_cmd = np.zeros(3)
        self.ref_p = np.zeros(3)
        self.ref_v = np.zeros(3)
        self.sat = 1.0
        self.mpc_ms = 0.0
        self.mpc_iters = 0

    def set_arm_length(self, arm_mm: float):
        # arm_mm 为对角轴距（对角电机中心距），X 布局电机坐标 a = 轴距/(2*sqrt(2))
        a = arm_mm * 1e-3 / (2.0 * math.sqrt(2.0))
        offsets = [(1, -1), (-1, -1), (-1, 1), (1, 1)]
        for i, (sx, sy) in enumerate(offsets):
            self.model.body_pos[body_id(self.model, f"motor{i}")] = [sx * a, sy * a, 0.005]
        mujoco.mj_forward(self.model, self.data)

    def _sense(self):
        p = self.data.sensordata[self.sensor["pos"][0]:self.sensor["pos"][0] + 3].copy()
        v = self.data.sensordata[self.sensor["vel"][0]:self.sensor["vel"][0] + 3].copy()
        q = self.data.sensordata[self.sensor["quat"][0]:self.sensor["quat"][0] + 4].copy()
        q /= max(np.linalg.norm(q), 1e-9)
        gyro = self.data.sensordata[self.sensor["gyro"][0]:self.sensor["gyro"][0] + 3].copy()
        gyro += self.rng.normal(0.0, self.cfg.gyro_noise, 3)
        if self.inner == "esc" and self.cfg.gyro_lpf_hz > 0.0:
            alpha = 1.0 - math.exp(-2.0 * math.pi * self.cfg.gyro_lpf_hz * self.dt)
            self.gyro_f += alpha * (gyro - self.gyro_f)
            gyro = self.gyro_f.copy()
        state = (p, v, quat_to_mat(q), gyro)
        self.state_hist.append(state)
        return self.state_hist[0] if len(self.state_hist) == self.state_hist.maxlen else state

    def reset(self, scenario: str):
        cfg = self.cfg
        self.dt = cfg.physics_dt
        mujoco.mj_resetData(self.model, self.data)
        self.model.opt.timestep = cfg.physics_dt

        if scenario == "track":
            self.traj = CircleTrajectory()
            p0 = self.traj.sample(0.0)[0]
            self.ref = None
        else:
            self.traj = None
            z0 = 0.5 if scenario == "hover" else 1.0
            p0 = np.array([0.0, 0.0, z0])
            self.ref = SetpointFilter(cfg, p0)
            self.ref.set_target(np.array([0.0, 0.0, 1.0]))

        self.start_p = p0.copy()
        self.data.qpos[:] = 0.0
        self.data.qpos[:3] = p0
        self.data.qpos[3] = 1.0
        self.data.qvel[:] = 0.0
        self.data.ctrl[:] = 0.0
        self.data.xfrc_applied[:] = 0.0
        mujoco.mj_forward(self.model, self.data)

        for enc in self.encoders:
            enc.reset()
        for motor in self.motors:
            motor.reset()
        for esc in self.esc:
            esc.reset()
        self.esc_cmd[:] = 0.0
        self.gyro_f[:] = 0.0
        self.att.reset()
        self.mpc.reset()
        self.thrust_cmd[:] = 0.0
        self.a_cmd[:] = 0.0
        self.sat = 1.0
        self.mpc_ms = 0.0
        self.mpc_iters = 0
        self.step_issued = False

        self.state_hist.clear()
        state = self._sense()
        for _ in range(self.state_hist.maxlen):
            self.state_hist.append(state)
        delay = max(1, cfg.ctrl_delay_steps + 1)
        self.att_every = max(1, int(round(1e-3 / cfg.physics_dt)))
        self.mpc_every = max(1, int(round(cfg.mpc_dt / cfg.physics_dt)))
        self.log_every = max(1, int(round(cfg.log_dt / cfg.physics_dt)))
        self.dt = cfg.physics_dt
        self.t = 0.0
        self.scenario = scenario
        self.controller = (self.controller_override
                           or SCENARIO_META.get(scenario, (cfg.duration, "mpc"))[1])
        self.wind = (4.0, 0.30, np.array([0.8, 0.0, 0.0])) if scenario.startswith("disturb") else None
        self.duration = SCENARIO_META.get(scenario, (cfg.duration, "mpc"))[0]
        if cfg.duration and scenario not in SCENARIO_META:
            self.duration = cfg.duration

    def _outer_control(self, t: float, state):
        p, v, R, omega = state
        cfg = self.cfg
        if self.scenario == "step" and t >= 3.0 and not self.step_issued:
            self.ref.set_target(np.array([0.4, 0.0, 1.0]))
            self.step_issued = True

        if self.traj is not None:
            ps, vs, As = self.traj.predict(t, cfg.mpc_dt, self.mpc.N)
            self.ref_p = self.traj.sample(t)[0]
        else:
            self.ref.update(cfg.mpc_dt)
            ps, vs, As = self.ref.predict(cfg.mpc_dt, self.mpc.N)
            self.ref_p = self.ref.p.copy()

        self.ref_v = np.asarray(vs[0], dtype=float).copy()
        t0 = time.perf_counter()
        if self.controller == "pid":
            u, info = self.pid.solve(p, v, ps[0], vs[0], As[0])
        else:
            u, info = self.mpc.solve(p, v, ps, vs, As)
        self.mpc_ms = (time.perf_counter() - t0) * 1e3
        self.mpc_iters = int(info["iters"])
        self.a_cmd = np.asarray(u, dtype=float)

    def _attitude_control(self, state):
        p, v, R, omega = state
        f_d = self.mass * (self.a_cmd + np.array([0.0, 0.0, G]))
        n = np.linalg.norm(f_d)
        n_min = 0.15 * self.mass * G
        n_max = 4.0 * self.thrust_max
        if n < 1e-9:
            f_d = np.array([0.0, 0.0, n_min])
        elif n < n_min:
            f_d *= n_min / n
        elif n > n_max:
            f_d *= n_max / n
        thrust, tau = self.att.compute(R, omega, f_d, 0.0, self.att_every * self.dt)
        thrusts, wrench, sat = self.mixer.mix(thrust, tau)
        self.thrust_cmd = thrusts
        self.sat = sat
        self.wrench = wrench
        if self.inner == "esc":
            # DShot 油门是占空比：稳态转速 ~ throttle*w_max，推力 ~ throttle^2
            t_full = self.cfg.k_f * self.w_cap * self.w_cap
            self.esc_cmd = np.sqrt(np.clip(thrusts, 0.0, t_full) / t_full)

    def _electrical_power(self) -> float:
        cfg = self.cfg
        power = 0.0
        for i in range(4):
            w = float(self.data.qvel[rotor_dof(self.model, i)])
            tau = float(self.data.ctrl[i])
            current = abs(tau) / max(cfg.k_t, 1e-9) + cfg.i0
            power += (max(0.0, tau * w) + current * current * cfg.r_motor
                      + cfg.v_bus * cfg.i0)
        return power / max(cfg.drive_eff, 1e-9)

    def run(self, scenario: str = "hover", duration: Optional[float] = None):
        cfg = self.cfg
        self.reset(scenario)
        duration = float(duration or self.duration)
        n = int(duration / self.dt)
        log = {k: [] for k in (
            "t", "p", "v", "quat", "euler", "omega", "ref_p", "ref_v", "a_cmd",
            "thrust_cmd", "thrust_actual", "tau", "rotor_w", "tilt_deg", "sat",
            "mpc_ms", "mpc_iters", "wind", "throttle", "power_w")}
        quat = np.zeros(4)
        for k in range(n):
            t = k * self.dt
            state = self._sense()
            p, v, R, omega = state

            if k % self.mpc_every == 0:
                self._outer_control(t, state)
            if k % self.att_every == 0:
                self._attitude_control(state)

            if self.inner == "esc":
                for i in range(4):
                    w_true = float(self.data.qvel[rotor_dof(self.model, i)])
                    self.data.ctrl[i] = self.esc[i].update(
                        self.esc_cmd[i], w_true, self.dt, spin_sign(i))
            else:
                for i in range(4):
                    w_meas = self.encoders[i].update(
                        self.data.qpos[self.joint_qadr[i]], self.dt)
                    self.data.ctrl[i] = self.motors[i].update(
                        self.thrust_cmd[i], w_meas, self.dt, spin_sign(i))

            power_w = self._electrical_power()
            apply_aero(self.model, self.data, cfg.k_f, cfg.k_m)
            wind_now = np.zeros(3)
            if self.wind is not None:
                t0, wdur, wf = self.wind
                if t0 <= t < t0 + wdur:
                    wind_now = wf
                    self.data.xfrc_applied[self.frame_id, :3] += wf
            mujoco.mj_step(self.model, self.data)

            if k % self.log_every == 0:
                q = self.data.qpos[3:7].copy()
                R_true = quat_to_mat(q / max(np.linalg.norm(q), 1e-9))
                rot_w = np.array([self.data.qvel[rotor_dof(self.model, i)] for i in range(4)])
                log["t"].append(t)
                log["p"].append(p.copy())
                log["v"].append(v.copy())
                log["quat"].append(q)
                log["euler"].append(euler_from_mat(R_true))
                log["omega"].append(omega.copy())
                log["ref_p"].append(self.ref_p.copy())
                log["ref_v"].append(self.ref_v.copy())
                log["a_cmd"].append(self.a_cmd.copy())
                log["thrust_cmd"].append(self.thrust_cmd.copy())
                log["thrust_actual"].append(cfg.k_f * rot_w * rot_w)
                log["tau"].append(np.array([self.data.ctrl[i] for i in range(4)]))
                log["rotor_w"].append(rot_w)
                log["tilt_deg"].append(math.degrees(math.acos(
                    max(-1.0, min(1.0, R_true[2, 2])))))
                log["sat"].append(self.sat)
                log["mpc_ms"].append(self.mpc_ms)
                log["mpc_iters"].append(self.mpc_iters)
                log["wind"].append(wind_now.copy())
                log["throttle"].append(self.esc_cmd.copy())
                log["power_w"].append(power_w)

        out = {key: np.asarray(val) for key, val in log.items()}
        out["thrust_max"] = self.thrust_max
        out["mass"] = self.mass
        out["tilt_limit_deg"] = cfg.tilt_max_deg
        out["a_h_max"] = G * math.tan(math.radians(cfg.tilt_max_deg))
        out["a_h_cmd"] = out["a_h_max"] * cfg.tilt_cmd_margin
        out["duration"] = duration
        out["scenario"] = self.scenario
        out["controller"] = self.controller
        out["inner"] = self.inner
        return out


# ----------------------------------------------------------------------------
# 指标与绘图
# ----------------------------------------------------------------------------
def compute_metrics(log) -> dict:
    t = log["t"]
    p = log["p"]
    ref = log["ref_p"]
    err = p - ref
    horiz = np.linalg.norm(err[:, :2], axis=1)
    full = np.linalg.norm(err, axis=1)
    mask = t >= max(1.5, 0.12 * float(t[-1]))
    m = {
        "rmse_3d_m": float(np.sqrt(np.mean(full[mask] ** 2))),
        "rmse_xy_m": float(np.sqrt(np.mean(horiz[mask] ** 2))),
        "rmse_z_m": float(np.sqrt(np.mean(err[mask, 2] ** 2))),
        "final_err_m": float(full[-1]),
        "max_tilt_deg": float(np.max(log["tilt_deg"])),
        "max_tilt_ratio": float(np.max(log["tilt_deg"]) / log["tilt_limit_deg"]),
        "max_accel": float(np.max(np.linalg.norm(log["a_cmd"], axis=1))),
        "sat_frac": float(np.mean(log["sat"] < 0.999)),
        "tilt_sat_frac": float(np.mean(
            np.linalg.norm(log["a_cmd"][:, :2], axis=1) >= 0.98 * log["a_h_cmd"])),
        "mpc_ms_mean": float(np.mean(log["mpc_ms"])),
        "mpc_ms_max": float(np.max(log["mpc_ms"])),
        "power_steady_w": float(np.mean(log["power_w"][t >= 0.8 * float(t[-1])])),
        "energy_wh": float(np.trapezoid(log["power_w"], t) / 3600.0),
        "max_rpm": float(np.max(np.abs(log["rotor_w"])) * 60.0 / (2.0 * math.pi)),
        "thrust_peak_n": float(np.max(np.sum(log["thrust_actual"], axis=1))),
        "mass_kg": float(log["mass"]),
        "max_dev_m": float("nan"),
        "recovery_s": float("nan"),
        "settle_s": float("nan"),
        "overshoot_x_m": float("nan"),
    }
    m["tw_ratio"] = 4.0 * log["thrust_max"] / (log["mass"] * G)

    if log["scenario"] == "step":
        idx = np.where(t >= 3.0)[0]
        if idx.size:
            goal = np.array([0.4, 0.0, 1.0])
            e = np.linalg.norm(p[idx] - goal, axis=1)
            for j in range(len(idx)):
                tail = e[j:j + 500]
                if tail.size >= 300 and np.all(tail < 0.05):
                    m["settle_s"] = float(t[idx[j]] - 3.0)
                    break
            m["overshoot_x_m"] = float(max(0.0, np.max(p[idx, 0]) - 0.4))

    if str(log["scenario"]).startswith("disturb"):
        idx = np.where(t >= 4.0)[0]
        if idx.size:
            m["max_dev_m"] = float(np.max(full[idx]))
        after = np.where((t >= 4.3) & (full < 0.05))[0]
        if after.size:
            m["recovery_s"] = float(t[after[0]] - 4.3)
    return m


def plot_log(log, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = log["t"]
    fig, axs = plt.subplots(3, 2, figsize=(13.5, 10.0), sharex=True)
    fig.suptitle(f"{log['scenario']}  ({log['controller'].upper()})", fontsize=13)

    ax = axs[0, 0]
    for j, name in enumerate("xyz"):
        ax.plot(t, log["p"][:, j], lw=1.6, label=f"p{name}")
        ax.plot(t, log["ref_p"][:, j], "--", lw=1.0, alpha=0.6, label=f"ref {name}")
    ax.set_ylabel("position [m]")
    ax.grid(True, alpha=0.3)
    ax.legend(ncol=3, fontsize=7)
    if log["scenario"].startswith("disturb"):
        ax.axvspan(4.0, 4.3, color="orange", alpha=0.15, label="wind")

    ax = axs[0, 1]
    for j, name in enumerate(("roll", "pitch", "yaw")):
        ax.plot(t, np.degrees(np.unwrap(log["euler"][:, j])), label=name)
    ax.set_ylabel("attitude [deg]")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)

    ax = axs[1, 0]
    for j, name in enumerate(("p", "q", "r")):
        ax.plot(t, np.degrees(log["omega"][:, j]), label=name)
    ax.set_ylabel("body rate [deg/s]")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)

    ax = axs[1, 1]
    for i in range(4):
        ax.plot(t, log["thrust_cmd"][:, i], label=f"T{i} cmd")
    ax.plot(t, np.sum(log["thrust_actual"], axis=1), "k--", lw=1.0, label="sum actual")
    ax.axhline(log["thrust_max"], color="r", ls=":", lw=1.0, label="per-motor cap")
    ax.set_ylabel("thrust [N]")
    ax.grid(True, alpha=0.3)
    ax.legend(ncol=2, fontsize=7)

    ax = axs[2, 0]
    ax.plot(t, log["tilt_deg"], label="tilt")
    ax.axhline(log["tilt_limit_deg"], color="r", ls=":", label="tilt limit")
    ax.set_ylabel("tilt [deg]")
    ax.set_xlabel("time [s]")
    ax.grid(True, alpha=0.3)
    ax2 = ax.twinx()
    ax2.plot(t, np.linalg.norm(log["a_cmd"][:, :2], axis=1), color="tab:green",
             alpha=0.5, lw=1.0)
    ax2.axhline(log["a_h_max"], color="green", ls=":", lw=0.8)
    ax2.set_ylabel("|a_xy| [m/s^2]")
    ax.legend(fontsize=8, loc="upper left")

    ax = axs[2, 1]
    ax.plot(t, log["mpc_ms"], label="solve time")
    ax.set_ylabel("MPC solve [ms]")
    ax.set_xlabel("time [s]")
    ax.grid(True, alpha=0.3)
    ax2 = ax.twinx()
    ax2.plot(t, 100.0 * log["sat"], color="tab:orange", alpha=0.5, lw=1.0)
    ax2.set_ylabel("mixer authority [%]")
    ax.legend(fontsize=8, loc="upper left")

    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(path, dpi=140)
    plt.close(fig)


def write_metrics(rows, path):
    keys = ["scenario", "controller", "inner", "duration", "rmse_3d_m", "rmse_xy_m",
            "rmse_z_m", "final_err_m", "max_tilt_deg", "max_tilt_ratio", "max_accel",
            "sat_frac", "tilt_sat_frac", "mpc_ms_mean", "mpc_ms_max", "max_rpm",
            "thrust_peak_n", "tw_ratio", "power_steady_w", "energy_wh",
            "max_dev_m", "recovery_s", "settle_s", "overshoot_x_m", "wall_s"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description="110mm 四旋翼 MPC + FOC 闭环仿真")
    parser.add_argument("--scenario", default="all",
                        choices=["all", *SCENARIO_META.keys()])
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--quick", action="store_true", help="缩短时域/迭代，用于快速冒烟")
    parser.add_argument("--no-plot", action="store_true")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    names = list(SCENARIO_META) if args.scenario == "all" else [args.scenario]
    rows = []
    for name in names:
        cfg = Config()
        if args.quick:
            cfg.horizon = 12
            cfg.mpc_iters = 90
        sim = Sim(cfg)
        wall = time.perf_counter()
        log = sim.run(name, args.duration)
        wall = time.perf_counter() - wall
        metrics = compute_metrics(log)
        metrics["scenario"] = name
        metrics["controller"] = log["controller"]
        metrics["inner"] = log["inner"]
        metrics["duration"] = log["duration"]
        metrics["wall_s"] = wall
        rows.append(metrics)
        if not args.no_plot:
            plot_log(log, OUT_DIR / f"{name}.png")
        print(f"[{name:11s}] rmse3d={metrics['rmse_3d_m']:.3f} m  "
              f"maxTilt={metrics['max_tilt_deg']:.1f}/{log['tilt_limit_deg']:.0f} deg  "
              f"mixSat={100 * metrics['sat_frac']:.1f}%  "
              f"tiltSat={100 * metrics['tilt_sat_frac']:.1f}%  "
              f"P={metrics['power_steady_w']:.1f} W  "
              f"mpc={metrics['mpc_ms_mean']:.1f} ms  "
              f"wall={wall:.1f} s")

    if rows:
        path = OUT_DIR / "metrics.csv"
        write_metrics(rows, path)
        print(f"metrics -> {path}")


if __name__ == "__main__":
    main()



# ----------------------------------------------------------------------------
# ο켣
