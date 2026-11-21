
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from pathlib import Path
from scipy.signal import savgol_filter


# --------------------------------------------------
# SETTINGS
# --------------------------------------------------

ROOT_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT_DIR / "data"
PLOT_DIR = ROOT_DIR / "results" / "plots"

INPUT_FILE = DATA_DIR / "las_vegas_centreline_resampled.csv"
OUTPUT_FILE = DATA_DIR / "las_vegas_curvature.csv"

TRACK_LENGTH = 6201.0
TARGET_SPACING = 5.0

# Savitzky-Golay smoothing settings
WINDOW_LENGTH = 21
POLYORDER = 3

# Curvature threshold below which radius is treated as infinite
CURVATURE_EPSILON = 1e-6

# Diagnostic threshold for unusually small estimated radii
SMALL_RADIUS_THRESHOLD = 20.0


# --------------------------------------------------
# LOAD CENTRELINE
# --------------------------------------------------

df = pd.read_csv(INPUT_FILE)

required_columns = ["distance_m", "x_m", "y_m"]

if not all(column in df.columns for column in required_columns):
    raise ValueError(
        f"Input file must contain columns: {required_columns}"
    )

distance = df["distance_m"].to_numpy(dtype=float)
x = df["x_m"].to_numpy(dtype=float)
y = df["y_m"].to_numpy(dtype=float)

if not (
    len(distance) == len(x) == len(y)
    and len(distance) >= WINDOW_LENGTH
):
    raise ValueError("Invalid centreline data.")

if not (
    np.all(np.isfinite(distance))
    and np.all(np.isfinite(x))
    and np.all(np.isfinite(y))
):
    raise ValueError("Centreline contains invalid numerical values.")

if not np.all(np.diff(distance) > 0):
    raise ValueError("Distance values must increase strictly.")


# --------------------------------------------------
# REMOVE DUPLICATED FINISH POINT
# --------------------------------------------------

if np.hypot(x[-1] - x[0], y[-1] - y[0]) < 1e-6:

    distance = distance[:-1]
    x = x[:-1]
    y = y[:-1]


# --------------------------------------------------
# CREATE UNIFORMLY SPACED PERIODIC GRID
# --------------------------------------------------

number_of_points = round(TRACK_LENGTH / TARGET_SPACING)

uniform_distance = np.linspace(
    0.0,
    TRACK_LENGTH,
    number_of_points,
    endpoint=False
)

ds = TRACK_LENGTH / number_of_points

# Extend the centreline to the finish station.
# The final point is the same physical location as the start.

distance_extended = np.append(distance, TRACK_LENGTH)
x_extended = np.append(x, x[0])
y_extended = np.append(y, y[0])

x_uniform = np.interp(
    uniform_distance,
    distance_extended,
    x_extended
)

y_uniform = np.interp(
    uniform_distance,
    distance_extended,
    y_extended
)


# --------------------------------------------------
# PERIODIC SAVITZKY-GOLAY DIFFERENTIATION
# --------------------------------------------------

# Calculate smoothed coordinates.

x_smooth = savgol_filter(
    x_uniform,
    window_length=WINDOW_LENGTH,
    polyorder=POLYORDER,
    mode="wrap"
)

y_smooth = savgol_filter(
    y_uniform,
    window_length=WINDOW_LENGTH,
    polyorder=POLYORDER,
    mode="wrap"
)

# Calculate first derivatives directly.

dx = savgol_filter(
    x_uniform,
    window_length=WINDOW_LENGTH,
    polyorder=POLYORDER,
    deriv=1,
    delta=ds,
    mode="wrap"
)

dy = savgol_filter(
    y_uniform,
    window_length=WINDOW_LENGTH,
    polyorder=POLYORDER,
    deriv=1,
    delta=ds,
    mode="wrap"
)

# Calculate second derivatives directly.

ddx = savgol_filter(
    x_uniform,
    window_length=WINDOW_LENGTH,
    polyorder=POLYORDER,
    deriv=2,
    delta=ds,
    mode="wrap"
)

ddy = savgol_filter(
    y_uniform,
    window_length=WINDOW_LENGTH,
    polyorder=POLYORDER,
    deriv=2,
    delta=ds,
    mode="wrap"
)


# --------------------------------------------------
# CALCULATE SIGNED CURVATURE
# --------------------------------------------------

denominator = (dx**2 + dy**2)**1.5

curvature = np.zeros_like(denominator)

valid = denominator > 1e-12

curvature[valid] = (
    dx[valid] * ddy[valid]
    - dy[valid] * ddx[valid]
) / denominator[valid]

absolute_curvature = np.abs(curvature)


# --------------------------------------------------
# CALCULATE LOCAL CORNER RADIUS
# --------------------------------------------------

radius = np.full_like(curvature, np.inf)

valid_curvature = absolute_curvature > CURVATURE_EPSILON

radius[valid_curvature] = (
    1.0 / absolute_curvature[valid_curvature]
)


# --------------------------------------------------
# SAVE RESULTS
# --------------------------------------------------

results = pd.DataFrame({
    "distance_m": uniform_distance,
    "x_m": x_smooth,
    "y_m": y_smooth,
    "curvature_per_m": curvature,
    "absolute_curvature_per_m": absolute_curvature,
    "radius_m": radius
})

DATA_DIR.mkdir(parents=True, exist_ok=True)
PLOT_DIR.mkdir(parents=True, exist_ok=True)

results.to_csv(
    OUTPUT_FILE,
    index=False
)


# --------------------------------------------------
# PRINT CURVATURE SUMMARY
# --------------------------------------------------

print("\nLAS VEGAS — CURVATURE ANALYSIS")
print("--------------------------------")

print(f"Number of points: {len(results)}")
print(f"Track length: {TRACK_LENGTH:.2f} m")
print(f"Spatial spacing: {ds:.3f} m")

print(f"Smoothing window: {WINDOW_LENGTH} points")
print(f"Smoothing distance: {WINDOW_LENGTH * ds:.1f} m")
print(f"Polynomial order: {POLYORDER}")

print(
    f"\nMaximum absolute curvature: "
    f"{absolute_curvature.max():.6f} 1/m"
)

print(
    f"Minimum estimated radius: "
    f"{radius[valid_curvature].min():.2f} m"
)

print(
    f"Mean absolute curvature: "
    f"{absolute_curvature.mean():.6f} 1/m"
)

print(
    f"Median absolute curvature: "
    f"{np.median(absolute_curvature):.6f} 1/m"
)


# --------------------------------------------------
# IDENTIFY UNUSUALLY SMALL RADII
# --------------------------------------------------

small_radius_indices = np.where(
    (radius < SMALL_RADIUS_THRESHOLD)
    & np.isfinite(radius)
)[0]

print("\nSMALL RADIUS DIAGNOSTICS")
print("------------------------")

print(
    f"Points with radius below "
    f"{SMALL_RADIUS_THRESHOLD:.1f} m: "
    f"{len(small_radius_indices)}"
)

if len(small_radius_indices) > 0:

    print("\nPotential curvature spikes:")

    for index in small_radius_indices:

        print(
            f"Station: {uniform_distance[index]:8.2f} m | "
            f"Curvature: {absolute_curvature[index]:.6f} 1/m | "
            f"Radius: {radius[index]:8.2f} m"
        )


# --------------------------------------------------
# PLOT 1 — CURVATURE DISTRIBUTION
# --------------------------------------------------

plt.figure(figsize=(13, 5))

plt.plot(
    uniform_distance,
    absolute_curvature,
    linewidth=1.2
)

plt.xlabel("Distance along circuit (m)")
plt.ylabel("Absolute curvature (1/m)")

plt.title(
    "Las Vegas Circuit — Curvature Distribution"
)

plt.grid(True)
plt.tight_layout()

plt.savefig(
    PLOT_DIR / "curvature_distribution.png",
    dpi=300
)


# --------------------------------------------------
# PLOT 2 — LOCAL CORNER RADIUS
# --------------------------------------------------

plt.figure(figsize=(13, 5))

plt.plot(
    uniform_distance,
    radius,
    linewidth=1.2
)

plt.xlabel("Distance along circuit (m)")
plt.ylabel("Estimated radius (m)")

plt.title(
    "Las Vegas Circuit — Local Radius Distribution"
)

plt.ylim(0, 1000)

plt.grid(True)
plt.tight_layout()

plt.savefig(
    PLOT_DIR / "radius_distribution.png",
    dpi=300
)


# --------------------------------------------------
# PLOT 3 — CENTRELINE SMOOTHING
# --------------------------------------------------

plt.figure(figsize=(9, 11))

plt.plot(
    x_uniform,
    y_uniform,
    "--",
    linewidth=0.8,
    label="Interpolated centreline"
)

plt.plot(
    x_smooth,
    y_smooth,
    linewidth=1.5,
    label="Smoothed centreline"
)

plt.xlabel("X position (m)")
plt.ylabel("Y position (m)")

plt.title(
    "Las Vegas Circuit — Centreline Smoothing"
)

plt.axis("equal")
plt.grid(True)
plt.legend()
plt.tight_layout()

plt.savefig(
    PLOT_DIR / "smoothed_centreline.png",
    dpi=300
)


# --------------------------------------------------
# DISPLAY PLOTS
# --------------------------------------------------

plt.show()


# --------------------------------------------------
# COMPLETION
# --------------------------------------------------

print("\nOUTPUT FILES")
print("------------")

print(f"Curvature data: {OUTPUT_FILE}")
print(f"Curvature plot: {PLOT_DIR / 'curvature_distribution.png'}")
print(f"Radius plot: {PLOT_DIR / 'radius_distribution.png'}")
print(f"Centreline plot: {PLOT_DIR / 'smoothed_centreline.png'}")

print("\nCurvature analysis completed successfully.")
