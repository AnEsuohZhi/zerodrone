"""共享模型、A/B 控制器与接口测试。"""
import math
import os

if os.name == "nt" and os.environ.get("MUJOCO_GL", "").lower() in ("", "egl"):
    os.environ["MUJOCO_GL"] = "disable"

import mujoco
import numpy as np
from scipy.optimize import minimize

import ctrl_esc_pid as cb
import ctrl_foc_mpc as ca
import vehicle as veh


def test_mjcf_loads_with_expected_mass_and_geometry():
    m, d = veh.load_model()
    assert m.nu == 4
    assert abs(veh.total_mass(m) - 0.072) < 0.005
    mujoco.mj_forward(m, d)
    xy = np.array([d.xpos[veh.body_id(m, f"rotor{i}")][:2] for i in range(4)])
    assert np.allclose(np.abs(xy), 0.037123, atol=1e-6)


def test_airframe_yaml_matches_mjcf():
    air = veh.load_airframe()
    assert air["airframe"]["wheelbase_mm"] == 105.0
    assert air["airframe"]["prop_diameter_mm"] == 51.0
    m, d = veh.load_model()
    out = veh.check_airframe(m, d)
    assert abs(out["wheelbase_mm"] - 105.0) < 0.5
    assert abs(out["mass_g"] - 72.0) < 2.0


def test_hover_trim_stays_level_for_one_second():
    m, d = veh.load_model()
    mujoco.mj_forward(m, d)
    thrusts, omegas = veh.hover_trim(m, d)
    assert np.all(thrusts > 0)
    for i in range(4):
        dof = veh.rotor_dof(m, i)
        d.qvel[dof] = omegas[i]
        d.ctrl[i] = veh.spin_sign(i) * veh.k_m_default * omegas[i] ** 2
    start = d.qpos[:3].copy()
    for _ in range(5000):
        veh.apply_aero(m, d)
        mujoco.mj_step(m, d)
    assert np.linalg.norm(d.qpos[:3] - start) < 2e-3
    assert abs(d.qpos[3]) > 0.9999


def test_box_qp_matches_scipy():
    rng = np.random.default_rng(7)
    A = rng.normal(size=(18, 12))
    H = A.T @ A + 0.5 * np.eye(12)
    f = rng.normal(size=12)
    lo = np.full(12, -1.5)
    hi = np.full(12, 1.0)
    U, info = veh.solve_box_qp(H, f, lo, hi, iters=600)

    def obj(u):
        return 0.5 * u @ H @ u + f @ u

    res = minimize(obj, np.zeros(12), jac=lambda u: H @ u + f,
                   bounds=list(zip(lo, hi)), method="L-BFGS-B",
                   options={"ftol": 1e-15, "gtol": 1e-12, "maxiter": 2000})
    assert np.all(U >= lo - 1e-9) and np.all(U <= hi + 1e-9)
    assert info["residual"] < 1e-4
    assert abs(obj(U) - obj(res.x)) < 1e-4


def test_mixer_roundtrip_within_limits():
    m, d = veh.load_model()
    mujoco.mj_forward(m, d)
    mixer = veh.Mixer.from_model(m, d, veh.k_f_default, veh.k_m_default)
    thrusts, wrench, sat = mixer.mix(0.6, np.array([0.004, -0.002, 0.001]))
    assert np.all(thrusts >= -1e-12)
    assert np.all(thrusts <= mixer.thrust_max + 1e-9)
    assert abs(sat - 1.0) < 1e-6
    assert np.allclose(mixer.wrench_matrix @ thrusts, wrench, atol=1e-9)


def test_mixer_saturation_keeps_collective_and_bounds():
    m, d = veh.load_model()
    mujoco.mj_forward(m, d)
    mixer = veh.Mixer.from_model(m, d, veh.k_f_default, veh.k_m_default)
    thrusts, wrench, sat = mixer.mix(0.6, np.array([0.5, 0.0, 0.0]))
    assert np.all(thrusts >= -1e-12)
    assert np.all(thrusts <= mixer.thrust_max + 1e-9)
    assert sat < 1.0
    assert abs(wrench[0] - 0.6) < 1e-6
    assert 0 < wrench[1] < 0.5


def test_attitude_controller_levels_positive_roll():
    cfg = veh.Config()
    ctrl = veh.AttitudeController(cfg)
    R = veh.rot_x(0.1)
    T, tau = ctrl.compute(R, np.zeros(3), np.array([0.0, 0.0, 1.0]), 0.0)
    assert T > 0
    assert tau[0] < 0
    assert abs(tau[1]) < 1e-9 and abs(tau[2]) < 1e-9


def test_setpoint_filter_respects_limits_without_mutating_state():
    cfg = veh.Config()
    f = veh.SetpointFilter(cfg, np.zeros(3))
    f.set_target(np.array([1.0, -0.6, 0.3]))
    p0 = f.p.copy()
    ps, vs, As = f.predict(cfg.mpc_dt, 10)
    assert np.allclose(f.p, p0)
    assert np.all(np.linalg.norm(vs, axis=1) <= cfg.ref_v_max + 1e-9)
    assert np.all(np.linalg.norm(As, axis=1) <= cfg.ref_a_max + 1e-9)
    for _ in range(150):
        f.update(cfg.mpc_dt)
    assert np.linalg.norm(f.p - np.array([1.0, -0.6, 0.3])) < 0.02


def test_mpc_respects_tilt_and_vertical_bounds():
    cfg = veh.Config()
    ctrl = ca.MPC(cfg, mass=0.072, thrust_max_total=4.0 * 0.583)
    n = ctrl.N
    ps = np.tile([2.0, -1.0, 1.0], (n, 1))
    vs = np.zeros((n, 3))
    As = np.zeros((n, 3))
    u, info = ctrl.solve(np.zeros(3), np.zeros(3), ps, vs, As)
    assert info["iters"] > 0
    assert abs(u[0]) <= ctrl.a_h + 1e-6
    assert abs(u[1]) <= ctrl.a_h + 1e-6
    assert ctrl.a_z_min - 1e-6 <= u[2] <= ctrl.a_z_max + 1e-6
    u0, _ = ctrl.solve(np.array([2.0, -1.0, 1.0]), np.zeros(3), ps, vs, As)
    assert np.linalg.norm(u0) < 0.05


def test_circle_trajectory_derivatives_match_finite_difference():
    traj = veh.CircleTrajectory(radius=0.4, period=8.0, z_amp=0.08)
    t = 1.3
    dt = 1e-5
    p0, _, _ = traj.sample(t)
    p1, v1, _ = traj.sample(t + dt)
    pm, _, _ = traj.sample(t - dt)
    v_fd = (p1 - pm) / (2 * dt)
    a_fd = (p1 - 2 * p0 + pm) / (dt * dt)
    _, _, a = traj.sample(t)
    assert np.allclose(v1, v_fd, atol=1e-5)
    assert np.allclose(a, a_fd, atol=1e-5)


def test_foc_speed_loop_tracks_commanded_thrust():
    cfg = veh.Config()
    J = 1e-6
    loop = ca.MotorLoop(cfg, J)
    target = 0.34
    w = 0.0
    dt = 2e-4
    tau = 0.0
    for _ in range(4000):
        tau = loop.update(target, w, dt)
        w += (tau - cfg.k_m * w * abs(w)) / J * dt
    w_ref = math.sqrt(target / cfg.k_f)
    assert abs(w - w_ref) < 0.02 * w_ref
    assert abs(tau) <= cfg.tau_max + 1e-9


def test_esc_respects_dshot_delay_and_tracks_throttle():
    cfg = veh.Config()
    esc = cb.ESCMotor(cfg, rotor_inertia=1e-6, delay_s=0.002, lag_s=0.003)
    dt = cfg.physics_dt
    w = 0.0
    tau = 0.0
    for _ in range(5):
        tau = esc.update(0.5, w, dt, spin=1.0)
    assert abs(tau) < 1e-9
    for _ in range(3000):
        tau = esc.update(0.5, w, dt, spin=1.0)
        w += (tau - cfg.k_m * w * abs(w)) / 1e-6 * dt
    w_ref = 0.5 * min(cfg.v_bus / cfg.k_e, math.sqrt(cfg.tau_max / cfg.k_m))
    assert abs(w - w_ref) < 0.03 * w_ref


def test_foc_mpc_sim_hover_climbs():
    cfg = veh.Config()
    quad = veh.Sim(cfg, ca.FOCMPCController(cfg))
    log = quad.run("hover", 1.5)
    assert np.all(np.isfinite(log["p"]))
    assert np.all(np.isfinite(log["thrust_cmd"]))
    assert np.all(log["power_w"] >= 0.0)
    assert log["p"][-1, 2] > 0.6


def test_esc_pid_sim_hover_climbs():
    cfg = veh.Config()
    quad = veh.Sim(cfg, cb.ESCPIDController(cfg))
    log = quad.run("hover", 1.5)
    assert np.all(np.isfinite(log["p"]))
    assert np.all(np.isfinite(log["thrust_cmd"]))
    assert np.all(log["power_w"] >= 0.0)
    assert log["p"][-1, 2] > 0.6
