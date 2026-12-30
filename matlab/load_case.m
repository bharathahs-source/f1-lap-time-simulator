function c = load_case(caseDir)
%LOAD_CASE Read the shared input written by python/matlab_bridge.py.
%   c = LOAD_CASE(caseDir) reads case.json (car, tyre/aero and battery
%   parameters) and geometry.csv (distance, |curvature| on a uniform grid).
%   No parameter is hard-coded on the MATLAB side.
    c = jsondecode(fileread(fullfile(caseDir, 'case.json')));
    g = dlmread(fullfile(caseDir, 'geometry.csv'), ',', 1, 0);
    c.dir = caseDir;
    c.L = c.track_length_m;
    c.n = size(g, 1);
    c.h = c.L / c.n;
    if any(abs(g(:,1) - (0:c.n-1)' * c.h) > 1e-6)
        error('load_case:grid', 'geometry.csv must be a uniform cyclic grid.');
    end
    % Cubic spline through the samples. Padding by whole samples on both
    % sides makes it periodic to round-off without needing a toolbox.
    np = 40;
    s = (-np:c.n+np)' * c.h;
    idx = mod(-np:c.n+np, c.n)' + 1;
    pp = spline(s, g(idx, 2));
    c.kcoef = pp.coefs(np+1:np+c.n, :);     % cubic coefficients per interval
    % Force coefficients used everywhere below.
    c.cL = 0.5 * c.air_density_kg_m3 * c.cl_a_m2 / c.mass_kg;     % downforce accel per v^2
    c.cD = 0.5 * c.air_density_kg_m3 * c.drag_area_m2 / c.mass_kg; % drag accel per v^2
    c.aRoll = c.rolling_resistance_coefficient * c.gravity_m_s2;
end
