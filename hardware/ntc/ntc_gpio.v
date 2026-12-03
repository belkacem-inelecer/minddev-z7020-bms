module ntc_gpio (
    input wire [22:0] sample_word,
    output wire [14:0] result_word
);
    ntc_protection protection (
        .sample_valid(sample_word[22]),
        .ntc_uv(sample_word[21:0]),
        .adc_count(result_word[11:0]),
        .overtemperature(result_word[12]),
        .sensor_fault(result_word[13]),
        .discharge_enable(result_word[14])
    );
endmodule
