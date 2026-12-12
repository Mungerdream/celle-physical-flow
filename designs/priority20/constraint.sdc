# virtual clock: EPFL designs are pure combinational, there is no clock pin to
# constrain, so all I/O is referenced to a virtual 20 ns clock (clock-sensitivity control arm).  The period is
# loose on purpose -- a 128-bit ripple adder cannot close at 10 ns in sky130 and
# a failing timing repair would inflate area for reasons unrelated to the
# library under test.  Timing is recorded as a guard rail, not as an objective.
create_clock -name vclk -period 20

set_input_delay  -clock vclk 0 [all_inputs]
set_output_delay -clock vclk 0 [all_outputs]

# 50 fF, not 5 pF: 128 output ports each driving a 5 pF load makes the resizer
# upsize every driver and the design area grows ~90% (measured 8257 -> 15681 um2
# on adder128), which destroys the area comparison between libraries.
set_load 0.05 [all_outputs]
