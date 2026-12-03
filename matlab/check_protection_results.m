function check_protection_results(scenarioFile, resultsFile)
%CHECK_PROTECTION_RESULTS Verify the low-cell latch and loss-of-input trip.
if nargin < 1
    scenarioFile = "scenario.csv";
end
if nargin < 2
    resultsFile = "results.csv";
end
scenario = readtable(scenarioFile);
results = readtable(resultsFile, "TextType", "string");
samples = results(results.event == "RESULT", :);
assert(isequal(samples.sequence, scenario.sequence), ...
    "Results must contain one response per input sample in order.");
cellVoltages = [scenario.cell1_mv, scenario.cell2_mv, scenario.cell3_mv];
expectedFaults = double(cummax(any(cellVoltages < 3000, 2)));
assert(isequal(samples.fault_mask, expectedFaults), ...
    "Unexpected low-voltage fault mask or latch behavior.");
assert(isequal(samples.discharge_closed, 1 - expectedFaults), ...
    "Unexpected virtual discharge switch state.");
timeout = results(results.event == "TIMEOUT", :);
assert(height(timeout) == 1 && timeout.sequence == scenario.sequence(end) && ...
    timeout.fault_mask == expectedFaults(end) + 2 && timeout.discharge_closed == 0, ...
    "Missing or invalid stale-input fault.");
assert(height(results) == height(samples) + 1, "Unexpected result event.");

figure;
tiledlayout(2,1);
nexttile;
plot(scenario.time_ms/1000, cellVoltages/1000, "o-");
yline(3, "--", "Demo trip threshold");
ylabel("Cell voltage (V)");
legend("Cell 1", "Cell 2", "Cell 3");
grid on;
nexttile;
stairs(scenario.time_ms/1000, samples.discharge_closed, "LineWidth", 1.5);
yticks([0 1]);
yticklabels(["Open", "Closed"]);
ylim([-0.2 1.2]);
ylabel("Virtual discharge switch");
xlabel("Replay time (s)");
grid on;
disp("PASS: low voltage trip, fault latch, and stale-input timeout.");
end
