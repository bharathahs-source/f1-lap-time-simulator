from dataclasses import dataclass

@dataclass(frozen=True)
class Vehicle:
    name: str
    year: int
    mass_kg: float
    ice_max_power_w: float
    ers_peak_power_w: float
    ers_energy_budget_j_per_lap: float
    max_traction_force_n: float
    air_density_kg_m3: float
    drag_area_m2: float
    rolling_resistance_coefficient: float = 0.015
    gravity_m_s2: float = 9.81
    reference_lap_time_s: float = 90.0

    @property
    def electrical_max_power_w(self):
        # Compatibility alias for older scripts; this is PEAK power.
        return self.ers_peak_power_w

def lap_averaged_ers_power(car, lap_time_s=None):
    """Energy-limited lap-average proxy; not a resolved battery-SOC model."""
    t = car.reference_lap_time_s if lap_time_s is None else lap_time_s
    if t <= 0:
        raise ValueError("lap_time_s must be positive")
    return min(car.ers_peak_power_w, car.ers_energy_budget_j_per_lap / t)

# Regulatory values are separated from assumed vehicle parameters.
CAR_2025 = Vehicle(
    name="2025 Regulation (simplified)", year=2025, mass_kg=800.0,
    ice_max_power_w=550_000.0, ers_peak_power_w=120_000.0,
    ers_energy_budget_j_per_lap=4_000_000.0,
    max_traction_force_n=12_000.0, air_density_kg_m3=1.225,
    drag_area_m2=1.00,
)

# 2026: 350 kW MGU-K peak; 4 MJ maximum SoC window.
# 7 MJ is used as a qualifying per-lap energy-availability proxy following
# the April 2026 recharge refinement. It is NOT a claim that this equals
# the complete legal per-lap deployment allowance.
CAR_2026 = Vehicle(
    name="2026 Regulation (simplified)", year=2026, mass_kg=768.0,
    ice_max_power_w=400_000.0, ers_peak_power_w=350_000.0,
    ers_energy_budget_j_per_lap=7_000_000.0,
    max_traction_force_n=12_000.0, air_density_kg_m3=1.225,
    drag_area_m2=0.90,
)

# 2027: changes agreed by the FIA for 2027 (reported December 2026):
# ICE 400 -> 420 kW (fuel energy flow +5 %), MGU-K peak 350 -> 300 kW,
# max harvest 350 -> 375 kW, power split 53:47 -> 58:42. No minimum-mass
# change was reported, so mass and drag area are carried over from 2026.
# The floor/rear-wing changes reduce downforce by an amount not published;
# it is applied as a scenario on ClA in predict_2027.py, not here.
# The 7 MJ energy proxy is kept: the higher harvest limit could raise it,
# but no per-lap figure was published.
CAR_2027 = Vehicle(
    name="2027 Regulation (simplified)", year=2027, mass_kg=768.0,
    ice_max_power_w=420_000.0, ers_peak_power_w=300_000.0,
    ers_energy_budget_j_per_lap=7_000_000.0,
    max_traction_force_n=12_000.0, air_density_kg_m3=1.225,
    drag_area_m2=0.90,
)

if __name__ == "__main__":
    for c in (CAR_2025, CAR_2026, CAR_2027):
        print(f"{c.name}: ICE {c.ice_max_power_w/1000:.0f} kW, "
              f"ERS peak {c.ers_peak_power_w/1000:.0f} kW, "
              f"lap-average ERS proxy {lap_averaged_ers_power(c)/1000:.1f} kW")
        print("Mass, drag area and traction force are modelling assumptions.")
