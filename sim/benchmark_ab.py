"""
A/B 并行对标：同一架 110mm 模型、同一套气动/质量/推力/电流上限。

A = FOC + 带约束 MPC（编码器 + 20 kHz 等效力矩环）
B = 无感电调 + 串级 PID（DShot 2 ms 延迟 + 3 ms 转速跟踪 + 250 Hz 陀螺低通）

只比较控制架构，不比较“谁家电机更强”：两边使用相同的 k_f/k_m、质量、
单电机力矩/电流上限和混控饱和逻辑。功耗模型也使用相同驱动效率。

运行：
    py -3 sim/benchmark_ab.py
    py -3 sim/benchmark_ab.py --quick --no-plot
"""
import argparse
import csv
import time
from dataclasses import replace

import numpy as np

import vehicle as veh
import ctrl_foc_mpc as ca
import ctrl_esc_pid as cb

CASES = (("hover", "hover"), ("step", "step"), ("gust", "disturb"))
SCHEMES = ("A", "B")
LABEL = {"A": "A: FOC + MPC", "B": "B: ESC + PID"}
COLOR = {"A": "tab:blue", "B": "tab:orange"}


def make_sim(scheme: str, quick: bool = False):
    if scheme == "A":
        cfg = veh.Config()
        if quick:
            cfg = replace(cfg, horizon=12, mpc_iters=90)
        return veh.Sim(cfg, ca.FOCMPCController(cfg))
    cfg = replace(veh.Config(), gyro_lpf_hz=250.0)
    if quick:
        cfg = replace(cfg, horizon=12, mpc_iters=90)
    return veh.Sim(cfg, cb.ESCPIDController(cfg))


def run_all(quick: bool = False, duration=None):
    results = {}
    rows = []
    for case, scenario in CASES:
        for scheme in SCHEMES:
            quad = make_sim(scheme, quick)
            veh.check_airframe(quad.model, quad.data)
            wall = time.perf_counter()
            log = quad.run(scenario, duration)
            wall = time.perf_counter() - wall
            metrics = veh.compute_metrics(log)
            metrics["case"] = case
            metrics["scheme"] = scheme
            metrics["controller"] = log["controller"]
            metrics["inner"] = log["inner"]
            metrics["wall_s"] = wall
            results[(case, scheme)] = {"metrics": metrics, "log": log}
            rows.append(metrics)
            print(f"[{case:5s} {scheme}] rmse={metrics['rmse_3d_m']:.3f} m  "
                  f"P={metrics['power_steady_w']:.1f} W  "
                  f"tilt={metrics['max_tilt_deg']:.1f} deg  "
                  f"dev={metrics['max_dev_m']:.3f}  rec={metrics['recovery_s']:.2f}  "
                  f"solve={metrics['mpc_ms_mean']:.2f} ms  wall={wall:.0f} s")
    return results, rows


def write_csv(rows, path):
    keys = ["case", "scheme", "controller", "inner", "rmse_3d_m", "rmse_xy_m",
            "rmse_z_m", "final_err_m", "max_dev_m", "recovery_s", "settle_s",
            "overshoot_x_m", "max_tilt_deg", "max_tilt_ratio", "sat_frac",
            "tilt_sat_frac", "power_steady_w", "energy_wh", "mpc_ms_mean",
            "mpc_ms_max", "max_rpm", "thrust_peak_n", "wall_s"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def plot_compare(results, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axs = plt.subplots(2, 3, figsize=(15.5, 9.0))
    fig.suptitle("A/B benchmark on the same 110 mm airframe", fontsize=13)

    ax = axs[0, 0]
    for scheme in SCHEMES:
        log = results[("step", scheme)]["log"]
        ax.plot(log["t"], log["p"][:, 0], color=COLOR[scheme], label=LABEL[scheme])
    ref = results[("step", "A")]["log"]["ref_p"][:, 0]
    ax.plot(results[("step", "A")]["log"]["t"], ref, "k--", lw=1.0, alpha=0.6, label="ref")
    ax.axvline(3.0, color="gray", ls=":", lw=0.8)
    ax.set_xlim(2.4, 7.0)
    ax.set_xlabel("time [s]")
    ax.set_ylabel("x [m]")
    ax.set_title("0.4 m step: x response")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)

    ax = axs[0, 1]
    for scheme in SCHEMES:
        log = results[("gust", scheme)]["log"]
        ax.plot(log["t"], log["p"][:, 0], color=COLOR[scheme], label=LABEL[scheme])
    ax.axvspan(4.0, 4.3, color="orange", alpha=0.15)
    ax.set_xlim(3.4, 7.5)
    ax.set_xlabel("time [s]")
    ax.set_ylabel("x [m]")
    ax.set_title("0.8 N gust: x drift")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)

    ax = axs[0, 2]
    p_a = results[("hover", "A")]["metrics"]["power_steady_w"]
    p_b = results[("hover", "B")]["metrics"]["power_steady_w"]
    ax.bar(["A", "B"], [p_a, p_b], color=[COLOR["A"], COLOR["B"]], width=0.55)
    ax.set_ylabel("hover power [W]")
    ax.set_title("steady hover: power / compute")
    ax.grid(True, axis="y", alpha=0.3)
    ax.text(0.5, 0.78,
            f"A: {results[('hover', 'A')]['metrics']['mpc_ms_mean']:.2f} ms\n"
            f"B: {results[('hover', 'B')]['metrics']['mpc_ms_mean']:.2f} ms",
            transform=ax.transAxes, ha="center", fontsize=9)

    ax = axs[1, 0]
    x = np.arange(len(CASES))
    width = 0.35
    for j, scheme in enumerate(SCHEMES):
        vals = [results[(c, scheme)]["metrics"]["rmse_3d_m"] for c, _ in CASES]
        ax.bar(x + (j - 0.5) * width, vals, width, color=COLOR[scheme],
               label=LABEL[scheme])
    ax.set_xticks(x)
    ax.set_xticklabels([c for c, _ in CASES])
    ax.set_ylabel("3D RMSE [m]")
    ax.set_title("tracking error")
    ax.grid(True, axis="y", alpha=0.3)
    ax.legend(fontsize=8)

    ax = axs[1, 1]
    vals_a = results[("gust", "A")]["metrics"]["max_dev_m"]
    vals_b = results[("gust", "B")]["metrics"]["max_dev_m"]
    ax.bar(["A", "B"], [vals_a, vals_b], color=[COLOR["A"], COLOR["B"]], width=0.55)
    ax.set_ylabel("max deviation [m]")
    ax.set_title("gust: peak deviation")
    ax.grid(True, axis="y", alpha=0.3)
    ax.text(0.5, 0.82, f"recovery A {results[('gust', 'A')]['metrics']['recovery_s']:.2f} s\n"
                       f"recovery B {results[('gust', 'B')]['metrics']['recovery_s']:.2f} s",
            transform=ax.transAxes, ha="center", fontsize=9)

    ax = axs[1, 2]
    labels = ["step settle", "gust recovery"]
    x = np.arange(len(labels))
    for j, scheme in enumerate(SCHEMES):
        vals = [results[("step", scheme)]["metrics"]["settle_s"],
                results[("gust", scheme)]["metrics"]["recovery_s"]]
        ax.bar(x + (j - 0.5) * width, vals, width, color=COLOR[scheme],
               label=LABEL[scheme])
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("time [s]")
    ax.set_title("settling / recovery")
    ax.grid(True, axis="y", alpha=0.3)
    ax.legend(fontsize=8)

    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description="A/B 控制架构对标")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--no-plot", action="store_true")
    args = ap.parse_args()

    veh.OUT_DIR.mkdir(parents=True, exist_ok=True)
    results, rows = run_all(args.quick, args.duration)
    write_csv(rows, veh.OUT_DIR / "benchmark_ab.csv")
    if not args.no_plot:
        plot_compare(results, veh.OUT_DIR / "benchmark_ab.png")
    print(f"benchmark -> {veh.OUT_DIR / 'benchmark_ab.csv'}")


if __name__ == "__main__":
    main()
