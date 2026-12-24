#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Writes a JTFRAME core as one self-contained project of the DE25-Nano framework (fw/).

usage: export.py <core> [--output DIR] [--debug] [--def M[=V],...] [--undef M,...]

The project goes to $CORES/<core>/de25/<corename>_DE25 unless --output names a folder. It is built with its own
de25/tools/build.sh. This script needs no Quartus. $JTFRAME_BIN names the jtframe program (default: from the PATH)."""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

JTROOT, CORES, MODULES = (os.environ.get(x, '') for x in ('JTROOT', 'CORES', 'MODULES'))
JTFRAME = os.path.join(MODULES, 'jtframe')
HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.join(HERE, 'fw')
GO = os.environ.get('JTFRAME_BIN', 'jtframe')
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(FW, 'de25', 'tools'))
import qfiles  # noqa: E402  the framework's reader of Quartus files

KIND = {'.v': 'VERILOG_FILE', '.sv': 'SYSTEMVERILOG_FILE', '.vhd': 'VHDL_FILE'}
# shared video modules that jtframe_de25.sv uses and the framework's de25.qip does not list
SYS_VIDEO = ('video_freak.sv', 'video_mixer.sv', 'video_freezer.sv', 'gamma_corr.sv',
             'scandoubler.v', 'hq2x.sv')
# macros for the config string, simulations or jtframe itself, that no HDL file reads
NOT_HDL = {'SEPARATOR', 'CORE_OSD', 'TARGET', 'MISTER_EXTRA', 'JTFRAME_PLLSIM'}
# Submodule files that need a change here: a net used before its declaration is an implicit 1-bit wire
FIXES = {'jt12_top.v': [
    ('wire    [13:0]  op_result_hd;\n', ''),
    ("parameter use_lfo=1, use_ssg=0,", "wire    [13:0]  op_result_hd; // moved up by JTFRAME's de25 target, before its first use\n"
     "parameter use_lfo=1, use_ssg=0,")]}
INCLUDE = re.compile(r'^[^/\n]*`include\s+"([^"]+)"', re.M)
DATAFILE = re.compile(r'"([\w.-]+\.(?:hex|mem|bin|mif))"')


def die(msg):
    sys.exit('export.py: ' + msg)


def run(args, cwd, env=None):
    r = subprocess.run(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if r.returncode or re.search(r'^target de25 refuses', r.stdout + r.stderr, re.M):
        die('%s failed:\n%s%s' % (' '.join(args), r.stdout, r.stderr))
    return r.stdout


def read(path):
    with open(path, encoding='utf-8', errors='surrogateescape') as fh:
        return fh.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', errors='surrogateescape') as fh:
        fh.write(text)


def git(*args):
    return subprocess.run(('git', '-C', JTROOT) + args, stdout=subprocess.PIPE, text=True, check=True).stdout.strip()


class Export:
    def __init__(self, args):
        self.core, self.args = args.core, args
        self.gen = os.path.join(CORES, self.core, 'de25')        # what jtcore uses as its build folder
        self.tmp = tempfile.mkdtemp(prefix='export-')
        # the same commit gives the same project
        self.env = dict(os.environ)
        self.env.setdefault('SOURCE_DATE_EPOCH', git('show', '-s', '--format=%ct', 'HEAD'))

    def jtframe(self, *args, **kw):
        return run((GO,) + args, kw.get('cwd', self.tmp), self.env)

    def defs(self):
        d = []
        if self.args.define:
            d.append('--def=' + self.args.define)
        return d

    # ---- the generator

    def macros(self):
        cmd = ['cfgstr', self.core, '--target=de25', '--output=quartus'] + self.defs()
        if not self.args.debug:
            cmd.append('--nodbg')
        if self.args.undef:
            cmd.append('--undef=' + self.args.undef)
        m = {}
        for line in self.jtframe(*cmd).splitlines():
            g = re.fullmatch(r'set_global_assignment -name VERILOG_MACRO "(\w+)=(.*)"', line)
            if not g:
                die('unexpected line from jtframe cfgstr: ' + line)
            m[g.group(1)] = g.group(2)
        cmd[cmd.index('--output=quartus')] = '--output=cfgstr'
        self.jtframe(*cmd)
        raw = bytes.fromhex(read(os.path.join(self.tmp, 'cfgstr.hex')))
        self.confstr = raw.rstrip(b'\0').decode('ascii')
        if not self.confstr or '"' in self.confstr or '\\' in self.confstr:
            die('the config string is empty or holds a quote or a backslash')
        return m

    def generate(self):
        core = self.core
        cfg = os.path.join(CORES, core, 'cfg')
        if not os.path.exists(os.path.join(cfg, 'macros.def')):
            die('no core named ' + core)
        if os.path.exists(os.path.join(cfg, 'skip')):
            die('%s has a cfg/skip file' % core)
        self.m = self.macros()
        if 'JTFRAME_SKIP' in self.m:
            die('%s sets JTFRAME_SKIP for this target' % core)
        os.makedirs(self.gen, exist_ok=True)
        if os.path.exists(os.path.join(cfg, 'mem.yaml')):
            self.jtframe('mem', core, '--target=de25', *([] if self.args.debug else ['--nodbg']))
        self.jtframe('mmr', core)
        if os.path.exists(os.path.join(cfg, 'msg')):
            self.jtframe('msg', core)
        if 'jt%s_header.v' % core in read(os.path.join(cfg, 'files.yaml')):
            self.jtframe('mra', core, '--skipROM', '--skipPocket', '--skipMRA')      # it writes hdl/jt<core>_header.v
        self.jtframe('files', 'syn', core, '--target=de25')
        self.files = self.qip(os.path.join(self.tmp, 'files.qip'))
        other = os.path.join(self.tmp, 'mister')
        os.mkdir(other)
        self.jtframe('files', 'syn', core, '--target=mister', cwd=other)
        self.de10 = [f for f in self.qip(os.path.join(other, 'files.qip')) if f.endswith('.sdc')]

    @staticmethod
    def qip(path):
        out = []
        for line in read(path).splitlines():
            g = re.match(r'set_global_assignment\s.*-name\s+(\w+)\s+(.+?)\s*$', line)
            if not g:
                if line.strip():
                    die('cannot read this line of %s: %s' % (path, line))
                continue
            f = g.group(2)
            j = re.fullmatch(r'\[\s*file join \$::quartus\(qip_path\)\s+"?([^"\]]+?)"?\s*\]', f)
            f = os.path.join(os.path.dirname(path), j.group(1)) if j else f.strip('"')
            out.append(os.path.normpath(f))
        return out

    # ---- the project

    def place(self, src, name, folder='rtl'):
        dst = os.path.join(self.out, folder, name)
        if name in self.placed.setdefault(folder, {}):
            old = self.placed[folder][name]
            if old != src and read(old) != read(src):
                die('two different files named %s: %s and %s' % (name, old, src))
            return
        self.placed[folder][name] = src
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)

    def sources(self):
        missing = [f for f in self.files if not os.path.exists(f)]
        if missing:
            die('these files do not exist (a submodule not checked out?):\n  ' + '\n  '.join(missing))
        bad = [f for f in self.files if os.path.splitext(f)[1] not in KIND and not f.endswith('.sdc')]
        if bad:
            die('files of a kind this target does not know:\n  ' + '\n  '.join(bad))
        self.hdl = [f for f in self.files if not f.endswith('.sdc')]
        core_hdl = os.path.join(CORES, self.core, 'hdl')
        self.search = [self.gen, core_hdl, os.path.join(JTFRAME, 'hdl', 'inc'), os.path.join(JTFRAME, 'hdl')]
        self.names = []
        for f in self.hdl:
            name = os.path.basename(f)
            if name in self.placed.get('rtl', {}):      # as pauloblaze/alu.vhd and t48/alu.vhd
                name = os.path.basename(os.path.dirname(f)) + '_' + name
            self.place(f, name)
            self.names.append(name)
            for old, new in FIXES.get(name, ()):
                dst = os.path.join(self.out, 'rtl', name)
                text = read(dst)
                if text.count(old) != 1:
                    die('the change for %s does not apply: look at FIXES again' % name)
                write(dst, text.replace(old, new))
        # include files, and those that they include
        todo, seen, data = list(self.hdl), set(), {}
        while todo:
            f = todo.pop()
            if f in seen:
                continue
            seen.add(f)
            text = read(f)
            for name in DATAFILE.findall(self.active(text)):
                data.setdefault(name, f)
            if f.endswith('.vhd'):
                continue
            for name in INCLUDE.findall(text):
                if name == 'jtframe_cfgstr.vh' or os.path.exists(os.path.join(self.out, name)):
                    continue
                for d in [os.path.dirname(f)] + self.search:
                    if os.path.exists(os.path.join(d, name)):
                        self.place(os.path.join(d, name), name)
                        todo.append(os.path.join(d, name))
                        break
                else:
                    self.absent.append('include file %s of %s' % (name, os.path.basename(f)))
        self.data(data, core_hdl)

    def active(self, text):
        """the text without comments and without what this project's macros leave out"""
        text = re.sub(r'(`(?:ifdef|ifndef|elsif)\s+\w+|`(?:else|endif)\b)', r'\n\1\n', re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S))
        out = qfiles.preprocess(text, set(self.m) | {'MISTER_DE25'})
        return out if isinstance(out, str) else '\n'.join(out)

    def data(self, names, core_hdl):
        # the credits' pages: jtframe_credits.v makes the file names from numbers
        for name in os.listdir(self.tmp):
            if re.fullmatch(r'msg\d*\.(hex|bin)', name):
                self.place(os.path.join(self.tmp, name), name, '.')
        # memory files are read from the project's folder. The generator writes some, jtcore links the others
        dirs = [self.tmp, self.gen, core_hdl, os.path.join(JTFRAME, 'bin'), os.path.join(JTFRAME, 'hdl', 'video'),
                os.path.join(JTFRAME, 'hdl', 'sound'), os.path.join(MODULES, 'jt6295', 'hdl')]
        for name, user in sorted(names.items()):
            for d in dirs + [os.path.dirname(user)]:
                if os.path.exists(os.path.join(d, name)):
                    self.place(os.path.join(d, name), name, '.')
                    break
            else:
                self.absent.append('data file %s of %s' % (name, os.path.basename(user)))

    def sdc(self):
        out, disp, seen = [], [], set()
        for f in self.de10:
            rel = os.path.relpath(f, JTROOT)
            if rel in seen:
                continue
            seen.add(rel)
            if rel.startswith('modules/jtframe/target/mister/'):
                disp.append((rel, 'ported as de25/jtframe_de25.sdc'))
                continue
            # The others name module:instance, and Quartus Prime Pro the instance alone, so a rule could reach more
            # than it should. A port made by hand is syn/<this name>; without one the paths are timed in full
            name = re.sub(r'^(cores|modules)/', '', rel).replace('/syn/', '_').replace('/', '_')
            if os.path.exists(os.path.join(HERE, 'syn', name)):
                self.place(os.path.join(HERE, 'syn', name), name, 'de25')
                out.append('de25/' + name)
                disp.append((rel, 'ported as de25/' + name))
            else:
                disp.append((rel, 'dropped|its names are not those of Quartus Prime Pro; without it paths get less time'))
        tpl = self.jtframe('parse', self.core, os.path.join(HERE, 'syn', 'jtframe_de25.sdc'), '--target=de25',
                           *self.defs())
        write(os.path.join(self.out, 'de25', 'jtframe_de25.sdc'), tpl)
        base = read(os.path.join(FW, 'de25', 'sdc_disposition')).splitlines()
        head = [x for x in base if x.startswith('#')]
        write(os.path.join(self.out, 'de25', 'sdc_disposition'),
              '\n'.join(head + ['%s|%s' % d for d in disp]) + '\n')
        write(os.path.join(self.out, 'files.qip'),
              '# SPDX-License-Identifier: GPL-3.0-or-later\n# The DE10-Nano build\'s constraint files, for '
              'de25/tools/port-check.py. This project has no DE10-Nano revision\n' +
              ''.join('set_global_assignment -name SDC_FILE %s\n' % r for r, _ in disp))
        return ['de25/jtframe_de25.sdc'] + out

    def clocks(self):
        plls = [x for x in self.m if re.fullmatch(r'JTFRAME_PLL\d+', x)]
        if len(plls) != 1:
            die('expected one JTFRAME_PLLnnnn macro, found %s' % plls)
        name = plls[0][8:].lower()
        for line in read(os.path.join(HERE, 'pll.tbl')).splitlines():
            w = line.split()
            if w and w[0] == name:
                break
        else:
            die('pll.tbl has no %s' % name)
        m, n, c, ps1, ps2 = (int(x) for x in w[1:])
        double = 'JTFRAME_SDRAM96' in self.m
        base = 50 * m / (n * c)
        sdram, ps = (2 * base, ps2) if double else (base, ps1)
        if self.m.get('JTFRAME_180SHIFT', '0') != '0':
            ps = round(1e6 / sdram / 2)
        mclk = 1e6 * (2 * base if double else base)
        if abs(int(self.m.get('JTFRAME_MCLK', '0')) / mclk - 1) > 1e-6:
            die('pll.tbl gives %d Hz and jtframe JTFRAME_MCLK=%s' % (mclk, self.m.get('JTFRAME_MCLK')))
        text = ' '.join('%.6f' % f for f in (base, base / 2, 2 * base)) + ' %.6f@%dps' % (sdram, ps)
        write(os.path.join(self.out, 'de25', 'core_mhz'), text + '\n')
        return text

    def project(self, sdcs):
        name = self.m['CORENAME'].lower() + '_DE25'
        if self.core in read(os.path.join(HERE, 'ram1clk')).splitlines():
            self.m['JTFRAME_DE25_RAM1CLK'] = '1'
        self.rev = name
        for ext in ('qpf', 'qsf'):
            write(os.path.join(self.out, name + '.' + ext),
                  self.jtframe('parse', self.core, os.path.join(HERE, 'de25.' + ext), '--target=de25', *self.defs()))
        qsf = os.path.join(self.out, name + '.qsf')
        have = set(re.findall(r'VERILOG_MACRO "(\w+)', read(qsf)))
        lines = []
        for k, v in sorted(self.m.items()):
            if k in NOT_HDL or k in have:
                continue
            if re.search(r'[\s"$\[\]\\]', v):
                die('macro %s has a value the project cannot hold: %s' % (k, v))
            lines.append('set_global_assignment -name VERILOG_MACRO "%s=%s"\n' % (k, v))
        with open(qsf, 'a') as fh:
            fh.write(''.join(lines))
        q = ['# SPDX-License-Identifier: GPL-3.0-or-later', '# written by JTFRAME (target/de25/export.py): the core, '
             'the shared video modules that de25.qip does not list, and the constraints']
        for f in SYS_VIDEO:
            q.append('set_global_assignment -name %s [file join $::quartus(qip_path) ../sys/%s ]'
                     % (KIND[os.path.splitext(f)[1]], f))
        # packages and entities before their users: the list's own order, VHDL first
        for f in sorted(self.names, key=lambda x: not x.endswith('.vhd')):
            q.append('set_global_assignment -name %s [file join $::quartus(qip_path) ../rtl/%s ]'
                     % (KIND[os.path.splitext(f)[1]], f))
        for f in sdcs:
            q.append('set_global_assignment -name SDC_FILE [file join $::quartus(qip_path) %s ]' % f[5:])
        write(os.path.join(self.out, 'de25', 'files_de25.qip'), '\n'.join(q) + '\n')

    def framework(self):
        for d in ('sys', 'de25', 'tb', 'docs'):
            shutil.copytree(os.path.join(FW, d), os.path.join(self.out, d),
                            ignore=shutil.ignore_patterns('__pycache__'))
        for f in ('COPYING.GPL3', 'LICENSE'):
            shutil.copyfile(os.path.join(FW, f), os.path.join(self.out, f))
        # the Template's own parts
        for f in ('de25/rtl/pll.sv', 'de25/files_de25.qip', 'de25/sdc_disposition'):
            os.remove(os.path.join(self.out, f))

    def record(self, clocks):
        changed = [x[3:] for x in subprocess.run(['git', '-C', JTROOT, 'status', '--porcelain'],
                                                 stdout=subprocess.PIPE, text=True).stdout.splitlines()]
        tree = hashlib.sha256()
        for d, sub, files in sorted(os.walk(self.out)):
            sub.sort()
            for f in sorted(files):
                p = os.path.join(d, f)
                with open(p, 'rb') as fh:
                    tree.update(('%s\0%s\n' % (os.path.relpath(p, self.out),
                                               hashlib.sha256(fh.read()).hexdigest())).encode('utf-8'))
        subs = sorted({os.path.relpath(f, MODULES).split('/')[0] for f in self.hdl if f.startswith(MODULES + '/')})
        mods = []
        for s in subs:
            r = git('ls-tree', 'HEAD', 'modules/' + s).split()
            if len(r) > 2 and r[1] == 'commit':
                mods.append('  modules/%s %s' % (s, r[2]))
        write(os.path.join(self.out, 'EXPORT'), '\n'.join([
            'core       ' + self.core, 'jtcores    ' + git('rev-parse', 'HEAD') + (' with local changes' if changed else ''),
            'framework  ' + read(os.path.join(FW, 'COMMIT')).strip(), 'mode       ' +
            ('debug' if self.args.debug else 'release'), 'def        ' + (self.args.define or '-'),
            'undef      ' + (self.args.undef or '-'), 'clocks     ' + clocks, 'submodules'] + mods +
            ['content    sha256 ' + tree.hexdigest()]) + '\n')

    def finish(self, out):
        self.generate()
        self.out, self.placed, self.absent = os.path.join(self.tmp, 'project'), {}, []
        os.mkdir(self.out)
        self.framework()
        self.sources()
        fields = self.confstr.split(';')
        write(os.path.join(self.out, 'rtl', 'jtframe_cfgstr.vh'),
              '// written by JTFRAME from target/de25/cfgstr\nlocalparam CONF_STR = {\n' +
              ',\n'.join('    "%s%s"' % (f, '' if k == len(fields) - 1 else ';') for k, f in enumerate(fields)) +
              '\n};\n')
        sdcs = self.sdc()
        clocks = self.clocks()
        self.project(sdcs)
        self.record(clocks)
        if out is None:
            out = os.path.join(self.gen, self.rev)
        if os.path.exists(out):
            if not os.path.exists(os.path.join(out, 'EXPORT')) and os.listdir(out):
                die('%s exists and is not an exported project' % out)
            shutil.rmtree(out)
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        shutil.copytree(self.out, out)
        if self.absent:
            print('export.py: not found (names in parameters for simulation; ver/top/run.py fails if one is read):\n  ' +
                  '\n  '.join(sorted(set(self.absent))))
        print('%s: %d source files, clocks %s\n%s' % (self.rev, len(self.hdl), clocks, out))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('core')
    p.add_argument('--output', '-o')
    p.add_argument('--debug', action='store_true', help="keep JTFRAME's debug features (jtcore without --nodbg)")
    p.add_argument('--def', '-d', dest='define', default='')
    p.add_argument('--undef', '-u', default='')
    args = p.parse_args()
    if not (JTROOT and CORES and MODULES):
        die('source setprj.sh first')
    e = Export(args)
    try:
        e.finish(args.output)
    finally:
        shutil.rmtree(e.tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
