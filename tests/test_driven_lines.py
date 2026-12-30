"""Checks on the driven lines and measured circuit conditions."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))

from circuits_2027 import CIRCUITS_2027  # noqa: E402
from driven_lines import conditions, driven_curvature, path_curvature  # noqa: E402


def test_curvature_of_a_circle():
    a = np.linspace(0, 2 * np.pi, 400, endpoint=False)
    k, length = path_curvature(100 * np.column_stack([np.cos(a), np.sin(a)]))
    assert np.allclose(k, 0.01, rtol=2e-2)
    assert length == pytest.approx(200 * np.pi, rel=2e-2)


@pytest.mark.parametrize("circuit", CIRCUITS_2027, ids=lambda c: c.key)
def test_driven_line_is_a_plausible_lap(circuit):
    k, length = driven_curvature(circuit.key)
    # Shorter than the official length because drivers cut corners, but not by much.
    assert 0.97 * circuit.length_m < length < circuit.length_m
    # Any closed lap turns through at least 360 degrees.
    assert k.mean() * length > 2 * np.pi
    c = conditions().loc[circuit.key]
    assert 0.85 < c.air_density_kg_m3 < 1.3
    assert 0.85 < c.grip_factor < 1.15
