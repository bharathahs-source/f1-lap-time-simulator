"""Driven line, corner speeds and grip per circuit, from public telemetry.

The simulator used to follow the published circuit outline (the centreline).
Drivers cut corners to a larger radius and a shorter path, by an amount that
differs between circuits, so the centreline made some circuits far too slow.
This module replaces it with the line the cars actually drove.

Running it rebuilds, from telemetry repositories cloned locally:
    data/driven_lines/<track>.csv     position and speed every 5 m (median of up to 16 fast laps)
    data/corner_speeds_2026.csv       measured speed and curvature at each corner
    data/circuit_conditions.csv       air density, grip factor and source session

    git clone --depth 1 --filter=blob:none --no-checkout \\
        https://github.com/TracingInsights/2026 telemetry/2026     (also 2025 and 2021)
    python python/driven_lines.py --telemetry telemetry

Source: TracingInsights (Apache-2.0), extracted from F1 live timing with
FastF1. Position is sampled about 4 times a second. Bahrain, Jeddah and Sao
Paulo use 2025 qualifying, Portimao and Istanbul 2021, because 2026 has no
dry qualifying there: their line is used, but their corner speeds are not,
since those were different cars.

Grip factor: at each corner taken off full throttle the tyre is assumed to be
at its limit, so v^2 k = mu f (g + rho ClA v^2 / 2m). One mu and ClA are
fitted to all corners together with one factor f per circuit. Each factor is
then pulled towards 1 according to how uncertain it is (empirical Bayes).
Lap times are not used.
"""
import argparse
import json
import subprocess
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
from scipy.signal import argrelmax, savgol_filter
from scipy.spatial import cKDTree

import build_track_geometry as btg
from circuits_2027 import CIRCUITS_2027, get_circuit
from poles_2026 import BY_KEY as POLES
from vehicle_configs_revised import CAR_2026

ROOT = Path(__file__).resolve().parent.parent
LINES = ROOT / "data" / "driven_lines"
CONDITIONS = ROOT / "data" / "circuit_conditions.csv"
CORNERS = ROOT / "data" / "corner_speeds_2026.csv"
GRID_M, SMOOTHING_M = 5.0, 50.0
N_LAPS = 16

EVENTS = {
    "melbourne": "Australian", "shanghai": "Chinese", "suzuka": "Japanese", "miami": "Miami",
    "montreal": "Canadian", "monaco": "Monaco", "spielberg": "Austrian", "silverstone": "British",
    "spa": "Belgian", "hungaroring": "Hungarian", "monza": "Italian", "madring": "Spanish",
    "baku": "Azerbaijan", "singapore": "Singapore", "austin": "United States",
    "mexico_city": "Mexico City", "las_vegas": "Las Vegas", "lusail": "Qatar", "yas_marina": "Abu Dhabi",
    "bahrain": "Bahrain", "jeddah": "Saudi Arabian", "sao_paulo": "São Paulo",
    "portimao": "Portuguese", "istanbul": "Turkish",
}
YEAR = {"bahrain": 2025, "jeddah": 2025, "sao_paulo": 2025, "portimao": 2021, "istanbul": 2021}


# ------------------------------------------------------------- used by the simulator
def path_curvature(xy, smoothing_m=SMOOTHING_M, h=GRID_M):
    """(|curvature| on a uniform grid of about h metres, path length)."""
    closed = np.vstack([xy, xy[:1]])
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(closed, axis=0).T))]
    n = round(d[-1] / h)
    u = np.arange(n) * d[-1] / n
    x, y = (np.interp(u, d, closed[:, i]) for i in (0, 1))
    w = int(round(smoothing_m / h)) + 1
    kw = dict(window_length=w + (w % 2 == 0), polyorder=3, delta=d[-1] / n, mode="wrap")
    xs, ys = savgol_filter(x, **kw), savgol_filter(y, **kw)
    length = np.hypot(np.diff(np.r_[xs, xs[0]]), np.diff(np.r_[ys, ys[0]])).sum()
    dx, dy = savgol_filter(x, deriv=1, **kw), savgol_filter(y, deriv=1, **kw)
    ax, ay = savgol_filter(x, deriv=2, **kw), savgol_filter(y, deriv=2, **kw)
    return np.abs(dx * ay - dy * ax) / (dx**2 + dy**2)**1.5, float(length)


def driven_curvature(track, smoothing_m=SMOOTHING_M):
    return path_curvature(pd.read_csv(LINES / f"{track}.csv")[["x_m", "y_m"]].to_numpy(), smoothing_m)


def conditions():
    return pd.read_csv(CONDITIONS, index_col="track")


# ------------------------------------------------------------- building the data
class Repo:
    def __init__(self, folder, year):
        self.path = Path(folder) / str(year)

    def _git(self, *args):
        return subprocess.run(["git", "-C", str(self.path), *args], capture_output=True, check=True).stdout

    def json(self, path):
        return json.loads(self._git("show", f"HEAD:{path}"))

    def commit(self):
        return self._git("rev-parse", "HEAD").decode().strip()


def fast_laps(repo, track):
    """Fastest qualifying laps (at most two per driver, within 2 % of the best)."""
    base = f"{unicodedata.normalize('NFC', EVENTS[track])} Grand Prix/Qualifying"
    times = []
    for d in repo.json(f"{base}/drivers.json")["drivers"]:
        try:
            lt = repo.json(f"{base}/{d['driver']}/laptimes.json")
        except subprocess.CalledProcessError:
            continue
        mine = sorted((t, d["driver"], lap, end) for t, lap, end in zip(lt["time"], lt["lap"], lt["sesT"]) if t != "None")
        times += mine[:2]
    times = [t for t in sorted(times) if t[0] <= 1.02 * min(times)[0]][:N_LAPS]
    laps = []
    for t, d, lap, end in times:
        tel = repo.json(f"{base}/{d}/{lap}_tel.json")["tel"]
        laps.append(dict(time=t, xy=np.column_stack([tel["x"], tel["y"]]).astype(float) / 10,   # dm to m
                         v=np.asarray(tel["speed"], float) / 3.6, throttle=np.asarray(tel["throttle"], float)))
    w = repo.json(f"{base}/weather.json")
    i = int(np.argmin(np.abs(np.asarray(w["wT"], float) - float(times[0][3]))))
    density = w["wP"][i] * 100 / (287.05 * (w["wAT"][i] + 273.15))
    return laps, density


def similarity(P, Q):
    """Least-squares scale, rotation and shift taking P onto Q."""
    mp, mq = P.mean(0), Q.mean(0)
    U, S, Vt = np.linalg.svd((P - mp).T @ (Q - mq))
    R = (U @ Vt).T
    c = S.sum() / ((P - mp)**2).sum()
    return lambda X: c * (X @ R.T) + mq - c * R @ mp


def centreline(track):
    c = get_circuit(track)
    s, x, y, *_ = btg.centreline_from_polyline(btg.load_polylines()[c.geojson_id], c.length_m)
    n = round(c.length_m)
    q, e = np.arange(n) * c.length_m / n, np.r_[s, c.length_m]
    return np.column_stack([np.interp(q, e, np.r_[x, x[0]]), np.interp(q, e, np.r_[y, y[0]])])


def align(P, C):
    """Map telemetry coordinates onto the centreline: coarse search, then ICP."""
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    u = np.linspace(0, 1, 400, endpoint=False)
    Pu = np.column_stack([np.interp(u * d[-1], d, P[:, i]) for i in (0, 1)])
    best = (np.inf, None, 0)
    for sense in (1, -1):                      # the outline may run the other way round
        for shift in np.arange(0, 1, .01):
            Q = C[np.round((sense * u + shift) * len(C)).astype(int) % len(C)]
            f = similarity(Pu, Q)
            e = np.mean(np.sum((f(Pu) - Q)**2, 1))
            if e < best[0]:
                best = (e, f, sense)
    _, f, sense = best
    tree = cKDTree(C)
    for _ in range(60):
        dist, i = tree.query(f(P))
        ok = dist < np.percentile(dist, 90)
        f = similarity(P[ok], C[i[ok]])
    return f, sense


def along(tree, n, XY):
    """Index along a closed path for each sample, increasing; and the samples kept."""
    z = np.maximum.accumulate(np.unwrap(tree.query(XY)[1], period=n))
    keep = np.r_[True, np.diff(z) > 0]
    return z[keep], keep


def on_grid(z, y, n):
    g = np.arange(n) + n * np.floor(z[0] / n)
    return np.interp(np.where(g < z[0], g + n, g), z, y)


def process(track, folder):
    repo = Repo(folder, YEAR.get(track, 2026))
    laps, density = fast_laps(repo, track)
    if track not in YEAR and abs(laps[0]["time"] - POLES[track].fastest_s) > 0.002:
        raise ValueError(f"{track}: fastest telemetry lap is not the benchmark lap")
    C = centreline(track)
    f, sense = align(laps[0]["xy"], C)
    C = C if sense > 0 else C[::-1]            # index in the driving direction
    tree = cKDTree(C)
    st = np.arange(0, len(C), int(GRID_M))
    paths, speeds = [], []
    for lap in laps:
        XY = f(lap["xy"])
        z, keep = along(tree, len(C), XY)
        paths.append(np.column_stack([on_grid(z, XY[keep, i], len(C))[st] for i in (0, 1)]))
        speeds.append(on_grid(z, lap["v"][keep], len(C))[st] * 3.6)
    line = np.median(paths, axis=0)
    speed = np.median(speeds, axis=0)

    k, length = path_curvature(line)
    n = len(k)
    closed = np.vstack([line, line[:1]])
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(closed, axis=0).T))]
    u = np.arange(n) * d[-1] / n
    tree = cKDTree(np.column_stack([np.interp(u, d, closed[:, i]) for i in (0, 1)]))
    V, H = [], []
    for lap in laps:
        z, keep = along(tree, n, f(lap["xy"]))
        V.append(on_grid(z, lap["v"][keep], n)); H.append(on_grid(z, lap["throttle"][keep], n))
    v, h = np.median(V, 0), np.median(H, 0)
    corners = []
    for p in argrelmax(k, order=6, mode="wrap")[0]:
        w = np.arange(p - 3, p + 4) % n
        if k[p] > 0.008:
            corners.append(dict(track=track, distance_m=p * length / n, curvature_per_m=k[p],
                                speed_kmh=v[w].min() * 3.6, min_throttle_pct=h[w].min()))
    print(f"{track:<12} {len(laps)} laps, line {length:.0f} m (official {get_circuit(track).length_m:.0f} m), "
          f"air {density:.3f} kg/m3", flush=True)
    return track, np.column_stack([line, speed]), length, density, corners, len(laps), f"{repo.path.name}, {repo.commit()[:10]}"


def grip_factors(corners, density):
    """(mu, ClA, table of factors) from corners taken off full throttle."""
    r = corners[(corners.min_throttle_pct < 60)].reset_index(drop=True)
    tracks = sorted(r.track.unique())
    i = r.track.map({t: j for j, t in enumerate(tracks)}).to_numpy()
    v2 = (r.speed_kmh.to_numpy() / 3.6)**2
    a = v2 * r.curvature_per_m.to_numpy()
    c = 0.5 * r.track.map(density).to_numpy() / CAR_2026.mass_kg
    miss = lambda p: np.log(a / (p[0] * (CAR_2026.gravity_m_s2 + c * p[1] * v2))) - p[2 + i]
    p = least_squares(lambda p: np.r_[miss(p), 100 * p[2:].mean()], np.r_[1.5, 7, np.zeros(len(tracks))],
                      loss="soft_l1", f_scale=0.1).x
    scatter = 1.4826 * np.median(np.abs(miss(p)))
    n = np.bincount(i)
    se2 = 1.1 * scatter**2 / n                  # 1.1: efficiency of the robust fit
    spread2 = max(np.var(p[2:], ddof=1) - se2.mean(), 0.0)
    keep = spread2 / (spread2 + se2)
    return p[0], p[1], pd.DataFrame(dict(grip_factor_raw=np.exp(p[2:]), grip_factor=np.exp(p[2:] * keep),
                                         corners_used=n), index=tracks)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--telemetry", required=True, help="folder holding the cloned 2026, 2025 and 2021 repositories")
    a = ap.parse_args()
    LINES.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        out = list(pool.map(lambda c: process(c.key, a.telemetry), CIRCUITS_2027))
    for track, line, *_ in out:
        pd.DataFrame(line, columns=["x_m", "y_m", "speed_kmh"]).round(2).to_csv(LINES / f"{track}.csv", index=False)
    cond = pd.DataFrame([dict(track=t, line_length_m=L, air_density_kg_m3=rho, laps=n, telemetry=src)
                         for t, _, L, rho, _, n, src in out]).set_index("track")
    corners = pd.DataFrame([c for o in out if o[0] not in YEAR for c in o[4]])
    mu, cla, f = grip_factors(corners, cond.air_density_kg_m3)
    cond = cond.join(f)
    cond.grip_factor = cond.grip_factor.fillna(1.0)
    cond["corner_fit_mu"], cond["corner_fit_cl_a_m2"] = mu, cla
    corners.round(5).to_csv(CORNERS, index=False)
    cond.round(5).to_csv(CONDITIONS)
    print(f"Corner speeds alone give mu={mu:.3f}, ClA={cla:.2f} m2")
    print(cond[["grip_factor_raw", "grip_factor", "corners_used"]].round(3).to_string())


if __name__ == "__main__":
    main()
