module ntc_protection (
    input  wire        sample_valid,
    input  wire [21:0] ntc_uv,
    output wire [11:0] adc_count,
    output wire        overtemperature,
    output wire        sensor_fault,
    output wire        discharge_enable
);
    localparam [21:0] VREF_UV = 22'd3300000;
    localparam [11:0] HOT_CODE = 12'd1241;

    wire [21:0] clamped_uv = (ntc_uv > VREF_UV) ? VREF_UV : ntc_uv;
    // Add half the divisor to round to the nearest ADC count.
    wire [33:0] scaled = clamped_uv * 34'd4095 + 34'd1650000;
    assign adc_count = scaled / 34'd3300000;

    assign sensor_fault = sample_valid &&
                          ((adc_count == 12'd0) || (adc_count == 12'd4095));
    assign overtemperature = sample_valid && !sensor_fault &&
                             (adc_count <= HOT_CODE);
    assign discharge_enable = sample_valid && !sensor_fault && !overtemperature;
endmodule
