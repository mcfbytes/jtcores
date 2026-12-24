/* SPDX-License-Identifier: GPL-3.0-or-later */

// The board's SDRAM chip, refusing what its data sheet does not allow: IS42VM16320G-6 (Rev. 0A), times in ns.
// Unwritten words read as a hash of their address
`timescale 1ns/1ps

module sdram_strict #(parameter
    CW=10,          // column bits
    ROWS_SIM=6,     // row bits kept, the bench uses no more
    ROWS_ALL=0      // 1: other rows may come too, and share the places of these
)(
    input             clk,
    input             cke,
    input             ncs, nras, ncas, nwe,
    input      [12:0] a,
    input      [ 1:0] ba,
    input      [ 1:0] dqm,
    inout      [15:0] dq,
    input             fpga_oe,  // the controller drives DQ, for the bus conflict check
    output integer    errors, reads, writes, acts, refreshes, long_acts
);

real tCK2=10.0, tAC2=8.0, tOH=1.8, tIS=1.5, tIH=1.0, tRCD=18.0, tRP=18.0, tRAS=42.0, tRASMAX=100000.0,
     tRC=60.0, tRFC=80.0, tRRD=12.0, tDPL=15.0, tDALP=12.0, tMRD=12.0, tREF=64000000.0, tINIT=100000.0;

localparam AW=2+ROWS_SIM+CW;

reg  [15:0] mem[0:(1<<AW)-1];
reg         mv [0:(1<<AW)-1];
reg  [ 3:0] open=0, apre=0;
reg  [12:0] row[0:3];
real        t_act[0:3], t_pre[0:3], t_wr[0:3], t_lastact, t_ref, t_mrs, t_clk, t_in, t_first;
real        now, per;
reg         mode_ok=0;
integer     init_pre=0, init_ref=0, bl=0, i, shown=0;
wire [ 3:0] cmd={ncs, nras, ncas, nwe};

// read pipeline: word k goes out tAC after the edge before the one that samples it
reg         rdy[0:7];
reg  [15:0] rdt[0:7];
reg  [15:0] dq_out;
reg         dq_en=0;
assign dq = dq_en ? dq_out : 16'hzzzz;

function [15:0] hash( input [AW-1:0] k );
    hash = { k[7:0], k[15:8] } ^ { 14'd0, k[AW-1:AW-2] } ^ 16'h5ac3;
endfunction

function [AW-1:0] key( input [1:0] b, input [12:0] r, input [CW-1:0] c );
    reg [ROWS_SIM-1:0] f;   // the row bits that are not kept, over the others
    begin
        f   = (r>>ROWS_SIM)<<(ROWS_SIM-4);
        key = { b, r[ROWS_SIM-1:0]^f, c };
    end
endfunction

task err( input [8*44-1:0] msg );
    begin
        errors = errors+1;
        if( shown<12 ) begin
            shown = shown+1;
            $display("  sdram: %0s, bank %0d at %0t", msg, ba, $time);
        end
    end
endtask

initial begin
    errors=0; reads=0; writes=0; acts=0; refreshes=0; long_acts=0;
    for( i=0; i<(1<<AW); i=i+1 ) mv[i]=0;
    for( i=0; i<8; i=i+1 ) rdy[i]=0;
    for( i=0; i<4; i=i+1 ) begin t_act[i]=-1e6; t_pre[i]=-1e6; t_wr[i]=-1e6; row[i]=0; end
    t_lastact=-1e6; t_ref=-1e6; t_mrs=-1e6; t_clk=-1e6; t_in=0; t_first=-1;
end

// setup and hold of every input
always @(ncs, nras, ncas, nwe, a, ba, dqm) begin
    if( $realtime>1 && $realtime-t_clk<tIH && mode_ok ) err("command or address hold");
    t_in = $realtime;
end
real t_dq=0;
always @(dq) if( fpga_oe ) begin
    if( $realtime-t_clk<tIH && cmd===4'b0100 && mode_ok ) err("write data hold");
    t_dq = $realtime;
end

task precharge( input integer b );
    if( open[b] ) begin
        if( now-t_act[b]<tRAS ) err("tRAS");
        if( now-t_act[b]>tRASMAX ) long_acts=long_acts+1; // only seen when all banks ask without a pause
        if( now-t_wr[b]<tDPL ) err("tDPL, precharge after write");
        open[b]=0;
        t_pre[b]=now;
    end
endtask

always @(posedge clk) begin
    now = $realtime;
    if( t_first<0 ) t_first=now;
    if( mode_ok && now-t_clk<tCK2-0.02 ) err("clock faster than CL2 allows");
    per   = now-t_clk;
    t_clk = now;
    if( now-t_in<tIS && mode_ok ) err("command or address setup");
    // auto-precharge done: tRAS and tDPL are met inside the chip
    for( i=0; i<4; i=i+1 ) if( apre[i] && now>=t_pre[i] ) begin
        apre[i]=0; open[i]=0;
    end
    for( i=0; i<7; i=i+1 ) begin rdy[i]=rdy[i+1]; rdt[i]=rdt[i+1]; end
    rdy[7]=0;
    if( cke!==1 ) err("CKE low");
    if( ^{cmd, ba}===1'bx && mode_ok ) err("unknown command");
    if( !ncs && cmd!==4'b0111 ) begin
        if( now-t_ref<tRFC )           err("command inside tRFC");
        if( now-t_mrs<tMRD )           err("command inside tMRD");
        if( !mode_ok && now-t_first<tINIT-100 ) err("command before the 100 us start-up wait");
        case( cmd )
            4'b0000: begin
                if( |open || init_pre==0 || init_ref<2 ) err("mode register set too early");
                if( a[6:4]!=2 || a[3] || !a[9] ) err("mode is not CL2, sequential, single write");
                bl = 1<<a[2:0]; mode_ok=1; t_mrs=now;
                for( i=0; i<4; i=i+1 ) if( now-t_pre[i]<tRP ) err("tRP before mode register set");
            end
            4'b0001: begin
                if( |open ) err("refresh with an open bank");
                for( i=0; i<4; i=i+1 ) if( now-t_pre[i]<tRP ) err("tRP before refresh");
                t_ref=now; refreshes=refreshes+1; init_ref=init_ref+1;
            end
            4'b0010: begin
                if( a[10] ) init_pre=1;
                for( i=0; i<4; i=i+1 ) if( a[10] || ba==i ) begin
                    if( apre[i] ) err("precharge with auto-precharge pending");
                    else precharge(i);
                end
                if( !mode_ok ) for( i=0; i<4; i=i+1 ) t_pre[i]=now;
            end
            4'b0011: begin
                acts=acts+1;
                if( !mode_ok )               err("active before the mode register set");
                if( open[ba] )               err("active on an open bank");
                if( now-t_pre[ba]<tRP )      err("tRP");
                if( now-t_act[ba]<tRC )      err("tRC");
                if( now-t_lastact<tRRD )     err("tRRD");
                if( |a[12:ROWS_SIM] && !ROWS_ALL ) err("row outside the bench's range");
                open[ba]=1; row[ba]=a; t_act[ba]=now; t_lastact=now;
            end
            4'b0101, 4'b0100: begin
                if( !open[ba] )              err("read or write on a closed bank");
                if( apre[ba] )               err("read or write with auto-precharge pending");
                if( now-t_act[ba]<tRCD )     err("tRCD");
                if( cmd[0] ) begin
                    reads=reads+1;
                    for( i=0; i<bl; i=i+1 ) begin
                        rdy[1+i]=1;
                        rdt[1+i]=rd_word(ba,row[ba],(a[CW-1:0]&~(bl-1))|((a[CW-1:0]+i)&(bl-1)));
                    end
                end else begin
                    writes=writes+1;
                    if( now-t_dq<tIS )       err("write data setup");
                    if( ^dq===1'bx )         err("unknown write data");
                    for( i=0; i<8; i=i+1 ) rdy[i]=0; // a write ends a read burst
                    wr_word(key(ba,row[ba],a[CW-1:0]));
                    t_wr[ba]=now;
                end
                if( a[10] ) begin
                    apre[ba]=1;
                    t_pre[ba]=now + (cmd[0] ? bl*per-0.05 : tDALP); // tDAL less tRP
                    if( t_pre[ba]<t_act[ba]+tRAS ) t_pre[ba]=t_act[ba]+tRAS;
                end
            end
            default: err("command not used by this controller");
        endcase
    end
end

function [15:0] rd_word( input [1:0] b, input [12:0] r, input [CW-1:0] c );
    rd_word = mv[key(b,r,c)] ? mem[key(b,r,c)] : hash(key(b,r,c));
endfunction

reg [15:0] old;
task wr_word( input [AW-1:0] k );
    begin
        old = mv[k] ? mem[k] : hash(k);
        mem[k] = { dqm[1] ? old[15:8] : dq[15:8], dqm[0] ? old[7:0] : dq[7:0] };
        mv[k]  = 1;
    end
endtask

// data out: the old word until tOH, unknown until tAC, then the new one. DQM blanks a word two clocks later
reg [1:0] dqm1=0, dqm2=0;
always @(posedge clk) begin
    dqm2 <= dqm1;
    dqm1 <= dqm;
end
always @(posedge clk) begin : out
    reg        v;
    reg [15:0] w;
    #0.001;
    v = rdy[0]; w = rdt[0];
    if( dqm2!=0 && v ) w = { dqm2[1] ? 8'hzz : w[15:8], dqm2[0] ? 8'hzz : w[7:0] };
    #(tOH-0.001);
    if( dq_en || v ) dq_out = 16'hxxxx;
    if( v ) dq_en = 1;
    #(tAC2-tOH);
    dq_out = w;
    dq_en  = v;
end

always @(posedge clk) if( dq_en && fpga_oe && dq_out!==16'hzzzz ) err("both ends drive DQ");

endmodule
