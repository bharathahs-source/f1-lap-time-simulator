"""Run the Python and MATLAB lap solvers on the same cases and compare them.

Both sides read the same car, tyre/aero values and curvature (see
matlab_bridge.py) but solve the lap with different algorithms: iterated
first-order finite differences in Python, ode45 trajectories with event
detection in MATLAB. The Python time is extrapolated to zero grid spacing
from 1.25 m and 0.625 m, because the scheme is first order. The check fails
(exit code 1) if the two differ by more than the tolerance on any case.

Examples (from the repository root):
    python python/run_matlab_check.py                       # las_vegas, 2026 car
    python python/run_matlab_check.py monaco spa --year 2025
    python python/run_matlab_check.py --all --jobs 4
    python python/run_matlab_check.py --engine octave       # force an engine
    python python/run_matlab_check.py --baseline            # mu=1.70, ClA=4.50, 100 m

Outputs: results/matlab_check/solver_comparison.csv and
         results/plots/matlab_check/*.png
"""
import argparse
import sys
from multiprocessing.pool import ThreadPool, Pool

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.interpolate import CubicSpline

from benchmark_2026 import curvature
from circuits_2027 import CIRCUITS_2027, get_circuit
from matlab_bridge import (CARS, ENGINES, ROOT, available_engine, export_case,
                           load_calibration, read_result, run_matlab)
from stage3_coupled_tyre_aero import corner_speed_cap, solve_car

TOLERANCE_S = 0.03
SPACINGS = (5.0, 1.25, 0.625)
OUT = ROOT / "results" / "matlab_check"
PLOTS = ROOT / "results" / "plots" / "matlab_check"


def refined_curvature(track, smoothing_m, h):
    """|curvature| on spacing ~h: cubic spline through the 5 m samples."""
    c = get_circuit(track)
    k5 = curvature(c.key, smoothing_m)
    s5 = np.arange(len(k5)) * c.length_m / len(k5)
    spline = CubicSpline(np.append(s5, c.length_m), np.append(k5, k5[0]), bc_type="periodic")
    n = int(round(c.length_m / h))
    s = np.arange(n) * c.length_m / n
    return s, np.abs(spline(s)), np.full(n, c.length_m / n)


def python_lap(args):
    track, year, mu, cl_a, ls, h = args
    car = CARS[year]
    s, k, ds = refined_curvature(track, ls, h)
    v, t, *_ = solve_car(corner_speed_cap(k, car, mu, cl_a), k, ds, car, mu, cl_a)
    return s, v, t


def plot_case(track, year, s, v, case_dir, row):
    m = np.genfromtxt(case_dir / "matlab_profile.csv", delimiter=",", names=True)
    fig, ax = plt.subplots(2, 1, figsize=(13, 7), sharex=True, height_ratios=(3, 1))
    ax[0].plot(m["distance_m"], m["speed_kmh"], lw=2.5, color="#9ecae1", label=f"ode45: {row['matlab_s']:.3f} s")
    ax[0].plot(s, v * 3.6, lw=1, color="#08306b", label=f"Python, 0.625 m grid: {row['python_0.625m_s']:.3f} s")
    ax[0].set(ylabel="Speed (km/h)", title=f"{track}, {year} car: two independent solvers")
    ax[1].plot(s, v * 3.6 - np.interp(s, m["distance_m"], m["speed_kmh"]), lw=1, color="#08306b")
    ax[1].set(xlabel="Distance (m)", ylabel="Python - ode45\n(km/h)", xlim=(0, s[-1]))
    for a in ax:
        a.grid(True, alpha=.3)
    ax[0].legend(loc="lower right"); fig.tight_layout()
    PLOTS.mkdir(parents=True, exist_ok=True)
    fig.savefig(PLOTS / f"{track}_{year}.png", dpi=150); plt.close(fig)


def compare(tracks, year=2026, engine="auto", jobs=1, baseline=False, plots=True, shared=None):
    mu, cl_a, ls = load_calibration(baseline)
    dirs = [export_case(t, CARS[year], mu, cl_a, ls, out_dir=shared and f"{shared}/{t}_{year}") for t in tracks]
    # One process per job; each handles its share of the cases.
    jobs = max(1, min(jobs, len(dirs)))
    with ThreadPool(jobs) as pool:
        pool.map(lambda part: run_matlab("run_lap_check", part, engine), [dirs[i::jobs] for i in range(jobs)])
    tasks = [(t, year, mu, cl_a, ls, h) for t in tracks for h in SPACINGS]
    if jobs > 1:
        with Pool(jobs) as pool:
            laps = pool.map(python_lap, tasks, chunksize=1)
    else:
        laps = [python_lap(t) for t in tasks]
    rows = []
    for i, (t, d) in enumerate(zip(tracks, dirs)):
        (_, _, t5), (_, _, t1), (s, v, t0) = laps[3 * i: 3 * i + 3]
        r = read_result(d)
        extrap = 2 * t0 - t1
        row = {"track": t, "year": year, "matlab_s": r["lap_time_s"], "python_5m_s": t5,
               "python_0.625m_s": t0, "python_extrapolated_s": extrap,
               "difference_s": extrap - r["lap_time_s"], "solved_with": r["engine"]}
        rows.append(row)
        if plots:
            plot_case(t, year, s, v, d, row)
    return pd.DataFrame(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tracks", nargs="*", default=["las_vegas"])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--year", type=int, choices=sorted(CARS), default=2026)
    ap.add_argument("--engine", choices=("auto",) + ENGINES, default="auto")
    ap.add_argument("--jobs", type=int, default=1, help="parallel processes")
    ap.add_argument("--baseline", action="store_true", help="original mu, ClA and smoothing")
    ap.add_argument("--tolerance", type=float, default=TOLERANCE_S, help="seconds")
    a = ap.parse_args(argv)
    if available_engine(a.engine) is None:
        print("ERROR: no MATLAB or Octave found (see README, 'MATLAB in sync with Python').", file=sys.stderr)
        return 2
    tracks = [c.key for c in CIRCUITS_2027] if a.all else [get_circuit(t).key for t in a.tracks]
    df = compare(tracks, a.year, a.engine, a.jobs, a.baseline)
    df["passed"] = df.difference_s.abs() <= a.tolerance
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "solver_comparison.csv", index=False)
    print(df.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(f"\n{df.passed.sum()} of {len(df)} cases agree within {a.tolerance} s "
          f"(largest difference {df.difference_s.abs().max():.4f} s)")
    return 0 if df.passed.all() else 1


if __name__ == "__main__":
    sys.exit(main())
