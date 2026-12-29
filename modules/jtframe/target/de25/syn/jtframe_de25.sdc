# SPDX-License-Identifier: GPL-3.0-or-later
# JTFRAME's constraints on the DE25-Nano, after target/mister/syn/sdram_clk{48,96}.sdc. Never read by a build yet.
# de25_pll_core: outclk0 base clock, outclk1 half of it, outclk2 twice it, outclk3 the SDRAM's clock
set jt_sdck [get_clocks -nowarn {*|emu|pll|pll_core|de25_pll_core_outclk3}]
if {[get_collection_size $jt_sdck] != 1} {
	post_message -type critical_warning "jtframe_de25.sdc: no clock *|emu|pll|pll_core|de25_pll_core_outclk3: the SDRAM pins are not constrained"
} else {
	create_generated_clock -name SDRAM_CLK -source [get_clock_info -targets $jt_sdck] [get_ports {SDRAM_CLK}]

	# IS42VM16320G-6 at CL2, page 22 of its sheet: tAC 8 ns, tOH 1.8 ns (no load); inputs: setup 1.5 ns, hold 1 ns
	set_input_delay  -clock SDRAM_CLK -max 8.0  [get_ports {SDRAM_DQ[*]}]
{{- if .Macros.JTFRAME_SDRAM96 }}
	# 96 MHz: tOH is 3.8 ns, from clean runs on the board (NOTES.md, "Read window"): the sheet's 1.8 leaves no phase.
	# Pads about 0.2 ns quicker than those of the measured builds miss it
	set_input_delay  -clock SDRAM_CLK -min 3.8  [get_ports {SDRAM_DQ[*]}]
{{- else }}
	set_input_delay  -clock SDRAM_CLK -min 1.8  [get_ports {SDRAM_DQ[*]}]
{{- end }}
	set jt_sdout [get_ports {SDRAM_A[*] SDRAM_BA[*] SDRAM_DQMH SDRAM_DQML SDRAM_DQ[*] SDRAM_nCAS SDRAM_nCS SDRAM_nCS2 SDRAM_nRAS SDRAM_nWE}]
	set_output_delay -clock SDRAM_CLK -max 1.5  $jt_sdout
	set_output_delay -clock SDRAM_CLK -min -1.0 $jt_sdout
{{- if or .Macros.JTFRAME_SDRAM96 (ne .Macros.JTFRAME_180SHIFT "0") }}

	# Read data is taken on the second edge of the controller's clock. The next word must not come before that edge,
	# so the hold check stays one clock earlier: -hold 0, where the MiSTer target has 1 (NOTES.md, "Read window")
	set jt_ctl [get_clocks -nowarn {*|emu|pll|pll_core|de25_pll_core_outclk{{ if .Macros.JTFRAME_SDRAM96 }}2{{ else }}0{{ end }}}]
	set_multicycle_path -from [get_clocks {SDRAM_CLK}] -to $jt_ctl -setup -end 2
	set_multicycle_path -from [get_clocks {SDRAM_CLK}] -to $jt_ctl -hold -end 0
{{- end }}
}

# the PLL's lock, asynchronous, into its two flops
set_false_path -to [get_registers -nowarn {*|emu|locked_s[*]}]
