"""Fit grip (mu) and drag (CdA) of the battery model to real 2026 qualifying.

Everything that can be measured separately is not fitted here: the driven
line, air density, downforce (ClA) and the relative grip of each circuit come
from telemetry (driven_lines.py). That leaves two numbers for 19 lap times.

An optimised lap is too slow to compute on a full (mu, CdA) grid, so:
    t_battery(mu, CdA) = t_even(mu, CdA) + D
where t_even comes from the Python solver with electric power spread evenly
and D, per track, is the measured difference at the current fit. The fit and
D are updated in turn until the fit stops moving. Reported errors use the
simulated laps, not the formula.

    python python/refit_battery_model.py --jobs 4      (then run_deployment.py --all)

Outputs: results/benchmark_battery/{calibration.json, residuals.csv}
         results/plots/benchmark_battery/refit.png
"""
import argparse
import itertools
import json
from multiprocessing import Pool

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.interpolate import RectBivariateSpline
from scipy.optimize import minimize

from benchmark_2026 import stats
from driven_lines import conditions, driven_curvature
from matlab_bridge import BATTERY_CALIBRATION, CARS, ENGINES, ROOT
from poles_2026 import USABLE
from run_deployment import TOLERANCE_S, ZONES, on_track, run_case
from stage3_coupled_tyre_aero import corner_speed_cap, solve_car

OUT = BATTERY_CALIBRATION.parent
PLOTS = ROOT / "results" / "plots" / "benchmark_battery"
MU_GRID = np.linspace(1.2, 1.9, 6)
CDA_GRID = np.linspace(0.8, 1.8, 5)
SETTLED = 0.005                     # change in mu and CdA that ends the iteration
KEYS = [b.key for b in USABLE]
REAL = {b.key: b.fastest_s for b in USABLE}


def even_lap(args):
    """Lap with even electric power. mu here already includes any grip factor."""
    track, mu, cd_a, cl_a = args
    k, length = driven_curvature(track)
    car, _, cl_a = on_track(track, CARS[2026], (1.0, cl_a, cd_a))
    ds = np.full(len(k), length / len(k))
    return solve_car(corner_speed_cap(k, car, mu, cl_a), k, ds, car, mu, cl_a)[1]


def battery_lap(args):
    track, engine, cal = args
    r = run_case(track, "2026", engine, ZONES, "base", calibration=cal)
    if abs(r["replay_difference_s"]) > TOLERANCE_S:
        raise RuntimeError(f"{track}: Python replay differs by {r['replay_difference_s']:.3f} s")
    return track, r["optimal_s"]


class Model:
    def __init__(self, surfaces, factor):
        self.surfaces, self.factor, self.D = surfaces, factor, None

    def even(self, k, mu, cd_a, use_factor=True):
        return float(self.surfaces[k](mu * (self.factor[k] if use_factor else 1.0), cd_a)[0, 0])

    def errors(self, x, keys, use_factor=True):
        return np.array([self.even(k, *x, use_factor) + self.D[k] - REAL[k] for k in keys])

    def fit(self, keys=KEYS, use_factor=True):
        f = lambda x: np.sqrt(np.mean(self.errors(x, keys, use_factor)**2))
        runs = [minimize(f, x0, method="L-BFGS-B", bounds=[(1.25, 1.75), (0.85, 1.75)])
                for x0 in ((1.4, 1.1), (1.6, 1.5))]
        return min(runs, key=lambda r: r.fun)

    def leave_one_out(self, use_factor=True):
        return [self.errors(self.fit([j for j in KEYS if j != k], use_factor).x, [k], use_factor)[0] for k in KEYS]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", choices=("auto",) + ENGINES, default="auto")
    ap.add_argument("--jobs", type=int, default=1)
    a = ap.parse_args()
    cond = conditions()
    cla = float(cond.corner_fit_cl_a_m2.iloc[0])
    mu, cda = 1.43, 1.28                     # first guess only
    with Pool(a.jobs) as pool:
        t = pool.map(even_lap, list(itertools.product(KEYS, MU_GRID, CDA_GRID, [cla])), chunksize=8)
        t = np.reshape(t, (len(KEYS), len(MU_GRID), len(CDA_GRID)))
        M = Model({k: RectBivariateSpline(MU_GRID, CDA_GRID, t[i]) for i, k in enumerate(KEYS)}, cond.grip_factor)
        for step in range(5):
            sim = dict(pool.imap_unordered(battery_lap, [(k, a.engine, (mu, cla, cda)) for k in KEYS]))
            M.D = {k: sim[k] - M.even(k, mu, cda) for k in KEYS}
            err = stats([sim[k] - REAL[k] for k in KEYS])
            print(f"step {step}: mu={mu:.3f} CdA={cda:.3f}  RMSE {err['rmse_s']:.2f} s, bias {err['bias_s']:+.2f} s", flush=True)
            m, c = M.fit().x
            if abs(m - mu) < SETTLED and abs(c - cda) < SETTLED:
                break
            mu, cda = float(m), float(c)
        else:
            raise RuntimeError("Refit did not settle")

    plain = M.fit(use_factor=False)
    res = pd.DataFrame(dict(track=KEYS, real_2026_s=[REAL[k] for k in KEYS], simulated_s=[sim[k] for k in KEYS]))
    res["error_s"] = res.simulated_s - res.real_2026_s
    res["loo_error_s"] = M.leave_one_out()
    res["error_without_grip_factors_s"] = M.errors(plain.x, KEYS, False)
    OUT.mkdir(parents=True, exist_ok=True); PLOTS.mkdir(parents=True, exist_ok=True)
    res.to_csv(OUT / "residuals.csv", index=False)
    cal = dict(mu=mu, cl_a_m2=cla, cd_a_m2=cda, fit=stats(res.error_s), loo=stats(res.loo_error_s),
               mu_without_grip_factors=float(plain.x[0]), cd_a_without_grip_factors=float(plain.x[1]),
               fit_without_grip_factors=stats(res.error_without_grip_factors_s),
               loo_without_grip_factors=stats(M.leave_one_out(False)),
               corner_speed_mu=float(cond.corner_fit_mu.iloc[0]), n_targets=len(KEYS))
    BATTERY_CALIBRATION.write_text(json.dumps(cal, indent=2))

    r = res.sort_values("error_s")
    fig, ax = plt.subplots(figsize=(9, 6.5))
    ax.barh(r.track, r.error_s, color="#3182bd"); ax.axvline(0, color="k", lw=.8)
    ax.set(xlabel="Simulated - real (s)", title=f"2026 car on the driven line: RMSE {cal['fit']['rmse_s']:.2f} s")
    ax.grid(True, axis="x", alpha=.3)
    fig.tight_layout(); fig.savefig(PLOTS / "refit.png", dpi=150); plt.close(fig)
    print(res.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(json.dumps(cal, indent=1))


if __name__ == "__main__":
    main()
