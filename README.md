# F1 Lap-Time Simulator --- Las Vegas Street Circuit

An independent Python engineering project that estimates lap-time speed
profiles for simplified 2025- and 2026-style Formula 1 vehicle
configurations around the Las Vegas Grand Prix circuit.

> **Project status: exploratory prototype.** The reported lap times are
> outputs of a simplified model, not validated predictions of actual
> Formula 1 performance.

## Latest simulation results

The current coupled tyre--aerodynamics model produces:

  ------------------------------------------------------------------------
  Vehicle         Simulated lap time      Minimum speed      Maximum speed
  configuration                                         
  --------------- ------------------ ------------------ ------------------
  2025-style            **92.515 s**         76.64 km/h        352.14 km/h
  assumptions                                           

  2026-style            **94.427 s**         76.90 km/h        337.73 km/h
  assumptions                                           
  ------------------------------------------------------------------------

A historical reference of **92.312 s** (2024 Las Vegas Grand Prix
qualifying pole lap) is included as a comparison point. The 2025-style
simulation is 0.203 s slower than that reference; the 2026-style
simulation is 2.115 s slower.

**This comparison is not a validation result.** The simulated 2025
configuration is not the actual 2024 pole-winning car, and the model
parameters have not been calibrated against measured vehicle data or
validated sector speeds.

## Model overview

The current final simulation combines:

1.  **Track curvature:** reads the precomputed signed curvature along
    the circuit.
2.  **Cornering speed cap:** calculates a speed limit from curvature,
    tyre friction and speed-dependent aerodynamic downforce.
3.  **Aerodynamic loads:** models downforce and drag as proportional to
    dynamic pressure, which varies with speed squared.
4.  **Combined tyre-force constraint:** limits longitudinal acceleration
    and braking using the remaining tyre-force capacity after lateral
    cornering demand (a friction-circle approximation).
5.  **Longitudinal performance:** limits drive force using available
    power and a configured traction-force ceiling, with aerodynamic drag
    and rolling resistance.
6.  **Cyclic speed-profile solution:** propagates braking and
    acceleration constraints around the closed circuit until the speed
    profile converges.
7.  **ERS approximation:** represents electrical deployment as a
    lap-average power derived from an energy-per-lap proxy. It is not a
    time-resolved battery state-of-charge model.
8.  **Lap-time integration:** sums segment distance divided by the
    average of the endpoint speeds.

The simulation is a quasi-steady, one-dimensional, distance-domain
model. It is not a full vehicle dynamics or transient lap simulation.

## Current assumptions

The following values are explicit exploratory assumptions in the current
code:

  Parameter                                                Value
  --------------------------------------------------- ----------
  Effective tyre-road friction coefficient, μ               1.70
  Effective downforce coefficient-area product, ClA      4.50 m²
  Maximum speed cap                                     360 km/h
  Track length                                           6,201 m
  2025-style vehicle mass                                 800 kg
  2026-style vehicle mass                                 768 kg
  2025-style ERS energy proxy                           4 MJ/lap
  2026-style ERS energy proxy                           7 MJ/lap

The vehicle configurations also contain assumed drag areas,
traction-force limits and power values. These should not be interpreted
as complete official car specifications. In particular, the 2026 7 MJ
value is an energy-availability proxy used by this prototype, not a
claim about the complete legal deployment allowance.

The model uses a common effective downforce coefficient-area product for
the two configurations, while drag area is specified separately in the
vehicle configuration file.

## Repository structure

The repository should contain the following files:

``` text
f1-lap-time-simulator/
├── python/
│   ├── stage3_coupled_tyre_aero.py
│   └── vehicle_configs_revised.py
├── data/
│   ├── las_vegas_curvature.csv
│   ├── las_vegas_centreline.csv
│   └── las_vegas_centreline_resampled.csv
├── results/
│   └── plots/
│       └── las_vegas_coupled_tyre_aero_profiles.png
├── README.md
├── requirements.txt
└── .gitignore
```

The coupled simulation requires `data/las_vegas_curvature.csv`. The two
centreline CSVs are included as geometry provenance and for future
reconstruction work; the current Stage 3.5 script does not read them
directly.

The simulation generates these additional outputs in `data/`:

-   `las_vegas_coupled_tyre_aero_profiles.csv`
-   `las_vegas_coupled_tyre_aero_summary.csv`

It also generates:

-   `results/plots/las_vegas_coupled_tyre_aero_profiles.png`

## Installation and execution

Use Python 3.10 or newer.

From the repository root:

``` bash
python -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell, activate the environment with:

``` powershell
.venv\Scripts\Activate.ps1
```

Install dependencies:

``` bash
pip install -r requirements.txt
```

Run the coupled simulation:

``` bash
python python/stage3_coupled_tyre_aero.py
```

The script reads the curvature CSV, runs both vehicle configurations,
prints the lap-time and speed-range results, and writes the profile CSV,
summary CSV and plot.

## Data and geometry notes

The Las Vegas centreline was manually digitised from a schematic circuit
map and resampled to 1,240 points over a nominal 6,201 m lap. Curvature
was calculated from the resampled geometry.

Geometry investigations showed that local curvature estimates are
sensitive to point placement and smoothing. Alternative spline and local
reconstruction candidates were examined, but they were not adopted as
the production geometry. The current simulation therefore retains the
existing curvature CSV as a fixed exploratory input.

The circuit map is schematic rather than surveyed CAD/GPS data. The
centreline and curvature should not be treated as engineering-grade
track survey measurements. The model's predicted times are consequently
sensitive to geometric uncertainty.

## Limitations

The current prototype does not include:

-   Survey-grade track geometry or independently validated corner radii.
-   A calibrated tyre model, tyre load sensitivity, temperature,
    degradation or compound effects.
-   A full friction ellipse or combined-slip tyre model; the current
    implementation uses a friction-circle approximation.
-   Aerodynamic balance, front/rear load distribution, ride-height
    sensitivity, ground-effect maps or active-aero modes.
-   Gear ratios, gear shifts, engine torque curves or detailed
    power-unit operating maps.
-   Time- and position-resolved ERS deployment, harvesting and battery
    state of charge.
-   Fuel-mass evolution, driver inputs, steering transients, kerbs,
    track banking, gradients or track evolution.
-   Weather, wind, track temperature, session-specific grip or traffic.
-   Sector-time validation against a matched car, session and track
    condition.

The 2025- and 2026-style configurations are simplified comparison cases,
not reconstructions of actual team cars.

## Responsible interpretation

The close numerical proximity between the 2025-style output (92.515 s)
and the 2024 qualifying reference (92.312 s) should not be presented as
proof of accuracy. A single lap-time comparison can conceal compensating
errors in geometry, grip, aerodynamics and power delivery.

The results are best described as **exploratory simulation outputs under
stated assumptions**. Further calibration and validation against
independent speed, sector and vehicle data are required before making
predictive claims.

## Future development

Potential next steps include:

1.  Improve track geometry using a reliable surveyed or GPS source.
2.  Perform parameter sensitivity and uncertainty analysis for tyre
    friction, downforce and drag.
3.  Replace the friction-circle approximation with a calibrated
    combined-slip tyre model.
4.  Add aerodynamic balance and ride-height-dependent aero maps.
5.  Implement position-resolved ERS harvesting and deployment with
    battery state of charge.
6.  Validate against matched historical sessions using sector times and
    speed traces, not lap time alone.

## Disclaimer

This is an independent educational engineering project. It is not
affiliated with Formula 1, the FIA or any Formula 1 team. Vehicle
parameters are simplified assumptions and proxies; they are not
proprietary team data. Formula 1 and FIA names are used only to describe
the subject of the project.
