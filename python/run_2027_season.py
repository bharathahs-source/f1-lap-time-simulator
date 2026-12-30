"""Run the coupled tyre/aero lap simulation on any or all 2027 circuits.

Physics is unchanged: it reuses the functions in stage3_coupled_tyre_aero.py
with the same assumptions (mu, ClA, vehicle configs). Only the track
geometry and lap length change from circuit to circuit.

Examples (from the repository root):
    python python/run_2027_season.py --list            # show the calendar
    python python/run_2027_season.py monza             # one circuit
    python python/run_2027_season.py 8 spa suzuka      # by round or name
    python python/run_2027_season.py --all             # all 24 rounds
    python python/run_2027_season.py --all --no-plots  # faster, CSVs only
    python python/run_2027_season.py                   # interactive picker

Outputs:
    results/tracks/<key>/profiles.csv           speed traces per car
    results/tracks/<key>/summary.csv            lap time etc. per car
    results/plots/tracks/<key>_profiles.png     speed-profile plot
    results/season_2027_summary.csv             all circuits run (with --all)
    results/plots/season_2027_lap_times.png     bar chart (with --all)

Run python/build_track_geometry.py first if data/tracks/ is missing.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from circuits_2027 import CIRCUITS_2027, get_circuit
from vehicle_configs_revised import CAR_2025, CAR_2026
from stage3_coupled_tyre_aero import (
    CL_A_BASE_M2, MU_BASE, corner_speed_cap, load_geometry, solve_car,
)

ROOT = Path(__file__).resolve().parent.parent
TRACKS_DIR = Path("data/tracks")
RESULTS_DIR = ROOT / "results"
CARS = (CAR_2025, CAR_2026)


def curvature_path(circuit):
    if circuit.curvature_override:
        return Path(circuit.curvature_override)
    return TRACKS_DIR / circuit.key / "curvature.csv"


def simulate(circuit, make_plot=True, mu=MU_BASE, cl_a=CL_A_BASE_M2):
    path = curvature_path(circuit)
    if not (ROOT / path).exists():
        raise FileNotFoundError(f"{path} not found. Run: python python/build_track_geometry.py")
    df, s, kappa, ds = load_geometry(ROOT, path, circuit.length_m)

    out = df[["distance_m", "curvature_per_m"]].copy()
    rows = []
    for car in CARS:
        cap = corner_speed_cap(kappa, car, mu, cl_a)
        v, t, ers, _, iters, update = solve_car(cap, kappa, ds, car, mu, cl_a)
        out[f"corner_speed_cap_{car.year}_kmh"] = cap * 3.6
        out[f"speed_{car.year}_kmh"] = v * 3.6
        rows.append({
            "round": circuit.round, "track": circuit.key, "grand_prix": circuit.grand_prix,
            "circuit": circuit.circuit, "length_m": circuit.length_m, "year": car.year,
            "lap_time_s": t, "average_speed_kmh": circuit.length_m / t * 3.6,
            "minimum_speed_kmh": float(v.min() * 3.6), "maximum_speed_kmh": float(v.max() * 3.6),
            "ers_lap_average_kw": ers / 1000, "benchmark_s": circuit.benchmark_s,
            "benchmark_label": circuit.benchmark_label,
            "difference_to_benchmark_s": (t - circuit.benchmark_s) if circuit.benchmark_s else np.nan,
            "geometry_source": "hand-digitised (project)" if circuit.curvature_override
                               else f"f1-circuits GeoJSON {circuit.geojson_id}",
            "mu_assumed": mu, "downforce_cla_m2_assumed": cl_a,
            "solver_iterations": iters, "solver_final_update_mps": update,
        })

    track_dir = RESULTS_DIR / "tracks" / circuit.key
    track_dir.mkdir(parents=True, exist_ok=True)
    out.to_csv(track_dir / "profiles.csv", index=False)
    summary = pd.DataFrame(rows)
    summary.to_csv(track_dir / "summary.csv", index=False)

    if make_plot:
        plot_dir = RESULTS_DIR / "plots" / "tracks"
        plot_dir.mkdir(parents=True, exist_ok=True)
        fig, ax = plt.subplots(figsize=(14, 6))
        ax.plot(s, out.corner_speed_cap_2025_kmh, alpha=.35, label="2025 cornering cap")
        ax.plot(s, out.speed_2025_kmh, label=f"2025 profile ({rows[0]['lap_time_s']:.3f} s)")
        ax.plot(s, out.speed_2026_kmh, label=f"2026 profile ({rows[1]['lap_time_s']:.3f} s)")
        ax.set(xlim=(0, circuit.length_m), ylim=(0, 380), xlabel="Distance along circuit (m)",
               ylabel="Speed (km/h)",
               title=f"R{circuit.round} {circuit.grand_prix} - {circuit.circuit} "
                     f"(mu={mu:.2f}, ClA={cl_a:.2f} m²)")
        ax.grid(True, alpha=.3); ax.legend(loc="lower right"); fig.tight_layout()
        fig.savefig(plot_dir / f"{circuit.key}_profiles.png", dpi=150)
        plt.close(fig)
    return summary


def season_plot(season):
    wide = season.pivot_table(index=["round", "track"], columns="year", values="lap_time_s").reset_index()
    fig, ax = plt.subplots(figsize=(14, 6))
    x = np.arange(len(wide))
    ax.bar(x - 0.2, wide[2025], 0.4, label="2025-style car")
    ax.bar(x + 0.2, wide[2026], 0.4, label="2026-style car")
    ax.set_xticks(x, [f"R{r} {t}" for r, t in zip(wide["round"], wide["track"])], rotation=60, ha="right")
    ax.set(ylabel="Simulated lap time (s)", title="2027 calendar - simulated qualifying lap times")
    ax.set_ylim(0, wide[[2025, 2026]].to_numpy().max() * 1.08)
    ax.grid(True, axis="y", alpha=.3); ax.legend(); fig.tight_layout()
    path = RESULTS_DIR / "plots" / "season_2027_lap_times.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150); plt.close(fig)
    return path


def print_calendar():
    print("2027 calendar (round  key  Grand Prix  length  dates)")
    for c in CIRCUITS_2027:
        print(f"  {c.round:>2}  {c.key:<12} {c.grand_prix:<26} {c.length_m/1000:.3f} km  {c.dates_2027}")


def pick_interactively():
    print_calendar()
    text = input("\nEnter round numbers or keys (space separated), or 'all': ").strip()
    if text.lower() in ("all", "*"):
        return list(CIRCUITS_2027)
    return [get_circuit(t) for t in text.replace(",", " ").split()]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tracks", nargs="*", help="circuit keys, round numbers or name fragments")
    ap.add_argument("--all", action="store_true", help="run every 2027 circuit")
    ap.add_argument("--list", action="store_true", help="list circuits and exit")
    ap.add_argument("--no-plots", action="store_true", help="skip per-track plots")
    ap.add_argument("--mu", type=float, default=MU_BASE, help=f"tyre friction (default {MU_BASE})")
    ap.add_argument("--cla", type=float, default=CL_A_BASE_M2, help=f"downforce ClA m² (default {CL_A_BASE_M2})")
    args = ap.parse_args(argv)

    if args.list:
        print_calendar(); return
    if args.all:
        circuits = list(CIRCUITS_2027)
    elif args.tracks:
        circuits = [get_circuit(t) for t in args.tracks]
    else:
        circuits = pick_interactively()

    results = []
    print(f"\n{'Rnd':<4}{'Circuit':<14}{'2025 car':>10}{'2026 car':>10}{'Vmin':>8}{'Vmax':>8}  (2026 speeds, km/h)")
    for c in circuits:
        summ = simulate(c, make_plot=not args.no_plots, mu=args.mu, cl_a=args.cla)
        t25, t26 = summ.lap_time_s.tolist()
        r26 = summ.iloc[1]
        line = (f"R{c.round:<3}{c.key:<14}{t25:>9.3f}s{t26:>9.3f}s"
                f"{r26.minimum_speed_kmh:>8.1f}{r26.maximum_speed_kmh:>8.1f}")
        if c.benchmark_s:
            line += f"   ref {c.benchmark_s:.3f}s ({c.benchmark_label})"
        print(line, flush=True)
        results.append(summ)

    if len(results) > 1:
        season = pd.concat(results, ignore_index=True)
        name = "season_2027_summary.csv" if args.all else "selected_tracks_summary.csv"
        season.to_csv(RESULTS_DIR / name, index=False)
        print(f"\nSaved: {RESULTS_DIR / name}")
        if args.all:
            print(f"Saved: {season_plot(season)}")
    print("CAVEAT: exploratory model, uncalibrated coefficients, schematic track geometry.")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, FileNotFoundError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
