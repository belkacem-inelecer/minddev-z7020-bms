function suite = write_bms_suite(filename)
% Write a reproducible 720-second three-cell bench schedule.
if nargin == 0
    filename = "bms_suite.csv";
end
% case, duration, cell 1/2/3 (mV), current (mA), NTC (uV),
% expected latched fault, warning, discharge, balance, reset, timeout
phases = {
    "Normal load",          60, 3900, 3890, 3885,   400, 1650000,  0,  0, 1, 0, 1, 0
    "Low voltage warning",  30, 3900, 3050, 3885,   400, 1650000,  0,  1, 1, 0, 1, 0
    "Undervoltage",         30, 3900, 2950, 3885,   400, 1650000,  1,  0, 0, 0, 0, 0
    "High voltage warning", 30, 3900, 3890, 4150,   400, 1650000,  0,  4, 1, 0, 1, 0
    "Overvoltage",          30, 3900, 3890, 4250,   400, 1650000,  4,  0, 0, 0, 0, 0
    "Discharge warning",    30, 3900, 3890, 3885,  4700, 1650000,  0,  8, 1, 0, 1, 0
    "Discharge overcurrent",30, 3900, 3890, 3885,  5200, 1650000,  8,  0, 0, 0, 0, 0
    "Charge warning",       30, 3900, 3890, 3885, -2800, 1650000,  0,  8, 1, 0, 1, 0
    "Charge overcurrent",   30, 3900, 3890, 3885, -3200, 1650000,  8,  0, 0, 0, 0, 0
    "Temperature warning",  30, 3900, 3890, 3885,   400, 1100000,  0, 16, 1, 0, 1, 0
    "Overtemperature",      30, 3900, 3890, 3885,   400, 1000000, 16,  0, 0, 0, 0, 0
    "Cooled but latched",   60, 3900, 3890, 3885,   400, 1650000, 16,  0, 0, 0, 0, 0
    "NTC short",            60, 3900, 3890, 3885,   400,       0, 32,  0, 0, 0, 1, 0
    "NTC open",             60, 3900, 3890, 3885,   400, 3300000, 32,  0, 0, 0, 1, 0
    "Virtual balancing",    60, 3920, 3890, 3800,  -100, 1650000,  0,  0, 1, 3, 1, 0
    "Before stream loss",   28, 3900, 3890, 3885,   400, 1650000,  0,  0, 1, 0, 1, 0
    "Stream loss",           2, 3900, 3890, 3885,   400, 1650000,  2,  0, 0, 0, 0, 1
    "Timeout latched",      30, 3900, 3890, 3885,   400, 1650000,  2,  0, 0, 0, 0, 0
    "Reset recovery",       60, 3900, 3890, 3885,   400, 1650000,  0,  0, 1, 0, 1, 0
};
parts = cell(size(phases, 1), 1);
start = 0;
for k = 1:numel(parts)
    duration = phases{k, 2};
    timeout = phases{k, 13};
    offsets = (0:duration*5-1)' / 5;
    if timeout
        offsets = 0;
    end
    n = numel(offsets);
    name = repmat(string(phases{k, 1}), n, 1);
    reset = zeros(n, 1);
    reset(1) = phases{k, 12};
    values = repmat(cell2mat(phases(k, 3:11)), n, 1);
    parts{k} = [table(start + offsets, name, reset, repmat(timeout,n,1), ...
        VariableNames=["time_s","case_name","reset","timeout"]), ...
        array2table(values, VariableNames=["cell1_mv","cell2_mv","cell3_mv", ...
        "current_ma","ntc_uv","expected_fault","expected_warning", ...
        "expected_discharge","expected_balance"])];
    start = start + duration;
end
assert(start == 720)
suite = vertcat(parts{:});
if strlength(filename) > 0
    writetable(suite, filename);
end
end
