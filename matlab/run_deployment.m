function run_deployment(caseDir)
%RUN_DEPLOYMENT Optimise where the battery is used over a qualifying lap.
%   Minimise lap time over the MGU-K power in each zone, subject to
%     0 <= state of charge <= window,  recharge per lap <= limit,
%     -harvest power <= u <= peak power (with the speed taper).
%   The default optimiser is sqp_base.m, which needs no toolboxes. Setting
%   "optimizer": "toolbox" in case.json uses fmincon (Optimization Toolbox)
%   in MATLAB, or the built-in sqp in Octave, as a cross-check.
%   The schedule is optimised on the coarse grid; every reported lap time
%   comes from the fine grid, where the limits are enforced again.
%   Writes matlab_deployment.json, matlab_schedule.csv, matlab_trace.csv.
    c = load_case(caseDir);
    g = deployment_grid(c, c.deployment_zones, c.deployment_grid_m);
    U0 = 1e5;                                    % scaling: x = u / 100 kW
    lb = -c.harvest_power_w / U0 * ones(g.nZones, 1);
    ub = c.ers_peak_power_w / U0 * ones(g.nZones, 1);

    none = deployment_lap(g, zeros(g.nZones, 1));
    if min(margins(c, none)) < 0
        error('run_deployment:infeasible', 'Braking alone exceeds the recharge limit.');
    end
    % Start A: the same power everywhere, as large as the battery allows.
    xEven = largest_feasible(g, U0, @(f) f * ub);
    % Start B: spend energy where it is worth most. A joule at s raises speed
    % for the rest of that straight, worth roughly integral of ds/v^3.
    xRank = largest_feasible(g, U0, @(f) ranked(g, f, ub));

    starts = {xEven, xRank};
    prev = fullfile(caseDir, 'start_schedule.csv');
    if exist(prev, 'file')                       % optional: start only from a known schedule
        p = dlmread(prev, ',', 1, 0);
        zi = arrayfun(@(q) find(p(:,1) <= q + 1e-6, 1, 'last'), g.zoneStart);
        x1 = p(zi, 2) / U0;
        starts = {largest_feasible(g, U0, @(f) ease(min(x1, ub), f))};
    end
    best = []; bestT = inf;
    for i = 1:numel(starts)
        x = optimise(g, U0, starts{i}, lb, ub);
        T = lap_of(g, U0, x);
        fprintf('  start %d: %.4f -> %.4f s\n', i, lap_of(g, U0, starts{i}), T);
        if T < bestT, bestT = T; best = x; end
    end

    % Same schedules on the fine grid.
    zoneStart = g.zoneStart;
    g = deployment_grid(c, zoneStart, c.deployment_fine_grid_m);
    none = deployment_lap(g, zeros(g.nZones, 1));
    xEven = largest_feasible(g, U0, @(f) f * ub);
    best = largest_feasible(g, U0, @(f) ease(best, f));
    r = deployment_lap(g, best * U0);
    out = struct('no_battery_s', none.T, 'even_s', lap_of(g, U0, xEven), ...
        'optimal_s', r.T, 'coarse_optimal_s', bestT, ...
        'even_power_w', xEven(1) * U0, 'deployed_j', r.deployed, ...
        'recharged_j', r.recharged, 'soc_min_j', min(r.soc), 'soc_end_j', r.soc(end), ...
        'optimizer', c.optimizer, 'engine', engine_name());
    write_text(fullfile(caseDir, 'matlab_deployment.json'), jsonencode(out));
    write_table(fullfile(caseDir, 'matlab_schedule.csv'), 'zone_start_m,power_w,even_power_w', ...
        [g.zoneStart, best * U0, xEven * U0]);
    o = r.order;
    vm = 0.5 * (r.v(1:g.N) + r.v(2:g.N+1));
    write_table(fullfile(caseDir, 'matlab_trace.csv'), ...
        'distance_m,speed_kmh,deploy_w,harvest_w,soc_j', ...
        [(0:g.N-1)' * g.ds, vm(o) * 3.6, r.dep(o), r.har(o), r.soc(1:g.N)]);
    fprintf('%s %d: none %.3f, even %.3f, optimal %.3f s (%s)\n', c.track, c.year, ...
        none.T, out.even_s, r.T, out.engine);
end

function T = lap_of(g, U0, x)
    r = deployment_lap(g, x * U0);
    T = r.T;
end

function h = margins(c, r)
% Constraints in MJ, each >= 0 when satisfied.
    h = [r.zoneMin; c.recharge_limit_j - r.recharged] / 1e6;
end

function x = optimise(g, U0, x0, lb, ub)
    evaluate(g, U0, []);                         % clear the cache
    f = @(x) evaluate(g, U0, x);
    if strcmp(g.c.optimizer, 'base')
        [x, info] = sqp_base(f, @(X) many(g, U0, X), x0, lb, ub, 150, 1e-5);
        fprintf('  sqp_base: %d iterations\n', info.iterations);
    elseif exist('OCTAVE_VERSION', 'builtin')
        x = sqp(x0, {@(x) pick(f, x, 1), @(x) pick(f, x, 2)}, [], ...
            {@(x) pick(f, x, 3), @(x) pick(f, x, 4)}, lb, ub, 150, 1e-7);
    elseif exist('fmincon', 'file')
        o = optimoptions('fmincon', 'Algorithm', 'sqp', 'Display', 'off', ...
            'SpecifyObjectiveGradient', true, 'SpecifyConstraintGradient', true, ...
            'MaxIterations', 150, 'OptimalityTolerance', 1e-6, 'StepTolerance', 1e-8);
        x = fmincon(@(x) objective(f, x), x0, [], [], [], [], lb, ub, @(x) constraint(f, x), o);
    else
        error('run_deployment:toolbox', ['fmincon not found. Install the Optimization Toolbox, ' ...
            'or use the default --optimizer base.']);
    end
    x = min(max(x, lb), ub);
end

function [T, H] = many(g, U0, X)
    r = deployment_lap(g, X * U0);
    T = r.T; H = margins(g.c, r);
end

function [T, dT] = objective(f, x)
    e = f(x); T = e{1}; dT = e{2};
end

function [ci, ce, dci, dce] = constraint(f, x)
    e = f(x); ci = -e{3}; ce = []; dci = -e{4}'; dce = [];
end

function y = pick(f, x, i)
    e = f(x); y = e{i};
end

function e = evaluate(g, U0, x)
% {T, dT, h, dh} by forward differences, all perturbations in one march.
    persistent xLast eLast
    if isempty(x), xLast = []; eLast = []; e = []; return; end
    if isequal(x, xLast), e = eLast; return; end
    d = 1e-4;
    r = deployment_lap(g, [x, repmat(x, 1, g.nZones) + d * eye(g.nZones)] * U0);
    h = margins(g.c, r);
    n = g.nZones;
    e = {r.T(1), (r.T(2:end) - r.T(1))' / d, h(:,1), (h(:,2:end) - repmat(h(:,1), 1, n))' / d};
    e{4} = e{4}';                                % constraints by variables
    xLast = x; eLast = e;
end

function x = largest_feasible(g, U0, shape)
% Largest f in [0, 1] for which shape(f) respects the battery limits.
    lo = 0; hi = 1;
    for pass = 1:3
        f = linspace(lo, hi, 17);
        X = cell2mat(arrayfun(shape, f, 'UniformOutput', false));
        ok = min(margins(g.c, deployment_lap(g, X * U0)), [], 1) >= 0;
        if all(ok), x = X(:, end); return; end
        j = find(~ok, 1);
        if j == 1, error('run_deployment:feasible', 'No feasible schedule found.'); end
        lo = f(j-1); hi = f(j); x = X(:, j-1);
    end
end

function x = ease(x, f)
% Back off slightly from a schedule that sits on the limits: less deployment
% for the charge limit, and somewhat less harvesting for the recharge limit.
    x = x .* (1 - (1 - f) * (0.45 * (x > 0) + 0.15 * (x < 0)));
end

function x = ranked(g, f, ub)
% Full power in the zones with the highest value per joule; fraction f of zones.
    o = [g.fromStart(:), g.zone(:)];
    val = zeros(g.N, 1); acc = 0;
    for j = [g.N:-1:1, g.N:-1:1]
        if g.full(j), acc = acc + g.ds / g.vBase(j)^3; else, acc = 0; end
        val(j) = acc;
    end
    score = zeros(g.nZones, 1);
    for z = 1:g.nZones, score(z) = mean(val(o(:,2) == z)); end
    [~, order] = sort(score, 'descend');
    x = zeros(g.nZones, 1);
    fill = min(max(f * g.nZones - (0:g.nZones-1)', 0), 1);
    x(order) = fill .* ub(order);
end
