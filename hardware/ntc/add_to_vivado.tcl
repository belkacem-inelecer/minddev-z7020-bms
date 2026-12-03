# Run in the Vivado Tcl Console with minddev_bms.xpr open.
set ntc_dir [file dirname [file normalize [info script]]]
set ntc_rtl [file join $ntc_dir ntc_protection.v]
set ntc_tb [file join $ntc_dir ntc_protection_tb.sv]
if {[llength [get_files -quiet -of_objects [get_filesets sources_1] $ntc_rtl]] == 0} {
    add_files -fileset sources_1 -norecurse $ntc_rtl
}
if {[llength [get_files -quiet -of_objects [get_filesets sim_1] $ntc_tb]] == 0} {
    add_files -fileset sim_1 -norecurse $ntc_tb
}
set_property top ntc_protection_tb [get_filesets sim_1]
update_compile_order -fileset sim_1
