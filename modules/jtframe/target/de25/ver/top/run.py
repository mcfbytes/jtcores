#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Elaborates an exported project's real top (de25_top, emu, hps_io) with Icarus, and runs top_core_tb.sv on it.

usage: run.py <project> [--out DIR] [--elab] [--no-scaler] [--ms N] [--bytes N]
Every net must be declared before its use, and both clocks of each jtframe_dual_ram one net (target/de25/ram1clk).
preset/<core> may set a register of the core before the play. The VHDL files run as GHDL's netlists and the
framework's IP as the framework's models. Needs iverilog, vvp and ghdl."""
import argparse
import os
import re
import subprocess
import sys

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


def main():
    p = argparse.ArgumentParser()
    p.add_argument('project')
    p.add_argument('--out', default=None)
    p.add_argument('--elab', action='store_true')
    p.add_argument('--no-scaler', action='store_true', help='an empty ascal and slow HDMI clocks, for longer runs')
    p.add_argument('--ms', type=int, default=5, help='time to play after the ROM load')
    p.add_argument('--bytes', type=int, default=1200)
    a = p.parse_args()
    if a.bytes < 1024:
        sys.exit('run.py: --bytes is at least 1024, for the part that goes over the link')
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
    nl = os.path.join(out, 'ascal_nl.v')
    ghdl = ['ghdl', '--synth', '--std=08', '-frelaxed', '-Wno-hide', '--workdir=' + out, '--out=verilog']
    gen = re.search(r'ghdl --synth.*?sys/ascal\.vhd -e ascal', top, re.S).group(0)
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
    txps = re.search(r'^PIX_TX_PS=(\d+)$', open(os.path.join(prj, 'de25', 'ip', 'make-ip.sh')).read(), re.M).group(1)

    # the core's VHDL: one netlist for each entity that Verilog files use
    vhd = [f for f in files if f.endswith('.vhd') and '/sys/' not in f]
    ver = [f for f in files if re.search(r'\.s?v$', f)]
    text = {f: re.sub(r'//[^\n]*', '', open(f, errors='replace').read()) for f in ver}
    ents = {}
    for f in vhd:
        for e in re.findall(r'^\s*entity\s+(\w+)\s+is', open(f, errors='replace').read(), re.M | re.I):
            ents[e] = f
    nets = []
    for e in ents:
        if any(re.search(r'^\s*%s\s*(#|\w+\s*\()' % e, t, re.M) for t in text.values()):
            n = os.path.join(out, 'vhd_%s.v' % e)
            # packages first, then as many passes as the order needs
            pk = [f for f in vhd if re.search(r'^\s*package\s+\w+\s+is', open(f, errors='replace').read(), re.M | re.I)]
            order = pk + [f for f in vhd if f not in pk]
            sh(ghdl + ['-fsynopsys'] + order + ['-e', e], prj, n)
            open(n + '.tmp', 'w').write(init0(open(n).read()))
            os.replace(n + '.tmp', n)
            nets.append(n)

    swap = {'osd.v': 'osd_tb.v', 'ddr_svc.sv': 'ddr_svc_tb.sv'}
    drop = {'audio_out.sv', 'i2s.v', 'spdif.v', 'sigma_delta_dac.v', 'iir_filter.v'}
    src = [os.path.join(out, 'timescale.v')]    # for the files that have none
    open(src[0], 'w').write('`timescale 1ns/1ps\n')
    for f in ver:
        b = os.path.basename(f)
        if os.path.dirname(f) == os.path.join(prj, 'sys') and (b in swap or b in drop):
            if b in swap:
                src.append(os.path.join(out, swap[b]))
        elif 'de25_lp4b' not in b:
            src.append(f)
    src += [os.path.join(out, x) for x in ('stubs.sv', 'ascal_wrap.sv', 'ascal_nl.v')] + nets
    src += [os.path.join(prj, 'tb', 'de25', x) for x in ('hps_subsys_bfm.sv', 'audio_out_stub.sv')]
    src += [os.path.join(HERE, '..', 'sdram', 'sdram_strict.v'), os.path.join(HERE, 'top_core_tb.sv')]

    mhz = open(os.path.join(prj, 'de25', 'core_mhz')).read().split()
    f_sd, ps = mhz[3][:-2].split('@')
    double = abs(float(f_sd) / float(mhz[0]) - 2) < 0.01
    ba = [macros.get('JTFRAME_BA%d_START' % k, "'h0").replace("'h", "27'h") for k in (1, 2, 3)]
    d = ['-D%s=%s' % kv for kv in macros.items()]
    d += ['-DJTFRAME_DE25_CLKCHECK=1', '-DDE25_PIX_TX_PS=' + txps, '-DMISTER_OCRAM_POLL=8', '-DEMU=dut.sys_top.emu',
          '-DFRAME=dut.sys_top.emu.u_frame', '-DTB_BASE_MHZ=' + mhz[0], '-DTB_SDRAM_NS=%g' % (int(ps) / 1000),
          '-DTB_SDRAM_FROM=' + ('outclk_2' if double else 'outclk_0'), '-DTB_CTL=u_sdram', '-DTB_MS=%d' % a.ms,
          '-DTB_BYTES=%d' % a.bytes] + ['-DTB_BA%d=%s' % (k + 1, v) for k, v in enumerate(ba)]
    preset = os.path.join(HERE, 'preset', open(os.path.join(prj, 'EXPORT')).read().split()[1])
    if os.path.exists(preset):
        d.append('-DTB_PRESET=' + open(preset).read().strip())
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
               if not x.endswith('/ascal_nl.v')]
    log = subprocess.run(iv + ['-gno-strict-declaration', '-o', vvp] + src, cwd=prj,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    open(os.path.join(out, 'elab.log'), 'w').write(log.stdout)
    imp = sorted(set(re.findall(r'^.*implicit definition.*$', log.stdout, re.M)))
    if log.returncode or imp:
        sys.exit('FAIL elaboration (%s/elab.log)\n%s' % (out, '\n'.join(imp[:20]) or log.stdout[-3000:]))
    print('PASS elaboration of de25_top: %d Verilog files, %d VHDL entities, no implicit net' % (len(ver), len(nets)))
    if a.elab:
        return
    sh(['iverilog-vpi', '--name=power0', os.path.join(HERE, 'power0.c')], out)
    with open(os.path.join(out, 'run.log'), 'w') as fh:
        subprocess.run(['vvp', '-n', '-M', out, '-m', 'power0', vvp], cwd=prj, stdout=fh, stderr=subprocess.STDOUT)
    log = open(os.path.join(out, 'run.log')).read()
    print('\n'.join(x for x in log.splitlines() if re.match(r'  |PASS|FAIL', x)))
    lost = sorted(set(re.findall(r'Unable to open (\S+)', log)))
    if lost:
        sys.exit('FAIL files that the core reads and the project lacks: ' + ' '.join(lost))
    if 'PASS top_core_tb' not in log or re.search('^FAIL', log, re.M):
        sys.exit(1)


if __name__ == '__main__':
    main()
