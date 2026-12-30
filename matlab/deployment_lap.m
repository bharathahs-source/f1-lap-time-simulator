function r = deployment_lap(g, U)
%DEPLOYMENT_LAP Lap time and battery trace for given MGU-K power schedules.
%   g is the grid from deployment_grid. U is nZones-by-K: each column is one
%   schedule in W (positive = deploy, negative = harvest from the engine at
%   full throttle, "super-clipping"). All K schedules are marched together,
%   which makes finite-difference gradients cheap.
    c = g.c; N = g.N; ds = g.ds; K = size(U, 2);
    F = zeros(N+1, K);
    F(1,:) = g.cap(1);
    % Forward march (explicit midpoint), repeated until the lap closes.
    for lap = 1:4
        E = F(1,:);
        for i = 1:N
            u = U(g.zone(i), :);
            a = accel_limits(c, E, g.k(i), c.ice_max_power_w + min(u, mguk_limit(c, sqrt(2*E))));
            Em = max(E + 0.5 * ds * a, 1);
            a = accel_limits(c, Em, g.kmid(i), c.ice_max_power_w + min(u, mguk_limit(c, sqrt(2*Em))));
            E = min(E + ds * a, g.cap(i+1));
            F(i+1,:) = E;
        end
        done = max(abs(F(N+1,:) - F(1,:)) ./ F(1,:)) < 1e-9;
        F(1,:) = F(N+1,:);
        if done, break; end
    end
    if ~done, error('deployment_lap:periodic', 'Speed profile did not close.'); end
    E = min(F, repmat(g.B, 1, K));               % lower envelope with braking
    v = sqrt(2 * E);
    vm = 0.5 * (v(1:N,:) + v(2:N+1,:));
    dt = ds ./ vm;
    r.T = sum(dt, 1);

    % Power at the wheels that the motion actually used, segment by segment.
    a = diff(E, 1, 1) / ds;
    Pw = c.mass_kg * (a + c.cD * vm.^2 + c.aRoll) .* vm;
    Pdrive = max(Pw, 0);
    Pbrake = max(-Pw, 0);
    Uz = U(g.zone, :);
    dep = min(max(Pdrive - c.ice_max_power_w, 0), min(max(Uz, 0), mguk_limit(c, vm)));
    clip = min(max(-Uz, 0), max(c.ice_max_power_w - Pdrive, 0)) .* min(Pdrive / 50e3, 1);
    har = min(clip + c.regen_brake_fraction * Pbrake, c.harvest_power_w);

    % Battery: starts full; harvesting stops while it is full.
    [~, order] = sort(g.fromStart);              % grid starts at the slowest corner
    soc = zeros(N+1, K); soc(1,:) = c.battery_window_j;
    q = (har - dep) .* dt; q = q(order, :);
    for i = 1:N
        soc(i+1,:) = min(soc(i,:) + q(i,:), c.battery_window_j);
    end
    r.recharged = sum(max(diff(soc, 1, 1), 0), 1);
    r.deployed = sum(dep .* dt, 1);
    zo = g.zone(order);
    r.zoneMin = zeros(g.nZones, K);
    for z = 1:g.nZones
        r.zoneMin(z,:) = min(soc([false; zo == z], :), [], 1);
    end
    r.soc = soc; r.v = v; r.dep = dep; r.har = har; r.order = order;
end
