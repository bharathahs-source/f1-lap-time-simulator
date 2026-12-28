function P = mguk_limit(c, v)
%MGUK_LIMIT Largest deployment power (W) allowed at speed v (m/s).
    P = c.ers_peak_power_w * ones(size(v));
    if c.power_tapers_with_speed
        k = v * 3.6;
        P = max(min(P, min(1800 - 5*k, 6900 - 20*k) * 1e3), 0);
    end
end
