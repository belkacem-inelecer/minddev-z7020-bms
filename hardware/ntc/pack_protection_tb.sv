`timescale 1ns/1ps

module pack_protection_tb;
    reg sample_valid;
    reg [12:0] cell1_mv, cell2_mv, cell3_mv;
    reg signed [20:0] current_ma;
    reg [21:0] ntc_uv;
    wire [11:0] adc_count;
    wire [5:0] fault_mask, warning_mask;
    wire discharge_enable;

    pack_protection dut (.*);

    task automatic check(
        input bit valid,
        input int c1, c2, c3, ma, uv,
        input logic [11:0] expected_adc,
        input logic [5:0] expected_faults, expected_warnings,
        input bit expected_enable
    );
        sample_valid = valid;
        cell1_mv = c1[12:0];
        cell2_mv = c2[12:0];
        cell3_mv = c3[12:0];
        current_ma = ma[20:0];
        ntc_uv = uv[21:0];
        #10;
        if ({adc_count, fault_mask, warning_mask, discharge_enable} !==
            {expected_adc, expected_faults, expected_warnings, expected_enable})
            $fatal(1, "c=%0d/%0d/%0d ma=%0d uv=%0d got adc=%0d faults=%0d warnings=%0d enable=%0d",
                   c1, c2, c3, ma, uv, adc_count, fault_mask, warning_mask, discharge_enable);
    endtask

    initial begin
        check(1, 3800, 3800, 3800,   400, 1650000, 2048,  0,  0, 1);
        check(1, 2999, 3800, 3800,   400, 1650000, 2048,  1,  0, 0);
        check(1, 3800, 4201, 3800,   400, 1650000, 2048,  4,  0, 0);
        check(1, 3800, 3800, 3000,   400, 1650000, 2048,  0,  1, 1);
        check(1, 3800, 3800, 4200,   400, 1650000, 2048,  0,  4, 1);
        check(1, 3800, 3800, 3800,  5000, 1650000, 2048,  0,  8, 1);
        check(1, 3800, 3800, 3800,  5001, 1650000, 2048,  8,  0, 0);
        check(1, 3800, 3800, 3800, -3000, 1650000, 2048,  0,  8, 1);
        check(1, 3800, 3800, 3800, -3001, 1650000, 2048,  8,  0, 0);
        check(1, 3800, 3800, 3800,   400, 1100000, 1365,  0, 16, 1);
        check(1, 3800, 3800, 3800,   400, 1000000, 1241, 16,  0, 0);
        check(1, 3800, 3800, 3800,   400,       0,    0, 32,  0, 0);
        check(1, 3800, 3800, 3800,   400, 3300000, 4095, 32,  0, 0);
        check(1, 2999, 4201, 3800, -3001, 1000000, 1241, 29,  0, 0);
        check(0, 2999, 4201, 3800, -3001, 1000000, 1241,  0,  0, 0);
        $display("PACK PROTECTION PASS: 15 cases");
        $finish;
    end
endmodule
