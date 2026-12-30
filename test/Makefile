PDK ?= ihp-sg13cmos5l
CELL_PREFIX := $(patsubst ihp-%,%,$(PDK))
LIBS := $(PDK_ROOT)/$(PDK)/libs.ref
STD := $(LIBS)/$(CELL_PREFIX)_stdcell/verilog
IO := $(LIBS)/$(CELL_PREFIX)_io/verilog

.PHONY: test clean
test:
ifeq ($(GATES),yes)
	python3 -B ../rtl/run_rtl.py --dual-gates --rx-depth 8 --netlist gate_level_netlist.v $(wildcard $(STD)/$(CELL_PREFIX)_udp.v) $(STD)/$(CELL_PREFIX)_stdcell.v $(IO)/$(CELL_PREFIX)_io.v
	printf '%s\n' '<testsuites><testsuite name="pio" tests="1"><testcase classname="pio" name="pin_regression"/></testsuite></testsuites>' > results.xml
else
	python3 -B ../rtl/run_rtl.py
endif

clean:
	rm -f results.xml
