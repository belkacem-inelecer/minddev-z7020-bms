`timescale 1ns/1ps
module ntc_protection_tb;
    reg sample_valid;
    reg [21:0] ntc_uv;
    wire [11:0] adc_count;
    wire overtemperature, sensor_fault, discharge_enable;

    ntc_protection dut (
        .sample_valid(sample_valid), .ntc_uv(ntc_uv), .adc_count(adc_count),
        .overtemperature(overtemperature), .sensor_fault(sensor_fault),
        .discharge_enable(discharge_enable)
    );

    task check;
        input valid;
        input [21:0] voltage;
        input [11:0] count;
        input [2:0] flags;
        begin
            sample_valid = valid;
            ntc_uv = voltage;
            #10;
            if ({adc_count, overtemperature, sensor_fault, discharge_enable}
                !== {count, flags})
                $fatal(1, "valid=%b uv=%d got count=%d flags=%b%b%b",
                       valid, voltage, adc_count, overtemperature, sensor_fault,
                       discharge_enable);
        end
    endtask

    initial begin
        check(1, 1650000, 2048, 3'b001);
        check(1, 1000000, 1241, 3'b100);
        check(1, 1001000, 1242, 3'b001);
        check(1, 0,       0,    3'b010);
        check(1, 3300000, 4095, 3'b010);
        check(1, 4194303, 4095, 3'b010);
        check(0, 1650000, 2048, 3'b000);
        check(0, 1000000, 1241, 3'b000);
        check(0, 0,       0,    3'b000);
        $display("NTC PASS: nine cases");
        $finish;
    end
endmodule
