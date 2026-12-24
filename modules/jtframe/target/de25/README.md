# DE25-Nano

A JTFRAME target for Terasic's DE25-Nano (Intel Agilex 5), on the MiSTer framework for that board.

Status: gng is ported. It has not been built with Quartus and has not run on a board. No other core has been checked
beyond the export.

## Use

    source setprj.sh
    jtcore gng -t de25

This does not run Quartus. It writes a complete project to `cores/gng/de25/jtgng_DE25`, which needs nothing else from
this repository:

| in the project | what it is |
|---|---|
| `sys/`, `de25/`, `tb/`, `docs/` | the framework, copied from `fw/` (its commit is in `fw/COMMIT`) |
| `rtl/` | the core, JTFRAME and the generated files |
| `*.hex`, `*.bin` in the root | what `$readmemh` reads |
| `jtgng_DE25.qsf` | the framework's template and JTFRAME's macros |
| `EXPORT` | the commits it comes from, and a checksum |

Build it with Quartus Prime Pro 26.3:

    cd cores/gng/de25/jtgng_DE25
    de25/tools/fetch-baseline.sh
    de25/tools/build.sh

`export.py --help` shows the options. Projects are release builds; `--debug` keeps JTFRAME's debug features.

## Cores that it refuses

- Beta cores (`.beta.yaml`). The other targets lock these with a key; this target has no lock, so it does not build them.
- Cores that need a private repository: xmen, prmr, rungun and moo (jt539).
- Cores that set `JTFRAME_SKIP` for MiSTer.

The target reads the `[mister]` sections of the configuration files, so a core needs no change for it. A `[de25]`
section is read too.

## Checks

None of these needs Quartus. All paths are below this folder; `$P` is the exported project.

| check | command |
|---|---|
| project files, macros, pins | `cd $P; python3 -I de25/tools/port-check.py --pre jtgng_DE25` |
| language that Quartus Prime Pro refuses | `ver/lint.py $P <scratch>` (after `fetch-baseline.sh`) |
| the framework's top level | `cd $P; sh tb/de25/static.sh` |
| real top level: elaboration, menu text, ROM load, SDRAM, video | `ver/top/run.py $P` |
| SDRAM controller against a strict chip | `ver/sdram/run.sh` |

Decisions, clocks, sizes and open points are in [NOTES.md](NOTES.md).
