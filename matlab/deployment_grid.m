function g = deployment_grid(c, zones, ds)
%DEPLOYMENT_GRID Grid, braking profile and deployment zones for one track.
%   The lap is cut into pieces of constant commanded MGU-K power.
%   zones is either the number of zones or a vector of zone start distances
%   (used to put an existing schedule on a finer grid). In the first case
%   boundaries are placed so each zone holds the same length of
%   full-throttle running; power commanded elsewhere has no effect.
    N = round(c.L / ds);
    ds = c.L / N;
    s = (0:N)' * ds;
    [~, i0] = min(speed_cap(c, curvature_at(c, s(1:N))));
    s = s + (i0 - 1) * ds;                       % start at the slowest corner
    g.c = c; g.N = N; g.ds = ds;
    g.k = curvature_at(c, s);
    g.kmid = curvature_at(c, s(1:N) + ds/2);
    g.cap = speed_cap(c, g.k);
    g.s = mod(s(1:N) + ds * 1e-9, c.L);          % true distance of each segment
    g.fromStart = mod(i0 - 1 + (0:N-1)', N);     % segments after the start line
    % Braking profile: independent of engine power, so computed once.
    B = g.cap;
    for lap = 1:4
        for i = N:-1:1
            [~, a] = accel_limits(c, B(i+1), g.k(i+1), 0);
            [~, a] = accel_limits(c, B(i+1) + 0.5*ds*a, g.kmid(i), 0);
            B(i) = min(B(i+1) + ds * a, g.cap(i));
        end
        done = abs(B(1) - B(N+1)) < 1e-9 * B(1);
        B(N+1) = B(1);
        if done, break; end
    end
    g.B = B;
    % Zones, measured from the start line so that none straddles it.
    g.nZones = 1; g.zone = ones(N, 1);
    r = deployment_lap(g, 0);
    Pw = c.mass_kg * (diff(r.v.^2/2)/ds + c.cD*r.v(1:N).^2 + c.aRoll) .* r.v(1:N);
    full = Pw > 0.97 * c.ice_max_power_w;
    g.vBase = r.v(1:N); g.full = full;
    if isscalar(zones)
        [~, order] = sort(g.fromStart);
        cum = cumsum(double(full(order)));
        z = min(floor((cum - double(full(order))) / cum(end) * zones) + 1, zones);
        g.zone(order) = z;
        g.nZones = zones;
        g.zoneStart = (find([true; diff(z) ~= 0]) - 1) * ds;
    else
        g.zoneStart = zones(:);
        g.nZones = numel(zones);
        g.zone = sum(repmat(g.fromStart * ds + 1e-6, 1, g.nZones) >= repmat(g.zoneStart', N, 1), 2);
    end
end
