"""
共享底座：105mm 四旋翼的 MJCF 被控对象、气动、传感器、混控、姿态环、
参考轨迹、功耗模型和闭环调度。

A/B 两条控制路线只通过 `Sim(cfg, controller)` 注入：
  controller.bind(vehicle)
  controller.reset(vehicle)
  controller.prepare(state, dt)      # 每物理步，可做传感器滤波
  controller.outer(vehicle, t, s)    # 50–100 Hz
  controller.attitude(vehicle, t, s) # 1 kHz
  controller.inner_step(vehicle, s, dt) # 5 kHz

这样 A（FOC+MPC）和 B（ESC+PID）共享同一架飞机、同一套限幅和同一套指标。
"""
from __future__ import annotations

import math
import os
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

# Windows 上系统环境变量可能是 egl（无 GPU/无 X），必须在 import mujoco 之前覆盖。
if os.name == "nt" and os.environ.get("MUJOCO_GL", "").lower() in ("", "egl"):
    os.environ["MUJOCO_GL"] = "disable"

import mujoco
import numpy as np
import yaml

G = 9.81
SIM_DIR = Path(__file__).resolve().parent
ROOT_DIR = SIM_DIR.parent
XML_PATH = SIM_DIR / "drone_105mm.xml"
AIRFRAME_PATH = ROOT_DIR / "shared" / "airframe_105mm.yaml"
OUT_DIR = SIM_DIR / "out"

k_f_default = 1.0e-7      # N/(rad/s)^2  (2 inch / 51 mm)
k_m_default = 8.0e-10     # N*m/(rad/s)^2  (Q/T = 0.008 m)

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
        thrust = k_f * w * w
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
# 共享物理/控制参数
# ----------------------------------------------------------------------------
@dataclass
class Config:
    # 气动
    k_f: float = k_f_default
    k_m: float = k_m_default
    # 电机 / FOC（2S、1102/1103 8000-10000KV、6A/轴）
    v_bus: float = 8.4
    r_motor: float = 0.25
    k_e: float = 0.0012
    k_t: float = 0.0012
    i_max: float = 6.0
    tau_max: float = 0.0072
    tau_lag: float = 1.5e-4
    speed_kp: float = 5.0e-5
    speed_ki: float = 0.002
    rpm_cap: float = 0.0
    encoder_bits: int = 12
    speed_lpf: float = 4e-4
    # 方案 B：无感电调（DShot）+ 串级 PID
    esc_delay_s: float = 0.002
    esc_lag_s: float = 0.008
    gyro_lpf_hz: float = 0.0
    pid_kp: float = 5.0
    pid_kd: float = 4.0
    # 姿态/混控
    att_kp: float = 0.020
    att_kd: float = 0.0020
    att_ki: float = 0.010
    att_integ_max: float = 0.6
    tau_body_max: float = 0.040
    mixer_headroom: float = 0.95
    disturb_force_n: float = 0.42   # 与旧 0.8 N/140 g 同量级的侧风加速度
    # MPC
    mpc_dt: float = 0.02
    horizon: int = 20
    q_pos: float = 8.0
    q_vel: float = 1.0
    q_terminal: float = 8.0
    r_acc: float = 0.05
    tilt_max_deg: float = 35.0
    tilt_cmd_margin: float = 0.90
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
    # 功耗估算
    i0: float = 0.15
    drive_eff: float = 0.97


def load_airframe(path: Optional[str] = None) -> dict:
    with open(path or AIRFRAME_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def check_airframe(model, data, path: Optional[str] = None) -> dict:
    """校验 MJCF 与 shared/airframe_105mm.yaml 的关键设计值没有漂移。"""
    air = load_airframe(path)
    mujoco.mj_forward(model, data)
    a_mm = abs(float(model.body_pos[body_id(model, "motor0")][0])) * 1000.0
    wheelbase = 2.0 * math.sqrt(2.0) * a_mm
    mass_g = total_mass(model) * 1000.0
    exp_wb = float(air["airframe"]["wheelbase_mm"])
    exp_mass = float(air["airframe"]["mass"]["all_up_g"])
    if abs(wheelbase - exp_wb) > 0.5:
        raise ValueError(f"wheelbase mismatch: model {wheelbase:.2f}, yaml {exp_wb:.2f}")
    if abs(mass_g - exp_mass) > 5.0:
        raise ValueError(f"mass mismatch: model {mass_g:.2f} g, yaml {exp_mass:.2f} g")
    return {"wheelbase_mm": wheelbase, "mass_g": mass_g}


# ----------------------------------------------------------------------------
# 盒约束 QP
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
        if float((Y - U_new) @ (U_new - U)) > 0.0:
            t_new = 1.0
            Y_new = U_new.copy()
        res = float(np.max(np.abs(Y_new - np.clip(Y_new - step * (H @ Y_new + f), lo, hi))))
        U, Y, t = U_new, Y_new, t_new
        if res < tol:
            break
    return U, {"iters": it, "residual": res, "step": step}


# ----------------------------------------------------------------------------
# 混控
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
# 共享姿态环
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
        if float(np.max(np.abs(tau_pd))) < 0.9 * self.tau_max:
            self.integ += eR * dt
            self.integ = np.clip(self.integ, -self.integ_max, self.integ_max)
        tau = np.clip(tau_pd - self.ki * self.integ, -self.tau_max, self.tau_max)
        thrust = max(0.0, float(np.asarray(f_d) @ R[:, 2]))
        return thrust, tau


# ----------------------------------------------------------------------------
# 参考
# ----------------------------------------------------------------------------
class SetpointFilter:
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


SCENARIO_META = {
    "hover": 10.0,
    "step": 12.0,
    "track": 16.0,
    "disturb": 12.0,
}


# ----------------------------------------------------------------------------
# 闭环调度（A/B 共用）
# ----------------------------------------------------------------------------
class Sim:
    def __init__(self, cfg: Config, controller, arm_mm: Optional[float] = None):
        self.cfg = cfg
        self.controller = controller
        self.inner = controller.inner
        self.dt = cfg.physics_dt
        self.model, self.data = load_model()
        self.model.opt.timestep = cfg.physics_dt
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

        w_cap = cfg.v_bus / max(cfg.k_e, 1e-9)
        # 2 寸 2S 的瓶颈是 6A/DRV8316R 力矩，不是母线电压
        w_cap = min(w_cap, math.sqrt(cfg.tau_max / max(cfg.k_m, 1e-12)))
        if cfg.rpm_cap > 0:
            w_cap = min(w_cap, cfg.rpm_cap * 2.0 * math.pi / 60.0)
        self.w_cap = w_cap
        # 6A × 0.0072 N*m、Q/T=0.008 -> 0.90 N/轴
        self.thrust_max = cfg.k_f * w_cap ** 2
        self.mixer = Mixer(self.rotor_xy, self.thrust_max, cfg.k_f, cfg.k_m)
        self.att = AttitudeController(cfg)

        M = np.zeros((self.model.nv, self.model.nv))
        mujoco.mj_fullM(self.model, M, self.data.qM)
        self.rotor_inertia = [
            float(M[rotor_dof(self.model, i), rotor_dof(self.model, i)]) for i in range(4)
        ]

        self.sensor = {}
        for name in ("quat", "gyro", "accel", "pos", "vel"):
            sid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_SENSOR, name)
            self.sensor[name] = (int(self.model.sensor_adr[sid]),
                                 int(self.model.sensor_dim[sid]))
        self.rng = np.random.default_rng(cfg.seed)
        self.state_hist = deque(maxlen=max(1, cfg.ctrl_delay_steps + 1))
        self.ps = np.zeros((cfg.horizon, 3))
        self.vs = np.zeros((cfg.horizon, 3))
        self.As = np.zeros((cfg.horizon, 3))
        self.ref_p = np.zeros(3)
        self.ref_v = np.zeros(3)
        self.scenario = "hover"
        self.duration = cfg.duration
        self.att_every = max(1, int(round(1e-3 / cfg.physics_dt)))
        self.mpc_every = max(1, int(round(cfg.mpc_dt / cfg.physics_dt)))
        self.log_every = max(1, int(round(cfg.log_dt / cfg.physics_dt)))
        self.step_issued = False
        self.wind = None

        self.controller.bind(self)

    def set_arm_length(self, arm_mm: float):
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
        state = (p, v, quat_to_mat(q), gyro)
        self.state_hist.append(state)
        return self.state_hist[0] if len(self.state_hist) == self.state_hist.maxlen else state

    def _update_reference(self, t: float):
        cfg = self.cfg
        if self.scenario == "step" and t >= 3.0 and not self.step_issued:
            self.ref.set_target(np.array([0.4, 0.0, 1.0]))
            self.step_issued = True
        if self.traj is not None:
            self.ps, self.vs, self.As = self.traj.predict(t, cfg.mpc_dt, cfg.horizon)
            self.ref_p = self.traj.sample(t)[0]
            self.ref_v = self.vs[0].copy()
        else:
            self.ref.update(cfg.mpc_dt)
            self.ps, self.vs, self.As = self.ref.predict(cfg.mpc_dt, cfg.horizon)
            self.ref_p = self.ref.p.copy()
            self.ref_v = self.ref.v.copy()

    def attitude_command(self, state, a_cmd: np.ndarray):
        p, v, R, omega = state
        cfg = self.cfg
        f_d = self.mass * (np.asarray(a_cmd) + np.array([0.0, 0.0, G]))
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
        self.wrench = wrench
        return thrusts, sat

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

        self.att.reset()
        self.controller.reset(self)
        self.ps[:] = 0.0
        self.vs[:] = 0.0
        self.As[:] = 0.0
        self.ref_p = p0.copy()
        self.ref_v[:] = 0.0
        self.step_issued = False
        self.att_every = max(1, int(round(1e-3 / cfg.physics_dt)))
        self.mpc_every = max(1, int(round(cfg.mpc_dt / cfg.physics_dt)))
        self.log_every = max(1, int(round(cfg.log_dt / cfg.physics_dt)))
        self.scenario = scenario
        self.duration = SCENARIO_META.get(scenario, cfg.duration)
        self.wind = ((4.0, 0.30, np.array([cfg.disturb_force_n, 0.0, 0.0]))
                     if scenario == "disturb" else None)

        self.state_hist.clear()
        state = self._sense()
        for _ in range(self.state_hist.maxlen):
            self.state_hist.append(state)

    def run(self, scenario: str = "hover", duration: Optional[float] = None):
        cfg = self.cfg
        self.reset(scenario)
        duration = float(duration or self.duration)
        n = int(duration / self.dt)
        log = {k: [] for k in (
            "t", "p", "v", "quat", "euler", "omega", "ref_p", "ref_v", "a_cmd",
            "thrust_cmd", "thrust_actual", "tau", "rotor_w", "tilt_deg", "sat",
            "mpc_ms", "mpc_iters", "wind", "throttle", "power_w")}

        for k in range(n):
            t = k * self.dt
            state = self._sense()
            state = self.controller.prepare(state, self.dt)
            p, v, R, omega = state

            if k % self.mpc_every == 0:
                self._update_reference(t)
                self.controller.outer(self, t, state)
            if k % self.att_every == 0:
                self.controller.attitude(self, t, state)

            self.controller.inner_step(self, state, self.dt)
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
                log["a_cmd"].append(self.controller.a_cmd.copy())
                log["thrust_cmd"].append(self.controller.thrust_cmd.copy())
                log["thrust_actual"].append(cfg.k_f * rot_w * rot_w)
                log["tau"].append(np.array([self.data.ctrl[i] for i in range(4)]))
                log["rotor_w"].append(rot_w)
                log["tilt_deg"].append(math.degrees(math.acos(
                    max(-1.0, min(1.0, R_true[2, 2])))))
                log["sat"].append(self.controller.sat)
                log["mpc_ms"].append(self.controller.mpc_ms)
                log["mpc_iters"].append(self.controller.mpc_iters)
                log["wind"].append(wind_now.copy())
                log["throttle"].append(getattr(self.controller, "esc_cmd",
                                               np.zeros(4)).copy())
                log["power_w"].append(power_w)

        out = {key: np.asarray(val) for key, val in log.items()}
        out["thrust_max"] = self.thrust_max
        out["mass"] = self.mass
        out["tilt_limit_deg"] = cfg.tilt_max_deg
        out["a_h_max"] = G * math.tan(math.radians(cfg.tilt_max_deg))
        out["a_h_cmd"] = out["a_h_max"] * cfg.tilt_cmd_margin
        out["duration"] = duration
        out["scenario"] = self.scenario
        out["controller"] = self.controller.name
        out["inner"] = self.controller.inner
        return out


# ----------------------------------------------------------------------------
# 指标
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
