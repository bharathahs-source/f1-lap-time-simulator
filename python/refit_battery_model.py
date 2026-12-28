"""Refit tyre grip (mu) and downforce (ClA) with the battery model.

benchmark_2026.py fitted mu and ClA with electric power spread evenly over
the lap. Optimal deployment is faster, so those values make the battery
laps too quick. This script repeats the fit against the same 19 real 2026
qualifying laps.

An optimised lap is too slow to compute on a full (mu, ClA) grid, so:
    t_battery(mu, ClA) = t_even(mu, ClA) + D
where t_even is the response surface from benchmark_2026.py and D is the
gain from optimal deployment, simulated per track at the current fit. The
fit and D are updated in turn until the fit stops moving (0.005 in mu, 0.05
m² in ClA). Reported errors use the simulated laps. The optimiser itself
repeats to about 0.06 s per track, so tighter limits would only chase noise.

    python python/refit_battery_model.py --jobs 4      (then run_deployment.py --all)

Outputs: results/benchmark_battery/{calibration.json, residuals.csv, smoothing.csv}
         results/plots/benchmark_battery/refit.png
"""
import argparse
import json
from multiprocessing import Pool

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from benchmark_2026 import OUT as EVEN, Surface, stats
from matlab_bridge import BATTERY_CALIBRATION, ENGINES, ROOT, load_calibration
from poles_2026 import USABLE
from run_deployment import TOLERANCE_S, ZONES, run_case

OUT = BATTERY_CALIBRATION.parent
PLOTS = ROOT / "results" / "plots" / "benchmark_battery"
SETTLED = (0.005, 0.05)          # change in (mu, ClA) that ends the iteration


def _lap(args):
    track, engine, cal = args
    r = run_case(track, "2026", engine, ZONES, "base", calibration=cal)
    if abs(r["replay_difference_s"]) > TOLERANCE_S:
        raise RuntimeError(f"{track}: Python replay differs by {r['replay_difference_s']:.3f} s")
    return track, r["optimal_s"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", choices=("auto",) + ENGINES, default="auto")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--start", type=float, nargs=2, metavar=("MU", "CLA"),
                    help="first guess (default: the even-power fit)")
    a = ap.parse_args()
    keys = [b.key for b in USABLE]
    real = {b.key: b.fastest_s for b in USABLE}
    surf = pd.read_csv(EVEN / "response_surface.csv")
    corr = json.loads((EVEN / "calibration.json").read_text())["discretisation_correction_s"]
    mu, cla, ls = load_calibration()
    S = Surface(surf, keys, ls)

    if a.start:
        mu, cla = a.start
    history = []
    with Pool(a.jobs) as pool:
        for step in range(6):
            sim = dict(pool.imap_unordered(_lap, [(k, a.engine, (mu, cla, ls)) for k in keys]))
            even = {k: S(k, mu, cla) + corr[k] for k in keys}
            D = {k: sim[k] - even[k] for k in keys}
            err = stats([sim[k] - real[k] for k in keys])
            history.append(dict(step=step, mu=mu, cl_a_m2=cla, **err))
            print(f"step {step}: mu={mu:.3f} ClA={cla:.2f}  simulated RMSE {err['rmse_s']:.2f} s, "
                  f"bias {err['bias_s']:+.2f} s", flush=True)
            (m, c), _ = S.fit(real, {k: corr[k] + D[k] for k in keys})
            if abs(m - mu) < SETTLED[0] and abs(c - cla) < SETTLED[1]:
                break
            mu, cla = m, c
        else:
            raise RuntimeError("Refit did not settle")

    offset = {k: corr[k] + D[k] for k in keys}
    loo = {}
    for k in keys:
        x, _ = S.fit(real, offset, keys=[j for j in keys if j != k])
        loo[k] = S(k, *x) + offset[k] - real[k]
    # Other smoothing lengths, assuming the same deployment gain D.
    other = []
    for L in sorted(surf.smoothing_m.unique()):
        x, f = Surface(surf, keys, L).fit(real, offset)
        other.append(dict(smoothing_m=L, mu=x[0], cl_a_m2=x[1], approx_rmse_s=f))
    # (mu, ClA) pairs that fit almost as well: RMSE within 5 % of the best.
    mm, cc = np.meshgrid(np.linspace(1.5, 2.4, 91), np.linspace(3, 9, 121), indexing="ij")
    rm = np.sqrt(np.mean([(S.splines[k](mm[:, 0], cc[0]) + offset[k] - real[k])**2 for k in keys], axis=0))
    near = rm <= 1.05 * rm.min()

    OUT.mkdir(parents=True, exist_ok=True); PLOTS.mkdir(parents=True, exist_ok=True)
    res = pd.DataFrame([dict(track=k, real_2026_s=real[k], simulated_s=sim[k], error_s=sim[k] - real[k],
                             loo_error_s=loo[k], deployment_gain_s=-D[k]) for k in keys])
    res.to_csv(OUT / "residuals.csv", index=False)
    pd.DataFrame(other).to_csv(OUT / "smoothing.csv", index=False)
    cal = dict(mu=float(mu), cl_a_m2=float(cla), smoothing_m=ls, fit=stats(res.error_s), loo=stats(res.loo_error_s),
               near_optimal_mu=[float(mm[near].min()), float(mm[near].max())],
               near_optimal_cl_a_m2=[float(cc[near].min()), float(cc[near].max())],
               history=history, n_targets=len(keys))
    BATTERY_CALIBRATION.write_text(json.dumps(cal, indent=2))

    fig, ax = plt.subplots(1, 2, figsize=(14, 5.5))
    f = ax[0].contourf(mm, cc, rm, levels=np.arange(2, 10.1, .5), cmap="Blues", extend="both")
    fig.colorbar(f, label="RMSE against real 2026 laps (s)")
    ax[0].contour(mm, cc, near, levels=[.5], colors="k", linewidths=1)
    old = load_calibration()
    ax[0].plot(old[0], old[1], "o", color="#d95f02", label="old fit (even power)")
    ax[0].plot(mu, cla, "*", ms=14, color="k", label="new fit (battery model)")
    ax[0].set(xlabel="Grip, mu", ylabel="Downforce, ClA (m²)", title="Outlined: within 5 % of the best fit")
    ax[0].legend()
    r = res.sort_values("error_s")
    ax[1].barh(r.track, r.error_s, color="#3182bd"); ax[1].axvline(0, color="k", lw=.8)
    ax[1].set(xlabel="Simulated - real (s)", title=f"2026 car after the refit: RMSE {cal['fit']['rmse_s']:.2f} s")
    ax[1].grid(True, axis="x", alpha=.3)
    fig.tight_layout(); fig.savefig(PLOTS / "refit.png", dpi=150); plt.close(fig)
    print(res.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(pd.DataFrame(other).to_string(index=False))
    print(json.dumps({k: v for k, v in cal.items() if k != "history"}, indent=1))


if __name__ == "__main__":
    main()
