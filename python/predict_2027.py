"""Predict 2027 qualifying laps from the 2026-calibrated model.

Reads results/benchmark_2026/calibration.json (run benchmark_2026.py
first) and simulates the 2026-style and 2027-style cars on all 24 circuits
of the 2027 calendar with the calibrated mu, ClA and smoothing length.

2027 car (vehicle_configs_revised.CAR_2027): ICE 420 kW (+20 kW), MGU-K
peak 300 kW (-50 kW), everything else carried over. The 2027 floor and
rear-wing changes cut downforce by an unpublished amount, so three
scenarios are run: ClA unchanged, -5 % and -10 %.

Prediction for each circuit:
  * Circuits with a dry 2026 benchmark (delta method):
        t_2027 = t_real_2026 + (t_sim_2027 - t_sim_2026)
    Track-specific model error largely cancels because the same geometry
    and coefficients are used for both cars.
  * Circuits without one (Bahrain, Jeddah, Portimao, Istanbul, and Sao
    Paulo, whose 2026 session was wet): the calibrated simulation itself,
    t_2027 = t_sim_2027, whose typical error is the leave-one-out RMSE.

All simulated times include the Richardson discretisation correction.

Usage:
    python python/predict_2027.py
Outputs:
    results/predictions_2027/predictions_2027.csv
    results/plots/predictions_2027/predictions_2027.png
"""
import json
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from benchmark_2026 import discretisation_correction, lap
from circuits_2027 import CIRCUITS_2027
from poles_2026 import BY_KEY as POLES
from vehicle_configs_revised import CAR_2026, CAR_2027

ROOT = Path(__file__).resolve().parent.parent
CAL = ROOT / "results" / "benchmark_2026" / "calibration.json"
OUT = ROOT / "results" / "predictions_2027"
PLOTS = ROOT / "results" / "plots" / "predictions_2027"
DOWNFORCE_CUTS = (0.0, 0.05, 0.10)


def _task(args):
    key, mu, cla, ls, corr = args
    if corr is None:
        corr, _ = discretisation_correction(key, mu, cla, ls)
    row = dict(track=key, discretisation_correction_s=corr,
               sim_2026_s=lap(key, mu, cla, ls, CAR_2026) + corr)
    for cut in DOWNFORCE_CUTS:
        row[f"sim_2027_cla_minus_{int(cut * 100)}pct_s"] = lap(key, mu, cla * (1 - cut), ls, CAR_2027) + corr
    return row


def main():
    cal = json.loads(CAL.read_text())
    mu, cla, ls = cal["mu"], cal["cl_a_m2"], cal["smoothing_m"]
    corr = cal["discretisation_correction_s"]
    OUT.mkdir(parents=True, exist_ok=True); PLOTS.mkdir(parents=True, exist_ok=True)

    with Pool(4) as pool:
        rows = pool.map(_task, [(c.key, mu, cla, ls, corr.get(c.key)) for c in CIRCUITS_2027])
    df = pd.DataFrame(rows)
    meta = pd.DataFrame([dict(round=c.round, track=c.key, grand_prix=c.grand_prix) for c in CIRCUITS_2027])
    df = meta.merge(df, on="track")

    real = {k: (b.fastest_s if b.usable else np.nan) for k, b in POLES.items()}
    df["real_2026_s"] = df.track.map(real)
    has = df.real_2026_s.notna()
    df["method"] = np.where(has, "delta from 2026 qualifying", "calibrated simulation")
    for cut in DOWNFORCE_CUTS:
        col = f"sim_2027_cla_minus_{int(cut * 100)}pct_s"
        pred = f"pred_2027_cla_minus_{int(cut * 100)}pct_s"
        df[pred] = np.where(has, df.real_2026_s + df[col] - df.sim_2026_s, df[col])
    df["typical_error_s"] = np.where(has, np.nan, cal["loo_rmse_s"])
    df.to_csv(OUT / "predictions_2027.csv", index=False)

    fig, ax = plt.subplots(figsize=(15, 6))
    x = np.arange(len(df))
    mid = df.pred_2027_cla_minus_5pct_s
    lo, hi = df.pred_2027_cla_minus_0pct_s, df.pred_2027_cla_minus_10pct_s
    ax.bar(x, mid, 0.6, color=np.where(has, "tab:blue", "tab:gray"), alpha=.8)
    ax.errorbar(x, mid, yerr=[mid - lo, hi - mid], fmt="none", ecolor="k", capsize=3,
                label="range: ClA unchanged to -10 %")
    ax.scatter(x[has], df.real_2026_s[has], marker="_", s=300, color="tab:red", zorder=3,
               label="real 2026 fastest qualifying lap")
    ax.set_xticks(x, [f"R{r} {t}" for r, t in zip(df["round"], df.track)], rotation=60, ha="right")
    ax.set_ylim(55, max(hi.max(), 110) * 1.03)
    ax.set(ylabel="Lap time (s)",
           title=f"Predicted 2027 qualifying laps (bars: -5 % ClA; blue = delta from 2026, grey = simulation only)\n"
                 f"calibrated mu={mu:.2f}, ClA={cla:.2f} m², smoothing {ls:.0f} m")
    ax.grid(True, axis="y", alpha=.3); ax.legend(loc="upper left"); fig.tight_layout()
    fig.savefig(PLOTS / "predictions_2027.png", dpi=150); plt.close(fig)

    cols = ["round", "track", "real_2026_s", "sim_2026_s", "pred_2027_cla_minus_0pct_s",
            "pred_2027_cla_minus_5pct_s", "pred_2027_cla_minus_10pct_s", "method"]
    print(df[cols].to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nSaved: {OUT / 'predictions_2027.csv'}\nSaved: {PLOTS / 'predictions_2027.png'}")


if __name__ == "__main__":
    main()
