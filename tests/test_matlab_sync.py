"""Python and MATLAB must agree. Skipped when neither MATLAB nor Octave is installed."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))

import matlab_bridge as mb  # noqa: E402
import run_deployment as rd  # noqa: E402
from run_matlab_check import TOLERANCE_S, compare  # noqa: E402

pytestmark = pytest.mark.skipif(mb.available_engine() is None, reason="no MATLAB or Octave")


@pytest.fixture(scope="module")
def monaco(tmp_path_factory):
    shared = tmp_path_factory.mktemp("shared")
    return shared, compare(["monaco"], plots=False, shared=shared).iloc[0]


def test_solvers_agree(monaco):
    assert abs(monaco[1].difference_s) < TOLERANCE_S


def test_check_notices_a_changed_parameter(monaco):
    """A 1 % mass error on one side must fail the check, or the check is worthless."""
    shared, row = monaco
    d = shared / "monaco_2026"
    case = json.loads((d / "case.json").read_text())
    case["mass_kg"] *= 1.01
    (d / "case.json").write_text(json.dumps(case))
    mb.run_matlab("run_lap_check", [d])
    assert abs(row.python_extrapolated_s - mb.read_result(d)["lap_time_s"]) > TOLERANCE_S


def test_deployment_respects_battery_and_replays(tmp_path, monkeypatch):
    monkeypatch.setattr(rd, "SHARED", tmp_path)
    r = rd.run_case("monaco", "2026", "auto", 10, "base")
    out = mb.read_result(tmp_path / "monaco_deploy_2026", "matlab_deployment.json")
    limits = rd.BATTERY[2026]
    assert out["soc_min_j"] >= 0
    assert out["recharged_j"] <= limits["recharge_limit_j"]
    assert r["optimal_s"] <= r["even_power_s"] < r["no_battery_s"]
    assert abs(r["replay_difference_s"]) < rd.TOLERANCE_S


def test_faulty_schedule_is_noticed(tmp_path, monkeypatch):
    """Replaying a different schedule must not reproduce the optimiser's lap time."""
    monkeypatch.setattr(rd, "SHARED", tmp_path)
    r = rd.run_case("monaco", "2026", "auto", 10, "base")
    car, mu, cl_a = rd.on_track("monaco", rd.CARS[2026], rd.load_battery_calibration())
    t, *_ = rd.replay("monaco", car, rd.BATTERY[2026], mu, cl_a, [0.0], [0.0], 1.25)
    assert t - r["optimal_s"] > 10 * rd.TOLERANCE_S
