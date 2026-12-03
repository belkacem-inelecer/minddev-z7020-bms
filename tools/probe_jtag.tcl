connect -url tcp:127.0.0.1:3121
puts "JTAG chain:"
puts [jtag targets]
puts "Processor targets:"
puts [targets]
disconnect
