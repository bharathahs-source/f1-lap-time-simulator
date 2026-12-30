"""Optimal battery deployment: MATLAB optimises, Python checks.

MATLAB (matlab/run_deployment.m) chooses the MGU-K power in each zone of the
lap to minimise lap time within the battery limits in battery_configs.py.
Python then drives the same schedule with its own solver and confirms the
lap time and the energy used.

The cars follow the driven line of each
circuit (driven_lines.py). Grip and drag come from refit_battery_model.py. Each circuit is run for:
    2026        350 kW MGU-K, 400 kW engine, 4.0 MJ battery window
    2027        300 kW MGU-K, 420 kW engine, 4.5 MJ battery window
    2027_350kW  the 2027 car with the MGU-K cut undone, to isolate its cost
    2027_cla-5%, 2027_cla-10%   the 2027 car with less downforce (the size of
                the real 2027 cut has not been published)

Examples (from the repository root):
    python python/run_deployment.py                     # las_vegas
    python python/run_deployment.py monza spa --jobs 4
    python python/run_deployment.py --all --jobs 4

Outputs: results/deployment/deployment_summary.csv and
         results/plots/deployment/<track>.png
"""
import argparse
import json
import shutil
import sys
from dataclasses import replace
from multiprocessing import Pool

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.interpolate import CubicSpline

from battery_configs import BATTERY, max_deploy_power_w
from circuits_2027 import CIRCUITS_2027, get_circuit
from driven_lines import SMOOTHING_M, conditions, driven_curvature
from matlab_bridge import (BATTERY_CALIBRATION, CARS, ENGINES, ROOT, SHARED, available_engine,
                           export_case, read_result, run_matlab)
from stage3_coupled_tyre_aero import braking_decel, corner_speed_cap, drive_accel, lap_time

ZONES, GRID_M, FINE_GRID_M = 30, 5.0, 1.25
TOLERANCE_S = 0.05
OUT = ROOT / "results" / "deployment"
PLOTS = ROOT / "results" / "plots" / "deployment"
# label: (car, factor on ClA, case whose schedule is used as a starting point)
CASES = {
    "2026": (CARS[2026], 1.0, None),
    "2027": (CARS[2027], 1.0, None),
    "2027_350kW": (replace(CARS[2027], ers_peak_power_w=350_000.0), 1.0, "2027"),
    "2027_cla-5%": (CARS[2027], 0.95, "2027"),
    "2027_cla-10%": (CARS[2027], 0.90, "2027_cla-5%"),
}


def load_battery_calibration():
    """(mu, ClA, CdA) fitted by refit_battery_model.py."""
    cal = json.loads(BATTERY_CALIBRATION.read_text())
    return cal["mu"], cal["cl_a_m2"], cal["cd_a_m2"]


def on_track(track, car, calibration):
    """(car with this drag area and the local air density, local mu, ClA)."""
    mu, cl_a, cd_a = calibration
    c = conditions().loc[track]
    return (replace(car, drag_area_m2=cd_a, air_density_kg_m3=float(c.air_density_kg_m3)),
            mu * float(c.grip_factor), cl_a)


def fine_line(track, h):
    """Distance, |curvature| and step at spacing ~h: cubic spline through the 5 m samples."""
    k5, length = driven_curvature(track)
    s5 = np.arange(len(k5)) * length / len(k5)
    spline = CubicSpline(np.append(s5, length), np.append(k5, k5[0]), bc_type="periodic")
    n = int(round(length / h))
    s = np.arange(n) * length / n
    return s, np.abs(spline(s)), np.full(n, length / n)


def replay(track, car, battery, mu, cl_a, zone_start, power, h):
    """Drive a zone schedule with the Python force model; returns (lap time, J deployed, J recovered)."""
    s, k, ds = fine_line(track, h)
    u = np.asarray(power)[np.searchsorted(zone_start, s + 1e-6, side="right") - 1]
    v = corner_speed_cap(k, car, mu, cl_a)
    k_mid = 0.5 * (k + np.roll(k, -1))
    n = len(v)
    for _ in range(200):
        before = v.copy()
        for i in range(n - 1, -1, -1):
            j = (i + 1) % n
            v[i] = min(v[i], np.sqrt(v[j]**2 + 2 * braking_decel(v[j], k_mid[i], car, mu, cl_a) * ds[i]))
        for i in range(n):
            j = (i + 1) % n
            p = min(u[i], float(max_deploy_power_w(v[i], car.ers_peak_power_w)))
            v[j] = min(v[j], np.sqrt(max(v[i]**2 + 2 * drive_accel(v[i], k_mid[i], car, p, mu, cl_a) * ds[i], 0)))
        if np.max(before - v) < 1e-7:
            break
    else:
        raise RuntimeError("replay did not converge")
    vn = np.roll(v, -1)
    vm = 0.5 * (v + vn)
    dt = ds / vm
    resist = 0.5 * car.air_density_kg_m3 * car.drag_area_m2 * vm**2 \
        + car.rolling_resistance_coefficient * car.mass_kg * car.gravity_m_s2
    p_wheel = (car.mass_kg * (vn**2 - v**2) / (2 * ds) + resist) * vm
    drive, brake = np.maximum(p_wheel, 0), np.maximum(-p_wheel, 0)
    dep = np.clip(drive - car.ice_max_power_w, 0,
                  np.minimum(np.maximum(u, 0), max_deploy_power_w(vm, car.ers_peak_power_w)))
    clip = np.minimum(np.maximum(-u, 0), np.maximum(car.ice_max_power_w - drive, 0)) * np.minimum(drive / 50e3, 1)
    har = np.minimum(clip + battery["regen_brake_fraction"] * brake, battery["harvest_power_w"])
    window = soc = battery["battery_window_j"]
    recharged = 0.0
    for q in (har - dep) * dt:
        new = min(soc + q, window)
        recharged += max(new - soc, 0.0)
        soc = new
    return lap_time(v, ds), float(np.sum(dep * dt)), recharged


def run_track(args):
    """All cars on one track. The 2027 variants start from the 2027 schedule, so
    small differences are not hidden by two unrelated local optima."""
    track, engine, zones, optimizer = args
    try:
        return track, [run_case(track, label, engine, zones, optimizer) for label in CASES], None
    except RuntimeError as exc:   # report it, but let the other tracks finish
        return track, [], str(exc)


def run_case(track, label, engine, zones, optimizer, calibration=None):
    car, cla_factor, start_from = CASES[label]
    calibration = calibration or load_battery_calibration()
    car, mu, cl_a = on_track(track, car, calibration)
    cl_a *= cla_factor
    bat = BATTERY[car.year]
    d = export_case(track, car, mu, cl_a, SMOOTHING_M, line=driven_curvature(track), out_dir=SHARED / f"{track}_deploy_{label}",
                    extra=dict(**bat, deployment_zones=zones, deployment_grid_m=GRID_M,
                               deployment_fine_grid_m=FINE_GRID_M, optimizer=optimizer))
    start = d / "start_schedule.csv"
    start.unlink(missing_ok=True)
    if start_from:
        shutil.copy(SHARED / f"{track}_deploy_{start_from}" / "matlab_schedule.csv", start)
    run_matlab("run_deployment", [d], engine)
    r = read_result(d, "matlab_deployment.json")
    sch = np.genfromtxt(d / "matlab_schedule.csv", delimiter=",", names=True)
    fine = [replay(track, car, bat, mu, cl_a, sch["zone_start_m"], sch["power_w"], h) for h in (1.25, 0.625)]
    t, dep, rec = (2 * b - a for a, b in zip(*fine))
    return dict(track=track, car=label, cal_mu=calibration[0], cal_cl_a_m2=calibration[1], cal_cd_a_m2=calibration[2],
                mu=mu, cl_a_m2=cl_a, no_battery_s=r["no_battery_s"], even_power_s=r["even_s"],
                optimal_s=r["optimal_s"], gain_over_even_s=r["even_s"] - r["optimal_s"],
                deployed_mj=r["deployed_j"] / 1e6, recharged_mj=r["recharged_j"] / 1e6,
                soc_end_mj=r["soc_end_j"] / 1e6, python_replay_s=t, python_deployed_mj=dep / 1e6,
                python_recharged_mj=rec / 1e6, replay_difference_s=t - r["optimal_s"],
                solved_with=r["engine"])


def plot_track(track, rows):
    colors = {"2026": "#1f77b4", "2027": "#d62728"}
    fig, ax = plt.subplots(3, 1, figsize=(13, 9), sharex=True, height_ratios=(2, 1.4, 1.2))
    for label, col in colors.items():
        d = np.genfromtxt(SHARED / f"{track}_deploy_{label}" / "matlab_trace.csv", delimiter=",", names=True)
        s = d["distance_m"]
        ax[0].plot(s, d["speed_kmh"], color=col, lw=1.2, label=f"{label}: {rows.loc[label, 'optimal_s']:.2f} s")
        ax[1].plot(s, (d["deploy_w"] - d["harvest_w"]) / 1e3, color=col, lw=1)
        ax[2].plot(s, d["soc_j"] / 1e6, color=col, lw=1.4)
    ax[0].set(ylabel="Speed (km/h)", title=f"{track}: optimal battery deployment over a qualifying lap", xlim=(0, s[-1]))
    ax[1].set(ylabel="MGU-K power (kW)\n+ deploy, - harvest"); ax[1].axhline(0, color="k", lw=.6)
    ax[2].set(ylabel="Battery (MJ)", xlabel="Distance (m)", ylim=(0, None))
    for a in ax:
        a.grid(True, alpha=.3)
    ax[0].legend(loc="lower right"); fig.tight_layout()
    PLOTS.mkdir(parents=True, exist_ok=True)
    fig.savefig(PLOTS / f"{track}.png", dpi=150); plt.close(fig)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tracks", nargs="*", default=["las_vegas"])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--engine", choices=("auto",) + ENGINES, default="auto")
    ap.add_argument("--jobs", type=int, default=1, help="parallel processes")
    ap.add_argument("--zones", type=int, default=ZONES)
    ap.add_argument("--optimizer", choices=("base", "toolbox"), default="base",
                    help="base needs no toolboxes; toolbox = fmincon in MATLAB, sqp in Octave")
    a = ap.parse_args(argv)
    if available_engine(a.engine) is None:
        print("ERROR: no MATLAB or Octave found (see README, 'MATLAB in sync with Python').", file=sys.stderr)
        return 2
    tracks = [c.key for c in CIRCUITS_2027] if a.all else [get_circuit(t).key for t in a.tracks]
    tasks = [(t, a.engine, a.zones, a.optimizer) for t in tracks]
    rows, failed = [], []
    with Pool(a.jobs) as pool:
        for track, result, error in pool.imap(run_track, tasks):
            if error:
                failed.append(track)
                print(f"{track}: FAILED\n{error}", file=sys.stderr, flush=True)
            for r in result:
                print(f"{r['track']:<13}{r['car']:<11} even {r['even_power_s']:.3f}  "
                      f"optimal {r['optimal_s']:.3f}  Python replay {r['python_replay_s']:.3f} s", flush=True)
                rows.append(r)
    if not rows:
        return 1
    df = pd.DataFrame(rows)
    df["passed"] = df.replay_difference_s.abs() <= TOLERANCE_S
    OUT.mkdir(parents=True, exist_ok=True)
    # Keep earlier results for tracks not rerun, if made with the same calibration.
    summary = OUT / "deployment_summary.csv"
    table = df
    if summary.exists():
        old = pd.read_csv(summary, dtype={"car": str})
        if all(c in old and np.allclose(old[c], df[c].iloc[0]) for c in ("cal_mu", "cal_cl_a_m2", "cal_cd_a_m2")):
            table = pd.concat([old[~old.track.isin(df.track)], df])
            order = {c.key: c.round for c in CIRCUITS_2027}
            table = table.sort_values("track", key=lambda t: t.map(order), kind="stable")
    table.to_csv(summary, index=False)
    for t, g in df.groupby("track", sort=False):
        plot_track(t, g.set_index("car"))
    w = df.pivot(index="track", columns="car", values="optimal_s").loc[[t for t in tracks if t not in failed]]
    w["2027 vs 2026"] = w["2027"] - w["2026"]
    w["cost of MGU-K cut"] = w["2027"] - w["2027_350kW"]
    print("\nOptimal lap times (s)\n" + w.to_string(float_format=lambda x: f"{x:.3f}"))
    print(f"\n{df.passed.sum()} of {len(df)} schedules confirmed by Python within {TOLERANCE_S} s "
          f"(largest difference {df.replay_difference_s.abs().max():.4f} s)")
    return 0 if df.passed.all() and not failed else 1


if __name__ == "__main__":
    sys.exit(main())
