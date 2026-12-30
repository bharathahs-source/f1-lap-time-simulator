"""2027 qualifying predictions from the battery model.

Combines the laps from run_deployment.py --all (run it after
refit_battery_model.py) with the real 2026 qualifying laps:
  * dry 2026 lap available: real 2026 lap + (simulated 2027 - simulated 2026),
    so most of the track-specific model error cancels;
  * otherwise: the simulated 2027 lap itself, with the leave-one-out RMSE
    without grip factors as its typical error, since those need 2026 telemetry.
The size of the 2027 downforce cut is unpublished, so ClA 0, -5 and -10 %
are all given.

    python python/predict_2027_battery.py

Outputs: results/predictions_2027/predictions_2027_battery.csv
         results/plots/predictions_2027/predictions_2027_battery.png
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from circuits_2027 import CIRCUITS_2027
from matlab_bridge import BATTERY_CALIBRATION, ROOT
from poles_2026 import BY_KEY as POLES

CUTS = {"0pct": "2027", "5pct": "2027_cla-5%", "10pct": "2027_cla-10%"}


def main():
    cal = json.loads(BATTERY_CALIBRATION.read_text())
    d = pd.read_csv(ROOT / "results" / "deployment" / "deployment_summary.csv", dtype={"car": str})
    if not all(np.allclose(d["cal_" + c], cal[c]) for c in ("mu", "cl_a_m2", "cd_a_m2")):
        raise SystemExit("deployment_summary.csv was made with another calibration; run run_deployment.py --all")
    w = d.pivot(index="track", columns="car", values="optimal_s")
    rows = []
    for c in CIRCUITS_2027:
        s, pole = w.loc[c.key], POLES.get(c.key)
        real = pole.fastest_s if pole is not None and pole.usable else None
        rows.append(dict(round=c.round, track=c.key, real_2026_s=real, sim_2026_s=s["2026"],
                         **{f"pred_2027_cla_minus_{n}_s": s[car] + (real - s["2026"] if real else 0)
                            for n, car in CUTS.items()},
                         method="delta" if real else "simulation",
                         typical_error_s=None if real else cal["loo_without_grip_factors"]["rmse_s"]))
    p = pd.DataFrame(rows)
    out = ROOT / "results" / "predictions_2027"
    p.to_csv(out / "predictions_2027_battery.csv", index=False)

    q = p[p.method == "delta"].reset_index(drop=True)
    y = np.arange(len(q))
    lo, mid, hi = (q[f"pred_2027_cla_minus_{n}_s"] - q.real_2026_s for n in CUTS)
    fig, ax = plt.subplots(figsize=(10, 7))
    ax.hlines(y, lo, hi, color="#9ecae1", lw=6, label="downforce unchanged to -10 %")
    ax.plot(mid, y, "o", color="#08306b", label="downforce -5 %")
    ax.axvline(0, color="k", lw=.8)
    ax.set_yticks(y, q.track); ax.invert_yaxis()
    ax.set(xlabel="Predicted 2027 lap - real 2026 lap (s); negative = 2027 faster",
           title="2027 qualifying against 2026, battery model")
    ax.grid(True, axis="x", alpha=.3); ax.legend(loc="upper center", bbox_to_anchor=(.5, -.09), ncol=2, frameon=False); fig.tight_layout()
    fig.savefig(ROOT / "results" / "plots" / "predictions_2027" / "predictions_2027_battery.png", dpi=150)
    print(p.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    for n, x in zip(CUTS, (lo, mid, hi)):
        print(f"ClA -{n}: 2027 minus 2026 {x.min():+.2f} to {x.max():+.2f} s, mean {x.mean():+.2f} s")


if __name__ == "__main__":
    main()
