"""Code verification of the lap solver against analytic / reference solutions.

Verification asks "are we solving the model equations correctly?", not
"is the model right?" (that is validation). Each case has a solution that
is known independently of the solver:

V1  Cornering speed cap (function level)
    v_cap = sqrt( mu*g / (k - mu*rho*ClA/(2m)) ),  capped at v_top,
    and v_cap = v_top when k <= mu*rho*ClA/(2m) (downforce grows faster
    than the centripetal demand). Checked to machine precision.

V2  Steady-state constant-radius circle (full cyclic solver)
    On a circle nothing varies along s, so the converged speed is the
    steady state where the tyre force left after the lateral demand just
    balances drag plus rolling resistance (friction circle):
        (m v^2 k)^2 + (c_D v^2 + F_rr)^2 = mu^2 (m g + c_L v^2)^2
    with c_D = rho*CdA/2, c_L = rho*ClA/2. With w = v^2 this is a quadratic,
        (m^2k^2 + c_D^2 - mu^2 c_L^2) w^2 + 2(c_D F_rr - mu^2 m g c_L) w
            + (F_rr^2 - mu^2 m^2 g^2) = 0,
    solved in closed form. (Power and traction must not be limiting; this
    is checked.) Note this is *below* the V1 cap, because the cap ignores
    the tyre force needed to overcome drag. The lap time 2*pi*R / v is
    compared with the solver for several radii and grid sizes.

V3  Straight with one slow point ("drag strip", reference ODE solution)
    A 2 km cyclic straight with a single very tight point at s = 0 that caps
    the speed at v0. The exact speed profile of the model is the lower
    envelope of
        forward  (acceleration):  v dv/ds =  a_drive(v),  v(0) = v0
        backward (braking):       v dv/ds = -a_brake(v),  v(L) = v0
    integrated with scipy's DOP853 at rtol = 1e-12, which exercises the
    traction-limited, power-limited and braking regimes. The lap time is
    t = integral ds / v. The solver is run for h = 20 ... 0.3125 m, and the
    observed order of accuracy is estimated from the error against this
    reference (expected p ~ 1 for the explicit first-order update).

Usage:
    python python/analytic_verification.py

Outputs:
    results/verification/verification_v1_corner_cap.csv
    results/verification/verification_v2_circle.csv
    results/verification/verification_v3_straight.csv
    results/plots/verification/verification_*.png
"""
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

from stage3_coupled_tyre_aero import (
    CL_A_BASE_M2, MU_BASE, TOP_SPEED_MPS, braking_decel, corner_speed_cap,
    drive_accel, lap_time, propagate,
)
from vehicle_configs_revised import CAR_2025, CAR_2026

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "verification"
PLOTS = ROOT / "results" / "plots" / "verification"
MU, CLA = MU_BASE, CL_A_BASE_M2
ERS_FIXED_W = 50_000.0  # fixed lap-average ERS power so the ERS fixed point is not involved


# ------------------------------------------------------------------ V1
def cap_exact(k, car, mu=MU, cl_a=CLA):
    aero = mu * car.air_density_kg_m3 * cl_a / (2 * car.mass_kg)
    if k <= aero:
        return TOP_SPEED_MPS
    return min(TOP_SPEED_MPS, np.sqrt(mu * car.gravity_m_s2 / (k - aero)))


def case_v1():
    radii = np.array([5, 10, 20, 50, 100, 200, 300, 500, 1000, 2000, 5000, 1e5])
    rows = []
    for car in (CAR_2025, CAR_2026):
        k = 1.0 / radii
        num = corner_speed_cap(k, car, MU, CLA)
        for R, kk, vn in zip(radii, k, num):
            ve = cap_exact(kk, car)
            rows.append(dict(year=car.year, radius_m=R, v_solver_kmh=vn * 3.6, v_exact_kmh=ve * 3.6,
                             rel_error=abs(vn - ve) / ve))
    df = pd.DataFrame(rows)
    return df, df.rel_error.max()


# ------------------------------------------------------------------ V2
def circle_exact(R, car, mu=MU, cl_a=CLA):
    """Closed-form steady speed on a circle; returns (v, active_limit)."""
    m, g, rho = car.mass_kg, car.gravity_m_s2, car.air_density_kg_m3
    k = 1.0 / R
    cD = 0.5 * rho * car.drag_area_m2
    cL = 0.5 * rho * cl_a
    Frr = car.rolling_resistance_coefficient * m * g
    P = car.ice_max_power_w + min(ERS_FIXED_W, car.ers_peak_power_w)

    # (a) Tyre-limited: friction circle shared by lateral demand and drag.
    a = m**2 * k**2 + cD**2 - mu**2 * cL**2
    b = 2 * (cD * Frr - mu**2 * m * g * cL)
    c = Frr**2 - mu**2 * m**2 * g**2
    disc = b * b - 4 * a * c
    v_tyre = np.inf
    if a > 0 and disc >= 0:
        v_tyre = np.sqrt((-b + np.sqrt(disc)) / (2 * a))   # c < 0: one positive root
    # (b) Power-limited: P / v = cD v^2 + Frr  (cubic, one positive root).
    v_power = np.real([r for r in np.roots([cD, 0.0, Frr, -P]) if abs(r.imag) < 1e-9 and r.real > 0][0])
    if P / v_power > car.max_traction_force_n:
        raise ValueError("traction-limited steady state; closed form not implemented")

    v, limit = min((v_tyre, "tyre (friction circle + drag)"), (v_power, "power vs drag"),
                   (TOP_SPEED_MPS, "top-speed cap"))
    return v, limit


def case_v2():
    rows = []
    for car in (CAR_2025, CAR_2026):
        for R in (30.0, 60.0, 120.0, 250.0, 500.0):
            L = 2 * np.pi * R
            v_ex, limit = circle_exact(R, car)
            for h in (10.0, 5.0, 1.0):
                n = max(int(round(L / h)), 8)
                k = np.full(n, 1.0 / R)
                ds = np.full(n, L / n)
                cap = corner_speed_cap(k, car, MU, CLA)
                v, it, upd = propagate(cap, k, ds, car, ERS_FIXED_W, MU, CLA)
                t = lap_time(v, ds)
                t_ex = L / v_ex
                rows.append(dict(year=car.year, radius_m=R, h_m=L / n, iterations=it, active_limit=limit,
                                 v_cap_kmh=cap[0] * 3.6, v_exact_kmh=v_ex * 3.6,
                                 v_solver_mean_kmh=v.mean() * 3.6, v_solver_spread_kmh=np.ptp(v) * 3.6,
                                 lap_time_exact_s=t_ex, lap_time_solver_s=t,
                                 rel_error=abs(t - t_ex) / t_ex))
    df = pd.DataFrame(rows)
    return df, df.rel_error.max()


# ------------------------------------------------------------------ V3
STRAIGHT_L = 2000.0
V0 = 80.0 / 3.6


def straight_reference(car):
    """High-accuracy reference speed profile and lap time for V3."""
    a_fwd = lambda v: drive_accel(v, 0.0, car, ERS_FIXED_W, MU, CLA)
    a_brk = lambda v: braking_decel(v, 0.0, car, MU, CLA)
    opts = dict(method="DOP853", rtol=1e-12, atol=1e-12, dense_output=True)
    fwd = solve_ivp(lambda s, y: [a_fwd(y[0]) / y[0], 1.0 / y[0]], (0, STRAIGHT_L), [V0, 0.0], **opts)
    bwd = solve_ivp(lambda s, y: [-a_brk(y[0]) / y[0], 1.0 / y[0]], (STRAIGHT_L, 0), [V0, 0.0], **opts)
    gap = lambda s: fwd.sol(s)[0] - bwd.sol(s)[0]
    s_star = brentq(gap, 1.0, STRAIGHT_L - 1.0, xtol=1e-12)
    t_ref = fwd.sol(s_star)[1] - bwd.sol(s_star)[1]   # backward time is negative
    v_ref = lambda s: np.minimum(np.minimum(fwd.sol(s)[0], bwd.sol(s)[0]), TOP_SPEED_MPS)
    if v_ref(s_star) >= TOP_SPEED_MPS:
        raise ValueError("Top-speed cap active; reference would need a plateau")
    return v_ref, t_ref, s_star


def straight_solver(car, h):
    n = int(round(STRAIGHT_L / h))
    ds = np.full(n, STRAIGHT_L / n)
    k = np.zeros(n)
    # Curvature at s = 0 chosen so the V1 cap there equals V0 exactly.
    aero = MU * car.air_density_kg_m3 * CLA / (2 * car.mass_kg)
    k[0] = MU * car.gravity_m_s2 / V0**2 + aero
    cap = corner_speed_cap(k, car, MU, CLA)
    v, it, _ = propagate(cap, k, ds, car, ERS_FIXED_W, MU, CLA)
    s = np.arange(n) * STRAIGHT_L / n
    return s, v, lap_time(v, ds)


def observed_order(h, e):
    h, e = np.asarray(h), np.asarray(e)
    return np.log(e[:-1] / e[1:]) / np.log(h[:-1] / h[1:])


def case_v3():
    rows, profiles = [], {}
    for car in (CAR_2025, CAR_2026):
        v_ref, t_ref, s_star = straight_reference(car)
        for h in (20.0, 10.0, 5.0, 2.5, 1.25, 0.625, 0.3125):
            s, v, t = straight_solver(car, h)
            # Point 0 is the slow point; compare away from it.
            err_v = np.max(np.abs(v[1:] - v_ref(s[1:])))
            rows.append(dict(year=car.year, h_m=h, lap_time_solver_s=t, lap_time_reference_s=t_ref,
                             lap_time_error_s=t - t_ref, abs_lap_time_error_s=abs(t - t_ref),
                             max_speed_error_mps=err_v, braking_point_reference_m=s_star))
            if h in (20.0, 1.25):
                profiles[(car.year, h)] = (s, v)
        profiles[(car.year, "ref")] = v_ref
    df = pd.DataFrame(rows)
    for year, g in df.groupby("year"):
        df.loc[g.index[1:], "observed_order_lap_time"] = observed_order(g.h_m, g.abs_lap_time_error_s)
        df.loc[g.index[1:], "observed_order_speed"] = observed_order(g.h_m, g.max_speed_error_mps)
    return df, profiles


def plot_v2(df):
    fig, ax = plt.subplots(figsize=(8, 5))
    g = df[df.h_m.round(3) == df.h_m.round(3)]  # all
    for year, gg in df[df.groupby(["year", "radius_m"]).h_m.transform("min") == df.h_m].groupby("year"):
        ax.plot(gg.radius_m, gg.v_exact_kmh, "-", label=f"{year} closed form (friction circle + drag)")
        ax.plot(gg.radius_m, gg.v_solver_mean_kmh, "o", label=f"{year} solver")
        ax.plot(gg.radius_m, gg.v_cap_kmh, ":", label=f"{year} corner cap (no drag)")
    ax.set(xscale="log", xlabel="Circle radius R (m)", ylabel="Steady speed (km/h)",
           title="V2: steady-state speed on a constant-radius circle")
    ax.grid(True, which="both", alpha=.3); ax.legend(fontsize=8); fig.tight_layout()
    fig.savefig(PLOTS / "verification_v2_circle.png", dpi=150); plt.close(fig)


def plot_v3(df, profiles):
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    year = 2025
    s_f = np.linspace(0, STRAIGHT_L, 4001)
    axes[0].plot(s_f, profiles[(year, "ref")](s_f) * 3.6, "k-", lw=2, label="reference ODE (DOP853)")
    for h in (20.0, 1.25):
        s, v = profiles[(year, h)]
        axes[0].plot(s, v * 3.6, "--" if h == 20 else "-", label=f"solver h = {h} m")
    axes[0].set(xlabel="Distance (m)", ylabel="Speed (km/h)", title=f"V3: straight with a slow point ({year} car)")
    for yr, g in df.groupby("year"):
        axes[1].loglog(g.h_m, g.abs_lap_time_error_s, "o-", label=f"{yr} |lap time error| (s)")
        axes[1].loglog(g.h_m, g.max_speed_error_mps, "s--", label=f"{yr} max speed error (m/s)")
    h = df.h_m.unique()
    e0 = df[df.h_m == h.max()].abs_lap_time_error_s.mean()
    axes[1].loglog(h, e0 * h / h.max(), "k:", label="slope 1")
    axes[1].set(xlabel="Grid spacing h (m)", ylabel="Error", title="V3: error vs grid spacing")
    for ax in axes:
        ax.grid(True, which="both", alpha=.3); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(PLOTS / "verification_v3_straight.png", dpi=150); plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True); PLOTS.mkdir(parents=True, exist_ok=True)

    v1, e1 = case_v1()
    v1.to_csv(OUT / "verification_v1_corner_cap.csv", index=False)
    print(f"V1 corner cap vs closed form: max relative error {e1:.2e}")

    v2, e2 = case_v2()
    v2.to_csv(OUT / "verification_v2_circle.csv", index=False)
    plot_v2(v2)
    print(f"V2 steady circle vs closed form: max relative lap-time error {e2:.2e}")
    print(v2[["year", "radius_m", "h_m", "active_limit", "v_cap_kmh", "v_exact_kmh", "v_solver_mean_kmh", "rel_error"]]
          .to_string(index=False, float_format=lambda x: f"{x:.4g}"))

    v3, prof = case_v3()
    v3.to_csv(OUT / "verification_v3_straight.csv", index=False)
    plot_v3(v3, prof)
    print("\nV3 straight with slow point vs reference ODE:")
    print(v3[["year", "h_m", "lap_time_solver_s", "lap_time_reference_s", "lap_time_error_s",
              "observed_order_lap_time", "max_speed_error_mps", "observed_order_speed"]]
          .to_string(index=False, float_format=lambda x: f"{x:.5g}"))
    print(f"\nSaved CSVs to {OUT} and plots to {PLOTS}")


if __name__ == "__main__":
    main()
