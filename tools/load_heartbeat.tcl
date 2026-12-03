set root [file dirname [file dirname [file normalize [info script]]]]
set elf [file join $root vitis_bms_workspace heartbeat build heartbeat.elf]
set init [file join $root hardware ps7_init.tcl]
if {![file isfile $elf]} { error "Heartbeat ELF is missing: $elf" }
if {![file isfile $init]} { error "Board initialization script is missing: $init" }
connect -url tcp:127.0.0.1:3121
targets -set -filter {name == "ARM Cortex-A9 MPCore #0"}
stop
rst -processor
targets -set -filter {name == "APU"}
source $init
ps7_init
ps7_post_config
targets -set -filter {name == "ARM Cortex-A9 MPCore #0"}
dow $elf
con
disconnect



