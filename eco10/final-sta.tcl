read_liberty $::env(CORNER).lib
read_db $::env(STAGE).odb
create_clock -period 16.666 [get_ports clk]
set_input_delay 3.333 -clock clk [all_inputs -no_clocks]
set_output_delay 3.333 -clock clk [all_outputs]
set_load 0.033 [all_outputs]
set_clock_uncertainty 0.25 [get_clocks clk]
set_propagated_clock [all_clocks]
read_spef postrepair-routed.spef
report_parasitic_annotation -report_unannotated
report_checks -path_delay min_max
report_worst_slack -max
report_worst_slack -min
report_tns -max
report_tns -min
report_design_area
puts "SETUP_SANITY [check_setup -verbose]"
report_check_types -max_slew -max_capacitance -max_fanout -min_pulse_width -violators -digits 4
puts "DESIGN_ROUTED [design_is_routed -verbose]"
if {$::env(CORNER) eq "slow"} {
 check_antennas -report_violating_nets -report_file final-antenna.rpt
 check_power_grid -net VPWR -error_file vpwr.rpt
 check_power_grid -net VGND -error_file vgnd.rpt
}
