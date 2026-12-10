"""
参数扫描：轴距 / 叶尖间隙 / 转速上限 / 最大倾角。
每个工况跑一次“悬停 → 0.8 N 侧风扰动”，记录偏移、恢复时间、倾角与饱和。

运行：
    $env:MUJOCO_GL='disable'
    py -3 sim/sweep_params.py
    py -3 sim/sweep_params.py --quick --only arm
    py -3 sim/sweep_params.py --replot
"""
import argparse
import csv
import math
import time
from dataclasses import replace

import numpy as np

import ctrl_foc_mpc as ca
import vehicle as veh

OUT = veh.OUT_DIR
PROP_DIAMETER_MM = 51.0


def tip_gap_mm(arm_mm: float) -> float:
    """相邻电机中心距 = 轴距/sqrt(2)；叶尖间隙 = 中心距 - 桨直径。"""
    return arm_mm / math.sqrt(2.0) - PROP_DIAMETER_MM


def evaluate(cfg, arm_mm=None, duration=8.0, scenario="disturb"):
    t0 = time.perf_counter()
    quad = veh.Sim(cfg, ca.FOCMPCController(cfg), arm_mm=arm_mm)
    log = quad.run(scenario, duration=duration)
    metrics = veh.compute_metrics(log)

    # 设计裕度：最大滚转力矩（保持总推力时单侧到 0、另一侧到 Tmax）
    M = np.zeros((quad.model.nv, quad.model.nv))
    veh.mujoco.mj_fullM(quad.model, M, quad.data.qM)
    ixx = float(M[3, 3])
    arm = abs(float(quad.model.body_pos[veh.body_id(quad.model, "motor0")][0]))
    metrics["roll_accel_max"] = 2.0 * arm * quad.thrust_max / max(ixx, 1e-12)
    metrics["wall_s"] = time.perf_counter() - t0
    metrics["tip_gap_mm"] = (tip_gap_mm(arm_mm) if arm_mm is not None
                             else tip_gap_mm(105.0))
    metrics["value"] = arm_mm if arm_mm is not None else None
    return metrics


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--only", choices=["all", "arm", "rpm", "tilt"], default="all")
    ap.add_argument("--replot", action="store_true", help="只从 sweep.csv 重画")
    args = ap.parse_args()

    if args.replot:
        with open(OUT / "sweep.csv", newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        grouped = {}
        for row in rows:
            for key in list(row):
                try:
                    row[key] = float(row[key])
                except (TypeError, ValueError):
                    pass
            grouped.setdefault(row["sweep"], []).append(row)
        plot_sweeps(grouped, OUT / "sweep.png")
        print(f"replot -> {OUT / 'sweep.png'}")
        return

    duration = 6.0 if args.quick else 8.0
    base = veh.Config()
    if args.quick:
        base = replace(base, horizon=12, mpc_iters=90)

    results = {}
    if args.only in ("all", "arm"):
        rows = []
        for mm in (95, 100, 105, 110, 115):
            m = evaluate(base, arm_mm=mm, duration=duration)
            m["value"] = mm
            rows.append(m)
            print(f"[arm {mm:3d} mm ] gap={m['tip_gap_mm']:5.1f} mm  "
                  f"roll_acc={m['roll_accel_max']:5.0f} rad/s2  "
                  f"maxDev={m['max_dev_m']:.3f} m  rec={m['recovery_s']:.2f} s")
        results["arm_mm"] = rows

    if args.only in ("all", "rpm"):
        rows = []
        for rpm in (18000, 20000, 22000, 24000, 26000):
            m = evaluate(replace(base, rpm_cap=rpm), duration=duration)
            m["value"] = rpm
            rows.append(m)
            print(f"[rpm {rpm:5d}   ] T/W={m['tw_ratio']:.2f}  "
                  f"maxDev={m['max_dev_m']:.3f} m  rec={m['recovery_s']:.2f} s  "
                  f"tilt={m['max_tilt_deg']:.1f} deg")
        results["rpm_cap"] = rows

    if args.only in ("all", "tilt"):
        rows = []
        for deg in (20, 25, 30, 35, 40):
            m = evaluate(replace(base, tilt_max_deg=deg), duration=duration)
            m["value"] = deg
            rows.append(m)
            print(f"[tilt {deg:2d} deg ] maxDev={m['max_dev_m']:.3f} m  "
                  f"rec={m['recovery_s']:.2f} s  "
                  f"tilt={m['max_tilt_deg']:.1f}/{deg} deg  "
                  f"tiltSat={100 * m['tilt_sat_frac']:.0f}%")
        results["tilt_max_deg"] = rows

    OUT.mkdir(parents=True, exist_ok=True)
    keys = ["sweep", "value", "tip_gap_mm", "roll_accel_max", "tw_ratio",
            "max_tilt_deg", "max_tilt_ratio", "rmse_3d_m", "rmse_xy_m",
            "rmse_z_m", "final_err_m", "max_dev_m", "recovery_s", "settle_s",
            "overshoot_x_m", "sat_frac", "tilt_sat_frac", "mpc_ms_mean",
            "mpc_ms_max", "max_rpm", "wall_s"]
    with open(OUT / "sweep.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for name, rows in results.items():
            for row in rows:
                row = dict(row)
                row["sweep"] = name
                w.writerow(row)

    plot_sweeps(results, OUT / "sweep.png")
    print(f"sweep -> {OUT / 'sweep.csv'}")


def plot_sweeps(results, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axs = plt.subplots(3, 2, figsize=(12.5, 10.0))
    fig.suptitle("design sweep: 105 mm class quad", fontsize=13)
    for i, (name, rows) in enumerate(results.items()):
        x = [r["value"] for r in rows]
        dev = [r["max_dev_m"] for r in rows]
        rec = [r["recovery_s"] for r in rows]

        ax = axs[i, 0]
        ax.plot(x, dev, "o-")
        ax.set_xlabel(name)
        ax.set_ylabel("max deviation [m]")
        ax.set_ylim(0.0, max(0.4, 1.2 * max(dev)))
        ax.grid(True, alpha=0.3)

        ax = axs[i, 1]
        if name == "arm_mm":
            gap = [r["tip_gap_mm"] for r in rows]
            ax.plot(x, gap, "o-", color="tab:blue", label="tip gap")
            ax.set_ylabel("tip gap [mm]")
            ax.set_ylim(0.0, max(25.0, 1.2 * max(gap)))
            ax2 = ax.twinx()
            ax2.plot(x, [r["roll_accel_max"] for r in rows], "s--", color="tab:green",
                     label="roll accel limit")
            ax2.set_ylabel("roll accel [rad/s^2]")
            ax2.set_ylim(0.0, 1.2 * max(r["roll_accel_max"] for r in rows))
            ax2.legend(fontsize=8, loc="lower right")
        else:
            ax.plot(x, rec, "o-", label="recovery to 5 cm")
            ax.set_ylabel("recovery [s]")
            ax.set_ylim(0.0, max(2.0, 1.2 * max(rec)))
            if name == "tilt_max_deg":
                for xx, rr in zip(x, rows):
                    ax.annotate(f"{rr['max_tilt_deg']:.1f}/{xx:.0f} deg",
                                (xx, rr["recovery_s"]), textcoords="offset points",
                                xytext=(0, 6), fontsize=7)
            if name == "rpm_cap":
                ax2 = ax.twinx()
                ax2.plot(x, [r["tw_ratio"] for r in rows], "s--", color="tab:green",
                         label="T/W")
                ax2.set_ylabel("T/W")
                ax2.set_ylim(0.0, 1.2 * max(r["tw_ratio"] for r in rows))
                ax2.legend(fontsize=8, loc="lower right")
            ax.legend(fontsize=8, loc="upper left")
        ax.set_xlabel(name)
        ax.grid(True, alpha=0.3)

    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(path, dpi=140)
    plt.close(fig)


if __name__ == "__main__":
    main()
