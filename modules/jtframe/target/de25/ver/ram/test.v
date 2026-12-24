/* SPDX-License-Identifier: GPL-3.0-or-later */

// The two forms of jtframe_dual_ram_cen side by side, with both clocks from one source as a PLL gives them.
// R0 and R1 are the periods. The outputs must agree at all times, but for two writes to one word at the same time
`timescale 1ns/1ps
`ifndef LAT
`define LAT 0
`endif
`ifndef SKEW
`define SKEW 0
`endif

module test;

localparam AW=4, DW=8, N=200000;
reg        clk0=0, clk1=0;
reg  [DW-1:0] d0=0, d1=0;
reg  [AW-1:0] a0=0, a1=0;
reg        w0=0, w1=0, c0=1, c1=1;
wire [DW-1:0] g0, g1, q0, q1;
integer    bad=0, n=0, i, half=0, warm=0;

// with registers in front of the array each port writes a half of its own, so that no two writes meet inside
wire w0p = w0 & ( `LAT==0 || !warm || !a0[3] );
wire w1p = w1 & ( `LAT==0 ||  a1[3] );

gold_ram_cen #(.DW(DW),.AW(AW),.LATCH0_IN(`LAT),.LATCH0_OUT(`LAT),.LATCH1_IN(`LAT),.LATCH1_OUT(`LAT)) gold(
    .clk0(clk0),.cen0(c0),.data0(d0),.addr0(a0),.we0(w0p),.q0(g0),
    .clk1(clk1),.cen1(c1),.data1(d1),.addr1(a1),.we1(w1p),.q1(g1) );
jtframe_dual_ram_cen #(.DW(DW),.AW(AW),.LATCH0_IN(`LAT),.LATCH0_OUT(`LAT),.LATCH1_IN(`LAT),.LATCH1_OUT(`LAT),
    .DE25_CLK(`CLKS)) dut(
    .clk0(clk0),.cen0(c0),.data0(d0),.addr0(a0),.we0(w0p),.q0(q0),
    .clk1(clk1),.cen1(c1),.data1(d1),.addr1(a1),.we1(w1p),.q1(q1) );

// both change in one step, as two outputs of a PLL: a rising edge of the slow one is one of the fast one.
// SKEW moves clk0 by that many steps, 2 of them a period of the fast clock
always begin
    #5 half = half+1;
    clk1 = half%(2*`R1)<`R1;
    if( half>=`SKEW ) clk0 = (half+2*`R0*`R1-`SKEW)%(2*`R0)<`R0;
end

always @(posedge clk0) begin
    d0 <= $random; c0 <= $random%4!=0; w0 <= $random%3==0;
    if( $random%2 ) a0 <= $random;
end
always @(posedge clk1) begin
    d1 <= $random; c1 <= $random%4!=0;
`ifndef RO
    w1 <= $random%3==0;
`endif
    if( $random%2 ) a1 <= $random;
end
initial begin
    // every word written once through port 0
    force w1 = 1'b0; force c0 = 1'b1; force w0 = 1'b1;
    for( i=0; i<16; i=i+1 ) begin @(posedge clk0); #1 a0 = i[AW-1:0]; force a0 = i[AW-1:0]; end
    repeat(4) @(posedge clk0);
    #1 release a0; release w0; release c0; release w1;
    repeat(8) @(posedge clk0);
    warm = 1;
end
// two writes to one word at the same time have no defined result: neither form may see one
always @(a0,a1,w0,w1) if( warm && a0==a1 && w0 && w1 ) #0 w1 = 1'b0;

always #1 if( warm && $realtime>0 ) begin
    n = n+1;
    if( g0!==q0 || g1!==q1 ) begin
        bad = bad+1;
        if( bad<4 ) $display("  %0t: q0 %h, not %h; q1 %h, not %h", $time, q0, g0, q1, g1);
    end
    if( n==N ) begin
        $display("compared %0d times, %0d differences", n, bad);
        if( bad==0 ) $display("PASS"); else $display("FAIL");
        $finish;
    end
end
endmodule
