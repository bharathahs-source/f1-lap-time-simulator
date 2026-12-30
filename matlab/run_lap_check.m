function t = run_lap_check(caseDir)
%RUN_LAP_CHECK Independent ode45 lap for one shared case.
%   Called by python/run_matlab_check.py, or by hand:
%       run_lap_check('../shared/las_vegas_2026')
%   Writes matlab_summary.json and matlab_profile.csv into the case folder.
    c = load_case(caseDir);
    % Lap-average ERS: P depends on lap time, lap time depends on P.
    t = c.reference_lap_time_s;
    EB = [];
    for it = 1:30
        ers = min(c.ers_peak_power_w, c.ers_energy_budget_j_per_lap / t);
        r = solve_lap_ode45(c, c.ice_max_power_w + ers, EB);
        EB = r.EB;
        change = abs(r.lap_time_s - t);
        t = r.lap_time_s;
        if change < 1e-6, break; end
    end
    if change >= 1e-6, error('run_lap_check:ers', 'ERS fixed point did not converge.'); end
    out = struct('lap_time_s', t, 'ers_lap_average_w', ers, 'ers_iterations', it, ...
        'min_speed_kmh', min(r.v)*3.6, 'max_speed_kmh', max(r.v)*3.6, ...
        'periodicity_error', r.periodicity_error, 'ode_steps', r.ode_steps, ...
        'engine', engine_name());
    write_text(fullfile(caseDir, 'matlab_summary.json'), jsonencode(out));
    write_table(fullfile(caseDir, 'matlab_profile.csv'), 'distance_m,speed_kmh,braking', ...
        [r.s, r.v*3.6, double(r.braking)]);
    fprintf('%s %d: %.4f s (%s)\n', c.track, c.year, t, out.engine);
end
