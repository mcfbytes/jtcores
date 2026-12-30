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
SYS_VIDEO = ('arcade_video.v', 'video_freak.sv', 'video_mixer.sv', 'video_freezer.sv', 'gamma_corr.sv',
             'scandoubler.v', 'hq2x.sv')
# macros for the config string, simulations or jtframe itself, that no HDL file reads
NOT_HDL = {'SEPARATOR', 'CORE_OSD', 'TARGET', 'MISTER_EXTRA', 'JTFRAME_PLLSIM', 'DE25_SEED'}
# macros that target/mister/mister.qsf sets by itself
DE10_ONLY = {'ARCADE_SYS', 'USE_SDRAM'}
# RAMs with two clocks: the names of their clocks and of the second port's write enable
DUAL = {'jtframe_dual_ram': ('clk0', 'clk1', 'we1'), 'jtframe_dual_nvram': ('clk0', 'clk1', 'we_b'),
        'jtframe_dual_nvram16': ('clk0', 'clk1', 'we1b'), 'jtframe_sys6809_dma': ('clk', 'dma_clk', 'dma_we')}
DUAL.update({k: DUAL['jtframe_dual_ram'] for k in ('jtframe_dual_ram_cen', 'jtframe_dual_ram16', 'jtframe_dual_ram32',
                                                   'jtframe_dualwr_ram', 'jtframe_dualwr_ram16')})
NEST = r'\((?:[^()]|\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))*\)'
INSTANCE = re.compile(r'\b(%s)\b(\s*#\s*(%s))?\s*(\w+)\s*(%s)\s*;' % ('|'.join(sorted(DUAL, key=len, reverse=True)), NEST, NEST))
# macros of the project file that JTFRAME does not list
BOARD = {'MISTER_DE25'}
# macros of the parts that read the core's DDR
DDR_READERS = {'JTFRAME_MR_DDRLOAD', 'JTFRAME_LF_BUFFER', 'JTFRAME_MR_GAME_DDR'}
# what comes before the start of a statement
STATEMENT = (';', ')', 'begin', 'end', 'endcase', 'endfunction', 'endtask', 'generate', 'endgenerate', 'else')
INCLUDE = re.compile(r'^[^/\n]*`include\s+"([^"]+)"', re.M)
DATAFILE = re.compile(r'"([\w.-]+\.(?:hex|mem|bin|mif|uc))"')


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


def readb(path):
    with open(path, 'rb') as fh:
        return fh.read()


def git(*args):
    return subprocess.run(('git', '-C', JTROOT) + args, stdout=subprocess.PIPE, text=True, check=True).stdout.strip()


def blank(text):
    """the text with spaces for its comments and in its strings, so that places in it stay the same"""
    return re.sub(r'/\*.*?\*/|//[^\n]*|"(?:[^"\\\n]|\\.)*"', lambda m: re.sub(r'[^\n"]', ' ', m.group(0))
                  if m.group(0)[0] == '"' else re.sub(r'[^\n]', ' ', m.group(0)), text, flags=re.S)


def live(text, macros):
    """the text with spaces for its comments, its conditions and all that these leave out"""
    text, out, pos, stack = blank(text), [], 0, []
    known = set(macros)

    def keep(part):
        out.append(part if all(on for on, _ in stack) else re.sub(r'[^\n]', ' ', part))

    for m in re.finditer(r'`(ifdef|ifndef|elsif|else|endif|define|undef)\b[ \t]*(\w*)', text):
        keep(text[pos:m.start()])
        pos, word, name = m.end(), m.group(1), m.group(2)
        if word in ('define', 'undef'):
            if all(on for on, _ in stack):
                (known.add if word == 'define' else known.discard)(name)
            out.append(m.group(0))
            continue
        if word in ('else', 'endif'):
            pos = m.start() + 1 + len(word)
        out.append(' ' * (pos - m.start()))
        if word in ('ifdef', 'ifndef'):
            on = (name in known) == (word == 'ifdef')
            stack.append((on, on))
        elif not stack:
            die('`%s without a condition' % word)
        elif word == 'elsif':
            on = not stack[-1][1] and name in known
            stack[-1] = (on, on or stack[-1][1])
        elif word == 'else':
            stack[-1] = (not stack[-1][1], True)
        else:
            stack.pop()
    keep(text[pos:])
    return ''.join(out)


def early(text, macros, include):
    """Moves up the declarations of the nets that a module uses before it declares them: Quartus Prime Pro makes a
    1-bit net at some of these first uses and drops the declaration. include(name) gives the text of an include file.
    Returns the new text and the names moved"""
    code = re.sub(r'"[^"\n]*"', lambda m: ' ' * len(m.group(0)), live(text, macros))
    files = [(m.start(), m.group(1)) for m in INCLUDE.finditer(text) if code.find('`include', m.start(), m.end()) >= 0]
    edits, moved = [], []
    for mod in re.finditer(r'\bmodule\b.*?\bendmodule\b', code, re.S):
        top = mod.start()
        nest, scopes, decl, own, const, body = 0, [], [], [], {}, None
        tokens = [(t.group(0), top + t.start()) for t in re.finditer(r"[\w$]+|`\w+|'\w+|[^\s\w]", mod.group(0))]
        k = 0
        while k < len(tokens):
            w, at = tokens[k]
            if w in '([{':
                nest += 1
            elif w in ')]}':
                nest -= 1
            elif body is None:
                if w == ';' and not nest and not re.search(r'\bimport\b[^;]*$', code[top:at]):
                    body = at + 1
                    scopes.append(body)
            elif w in ('begin', 'case', 'casex', 'casez', 'function', 'task', 'fork'):
                label = re.match(r'\s*:\s*\w+', code[at + len(w):]) if w == 'begin' else None
                scopes.append(at + len(w) + (label.end() if label else 0))
            elif w in ('end', 'endcase', 'endfunction', 'endtask', 'join'):
                scopes.pop()
            elif not nest and w in ('wire', 'reg', 'logic', 'integer', 'localparam', 'parameter') and (
                    tokens[k - 1][0] in STATEMENT or tokens[k - 1][0][0] == '`' or tokens[k - 2][0] == ':'):
                first = k
                while tokens[k][0] != ';':
                    k += 1
                if w in ('localparam', 'parameter'):
                    for name in re.findall(r'(\w+)\s*=(?!=)', code[at:tokens[k][1]]):
                        const.setdefault(name, tokens[k][1] + 1)
                        if len(scopes) == 1:
                            own.append((name, at, tokens[k][1]))
                else:
                    decl.append((w, at, tokens[k][1], tokens[first:k], scopes[-1]))
            k += 1
        if body is None:
            continue
        # where each name comes up
        used = {}
        for k, (w, at) in enumerate(tokens):
            if at >= body and re.match(r'[A-Za-z_]', w) and tokens[k - 1][0] != '.':
                used.setdefault(w, []).append(at)
        for at, name in files:
            if body <= at < mod.end():
                for w in re.findall(r'(?<![.\w`])[A-Za-z_]\w*', blank(include(name))):
                    used.setdefault(w, []).append(at)
        for name, at, end in own:
            if min(used.get(name, [at])) >= at:
                continue
            words = re.findall(r'[A-Za-z_]\w*', code[at:end])
            if code[at:end].count('=') != 1 or [w for w in words if w in const and w != name]:
                die('the constant %s is used before its declaration' % name)
            edits += [(body, body, '\n%s;' % code[at:end]), (at, end + 1, '')]
            const[name] = body
            moved.append(name)
        for kind, at, end, toks, scope in decl:
            # the parts of the statement: its type, then the names with their ranges and values
            parts, nest, start = [], 0, None
            for w, p in toks[1:] + [(',', end)]:
                if w in '([{':
                    nest += 1
                elif w in ')]}':
                    nest -= 1
                elif not nest and start is None and re.match(r'[A-Za-z_]', w) and w not in ('signed', 'unsigned', 'reg', 'logic'):
                    start = p
                    if not parts:
                        kind = code[at:p]
                elif not nest and w == ',':
                    parts.append(code[start:p])
                    start = None
            names = [re.match(r'\w+', x).group(0) for x in parts]
            first = {n: min([p for p in used.get(n, ()) if p >= scope] + [at]) for n in names}
            late = [n for n in names if first[n] < at]
            if not late:
                continue
            if re.search(r'`(if|els|end)|"', text[at:end]):
                die('%s is used before its declaration, which this script cannot move' % late[0])
            new, rest = [], []
            for n, x in zip(names, parts):
                g = re.fullmatch(r'([^=]*?)\s*=\s*(.*)', x, re.S)
                if g and kind.split()[0] == 'wire':
                    new.append(g.group(1))
                    rest.append('assign %s = %s;' % (n, g.group(2)))
                else:
                    new.append(x.rstrip())
            # after the constants that it needs
            place = max([scope] + [const[w] for w in re.findall(r'[A-Za-z_]\w*', kind + ','.join(new)) if w in const])
            if place > min(first[n] for n in late):
                die('%s is used before its declaration, which needs a constant that comes later' % late[0])
            edits.append((place, place, '\n%s%s;' % (kind, ', '.join(new))))
            edits.append((at, end + 1, ' '.join(rest)))
            moved += late
    for a, b, new in sorted(edits, key=lambda x: x[0], reverse=True):
        text = text[:a] + new + text[b:]
    return text, moved


def pins(ports):
    return dict((k, re.sub(r'\s+', '', v)) for k, v in re.findall(r'\.(\w+)\s*\(((?:[^()]|%s)*)\)' % NEST, ports))


def only_reads(we):
    return re.fullmatch(r"(\d+)?('[sS]?[bdhoBDHO]?)?0*", we) is not None


def two_writers(text, macros):
    """the RAMs that both ports write: the first synthesis report must show their read-during-write mode"""
    return [m.group(4) for m in INSTANCE.finditer(live(text, macros))
            if m.group(4) != 'if' and not only_reads(pins(m.group(5)).get(DUAL[m.group(1)][2], ''))]


def ram_clocks(text, macros):
    """gives each RAM with two clock names the parameter that hdl/jtframe_de25_dual_ram.v needs.

    Returns the new text, the instances changed and those that need a DE25_CLK of their own in the source"""
    edits, done, unknown = [], [], []
    code = live(text, macros)
    seen = {m.start() for m in INSTANCE.finditer(code)}
    for m in re.finditer(r'(\bmodule\s+)?\b(%s)\b' % '|'.join(sorted(DUAL, key=len, reverse=True)), code):
        if not m.group(1) and m.start() not in seen:
            unknown.append('%s in line %d, which this script cannot read' % (m.group(2), code.count('\n', 0, m.start()) + 1))
    for m in INSTANCE.finditer(code):
        module, params, name, ports = m.group(1), m.group(3), m.group(4), m.group(5)
        if name == 'if' or (params and 'DE25_CLK' in params):
            continue
        pin = pins(ports)
        c0, c1, we = (pin.get(x, '') for x in DUAL[module])
        if c0 and c0 == c1:
            continue
        if not only_reads(we) or not c0 or not c1:
            unknown.append('%s %s (%s, %s)' % (module, name, c0, c1))
        elif params and not re.match(r'\(\s*\.', params):
            unknown.append('%s %s (parameters without names)' % (module, name))
        else:
            at = m.start(3) + 1 if params else m.end(1)
            edits.append((at, '.DE25_CLK(1),' if params else ' #(.DE25_CLK(1))'))
            done.append(name)
    for at, new in reversed(edits):
        text = text[:at] + new + text[at:]
    return text, done, unknown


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

    def program(self):
        """An older jtframe takes de25 for an unknown target: no [mister] section, other clocks, no refusal of betas"""
        beta = re.search(r'^(\w+)\s*:', read(os.path.join(JTROOT, '.beta.yaml')), re.M)
        if not beta:
            die('.beta.yaml lists no core')
        r = subprocess.run((GO, 'cfgstr', beta.group(1), '--target=de25', '--output=quartus'), cwd=self.tmp, env=self.env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if 'target de25 refuses' not in r.stdout:
            die('%s does not refuse the beta core %s: it does not know the target de25. Build it from this branch, in '
                'modules/jtframe/src/jtframe' % (GO, beta.group(1)))
        path = shutil.which(GO)
        if readb(path)[:2] == b'#!':        # bin/jtframe, which builds the program when it must
            path = os.path.join(JTFRAME, 'src', 'jtframe', 'jtframe')
        data = readb(path)
        rev = re.search(rb'vcs\.revision=([0-9a-f]{40})', data)
        rev = rev.group(1).decode() if rev else ''
        if rev:
            src = 'modules/jtframe/src/jtframe'
            same = subprocess.run(['git', '-C', JTROOT, 'diff', '--quiet', rev, 'HEAD', '--', src], stderr=subprocess.DEVNULL).returncode
            if same:
                die('%s was built from %s, whose %s is not that of HEAD. Build it again' % (path, rev[:9], src))
        return 'sha256 %s, built from %s%s' % (hashlib.sha256(data).hexdigest(), rev or 'an unknown commit',
                                              ' with local changes' if b'vcs.modified=true' in data else '')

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
        self.go = self.program()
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
        # jt<core>_header.v is written by jtframe mra. files.yaml names it, reaches it with a * or leaves it out
        hdl = os.path.join(CORES, core, 'hdl')
        header = os.path.join(hdl, 'jt%s_header.v' % core)
        uses = any(re.search(r'\bjt%s_header\b' % core, blank(read(os.path.join(hdl, f)))) for f in (os.listdir(hdl) if os.path.isdir(hdl) else ())
                   if f.endswith(('.v', '.sv')) and f != os.path.basename(header))
        if uses:
            self.jtframe('mra', core, '--skipROM', '--skipPocket', '--skipMRA')
        self.jtframe('files', 'syn', core, '--target=de25')
        self.files = self.qip(os.path.join(self.tmp, 'files.qip'))
        if uses and header not in self.files:
            self.files.append(header)
        other = os.path.join(self.tmp, 'mister')
        os.mkdir(other)
        self.jtframe('files', 'syn', core, '--target=mister', cwd=other)
        self.de10 = [f for f in self.qip(os.path.join(other, 'files.qip')) if f.endswith('.sdc')]
        cmd = ['cfgstr', core, '--target=mister', '--output=quartus'] + self.defs()
        cmd += ([] if self.args.debug else ['--nodbg']) + (['--undef=' + self.args.undef] if self.args.undef else [])
        self.m10 = [x for x in self.jtframe(*cmd, cwd=other).splitlines()
                    if re.search(r'VERILOG_MACRO "(\w+)', x).group(1) not in NOT_HDL]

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
        self.search = [self.tmp, self.gen, core_hdl, os.path.join(JTFRAME, 'hdl', 'inc'), os.path.join(JTFRAME, 'hdl')]
        self.names = []
        for f in self.hdl:
            name = os.path.basename(f)
            if name in self.placed.get('rtl', {}):      # as pauloblaze/alu.vhd and t48/alu.vhd
                name = os.path.basename(os.path.dirname(f)) + '_' + name
            self.place(f, name)
            self.names.append(name)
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
            code = live(text, set(self.m) | BOARD)
            for m in INCLUDE.finditer(text):
                name = m.group(1)
                if code.find('`include', m.start(), m.end()) < 0:
                    continue
                if name == 'jtframe_cfgstr.vh' or os.path.exists(os.path.join(self.out, name)):
                    continue
                for d in [os.path.dirname(f)] + self.search:
                    if os.path.exists(os.path.join(d, name)):
                        self.place(os.path.join(d, name), name)
                        todo.append(os.path.join(d, name))
                        break
                else:
                    die('%s includes %s, which is nowhere' % (os.path.relpath(f, JTROOT), name))
        self.data(data, core_hdl)
        self.rams()
        self.declarations()
        self.licences()

    def licences(self):
        """each file's licence is the nearest one above it. Some modules are under MIT or BSD, whose notice must stay"""
        out, rows = os.path.join(self.out, 'licences'), []
        os.mkdir(out)
        for folder, files in sorted(self.placed.items()):
            for name, src in sorted(files.items()):
                d = os.path.dirname(os.path.realpath(src))
                found = []
                if not (d + '/').startswith(os.path.realpath(JTROOT) + '/'):
                    d = os.path.realpath(JTROOT)        # written by jtframe
                while not found:
                    found = sorted(f for f in os.listdir(d) if re.match(r'(LICEN[SC]E|COPYING)', f, re.I))
                    at, d = d, os.path.dirname(d)
                    if at == os.path.realpath(JTROOT) and not found:
                        die('no licence file for ' + src)
                rel = os.path.relpath(at, os.path.realpath(JTROOT))
                for f in found:
                    to = ('jtcores' if rel == '.' else re.sub(r'^modules/', '', rel).replace('/', '_')) + '_' + f
                    shutil.copyfile(os.path.join(at, f), os.path.join(out, to))
                    rows.append('%s\t%s' % (os.path.normpath(os.path.join(folder, name)), to))
        write(os.path.join(out, 'FILES'), 'The core and JTFRAME are under the GNU GPL, version 3 or later (jtcores_LICENSE). '
              'Parts by others keep their own\nlicence. sys/, de25/, tb/ and docs/ are the framework\'s: see ../LICENSE, '
              '../COPYING.GPL3 and each file\'s first lines.\n\n' + '\n'.join(rows) + '\n')
        self.lic = sorted(f for f in os.listdir(out) if f != 'FILES')

    def twice(self):
        """a module with two definitions: this happens when the framework gets a module that this target has its own copy of"""
        seen, qip = {}, os.path.join(self.out, 'de25')
        for q in ('de25.qip', 'files_de25.qip'):
            for e in qfiles.parse(os.path.join(qip, q), self.out):
                f = os.path.normpath(os.path.join(self.out, e.value))
                if not re.search(r'\.s?v$', f):
                    continue
                for name in re.findall(r'^\s*module\s+(\w+)', live(read(f), set(self.m) | BOARD), re.M):
                    if seen.setdefault(name, f) != f:
                        die('module %s is defined in %s and in %s' % (name, *(os.path.relpath(x, self.out) for x in (seen[name], f))))

    def declarations(self):
        """a net used before its declaration can become a 1-bit wire, see early()"""
        self.moved, folder = [], os.path.join(self.out, 'rtl')

        def include(name):
            f = os.path.join(folder, name)
            return read(f) if os.path.exists(f) else ''
        for name in sorted(self.names):
            if name.endswith('.vhd'):
                continue
            text = read(os.path.join(folder, name))
            new, moved = early(text, set(self.m) | BOARD, include)
            if moved:
                write(os.path.join(folder, name), new)
                self.moved += ['%s:%s' % (name, x) for x in moved]

    def rams(self):
        """Agilex 5 has no RAM with two write ports on two clocks, so each instance must say how its clocks relate"""
        self.ram_edits, self.writers, unknown = [], [], []
        folder = os.path.join(self.out, 'rtl')
        for name in sorted(os.listdir(folder)):
            if name.endswith('.vhd'):
                continue
            text = read(os.path.join(folder, name))
            new, done, bad = ram_clocks(text, set(self.m) | BOARD)
            if new != text:
                write(os.path.join(folder, name), new)
            self.ram_edits += ['%s:%s' % (name, x) for x in done]
            unknown += ['%s: %s' % (name, x) for x in bad]
            if not name.startswith('jtframe_dual'):     # their own parts
                self.writers += ['%s:%s' % (name, x) for x in two_writers(new, set(self.m) | BOARD)]
        if unknown:
            die('RAMs that both ports write, on clocks with two names. Each needs a DE25_CLK in the source, '
                'see "RAMs with two clocks" in NOTES.md:\n  ' + '\n  '.join(unknown))

    def active(self, text):
        """the text without comments and without what this project's macros leave out"""
        text = re.sub(r'(`(?:ifdef|ifndef|elsif)\s+\w+|`(?:else|endif)\b)', r'\n\1\n', re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S))
        out = qfiles.preprocess(text, set(self.m) | BOARD)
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
        # what the DE10-Nano build of target/mister has, for de25/tools/port-check.py
        rev = self.m['CORENAME'].lower()
        write(os.path.join(self.out, rev + '.qsf'),
              '# SPDX-License-Identifier: GPL-3.0-or-later\n# The macros and constraint files of the DE10-Nano build, for '
              'de25/tools/port-check.py to compare. Not a project that builds\n' +
              ''.join('set_global_assignment -name VERILOG_MACRO "%s=1"\n' % x for x in sorted(DE10_ONLY)) +
              '\n'.join(self.m10) + '\nset_global_assignment -name QIP_FILE files.qip\n')
        write(os.path.join(self.out, 'files.qip'), '# SPDX-License-Identifier: GPL-3.0-or-later\n' +
              ''.join('set_global_assignment -name SDC_FILE %s\n' % r for r, _ in disp))
        base = read(os.path.join(FW, 'de25', 'de10_revision')).splitlines()
        write(os.path.join(self.out, 'de25', 'de10_revision'),
              '\n'.join([x for x in base if x.startswith('#')] + [rev]) + '\n')
        names = {re.search(r'VERILOG_MACRO "(\w+)', x).group(1) for x in self.m10}
        write(os.path.join(self.out, 'de25', 'macro_disposition'), '# SPDX-License-Identifier: GPL-3.0-or-later\n' +
              '# The macros of the DE10-Nano build that this build does not set (de25/tools/port-check.py)\n' +
              ''.join('%s|not set|no HDL file reads it\n' % x for x in sorted(DE10_ONLY)) +
              ('JTFRAME_REGRESSION|not set|the capture for regression tests is in the MiSTer target alone\n'
               if 'JTFRAME_REGRESSION' in names else ''))
        # the turned picture only writes: without another user of the DDR port synthesis removes ddr_ll's read queues
        if 'MISTER_DE25_DDRAM_LL' in self.m and not DDR_READERS & set(self.m):
            write(os.path.join(self.out, 'de25', 'sdc_messages.allow'), '# SPDX-License-Identifier: GPL-3.0-or-later\n'
                  '# Timing messages looked at and accepted (de25/tools/sta-verdict.sh), one a line, whole\n'
                  '# only screen_rotate uses the DDR port and it never reads: synthesis removes both read queues\n' +
                  ''.join('de25_lw.sdc: ddr_ll FIFO %s has no entries; its read path is unbounded\n' % x for x in ('f_ar', 'f_rd')))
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
        if 'DE25_SEED' in self.m:       # the fitter's, for a core that misses timing by a few ps
            lines.append('set_global_assignment -name SEED %d\n' % int(self.m['DE25_SEED']))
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
        self.twice()

    def framework(self):
        for d in ('sys', 'de25', 'tb', 'docs'):
            shutil.copytree(os.path.join(FW, d), os.path.join(self.out, d),
                            ignore=shutil.ignore_patterns('__pycache__'))
        for f in ('COPYING.GPL3', 'LICENSE'):
            shutil.copyfile(os.path.join(FW, f), os.path.join(self.out, f))
        shutil.copyfile(os.path.join(HERE, 'syn', 'jtframe_ram_check.tcl'),
                        os.path.join(self.out, 'de25', 'jtframe_ram_check.tcl'))
        # the Template's own parts
        for f in ('de25/rtl/pll.sv', 'de25/files_de25.qip', 'de25/sdc_disposition', 'de25/de10_revision'):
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
            'jtframe    ' + self.go,
            'framework  ' + read(os.path.join(FW, 'COMMIT')).strip(), 'mode       ' +
            ('debug' if self.args.debug else 'release'), 'def        ' + (self.args.define or '-'),
            'undef      ' + (self.args.undef or '-'), 'clocks     ' + clocks, 'read-only  ' +
            (' '.join(self.ram_edits) or '-') + ' (second ports of RAMs, marked DE25_CLK(1))', 'moved      ' +
            (' '.join(self.moved) or '-') + ' (declarations, to before the first use)',
            'two-write  ' + (' '.join(self.writers) or '-') + ' (RAMs that both ports write: see "Risks" in NOTES.md)',
            'licences   ' + ' '.join(self.lic), 'submodules'] + mods +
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
