function write_protection_scenario(filename)
%WRITE_PROTECTION_SCENARIO Create a deterministic three-cell UART replay.
if nargin == 0
    filename = "scenario.csv";
end
sequence = (0:7)';
time_ms = 250*sequence;
cell1_mv = 3800*ones(size(sequence));
cell2_mv = 3780*ones(size(sequence));
cell3_mv = 3770*ones(size(sequence));
cell2_mv(sequence == 4) = 2950;
current_ma = 500*ones(size(sequence));
temperature_centi_c = 2500*ones(size(sequence));
writetable(table(sequence, time_ms, cell1_mv, cell2_mv, cell3_mv, ...
    current_ma, temperature_centi_c), filename);
end
