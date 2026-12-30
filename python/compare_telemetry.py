"""Compare simulated speed with measured speed along the driven line (2026 car).

Run after run_deployment.py. The measured trace is the median of up to 16
fast qualifying laps stored in data/driven_lines/.

    python python/compare_telemetry.py austin spa        (default: every circuit with 2026 data)

Outputs: results/telemetry/speed_errors.csv
         results/plots/telemetry/<track>.png
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from circuits_2027 import get_circuit
from driven_lines import LINES
from matlab_bridge import ROOT, SHARED
from poles_2026 import USABLE

OUT = ROOT / "results" / "telemetry"
PLOTS = ROOT / "results" / "plots" / "telemetry"


def compare(track):
    line = pd.read_csv(LINES / f"{track}.csv")
    xy = line[["x_m", "y_m"]].to_numpy()
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(np.vstack([xy, xy[:1]]), axis=0).T))]
    sim = pd.read_csv(SHARED / f"{track}_deploy_2026" / "matlab_trace.csv")
    s = sim.distance_m.to_numpy()
    length = s[-1] + s[1]
    real = np.interp(s / length, d / d[-1], np.r_[line.speed_kmh, line.speed_kmh.iloc[0]])
    err = sim.speed_kmh.to_numpy() - real
    fig, ax = plt.subplots(figsize=(13, 4.5))
    ax.plot(s, real, color="k", lw=1.4, label="measured (median of fast 2026 laps)")
    ax.plot(s, sim.speed_kmh, color="#d62728", lw=1.2, label="simulated")
    ax.set(xlabel="Distance along the driven line (m)", ylabel="Speed (km/h)", xlim=(0, length), ylim=(0, 370),
           title=f"{track}: simulated and measured speed, 2026 car")
    ax.grid(True, alpha=.3); ax.legend(loc="lower right"); fig.tight_layout()
    PLOTS.mkdir(parents=True, exist_ok=True)
    fig.savefig(PLOTS / f"{track}.png", dpi=150); plt.close(fig)
    return dict(track=track, mean_abs_speed_error_kmh=np.abs(err).mean(), mean_speed_error_kmh=err.mean(),
                correlation=np.corrcoef(real, sim.speed_kmh)[0, 1])


def main():
    tracks = [get_circuit(t).key for t in sys.argv[1:]] or [b.key for b in USABLE]
    df = pd.DataFrame([compare(t) for t in tracks])
    OUT.mkdir(parents=True, exist_ok=True)
    df.round(3).to_csv(OUT / "speed_errors.csv", index=False)
    print(df.to_string(index=False, float_format=lambda v: f"{v:.2f}"))
    print(f"Mean absolute speed error: {df.mean_abs_speed_error_kmh.mean():.1f} km/h")


if __name__ == "__main__":
    main()
