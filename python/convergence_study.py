"""Convergence study for the coupled tyre/aero lap solver.

Two separate questions are asked, because the production pipeline mixes
them together:

Study A - solver discretisation (grid refinement)
    The curvature field is frozen as a continuous function k(s): a periodic
    cubic spline through the production 5 m curvature samples. The solver is
    then run on uniform grids h = 20, 10, 5, 2.5, 1.25, 0.625 m (refinement
    ratio r = 2). Only the discretisation of the speed-profile ODE and the
    lap-time quadrature change, so the lap time should converge to a
    grid-independent value. From the three finest grids we compute:

        observed order    p   = ln((f3 - f2) / (f2 - f1)) / ln(r)
        Richardson value  f_0 = f1 + (f1 - f2) / (r^p - 1)
        GCI (fine grid)   GCI = Fs * |(f2 - f1) / f1| / (r^p - 1),  Fs = 1.25

    where f1 is the finest grid (Roache, 1994; Celik et al., ASME JFE 2008).
    The scheme is explicit first order in distance (v^2 update with forces at
    the known endpoint), so p ~ 1 is expected.

Study B - geometry pipeline (smoothing length)
    The Savitzky-Golay window is defined in samples, so in the original
    pipeline the physical smoothing length is (window - 1) * h. Refining h
    with the window held at 21 samples changes the *geometry*, not just the
    grid. B1 repeats the refinement with window = 21 samples (original
    behaviour); B2 holds the physical smoothing length at 100 m. B3 varies
    the window at h = 5 m. B1 vs B2 shows which convention is mesh-consistent.

Usage (from the repository root):
    python python/convergence_study.py                       # Las Vegas, Monaco, Silverstone
    python python/convergence_study.py --tracks monza spa
    python python/convergence_study.py --quick               # coarser, faster

Outputs:
    results/verification/convergence_grid.csv
    results/verification/convergence_richardson.csv
    results/verification/convergence_smoothing.csv
    results/plots/verification/convergence_*.png
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.interpolate import CubicSpline

from build_track_geometry import (
    GEOJSON, POLYORDER, centreline_from_polyline, curvature_from_centreline, load_polylines,
)
import build_track_geometry as btg
from circuits_2027 import get_circuit
from run_2027_season import curvature_path
from stage3_coupled_tyre_aero import CL_A_BASE_M2, MU_BASE, corner_speed_cap, solve_car
from vehicle_configs_revised import CAR_2025, CAR_2026

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "verification"
PLOTS = ROOT / "results" / "plots" / "verification"
CARS = (CAR_2025, CAR_2026)
FS = 1.25  # GCI safety factor for a three-grid study


def run_lap(kappa_abs, length_m, car, mu=MU_BASE, cl_a=CL_A_BASE_M2):
    n = len(kappa_abs)
    ds = np.full(n, length_m / n)
    cap = corner_speed_cap(kappa_abs, car, mu, cl_a)
    v, t, *_ = solve_car(cap, kappa_abs, ds, car, mu, cl_a)
    return t, v


def frozen_curvature(circuit):
    """Continuous periodic k(s) from the production curvature samples."""
    df = pd.read_csv(ROOT / curvature_path(circuit))
    s = df.distance_m.to_numpy(float)
    k = df.curvature_per_m.to_numpy(float)
    L = circuit.length_m
    return CubicSpline(np.append(s, L), np.append(k, k[0]), bc_type="periodic")


def richardson(h, f):
    """Three-grid Richardson analysis on the finest three grids (h sorted desc)."""
    h1, h2, h3 = h[-1], h[-2], h[-3]
    f1, f2, f3 = f[-1], f[-2], f[-3]
    r = h2 / h1
    e21, e32 = f2 - f1, f3 - f2
    ratio = e32 / e21 if e21 != 0 else np.nan
    oscillatory = ratio < 0
    p = np.log(abs(ratio)) / np.log(r) if np.isfinite(ratio) and ratio != 0 else np.nan
    f0 = f1 + (f1 - f2) / (r**p - 1) if np.isfinite(p) and p > 0 else np.nan
    gci = FS * abs(e21 / f1) / (r**p - 1) if np.isfinite(p) and p > 0 else np.nan
    return dict(r=r, observed_order_p=p, richardson_lap_time_s=f0,
                gci_fine_percent=100 * gci, gci_fine_s=gci * f1 if np.isfinite(gci) else np.nan,
                oscillatory=bool(oscillatory), f_fine_s=f1, h_fine_m=h1)


def study_grid(circuit, spacings):
    k_of_s = frozen_curvature(circuit)
    rows = []
    for h in spacings:
        n = int(round(circuit.length_m / h))
        s = np.arange(n) * circuit.length_m / n
        k = np.abs(k_of_s(s))
        for car in CARS:
            t, v = run_lap(k, circuit.length_m, car)
            rows.append(dict(track=circuit.key, study="A_frozen_geometry", year=car.year,
                             h_m=circuit.length_m / n, n=n, lap_time_s=t,
                             vmin_kmh=v.min() * 3.6, vmax_kmh=v.max() * 3.6))
            print(f"  A {circuit.key:<12} h={h:6.3f} m  {car.year}: {t:9.4f} s", flush=True)
    return rows


def geometry_curvature(circuit, polylines, h, window):
    """Rebuild curvature from the GeoJSON outline at spacing h, given window."""
    saved = (btg.TARGET_SPACING, btg.WINDOW_LENGTH)
    try:
        btg.TARGET_SPACING, btg.WINDOW_LENGTH = h, window
        d, x, y, *_ = centreline_from_polyline(polylines[circuit.geojson_id], circuit.length_m)
        _, cur = curvature_from_centreline(d, x, y, circuit.length_m)
    finally:
        btg.TARGET_SPACING, btg.WINDOW_LENGTH = saved
    return cur.absolute_curvature_per_m.to_numpy()


def odd(n):
    n = max(int(round(n)), POLYORDER + 2)
    return n if n % 2 else n + 1


def study_smoothing(circuit, polylines, spacings, windows, smooth_len_m=100.0):
    rows = []
    car = CAR_2025
    for h in spacings:
        for label, w in (("B1_window_21_samples", 21), ("B2_fixed_100m_smoothing", odd(smooth_len_m / h + 1))):
            k = geometry_curvature(circuit, polylines, h, w)
            t, _ = run_lap(k, circuit.length_m, car)
            rows.append(dict(track=circuit.key, study=label, year=car.year, h_m=circuit.length_m / len(k),
                             window_samples=w, smoothing_length_m=(w - 1) * circuit.length_m / len(k),
                             lap_time_s=t))
            print(f"  {label[:2]} {circuit.key:<12} h={h:6.3f} m window={w:3d}: {t:9.4f} s", flush=True)
    for w in windows:
        k = geometry_curvature(circuit, polylines, 5.0, w)
        t, _ = run_lap(k, circuit.length_m, car)
        rows.append(dict(track=circuit.key, study="B3_window_at_5m", year=car.year, h_m=5.0,
                         window_samples=w, smoothing_length_m=(w - 1) * 5.0, lap_time_s=t))
        print(f"  B3 {circuit.key:<12} window={w:3d} ({(w-1)*5:.0f} m): {t:9.4f} s", flush=True)
    return rows


def plot_grid(grid, rich):
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    for (track, year), g in grid.groupby(["track", "year"]):
        g = g.sort_values("h_m", ascending=False)
        rr = rich[(rich.track == track) & (rich.year == year)].iloc[0]
        line, = axes[0].plot(g.h_m, g.lap_time_s, "o-", label=f"{track} {year}")
        if np.isfinite(rr.richardson_lap_time_s):
            axes[0].axhline(rr.richardson_lap_time_s, color=line.get_color(), ls=":", lw=1)
            err = np.abs(g.lap_time_s - rr.richardson_lap_time_s)
            axes[1].loglog(g.h_m, err, "o-", color=line.get_color(),
                           label=f"{track} {year} (p={rr.observed_order_p:.2f})")
    axes[0].set(xscale="log", xlabel="Grid spacing h (m)", ylabel="Lap time (s)",
                title="Study A: lap time vs grid spacing\n(dotted: Richardson extrapolation)")
    axes[0].invert_xaxis()
    h = np.array(sorted(grid.h_m.unique()))
    ref = axes[1].get_ylim()
    e0 = np.nanmedian(np.abs(grid[grid.h_m == h.max()].lap_time_s
                             - grid[grid.h_m == h.max()].merge(rich, on=["track", "year"]).richardson_lap_time_s.values))
    axes[1].loglog(h, e0 * (h / h.max()), "k--", lw=1, label="slope 1 reference")
    axes[1].set(xlabel="Grid spacing h (m)", ylabel="|t(h) - t_Richardson| (s)",
                title="Study A: discretisation error (log-log)")
    for ax in axes:
        ax.grid(True, which="both", alpha=.3); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(PLOTS / "convergence_grid.png", dpi=150); plt.close(fig)


def plot_smoothing(sm):
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    for track, g in sm[sm.study.str.startswith("B1") | sm.study.str.startswith("B2")].groupby("track"):
        for study, gg in g.groupby("study"):
            ls = "-" if study.startswith("B1") else "--"
            axes[0].plot(gg.h_m, gg.lap_time_s, "o" + ls,
                         label=f"{track}: {'window 21 samples' if ls == '-' else 'fixed 100 m smoothing'}")
    axes[0].set(xscale="log", xlabel="Grid spacing h (m)", ylabel="Lap time, 2025 car (s)",
                title="Study B1/B2: geometry rebuilt at each h")
    axes[0].invert_xaxis()
    for track, g in sm[sm.study.str.startswith("B3")].groupby("track"):
        axes[1].plot(g.smoothing_length_m, g.lap_time_s, "o-", label=track)
    axes[1].axvline(100, color="k", ls=":", lw=1, label="production (21 x 5 m)")
    axes[1].set(xlabel="Smoothing length (window-1)*h (m)", ylabel="Lap time, 2025 car (s)",
                title="Study B3: Savitzky-Golay window sensitivity at h = 5 m")
    for ax in axes:
        ax.grid(True, which="both", alpha=.3); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(PLOTS / "convergence_smoothing.png", dpi=150); plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tracks", nargs="+", default=["las_vegas", "monaco", "silverstone"])
    ap.add_argument("--quick", action="store_true", help="drop the finest grid")
    args = ap.parse_args()
    spacings = [20, 10, 5, 2.5, 1.25] if args.quick else [20, 10, 5, 2.5, 1.25, 0.625]
    b_spacings = [10, 5, 2.5, 1.25]
    windows = [11, 15, 21, 31, 41, 61]
    OUT.mkdir(parents=True, exist_ok=True); PLOTS.mkdir(parents=True, exist_ok=True)

    circuits = [get_circuit(t) for t in args.tracks]
    polylines = load_polylines(GEOJSON)

    print("Study A: grid refinement on frozen geometry")
    grid = pd.DataFrame([r for c in circuits for r in study_grid(c, spacings)])
    rich = []
    for (track, year), g in grid.groupby(["track", "year"], sort=False):
        g = g.sort_values("h_m", ascending=False)
        rich.append(dict(track=track, year=year, **richardson(g.h_m.to_numpy(), g.lap_time_s.to_numpy())))
        rich[-1]["study"] = "A_frozen_geometry"

    print("Study B: geometry pipeline / smoothing")
    sm = pd.DataFrame([r for c in circuits for r in study_smoothing(c, polylines, b_spacings, windows)])
    for track, g in sm[sm.study == "B2_fixed_100m_smoothing"].groupby("track", sort=False):
        g = g.sort_values("h_m", ascending=False)
        rich.append(dict(track=track, year=2025, study="B2_fixed_100m_smoothing",
                         **richardson(g.h_m.to_numpy(), g.lap_time_s.to_numpy())))
    rich = pd.DataFrame(rich)

    grid.to_csv(OUT / "convergence_grid.csv", index=False)
    rich.to_csv(OUT / "convergence_richardson.csv", index=False)
    sm.to_csv(OUT / "convergence_smoothing.csv", index=False)
    plot_grid(grid, rich[rich.study == "A_frozen_geometry"]); plot_smoothing(sm)

    print("\nRichardson extrapolation (three finest grids, r = 2):")
    print(rich[["study", "track", "year", "observed_order_p", "f_fine_s", "richardson_lap_time_s",
                "gci_fine_s", "gci_fine_percent"]].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(f"\nSaved CSVs to {OUT} and plots to {PLOTS}")


if __name__ == "__main__":
    main()
