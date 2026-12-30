function r = solve_lap_ode45(c, P, EB, dsOut)
%SOLVE_LAP_ODE45 Lap speed profile from the continuous equations of motion.
%   r = SOLVE_LAP_ODE45(c, P) for constant total power P (W).
%
%   This is deliberately a different algorithm from the Python solver, which
%   sweeps a first-order finite-difference update until it stops changing.
%   Here the exact solution is built as the lower envelope of two profiles:
%     F(s): fastest speed that respects the cap and dE/ds <=  aDrive
%     B(s): fastest speed that respects the cap and dE/ds >= -aBrake
%   Each profile either follows the cap or is a free trajectory integrated
%   with ode45, with event detection when it meets the cap again. No
%   iteration between F and B is needed: wherever F < B the trajectory is
%   free and satisfies the braking limit as well, and vice versa.
%
%   B does not depend on engine power, so r.EB can be passed back in when
%   only P changes. dsOut is the output spacing in metres (default 0.25).
    if nargin < 4, dsOut = 0.25; end
    n = round(c.L / dsOut);
    s = (0:n)' * (c.L / n);
    EF = one_pass(c, P, s, +1);
    if nargin < 3 || isempty(EB), EB = one_pass(c, P, s, -1); end
    E = min(EF.E, EB.E);
    r.EB = EB;
    r.s = s;
    r.v = sqrt(2 * E);
    r.lap_time_s = trapz(s, 1 ./ r.v);
    r.braking = EB.E < EF.E;
    r.periodicity_error = max(EF.gap, EB.gap);
    r.ode_steps = EF.steps + EB.steps;
end

function out = one_pass(c, P, s, dirn)
% March in direction dirn until the profile repeats. Once a point is on the
% cap that was also on the cap one lap earlier, everything after it is
% identical, so the rest of the second lap is copied from the first.
    n = numel(s) - 1;
    ds = c.L / n;
    x = (0:2*n)' * ds;                           % distance travelled
    if dirn > 0, x0 = 0; else, x0 = c.L; end
    [k, dk] = curvature_at(c, x0 + dirn * x);
    [cap, dcap] = speed_cap(c, k, dirn * dk);
    [aD, aB] = accel_limits(c, cap, k, P);
    if dirn > 0, a = aD; else, a = aB; end
    leaves = a < dcap;                           % cap rises faster than the car can
    E = cap;
    onCap = true(size(x));
    periodic = false;
    opts = odeset('RelTol', 1e-9, 'AbsTol', 1e-7, 'MaxStep', c.h, ...
                  'InitialStep', ds, 'Refine', 1, 'Events', @(x, y) hit_cap(c, x0, dirn, x, y));
    rhs = @(x, y) slope(c, P, x0, dirn, x, y);
    i = 1; steps = 0; N = numel(x);
    while i < N
        j = find(leaves(i:end), 1);
        if isempty(j), break; end                % stays on the cap to the end
        i = i + j - 1;
        if i >= N, break; end
        if i > n + 1 && onCap(i-n)
            E(i:end) = E(i-n:n+1);
            periodic = true;
            break;
        end
        y0 = cap(i) * (1 - 1e-10);
        [xo, yo, xe] = ode45(rhs, [x(i), x(end)], y0, opts);
        steps = steps + numel(xo);
        if isempty(xe), xEnd = x(end); else, xEnd = xe(end); end
        m = find(x > x(i) & x <= xEnd);
        [xo, u] = unique(xo); yo = yo(u);
        % Cubic Hermite interpolation using the exact slope at each step.
        E(m) = hermite(xo, yo, rhs(xo, yo), x(m));
        onCap(m) = false;
        if isempty(xe), break; end
        i = max(m(end), i) + 1;
    end
    E = min(E, cap);
    out.gap = abs(E(end) - E(n+1)) / E(end);     % zero if the lap closes
    if ~periodic && out.gap > 1e-6
        error('solve_lap_ode45:periodic', 'Speed profile is not periodic after two laps.');
    end
    out.steps = steps;
    out.E = E(n+1:end);
    if dirn < 0, out.E = flipud(out.E); end
end

function yq = hermite(x, y, d, xq)
    i = interp1(x, (1:numel(x))', xq, 'linear');
    i = min(floor(i), numel(x) - 1);
    h = x(i+1) - x(i);
    t = (xq - x(i)) ./ h;
    yq = (1 + 2*t) .* (1-t).^2 .* y(i) + t .* (1-t).^2 .* h .* d(i) ...
       + t.^2 .* (3 - 2*t) .* y(i+1) + t.^2 .* (t-1) .* h .* d(i+1);
end

function dE = slope(c, P, x0, dirn, x, E)
    [aD, aB] = accel_limits(c, E, curvature_at(c, x0 + dirn * x), P);
    if dirn > 0, dE = aD; else, dE = aB; end
end

function [val, isterm, direc] = hit_cap(c, x0, dirn, x, E)
    val = E - speed_cap(c, curvature_at(c, x0 + dirn * x));
    isterm = 1;
    direc = 1;
end
