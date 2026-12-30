"""Bridge between the Python simulator and the MATLAB code in matlab/.

Python is the single source of truth: export_case() writes the car
parameters and the curvature to shared/<track>_<year>/, and the MATLAB code
reads everything from there. run_matlab() then calls a MATLAB function on
one or more cases using the first of these that works:

    engine   MATLAB Engine for Python (pip install matlabengine)
    matlab   the matlab program (matlab -batch ...), found on the PATH, in
             the MATLAB_ROOT environment variable, or in the default macOS
             and Windows install folders. Nothing extra to install.
    octave   GNU Octave, a free program that runs the same .m files
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np

from benchmark_2026 import curvature
from circuits_2027 import get_circuit
from stage3_coupled_tyre_aero import CL_A_BASE_M2, MU_BASE, TOP_SPEED_MPS
from vehicle_configs_revised import CAR_2025, CAR_2026, CAR_2027

ROOT = Path(__file__).resolve().parent.parent
MATLAB_DIR = ROOT / "matlab"
SHARED = ROOT / "shared"
CALIBRATION = ROOT / "results" / "benchmark_2026" / "calibration.json"
BATTERY_CALIBRATION = ROOT / "results" / "benchmark_battery" / "calibration.json"
CARS = {c.year: c for c in (CAR_2025, CAR_2026, CAR_2027)}
ENGINES = ("engine", "matlab", "octave")


def load_calibration(baseline=False):
    """(mu, ClA, smoothing length) for the lap-average ERS model on the
    centreline: fitted by benchmark_2026.py, or the original assumptions."""
    if baseline:
        return MU_BASE, CL_A_BASE_M2, 100.0
    cal = json.loads(CALIBRATION.read_text())
    return cal["mu"], cal["cl_a_m2"], cal["smoothing_m"]


def export_case(track, car, mu, cl_a, smoothing_m, out_dir=None, extra=None, line=None):
    """Write case.json and geometry.csv; returns the case folder.

    line: (|curvature| on a uniform grid, length) to use instead of the centreline.
    """
    c = get_circuit(track)
    k, length = line if line is not None else (curvature(c.key, smoothing_m), c.length_m)
    d = Path(out_dir) if out_dir else SHARED / f"{c.key}_{car.year}"
    d.mkdir(parents=True, exist_ok=True)
    # Remove old MATLAB results so a failed run can never be mistaken for a new one.
    for old in d.glob("matlab_*"):
        old.unlink()
    case = {
        "track": c.key, "year": car.year, "track_length_m": length,
        "mu": mu, "cl_a_m2": cl_a, "smoothing_m": smoothing_m, "top_speed_m_s": TOP_SPEED_MPS,
        **{f: getattr(car, f) for f in (
            "mass_kg", "ice_max_power_w", "ers_peak_power_w", "ers_energy_budget_j_per_lap",
            "max_traction_force_n", "air_density_kg_m3", "drag_area_m2",
            "rolling_resistance_coefficient", "gravity_m_s2", "reference_lap_time_s")},
        **(extra or {}),
    }
    (d / "case.json").write_text(json.dumps(case, indent=2))
    s = np.arange(len(k)) * length / len(k)
    np.savetxt(d / "geometry.csv", np.column_stack([s, k]), delimiter=",",
               header="distance_m,abs_curvature_per_m", comments="", fmt="%.17g")
    return d


def available_engine(prefer="auto"):
    """Name of the engine to use, or None."""
    for name in ENGINES if prefer == "auto" else (prefer,):
        if name == "engine":
            try:
                import matlab.engine  # noqa: F401
                return name
            except Exception:  # not installed, or no matching MATLAB
                continue
        if name == "matlab" and _matlab():
            return name
        if name == "octave" and _octave():
            return name
    return None


def _matlab():
    found = shutil.which("matlab")
    if found:
        return found
    if os.environ.get("MATLAB_ROOT"):
        folders = [Path(os.environ["MATLAB_ROOT"])]
    else:  # newest release first
        folders = sorted(Path("/Applications").glob("MATLAB_R*.app"), reverse=True) \
            + sorted(Path("C:/Program Files/MATLAB").glob("R*"), reverse=True)
    for f in folders:
        for exe in ("matlab", "matlab.exe"):
            if (f / "bin" / exe).exists():
                return str(f / "bin" / exe)
    return None


def _octave():
    return shutil.which("octave-cli") or shutil.which("octave")


def run_matlab(function, case_dirs, engine="auto"):
    """Call function(caseDir) in MATLAB/Octave for every case folder."""
    name = available_engine(engine)
    if name is None:
        raise RuntimeError("No MATLAB or Octave found. Install MATLAB (and optionally "
                           "'pip install matlabengine'), or GNU Octave.")
    dirs = [str(Path(d).resolve()) for d in case_dirs]
    if name == "engine":
        import matlab.engine
        eng = matlab.engine.start_matlab()
        try:
            eng.addpath(str(MATLAB_DIR), nargout=0)
            for d in dirs:
                getattr(eng, function)(d, nargout=0)
        finally:
            eng.quit()
        return name
    q = lambda p: "'" + str(p).replace("'", "''") + "'"
    code = f"addpath({q(MATLAB_DIR)}); " + " ".join(f"{function}({q(d)});" for d in dirs)
    cmd = [_matlab(), "-batch", code] if name == "matlab" else [_octave(), "--quiet", "--no-gui", "--eval", code]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"{name} failed:\n{p.stdout}\n{p.stderr}")
    return name


def read_result(case_dir, name="matlab_summary.json"):
    return json.loads((Path(case_dir) / name).read_text())
