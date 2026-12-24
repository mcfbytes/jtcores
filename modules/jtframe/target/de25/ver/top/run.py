#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Elaborates an exported project's real top (de25_top, emu, hps_io) with Icarus, and runs top_core_tb.sv on it.

usage: run.py <project> [--out DIR] [--elab] [--no-scaler] [--ms N] [--bytes N] [--ascal FILE]
Every net must be declared before its use, and the clocks of each RAM with two ports must be what its DE25_CLK says.
--elab stops after these two checks. The VHDL files run as GHDL's netlists and the framework's IP as the
framework's models. Needs iverilog, vvp, ghdl and yosys with slang."""
import argparse
import os
import random
import re
import subprocess
import sys

FX68K = ('fx68k.sv', 'fx68kAlu.sv', 'uaddrPla.sv')
HERE = os.path.dirname(os.path.abspath(__file__))


def sh(args, cwd, out=None):
    r = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if r.returncode:
        sys.exit('run.py: %s ... failed:\n%s%s' % (' '.join(args[:3]), r.stdout[-3000:] if out is None else '', r.stderr[-4000:]))
    if out:
        with open(out, 'w') as fh:
            fh.write(r.stdout)
    return r.stdout + r.stderr


def init0(s):
    """GHDL leaves registers unknown; the device starts them at 0"""
    s = re.sub(r'^(\s*reg\s+(?:\[[^\]]+\]\s*)?\w+)\s*;', r'\1 = 0;', s, flags=re.M)
    s = re.sub(r"(\d+)'b[Xx]\b", r"\1'b0", s)
    s = re.sub(r'\breg\[', 'reg_m[', s)    # a VHDL signal named reg
    return re.sub(r'^(\s*reg\s+\[[^\]]+\]\s+(\w+)\[(\d+):0\]\s*;\s*// memory)$(?!\s*initial)',
                  r'\1\n  integer z_\2; initial for (z_\2=0; z_\2<=\3; z_\2=z_\2+1) \2[z_\2] = 0;', s, flags=re.M)


def rom_file(prj, core, macros, n):
    """a ROM file with some random bytes at the start of each region: (is header, address, value) of each byte"""
    def num(k):
        v = macros.get(k)
        return None if v is None else int(re.sub(r"^\d*'h", '0x', v).replace('_', ''), 0)
    rng = random.Random(1)
    size = num('JTFRAME_HEADER') or 0
    head = bytearray(size)
    gen = open(os.path.join(prj, 'rtl', 'jt%s_game_sdram.v' % core)).read()
    par = {k: int(v) for k, v in re.findall(r'\.(BALUT\w*|LUTSH)\s*\(\s*(\d+)\s*\)', gen)}
    if par.get('BALUT'):        # the header holds the start of each region
        unit = 1 << par['LUTSH']
        starts = [0] + [(k + 1) * max(unit, 1024) for k in range(par['BALUT_LEN'])]
        for k, v in enumerate(starts[1:]):
            w = (v // unit).to_bytes(2, 'little' if par.get('BALUT_REVERSE', 1) else 'big')
            head[2 * k:2 * k + 2] = w
        prom = [k for k in range(par['BALUT_LEN']) if k >= 4]
        starts = starts[:-len(prom)] if prom else starts
    else:
        starts = [0] + [x for x in (num('JTFRAME_BA%d_START' % k) for k in (1, 2, 3)) if x]
        end = num('JTFRAME_PROM_START')
        starts = [x for x in starts if end is None or x < end]
    part = max(256, (n - size) // len(starts))
    rom = [(1, k, head[k]) for k in range(size)]
    rom += [(0, size + s + k, rng.randrange(256)) for s in sorted(set(starts)) for k in range(part)]
    return rom, size


def main():
    p = argparse.ArgumentParser()
    p.add_argument('project')
    p.add_argument('--out', default=None)
    p.add_argument('--elab', action='store_true')
    p.add_argument('--no-scaler', action='store_true', help='an empty ascal and slow HDMI clocks, for longer runs')
    p.add_argument('--ms', type=int, default=5, help='time to play after the ROM load')
    p.add_argument('--bytes', type=int, default=1200)
    p.add_argument('--ascal', help="GHDL's netlist of the scaler: made if it is not there, for runs of many cores")
    a = p.parse_args()
    prj = os.path.abspath(a.project)
    out = os.path.abspath(a.out or os.path.join(prj, 'output_files', 'sim'))
    os.makedirs(out, exist_ok=True)
    sys.dont_write_bytecode = True
    sys.path.insert(0, os.path.join(prj, 'de25', 'tools'))
    import qfiles
    qsf = [f for f in os.listdir(prj) if f.endswith('_DE25.qsf')][0]
    files, macros = [], {}
    for name in (os.path.join(prj, 'de25', 'de25.qip'), os.path.join(prj, qsf)):
        for e in qfiles.parse(name, prj):
            if e.kind == 'VERILOG_MACRO':
                k, _, v = e.value.partition('=')
                macros[k] = v
            else:
                f = os.path.normpath(os.path.join(prj, e.value))
                if f not in files:
                    files.append(f)

    # what the framework's own bench replaces, made by the scripts in its top.sh
    top = open(os.path.join(prj, 'tb', 'de25', 'top.sh')).read()
    here = re.findall(r"^python3 -I - ([^\n]*)<<'PYEOF'\n(.*?)^PYEOF$", top, re.M | re.S)
    osd = [b for h, b in here if 'osd_tb.v' in h][0]
    wrap = [b for h, b in here if 'ascal_wrap.sv' in h][0]
    nl = os.path.abspath(a.ascal) if a.ascal else os.path.join(out, 'ascal_nl.v')
    ghdl = ['ghdl', '--synth', '--std=08', '-frelaxed', '-Wno-hide', '--workdir=' + out, '--out=verilog']
    gen = re.search(r'ghdl --synth.*?sys/ascal\.vhd -e ascal', top, re.S).group(0)
    if not a.ascal or not os.path.exists(nl):
        sh(ghdl + re.findall(r'-g\w+=\S+', gen) + ['sys/ascal.vhd', '-e', 'ascal'], prj, nl)
    sh([sys.executable, '-I', '-c', wrap, nl, os.path.join(out, 'ascal_wrap.sv')], prj)
    sh([sys.executable, '-I', '-c', osd, 'sys/osd.v', os.path.join(out, 'osd_tb.v')], prj)
    svc = open(os.path.join(prj, 'sys', 'ddr_svc.sv')).read()
    svc, n = re.subn(r'^(\toutput)  \[7:0\] ram_bcnt,', r'\1 reg [7:0] ram_bcnt,', svc, flags=re.M)
    assert n == 1
    open(os.path.join(out, 'ddr_svc_tb.sv'), 'w').write(svc)
    stubs = open(os.path.join(prj, 'tb', 'de25', 'de25_stubs.sv')).read()
    stubs, n = re.subn(r'^module de25_pll_core\(.*?^endmodule\n', '', stubs, flags=re.M | re.S)
    assert n == 1
    open(os.path.join(out, 'stubs.sv'), 'w').write(stubs)
    open(os.path.join(out, 'build_id.v'), 'w').write('`define BUILD_DATE "000000"')
    bfm = open(os.path.join(prj, 'tb', 'de25', 'hps_subsys_bfm.sv')).read()
    if 'JTFRAME_MR_DDRLOAD' in macros:      # the ROM that the host left at 0x3000_0000 of the core's DDR
        bfm, n = re.subn(r'^(\telse) (f2s_rd = f2s_beat\(a\);)$', r"\1 if (a[39:28] == 12'h00B) "
                         r"f2s_rd = top_core_tb.ddr_line(a);\n\1 \2", bfm, flags=re.M)
        assert n == 1
    open(os.path.join(out, 'hps_subsys_bfm.sv'), 'w').write(bfm)
    txps = re.search(r'^PIX_TX_PS=(\d+)$', open(os.path.join(prj, 'de25', 'ip', 'make-ip.sh')).read(), re.M).group(1)

    # the core's VHDL: one netlist for each entity that Verilog files use
    vhd = [f for f in files if f.endswith('.vhd') and '/sys/' not in f]
    ver = [f for f in files if re.search(r'\.s?v$', f)]
    text = {f: re.sub(r'//[^\n]*', '', open(f, errors='replace').read()) for f in ver}
    ents = {}
    for f in vhd:
        for e in re.findall(r'^\s*entity\s+(\w+)\s+is', open(f, errors='replace').read(), re.M | re.I):
            ents[e] = f
    # GHDL makes no netlist from an edge whose level is a generic; the only user of this file sets the rising one
    for k, f in enumerate(vhd):
        if os.path.basename(f) == 't8243_core.vhd':
            t, n = re.subn(r"clk_i'event and clk_i = clk_fall_level_c", 'rising_edge(clk_i)', open(f).read())
            assert n == 1 and re.search(r'clk_fall_level_g\s*=>\s*1\b', open(os.path.join(prj, 'rtl', 't8243_sync_notri.vhd')).read())
            vhd[k] = os.path.join(out, 't8243_core.vhd')
            open(vhd[k], 'w').write(t)
    nets = []
    for e in ents:
        if any(re.search(r'^\s*%s\s*(#|\w+\s*\()' % e, t, re.M) for t in text.values()):
            n = os.path.join(out, 'vhd_%s.v' % e)
            # packages first, then as many passes as the order needs
            pk = [f for f in vhd if re.search(r'^\s*package\s+\w+\s+is', open(f, errors='replace').read(), re.M | re.I)]
            order = pk + [f for f in vhd if f not in pk]
            sh(ghdl + ['-fsynopsys', '--latches'] + order + ['-e', e], prj, n)
            open(n + '.tmp', 'w').write(init0(open(n).read()))
            os.replace(n + '.tmp', n)
            nets.append(n)

    # the 68000, whose SystemVerilog Icarus does not read, as a netlist of yosys
    fx = [f for x in FX68K for f in ver if os.path.basename(f) == x]
    if fx:
        t = open(fx[0]).read()
        t, n = re.subn(r'(regs68[LH]\[i\]) <= \'0;', r"\1 = '0;", t)
        assert n == 2
        open(os.path.join(out, 'fx68k.sv'), 'w').write(t)
        nets.append(os.path.join(out, 'fx68k_nl.v'))
        sh(['yosys', '-q', '-m', 'slang', '-p', 'read_slang %s --top fx68k; proc; opt_clean; write_verilog -noattr %s'
            % (' '.join([os.path.join(out, 'fx68k.sv')] + fx[1:]), nets[-1])], prj)

    # narc's GSP and Namco's CUS30, for the same reason. The second takes shared modules along, so it is flattened
    gsp = [f for f in ver if re.match(r'tms34010_|jtnarc_gsp|jtnarc_vclk|jtcus30\.', os.path.basename(f))]
    if gsp:
        name = 'jtcus30' if len(gsp) == 1 else 'jtnarc_gsp'
        more = [f for f in ver if name == 'jtcus30' and os.path.basename(f) in (
            'jtcus30_mmr.v', 'jtframe_dcrm.v', 'jtframe_cendiv.v', 'jtframe_dual_ram.v', 'jtframe_de25_dual_ram.v')]
        nets.append(os.path.join(out, name + '_nl.v'))
        sh(['yosys', '-q', '-m', 'slang', '-p', 'read_slang -DMISTER_DE25=1 %s --top %s; proc; %s opt_clean; memory_collect; simplemap t:$bwmux; '
            'write_verilog -noattr %s' % (' '.join(sorted(gsp, key=lambda f: not f.endswith('_pkg.sv')) + more), name,
                                          'flatten;' if more else '', nets[-1])], prj)

    swap = {'osd.v': 'osd_tb.v', 'ddr_svc.sv': 'ddr_svc_tb.sv'}
    drop = {'audio_out.sv', 'i2s.v', 'spdif.v', 'sigma_delta_dac.v', 'iir_filter.v'}
    src = [os.path.join(out, 'timescale.v')]    # for the files that have none
    open(src[0], 'w').write('`timescale 1ns/1ps\n')
    for f in ver:
        b = os.path.basename(f)
        if os.path.dirname(f) == os.path.join(prj, 'sys') and (b in swap or b in drop):
            if b in swap:
                src.append(os.path.join(out, swap[b]))
        elif b in FX68K or f in gsp:
            continue
        elif '/rtl/' in f and '/sys/' not in f and re.search(r'function\s+automatic', text[f]):
            src.append(os.path.join(out, b))        # this vvp stops at some of them; none calls itself
            with open(src[-1], 'w') as fh:
                fh.write(re.sub(r'function\s+automatic', 'function', open(f, errors='replace').read()))
        elif 'de25_lp4b' not in b:
            src.append(f)
    src += [os.path.join(out, x) for x in ('stubs.sv', 'ascal_wrap.sv')] + [nl] + nets
    src += [os.path.join(out, 'hps_subsys_bfm.sv'), os.path.join(prj, 'tb', 'de25', 'audio_out_stub.sv')]
    src += [os.path.join(HERE, '..', 'sdram', 'sdram_strict.v'), os.path.join(HERE, 'top_core_tb.sv')]

    mhz = open(os.path.join(prj, 'de25', 'core_mhz')).read().split()
    f_sd, ps = mhz[3][:-2].split('@')
    double = abs(float(f_sd) / float(mhz[0]) - 2) < 0.01
    core = open(os.path.join(prj, 'EXPORT')).read().split()[1]
    rom, header = rom_file(prj, core, macros, a.bytes)
    open(os.path.join(out, 'load.hex'), 'w').write(''.join('%x%07x%02x\n' % (h << 3 | x >> 28, x & 0xfffffff, v) for h, x, v in rom))
    d = ['-D%s=%s' % kv for kv in macros.items()]
    d += ['-DJTFRAME_DE25_CLKCHECK=1', '-DDE25_PIX_TX_PS=' + txps, '-DMISTER_OCRAM_POLL=8', '-DEMU=dut.sys_top.emu',
          '-DFRAME=dut.sys_top.emu.u_frame', '-DTB_BASE_MHZ=' + mhz[0], '-DTB_SDRAM_NS=%g' % (int(ps) / 1000),
          '-DTB_SDRAM_FROM=' + ('outclk_2' if double else 'outclk_0'), '-DTB_CTL=' + ('u_sdram.u_io' if 'JTFRAME_SDRAM_CACHE' in macros else 'u_sdram'), '-DTB_MS=%d' % a.ms,
          '-DTB_BYTES=%d' % len(rom), '-DTB_HEADER=%d' % header, '-DTB_OUT="%s"' % out]
    vvp = os.path.join(out, 'top.vvp')
    iv = ['iverilog', '-g2012', '-Wimplicit', '-s', 'top_core_tb'] + d + ['-I', '.', '-I', out, '-I', 'rtl', '-I',
          'sys/de25', '-I', 'sys']
    # the framework's files use some names before their declaration, which Quartus takes; the core's must not
    strict = subprocess.run(iv + ['-gstrict-declaration', '-tnull'] + src, cwd=prj, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True).stdout
    early = sorted({x for x in re.findall(r'^.*Unable to bind.*$', strict, re.M) if x.startswith(prj + '/rtl/')})
    if early:
        sys.exit('FAIL names used before their declaration:\n' + '\n'.join(early[:20]))
    if a.no_scaler:
        w = open(os.path.join(out, 'ascal_wrap.sv')).read()
        w = re.sub(r'^ascal_nl nl\(.*$', '', w, flags=re.M)
        open(os.path.join(out, 'ascal_none.sv'), 'w').write(w)
        # the HDMI, audio and DDR clocks do not reach this core: slow ones save time
        for half in ('3.367', '20.345', '(5.0)'):
            stubs = stubs.replace(half, '(40.0)' if half[0] == '(' else '200.0')
        open(os.path.join(out, 'stubs.sv'), 'w').write(stubs)
        src = [os.path.join(out, 'ascal_none.sv') if x.endswith('/ascal_wrap.sv') else x for x in src
               if x != nl]
    log = subprocess.run(iv + ['-gno-strict-declaration', '-o', vvp] + src, cwd=prj,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    open(os.path.join(out, 'elab.log'), 'w').write(log.stdout)
    # release builds have no port ioctl_din for debug data: arblst, karnov and vigil drive the name all the same, unread
    imp = sorted({x for x in re.findall(r'^.*implicit definition.*$', log.stdout, re.M)
                  if not re.search(r"/jt(arblst|karnov|vigil)_game\.v:\d+: .*'ioctl_din'", x)})
    if log.returncode or imp:
        sys.exit('FAIL elaboration (%s/elab.log)\n%s' % (out, '\n'.join(imp[:20]) or log.stdout[-3000:]))
    print('PASS elaboration of de25_top: %d Verilog files, %d VHDL entities, no implicit net' % (len(ver), len(nets)))
    sh(['iverilog-vpi', '--name=power0', os.path.join(HERE, 'power0.c')], out)
    with open(os.path.join(out, 'run.log'), 'w') as fh:
        subprocess.run(['vvp', '-n', '-M', out, '-m', 'power0', vvp] + (['+clocks'] if a.elab else []), cwd=prj,
                       stdout=fh, stderr=subprocess.STDOUT)
    log = open(os.path.join(out, 'run.log')).read()
    print('\n'.join(x for x in log.splitlines() if re.match(r'  |PASS|FAIL', x)))
    lost = sorted(set(re.findall(r'Unable to open (\S+)', log)))
    if lost:
        sys.exit('FAIL files that the core reads and the project lacks: ' + ' '.join(lost))
    if 'PASS top_core_tb' not in log or re.search('^FAIL', log, re.M):
        sys.exit(1)


if __name__ == '__main__':
    main()
