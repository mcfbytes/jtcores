/* SPDX-License-Identifier: GPL-3.0-or-later */

// jtrastan_pc060, the 8 nibbles between two CPUs, on this board's RAM and on the other targets' text.
// Both CPUs write and read at random. All outputs must agree on every clock
`timescale 1ns/1ps

module test_mailbox;

reg        clk=0, rst=1, mcen=0, scen=0, mcs=0, scs=0, ma=0, sa=0, mrnw=1, srnw=1;
reg  [3:0] mdo=0, sdo=0;
wire [3:0] gm, gs, qm, qs;
wire [1:0] gc, qc;
integer    i, bad=0, nw0=0, nw1=0, both=0, late=0, used=0;

gold_pc060 gold(.rst(rst),.clk(clk),.main_cen(mcen),.snd_cen(scen),
    .main_dout(mdo),.main_din(gm),.main_addr(ma),.main_rnw(mrnw),.main_cs(mcs),
    .snd_dout(sdo),.snd_din(gs),.snd_addr(sa),.snd_rnw(srnw),.snd_cs(scs),.snd_nmin(gc[0]),.snd_rst(gc[1]) );
jtrastan_pc060 dut(.rst(rst),.clk(clk),.main_cen(mcen),.snd_cen(scen),
    .main_dout(mdo),.main_din(qm),.main_addr(ma),.main_rnw(mrnw),.main_cs(mcs),
    .snd_dout(sdo),.snd_din(qs),.snd_addr(sa),.snd_rnw(srnw),.snd_cs(scs),.snd_nmin(qc[0]),.snd_rst(qc[1]) );

always #5 clk = ~clk;

wire       w0 = dut.u_share.we0, w1 = dut.u_share.we1;
wire [9:0] a0 = dut.u_share.addr0, a1 = dut.u_share.addr1;
reg        w0l=0, w1l=0;
reg  [9:0] a0l=0, a1l=0;

always @(posedge clk) if( !rst ) begin
    used = used | (1<<a0[3:0]) | (1<<a1[3:0]);
    if( a0>7 || a1>7 || w0 && !a0[2] || w1 && a1[2] ) begin bad=bad+1; $display("  an address outside the 8 words"); end
    nw0 = nw0+w0; nw1 = nw1+w1; both = both+(w0&w1);
    late = late + (w0l && !w1 && a1==a0l) + (w1l && !w0 && a0==a1l);   // reads the word written a clock before
    w0l <= w0; w1l <= w1; a0l <= a0; a1l <= a1;
end

initial begin
    repeat(4) @(negedge clk);
    rst = 0;
    for( i=0; i<1600000; i=i+1 ) begin
        @(negedge clk);
        if( {gm,gs,gc}!=={qm,qs,qc} ) begin
            bad = bad+1;
            if( bad<5 ) $display("  at %0t: %b, expected %b", $time, {qm,qs,qc}, {gm,gs,gc});
        end
        mcen = $random; scen = $random;
        if( $random%3==0 ) begin mcs = $random; ma = $random; mrnw = $random; mdo = $random; end
        if( $random%3==0 ) begin scs = $random; sa = $random; srnw = $random; sdo = $random; end
    end
    $display("compared %0d clocks: %0d and %0d writes, %0d at once, %0d reads right after a write, words used %b", i, nw0, nw1, both, late, used[15:0]);
    if( bad==0 && nw0>1000 && nw1>1000 && both>100 && late>100 && used==255 ) $display("PASS"); else $display("FAIL: %0d", bad);
    $finish;
end

endmodule
