module pack_protection #(
    parameter [12:0] LOW_CELL_MV = 13'd3000,
    parameter [12:0] HIGH_CELL_MV = 13'd4200,
    parameter [12:0] LOW_WARN_MV = 13'd3100,
    parameter [12:0] HIGH_WARN_MV = 13'd4100,
    parameter signed [20:0] DISCHARGE_LIMIT_MA = 21'sd5000,
    parameter signed [20:0] CHARGE_LIMIT_MA = -21'sd3000,
    parameter signed [20:0] DISCHARGE_WARN_MA = 21'sd4500,
    parameter signed [20:0] CHARGE_WARN_MA = -21'sd2700,
    parameter [11:0] HOT_WARN_CODE = 12'd1419
) (
    input  wire               sample_valid,
    input  wire [12:0]        cell1_mv,
    input  wire [12:0]        cell2_mv,
    input  wire [12:0]        cell3_mv,
    input  wire signed [20:0] current_ma,
    input  wire [21:0]        ntc_uv,
    output wire [11:0]        adc_count,
    output wire [5:0]         fault_mask,
    output wire [5:0]         warning_mask,
    output wire               discharge_enable
);
    wire hot;
    wire sensor_fault;
    wire thermal_enable;
    ntc_protection ntc (
        .sample_valid(sample_valid),
        .ntc_uv(ntc_uv),
        .adc_count(adc_count),
        .overtemperature(hot),
        .sensor_fault(sensor_fault),
        .discharge_enable(thermal_enable)
    );

    wire low = (cell1_mv < LOW_CELL_MV) ||
               (cell2_mv < LOW_CELL_MV) ||
               (cell3_mv < LOW_CELL_MV);
    wire high = (cell1_mv > HIGH_CELL_MV) ||
                (cell2_mv > HIGH_CELL_MV) ||
                (cell3_mv > HIGH_CELL_MV);
    wire overcurrent = (current_ma > DISCHARGE_LIMIT_MA) ||
                       (current_ma < CHARGE_LIMIT_MA);

    wire low_warn = !low && ((cell1_mv <= LOW_WARN_MV) ||
                             (cell2_mv <= LOW_WARN_MV) ||
                             (cell3_mv <= LOW_WARN_MV));
    wire high_warn = !high && ((cell1_mv >= HIGH_WARN_MV) ||
                               (cell2_mv >= HIGH_WARN_MV) ||
                               (cell3_mv >= HIGH_WARN_MV));
    wire current_warn = !overcurrent && ((current_ma >= DISCHARGE_WARN_MA) ||
                                         (current_ma <= CHARGE_WARN_MA));
    wire hot_warn = thermal_enable && (adc_count <= HOT_WARN_CODE);

    // Bit 1 is reserved for the ARM's stale-stream fault.
    assign fault_mask = sample_valid ? {sensor_fault, hot, overcurrent, high, 1'b0, low} : 6'b0;
    assign warning_mask = sample_valid ? {1'b0, hot_warn, current_warn, high_warn, 1'b0, low_warn} : 6'b0;
    assign discharge_enable = thermal_enable && !low && !high && !overcurrent;
endmodule
