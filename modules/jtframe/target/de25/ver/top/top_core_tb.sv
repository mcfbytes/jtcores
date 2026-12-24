/* SPDX-License-Identifier: GPL-3.0-or-later */

// de25_top with a JTFRAME core as exported, against the framework's bench HPS and the strict SDRAM chip.
// The host releases the fabric, reads CONF_STR and loads a ROM; the core must then run and draw frames
`timescale 1ns/1ps
`default_nettype none

`ifndef TB_BYTES
`define TB_BYTES 6000
`endif

// de25_pll_core as de25/core_mhz makes it: the base clock, its half, its double and the SDRAM's
module de25_pll_core(input wire refclk, input wire rst, output reg outclk_0, output reg outclk_1, output reg outclk_2,
                     output reg outclk_3, output reg locked);
localparam real HALF=250.0/`TB_BASE_MHZ;    // half a period of the double clock
reg [1:0] n=0;
initial begin
    { outclk_0, outclk_1, outclk_2, outclk_3, locked } = 0;
    wait( rst===1'b0 );
    @(posedge refclk);
    fork
        #300 locked = 1;
        forever begin
            #(HALF);
            if( !outclk_2 ) begin
                n = n+2'd1;
                { outclk_1, outclk_0 } = { n[1:0]==1 ? 1'b1 : n[1:0]==3 ? 1'b0 : outclk_1, n[0] };
            end
            outclk_2 = ~outclk_2;
        end
    join
end
always @(`TB_SDRAM_FROM) outclk_3 <= #(`TB_SDRAM_NS) `TB_SDRAM_FROM;
endmodule

module top_core_tb;

reg CLOCK2_50=0, CLOCK1_50=0;
always #10 CLOCK2_50 = ~CLOCK2_50;
always #10 CLOCK1_50 = ~CLOCK1_50;
wire cam_scl, cam_sda, hdmi_scl, hdmi_sda;
pullup(cam_scl);  pullup(cam_sda);
pullup(hdmi_scl); pullup(hdmi_sda);

wire [12:0] sa;
wire [15:0] sdq;
wire [ 1:0] sba;
wire        dqml, dqmh, nwe, ncas, nras, ncs, ncs2, sck, cke;
tri         tx_de, tx_hs, tx_vs;
wire [23:0] tx_d;

de25_top #(.INIT_HOLD(21'd2000)) dut(
    .CLOCK2_50(CLOCK2_50), .CLOCK1_50(CLOCK1_50),
    .CAM_I2C_SCL(cam_scl), .CAM_I2C_SDA(cam_sda),
    .KEY(2'b11), .SW(4'd0), .LED(),
    .SDRAM_A(sa), .SDRAM_DQ(sdq), .SDRAM_BA(sba), .SDRAM_DQML(dqml), .SDRAM_DQMH(dqmh),
    .SDRAM_nWE(nwe), .SDRAM_nCAS(ncas), .SDRAM_nRAS(nras), .SDRAM_nCS(ncs), .SDRAM_nCS2(ncs2),
    .SDRAM_CLK(sck), .SDRAM_CKE(cke),
    .HDMI_TX_CLK(), .HDMI_TX_D(tx_d), .HDMI_TX_DE(tx_de), .HDMI_TX_HS(tx_hs), .HDMI_TX_VS(tx_vs), .HDMI_TX_INT(1'b1),
    .HDMI_I2C_SCL(hdmi_scl), .HDMI_I2C_SDA(hdmi_sda),
    .HDMI_MCLK(), .HDMI_SCLK(), .HDMI_LRCLK(), .HDMI_I2S()
);

// the pads: 1.5 ns each way
wire        oe = `FRAME.u_board.u_sdram.`TB_CTL.dq_oe;
reg         ck_p=0, oe_p=0, cke_p=0;
reg  [ 3:0] cm_p=4'hf;
reg  [16:0] ad_p=0;
integer     errors, reads, writes, acts, refreshes, long_acts;
always @(sck) ck_p <= #1.5 sck;
always @*  begin cm_p <= #2 { ncs, nras, ncas, nwe }; ad_p <= #2 { sba, dqmh, dqml, sa }; oe_p <= #2 oe; cke_p <= #2 cke; end
sdram_strict #(.ROWS_SIM(9)) u_chip(
    .clk(ck_p), .cke(cke_p), .ncs(cm_p[3]), .nras(cm_p[2]), .ncas(cm_p[1]), .nwe(cm_p[0]),
    .a(ad_p[12:0]), .ba(ad_p[16:15]), .dqm(ad_p[14:13]), .dq(sdq), .fpga_oe(oe),
    .errors(errors), .reads(reads), .writes(writes), .acts(acts), .refreshes(refreshes), .long_acts(long_acts)
);

localparam [28:0] STAT=29'h1_000C, FCTRL=29'h1_0014, GPO=29'h1_0100, GPI=29'h1_0104;
localparam [31:0] IOVIEW=32'h8000_0000, UIO=32'h0010_0000, FIO=32'h0004_0000, STROBE=32'h0002_0000;
integer fails=0;

task check( input string what, input ok );
    if( ok===1'b1 ) $display("  ok %s", what);
    else begin $display("FAIL %s", what); fails = fails+1; end
endtask
task automatic rd( input [28:0] a, output [31:0] d ); dut.hps.lw_read(a, d); endtask
task automatic wr( input [28:0] a, input [31:0] d );  dut.hps.lw_write(a, d, 4'hF); endtask

// a word of the four-phase link, as Main's fpga_spi sends it
task automatic spi_w( input [31:0] base, input [15:0] din, output [15:0] reply );
    reg [31:0] g;
    integer n, ph;
    begin
        wr(GPO, base|din);
        for( ph=1; ph>=0; ph=ph-1 ) begin
            wr(GPO, base|din|(ph ? STROBE : 0));
            n=0; g = ph ? 0 : 32'h0002_0000;
            while( g[17]!==ph[0] ) begin
                rd(GPI, g); n=n+1;
                if( n>5000 ) begin $display("FAIL link: ack stuck at word %h", din); $finish; end
            end
        end
        reply = g[15:0];
    end
endtask

// the ROM: what the loader must have put in the chip. ROMs are not part of the repository
reg  [7:0] rom[0:`TB_BYTES-1];
reg [15:0] r;
reg [31:0] d;
reg [8*8192-1:0] cs;
integer    k, bad, dup, strlen, to, fc, n, t0;
reg        seen[0:(1<<22)-1];
initial for( k=0; k<`TB_BYTES; k=k+1 ) rom[k] = $random;

// where the core's own loader sends each byte: it may swap address bits of graphics
reg  [23:0] pa[0:`TB_BYTES-1];
reg  [ 1:0] pb[0:`TB_BYTES-1], pm[0:`TB_BYTES-1];
integer     pn=0, order=0;
reg         we_l=0;
always @(posedge `FRAME.clk_rom) begin
    we_l <= `FRAME.prog_we;
    if( `FRAME.prog_we && !we_l && `FRAME.ioctl_rom ) begin
        if( pn<`TB_BYTES ) begin
            pa[pn] = `FRAME.prog_addr; pb[pn] = `FRAME.prog_ba; pm[pn] = `FRAME.prog_mask;
            if( `FRAME.prog_data!=={2{rom[pn]}} || (pm[pn]!=2'b01 && pm[pn]!=2'b10) ) order = order+1;
        end
        pn = pn+1;
    end
end

// not connected, as in the framework's Template: synthesis reads 0, a simulator Z
initial force `FRAME.u_hps_io.EXT_BUS[32] = 1'b0;

integer vs_n=0, hs_n=0, tx_vs_n=0, de_n=0, snd_n=0, waits=0, maxwait=0, w_now=0;
integer bk[0:3], bi, lvbl_n=0;
always @(posedge `EMU.vs)     vs_n = vs_n+1;    // the game's: JTFRAME's copy starts after two whole frames
always @(posedge `EMU.LVBL)   lvbl_n = lvbl_n+1;
always @(posedge `FRAME.clk_rom) for( bi=0; bi<4; bi=bi+1 )
    if( `FRAME.ba_ack[bi] && `FRAME.ba_rd[bi] ) bk[bi] = bk[bi]+1;
always @(posedge `EMU.VGA_HS) hs_n = hs_n+1;
always @(posedge `EMU.VGA_DE) de_n = de_n+1;
always @(posedge tx_vs)       tx_vs_n = tx_vs_n+1;

initial begin
    dut.rst_release.release_ns = 3000.0;
    #0 $power0(dut.sys_top.emu);
    #1000 dut.hps.hrst = 1'b0;
    wait( dut.ninit_done===1'b0 );
    repeat(40) @(posedge CLOCK2_50);
    dut.hps.load_handshake(to, fc);
    check("the firmware's handshake", to==0);
    wr(FCTRL, 32'd1);
    n=0; d=0;
    while( d[2]!==1'b1 && n<200 ) begin rd(STAT, d); n=n+1; end
    check("the fabric is released", d[2]);
    wr(GPO, IOVIEW);
    #60000;     // the core's reset, 2000 cycles here
    strlen = `FRAME.u_hps_io.STRLEN;
    cs     = `FRAME.u_hps_io.CONF_STR;
    spi_w(IOVIEW|UIO, 16'h0014, r);
    bad = 0;
    for( k=1; k<=strlen+1; k=k+1 ) begin
        spi_w(IOVIEW|UIO, 16'h0000, r);
        if( r[7:0] !== (k<=strlen ? cs[(strlen-k)*8+:8] : 8'h00) ) begin
            if( bad<4 ) $display("  byte %0d: %h, not %h", k, r, cs[(strlen-k)*8+:8]);
            bad = bad+1;
        end
    end
    wr(GPO, IOVIEW);
    $display("  CONF_STR: %0d bytes, %0d wrong", strlen, bad);
    check("CONF_STR read over the link", bad==0 && strlen>20);

    wait( `FRAME.u_board.sdram_init===1'b0 );
    // some ROM bytes over the link: index 0, start, data, end
    spi_w(IOVIEW|FIO, 16'h0055, r); spi_w(IOVIEW|FIO, 16'h0000, r); wr(GPO, IOVIEW);
    spi_w(IOVIEW|FIO, 16'h0053, r); spi_w(IOVIEW|FIO, 16'h00FF, r); wr(GPO, IOVIEW);
    #1000 check("hps_io starts the download", `FRAME.hps_download);
    check("the game is held in reset during the download", `EMU.game_rst);
    spi_w(IOVIEW|FIO, 16'h0054, r);
    for( k=0; k<256; k=k+1 ) spi_w(IOVIEW|FIO, {8'd0,rom[k]}, r);
    wr(GPO, IOVIEW);
    // the rest as the OCRAM player does at its fastest: 7 free clocks after each strobe
    @(posedge `FRAME.clk_rom);
    for( k=256; k<`TB_BYTES; k=k+1 ) begin
        #1;
        force `FRAME.hps_wr   = 1'b1;
        force `FRAME.hps_addr = k[26:0] + ( k<`TB_BYTES/4 ? 27'd0 : k<`TB_BYTES/2 ? `TB_BA1 - `TB_BYTES/4 :
                                k<`TB_BYTES/4*3 ? `TB_BA2 - `TB_BYTES/2 : `TB_BA3 - `TB_BYTES/4*3 );
        force `FRAME.hps_dout = rom[k];
        @(posedge `FRAME.clk_rom); #1;
        force `FRAME.hps_wr   = 1'b0;
        n = 0; w_now = 0;
        while( n<7 ) begin
            @(posedge `FRAME.clk_rom);
            n = `FRAME.u_hps_io.ioctl_wait===1'b0 ? n+1 : 0;
            w_now = w_now+1;
            if( w_now>2000 ) begin $display("FAIL the download waits for ever"); $finish; end
        end
        if( w_now>maxwait ) maxwait = w_now;
    end
    release `FRAME.hps_wr; release `FRAME.hps_addr; release `FRAME.hps_dout;
    #2000;
    spi_w(IOVIEW|FIO, 16'h0053, r); spi_w(IOVIEW|FIO, 16'h0000, r); wr(GPO, IOVIEW);
    check("the download ends", !`FRAME.hps_download);
    check("each byte makes one write, in order", pn==`TB_BYTES && order==0 && writes==`TB_BYTES);
    bad = 0; dup = 0;
    for( k=0; k<`TB_BYTES; k=k+1 ) begin : cmp
        reg [20:0] at;
        reg [15:0] got;
        at  = { pb[k], pa[k][17:9], 1'b0, pa[k][8:0] };
        got = u_chip.mv[at] ? u_chip.mem[at] : 16'hxxxx;
        if( pb[k]!=k/(`TB_BYTES/4) || (pm[k]==2'b10 ? got[7:0] : got[15:8])!==rom[k] ) begin
            if( bad<4 ) $display("  byte %0d, bank %0d word %h: %h, not %h", k, pb[k], pa[k], got, rom[k]);
            bad = bad+1;
        end
        if( seen[{at,pm[k][0]}]===1'b1 ) dup = dup+1;
        seen[{at,pm[k][0]}] = 1;
    end
    check("no two bytes share a place", dup==0);
    $display("  ROM: %0d bytes, %0d wrong; a byte took %0d clocks at most; %0d writes", `TB_BYTES, bad, maxwait, writes);
    check("every ROM byte is in the SDRAM", bad==0 && maxwait>7);

`ifdef TB_PRESET
    `EMU.`TB_PRESET;    // the core's line counter near the end of a frame, to see one end soon
`endif
    for( k=0; k<4; k=k+1 ) bk[k] = 0;
    lvbl_n=0; vs_n=0; hs_n=0; de_n=0; tx_vs_n=0; t0=reads;
    #(`TB_MS*1000000.0);
    $display("  reads of each bank: %0d %0d %0d %0d; outputs DE %b HS %b VS %b RGB %h", bk[0], bk[1], bk[2], bk[3],
        `EMU.VGA_DE, `EMU.VGA_HS, `EMU.VGA_VS, {`EMU.VGA_R, `EMU.VGA_G, `EMU.VGA_B});
    $display("  %0d ms of play: %0d VS, %0d HS, %0d DE lines, %0d HDMI frames, %0d SDRAM reads, %0d refreshes",
        `TB_MS, vs_n, hs_n, de_n, tx_vs_n, reads-t0, refreshes);
    check("the game left its reset", `EMU.game_rst===1'b0);
    check("the game draws frames", vs_n==1 && lvbl_n==1 && hs_n>`TB_MS*13 && de_n>10 && de_n<hs_n/2);
    check("the picture's signals are known", ^{`EMU.VGA_DE, `EMU.VGA_HS, `EMU.VGA_VS, `EMU.VGA_R, `EMU.VGA_G, `EMU.VGA_B}!==1'bx);
    check("the game reads the SDRAM", bk[0]>0 && bk[1]>0 && bk[2]>0 );
    $display("  SDRAM: %0d errors, %0d reads, %0d writes", errors, reads, writes);
    check("the SDRAM chip refuses nothing", errors==0);
    if( fails==0 ) $display("PASS top_core_tb"); else $display("FAIL top_core_tb: %0d", fails);
    $finish;
end

endmodule
`default_nettype wire
