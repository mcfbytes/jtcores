/* SPDX-License-Identifier: GPL-3.0-or-later */

// The array behind jtframe_dual_ram, one form for each relation of its two clocks (CLK, see target/de25/NOTES.md).
// The idea of using the fast clock is from asturur's port (github.com/asturur/test_b_2, GPL-3.0)

module jtframe_de25_dual_ram #(parameter DW=8, AW=10,
    SYNFILE="",
    ASCII_BIN=0,
    CLK=0
)(
    input               clk0,
    input               cen0,
    input      [DW-1:0] data0,
    input      [AW-1:0] addr0,
    input               we0,
    output     [DW-1:0] q0,

    input               clk1,
    input               cen1,
    input      [DW-1:0] data1,
    input      [AW-1:0] addr1,
    input               we1,
    output     [DW-1:0] q1
);

generate
    if( CLK==0 ) begin : g_one
        reg  [AW-1:0] ahold0, ahold1;
        wire [AW-1:0] ard0 = cen0 ? addr0 : ahold0;
        wire [AW-1:0] ard1 = cen1 ? addr1 : ahold1;

        always @(posedge clk0) begin
            if( cen0 ) ahold0 <= addr0;
            if( cen1 ) ahold1 <= addr1;
        end

        jtframe_de25_tdp #(.DW(DW),.AW(AW),.SYNFILE(SYNFILE),.ASCII_BIN(ASCII_BIN)) u_tdp(
            .clk    ( clk0  ),
            .data0  ( data0 ), .addr0  ( ard0  ), .we0    ( cen0 & we0 ), .q0     ( q0    ),
            .data1  ( data1 ), .addr1  ( ard1  ), .we1    ( cen1 & we1 ), .q1     ( q1    )
        );
    end else if( CLK==1 ) begin : g_read1
        // One copy for each reader: a block has one write and one read port on two clocks
        reg  [DW-1:0] mem0[0:(2**AW)-1], mem1[0:(2**AW)-1];
        reg  [DW-1:0] qq0, qq1;
        reg  [AW-1:0] ahold0, ahold1;
        wire [AW-1:0] ard0 = cen0 ? addr0 : ahold0;
        wire [AW-1:0] ard1 = cen1 ? addr1 : ahold1;

        assign q0 = qq0;
        assign q1 = qq1;

        always @(posedge clk0) begin
            if( cen0 ) ahold0 <= addr0;
            if( cen0 && we0 ) begin
                mem0[ard0] <= data0;
                qq0 <= data0;
            end else qq0 <= mem0[ard0];
        end

        always @(posedge clk0) if( cen0 && we0 ) mem1[ard0] <= data0;

        always @(posedge clk1) begin
            if( cen1 ) ahold1 <= addr1;
            qq1 <= mem1[ard1];
        end

        initial if( SYNFILE!="" ) begin
            if( ASCII_BIN==1 ) begin
                $readmemb( SYNFILE, mem0 );
                $readmemb( SYNFILE, mem1 );
            end else begin
                $readmemh( SYNFILE, mem0 );
                $readmemh( SYNFILE, mem1 );
            end
        end
    end else if( CLK==2 ) begin : g_fast1
        jtframe_de25_ram_x2 #(.DW(DW),.AW(AW),.SYNFILE(SYNFILE),.ASCII_BIN(ASCII_BIN)) u_x2(
            .clk    ( clk0  ), .cen    ( cen0  ), .data   ( data0 ), .addr   ( addr0 ), .we     ( we0   ), .q      ( q0    ),
            .clk_x2 ( clk1  ), .cen_x2 ( cen1  ), .data_x2( data1 ), .addr_x2( addr1 ), .we_x2  ( we1   ), .q_x2   ( q1    )
        );
    end else begin : g_fast0
        jtframe_de25_ram_x2 #(.DW(DW),.AW(AW),.SYNFILE(SYNFILE),.ASCII_BIN(ASCII_BIN)) u_x2(
            .clk    ( clk1  ), .cen    ( cen1  ), .data   ( data1 ), .addr   ( addr1 ), .we     ( we1   ), .q      ( q1    ),
            .clk_x2 ( clk0  ), .cen_x2 ( cen0  ), .data_x2( data0 ), .addr_x2( addr0 ), .we_x2  ( we0   ), .q_x2   ( q0    )
        );
    end
endgenerate

`ifdef JTFRAME_DE25_CLKCHECK
// Simulation only: the clocks must be what CLK says
integer n0=0, n1=0;
realtime t0=0, t1=0;
always @(posedge clk0) begin t0=$realtime; n0=n0+1; end
always @(posedge clk1) begin t1=$realtime; n1=n1+1; end
generate
    if( CLK==0 ) begin
        always @(clk0, clk1) #0.01 if( clk0!==clk1 ) begin $display("FAIL: %m has two clocks"); $finish; end
    end else if( CLK==2 ) begin
        always @(posedge clk0) begin
            #0.01 if( n0>8 && (t1!=t0 || n1!=2) ) begin $display("FAIL: clk1 is not twice clk0 in %m"); $finish; end
            n1 = 0;
        end
    end else if( CLK==3 ) begin
        always @(posedge clk1) begin
            #0.01 if( n1>8 && (t1!=t0 || n0!=2) ) begin $display("FAIL: clk0 is not twice clk1 in %m"); $finish; end
            n0 = 0;
        end
    end
endgenerate
`endif

endmodule

// Two ports that read and write, on a clock and on its double. The array runs on the double clock alone.
// The slow port acts on the edges that both clocks share, and its output holds until the next one
module jtframe_de25_ram_x2 #(parameter DW=8, AW=10,
    SYNFILE="",
    ASCII_BIN=0
)(
    input               clk,
    input               cen,
    input      [DW-1:0] data,
    input      [AW-1:0] addr,
    input               we,
    output     [DW-1:0] q,

    input               clk_x2,
    input               cen_x2,
    input      [DW-1:0] data_x2,
    input      [AW-1:0] addr_x2,
    input               we_x2,
    output     [DW-1:0] q_x2
);

wire [DW-1:0] q_raw;
reg  [DW-1:0] q_hold;
reg  [AW-1:0] ahold, ahold_x2;
reg           t=0, t_x2=0, fresh=0;
wire          both    = t==t_x2;      // the next edge of clk_x2 is one of clk too
wire          cen_b   = both & cen;
wire [AW-1:0] ard     = cen_b  ? addr    : ahold;
wire [AW-1:0] ard_x2  = cen_x2 ? addr_x2 : ahold_x2;

// No enable at the array's output: Quartus Prime Pro would not infer a block RAM
assign q = fresh ? q_raw : q_hold;

always @(posedge clk) t <= ~t;

always @(posedge clk_x2) begin
    t_x2  <= t;
    fresh <= both;
    if( fresh ) q_hold <= q_raw;
end

always @(posedge clk_x2) begin
    if( cen_b  ) ahold    <= addr;
    if( cen_x2 ) ahold_x2 <= addr_x2;
end

jtframe_de25_tdp #(.DW(DW),.AW(AW),.SYNFILE(SYNFILE),.ASCII_BIN(ASCII_BIN)) u_tdp(
    .clk    ( clk_x2  ),
    .data0  ( data    ), .addr0  ( ard     ), .we0    ( cen_b  & we    ), .q0     ( q_raw ),
    .data1  ( data_x2 ), .addr1  ( ard_x2  ), .we1    ( cen_x2 & we_x2 ), .q1     ( q_x2  )
);

endmodule

// One clock, two ports that read and write: new data on the writing port, old data on the other, as on the DE10.
// The block RAM has no old data for two writers, so a write lands a clock late and is forwarded meanwhile
module jtframe_de25_tdp #(parameter DW=8, AW=10,
    SYNFILE="",
    ASCII_BIN=0
)(
    input               clk,
    input      [DW-1:0] data0, data1,
    input      [AW-1:0] addr0, addr1,
    input               we0, we1,
    output     [DW-1:0] q0, q1
);

(* ramstyle = "no_rw_check" *) reg [DW-1:0] mem[0:(2**AW)-1];
reg  [DW-1:0] raw0, raw1, fwd0=0, fwd1=0, pd0=0, pd1=0;
// kept: an address bit that is always 0 here and at a read port would cost the block RAM (NOTES.md, "RAM inference")
(* preserve_syn_only *) reg [AW-1:0] pa0=0, pa1=0;
reg           sel0=0, sel1=0, pw0=0, pw1=0;
// of two writes to one word at once, port 1's lands
wire          land0 = pw0 && !(pw1 && pa1==pa0);

assign q0 = sel0 ? fwd0 : raw0;
assign q1 = sel1 ? fwd1 : raw1;

always @(posedge clk) begin
    { pw0, pa0, pd0 } <= { we0, addr0, data0 };
    { pw1, pa1, pd1 } <= { we1, addr1, data1 };
    sel0 <= we0 || pw0 && pa0==addr0 || pw1 && pa1==addr0;
    sel1 <= we1 || pw0 && pa0==addr1 || pw1 && pa1==addr1;
    fwd0 <= we0 ? data0 : pw1 && pa1==addr0 ? pd1 : pd0;
    fwd1 <= we1 ? data1 : pw1 && pa1==addr1 ? pd1 : pd0;
end

always @(posedge clk) begin
    if( land0 ) mem[pa0] <= pd0;
    raw0 <= mem[addr0];
`ifdef JTFRAME_DE25_RAMX    // simulation: what the block RAM leaves undefined
    if( land0 && pa0==addr0 || pw1 && pa1==addr0 ) raw0 <= {DW{1'bx}};
`endif
end

always @(posedge clk) begin
    if( pw1 ) mem[pa1] <= pd1;
    raw1 <= mem[addr1];
`ifdef JTFRAME_DE25_RAMX
    if( land0 && pa0==addr1 || pw1 && pa1==addr1 ) raw1 <= {DW{1'bx}};
`endif
end

initial if( SYNFILE!="" ) begin
    if( ASCII_BIN==1 ) $readmemb( SYNFILE, mem );
    else               $readmemh( SYNFILE, mem );
end

endmodule
