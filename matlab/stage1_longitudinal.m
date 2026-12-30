% Stage 1: simplified longitudinal vehicle model
clear; clc;
mass = 800.0; maxPower = 750000.0; maxTractionForce = 12000.0;
rho = 1.225; CdA = 1.00; Crr = 0.015; g = 9.81;
vEpsilon = 1.0; v0 = 20.0; dt = 0.01; simulationTime = 10.0;
time = (0:dt:simulationTime)';
speed = zeros(size(time)); accel = zeros(size(time)); speed(1) = v0;

for k = 1:length(time)
    v = speed(k);
    Fdrive = min(maxPower / max(v, vEpsilon), maxTractionForce);
    Fdrag = 0.5 * rho * CdA * v^2;
    Froll = Crr * mass * g;
    accel(k) = (Fdrive - Fdrag - Froll) / mass;
    if k < length(time)
        speed(k+1) = max(0, v + accel(k)*dt);
    end
end

fprintf('STAGE 1 — LONGITUDINAL MODEL\\n');
fprintf('Initial speed: %.3f m/s\\n', speed(1));
fprintf('Final speed: %.3f m/s (%.2f km/h)\\n', speed(end), speed(end)*3.6);
fprintf('Initial acceleration: %.3f m/s^2\\n', accel(1));

results = table(time, speed, accel, 'VariableNames', ...
    {'time_s','speed_m_s','acceleration_m_s2'});
outFile = fullfile(fileparts(mfilename('fullpath')), '..', 'data', 'stage1_matlab_results.csv');
writetable(results, outFile);

figure; plot(time, speed*3.6, 'LineWidth', 1.5);
xlabel('Time (s)'); ylabel('Speed (km/h)'); title('Straight-line acceleration'); grid on;
figure; plot(time, accel, 'LineWidth', 1.5);
xlabel('Time (s)'); ylabel('Acceleration (m/s^2)'); title('Longitudinal acceleration'); grid on;
