function [aDrive, aBrake] = accel_limits(c, E, k, P)
%ACCEL_LIMITS Net drive and braking acceleration limits (friction circle).
%   E = v^2/2 (specific kinetic energy), k = |curvature|, P = total power (W).
%   With E as the state, the equation of motion is simply dE/ds = a.
    w = 2 * E;                                    % v^2
    v = sqrt(w);
    total = c.mu * (c.gravity_m_s2 + c.cL * w);   % tyre capacity / mass
    tyre = sqrt(max(total.^2 - (w .* k).^2, 0));  % left after cornering
    drag = c.cD * w;
    engine = min(P ./ max(v, 1), c.max_traction_force_n) / c.mass_kg;
    aDrive = min(engine, tyre) - drag - c.aRoll;
    aBrake = tyre + drag;
end
