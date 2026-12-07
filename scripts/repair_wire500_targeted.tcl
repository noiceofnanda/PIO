# Run through LibreLane Step API so corner libraries and constraints are preserved.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
source $::env(SCRIPTS_DIR)/openroad/common/resizer.tcl
read_current_odb
set_propagated_clock [all_clocks]
set_dont_touch_objects
# The extracted wire500 result identified this driver as the sole cap violator.
set inst [[ord::get_db_block] findInst fanout389]
if {$inst == "NULL" || [$inst getMaster] == "NULL"} { error "Missing fanout389" }
if {[[$inst getMaster] getName] ne "sg13cmos5l_buf_1"} { error "Unexpected fanout389 master" }
replace_cell fanout389 sg13cmos5l_buf_2
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
source $::env(SCRIPTS_DIR)/openroad/common/grt.tcl
estimate_parasitics -global_routing
# Typical-corner estimated hold was ~99 ps while extracted fast hold was 6 ps.
# Aim for 120 ps estimated margin; final acceptance requires extracted corners.
repair_timing -hold -hold_margin 0.12 -setup_margin 0.0 -max_buffer_percent 10 -verbose
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
unset_dont_touch_objects
source $::env(SCRIPTS_DIR)/openroad/common/grt.tcl
estimate_parasitics -global_routing
report_worst_slack -min
report_worst_slack -max
write_views
