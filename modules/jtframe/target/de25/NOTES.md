# The DE25-Nano target: decisions, numbers and open points

Status: 86 cores export and pass the static checks, and 82 of them pass a simulation of the real top. 77 were built with
Quartus (2026-12-25 to 29), all before the merge of upstream's 8eb371398, which changes files in every core. slap, harier and taitox are new and not built. On the board 76 of 77 loaded with a good picture (2026-12-29; pictures only). Six wait (ktiger, wardnr,
rastan, vlfied, gals, narc): see "Read window", "Memory" and "Other cores". A size or margin is an estimate unless it is said to come from a fit.

## Decisions

- **One target, no per-core change.** `de25` counts as `mister` wherever JTFRAME asks for the target's name
  (`src/jtframe/macros/de25.go`): the `[mister]` sections, the clock-enable tables and the PLL choice are the same, so
  the generated game module of a core is the same file for both boards.
- **The framework is used as it is.** `fw/` holds its `sys/`, `de25/`, `tb/` and `docs/` at commit 206dc07 without a
  change. What it lacks is worked around in this target's own files and listed under "Framework requests".
- **The project is exported, not built in place.** The framework's tools expect one folder with a fixed layout.
- **Beta and private cores are refused.** The beta lock opens with a key made for `mister` and `pocket`; a build here
  would have no lock at all. xmen, prmr, rungun and moo need the private jt539; no other implementation is put in its place.
- **Clocks.** One integer PLL from CLK_50M makes all core clocks. The trimmed 50 MHz input feeds the HDMI pixel clock
  only. `JTFRAME_PLL_TUNE`, which changes the core's clock at run time, is refused; no core sets it.
- **SDRAM pins.** The controller's registers no longer hold Z: a data register and an output-enable register do the
  same, one for one, since Quartus Prime Pro accepts no other form (`jtframe_sdram64.v`, `jtframe_burst_io.v`).
- **Two-clock RAM.** Agilex 5 has no RAM with two write ports on two clocks. Every RAM with two ports
  (`jtframe_dual_ram` and the modules built on it) has a parameter `DE25_CLK` on this board alone, which tells how its
  clocks relate. `hdl/jtframe_de25_dual_ram.v` holds one form for each value; see "RAMs with two clocks" below.
- **ROM load.** The framework can deliver a byte every 7 clocks, faster than the SDRAM controller takes one.
  `jtframe_de25_pace.v` holds the host until each ROM byte is written.
- **ROM load through DDR.** The host leaves the ROM at 0x3000_0000 of the core's DDR, gives its size at the start, and
  then JTFRAME copies it to the SDRAM, as on MiSTer. This framework's `hps_io` adds one to the address at the end of a
  download with no data and JTFRAME's own does not, so `jtframe_mister_dwnld.v` takes one off. The host's last word
  waits until the copy is done.
- **Constraints of a core or module** (`syn/timing.sdc`) name `module:instance`, and Quartus Prime Pro has the instance
  name alone, so a rule could reach other registers. They are left out and `de25/sdc_disposition` says so. Those rules
  only relax paths: without them a build is harder to close, not wrong. gng has none.
- **Left out, as the board has no such connector:** user port and DB15 joysticks, UART, analog video, CRT offset,
  scale and 480i, and their menu entries. The Sinden border is missing too (see "Framework requests").
- **Nets used before their declaration.** Quartus Prime Pro can make a 1-bit net at the first use and drop what the
  declaration says. 18 files of JTFRAME, its modules and the cores do this, among them the 6801 core, whose 5-bit
  `jsr_sel` picks the microcode's subroutine. `export.py` moves each such declaration up, in the exported copy alone, and
  lists them in `EXPORT`. The order of declarations has no other meaning in Verilog.
- **The generator must be this branch's.** An older `jtframe` takes `de25` for an unknown name: no `[mister]` sections,
  other clocks and no refusal of betas, all without an error. `export.py` asks it for a beta core first and stops unless
  it refuses. It also stops if the program was built from other sources than those of HEAD. `EXPORT` holds its hash.
- **Licences.** `licences/` in the project holds the licence of each module that has files in `rtl/`, and
  `licences/FILES` says which file is under which. tms34010 is MIT; ikaopm and jttc0030cmd are BSD, and their
  notices must stay with the source.
- **Two definitions of a module** stop the export. That will happen when the framework gets a DE25 form of a module that
  this target has a copy of (requests 1, 2 and 5 below): remove the copy in the commit that updates `fw/`.
- **Generated files.** Microcode (`*.vh`, `*.uc`) and `jt<core>_header.v` (from `registers` in `mame2mra.toml`, as `bin/gen-header.sh` makes it) go into the project. An include file that is
  nowhere stops the export.

## Macros of the project

| macro | why |
|---|---|
| `MISTER_DE25`, `MISTER_DE25_VIDEO`, `MISTER_DE25_SI5332` | the board; HDMI through the framework; pixel clock trimmed to the core |
| `MISTER_LW`, `MISTER_LW_PAD` | the framework's link with controllers. `MISTER_LW_EVT` stays out: no host uses it |
| `MISTER_OCRAM`, `MISTER_OCRAM_OSD`, `MISTER_OCRAM_FIO` | mailbox: OSD and file load |
| `MISTER_OCRAM_FIO_GAP=7` | the slowest pace on offer; the SDRAM needs more, see "ROM load" |
| `MISTER`, `JTFRAME_...` | from `jtframe cfgstr --target=de25`, the values of the MiSTer target |
| `MISTER_FB` | vertical cores, for the turned picture; from `jtframe`, as on MiSTer |
| `MISTER_DE25_DDRAM_LL` | the DDR port's fast form, in the seven vertical cores with 8 MHz pixels: `[de25]` in their `macros.def`. See "The turned picture with HQ2x" |

The DE10-Nano project of a core is JTFRAME's own (`target/mister/mister.qsf`). Its two other macros, `ARCADE_SYS` and
`USE_SDRAM`, are read by no file of the core or of JTFRAME.

## Clocks

From 50 MHz, `base = 50 * M / N / C`. The PLL also gives half and double. Same figures as on the DE10-Nano within
0.01 ppm (`pll.tbl`, found with the framework's `pll-search.py`).

| JTFRAME PLL | base, MHz | M / N / C | SDRAM clock phase, base / double, ps |
|---|---|---|---|
| pll5000 | 40 | 64 / 1 / 80 | 6250 / 6250 |
| pll6000 | 48 | 48 / 1 / 50 | 5555 / 5383 |
| pll6048 | 48.379630 | 209 / 4 / 54 | 5598 / 5276 |
| pll6144 | 49.147727 | 173 / 4 / 44 | 5549 / 5202 |
| pll6293 | 50.347222 | 145 / 3 / 48 | 4965 / 4863 |
| pll6443 | 51.543210 | 167 / 3 / 54 | 2425 / 4850 |
| pll6671 | 53.365385 | 111 / 2 / 52 | 5495 / 4415 |
| pll7000 | 56 | 56 / 1 / 50 | 4464 / 4464 |
| pll7159 | 57.272727 | 252 / 5 / 44 | 1984 / 4960 |

With `JTFRAME_180SHIFT` the phase is half a period of the SDRAM clock, as the DE10's `altddio_out` makes it. gng uses
pll6000: 48, 24, 96 and the SDRAM's 48 MHz at 5555 ps. The clock enables come from the same generated file as for
`mister`: `jtgng_game_sdram.v` is byte-identical.

The phases are the DE10-Nano's, where they fit a 3.3 V module. On this board they are only a starting point.

## RAMs with two clocks

| `DE25_CLK` | the clocks | the form |
|---|---|---|
| 0 | port 1's clock is port 0's | one array on that clock |
| 1 | any two; port 1 only reads | one copy for each reader, each with one write and one read port |
| 2 or 3 | one is twice the other and all edges of the slow one are shared; both ports write | one array on the fast clock. The slow port acts on the shared edges alone, and its output holds between them |

- `export.py` reads every instance in the project. One clock name on both ports is 0. A second port whose write enable is
  the constant 0 becomes 1 in the exported copy (listed in `EXPORT`). Anything else needs a `DE25_CLK` in the source,
  under `MISTER_DE25`, and the export stops without one. So no list of cores is kept.
- Both ports write on two clocks in one core: cop (`jtcop_prot`, 48 and 24 MHz), form 3. ajax, roadf and track did so too until upstream
  put both ports of their shared RAMs on the fast clock (merged 2026-12-29). In cps2, gng and the line frame buffer the
  two names are one net, so they have 0.
- The behaviour is the same to the clock edge. `ver/ram/run.sh` runs each form beside the text of the other targets, with
  random traffic, and compares both outputs all the time. Seven planted faults or wrong values are seen.
- `ver/top/run.py` checks on the real top of each core that the clocks are what `DE25_CLK` says.
- The other port of these cores (github.com/asturur/test_b_2, GPL-3.0) clocks the RAM on the fast clock too, with a
  parameter `CLK0_HALF_RATE`. That is where the idea was seen; no text of it is used.
- An enable at the array's output would keep Quartus Prime Pro from inferring a block RAM (Info 276007), so the slow
  port reads on each fast edge and a register holds its data.
- Paths from the slow clock into these RAMs now have one fast clock, 20.8 ns, where the DE10 gave them two. They may get a
  multicycle constraint if a fit needs it.
- `jt9346` (EEPROM; cps1, cps15, cps2, pang) has its own RAM, whose two clocks are one net in every core. It takes both
  ports from that net.

## RAM inference

`jtframe_de25_tdp` is the array of the forms 0, 2 and 3. Quartus makes a quad-port block of it: two write addresses, the delayed
`pa0` and `pa1`, and two read addresses, `addr0` and `addr1`.

- **Symptom.** `Info (276012): RAM logic "...|g_one.u_tdp|mem" is uninferred due to too many ports`. It is only an Info. The RAM is
  made of registers, and the build may still fit, meet timing and end in "DONE".
- **Where** (builds of 2026-12-29, 5 of 72): twin16 `u_bram_pal` and `u_bram_fram` (`pal_addr[11]` and `fram_addr[13:12]` are 0;
  91,000 LUTs and 164,000 registers, no fit), dd2 `u_sub|u_shared` (`{1'b0,main_AB}`), ddrbl `u_objbuf` twice (`obj_dcol[8]` is 0),
  outrun and shanon `u_sound|u_pcm|u_ram` (`{1'b0,cpu_addr}`).
- **Cause.** One port's address has a bit that is always 0. The delayed write address of that port starts at 0 and gets 0, so synthesis
  replaces that register by the constant. Then a write address and a read address have one net in common, and Quartus finds
  "too many ports". A write enable tied to 0 does no harm, and neither does a bit that is always 1: its register starts at 0 and stays.
- **Fix.** `(* preserve_syn_only *)` on `pa0` and `pa1`. It costs nothing in the RAMs that inferred before. `keep` on the read
  addresses works too, but puts a LUT in front of each address bit of each RAM. `ramstyle = "M20K"` does not help.
- **Not solved by it**: both ports have the same bit at 0, or share address bits (one net on `addr0[i]` and `addr1[i]`).
  `keep` on one port's read address solves it, at one LUT for each bit; the memory may also just be too large.
- **Allowed: the mailbox `jtrastan_pc060`** in taitox (`u_hawk` and `u_sup|u_syt`). It holds 8 words of 4 bits: each CPU writes four and
  reads the other's four. The source pads it to 1024 words with seven zeros on both ports, for block RAM on the DE10-Nano. Here it
  takes 106 ALUTs and 80 registers (build of 2026-12-30), about what 8 words need. `jtframe_ram_check.tcl` names the two in full, and nothing else.
  `ver/ram/run.sh` compares the mailbox with the other targets' text. rastan and vlfied have it too, as `u_pc060`, and are not
  allowed: they are not built, and the check will stop them.
- **Check.** `syn/jtframe_ram_check.tcl` is in each project and stops the flow after synthesis on any such message but 276004 (too small a
  RAM). For builds made without it: `ver/test_ram_check.py <log or syn.rpt>...`. By eye: ALMs and registers of one RAM
  instance in the thousands in the synthesis report's "Resource Utilization by Entity".

The cases were tried with synthesis alone, in a small design with one instance of each, then in full builds without any 276012:

| core | ALMs before | ALMs after | setup slack after |
|---|---|---|---|
| twin16 | no fit | 25,449 | 0.162 ns |
| dd2 | 31,074 | 23,601 | 0.162 ns |
| ddrbl | 30,956 | 26,585 | 0.162 ns |
| outrun | 31,170 | 27,535 | 0.179 ns |
| shanon | 28,196 | 24,527 | 0.162 ns |

## Memory

gng keeps its ROMs in the SDRAM (the first 64 MB chip) and everything else in block RAM. It uses no DDR.

`ver/sdram/run.sh` runs `jtframe_board_sdram` against a chip model that refuses every breach of the data sheet
(IS42VM16320G-6, Rev. 0A, preliminary), first loading bytes and then with all four banks asking at random. The figures
are those that the SNES port took from the sheet: tCK 10 and tAC 8 ns at CL2, tRCD and tRP 18, tRAS 42, tRC 60, tRFC 80,
tRRD 12, tDPL 15, tDAL 30, setup 1.5, hold 1.0, tOH 1.8.

Two waits were too short for this chip and now follow the clock (`jtframe_sdram64_rfsh.v`, `jtframe_sdram64_init.v`):

- after a refresh: 7 clocks are 72.9 ns at 96 MHz, 4 clocks are 79.4 ns at 50.35 MHz and 74.9 ns at 53.4 MHz. The
  96 MHz cores get one clock more for each refresh, 10.4 ns. At 48 MHz the 4 clocks are 83.3 ns and stay.
- the 100 us at the start, which was a fixed count for 48 MHz.

| run | result |
|---|---|
| 48 MHz, three set-ups (32-bit reads; 16, 32 and 64-bit reads; auto-precharge), 1 ms each | no error, all data right |
| 96 MHz at 180 degrees, the same three and cps1's | no error, all data right |
| 49.15, 50.35 and 53.37 MHz, 32-bit reads | no error, all data right |
| pads: SDRAM clock out plus data in | see "Read window" |
| 56 MHz | refused: tRCD and tRP |
| seven planted faults, among them the other boards' refresh time at 96 MHz | all seen |

The chip also has an extended mode register, which this controller does not write. Its state after power-up is not specified.

Clocks where the controller's fixed waits are thin or too short on this chip (tRCD and tRP 18 ns, tCK 10 ns at CL2):

| cores | clock | wait | margin |
|---|---|---|---|
| rastan, vlfied | 53.4 MHz | 18.7 ns | 0.7 ns, less than the pads' skew |
| ktiger, wardnr | 56 MHz | 17.9 ns | **-0.1 ns** |
| cps3 (beta) | 103.1 MHz | CL2 at 9.7 ns | **outside the rating** |

These need a decision before they are built. A second wait state would change the memory's latency against the DE10.

### Read window

T is the controller's clock, p the SDRAM clock's phase, R the pads' round trip: SDRAM clock out plus data in. A word comes
at p + 8 + R at the latest and stays until T + p + 1.8 + R. Both figures are from page 22 of the sheet, -6 grade at CL2: tAC2
and tOHN, the hold time without a load (2.5 ns with 30 pF).

| set-up | taken at | clean for R, computed | clean for R, bench |
|---|---|---|---|
| 48 MHz, data taken on the SDRAM's clock (all cores without `JTFRAME_180SHIFT`) | p + T | up to 12.8 ns | 0.2 to 11 (all that were tried) |
| 96 MHz, p = 4.2 ns | 2T | 4.4 to 8.6 | 5 to 8.4 |
| 96 MHz, p = 5.208 ns (180 degrees, as exported) | 2T | 3.4 to 7.6 | 3.6 to 7.4 |
| the same with tOH 3.8 ns, as the SDC has it at 96 MHz | 2T | 1.4 to 7.6 | 1.6 to 7.4 |
| 96 MHz, p = 6.2 ns | 2T | 2.4 to 6.6 | 3 to 6 |
| 56 MHz, p = 4.464 ns (90 degrees, as exported since 2026-12-29), taken on the SDRAM's clock | p + T | up to 9.9 ns | 0.2 to 9.1 |
| 56 MHz, p = 8.929 ns (180 degrees, as before) | 2T | 7.1 to 18.8 | 7.4 to 11 |

(The 56 MHz rows use a chip that allows the 17.86 ns of tRCD and tRP.)

**R is 1.6 to 4.2 ns**, setup and hold of the register and the clocks' uncertainty included. It follows from this target's own fits
(`jtgng_DE25.sta.rpt`, `jtmikie_DE25.sta.rpt` of 2026-12-25): read setup slack +8.601 ns = 20.833 - 8.0 - R at the slow corner, hold
slack +3.432 ns = 1.8 + R at the fast one; mikie gives the same within 0.01 ns. At 96 MHz two different PLL outputs are involved,
which costs about 0.1 ns: 1.57 to 4.33 (computed, no fit yet). An earlier text had 3.9 to 9.1 ns, from another port's CPS1. Its notes name
only output registers in the I/O cells, and it is not this target's circuit.

**96 MHz (cps1, cps15, cps2): not held back any more.** The owner decided on 2026-12-29 to use the board measurements that exist.

- **When the word is taken.** `jtframe_sdram64` puts READ on the pins at clock 0 and takes the first word from the pins at clock 3: `cmd` and
  `st[READ]` change together, `DST` is READ + 2, and `dst` is registered with `dout`. MemTest (`rdat3`), PSX (`dq_reg`) and SNES (`rbuf`) do the
  same; all four were counted in the source. At CL2 the chip sends that word from its edge at T + p, so it has 2T - p until it is
  taken, and the next word comes T - p before that.
- **The runs**, all at CL2, with the registers in the I/O cells (seen in fit reports of MemTest and SNES's testers, 36 pins each):

| run on the board | T | p | 2T - p | T - p | result |
|---|---|---|---|---|---|
| MemTest 101.6 MHz, 131 and 263 passes over 128 MB; the released PSX has the same setting | 9.842 | 4.921 | **14.76** | 4.92 | clean |
| MemTest 85.9 MHz, 3 minutes each | 11.640 | 4.364 | 18.92 | **7.28** | clean |
| | | 5.819, 6.747, 7.275 | 17.5, 16.5, 16.0 | 5.8, 4.9, 4.4 | clean |
| | | 2.910 | 20.4 | 8.73 | wrong data |
| SNES's controller 85.9 MHz, 3, 20 and 3 minutes | 11.640 | 5.820, 6.747, 7.275 | 17.5, 16.5, 16.0 | 5.8, 4.9, 4.4 | clean |

  (`de25-bench/memtest-sweep-20261207` and `snesctl-sweep-20261218` on the build machine; `docs/de25-psx-sdram-port.md` of Buildroot_MiSTer.)
- **The range.** For read data, 2T - p must be 14.76 ns or more and T - p 7.28 or less: 3.1 to 6.1 ns at 96 MHz. Commands and write data were
  clean with p from 4.36 ns and T - p from 4.37 ns. Both together: **4.4 to 6.0 ns at 96 MHz**. The run that failed does not say which of the two failed.
- **The phase stays at 180 degrees, 5.208 ns.** It is upstream's, it is the middle of 4.4 to 6.0, and PSX and MemTest are released with 180
  degrees. The other candidate, 4.6 ns, is the middle for the read data alone; it takes 0.6 ns from the read hold, which is the tight side here, and
  leaves 0.2 ns to the earliest clean p.
- **What is tight.** With the sheet's figures and the pads above, at 180 degrees: read setup +3.3 ns, commands +2.6 / +1.3 ns, read hold **-1.8 ns**. (The earlier
  text expected the setup to fail.) Read hold needs T - p up to 3.4 ns and the hold time of commands and write data at least 3.95, so no phase meets the sheet.
- **The input delays in `syn/jtframe_de25.sdc`.** Setup keeps the sheet's 8.0 ns, which is stricter than the runs. Hold has
  tOH = 3.8 ns for the 96 MHz cores instead of 1.8:
  - The measured builds' pads: the timing reports of PSX, MemTest and NES from 2026-12-10 on have the delays of gng's fit, 4.657 ns to
    `SDRAM_DQ[0]` and 4.682 ns to `SDRAM_A[0]`, and -0.384 ns from `SDRAM_DQ[0]` into its register; `SDRAM_CLK` takes 6.776 to 6.820 ns.
    No such report was kept of the sweep's own builds (2026-12-07). NES of the next day has -0.264 ns, so their R may be 0.12 ns more.
  - So with R = 1.57 ns those pads need tOH = 5.208 - 1.57 = 3.64 ns to pass at 96 MHz. With 3.8 they pass by about 0.16 ns, and pads
    that are 0.2 ns quicker, 0.3 ns quicker than the sweep's, fail.
  - The clean run with T - p = 7.28 would allow 7.28 - 1.69 = 5.6 ns. The 1.8 ns between are kept for other boards and temperatures. They are not all
    margin: if the bench board's R was near the slow end (4.3), its chip showed only 2.9 ns. 3.8 holds if that R was below 3.5; the middle is 2.95.
- **Conditions**, to check in each fit report: CL2; all SDRAM pins that change in I/O-cell registers (data in, data out and output enable); the
  phase in the clock table; read setup and hold met with the delays above.
- **What it does not show.** One board, at room temperature, with other controllers and other traffic, for 3 minutes at the edges of the range. No fit of a 96 MHz
  core exists. The core's own first run on a board is the test. If it reads wrong data, try 5.5 ns next: T - p is then PSX's 4.92.
- **narc** has the same clock and gets the same delays, but it uses the burst controller, whose capture was not counted. It still waits.

**The others:**

- **56 MHz (ktiger, wardnr): the read window is met** since upstream gave these two a 90 degree clock and takes the data on it.
  tRCD and tRP stay 0.14 ns under the sheet's 18 ns; no phase changes that, so the two still wait for a decision.
- **48 to 53.4 MHz: the read window is met** at both ends: 8.6 and 3.4 ns to spare in the fit of gng at 48 MHz, 8.1 and 3.4 in that of mikie at 49.15 MHz.
  The other port takes the data on the controller's clock, about 5 ns earlier, and has no margin left at 50 MHz. Commands
  and write data have p - 1.5 ns before the SDRAM's edge. At 50.35 MHz p is 4.965 ns, where the other port has almost none
  left. If a fit misses there, move the phase later (`pll.tbl`): the read window here moves with it.

**The hold check.** With the data taken at 2T, `syn/jtframe_de25.sdc` has `-setup -end 2` and `-hold -end 0`, so that the next word
must not come before 2T. The MiSTer target has `-hold -end 1`, which compares with the edge before and is always met.
This is a deliberate difference. The bench reads every word wrong where the check with 0 fails.

## First Quartus builds (2026-12-25, text of 3cf8514b2; not run on a board)

| | ALMs | M20K | DSP | worst setup | 48 MHz clock, setup | SDRAM read, setup / hold, with the sheet's delays |
|---|---|---|---|---|---|---|
| gng | 21,226 (45 %) | 81 | 43 | +0.146 ns, `hdmi_tx_clk` | +5.495 ns | +8.601 / +3.432 ns |
| mikie | 19,880 (42 %) | 88 | 42 | +0.146 ns, `hdmi_tx_clk` | +6.659 ns | +8.104 / +3.422 ns |

All SDRAM data, address and command pins that change have their registers in the I/O cells.

## Size of gng, as estimated before the build

| | DE10-Nano, published | DE25-Nano, estimate | the chip has |
|---|---|---|---|
| logic | 35 % of 41,910 ALMs, about 14,700 with the framework | below 25,000 ALMs with about 10,000 for the shell | 46,800 |
| block RAM | 24 % of 553 M10K, about 133 with the framework | below 194 M20K: one for one, plus 61 for the shell | 358 |
| DSP | not published | not estimated | 188 |

The shell's figures are taken from the SNES port.

The shell has since been measured at 11,700 to 13,200 ALMs, and 14,500 with the second DDR port, on other cores. So gng is
nearer to 28,000 ALMs than to 25,000.

`ver/top/run.py --elab` counts the M20K blocks that a core's arrays need at most, without the shell's 61. The largest are
in the table of all cores that `ver/all.py` writes. A RAM with `DE25_CLK` 1 takes a second copy when both ports are read.

## Risks

- The SDRAM read hold of the 96 MHz cores: it rests on runs of other controllers on one board (see "Read window").
- The SDRAM's pins must sit in I/O-cell registers, as the phases assume. They do in gng and mikie: check each new core's fit report.
- RAM inference: `jtframe_dual_ram` returns old data on the other port when both use one address. The first builds (gng and mikie,
  2026-12-25) made registers of three arrays: gng's sprite buffer (1,775 ALMs), mikie's video RAM and line buffer. `jtframe_de25_tdp`
  now gives the old data by itself: a write lands a clock late and is forwarded meanwhile. SNES has this form as a quad-port block.
  `ver/ram` compares it with undefined data wherever the block RAM gives none. A constant address bit
  still broke it in five cores, see "RAM inference".
- The framework's lint does not see preprocessor directives in the middle of a line. `ver/lint.py` runs it a second
  time on a copy without them.
- `jtframe mra` names the RBF as for MiSTer. Names and a release for this board are not settled.
- No measurement of latency from controller to picture.

## Framework requests

1. `de25/tools/qfiles.py`: `preprocess` misses `` `ifdef `` and `` `endif `` that do not start a line.
2. A white border for light guns (Sinden), as on MiSTer. It affects flstory, rastan and s18, and the beta sys1.

Done in 206dc07, and this target's own copies are gone: `arcade_video`, `screen_rotate` and `sync_fix`. The framework's
`screen_rotate` puts pixels in a queue while DDR is busy. That carries it over a stall, not over a rate above the port's.

3. The queue of the turned picture and HQ2x at 6 MHz: see the next section. A `screen_rotate` that puts the two pixels of a doubled
   line into one 64-bit write would halve the writes, on either port. The framework has this on its own list.
4. `tb/de25/hps_subsys_bfm.sv` answers every F2SDRAM transaction with ID 0. With `MISTER_DE25_DDRAM_LL` the core's port has ID 1, so its
   writes are never answered and it stops after a few lines. `ver/top/run.py` corrects its own copy.

## The turned picture with HQ2x

HQ2x makes four pixels of each one, and the turned picture writes each alone. Over a line of 384 pixels in 64 us that is 24 million
a second, one each 41.7 ns. The plain DDR port takes one each 72 ns. The other doubled pictures need half as many, which it does take.

arblst, cal50, cps1, cps15, cps2, pang and rumble therefore set `MISTER_DE25_DDRAM_LL=1` in a `[de25]` section (cps1's `common.def` for the
three CPS cores). No other target reads that section, and the exports of the other cores do not change.

`ver/top/run.py --fx 1 --ms 6`, turned; pixels lost of all, 2026-12-29:

| core | plain port | fast port | pixels that waited, of 512 |
|---|---|---|---|
| cps1 | 33,831 of 85,173 | 0 of 85,700 | 2 |
| cps15 | 33,717 of 85,003 | 0 of 85,514 | 2 |
| cps2 | 33,880 of 85,259 | 0 of 85,770 | 2 |
| arblst | 27,486 of 69,673 | 0 of 70,137 | 108 |
| cal50 | 37,542 of 94,352 | 0 of 94,810 | 108 |
| pang | 37,500 of 94,366 | 0 of 94,791 | 108 |
| rumble | 29,721 of 86,520 | 0 of 86,970 | 99 |

- taitox, new since the merge, has the macro too: 0 of 94,714 pixels lost with `--fx 1`.
- cps1 and pang lose nothing on either port with `--scan2x`, and nothing on the fast one with the effects off. The ROM load through DDR is
  right in the three CPS cores. Each pixel sent was also compared with the HPS memory: none wrong.
- **The margin is thin at 48 MHz.** `ddr_ll` has at most about 12 lines unanswered, so its rate follows the time that the HPS takes to answer a write, and
  the client's clock. `ddr_ll` alone, writing to a new line each time (ns a write):

  | answer after | 125 MHz client | 96 MHz (cps1, cps15, cps2) | 48 MHz (the others) |
  |---|---|---|---|
  | 250 ns, the bench's | 30.0 | 31.2 | 36.0 |
  | 310 ns | 35.0 | 36.1 | 41.6 |
  | 340 ns | 37.4 | 38.6 | 43.4 |
  | 400 ns | 42.5 | 43.4 | 48.7 |

  The board gave 29 ns at 125 MHz (MemTest), so the bench's 250 ns fits it. In the whole core pang is clean at 280 and 310 ns and loses 319
  of 46,403 pixels at 340; cps1 loses 105 of 37,268 at 400. The runs have no scaler, which shares the HPS port. **Look for specks in the 48 MHz cores first.**
- **The 6 MHz vertical cores lose pixels with HQ2x too**: 1942 lost 4,741 of 47,402 on the plain port. They need 16 million writes a second. They do not
  have the macro; it would cost about 450 ALMs, or 1,200 with the ROM load through DDR.
- **Loops.** `ddr_ll`'s BUSY follows WE and RD in the same clock, so a client must not make these from BUSY without a register. `screen_rotate`, the ROM load
  and `jtframe_mr_ddrmux` do not: Verilator on `de25_top` of cps1 and pang gives no `UNOPTFLAT` in the DDR path, and does with such a gate planted in the mux.
- **The build** stops after the fit where nothing reads through the port (arblst, cal50, pang, rumble): synthesis removes the read queues and
  `de25_lw.sdc` reports both. `export.py` writes `de25/sdc_messages.allow` for that case alone, as Suna8bit and Daikaiju have it.
- cps2 can show one "unknown write data" of the SDRAM: the bench's reset for the NVRAM test falls into a write of the game. It depends on the moment
  only (`--ddr-read 380` moves it).

Builds of 2026-12-29 (setup is `hdmi_tx_clk`'s in all; hold 0.000 ns or more; port-check without findings; no 276012):

| core | ALMs before | ALMs | M20K | setup |
|---|---|---|---|---|
| cps1 | 24,188 | 25,378 | 192 | 0.027 ns |
| cps15 | 23,168 | 24,405 | 202 | 0.163 ns |
| cps2 | 23,816 | 25,016 | 212 | 0.163 ns |
| arblst | 20,403 | 20,873 | 134 | 0.146 ns |
| cal50 | 20,513 | 20,949 | 147 | 0.146 ns |
| pang | 18,384 | 18,851 | 86 | **-0.003 ns** |
| rumble | 22,052 | 22,450 | 96 | 0.146 ns |

**pang misses by 0.003 ns, and another seed does not help.** With `DE25_SEED=2` in its `[de25]` section (`export.py` makes the fitter's `SEED` of it)
the same path, `HDMI_TX_D[14]`, has the same -0.003 ns. Its register and pad are the shell's; without the fast port the slack was 0.018 ns. Open.
Proposal for the framework, not done and not built: `PIX_TX_PS` 5724 instead of 5555 (17 periods of the 2970 MHz VCO instead of 16.5, inside lint-a5.sh's
5400 to 6000). It moves 0.17 ns from hold to setup in every core: by arithmetic pang gets +0.166 and 0.476 ns, and the 75 fits in hand keep at least
0.26 ns of hold. `de25_map.vh`'s `DE25_PIX_TX_PS` has to follow, and the picture needs a look on the board.

## Upstream bugs found

- jt12, `hdl/jt12_top.v`: `op_result_hd` is connected at line 258 and declared at line 512. The 17 other files with
  such uses are in the `moved` line of each `EXPORT`.
- kchamp, `jtkchamp_main.v`: reset leaves the NMI enabled (`nmi_on <= 1`). If reset ends in vertical blank, `jtframe_ff` takes the level for an
  edge, and the NMI comes before the game has set its stack: Karate Champ shows ERROR, the VS version hangs. It strikes 9 of 64 resets spread
  over a frame in simulation, and 1 of 20 loads on the board. It is older than the merge of 2026-12-29. Changed for this target alone: 0 at reset.
- vigil, `jtvigil_game.v` drives `ioctl_din`, which is no port in a release build. It has no effect.
- `jtframe_mister.sv` gives the board module the host's write strobe, which stays low in a DDR load. So only the first
  load after configuration holds the game in reset. This target does the same. The host loads a core again for each game.
- s18 has the output `dip_flip` without a driver (`jts18_game.v`). It reads as 0 on the DE10-Nano. Under `MISTER_DE25` it
  is 0 in the text, so that no tool has to choose. It feeds the direction of the turned picture.
- jt9346: its RAM names two clocks that are one net in every core.
- s16 stopped on `Warning (16788): Net "zoom[14]" does not have a driver at jts16_obj_scan.v`. `zoom` has only an initial value for
  `MODEL` 0 (S16A) and its one write is in a state that S16A does not reach. It reads as 0 on both boards: the first build's report
  has `dr_hzoom` and `zoom_sel` "Stuck at GND". Under `MISTER_DE25` it now has 0 as its driver, so no entry in
  `fwdref16788.allow` is needed. The message names one bit of the net only. s16b and shanon use `MODEL` 1 and do not change.

## Other cores

99 cores have a MiSTer configuration. 86 of them export. Each of those projects passes `port-check.py --pre` and the
strict lint, and elaborates with no net used before its declaration (`ver/all.py`). That says nothing about whether they
fit, meet timing or work. The other 13 are refused: the seven betas (argus, bombjack, cps3, meikyu, nemsis, pole, sys1),
xmen, prmr and rungun (private repository), and moo, ngp and ngpc (`JTFRAME_SKIP`).

`ver/top/run.py` ran on all of them after the merge. 82 pass, each for a few milliseconds of play (outrun needs `--ms 21`; cps2 ran with `--ddr-read 380`,
because at the default the bench's own reset cuts one SDRAM write short).
The others:

- ktiger and wardnr fail as they must: the strict SDRAM chip refuses their tRCD and tRP at 56 MHz.
- narc fails: see below.
- roller sets its lines by program, and a random ROM has none: its counter then runs 512 lines of 85 us. In 46 ms one frame ended
  and 502 of 538 lines were visible, which the bench does not accept as a picture. All its other checks pass.

A random ROM shows little about some cores. With random vectors their 68000 halts, and cores with RAM in the SDRAM erase it for up
to 160 ms before they read anything. So blkout, cps15, cps2, gals, grad3, rastan and vlfied ran with zeros at the start of the ROM
and with 4096 words of each RAM erased (`--zero --short-erase`). The full erase ran only in part.

Work that is known for them:

- gals keeps its frame buffer in block RAM. Its arrays need up to 298 M20K, and with the shell's 61 that is one more than
  the chip has. It probably needs the frame buffer in DDR, or RAMs without unused bits, before it fits.
- **DDR while the game runs:** the bench answers like the board: about 457 ns to the first word of a random read, 72 ns for each
  single write.
  - The turned picture (44 vertical cores): no pixel is lost at the game's own resolution. See "The turned picture with HQ2x" for the rest.
  - outrun's line frame buffer: a test pattern came back without a wrong pixel or a missed line. Only the first 22 lines or so of one frame
    were compared (7,195 pixels). A line's read ends 12 us after the line starts with the first word
    at 501 ns, and 18 us at 1850 ns; a line lasts 64 us. At 12 us per read every pixel is wrong, so the check can fail. The data were
    those of the bench, not of the game.
  - narc keeps game data in DDR. That was not checked against the game's needs.
- 18 cores lose constraints of a module or of their own (see "Constraints" above): 1943, biocom, btiger, karnov, ktiger,
  narc, ninja, outrun, rastan, s16, s16b, s18, sf, shanon, tora, trojan, vlfied and wardnr.
- narc uses the burst SDRAM controller, whose waits have not been checked against this chip. The strict chip model does not know
  all of its commands, so narc's simulation fails.
- Hand-made constraint files go to `syn/` under the name that `de25/sdc_disposition` would give them.

## cps1, cps15 and cps2

- **Clocks.** SDRAM and its controller at 96 MHz and 180 degrees, the core at 48 MHz. "Read window" has the reasons and what to check in the fit.
- **Size.** On the DE10-Nano 44, 42 and 43 % of the ALMs. outrun, with 46 % there, has 27,535 of 46,800 here. The arrays need at most 138, 146
  and 161 M20K, with the shell's 61 up to 222 of 358.
- **RAMs with two write ports** (line buffers, cps2's object table, the ROM cache) have one clock net on both ports, form 0.
- **DDR** holds the ROM during the load and the turned picture. No game data are in it. cps1's turned
  picture has the fast DDR port, see "The turned picture with HQ2x".
- **QSound** (cps15, cps2) is the DSP16 itself, `jtdsp16`. Its 8 kB program is loaded with the ROM.
- **Files the user supplies.** cps1: the game's set. cps15 and cps2: also `qsound.zip` with `dl-1425.bin`. cps2: the set must hold the game's
  `.key` file; the MRA puts it in the ROM's header. The Kabuki keys of cps15 are in the MRA.
- **Saves.** The EEPROM, 128 bytes, goes through the NVRAM path, and the bench reads it back. The "High Scores" versions of cps2 use a larger
  EEPROM and a program part (`scorecode`) in the MRA. No check here runs them.

## Board test plan for gng

1. Memory test with the SDRAM clock at 48 MHz; find the clean range of phases and check that 5555 ps is well inside.
2. Load each gng set; compare the picture, the colours and the attract mode with a DE10-Nano.
3. Sound: both YM2203 with music and effects, level and channel balance.
4. Controls, coin, service, pause with the credits, all DIP switches from the menu, flip.
5. Menu options: aspect ratio, scaling, scan lines, HQ2x, vertical crop. Two hours of play without a glitch.
6. Load another core and come back; load gng twice in a row; reset from the menu.

For the other cores, add: every ROM set of a DDR-load core twice in a row (a wrong size at the start shows as a missing
last bank), the turned picture with HQ2x, the scan line effects and `forced_scandoubler` off and on, NVRAM and high
scores kept over a restart, and for ajax, cop, roadf and track the parts of the game that the
second CPU runs, for some hours.

## Checks

What the simulation of the top covers since 2026-12-24: menu text; ROM load over the link and at the mailbox's fastest pace; ROM load
through DDR; mod byte and DIP switches; NVRAM sent and read back (17 cores, `ver/nvram.txt`, 2048 bytes at most); turned picture; line
frame buffer; every SDRAM command.

What no check covers: the menu's "save NVRAM" request and the host's side of it; controllers, mouse, light gun and spinner;
sound; cheats; pause and credits; scaler and HDMI; a second core load; any real game code; the picture's content, except
outrun's line buffer.

For gng, with Icarus 14 and GHDL 7 (development versions) and Go 1.27.

| check | result |
|---|---|
| generators for `de25` | no error; 239 source files; `jtgng_game_sdram.v` and `mem_ports.inc` byte-identical to `mister`'s |
| files, include files, memory files | all in the exported folder; the simulation opens no missing one |
| `port-check.py --pre` | 0 findings |
| `ver/lint.py` (`lint-a5.sh --strict`, twice) | pass, pass |
| `tb/de25/static.sh` (gng and cps1) | 12,632 checks, 0 failures |
| elaboration of `de25_top` with `emu` and `hps_io` | pass; no implicit net, no name of the core used before its declaration |
| simulation of that top | pass: menu text (399 bytes), a ROM load of 1,200 bytes at the fastest pace, one frame end, SDRAM reads for the CPU, characters and scroll, no refused SDRAM command |
| an old or foreign `jtframe` program | refused by `export.py` |
| `ver/sdram/run.sh` | pass, see "Memory" |
| `ver/ram/run.sh` | pass, see "RAMs with two clocks" |
| other targets, generators | 12,294 output files of 98 cores and 6 targets, before and after: no difference (time stamps and the betas' random dummy key aside) |
| other targets, HDL | the 23 changed files of JTFRAME, the modules and the cores preprocess to the same text without `MISTER_DE25`, for 4 sets of macros |
| `go test ./...` | pass |
| Quartus: synthesis, fit, timing, block RAM and DSP reports | **not run** |
| on the board | **not run** |

The tops ran with `--no-scaler`; an earlier version of the bench also passed gng with the framework's scaler. The bench host sets no
video mode, so no HDMI frame was made. The framework's own `tb/static.sh` checks the DE10-Nano shell and was not run here.

The bench host sets `DDR_CTRL.RUN` as a real one must: without it the framework answers every DDR read with zeros, and a
DDR load fills the SDRAM with zeros without any error. The bench compares each byte with the host's.

What Icarus cannot read is simulated as a netlist: the VHDL through GHDL, and fx68k, narc's GSP and Namco's CUS30 through
Yosys. t8243 (s16, s16b) gets a rising-edge test in the copy for GHDL. None of this touches the exported project.

The simulated top uses models for Altera's IP, GHDL netlists for the VHDL processors, and registers that start at 0 as in
the FPGA. The ROM in it is random data, so it shows that the parts work together and not that the game plays.
