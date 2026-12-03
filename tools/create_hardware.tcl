set root [file dirname [file dirname [file normalize [info script]]]]
create_project minddev_bms [file join $root vivado_bms_workspace] -part xc7z020clg400-2
create_bd_design bms_ps
set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:5.5 processing_system7_0]
set ps_config {}
source [file join $root hardware vendor-ps-config.tcl]
lappend ps_config CONFIG.PCW_TTC0_PERIPHERAL_ENABLE {1}
lappend ps_config CONFIG.PCW_USE_M_AXI_GP0 {0} CONFIG.PCW_USE_M_AXI_GP1 {0}
foreach index {0 1 2 3} {
    lappend ps_config CONFIG.PCW_FPGA_FCLK${index}_ENABLE {0}
    lappend ps_config CONFIG.PCW_EN_CLK${index}_PORT {0}
    lappend ps_config CONFIG.PCW_EN_RST${index}_PORT {0}
}
set_property -dict $ps_config $ps
make_bd_intf_pins_external [get_bd_intf_pins processing_system7_0/DDR]
make_bd_intf_pins_external [get_bd_intf_pins processing_system7_0/FIXED_IO]
validate_bd_design
save_bd_design
generate_target all [get_files bms_ps.bd]
set wrapper [make_wrapper -files [get_files bms_ps.bd] -top]
add_files -norecurse $wrapper
set_property top bms_ps_wrapper [current_fileset]
write_hw_platform -fixed -force -file [file join $root hardware minddev_bms.xsa]



