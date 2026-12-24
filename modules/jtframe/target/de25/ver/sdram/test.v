/* SPDX-License-Identifier: GPL-3.0-or-later */

// jtframe_board_sdram, as the de25 target sets it, against the board's chip with pad delays.
// Bytes are loaded through the prog port first, then the four banks ask at random
`timescale 1ns/1ps

`ifndef TPAD_CK
`define TPAD_CK 3.0
`endif
`ifndef TPAD_IN
`define TPAD_IN 2.0
`endif
`ifndef RUN_US
`define RUN_US 2000
`endif

module test;

localparam SDRAMW=23, LOAD=2048;
localparam real PER=`PER_NS, PH=`PH_NS, TCK=`TPAD_CK, TCM=`TPAD_CK+0.5, TIN=`TPAD_IN;

reg clk=0, clk_ph=0, rst=1, lvbl=0;
always #(PER/2.0) clk = ~clk;
always @(clk) clk_ph <= #(PH) clk;

wire        clk_dq = `CLK_DQ;
wire [15:0] dq_f, dq_c, dout;
wire [12:0] a;
wire [ 1:0] ba, dqm;
wire        nwe, ncas, nras, ncs, cke, init;
wire [ 3:0] ack, rdy, dst, dok;
wire [ 3:0] rd, wr;
wire [SDRAMW-1:0] addr0, addr1, addr2, addr3;
wire [15:0] din0, din1, din2, din3;
wire [ 1:0] dsn0, dsn1, dsn2, dsn3;
reg               prog_en=1, prog_we=0, prog_rd=0;
reg  [SDRAMW-1:0] prog_addr=0;
reg  [15:0]       prog_data=0;
reg  [ 1:0]       prog_dsn=3, prog_ba=0;
wire              prog_rdy, prog_ack, prog_dst, prog_dok;

jtframe_board_sdram #(.SDRAMW(SDRAMW),.MISTER(1)) uut(
    .rst(rst), .clk(clk), .clk_dq(clk_dq), .lvbl(lvbl), .init(init), .prog_en(prog_en),
    .ba0_addr(addr0), .ba1_addr(addr1), .ba2_addr(addr2), .ba3_addr(addr3),
    .burst_addr({SDRAMW{1'b0}}), .burst_ba(2'd0), .burst_rd(1'b0), .burst_wr(1'b0), .burst_din(16'd0),
    .burst_ack(), .burst_rdy(), .burst_dst(), .burst_dok(),
    .ba_rd(rd), .ba_wr(wr),
    .ba0_din(din0), .ba0_dsn(dsn0), .ba1_din(din1), .ba1_dsn(dsn1),
    .ba2_din(din2), .ba2_dsn(dsn2), .ba3_din(din3), .ba3_dsn(dsn3),
    .ba_ack(ack), .ba_rdy(rdy), .ba_dst(dst), .ba_dok(dok), .dout(dout),
    .prog_addr(prog_addr), .prog_data(prog_data), .prog_dsn(prog_dsn), .prog_ba(prog_ba),
    .prog_we(prog_we), .prog_rd(prog_rd),
    .prog_dok(prog_dok), .prog_rdy(prog_rdy), .prog_dst(prog_dst), .prog_ack(prog_ack),
    .sdram_dq(dq_f), .sdram_a(a), .sdram_dqml(dqm[0]), .sdram_dqmh(dqm[1]),
    .sdram_nwe(nwe), .sdram_ncas(ncas), .sdram_nras(nras), .sdram_ncs(ncs),
    .sdram_ba(ba), .sdram_cke(cke)
);

// The pads. The two directions of DQ are apart, as each has its own delay
wire        oe = uut.u_sdram.dq_oe;
wire        ck_p, oe_p;
wire [20:0] cm_p;
wire [15:0] dqo_p;
reg  [15:0] dqi_p;
reg         ck_r=0, oe_r=0;
reg  [20:0] cm_r=0;
reg  [15:0] dqo_r=0;
always @(clk_ph) ck_r <= #(TCK) clk_ph;
always @(*) cm_r  <= #(TCM) { cke, ncs, nras, ncas, nwe, ba, dqm, a[12:1] };
reg a0_r=0;
always @(*) a0_r  <= #(TCM) a[0];
always @(*) dqo_r <= #(TCM) uut.u_sdram.dq_pad;
always @(*) oe_r  <= #(TCM) oe;
assign dq_c = oe_r ? dqo_r : 16'hzzzz;
always @(dq_c) dqi_p <= #(TIN) dq_c;
assign dq_f = oe ? 16'hzzzz : dqi_p;

integer errors, reads, writes, acts, refreshes, long_acts;
sdram_strict u_chip(
    .clk(ck_r), .cke(cm_r[20]), .ncs(cm_r[19]), .nras(cm_r[18]), .ncas(cm_r[17]), .nwe(cm_r[16]),
    .ba(cm_r[15:14]), .dqm(cm_r[13:12]), .a({cm_r[11:0], a0_r}), .dq(dq_c), .fpga_oe(oe_r),
    .errors(errors), .reads(reads), .writes(writes), .acts(acts), .refreshes(refreshes),
    .long_acts(long_acts)
);

wire        go = !rst && !init && !prog_en;
wire [31:0] bad0, bad1, bad2, bad3, n0, n1, n2, n3, mx0, mx1, mx2, mx3;
requester #(0,`LEN0,1) u_ba0( clk, go, addr0, rd[0], wr[0], din0, dsn0, ack[0], rdy[0], dok[0], dout, bad0, n0, mx0 );
requester #(1,`LEN1,0) u_ba1( clk, go, addr1, rd[1], wr[1], din1, dsn1, ack[1], rdy[1], dok[1], dout, bad1, n1, mx1 );
requester #(2,`LEN2,0) u_ba2( clk, go, addr2, rd[2], wr[2], din2, dsn2, ack[2], rdy[2], dok[2], dout, bad2, n2, mx2 );
requester #(3,`LEN3,0) u_ba3( clk, go, addr3, rd[3], wr[3], din3, dsn3, ack[3], rdy[3], dok[3], dout, bad3, n3, mx3 );

always begin
    #15000 lvbl=1;
    #(16600000-15000) lvbl=0;
end

// what the ROM loader writes, one byte at a time
integer k, t, ref0, wait_n, need;
reg [7:0] b;
initial begin
    repeat(20) @(posedge clk);
    rst <= 0;
    @(negedge init);
    for( k=0; k<LOAD; k=k+1 ) begin
        b = $random;
        @(posedge clk);
        prog_ba   <= k[10:9];
        prog_addr <= { 11'd0, k[8:6], 1'b0, k[8:1] };
        prog_data <= {2{b}};
        prog_dsn  <= k[0] ? 2'b01 : 2'b10;
        prog_we   <= 1;
        expect_byte( k[10:9], { k[8:6], 1'b0, k[8:1] }, k[0], b );
        t=0;
        @(posedge clk);
        while( !prog_ack ) @(posedge clk);
        prog_we <= 0;
        while( !prog_rdy && t<200 ) begin @(posedge clk); t=t+1; end
        if( t==200 ) begin $display("FAIL: the loader waits for ever"); $finish; end
    end
    repeat(20) @(posedge clk);
    prog_en <= 0;
    ref0 = refreshes;
    #(`RUN_US*1000.0);
    need = `RUN_US*8192/64000;
    $display("checked reads %0d %0d %0d %0d, wrong %0d %0d %0d %0d, longest wait %0d %0d %0d %0d clocks",
        n0, n1, n2, n3, bad0, bad1, bad2, bad3, mx0, mx1, mx2, mx3);
    $display("chip: %0d errors, %0d reads, %0d writes, %0d actives (%0d rows open for over 100 us), %0d refreshes (at least %0d needed)",
        errors, reads, writes, acts, long_acts, refreshes-ref0, need);
    if( errors==0 && bad0==0 && bad1==0 && bad2==0 && bad3==0 && n0>`RUN_US && n1>`RUN_US && n2>`RUN_US && n3>`RUN_US
        && writes>LOAD+`RUN_US/10 && (`RUN_US<1000 || refreshes-ref0>=need) ) $display("PASS"); else $display("FAIL");
    $finish;
end

// the loaded bytes go to every requester's copy
task expect_byte( input [1:0] bank, input [11:0] ad, input odd, input [7:0] v );
    case( bank )
        0: u_ba0.put( ad, odd, v );
        1: u_ba1.put( ad, odd, v );
        2: u_ba2.put( ad, odd, v );
        3: u_ba3.put( ad, odd, v );
    endcase
endtask

endmodule

module requester #(parameter BANK=0, LEN=32, RW=0)(
    input             clk,
    input             go,
    output reg [22:0] addr,
    output reg        rd,
    output reg        wr,
    output reg [15:0] din,
    output reg [ 1:0] dsn,
    input             ack,
    input             rdy,
    input             dok,
    input      [15:0] dout,
    output reg [31:0] bad,
    output reg [31:0] n,
    output reg [31:0] mx
);

// a bank's address is { row 13, column 10 }, of which the model keeps 6 row bits
localparam WORDS=LEN/16;
reg  [15:0] m[0:(1<<16)-1];
reg         v[0:(1<<16)-1];
reg         busy=0, is_rd=0, burst=0, w;
reg  [ 2:0] cnt=0;
integer     i, stall=0, shown=0;
reg  [15:0] old, exp;

// SDRAM address of the core: { a[22], row, a[8:0] } with 10 column bits
function [15:0] key( input [22:0] x );
    key = { x[9+:6], x[22], x[8:0] };
endfunction
function [15:0] hash( input [15:0] k );
    hash = { k[7:0], k[15:8] } ^ { 14'd0, BANK[1:0] } ^ 16'h5ac3;
endfunction
function [15:0] val( input [22:0] x );
    val = v[key(x)] ? m[key(x)] : hash(key(x));
endfunction
task put( input [11:0] x, input odd, input [7:0] b );
    begin
        old = val({11'd0,x});
        m[key({11'd0,x})] = odd ? {b,old[7:0]} : {old[15:8],b};
        v[key({11'd0,x})] = 1;
    end
endtask

initial begin
    for( i=0; i<(1<<16); i=i+1 ) v[i]=0;
    addr=0; rd=0; wr=0; din=0; dsn=3; bad=0; n=0; mx=0;
end

always @(posedge clk) if( go ) begin
    if( dok && is_rd && busy && cnt<WORDS ) begin
        exp = val( addr+cnt );
        n   = n+1;
        if( dout!==exp ) begin
            bad = bad+1;
            if( shown<4 ) begin shown=shown+1; $display("  bank %0d word %0d of %X: %X, not %X at %0t", BANK, cnt, addr, dout, exp, $time); end
        end
        cnt <= cnt+1;
    end
    stall <= stall+1;
    if( busy && stall>mx ) mx=stall;
    if( ack ) begin
        if( wr ) begin
            old = val(addr);
            m[key(addr)] = { dsn[1] ? old[15:8] : din[15:8], dsn[0] ? old[7:0] : din[7:0] };
            v[key(addr)] = 1;
        end
        rd <= 0; wr <= 0;
    end
    if( rdy && busy && is_rd && cnt+dok!=WORDS ) begin
        bad = bad+1;
        if( shown<4 ) begin shown=shown+1; $display("  bank %0d ready with %0d words at %0t", BANK, cnt+dok, $time); end
    end
    if( (busy && rdy) || !busy ) begin
        busy <= 0;
        if( $random%512==0 ) burst <= ~burst;
        if( burst || $random%8==0 ) begin
            w = RW!=0 && $random%4==0;
            busy  <= 1; stall <= 0; cnt <= 0;
            addr[22]  <= $random;
            if( $random%4==0 ) addr[14:9] <= $random; // often the same row
            addr[8:0] <= $random & ~(WORDS-1);
            is_rd <= !w; rd <= !w; wr <= w;
            din   <= $random; dsn <= $random;
        end
    end
end

endmodule
