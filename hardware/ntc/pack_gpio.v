module pack_gpio (
    input wire [22:0] sample_word,
    input wire [25:0] cells_ab,
    input wire [12:0] cell_c,
    input wire [20:0] current_word,
    output wire [14:0] result_word,
    output wire [11:0] flags
);
    wire [11:0] adc;
    wire [5:0] faults, warnings;
    wire enabled;
    pack_protection protection (
        .sample_valid(sample_word[22]), .ntc_uv(sample_word[21:0]),
        .cell1_mv(cells_ab[12:0]), .cell2_mv(cells_ab[25:13]),
        .cell3_mv(cell_c), .current_ma(current_word),
        .adc_count(adc), .fault_mask(faults), .warning_mask(warnings),
        .discharge_enable(enabled)
    );
    assign result_word = {enabled, faults[5], faults[4], adc};
    assign flags = {warnings, faults};
endmodule
