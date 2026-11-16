# EPFL combinational benchmark: priority (bit-priority encoder, ~1k cells)
export DESIGN_NICKNAME = priority
export DESIGN_NAME     = top
export PLATFORM        = sky130hd

export VERILOG_FILES   = /work/rtl/priority.v
export SDC_FILE        = /work/designs/priority/constraint.sdc

export CORE_UTILIZATION = 50
export PLACE_DENSITY    = 0.65
export ABC_AREA = 1
