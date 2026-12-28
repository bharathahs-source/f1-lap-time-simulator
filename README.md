# F1 Lap-Time Simulator --- 2027 Calendar (24 circuits)

An independent Python engineering project that estimates lap-time speed
profiles for simplified 2025- and 2026-style Formula 1 vehicle
configurations. It started with the Las Vegas Grand Prix circuit and now
covers every circuit on the 2027 Formula 1 calendar.

> **Project status: exploratory prototype.** The reported lap times are
> outputs of a simplified model, not validated predictions of actual
> Formula 1 performance.

## Las Vegas baseline results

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

## 2027 calendar extension (all 24 circuits)

The simulator now runs on every circuit of the 2027 Formula 1 calendar
(24 rounds, Bahrain to Abu Dhabi, including the returning Portimão and
Istanbul Park and the Madring in Madrid). The physics and vehicle
assumptions are unchanged; only the track geometry and lap length vary.

### Quick start

``` bash
python python/run_2027_season.py --list          # show the 2027 calendar
python python/run_2027_season.py monza           # one circuit (key, round number or name)
python python/run_2027_season.py 8 spa suzuka    # several circuits
python python/run_2027_season.py --all           # every round + season summary
python python/run_2027_season.py                 # interactive picker
python python/run_2027_season.py --all --mu 1.8 --cla 5.0   # change grid-wide assumptions
```

Outputs:

-   `results/tracks/<key>/profiles.csv` and `summary.csv` for each circuit
-   `results/plots/tracks/<key>_profiles.png` speed-profile plot per circuit
-   `results/season_2027_summary.csv` and
    `results/plots/season_2027_lap_times.png` when run with `--all`

The original Las Vegas script (`python/stage3_coupled_tyre_aero.py`)
still runs exactly as before and gives the same 92.515 s / 94.427 s.

### New files

-   `python/circuits_2027.py`: the 2027 calendar (round, dates, official
    lap length, geometry source, optional benchmark lap).
-   `python/build_track_geometry.py`: builds `data/tracks/<key>/`
    centreline and curvature CSVs for every circuit.
-   `python/run_2027_season.py`: runs one, several or all circuits.
-   `data/source/f1-circuits.geojson`: open circuit outlines from the
    [f1-circuits](https://github.com/bacinger/f1-circuits) dataset by
    Tomislav Bacinger (MIT licence, see `f1-circuits-LICENSE.md`).

### How the geometry is built

`build_track_geometry.py` applies the same method as the Las Vegas
pipeline (`stage2_curvature_analysis.py`) to every circuit: project the
GeoJSON longitude/latitude outline to local metres, scale it to the
official lap length (all scale factors are within 0.6 %), resample to a
uniform 5 m periodic grid and compute signed curvature with a periodic
Savitzky-Golay filter (window 21, order 3). Las Vegas keeps the project's
own hand-digitised `data/las_vegas_curvature.csv`.

Geometry checks:

-   Las Vegas built from the GeoJSON gives 91.24 s (2025-style) against
    92.52 s from the hand-digitised centreline, so the two sources agree to
    about 1.3 s.
-   Silverstone, Suzuka and Spa built from satellite-derived TUM
    centrelines ([TUMFTM/racetrack-database](https://github.com/TUMFTM/racetrack-database))
    give lap times within about 1.3 s of the GeoJSON versions.

### Simulated 2027 lap times (μ = 1.70, ClA = 4.50 m²)

| Rnd | Grand Prix | 2025-style (s) | 2026-style (s) |
|---:|---|---:|---:|
| 1 | Bahrain Grand Prix | 90.547 | 92.128 |
| 2 | Saudi Arabian Grand Prix | 93.931 | 95.792 |
| 3 | Australian Grand Prix | 82.565 | 83.958 |
| 4 | Japanese Grand Prix | 91.670 | 93.027 |
| 5 | Chinese Grand Prix | 92.593 | 93.830 |
| 6 | Miami Grand Prix | 87.103 | 88.407 |
| 7 | Canadian Grand Prix | 71.625 | 72.730 |
| 8 | Monaco Grand Prix | 69.447 | 69.695 |
| 9 | Portuguese Grand Prix | 79.724 | 80.495 |
| 10 | British Grand Prix | 93.363 | 94.833 |
| 11 | Austrian Grand Prix | 67.179 | 68.089 |
| 12 | Belgian Grand Prix | 104.150 | 106.105 |
| 13 | Hungarian Grand Prix | 80.109 | 80.822 |
| 14 | Italian Grand Prix | 81.171 | 83.040 |
| 15 | Spanish Grand Prix | 94.425 | 95.314 |
| 16 | Azerbaijan Grand Prix | 100.870 | 102.656 |
| 17 | Turkish Grand Prix | 90.131 | 91.486 |
| 18 | Singapore Grand Prix | 92.215 | 93.402 |
| 19 | United States Grand Prix | 99.871 | 101.051 |
| 20 | Mexico City Grand Prix | 76.960 | 77.806 |
| 21 | Sao Paulo Grand Prix | 70.752 | 71.567 |
| 22 | Las Vegas Grand Prix | 92.515 | 94.427 |
| 23 | Qatar Grand Prix | 90.122 | 91.215 |
| 24 | Abu Dhabi Grand Prix | 88.210 | 89.404 |

**Interpretation.** The coefficients were chosen around Las Vegas, which
is dominated by long straights and slow corners. On circuits with many
fast corners (for example Silverstone, Lusail, Jeddah and Melbourne) the
model is several seconds slower than real pole laps. The geometry checks
above show the track data is not the main cause. The likely causes are
the constant friction coefficient and the low, fixed ClA. Calibrating μ
and ClA per circuit type, or adding load-sensitive tyres, is the obvious
next step. As before, these are exploratory outputs, not predictions.

## Verification and convergence

Two scripts check the numerics. *Verification* asks whether the code solves
the model equations correctly. *Convergence* asks how much of each lap time
comes from the discretisation. Neither one validates the model against
real cars.

``` bash
python python/analytic_verification.py   # V1-V3, about 5 s
python python/convergence_study.py       # grid and smoothing studies, about 4 min
python -m pytest tests -q                # automated regression tests
```

Results go to `results/verification/*.csv` and
`results/plots/verification/*.png`.

### Analytic verification (`analytic_verification.py`)

| Case | Reference solution | Result |
|---|---|---|
| V1 cornering cap | v = sqrt(μg / (k − μρClA/2m)), or v_top when the denominator is ≤ 0 | exact to machine precision |
| V2 constant-radius circle, full cyclic solver | steady state from the friction circle with drag, (m v²k)² + (c_D v² + F_rr)² = μ²(mg + c_L v²)², which is a quadratic in v². Large radii are power-limited instead (P/v = c_D v² + F_rr) | error below 1e-12 when power-limited and at R ≥ 120 m. Tight circles (R = 30 to 60 m) sit 0.2 to 0.5 % slow at h = 5 to 10 m, and this error vanishes by h = 1 m |
| V3 2 km straight with one slow point | forward (traction, then power-limited) and backward (braking) ODEs, integrated with DOP853 at rtol 1e-12, taking the lower envelope | observed order p → 0.98 to 0.99 for both lap time and peak speed error. Lap-time error is 28 ms at h = 5 m and 2 ms at h = 0.3 m |

V2 also shows that the steady circle speed sits below the "corner cap"
(for example 293.2 vs 295.4 km/h at R = 120 m). This is because part of
the tyre force has to overcome drag. The solver captures that correctly.

### Study A: grid refinement on frozen geometry

The curvature is frozen as a periodic cubic spline k(s) through the
production 5 m samples. The solver is then run at h = 20, 10, 5, 2.5,
1.25 and 0.625 m (r = 2). The table uses Richardson extrapolation and the
Roache GCI (Fs = 1.25) over the three finest grids.

| Track | Car | observed p | t(5 m) | t(0.625 m) | Richardson t₀ | GCI (fine) |
|---|---|---:|---:|---:|---:|---:|
| Las Vegas | 2025 | 1.16 | 92.515 | 92.993 | 93.040 | 0.06 % |
| Las Vegas | 2026 | 1.15 | 94.427 | 94.925 | 94.975 | 0.07 % |
| Monaco | 2025 | 1.04 | 69.447 | 70.188 | 70.283 | 0.17 % |
| Monaco | 2026 | 1.03 | 69.696 | 70.454 | 70.552 | 0.17 % |
| Silverstone | 2025 | 1.09 | 93.363 | 93.793 | 93.841 | 0.06 % |
| Silverstone | 2026 | 1.09 | 94.833 | 95.269 | 95.318 | 0.06 % |

The scheme converges at first order, as expected for the explicit
endpoint-force update in v². At the production spacing of 5 m, the lap
time is about 0.5 s too fast (0.8 s at Monaco). That is larger than the
0.2 s gap to the 2024 Las Vegas pole quoted above. For discretisation
error below about 0.1 s, use h ≈ 1 m, or report the Richardson value.

### Study B: geometry pipeline and smoothing length

-   **B1 vs B2.** The Savitzky-Golay window is set in samples, so with
    21 samples fixed the physical smoothing length (window − 1)·h shrinks
    as the grid is refined. The lap time then does not converge: Las Vegas
    (GeoJSON outline) goes 82.9 → 91.2 → 100.2 → 114.2 s for h = 10 → 1.25 m.
    With the smoothing length held at 100 m (B2), the result converges at
    p ≈ 1: Richardson gives 92.30 s for Las Vegas, 71.05 s for Monaco and
    94.38 s for Silverstone. Any future geometry work should define the
    smoothing in metres, not in samples.
-   **B3.** At h = 5 m, changing the smoothing length between 50 and 300 m
    moves the Las Vegas lap time from 99.2 to 77.6 s (Monaco 78.6 to
    55.2 s). The smoothing length acts as a physical modelling parameter
    (the effective racing-line radius), not a numerical one. It is the
    largest single source of uncertainty in the model, far above the
    discretisation error.

## 2026 benchmark, calibration and 2027 prediction

``` bash
python python/benchmark_2026.py   # benchmark and calibration, about 25 min on 4 cores
python python/predict_2027.py     # 2027 predictions, under 1 min
```

### Benchmark data

`python/poles_2026.py` holds the fastest 2026 Grand Prix qualifying lap at
every 2027 circuit that hosted a 2026 race, with its source URL and the
conditions the source reports. This is the fastest lap set, not the grid
pole after penalties: at Las Vegas, Antonelli's 1:33.893 is used, although
Verstappen started from pole. That leaves 19 usable dry targets.
São Paulo is excluded because its session was wet and red-flagged.
Bahrain/Sakhir (the 2026 round moved to Sepang), Jeddah (cancelled),
Portimão and Istanbul have no 2026 data. For many sessions the sources do
not state the weather, and those are assumed dry because no rain was
reported.

### Calibration method

For each smoothing length L_s (50, 70, 100 and 150 m), lap times for the
2026-style car are computed on a 10 × 9 grid of μ (1.5 to 2.4) and
ClA (3 to 9 m²). That gives 6,840 runs, interpolated with bicubic splines.
Each simulated time is corrected for discretisation error using the
Richardson value from the convergence study (0.35 to 0.91 s per track), so
the fit does not absorb grid error. The fit minimises the RMS error, and
leave-one-out cross-validation (refit without a track, then predict it)
gives the out-of-sample error.

| Smoothing L_s | μ | ClA (m²) | Fit RMSE (s) | Leave-one-out RMSE (s) |
|---:|---:|---:|---:|---:|
| 50 m | 2.108 | 5.75 | 2.20 | 2.45 |
| 70 m | 1.777 | 6.70 | 1.88 | 2.11 |
| 100 m | 1.500 | 7.58 | 2.04 | 2.19 | (μ at grid bound)
| 150 m | 1.504 | 5.43 | 3.46 | 3.71 |

The chosen setting has the lowest leave-one-out error: **L_s = 70 m,
μ = 1.78, ClA = 6.70 m²**. The RMSE falls from
4.05 s (original assumptions, bias
+2.88 s) to 1.88 s
(bias -0.09 s), or 2.11 s
out of sample.

Caveats:

-   **μ and ClA are not separately identifiable.** The error surface
    (`results/plots/benchmark_2026/calibration_rmse_surface.png`) is a long
    diagonal valley: more mechanical grip and less downforce fit almost
    equally well. The fitted values also shift strongly with L_s. Treat
    them as an effective pair for this model, not as physical car data.
-   **About 2 s of error is structural.** Austin (+4.4 s), Spa (−3.4 s),
    Melbourne (+2.5 s) and Shanghai/Miami (−2.5 s) remain off. Two global
    coefficients cannot absorb schematic geometry, track-specific grip, or
    the lap-average ERS model.
-   **The fit is to only 19 laps from one season,** driven by different
    cars and drivers.

| Track | Real 2026 (s) | Uncalibrated sim (s) | Calibrated sim (s) | Calibrated error (s) |
|---|---:|---:|---:|---:|
| melbourne | 78.518 | 83.958 | 81.030 | +2.51 |
| suzuka | 88.778 | 93.027 | 87.620 | -1.16 |
| shanghai | 92.064 | 93.830 | 89.610 | -2.45 |
| miami | 87.798 | 88.407 | 85.311 | -2.49 |
| montreal | 72.578 | 72.730 | 72.095 | -0.48 |
| monaco | 72.051 | 69.695 | 70.688 | -1.36 |
| silverstone | 88.111 | 94.833 | 88.329 | +0.22 |
| spielberg | 66.113 | 68.089 | 64.347 | -1.77 |
| spa | 104.361 | 106.105 | 100.919 | -3.44 |
| hungaroring | 77.207 | 80.822 | 76.690 | -0.52 |
| monza | 81.786 | 83.040 | 81.087 | -0.70 |
| madring | 91.824 | 95.314 | 93.458 | +1.63 |
| baku | 102.526 | 102.656 | 101.702 | -0.82 |
| singapore | 91.373 | 93.402 | 92.166 | +0.79 |
| austin | 94.035 | 101.051 | 98.394 | +4.36 |
| mexico_city | 76.514 | 77.806 | 77.008 | +0.49 |
| las_vegas | 93.893 | 94.427 | 93.885 | -0.01 |
| lusail | 81.695 | 91.215 | 83.323 | +1.63 |
| yas_marina | 83.956 | 89.404 | 85.890 | +1.93 |

### 2027 car and prediction method

Agreed 2027 changes, as reported in December 2026
([PlanetF1](https://www.planetf1.com/news/f1-2027-regulation-changes-technical-sporting),
[Yahoo Sports](https://sports.yahoo.com/f1/articles/2027-formula-1-rule-changes-030000285.html),
[The Race](https://www.the-race.com/formula-1/significant-aero-rule-changes-for-f1-2027-explained/)):

-   ICE 400 → 420 kW and fuel energy flow +5 %
-   MGU-K peak 350 → 300 kW, harvest limit 350 → 375 kW
-   power split 53:47 → 58:42
-   floor and rear-wing cuts intended to reduce downforce, with no figure
    published

No change to minimum mass was reported. `CAR_2027` in
`vehicle_configs_revised.py` therefore changes only the power values.
Because the downforce loss is not published, the model runs three
scenarios: ClA unchanged, −5 % and −10 %.

**Model limitation:** the lap-average ERS proxy (7 MJ per lap ≈ 78 kW on
average) is far below both the 350 kW and 300 kW peaks. The MGU-K peak cut
therefore has no effect in this model, and only the +20 kW ICE gain does.
The higher harvest limit is also not represented. A position-resolved
deployment and state-of-charge model is needed to capture these.

Prediction for each circuit:

-   **With a 2026 benchmark (delta method):** t₂₀₂₇ = t_real,2026 +
    (t_sim,2027 − t_sim,2026). Track-specific model error largely cancels
    because both cars share the same geometry and coefficients.
-   **Without one:** the calibrated simulation itself, with a typical
    error equal to the leave-one-out RMSE of ±2.1 s.

| Rnd | Track | Real 2026 (s) | 2027, ClA same | 2027, ClA −5 % | 2027, ClA −10 % | Method |
|---:|---|---:|---:|---:|---:|---|
| 1 | bahrain | – | 89.004 | 89.563 | 90.122 | simulation ±2.1 s |
| 2 | jeddah | – | 91.399 | 92.155 | 93.053 | simulation ±2.1 s |
| 3 | melbourne | 78.518 | 77.861 | 78.643 | 79.451 | delta |
| 4 | suzuka | 88.778 | 88.088 | 89.069 | 90.151 | delta |
| 5 | shanghai | 92.064 | 91.435 | 92.238 | 93.087 | delta |
| 6 | miami | 87.798 | 87.177 | 87.976 | 88.752 | delta |
| 7 | montreal | 72.578 | 72.066 | 72.533 | 73.016 | delta |
| 8 | monaco | 72.051 | 71.774 | 72.259 | 72.747 | delta |
| 9 | portimao | – | 76.899 | 77.482 | 78.115 | simulation ±2.1 s |
| 10 | silverstone | 88.111 | 87.501 | 89.044 | 90.476 | delta |
| 11 | spielberg | 66.113 | 65.638 | 66.360 | 67.041 | delta |
| 12 | spa | 104.361 | 103.439 | 104.289 | 105.179 | delta |
| 13 | hungaroring | 77.207 | 76.788 | 77.813 | 78.815 | delta |
| 14 | monza | 81.786 | 81.051 | 81.754 | 82.418 | delta |
| 15 | madring | 91.824 | 91.172 | 91.772 | 92.572 | delta |
| 16 | baku | 102.526 | 101.801 | 102.540 | 103.319 | delta |
| 17 | istanbul | – | 88.298 | 89.090 | 89.903 | simulation ±2.1 s |
| 18 | singapore | 91.373 | 90.823 | 91.467 | 92.111 | delta |
| 19 | austin | 94.035 | 93.427 | 94.313 | 95.231 | delta |
| 20 | mexico_city | 76.514 | 76.054 | 76.548 | 77.100 | delta |
| 21 | sao_paulo | – | 68.606 | 69.150 | 69.688 | simulation ±2.1 s |
| 22 | las_vegas | 93.893 | 93.072 | 93.706 | 94.528 | delta |
| 23 | lusail | 81.695 | 81.159 | 82.688 | 84.158 | delta |
| 24 | yas_marina | 83.956 | 83.344 | 84.130 | 84.988 | delta |

Compared with the 2026 laps:

-   **ClA unchanged:** the +20 kW makes 2027 0.3 to 0.9 s faster
    (mean −0.6 s).
-   **ClA −5 %:** the result ranges from 0.2 s faster to 1.0 s slower
    (mean +0.2 s).
-   **ClA −10 %:** 2027 is 0.4 to 2.5 s slower (mean +1.1 s). The largest
    losses are at the high-speed circuits Lusail (+2.5 s) and
    Silverstone (+2.4 s).

## MATLAB in sync with Python

Python stays the main program. It writes the car parameters and curvature
to `shared/<case>/`, MATLAB reads everything from there, and Python
compares the answers. Nothing is typed in twice, so the two sides cannot
drift apart.

### Quick start

``` bash
python python/run_matlab_check.py                   # independent lap check, Las Vegas
python python/run_matlab_check.py --all --jobs 4    # all 24 circuits
python python/run_deployment.py monza               # optimal battery deployment
python -m pytest tests -q                           # includes the Python-MATLAB test
```

The scripts look for MATLAB in this order: MATLAB Engine for Python, the
`matlab` program, GNU Octave. On a Mac the `matlab` program is found in
`/Applications/MATLAB_R20xxx.app` automatically, so nothing extra has to be
installed. If MATLAB is somewhere else, set `MATLAB_ROOT` to its folder.
The Engine is optional; for R2025b it is
`pip install matlabengine==25.2.2` and needs Python 3.9 to 3.12.

You can also run one case inside MATLAB after Python has written it:

``` matlab
cd matlab
run_lap_check('../shared/las_vegas_2026')
```

**No toolbox is needed.** `matlab/sqp_base.m` is a small sequential
quadratic programming optimiser in base MATLAB. With the Optimization
Toolbox installed, `run_deployment.py --optimizer toolbox` uses `fmincon`
instead, as a cross-check.

**Tested with:** GNU Octave 8.4, which runs the same `.m` files. The code
has not yet been run in MATLAB itself. The result files record which
program produced them.

### 1. Independent lap check (code verification)

|  | Python | MATLAB |
|---|---|---|
| Method | first-order finite differences, swept until converged | `ode45` trajectories with event detection |
| Error control | grid spacing | relative tolerance 1e-9 |
| Coupling of driving and braking | repeated sweeps | lower envelope of two separate passes, no iteration |

The Python time is extrapolated to zero grid spacing from 1.25 m and
0.625 m. The check fails if the two differ by more than 0.03 s. A test also
changes the car mass by 1 % on one side and confirms that the check then
fails.

**Result:** all 24 circuits agree, with a largest difference of 0.009 s
(2026 car, calibrated grip and downforce). Python on its production 5 m grid
is 0.4 to 0.9 s faster than the converged answer, which confirms the grid
error found in the convergence study. Full table:
`results/matlab_check/solver_comparison.csv`.

This verifies the solution of the equations. It does not validate the
model: both sides share the same force model and geometry.

### 2. Battery deployment

The Python solver spreads electric power evenly over the lap, so the 2027
cut from 350 kW to 300 kW had no effect. Here the lap is cut into 30 zones
and the MGU-K power in each is chosen to minimise lap time, subject to:

-   battery charge between zero and 4 MJ (2026) or 4.5 MJ (2027),
-   at most 7 MJ recharged per lap,
-   power falling with speed to zero at 345 km/h,
-   harvesting under braking, and from the engine at full throttle where
    that pays off.

Sources and assumptions are in `python/battery_configs.py`. The main
assumptions are that the 7 MJ limit and the speed taper carry over to 2027,
that half of the braking force can be harvested, that there are no
electrical losses, and that the lap starts full and may end empty.

Python then drives MATLAB's schedule with its own solver.

**Result:** the MGU-K cut costs 0.09 to 0.21 s per lap (mean 0.14 s).
The stronger engine and larger battery outweigh it on every circuit except
Monaco. Python confirms all 72 schedules within 0.044 s.

| Circuit | 2026 (s) | 2027 (s) | 2027 vs 2026 (s) | Cost of the 350 to 300 kW cut (s) |
|---|---|---|---|---|
| bahrain | 86.35 | 85.84 | -0.51 | +0.17 |
| jeddah | 88.89 | 88.22 | -0.66 | +0.16 |
| melbourne | 78.93 | 78.27 | -0.67 | +0.09 |
| suzuka | 84.60 | 84.12 | -0.48 | +0.13 |
| shanghai | 86.65 | 86.07 | -0.58 | +0.10 |
| miami | 82.21 | 81.86 | -0.36 | +0.16 |
| montreal | 69.35 | 69.07 | -0.28 | +0.21 |
| monaco | 68.76 | 68.80 | +0.04 | +0.13 |
| portimao | 75.18 | 74.75 | -0.44 | +0.13 |
| silverstone | 85.42 | 84.80 | -0.61 | +0.15 |
| spielberg | 62.22 | 61.87 | -0.35 | +0.18 |
| spa | 97.60 | 96.92 | -0.68 | +0.11 |
| hungaroring | 74.34 | 74.01 | -0.33 | +0.13 |
| monza | 78.55 | 77.89 | -0.66 | +0.11 |
| madring | 89.80 | 89.48 | -0.32 | +0.14 |
| baku | 98.49 | 97.84 | -0.65 | +0.12 |
| istanbul | 85.61 | 85.23 | -0.38 | +0.18 |
| singapore | 88.71 | 88.34 | -0.37 | +0.18 |
| austin | 95.22 | 94.68 | -0.54 | +0.11 |
| mexico_city | 74.46 | 74.24 | -0.22 | +0.12 |
| sao_paulo | 66.92 | 66.58 | -0.34 | +0.12 |
| las_vegas | 90.95 | 90.25 | -0.70 | +0.10 |
| lusail | 80.62 | 80.24 | -0.38 | +0.13 |
| yas_marina | 82.81 | 82.30 | -0.51 | +0.12 |


How to read these numbers:

-   Compare the columns with each other, not with real lap times. Grip and
    downforce were calibrated with the old even-power model, so these laps
    come out faster than they should until the calibration is repeated.
-   The optimiser finds local optima. Different starting points differed by
    up to about 0.1 s on Las Vegas, so differences that small are at the limit of
    what this can resolve. The cost of the cut is
    computed by restarting from the 300 kW schedule to reduce that effect.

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
    time-resolved battery state-of-charge model. (The MATLAB deployment
    optimiser above adds one.)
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
