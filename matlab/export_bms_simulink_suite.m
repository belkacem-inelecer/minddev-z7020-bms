function suite = export_bms_simulink_suite(samples, filename)
% Use the existing Simulink model's measured signals for the first minute.
% The remaining phases inject known values for repeatable protection checks.
if nargin < 2
    filename = "bms_simulink_suite.csv";
end
validateattributes(samples.Time, {'numeric'}, {'vector','finite','increasing'});
validateattributes(samples.Data, {'numeric'}, {'2d','real','finite','ncols',3});
suite = write_bms_suite("");
normal = suite.case_name == "Normal load";
times = suite.time_s(normal);
assert(samples.Time(1) <= times(1) && samples.Time(end) >= times(end) - 1e-8, ...
    "Run Battery_simulation through at least 60 simulation seconds.");
trace = interp1(samples.Time(:), samples.Data, min(times, samples.Time(end)), "previous");
mv = round(trace(:,1) * 1000);
ma = round(trace(:,2) * 1000);
uv = round(trace(:,3) * 1e6);
adc = floor((min(uv, 3300000) * 4095 + 1650000) / 3300000);
assert(all(mv >= 3000 & mv <= 4200 & ma >= -3000 & ma <= 5000 & ...
    uv >= 0 & adc > 1241 & adc < 4095), ...
    "Use a healthy starting condition for the Simulink baseline.");
suite.cell1_mv(normal) = mv;
suite.current_ma(normal) = ma;
suite.ntc_uv(normal) = uv;
suite.expected_warning(normal) = double(mv <= 3100) + 4 * (mv >= 4100) + ...
    8 * (ma <= -2700 | ma >= 4500) + 16 * (adc <= 1419);
cells = [mv, suite.cell2_mv(normal), suite.cell3_mv(normal)];
eligible = cells >= 3800 & cells - min(cells, [], 2) >= 30 & ma >= -500 & ma <= 0;
suite.expected_balance(normal) = double(eligible) * [1; 2; 4];
suite.case_name(normal) = "Simulink baseline";
writetable(suite, filename);
end
