function summary = check_bms_suite(scheduleFile, resultFile)
% Confirm that every scheduled sample and timeout was checked.
schedule = readtable(scheduleFile, TextType="string");
results = readtable(resultFile, TextType="string");
assert(height(results) == height(schedule), "Incomplete board test.");
assert(isequal(results.case_name, schedule.case_name) && ...
    all(abs(results.time_s - schedule.time_s) < 1e-6), "Run does not match schedule.");
checked = results.fault == schedule.expected_fault & ...
    results.warning == schedule.expected_warning & ...
    results.discharge == schedule.expected_discharge & ...
    results.balance == schedule.expected_balance & results.timing_ok == 1;
[groups, names] = findgroups(schedule.case_name);
summary = table(names, splitapply(@numel, checked, groups), ...
    splitapply(@sum, checked, groups), VariableNames=["Case","Checks","Passed"]);
disp(summary)
assert(all(checked), "One or more board checks failed.");
fprintf("BMS suite PASS (%d samples and events).\n", height(results));
end
