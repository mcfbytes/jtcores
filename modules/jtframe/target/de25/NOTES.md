# The DE25-Nano target: decisions, numbers and open points

Status: gng is ported and passes every check that needs no Quartus (table at the end). **Not built, not run on a
board.** Every size below is an estimate and every timing margin comes from data sheets and simulation.

## Decisions

- **One target, no per-core change.** `de25` counts as `mister` wherever JTFRAME asks for the target's name
  (`src/jtframe/macros/de25.go`): the `[mister]` sections, the clock-enable tables and the PLL choice are the same, so
  the generated game module of a core is the same file for both boards.
- **The framework is used as it is.** `fw/` holds its `sys/`, `de25/`, `tb/` and `docs/` at commit 152b982 without a
  change. What it lacks is worked around in this target's own files and listed under "Framework requests".
- **The project is exported, not built in place.** The framework's tools expect one folder with a fixed layout.
- **Beta and private cores are refused.** The beta lock opens with a key made for `mister` and `pocket`; a build here
  would have no lock at all. xmen, prmr, rungun and moo need the private jt539; no other implementation is put in its place.
- **Clocks.** One integer PLL from CLK_50M makes all core clocks. The trimmed 50 MHz input feeds the HDMI pixel clock
  only. `JTFRAME_PLL_TUNE`, which changes the core's clock at run time, is refused; no core sets it.
- **SDRAM pins.** The controller's registers no longer hold Z: a data register and an output-enable register do the
  same, one for one, since Quartus Prime Pro accepts no other form (`jtframe_sdram64.v`, `jtframe_burst_io.v`).
- **Two-clock RAM.** Agilex 5 has no RAM with two write ports on two clocks. `jtframe_dual_ram` takes both from `clk0`
  when the core is in `ram1clk`, and only then. A core enters that list after `ver/top/run.py` has shown on the real top
  that both clocks of every instance are one net. Other cores keep the text of all other targets and fail the lint.
- **ROM load.** The framework can deliver a byte every 7 clocks, faster than the SDRAM controller takes one.
  `jtframe_de25_pace.v` holds the host until each ROM byte is written.
- **ROM load through DDR.** This framework's `hps_io` adds one to the address at the end of a download with no data
  and JTFRAME's own does not, so `jtframe_mister_dwnld.v` takes one off. Not simulated: gng does not use it.
- **Constraints of a core or module** (`syn/timing.sdc`) name `module:instance`, and Quartus Prime Pro has the instance
  name alone, so a rule could reach other registers. They are left out and `de25/sdc_disposition` says so. Those rules
  only relax paths: without them a build is harder to close, not wrong. gng has none.
- **Left out, as the board has no such connector:** user port and DB15 joysticks, UART, analog video, CRT offset,
  scale and 480i, and their menu entries. The Sinden border is missing too (see "Framework requests").
- jt12's `op_result_hd` is used before its declaration, which makes a 1-bit net. `export.py` moves the line up in the
  exported copy (`FIXES`), since jt12 is a submodule.

## Macros of the project

| macro | why |
|---|---|
| `MISTER_DE25`, `MISTER_DE25_VIDEO`, `MISTER_DE25_SI5332` | the board; HDMI through the framework; pixel clock trimmed to the core |
| `MISTER_LW`, `MISTER_LW_PAD`, `MISTER_LW_EVT` | the framework's link with controllers and status, as in its template |
| `MISTER_OCRAM`, `MISTER_OCRAM_OSD`, `MISTER_OCRAM_FIO` | mailbox: OSD and file load |
| `MISTER_OCRAM_FIO_GAP=7` | the slowest pace on offer; the SDRAM needs more, see "ROM load" |
| `MISTER`, `JTFRAME_...` | from `jtframe cfgstr --target=de25`, the values of the MiSTer target |
| `JTFRAME_DE25_RAM1CLK` | see "Two-clock RAM" |

`MISTER_FB` is set by no gng build. Vertical cores and cores with a line frame buffer need it, and are not checked yet.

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
| pll7000 | 56 | 56 / 1 / 50 | 2232 / 4464 |
| pll7159 | 57.272727 | 252 / 5 / 44 | 1984 / 4960 |

With `JTFRAME_180SHIFT` the phase is half a period of the SDRAM clock, as the DE10's `altddio_out` makes it. gng uses
pll6000: 48, 24, 96 and the SDRAM's 48 MHz at 5555 ps. The clock enables come from the same generated file as for
`mister`: `jtgng_game_sdram.v` is byte-identical.

The phases are the DE10-Nano's, where they fit a 3.3 V module. On this board they are only a starting point.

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
| 96 MHz at 180 degrees, the same three | no error, all data right |
| 50.35 and 53.37 MHz, 32-bit reads | no error, all data right |
| pads: SDRAM clock out plus data in | 48 MHz: clean from 0.2 to 11 ns; 96 MHz: clean at 4, 5, 6 and 7 ns, not at 3 or 8 |
| 56 MHz | refused: tRCD and tRP |
| seven planted faults, among them the other boards' refresh time at 96 MHz | all seen |

The clean ranges are for the data sheet's limits. The delays of this board's pads are not known. In the framework's
porting notes a controller at 85.9 MHz that samples as late as this one was clean from 135 to 225 degrees.

The chip also has an extended mode register, which this controller does not write. Its state after power-up is not specified.

Clocks where the controller's fixed waits are thin or too short on this chip (tRCD and tRP 18 ns, tCK 10 ns at CL2):

| cores | clock | wait | margin |
|---|---|---|---|
| rastan, vlfied | 53.4 MHz | 18.7 ns | 0.7 ns, less than the pads' skew |
| ktiger, wardnr | 56 MHz | 17.9 ns | **-0.1 ns** |
| cps3 (beta) | 103.1 MHz | CL2 at 9.7 ns | **outside the rating** |

These need a decision before they are built. A second wait state would change the memory's latency against the DE10.

## Size of gng, estimated

| | DE10-Nano, published | DE25-Nano, estimate | the chip has |
|---|---|---|---|
| logic | 35 % of 41,910 ALMs, about 14,700 with the framework | below 25,000 ALMs with about 10,000 for the shell | 46,800 |
| block RAM | 24 % of 553 M10K, about 133 with the framework | below 194 M20K: one for one, plus 61 for the shell | 358 |
| DSP | not published | not estimated | 188 |

The shell's figures are taken from the SNES port. Nothing of this has been measured for a JTFRAME core.

## Risks

- The SDRAM clock phase and the pad delays, until a memory test has run on the board.
- `syn/jtframe_de25.sdc` has never been read by Quartus. It reports a critical warning if its clock is missing.
- RAM inference: `jtframe_dual_ram` returns old data on the other port when both use one address. Quartus Prime Pro may
  add logic for that or refuse; look at the RAM report of the first build.
- The framework's lint does not see preprocessor directives in the middle of a line. `ver/lint.py` runs it a second
  time on a copy without them.
- `jtframe mra` names the RBF as for MiSTer. Names and a release for this board are not settled.
- No measurement of latency from controller to picture.

## Framework requests

1. `sys/arcade_video.v`: `hcnt` and `vcnt` are given a value inside `always` blocks, which the framework's own lint
   refuses, `sl` is used before its declaration, and `video_mixer`'s input `HDMI_FREEZE` is left open. This target has
   a copy with other names (`hdl/jtframe_de25_video.v`).
2. `sync_fix`, which `arcade_video` needs, is only in `sys/sys_top.v`, which a DE25 project does not contain.
3. `de25/tools/qfiles.py`: `preprocess` misses `` `ifdef `` and `` `endif `` that do not start a line.
4. A white border for light guns (Sinden), as on MiSTer. It affects flstory, rastan and s18, and the beta sys1.

## Upstream bugs found

- jt12, `hdl/jt12_top.v`: `op_result_hd` is connected at line 258 and declared at line 512. In the YM2610 part the port
  gets a 1-bit net. That part is not built for the chips gng uses.

## Other cores

98 cores have a MiSTer configuration. 83 of them export, and each of those projects passes `port-check.py --pre`. That
says nothing about whether they build or work. The other 15 are refused: the eight betas (bombjack, cps3,
harier, meikyu, nemsis, pole, sys1, taitox), xmen, prmr and rungun (private repository), and moo, ngp, ngpc and slap
(`JTFRAME_SKIP`). Of the 83, only gng passes the strict lint: the others are not in `ram1clk` yet.

Work that is known for them:

- ajax, cop, roadf and track write one RAM from two clocks and need a change of their HDL. The port by
  asturur (github.com/asturur/test_b_2, GPL-3.0) solves this by sampling one clock's side on the other. Nothing of that
  repository is used so far.
- Vertical cores, cores with a frame buffer and narc use DDR, whose random reads are slower on this board (about 457 ns
  against 172 ns). They must be simulated with that latency first.
- 18 cores lose constraints of a module or of their own (see "Constraints" above): 1943, biocom, btiger, karnov, ktiger,
  narc, ninja, outrun, rastan, s16, s16b, s18, sf, shanon, tora, trojan, vlfied and wardnr.
- narc uses the burst SDRAM controller, whose waits have not been checked against this chip.
- Hand-made constraint files go to `syn/` under the name that `de25/sdc_disposition` would give them.

## Board test plan for gng

1. Memory test with the SDRAM clock at 48 MHz; find the clean range of phases and check that 5555 ps is well inside.
2. Load each gng set; compare the picture, the colours and the attract mode with a DE10-Nano.
3. Sound: both YM2203 with music and effects, level and channel balance.
4. Controls, coin, service, pause with the credits, all DIP switches from the menu, flip.
5. Menu options: aspect ratio, scaling, scan lines, HQ2x, vertical crop. Two hours of play without a glitch.
6. Load another core and come back; load gng twice in a row; reset from the menu.

## Checks

For gng, with Icarus 14 and GHDL 7 (development versions) and Go 1.27.

| check | result |
|---|---|
| generators for `de25` | no error; 239 source files; `jtgng_game_sdram.v` and `mem_ports.inc` byte-identical to `mister`'s |
| files, include files, memory files | all in the exported folder; the simulation opens no missing one |
| `port-check.py --pre` | 0 findings |
| `ver/lint.py` (`lint-a5.sh --strict`, twice) | pass, pass |
| `tb/de25/static.sh` | 12,632 checks, 0 failures |
| elaboration of `de25_top` with `emu` and `hps_io` | pass; no implicit net, no name of the core used before its declaration |
| simulation of that top | pass: menu text (399 bytes), a ROM load of 1,200 bytes at the fastest pace, one frame end, SDRAM reads for the CPU, characters and scroll, no refused SDRAM command |
| `ver/sdram/run.sh` | pass, see "Memory" |
| other targets, generators | 22,407 output files of 98 cores and 6 targets, before and after: no difference (time stamps in logs aside) |
| other targets, HDL | the 6 changed shared files preprocess to the same text without `MISTER_DE25`, for 4 sets of macros |
| `go test ./...` | pass |
| Quartus: synthesis, fit, timing, block RAM and DSP reports | **not run** |
| on the board | **not run** |

The top passed with the framework's scaler and clock rates, and with `--no-scaler`. The bench host sets no video mode,
so no HDMI frame was made. The framework's own `tb/static.sh` checks the DE10-Nano shell and was not run here.

The simulated top uses models for Altera's IP, GHDL netlists for the VHDL processors, and registers that start at 0 as in
the FPGA. The ROM in it is random data, so it shows that the parts work together and not that the game plays.
