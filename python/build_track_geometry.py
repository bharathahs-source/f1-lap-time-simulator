"""Build centreline and curvature CSVs for every 2027 circuit.

Uses the same method as stage2_curvature_analysis.py (the Las Vegas
pipeline) so every track is treated consistently:

1. Read the circuit polyline from data/source/f1-circuits.geojson
   (longitude/latitude) and project it to local metres.
2. Scale the polyline so its closed length equals the official lap length.
3. Linearly resample onto a uniform 5 m periodic grid.
4. Periodic Savitzky-Golay smoothing/differentiation (window 21, order 3)
   and signed curvature k = (x'y'' - y'x'') / (x'^2 + y'^2)^1.5.

Outputs, per circuit, in data/tracks/<key>/:
    centreline_resampled.csv   distance_m, x_m, y_m
    curvature.csv              distance_m, x_m, y_m, curvature_per_m,
                               absolute_curvature_per_m, radius_m

Las Vegas keeps the hand-digitised data/las_vegas_curvature.csv for the
simulation; its GeoJSON version is still built here for comparison.

Usage:
    python python/build_track_geometry.py            # all circuits
    python python/build_track_geometry.py monza spa  # selected circuits
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import savgol_filter

from circuits_2027 import CIRCUITS_2027, get_circuit

ROOT_DIR = Path(__file__).resolve().parent.parent
GEOJSON = ROOT_DIR / "data" / "source" / "f1-circuits.geojson"
TRACKS_DIR = ROOT_DIR / "data" / "tracks"

TARGET_SPACING = 5.0
WINDOW_LENGTH = 21
POLYORDER = 3
CURVATURE_EPSILON = 1e-6
EARTH_RADIUS_M = 6_371_008.8


def load_polylines(path=GEOJSON):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return {f["properties"]["id"]: np.asarray(f["geometry"]["coordinates"], float)
            for f in data["features"]}


def lonlat_to_local_xy(coords):
    """Equirectangular projection about the circuit's mean latitude.

    Distortion over a few kilometres is far below the uncertainty of the
    schematic source polyline.
    """
    lon = np.radians(coords[:, 0])
    lat = np.radians(coords[:, 1])
    lat0 = lat.mean()
    x = (lon - lon[0]) * EARTH_RADIUS_M * np.cos(lat0)
    y = (lat - lat[0]) * EARTH_RADIUS_M
    return x, y


def centreline_from_polyline(coords, length_m):
    x, y = lonlat_to_local_xy(coords)
    # Drop the duplicated finish point if the polyline is explicitly closed.
    if np.hypot(x[-1] - x[0], y[-1] - y[0]) < 1e-6:
        x, y = x[:-1], y[:-1]
    # Remove consecutive duplicates (zero-length segments).
    keep = np.ones(len(x), bool)
    keep[1:] = np.hypot(np.diff(x), np.diff(y)) > 1e-6
    x, y = x[keep], y[keep]

    seg = np.hypot(np.diff(np.append(x, x[0])), np.diff(np.append(y, y[0])))
    raw_length = seg.sum()
    scale = length_m / raw_length
    x, y, seg = x * scale, y * scale, seg * scale
    distance = np.concatenate([[0.0], np.cumsum(seg[:-1])])
    return distance, x, y, raw_length, scale


def curvature_from_centreline(distance, x, y, length_m):
    n = round(length_m / TARGET_SPACING)
    s = np.linspace(0.0, length_m, n, endpoint=False)
    ds = length_m / n
    d_ext = np.append(distance, length_m)
    xu = np.interp(s, d_ext, np.append(x, x[0]))
    yu = np.interp(s, d_ext, np.append(y, y[0]))

    sg = dict(window_length=WINDOW_LENGTH, polyorder=POLYORDER, mode="wrap")
    xs, ys = savgol_filter(xu, **sg), savgol_filter(yu, **sg)
    dx = savgol_filter(xu, deriv=1, delta=ds, **sg)
    dy = savgol_filter(yu, deriv=1, delta=ds, **sg)
    ddx = savgol_filter(xu, deriv=2, delta=ds, **sg)
    ddy = savgol_filter(yu, deriv=2, delta=ds, **sg)

    denom = (dx**2 + dy**2) ** 1.5
    k = np.zeros_like(denom)
    ok = denom > 1e-12
    k[ok] = (dx[ok] * ddy[ok] - dy[ok] * ddx[ok]) / denom[ok]
    radius = np.full_like(k, np.inf)
    big = np.abs(k) > CURVATURE_EPSILON
    radius[big] = 1.0 / np.abs(k[big])

    resampled = pd.DataFrame({"distance_m": s, "x_m": xu, "y_m": yu})
    curvature = pd.DataFrame({
        "distance_m": s, "x_m": xs, "y_m": ys, "curvature_per_m": k,
        "absolute_curvature_per_m": np.abs(k), "radius_m": radius,
    })
    return resampled, curvature


def build(circuit, polylines):
    coords = polylines[circuit.geojson_id]
    distance, x, y, raw_len, scale = centreline_from_polyline(coords, circuit.length_m)
    resampled, curvature = curvature_from_centreline(distance, x, y, circuit.length_m)
    out = TRACKS_DIR / circuit.key
    out.mkdir(parents=True, exist_ok=True)
    resampled.to_csv(out / "centreline_resampled.csv", index=False)
    curvature.to_csv(out / "curvature.csv", index=False)
    r = curvature.radius_m
    print(f"R{circuit.round:02d} {circuit.key:<12} source {len(coords):4d} pts, "
          f"raw {raw_len:7.1f} m -> {circuit.length_m:7.1f} m (scale {scale:.4f}), "
          f"{len(curvature)} samples, min radius {r.min():6.1f} m")
    return curvature


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tracks", nargs="*", help="circuit keys/rounds (default: all)")
    args = ap.parse_args()
    circuits = [get_circuit(t) for t in args.tracks] if args.tracks else list(CIRCUITS_2027)
    polylines = load_polylines()
    for c in circuits:
        build(c, polylines)
    print(f"\nWrote geometry to {TRACKS_DIR}")


if __name__ == "__main__":
    main()
