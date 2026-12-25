#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# jtframe_dual_ram as the DE25-Nano builds it against its own text for the other targets, for each clock relation.
# usage: run.sh     OUT is the scratch folder
set -u
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
hdl=$here/../../../../hdl/ram/jtframe_dual_ram.v
new=$here/../../hdl/jtframe_de25_dual_ram.v
out=${OUT:-$here/obj_dir}
mkdir -p "$out"
bad=0
iverilog -E -o "$out/gold.v" "$hdl" && sed -i 's/\bjtframe_dual_ram\(_cen\)\?\b/gold_ram\1/g' "$out/gold.v"
iverilog -E -DMISTER_DE25 -o "$out/dut.v" "$hdl"
one() {   # <name> <CLK> <array file> [defines]
    n=$1 c=$2 f=$3; shift 3
    iverilog -g2012 -s test -DCLKS="$c" -DJTFRAME_DE25_RAMX "$@" -o "$out/$n.vvp" "$here/test.v" "$out/gold.v" "$out/dut.v" "$f" > "$out/$n.log" 2>&1 &&
    vvp -n "$out/$n.vvp" >> "$out/$n.log" 2>&1
    grep -q '^PASS' "$out/$n.log"
}
want() {
    w=$1 t=$2; shift 2
    if one "$@"; then r=PASS; else r=FAIL; fi
    grep -q '^compared\|^FAIL: ' "$out/$1.log" || r="did not run"
    if [ "$r" = "$w" ]; then echo "ok   $t: $r"; else echo "BAD  $t: $r, expected $w"; bad=1; fi
    grep -h '^compared' "$out/$1.log" | sed 's/^/       /'
}
fault() { sed "$2" "$new" > "$out/$1.v"; cmp -s "$out/$1.v" "$new" && { echo "BAD  $1 changed nothing"; bad=1; }; }
want PASS "one clock" one 0 "$new" -DR0=1 -DR1=1
want PASS "one clock, input and output registers" onel 0 "$new" -DR0=1 -DR1=1 -DLAT=1
want PASS "port 1 reads on twice the clock" rd2 1 "$new" -DR0=2 -DR1=1 -DRO=1
want PASS "port 1 reads on half the clock" rdh 1 "$new" -DR0=1 -DR1=2 -DRO=1
want PASS "port 1 reads on four times the clock" rd4 1 "$new" -DR0=4 -DR1=1 -DRO=1
want PASS "both write, clk1 twice clk0" f1 2 "$new" -DR0=2 -DR1=1
want PASS "both write, clk1 twice clk0, registers" f1l 2 "$new" -DR0=2 -DR1=1 -DLAT=1
want PASS "both write, clk0 twice clk1" f0 3 "$new" -DR0=1 -DR1=2
want PASS "both write, clk1 twice clk0, clk0 starts later" f1d 2 "$new" -DR0=2 -DR1=1 -DSKEW=2
want FAIL "fault: CLK 0 with two clocks" b0 0 "$new" -DR0=2 -DR1=1 -DJTFRAME_DE25_CLKCHECK
want FAIL "fault: CLK 3 for CLK 2" b1 3 "$new" -DR0=2 -DR1=1 -DJTFRAME_DE25_CLKCHECK
want FAIL "fault: CLK 2 with four times the clock" b2 2 "$new" -DR0=4 -DR1=1 -DJTFRAME_DE25_CLKCHECK
want FAIL "fault: CLK 2 with clocks half a cycle apart" b6 2 "$new" -DR0=2 -DR1=1 -DSKEW=1 -DJTFRAME_DE25_CLKCHECK
want FAIL "fault: CLK 1 and port 1 writes" b3 1 "$new" -DR0=2 -DR1=1
fault nohold 's/assign q = fresh ? q_raw : q_hold;/assign q = q_raw;/'
want FAIL "fault: no output hold" b4 2 "$out/nohold.v" -DR0=2 -DR1=1
fault phase 's/both    = t==t_x2;/both    = t!=t_x2;/'
want FAIL "fault: the slow port on the wrong edge" b5 2 "$out/phase.v" -DR0=2 -DR1=1
fault nofwd 's/pw1 \&\& pa1==addr0;/1'"'"'b0;/'
want FAIL "fault: port 0 misses port 1's late write" b7 0 "$out/nofwd.v" -DR0=1 -DR1=1
fault early 's/raw1 <= mem\[addr1\];/raw1 <= pw0 \&\& pa0==addr1 ? pd0 : we0 \&\& addr0==addr1 ? data0 : mem[addr1];/'
want FAIL "fault: port 1 reads new data" b8 0 "$out/early.v" -DR0=1 -DR1=1
[ $bad = 0 ] && echo "ram bench: PASS" || { echo "ram bench: FAIL"; exit 1; }
