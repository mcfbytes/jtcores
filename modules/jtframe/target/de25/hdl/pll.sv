// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) the authors of the DE25-Nano framework's de25/rtl/pll.sv, from which this file is taken
//
// One IOPLL from CLK_50M makes every core clock: de25/core_mhz holds the frequencies and the SDRAM clock's phase.
// `por` holds it in reset for 15 cycles after CLK_50M starts, never again

`default_nettype none

module pll
(
	input  wire refclk,
	output wire clk48,      // base clock: 48 MHz with pll6000
	output wire clk24,      // half of it
	output wire clk96,      // twice the base clock
	output wire clk_sdram,  // the SDRAM's clock, phase included
	output wire locked
);

reg [3:0] por = 4'hF;
always @(posedge refclk) if (por != 4'd0) por <= por - 4'd1;

de25_pll_core pll_core
(
	.refclk(refclk),
	.rst(por != 4'd0),
	.outclk_0(clk48),
	.outclk_1(clk24),
	.outclk_2(clk96),
	.outclk_3(clk_sdram),
	.locked(locked)
);

endmodule

`default_nettype wire
