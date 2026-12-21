"""Automated verification tests. Run from the repository root:

    python -m pytest tests -q
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))

import analytic_verification as av  # noqa: E402
from vehicle_configs_revised import CAR_2025, CAR_2026  # noqa: E402

CARS = (CAR_2025, CAR_2026)


def test_v1_corner_cap_matches_closed_form():
    _, max_err = av.case_v1()
    assert max_err < 1e-12


@pytest.mark.parametrize("car", CARS, ids=lambda c: str(c.year))
@pytest.mark.parametrize("radius", [60.0, 120.0, 500.0])
def test_v2_circle_converges_to_closed_form(car, radius):
    L = 2 * np.pi * radius
    v_exact, _ = av.circle_exact(radius, car)
    n = int(round(L / 1.0))
    k = np.full(n, 1.0 / radius)
    ds = np.full(n, L / n)
    cap = av.corner_speed_cap(k, car, av.MU, av.CLA)
    v, *_ = av.propagate(cap, k, ds, car, av.ERS_FIXED_W, av.MU, av.CLA)
    assert abs(v.mean() - v_exact) / v_exact < 1e-4


@pytest.mark.parametrize("car", CARS, ids=lambda c: str(c.year))
def test_v3_straight_first_order_convergence(car):
    _, t_ref, _ = av.straight_reference(car)
    errors = [abs(av.straight_solver(car, h)[2] - t_ref) for h in (2.5, 1.25, 0.625)]
    orders = av.observed_order([2.5, 1.25, 0.625], errors)
    assert errors[-1] < 5e-3                 # lap-time error below 5 ms at h = 0.625 m
    assert np.all((orders > 0.8) & (orders < 1.3))   # first-order scheme
