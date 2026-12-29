/* SPDX-License-Identifier: GPL-3.0-or-later */

// jtframe_de25_tdp on every clock against a plain model: new data on the writing port, old data on the other,
// port 1 wins a double write. HI0 and HI1 are the address bits of a port that stay 0. REF names another version
`timescale 1ns/1ps
module test_tdp;
localparam AW=5, DW=8;
parameter [AW-1:0] HI0=0, HI1=0;
parameter RO0=0, RO1=0, N=300000;
parameter SYNFILE="";
reg           clk=0;
reg  [DW-1:0] d0=0, d1=0, m[0:(2**AW)-1], g0, g1;
reg  [AW-1:0] a0=0, a1=0;
reg           w0=0, w1=0;
wire [DW-1:0] q0, q1;
integer       i, bad=0, both=0, meet=0, warm=0;

jtframe_de25_tdp #(.DW(DW),.AW(AW),.SYNFILE(SYNFILE)) dut(
    .clk(clk),.data0(d0),.addr0(a0),.we0(w0),.q0(q0),.data1(d1),.addr1(a1),.we1(w1),.q1(q1) );
`ifdef REF
wire [DW-1:0] r0, r1;
`REF #(.DW(DW),.AW(AW),.SYNFILE(SYNFILE)) other(
    .clk(clk),.data0(d0),.addr0(a0),.we0(w0),.q0(r0),.data1(d1),.addr1(a1),.we1(w1),.q1(r1) );
`endif

always #5 clk = ~clk;
initial begin
    $readmemh( SYNFILE, m );
    for( i=0; i<N; i=i+1 ) begin
        @(posedge clk);
        g0 = w0 ? d0 : m[a0];
        g1 = w1 ? d1 : m[a1];
        if( w0 ) m[a0] = d0;
        if( w1 ) m[a1] = d1;
        if( w0 && w1 && a0==a1 ) both = both+1;
        if( w0!=w1 && a0==a1 ) meet = meet+1;
        #1;
        if( q0!==g0 || q1!==g1 ) begin
            bad = bad+1;
            if( bad<4 ) $display("  clock %0d: q0 %h, not %h; q1 %h, not %h", i, q0, g0, q1, g1);
        end
`ifdef REF
        if( q0!==r0 || q1!==r1 ) bad = bad+1;
`endif
        d0 = $random; d1 = $random;
        w0 = !RO0 && $random%3==0;
        w1 = !RO1 && $random%3==0;
        // often the same few words, or the other port's
        if( $random%4 ) a0 = $random & ~HI0;
        if( $random%4 ) a1 = ($random%3==0 ? a0 : $random) & ~HI1;
    end
    $display("compared %0d clocks, %0d double writes, %0d reads of a word being written, %0d differences", N, both, meet, bad);
    if( bad==0 && (RO0 || RO1 || both>1000) && meet>1000 ) $display("PASS"); else $display("FAIL");
    $finish;
end
endmodule
