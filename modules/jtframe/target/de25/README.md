# DE25-Nano

A JTFRAME target for Terasic's DE25-Nano (Intel Agilex 5), on the MiSTer framework for that board.

**An unofficial port.** It is not made or supported by Jotego. Please report problems with a DE25-Nano build at
https://github.com/mcfbytes/jtcores/issues, not to him. The cores and JTFRAME are his and his contributors' work.

Status, 2026-12-29: 86 of the 99 cores with a MiSTer configuration export, and each project passes the static checks and
elaborates. 77 were built with Quartus before the merge of upstream's master of that day, which changes files in every core;
none is built again yet. 76 of the 77 were loaded on one DE25-Nano and showed a good picture; the other one had
no matching ROM set. **Only pictures were checked:** sound, controls, saves and long play were not. One build, pang, misses the
timing of an HDMI output by 0.003 ns. Six cores wait for a measurement or a decision, see NOTES.md.

The branch holds upstream's master up to commit 8eb371398. The changes are under the licence of the file they are in; new files are
GPL-3.0, as JTFRAME, unless they say otherwise. `fw/` is the framework of https://github.com/mcfbytes/Template_MiSTer, with its own licences.

## Use

    source setprj.sh
    jtcore gng -t de25

This does not run Quartus. It writes a complete project to `cores/gng/de25/jtgng_DE25`, which needs nothing else from
this repository:

| in the project | what it is |
|---|---|
| `sys/`, `de25/`, `tb/`, `docs/` | the framework, copied from `fw/` (its commit is in `fw/COMMIT`) |
| `rtl/` | the core, JTFRAME and the generated files. `EXPORT` lists the two kinds of changes made to them |
| `*.hex`, `*.bin` in the root | what `$readmemh` reads |
| `jtgng_DE25.qsf` | the framework's template and JTFRAME's macros |
| `licences/` | the licence text of each module in `rtl/`; `FILES` says which file has which |
| `EXPORT` | the commits it comes from, the generator's hash, the RAMs that both ports write, and a checksum |

Build it with Quartus Prime Pro 26.3:

    cd cores/gng/de25/jtgng_DE25
    de25/tools/fetch-baseline.sh
    de25/tools/build.sh

`export.py --help` shows the options. Projects are release builds; `--debug` keeps JTFRAME's debug features.

`export.py` stops if the `jtframe` program was built from other sources than this branch's. Build it again then.

## Cores that it refuses

- Beta cores (`.beta.yaml`). The other targets lock these with a key; this target has no lock, so it does not build them.
- Cores that need a private repository: xmen, prmr and rungun (jt539).
- Cores that set `JTFRAME_SKIP` for MiSTer: moo, ngp and ngpc.

The target reads the `[mister]` sections of the configuration files, so a core needs no change for it. A `[de25]`
section is read too.

## Checks

None of these needs Quartus. All paths are below this folder; `$P` is the exported project.

| check | command |
|---|---|
| project files, macros, pins | `cd $P; python3 -I de25/tools/port-check.py --pre jtgng_DE25` |
| language that Quartus Prime Pro refuses | `ver/lint.py $P <scratch>` (after `fetch-baseline.sh`) |
| the framework's top level | `cd $P; sh tb/de25/static.sh` |
| real top level: elaboration, menu text, ROM load, DIP switches, NVRAM, SDRAM, DDR, video | `ver/top/run.py $P --no-scaler` |
| SDRAM controller against a strict chip | `ver/sdram/run.sh` |
| RAMs with two clocks against the other targets' text | `ver/ram/run.sh` |
| a two-port RAM that became registers: the check that each build runs after synthesis | `ver/test_ram_check.py [log...]` |
| `export.py`'s changes to the exported text | `ver/test_export.py` |
| export, `port-check`, lint and elaboration of every core, as a table | `ver/all.py <scratch> --baseline <dir>` |

Decisions, clocks, sizes and open points are in [NOTES.md](NOTES.md).
