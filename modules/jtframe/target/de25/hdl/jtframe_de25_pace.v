/* SPDX-License-Identifier: GPL-3.0-or-later */

// Holds the HPS after each ROM byte until the SDRAM has taken it. Bytes that do not go to the
// SDRAM (header, PROM) are released by the time out, as in jtframe_mister_dwnld's DDR loader
module jtframe_de25_pace(
    input            rst,
    input            clk,
    input            hps_download,
    input      [7:0] hps_index,
    input            hps_wr,
    input            prog_rdy,
    output           hps_wait
);

localparam [5:0] IDX_ROM  = 6'h0,
                 IDX_CART = 6'h4;

reg        busy;
reg  [5:0] cnt;
wire       is_rom = hps_index[5:0]==IDX_ROM || hps_index[5:0]==IDX_CART;
wire       start  = hps_wr & is_rom & hps_download;

assign hps_wait = busy | start;

always @(posedge clk) begin
    if( rst ) begin
        busy <= 0;
        cnt  <= 0;
    end else if( start ) begin
        busy <= 1;
        cnt  <= 0;
    end else if( busy ) begin
        cnt <= cnt + 1'd1;
        if( prog_rdy || (&cnt) ) busy <= 0;
    end
end

endmodule
