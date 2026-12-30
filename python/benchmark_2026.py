"""Benchmark the 2026-style car against real 2026 qualifying laps and
calibrate tyre friction (mu) and downforce (ClA).

Method
------
1. Targets: fastest 2026 Grand Prix qualifying lap at each 2027 circuit
   that hosted a dry 2026 qualifying session (python/poles_2026.py).
2. Uncalibrated benchmark: the 2026-style car at the original assumptions
   (mu = 1.70, ClA = 4.50 m², 100 m smoothing).
3. Response surface: lap time t_j(mu, ClA, L_s) is computed for every
   track j on a grid of mu, ClA and smoothing length L_s (the
   Savitzky-Golay window expressed in metres, see convergence_study.py).
   Runs in parallel; interpolated with cubic splines in (mu, ClA).
4. Discretisation correction: lap times are computed on the 5 m grid. The
   Richardson-extrapolated grid error Delta_j (study A method: frozen
   geometry, h = 5, 2.5, 1.25 m) is added so the fit is not absorbing
   numerical error. Delta_j is evaluated at the fitted parameters and the
   fit is repeated once.
5. Fit: for each L_s, minimise the RMS of (t_j + Delta_j - t_real_j) over
   (mu, ClA). Leave-one-out cross-validation (refit without track j, then
   predict j) gives an out-of-sample error estimate.

Usage:
    python python/benchmark_2026.py            # full run (~10 min on 4 cores)
    python python/benchmark_2026.py --quick    # coarser grid

Outputs (results/benchmark_2026/):
    benchmark_targets.csv          sources and conditions for every target
    response_surface.csv           t_j(mu, ClA, L_s)
    calibration_fits.csv           best (mu, ClA) and errors for each L_s
    calibration.json               chosen calibration (read by predict_2027.py)
    benchmark_residuals.csv        per-track sim vs real, before/after
    plots: results/plots/benchmark_2026/*.png
"""
import argparse
import json
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.interpolate import CubicSpline, RectBivariateSpline
from scipy.optimize import minimize

import build_track_geometry as btg
from circuits_2027 import get_circuit
from poles_2026 import POLES_2026, USABLE
from stage3_coupled_tyre_aero import CL_A_BASE_M2, MU_BASE, corner_speed_cap, solve_car
from vehicle_configs_revised import CAR_2026

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "benchmark_2026"
PLOTS = ROOT / "results" / "plots" / "benchmark_2026"
H = 5.0
VEGAS_CENTRELINE = ROOT / "data" / "las_vegas_centreline_resampled.csv"


def window_for(smoothing_m, h=H):
    w = int(round(smoothing_m / h)) + 1
    return w if w % 2 else w + 1


@lru_cache(maxsize=None)
def curvature(key, smoothing_m, h=H):
    """|k| on a uniform grid of spacing ~h with smoothing length in metres."""
    c = get_circuit(key)
    saved = (btg.TARGET_SPACING, btg.WINDOW_LENGTH)
    try:
        btg.TARGET_SPACING, btg.WINDOW_LENGTH = h, window_for(smoothing_m, h)
        if key == "las_vegas":
            # Project's own hand-digitised centreline (same input as stage 2).
            df = pd.read_csv(VEGAS_CENTRELINE)
            d, x, y = (df[col].to_numpy(float) for col in ("distance_m", "x_m", "y_m"))
            if np.hypot(x[-1] - x[0], y[-1] - y[0]) < 1e-6:
                d, x, y = d[:-1], x[:-1], y[:-1]
        else:
            poly = btg.load_polylines()[c.geojson_id]
            d, x, y, *_ = btg.centreline_from_polyline(poly, c.length_m)
        _, cur = btg.curvature_from_centreline(d, x, y, c.length_m)
    finally:
        btg.TARGET_SPACING, btg.WINDOW_LENGTH = saved
    return cur.absolute_curvature_per_m.to_numpy()


def lap(key, mu, cl_a, smoothing_m, car=CAR_2026, k=None):
    c = get_circuit(key)
    k = curvature(key, smoothing_m) if k is None else k
    ds = np.full(len(k), c.length_m / len(k))
    cap = corner_speed_cap(k, car, mu, cl_a)
    _, t, *_ = solve_car(cap, k, ds, car, mu, cl_a)
    return t


def _surface_task(args):
    key, mu, cl_a, ls = args
    return dict(track=key, mu=mu, cl_a=cl_a, smoothing_m=ls, lap_time_s=lap(key, mu, cl_a, ls))


def discretisation_correction(key, mu, cl_a, smoothing_m, car=CAR_2026):
    """Richardson estimate of t(h->0) - t(5 m) on frozen geometry."""
    c = get_circuit(key)
    k5 = curvature(key, smoothing_m)
    n5 = len(k5)
    s5 = np.arange(n5) * c.length_m / n5
    spline = CubicSpline(np.append(s5, c.length_m), np.append(k5, k5[0]), bc_type="periodic")
    ts = []
    for h in (5.0, 2.5, 1.25):
        n = int(round(c.length_m / h))
        s = np.arange(n) * c.length_m / n
        ts.append(lap(key, mu, cl_a, smoothing_m, car, k=np.abs(spline(s))))
    f3, f2, f1 = ts
    p = np.log(abs((f3 - f2) / (f2 - f1))) / np.log(2.0)
    f0 = f1 + (f1 - f2) / (2.0**p - 1.0)
    return f0 - f3, p


def _corr_task(args):
    key, mu, cl_a, ls = args
    d, p = discretisation_correction(key, mu, cl_a, ls)
    return key, d, p


class Surface:
    def __init__(self, df, keys, ls):
        sub = df[df.smoothing_m == ls]
        self.mu = np.sort(sub.mu.unique()); self.cla = np.sort(sub.cl_a.unique())
        self.keys = keys
        self.splines = {}
        for key in keys:
            g = sub[sub.track == key].pivot(index="mu", columns="cl_a", values="lap_time_s")
            g = g.loc[self.mu, self.cla].to_numpy()
            self.splines[key] = RectBivariateSpline(self.mu, self.cla, g, kx=3, ky=3)

    def __call__(self, key, mu, cl_a):
        return float(self.splines[key](mu, cl_a)[0, 0])

    def fit(self, targets, corr, keys=None, x0=(1.9, 6.0)):
        keys = self.keys if keys is None else keys
        bounds = [(self.mu[0], self.mu[-1]), (self.cla[0], self.cla[-1])]

        def rms(x):
            r = [self(k, *x) + corr.get(k, 0.0) - targets[k] for k in keys]
            return float(np.sqrt(np.mean(np.square(r))))

        best = None
        for m0 in np.linspace(*bounds[0], 4):
            for c0 in np.linspace(*bounds[1], 4):
                res = minimize(rms, (m0, c0), method="L-BFGS-B", bounds=bounds)
                if best is None or res.fun < best.fun:
                    best = res
        return best.x, best.fun


def stats(res):
    res = np.asarray(res)
    return dict(rmse_s=float(np.sqrt(np.mean(res**2))), mae_s=float(np.mean(np.abs(res))),
                bias_s=float(np.mean(res)), max_abs_s=float(np.max(np.abs(res))))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True); PLOTS.mkdir(parents=True, exist_ok=True)

    keys = [b.key for b in USABLE]
    targets = {b.key: b.fastest_s for b in USABLE}
    pd.DataFrame([vars(b) | {"round_2027": get_circuit(b.key).round} for b in POLES_2026]) \
        .to_csv(OUT / "benchmark_targets.csv", index=False)

    mus = np.linspace(1.5, 2.4, 5 if args.quick else 10)
    clas = np.linspace(3.0, 9.0, 5 if args.quick else 9)
    smooth = [50.0, 70.0, 100.0, 150.0]

    # Uncalibrated benchmark at the original assumptions.
    base = {k: lap(k, MU_BASE, CL_A_BASE_M2, 100.0) for k in keys}

    tasks = [(k, m, c, ls) for ls in smooth for m in mus for c in clas for k in keys]
    print(f"Response surface: {len(tasks)} lap simulations on {args.workers} workers...", flush=True)
    with Pool(args.workers) as pool:
        surf = pd.DataFrame(pool.map(_surface_task, tasks, chunksize=8))
    surf.to_csv(OUT / "response_surface.csv", index=False)

    fits, corr_by_ls = [], {}
    with Pool(args.workers) as pool:
        for ls in smooth:
            S = Surface(surf, keys, ls)
            corr = {}
            x, _ = S.fit(targets, corr)
            # Discretisation correction at the fitted point, then refit once.
            out = pool.map(_corr_task, [(k, x[0], x[1], ls) for k in keys])
            corr = {k: d for k, d, _ in out}
            x, _ = S.fit(targets, corr, x0=x)
            corr_by_ls[ls] = corr
            res = [S(k, *x) + corr[k] - targets[k] for k in keys]
            loo = []
            for k in keys:
                xk, _ = S.fit(targets, corr, keys=[j for j in keys if j != k], x0=x)
                loo.append(S(k, *xk) + corr[k] - targets[k])
            row = dict(smoothing_m=ls, mu=x[0], cl_a=x[1], at_bound=bool(
                np.isclose(x[0], mus[[0, -1]]).any() or np.isclose(x[1], clas[[0, -1]]).any()),
                **{f"fit_{k}": v for k, v in stats(res).items()},
                **{f"loo_{k}": v for k, v in stats(loo).items()},
                mean_discretisation_correction_s=float(np.mean(list(corr.values()))))
            fits.append(row)
            print(f"L_s={ls:5.0f} m: mu={x[0]:.3f} ClA={x[1]:.2f} m²  fit RMSE {row['fit_rmse_s']:.2f} s"
                  f"  LOO RMSE {row['loo_rmse_s']:.2f} s", flush=True)
    fits = pd.DataFrame(fits)
    fits.to_csv(OUT / "calibration_fits.csv", index=False)

    best = fits.loc[fits.loo_rmse_s.idxmin()]
    ls = float(best.smoothing_m)
    S = Surface(surf, keys, ls)
    corr = corr_by_ls[ls]
    rows = []
    for b in POLES_2026:
        sim_cal = S(b.key, best.mu, best.cl_a) + corr.get(b.key, 0.0) if b.usable else \
            lap(b.key, best.mu, best.cl_a, ls)
        sim_base = base.get(b.key, lap(b.key, MU_BASE, CL_A_BASE_M2, 100.0))
        rows.append(dict(track=b.key, round_2027=get_circuit(b.key).round, real_2026_s=b.fastest_s,
                         usable=b.usable, conditions=b.conditions,
                         sim_uncalibrated_s=sim_base, error_uncalibrated_s=sim_base - b.fastest_s,
                         sim_calibrated_s=sim_cal, error_calibrated_s=sim_cal - b.fastest_s,
                         discretisation_correction_s=corr.get(b.key, np.nan)))
    resid = pd.DataFrame(rows).sort_values("round_2027")
    resid.to_csv(OUT / "benchmark_residuals.csv", index=False)

    use = resid[resid.usable]
    cal = dict(smoothing_m=ls, mu=float(best.mu), cl_a_m2=float(best.cl_a), grid_m=H,
               fit_rmse_s=float(best.fit_rmse_s), loo_rmse_s=float(best.loo_rmse_s),
               uncalibrated=stats(use.error_uncalibrated_s), calibrated=stats(use.error_calibrated_s),
               discretisation_correction_s=corr, n_targets=len(keys),
               note="Fitted to 2026 fastest qualifying laps with the 2026-style car.")
    (OUT / "calibration.json").write_text(json.dumps(cal, indent=2))

    # ---- plots
    fig, axes = plt.subplots(1, 2, figsize=(15, 6))
    lim = [60, 112]
    axes[0].plot(lim, lim, "k--", lw=1)
    axes[0].scatter(use.real_2026_s, use.sim_uncalibrated_s, label=f"uncalibrated (RMSE {cal['uncalibrated']['rmse_s']:.2f} s)")
    axes[0].scatter(use.real_2026_s, use.sim_calibrated_s,
                    label=f"calibrated, mu={cal['mu']:.2f}, ClA={cal['cl_a_m2']:.2f}, L_s={ls:.0f} m "
                          f"(RMSE {cal['calibrated']['rmse_s']:.2f} s)")
    for _, r in use.iterrows():
        axes[0].annotate(r.track, (r.real_2026_s, r.sim_calibrated_s), fontsize=7, xytext=(3, 3),
                         textcoords="offset points")
    axes[0].set(xlim=lim, ylim=lim, xlabel="Real 2026 fastest qualifying lap (s)", ylabel="Simulated (s)",
                title="2026-style car vs real 2026 qualifying")
    x = np.arange(len(use))
    axes[1].bar(x - 0.2, use.error_uncalibrated_s, 0.4, label="uncalibrated")
    axes[1].bar(x + 0.2, use.error_calibrated_s, 0.4, label="calibrated")
    axes[1].axhline(0, color="k", lw=0.8)
    axes[1].set_xticks(x, use.track, rotation=60, ha="right")
    axes[1].set(ylabel="Simulated - real (s)", title="Per-track error")
    for ax in axes:
        ax.grid(True, alpha=.3); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(PLOTS / "benchmark_sim_vs_real.png", dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 6))
    mg, cg = np.meshgrid(np.linspace(mus[0], mus[-1], 120), np.linspace(clas[0], clas[-1], 120), indexing="ij")
    rmse = np.zeros_like(mg)
    for k in keys:
        rmse += (S.splines[k](mg[:, 0], cg[0, :]) + corr[k] - targets[k]) ** 2
    rmse = np.sqrt(rmse / len(keys))
    cs = ax.contourf(mg, cg, rmse, levels=np.linspace(0, 10, 21), extend="max", cmap="viridis_r")
    fig.colorbar(cs, label="RMSE vs 2026 qualifying (s)")
    ax.plot(cal["mu"], cal["cl_a_m2"], "r*", ms=14, label="best fit")
    ax.plot(MU_BASE, CL_A_BASE_M2, "wo", label="original assumption")
    ax.set(xlabel="mu", ylabel="ClA (m²)", title=f"Calibration error surface (L_s = {ls:.0f} m)")
    ax.legend(); fig.tight_layout(); fig.savefig(PLOTS / "calibration_rmse_surface.png", dpi=150); plt.close(fig)

    print("\n" + fits.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nChosen: L_s={ls:.0f} m, mu={cal['mu']:.3f}, ClA={cal['cl_a_m2']:.3f} m²")
    print(resid.to_string(index=False, float_format=lambda v: f"{v:.3f}"))


if __name__ == "__main__":
    main()
