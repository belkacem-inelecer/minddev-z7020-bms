# Run from Vivado Tcl. Generates a separate workspace and XSA for the NTC build.
set root [file dirname [file dirname [file normalize [info script]]]]
set pack [info exists bms_pack_build]
set design [expr {$pack ? "bms_pack" : "bms_ntc"}]
set workspace [expr {$pack ? "vivado_pack_workspace" : "vivado_ntc_workspace"}]
create_project $design [file join $root $workspace] -part xc7z020clg400-2
add_files -norecurse [list [file join $root hardware ntc ntc_protection.v] [file join $root hardware ntc ntc_gpio.v]]
if {$pack} {
    add_files -norecurse [list [file join $root hardware ntc pack_protection.v] [file join $root hardware ntc pack_gpio.v]]
}
create_bd_design $design
set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:5.5 processing_system7_0]
set ps_config {}
source [file join $root hardware vendor-ps-config.tcl]
lappend ps_config CONFIG.PCW_TTC0_PERIPHERAL_ENABLE {1}
lappend ps_config CONFIG.PCW_USE_M_AXI_GP0 {1} CONFIG.PCW_USE_M_AXI_GP1 {0}
lappend ps_config CONFIG.PCW_FPGA_FCLK0_ENABLE {1} CONFIG.PCW_EN_CLK0_PORT {1} CONFIG.PCW_EN_RST0_PORT {1}
set_property -dict $ps_config $ps
make_bd_intf_pins_external [get_bd_intf_pins $ps/DDR]
make_bd_intf_pins_external [get_bd_intf_pins $ps/FIXED_IO]

set gpio [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 ntc_axi_gpio]
set_property -dict [list CONFIG.C_IS_DUAL {1} CONFIG.C_GPIO_WIDTH {23} CONFIG.C_ALL_OUTPUTS {1} CONFIG.C_DOUT_DEFAULT {0x00000000} CONFIG.C_GPIO2_WIDTH {15} CONFIG.C_ALL_INPUTS_2 {1}] $gpio
set module [expr {$pack ? "pack_gpio" : "ntc_gpio"}]
set ntc [create_bd_cell -type module -reference $module protection_gpio_0]
connect_bd_net [get_bd_pins $gpio/gpio_io_o] [get_bd_pins $ntc/sample_word]
connect_bd_net [get_bd_pins $ntc/result_word] [get_bd_pins $gpio/gpio2_io_i]
apply_bd_automation -rule xilinx.com:bd_rule:axi4 -config [list Master {/processing_system7_0/M_AXI_GP0} Clk_master {/processing_system7_0/FCLK_CLK0} Clk_slave {/processing_system7_0/FCLK_CLK0} Clk_xbar {/processing_system7_0/FCLK_CLK0}] [get_bd_intf_pins $gpio/S_AXI]
assign_bd_address -offset 0x41200000 -range 64K -target_address_space [get_bd_addr_spaces $ps/Data] [get_bd_addr_segs $gpio/S_AXI/Reg] -force
if {$pack} {
    set cells [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 cells_gpio]
    set current [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 current_gpio]
    set_property -dict {CONFIG.C_IS_DUAL 1 CONFIG.C_GPIO_WIDTH 26 CONFIG.C_ALL_OUTPUTS 1 CONFIG.C_GPIO2_WIDTH 13 CONFIG.C_ALL_OUTPUTS_2 1} $cells
    set_property -dict {CONFIG.C_IS_DUAL 1 CONFIG.C_GPIO_WIDTH 21 CONFIG.C_ALL_OUTPUTS 1 CONFIG.C_GPIO2_WIDTH 12 CONFIG.C_ALL_INPUTS_2 1} $current
    connect_bd_net [get_bd_pins $cells/gpio_io_o] [get_bd_pins $ntc/cells_ab]
    connect_bd_net [get_bd_pins $cells/gpio2_io_o] [get_bd_pins $ntc/cell_c]
    connect_bd_net [get_bd_pins $current/gpio_io_o] [get_bd_pins $ntc/current_word]
    connect_bd_net [get_bd_pins $current/gpio2_io_i] [get_bd_pins $ntc/flags]
    foreach peripheral [list $cells $current] offset {0x41210000 0x41220000} {
        apply_bd_automation -rule xilinx.com:bd_rule:axi4 -config [list Master {/processing_system7_0/M_AXI_GP0} Clk_master {/processing_system7_0/FCLK_CLK0} Clk_slave {/processing_system7_0/FCLK_CLK0} Clk_xbar {/processing_system7_0/FCLK_CLK0}] [get_bd_intf_pins $peripheral/S_AXI]
        assign_bd_address -offset $offset -range 64K -target_address_space [get_bd_addr_spaces $ps/Data] [get_bd_addr_segs $peripheral/S_AXI/Reg] -force
    }
}
validate_bd_design
save_bd_design
set bd [get_files $design.bd]
generate_target all $bd
add_files -norecurse [make_wrapper -files $bd -top]
set_property top ${design}_wrapper [current_fileset]
launch_runs impl_1 -to_step write_bitstream
wait_on_run impl_1
if {[get_property PROGRESS [get_runs impl_1]] ne "100%" || [get_property STATUS [get_runs impl_1]] ne "write_bitstream Complete!"} {
    error "NTC bitstream build failed"
}
write_hw_platform -fixed -include_bit -force -file [file join $root hardware minddev_${design}.xsa]
