"""Stage 3.5: coupled tyre/aero lap simulation (exploratory, not calibrated).

Reads the resampled curvature geometry and produces NEW outputs without
replacing the existing Stage 3 files. Uses a friction-circle tyre limit,
velocity-dependent downforce and drag, plus engine-power/traction limits.

Important: tyre friction and downforce coefficient are explicit assumptions.
The historical 2024 pole lap is a benchmark, not a parameter-fitting target.
"""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from vehicle_configs_revised import CAR_2025, CAR_2026, lap_averaged_ers_power

TRACK_LENGTH_M = 6201.0
INPUT = Path("data/las_vegas_curvature.csv")
OUT_DIR = Path("data")
PLOT_DIR = Path("results/plots")
SUMMARY = OUT_DIR / "las_vegas_coupled_tyre_aero_summary.csv"
PROFILES = OUT_DIR / "las_vegas_coupled_tyre_aero_profiles.csv"
PLOT = PLOT_DIR / "las_vegas_coupled_tyre_aero_profiles.png"
SENSITIVITY = OUT_DIR / "las_vegas_tyre_aero_sensitivity.csv"

# Explicit exploratory assumptions; vary these in the sensitivity study.
MU_BASE = 1.70                 # effective tyre-road friction coefficient
CL_A_BASE_M2 = 4.50            # effective downforce coefficient-area product
DRAG_AREA_SCALE = 1.0          # multiplier on each vehicle's configured drag area
TOP_SPEED_MPS = 360.0 / 3.6
TOL = 1e-7
MAX_ITER = 20000
BENCHMARK_2024_S = 92.312       # 2024 Las Vegas GP Q3 pole lap


def load_geometry(root, input_path=INPUT, track_length_m=TRACK_LENGTH_M):
    """Load a curvature CSV. Defaults reproduce the original Las Vegas run."""
    df = pd.read_csv(Path(root) / input_path)
    required = {"distance_m", "curvature_per_m"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Curvature CSV missing columns: {sorted(missing)}")
    s = df.distance_m.to_numpy(float)
    k = np.abs(df.curvature_per_m.to_numpy(float))
    if len(s) < 3 or not np.all(np.isfinite(s)) or not np.all(np.isfinite(k)):
        raise ValueError("Geometry needs at least 3 finite samples.")
    if np.any(np.diff(s) <= 0):
        raise ValueError("distance_m must be strictly increasing.")
    ds = np.empty_like(s)
    ds[:-1] = np.diff(s)
    ds[-1] = track_length_m - (s[-1] - s[0])
    if np.any(ds <= 0) or not np.isclose(ds.sum(), track_length_m, atol=0.1):
        raise ValueError(f"Invalid cyclic segment lengths; sum={ds.sum():.3f} m")
    return df, s, k, ds


def aero_load(v, car, cl_a):
    q = 0.5 * car.air_density_kg_m3 * v * v
    downforce = q * cl_a
    drag = q * car.drag_area_m2 * DRAG_AREA_SCALE
    return downforce, drag


def lateral_demand(v, kappa):
    return v * v * kappa


def corner_speed_cap(kappa, car, mu, cl_a):
    # v^2*k <= mu*(g + q*ClA/m), q=0.5*rho*v^2
    # Solve analytically for v^2; cap at the configured maximum speed.
    aero_gain = mu * 0.5 * car.air_density_kg_m3 * cl_a / car.mass_kg
    denom = kappa - aero_gain
    cap2 = np.full_like(kappa, TOP_SPEED_MPS**2)
    valid = denom > 1e-12
    cap2[valid] = np.minimum(TOP_SPEED_MPS**2, mu * car.gravity_m_s2 / denom[valid])
    return np.sqrt(np.maximum(cap2, 0.0))


def tyre_longitudinal_limit(v, kappa, car, mu, cl_a):
    downforce, _ = aero_load(v, car, cl_a)
    total_tyre_accel = mu * (car.mass_kg * car.gravity_m_s2 + downforce) / car.mass_kg
    ay = lateral_demand(v, kappa)
    return np.sqrt(np.maximum(total_tyre_accel**2 - ay**2, 0.0))


def braking_decel(v, kappa, car, mu, cl_a):
    _, drag = aero_load(v, car, cl_a)
    tyre = tyre_longitudinal_limit(v, kappa, car, mu, cl_a)
    return tyre + drag / car.mass_kg


def drive_accel(v, kappa, car, ers_avg, mu, cl_a):
    downforce, drag = aero_load(v, car, cl_a)
    tyre_limit = tyre_longitudinal_limit(v, kappa, car, mu, cl_a)
    total_power = car.ice_max_power_w + min(ers_avg, car.ers_peak_power_w)
    engine_force = min(total_power / max(v, 1.0), car.max_traction_force_n)
    usable_drive_force = min(engine_force, car.mass_kg * tyre_limit)
    rolling = car.rolling_resistance_coefficient * car.mass_kg * car.gravity_m_s2
    return (usable_drive_force - drag - rolling) / car.mass_kg


def propagate(cap, kappa, ds, car, ers_avg, mu, cl_a):
    """Cyclic forward/backward speed propagation with local force limits.

    Segment constraints use forces evaluated at the known endpoint speed.
    This is a first-order spatial integration; a smaller ds and convergence
    check are important. The model is not a full transient vehicle simulation.
    """
    v = cap.copy()
    n = len(v)
    k_mid = 0.5 * (kappa + np.roll(kappa, -1))
    for iteration in range(1, MAX_ITER + 1):
        largest = 0.0
        # Backward pass: limit speed at i so the car can reach speed at i+1.
        for i in range(n - 1, -1, -1):
            j = (i + 1) % n
            decel = braking_decel(v[j], k_mid[i], car, mu, cl_a)
            reachable = np.sqrt(max(0.0, v[j]**2 + 2.0 * decel * ds[i]))
            new = min(v[i], reachable)
            largest = max(largest, v[i] - new)
            v[i] = new
        # Forward pass: limit speed at i+1 by available drive/tyre force.
        for i in range(n):
            j = (i + 1) % n
            a_net = drive_accel(v[i], k_mid[i], car, ers_avg, mu, cl_a)
            reachable = np.sqrt(max(0.0, v[i]**2 + 2.0 * a_net * ds[i]))
            new = min(v[j], reachable)
            largest = max(largest, v[j] - new)
            v[j] = new
        if largest < TOL:
            return v, iteration, largest
    raise RuntimeError(f"{car.name}: cyclic tyre/aero solver failed to converge")

def lap_time(v, ds):
    # Segment travel time uses distance / average endpoint speed.
    vmean = 0.5 * (v + np.roll(v, -1))
    if np.any(vmean <= 0):
        raise ValueError("Non-positive segment mean speed")
    return float(np.sum(ds / vmean))


def solve_car(cap, kappa, ds, car, mu, cl_a):
    t = car.reference_lap_time_s
    for energy_it in range(1, 40):
        ers = lap_averaged_ers_power(car, t)
        v, it, update = propagate(cap, kappa, ds, car, ers, mu, cl_a)
        new_t = lap_time(v, ds)
        if abs(new_t - t) < 1e-5:
            t = new_t
            break
        t = 0.5 * (t + new_t)
    else:
        raise RuntimeError(f"{car.name}: ERS/lap-time fixed point did not converge")
    ers = lap_averaged_ers_power(car, t)
    v, it, update = propagate(cap, kappa, ds, car, ers, mu, cl_a)
    t = lap_time(v, ds)
    return v, t, ers, energy_it, it, update


def main():
    root = Path(__file__).resolve().parent
    # Uploaded scripts are stored in /mnt/data; project files are expected in
    # the user's project. Running from project root is also supported.
    candidates = [root, Path.cwd()]
    project = next((p for p in candidates if (p / INPUT).exists()), None)
    if project is None:
        raise FileNotFoundError(f"Cannot locate {INPUT}; run from project root or place script in python/.")
    df, s, kappa, ds = load_geometry(project)
    cars = (CAR_2025, CAR_2026)
    profiles, summaries = {}, []
    cap_by_car = {}
    for car in cars:
        cap_by_car[car.year] = corner_speed_cap(kappa, car, MU_BASE, CL_A_BASE_M2)
    for car in cars:
        cap = cap_by_car[car.year]
        v, t, ers, e_it, s_it, update = solve_car(cap, kappa, ds, car, MU_BASE, CL_A_BASE_M2)
        profiles[car.year] = v * 3.6
        summaries.append({
            "year": car.year, "lap_time_s": t, "benchmark_2024_pole_s": BENCHMARK_2024_S,
            "difference_to_2024_benchmark_s": t - BENCHMARK_2024_S,
            "mu_assumed": MU_BASE, "downforce_cla_m2_assumed": CL_A_BASE_M2,
            "ers_lap_average_kw": ers / 1000, "minimum_speed_kmh": float(v.min()*3.6),
            "maximum_speed_kmh": float(v.max()*3.6), "solver_iterations": s_it,
            "solver_final_update_mps": update,
        })
        print(f"\n{car.year}: {t:.3f} s | speed {v.min()*3.6:.1f}-{v.max()*3.6:.1f} km/h | ERS avg {ers/1000:.1f} kW")
    out = df[["distance_m", "curvature_per_m"]].copy()
    out["corner_speed_cap_2025_kmh"] = cap_by_car[2025] * 3.6
    out["corner_speed_cap_2026_kmh"] = cap_by_car[2026] * 3.6
    out["speed_2025_kmh"] = profiles[2025]
    out["speed_2026_kmh"] = profiles[2026]
    (project / OUT_DIR).mkdir(parents=True, exist_ok=True)
    (project / PLOT_DIR).mkdir(parents=True, exist_ok=True)
    out.to_csv(project / PROFILES, index=False)
    pd.DataFrame(summaries).to_csv(project / SUMMARY, index=False)
    fig, ax = plt.subplots(figsize=(14, 6))
    ax.plot(s, out.corner_speed_cap_2025_kmh, alpha=.35, label="2025 cornering cap")
    ax.plot(s, profiles[2025], label="2025 coupled profile")
    ax.plot(s, profiles[2026], label="2026 coupled profile")
    ax.set(xlim=(0, TRACK_LENGTH_M), xlabel="Distance along circuit (m)", ylabel="Speed (km/h)",
           title=f"Las Vegas — Coupled tyre/aero speed profiles (μ={MU_BASE:.2f}, ClA={CL_A_BASE_M2:.2f} m²)")
    ax.grid(True, alpha=.3); ax.legend(); fig.tight_layout(); fig.savefig(project / PLOT, dpi=250)
    print(f"\nSaved: {project / PROFILES}\nSaved: {project / SUMMARY}\nSaved: {project / PLOT}")
    print("CAVEAT: exploratory coefficients, no calibrated tyre data, aero balance, load sensitivity, SOC deployment or sector validation.")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
