# Run after Vivado implementation. Pass the generated bitstream and PS init script.
if {$argc < 2 || $argc > 3} { error "Usage: xsdb load_ntc_protection.tcl BITSTREAM PS7_INIT_TCL ?ELF?" }
lassign $argv bitstream init elf
set root [file dirname [file dirname [file normalize [info script]]]]
if {$elf eq ""} { set elf [file join $root build protection_ntc.elf] }
foreach path [list $bitstream $init $elf] {
    if {![file isfile $path]} { error "Missing build file: $path" }
}
connect -url tcp:127.0.0.1:3121
targets -set -filter {name == "ARM Cortex-A9 MPCore #0"}
stop
rst -processor
fpga -file $bitstream
targets -set -filter {name == "APU"}
source $init
ps7_init
ps7_post_config
targets -set -filter {name == "ARM Cortex-A9 MPCore #0"}
dow $elf
con
disconnect
