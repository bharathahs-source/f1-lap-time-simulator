"""Battery and MGU-K limits for the resolved deployment model (qualifying).

2026
    350 kW MGU-K, reduced with speed: P = 1800 - 5 v kW below 340 km/h and
    6900 - 20 v kW above, reaching zero at 345 km/h. 4 MJ state-of-charge
    window. (FIA 2026 technical regulations, power-unit issue 6, articles
    5.4.7 and 5.4.8. That text shows tracked changes; 1800 is the version
    that is continuous with the second branch at 340 km/h.)
    7 MJ maximum recharge per qualifying lap and 350 kW harvesting at full
    throttle since April 2026:
    https://www.fia.com/news/refinements-2026-fia-formula-1-regulations-agreed-all-stakeholders
2027
    300 kW deployment, 375 kW harvesting:
    https://www.formula1.com/en/latest/article/agreement-reached-on-proposed-f1-regulatory-changes-for-2027-and-2028.dlv3dZcWoXsXGbhw2WWyb
    4.5 MJ battery window: https://www.f1technical.net/news/28913
    ASSUMED unchanged from 2026: the 7 MJ recharge limit and the speed taper.

Modelling assumptions, both years: at most half of the braking force can go
through the MGU-K (it drives the rear axle only); no electrical losses; the
lap starts with a full battery and may finish empty.
"""

BATTERY = {
    2026: dict(battery_window_j=4.0e6, recharge_limit_j=7.0e6, harvest_power_w=350e3,
               regen_brake_fraction=0.5, power_tapers_with_speed=True),
    2027: dict(battery_window_j=4.5e6, recharge_limit_j=7.0e6, harvest_power_w=375e3,
               regen_brake_fraction=0.5, power_tapers_with_speed=True),
}


def max_deploy_power_w(v_mps, peak_w):
    """MGU-K power limit at speed v (scalar or array)."""
    import numpy as np
    v = np.asarray(v_mps) * 3.6
    return np.clip(np.minimum(1800.0 - 5.0 * v, 6900.0 - 20.0 * v) * 1e3, 0.0, peak_w)
