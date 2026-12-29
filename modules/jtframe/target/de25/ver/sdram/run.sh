#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# The SDRAM controller of the de25 target against a strict model of the board's chip (sdram_strict.v).
# usage: run.sh [clocks|pads|faults]...   default: all. IV names the Icarus command, OUT the scratch folder
set -u
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
hdl=$here/../../../../hdl
out=${OUT:-$here/obj_dir}
mkdir -p "$out"
bad=0

# one <name> <period ns> <phase ns> <capture clock> <pad out> <pad in> <us> <sdram64.v> <strict model> [defines]
one() {
    name=$1 per=$2 ph=$3 cap=$4 ck=$5 in=$6 us=$7 ctl=$8 chip=$9
    shift 9
    # shellcheck disable=SC2086
    mclk=$(awk "BEGIN{printf \"%d\", 1e9/$per+0.5}")
    ${IV:-iverilog} -g2012 -s test -DJTFRAME_MCLK="$mclk" -o "$out/$name.vvp" -DMISTER_DE25 -DJTFRAME_SHIFT=1 \
        -DPER_NS="$per" -DPH_NS="$ph" -DCLK_DQ="$cap" -DTPAD_CK="$ck" -DTPAD_IN="$in" -DRUN_US="$us" "$@" \
        "$here/test.v" "$chip" "$hdl/jtframe_board_sdram.v" "$ctl" \
        "$hdl"/sdram/jtframe_sdram64_bank.v "$hdl"/sdram/jtframe_sdram64_init.v \
        "${RFSH:-$hdl/sdram/jtframe_sdram64_rfsh.v}" "$hdl"/sdram/jtframe_sdram64_latch.v > "$out/$name.log" 2>&1 &&
    vvp -n "$out/$name.vvp" >> "$out/$name.log" 2>&1
    grep -q '^PASS' "$out/$name.log"
}
L32="-DLEN0=32 -DLEN1=32 -DLEN2=32 -DLEN3=32"
L64="-DLEN0=16 -DLEN1=32 -DLEN2=64 -DLEN3=64 -DJTFRAME_BA0_LEN=16 -DJTFRAME_BA2_LEN=64 -DJTFRAME_BA3_LEN=64"
AP="-DJTFRAME_BA0_AUTOPRECH=1 -DJTFRAME_BA1_AUTOPRECH=1 -DJTFRAME_BA2_AUTOPRECH=1 -DJTFRAME_BA3_AUTOPRECH=1"
HI="-DJTFRAME_SDRAM96"
S180="-DJTFRAME_180SHIFT=1"
CPS="-DLEN0=64 -DLEN1=32 -DLEN2=64 -DLEN3=64 -DJTFRAME_BA0_LEN=64 -DJTFRAME_BA2_LEN=64 -DJTFRAME_BA3_LEN=64 -DJTFRAME_BA0_AUTOPRECH=1"
S64=$hdl/sdram/jtframe_sdram64.v
CHIP=$here/sdram_strict.v
want() {   # want <PASS|FAIL> <what> then one's arguments
    w=$1 t=$2; shift 2
    if one "$@"; then r=PASS; else r=FAIL; fi
    grep -q '^chip' "$out/$1.log" || r="did not run"
    if [ $r = "$w" ]; then echo "ok   $t: $r"; else echo "BAD  $t: $r, expected $w"; bad=1; fi
    grep -h '^checked\|^chip' "$out/$1.log" | sed 's/^/       /'
    [ $r = "$w" ] || grep -h '^  \|rror' "$out/$1.log" | head -8
}

clocks() {
    # shellcheck disable=SC2086
    {
    want PASS "48 MHz, 32-bit reads" c48 20.8333 5.555 clk_ph 3 2 1000 "$S64" "$CHIP" $L32
    want PASS "48 MHz, 16/32/64-bit reads" c48l 20.8333 5.555 clk_ph 3 2 1000 "$S64" "$CHIP" $L64
    want PASS "48 MHz, auto-precharge" c48a 20.8333 5.555 clk_ph 3 2 1000 "$S64" "$CHIP" $L32 $AP
    want PASS "49.15 MHz, 32-bit reads" c49 20.347 5.549 clk_ph 3 2 1000 "$S64" "$CHIP" $L32
    want PASS "50.35 MHz, 32-bit reads" c50 19.862 4.965 clk_ph 3 2 1000 "$S64" "$CHIP" $L32
    want PASS "53.37 MHz, 32-bit reads" c53 18.739 5.495 clk_ph 3 2 1000 "$S64" "$CHIP" $L32
    want PASS "96 MHz, 180 degrees, 32-bit reads" c96 10.4167 5.208 clk 3 2 1000 "$S64" "$CHIP" $L32 $HI
    want PASS "96 MHz, 180 degrees, 16/32/64-bit reads" c96l 10.4167 5.208 clk 3 2 1000 "$S64" "$CHIP" $L64 $HI
    want PASS "96 MHz, 180 degrees, auto-precharge" c96a 10.4167 5.208 clk 3 2 1000 "$S64" "$CHIP" $L64 $HI $AP
    want PASS "96 MHz, 180 degrees, cps1's set-up" cps1 10.4167 5.208 clk 3 2 1000 "$S64" "$CHIP" $CPS $HI
    }
}

pads() {   # which pad delays (clock out + data in) each clock and phase takes
    # 56 MHz breaks tRCD and tRP by 0.14 ns. This chip allows that, so that the read window alone shows
    sed 's/tRCD=18.0, tRP=18.0/tRCD=17.8, tRP=17.8/' "$CHIP" > "$out/chip56.v"
    # 96m: the hold time that syn/jtframe_de25.sdc has at 96 MHz, from runs on the board, not the sheet's
    sed 's/tOH=1.8/tOH=3.8/' "$CHIP" > "$out/chip96.v"
    # shellcheck disable=SC2086
    for f in "48 20.8333 5.555 clk_ph" "96 10.4167 3.2 clk $HI" "96 10.4167 4.2 clk $HI" "96 10.4167 5.208 clk $HI" \
             "96m 10.4167 5.208 clk $HI" \
             "96 10.4167 6.2 clk $HI" "56 17.8571 8.929 clk $S180" "56 17.8571 11.905 clk $S180" "56 17.8571 12.65 clk $S180"; do
        set -- $f; mhz=$1 per=$2 ph=$3 cap=$4; shift 4
        good="" chip=$CHIP
        [ "$mhz" = 56 ] && chip=$out/chip56.v
        [ "$mhz" = 96m ] && chip=$out/chip96.v
        for d in 0.2 1 1.3 1.6 2 3 3.3 3.6 3.9 4.3 5 6 7 7.4 7.8 8.4 9.1 11; do
            in=$(awk "BEGIN{print $d/2}")
            if one "p$mhz-$ph-$d" "$per" "$ph" "$cap" "$in" "$in" 200 "$S64" "$chip" $L32 "$@"; then good="$good $d"; fi
        done
        echo "pads ${mhz%m} MHz$([ "$mhz" = 96m ] && echo ", tOH 3.8"), SDRAM clock at $ph ns: clean with a round trip of$good ns"
        [ -n "$good" ] || bad=1
    done
}

faults() {   # the model must see each planted fault
    # shellcheck disable=SC2086
    {
    sed 's/dq_oe  <= wr_cycle;/dq_oe  <= 1;/' "$S64" > "$out/f_oe.v"
    want PASS "no fault, 48 MHz" f0 20.8333 5.555 clk_ph 3 2 200 "$S64" "$CHIP" $L32
    want PASS "no fault, 96 MHz" f9 10.4167 5.208 clk 3 2 1000 "$S64" "$CHIP" $L32 $HI
    want FAIL "56 MHz, 180 degrees: tRCD and tRP of 17.86 ns" c56 17.857 8.929 clk 5 4 200 "$S64" "$CHIP" $L32 $S180
    sed 's/`ifdef MISTER_DE25/`ifdef NEVER/' "$hdl/sdram/jtframe_sdram64_rfsh.v" > "$out/f_rfsh.v"
    RFSH=$out/f_rfsh.v
    want FAIL "fault: the refresh time of the other boards at 96 MHz" f7 10.4167 5.208 clk 3 2 1000 "$S64" "$CHIP" $L32 $HI
    RFSH=
    want FAIL "fault: DQ always driven" f1 20.8333 5.555 clk_ph 3 2 200 "$out/f_oe.v" "$CHIP" $L32
    want FAIL "fault: 48 MHz states at 96 MHz (tRCD)" f2 10.4167 5.208 clk 3 2 200 "$S64" "$CHIP" $L32
    want FAIL "fault: SDRAM clock in phase" f3 20.8333 0 clk_ph 3 2 200 "$S64" "$CHIP" $L32
    sed 's/sdram_dqmh, sdram_dqml} = MISTER ? sdram_a\[12:11\] : dqm/sdram_dqmh, sdram_dqml} = 2'"'"'b00/' "$S64" > "$out/f_dqm.v"
    want FAIL "fault: byte masks lost" f4 20.8333 5.555 clk_ph 3 2 200 "$out/f_dqm.v" "$CHIP" $L32
    want FAIL "fault: 96 MHz data taken a clock early" f5 10.4167 1.0 clk 0.1 0.1 200 "$S64" "$CHIP" $L32 $HI
    sed 's/tRP=18.0/tRP=21.0/' "$CHIP" > "$out/f_chip.v"
    want FAIL "fault: a chip slower than tRP at 48 MHz" f6 20.8333 5.555 clk_ph 3 2 200 "$S64" "$out/f_chip.v" $L32
    for f in f_oe f_dqm; do cmp -s "$out/$f.v" "$S64" && { echo "BAD  $f changed nothing"; bad=1; }; done
    }
}

[ $# -gt 0 ] || set -- clocks pads faults
for a in "$@"; do "$a"; done
[ $bad = 0 ] && echo "sdram bench: PASS" || { echo "sdram bench: FAIL"; exit 1; }
