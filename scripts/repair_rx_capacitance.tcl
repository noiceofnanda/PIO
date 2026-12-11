source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
source $::env(SCRIPTS_DIR)/openroad/common/resizer.tcl
read_current_odb
set_propagated_clock [all_clocks]
set block [ord::get_db_block]
foreach {name old_x old_y new_x} {_21087_ 247200 340200 247200 fanout308 161280 60480 160800} {
    set inst [$block findInst $name]
    if {$inst == "NULL" || [[$inst getMaster] getName] ne "sg13cmos5l_buf_1"
        || [$inst getLocation] ne [list $old_x $old_y] || [$inst getOrient] ne "MX"} {
        error "Unexpected master, placement, or orientation for $name"
    }
    replace_cell $name sg13cmos5l_buf_2
    set inst [$block findInst $name]
    $inst setLocation $new_x $old_y
    foreach term [$inst getITerms] {
        set net [$term getNet]
        if {$net == "NULL" || [$net isSpecial]} { continue }
        set wire [$net getWire]
        if {$wire != "NULL"} { odb::dbWire_destroy $wire }
    }
}
check_placement -verbose
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
source $::env(SCRIPTS_DIR)/openroad/common/grt.tcl
estimate_parasitics -global_routing
report_worst_slack -min
report_worst_slack -max
write_views
