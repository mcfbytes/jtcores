#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""de25/tools/lint-a5.sh --strict on an exported project, then on a copy with each `ifdef, `else... on its own line.

usage: lint.py <project> <scratch folder>
The framework's lint only sees directives that start a line, and JTFRAME writes some in the middle of one."""
import os
import re
import shutil
import subprocess
import sys

DIRECTIVE = re.compile(r'(`(?:ifdef|ifndef|elsif)\s+\w+|`(?:else|endif)\b)')


def split(text):
    out = []
    for line in text.split('\n'):
        code, sep, note = line.partition('//')
        if DIRECTIVE.search(code) and not re.fullmatch(r'\s*' + DIRECTIVE.pattern + r'\s*', code):
            out.append(DIRECTIVE.sub(r'\n\1\n', code) + '\n' + sep + note)
        else:
            out.append(line)
    return '\n'.join(out)


def lint(prj):
    r = subprocess.run(['sh', 'de25/tools/lint-a5.sh', '--strict'], cwd=prj, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True)
    print('\n'.join(x for x in r.stdout.splitlines() if re.search(r'ERROR|lint-a5: (PASS|FAIL|\d)', x)))
    return r.returncode


prj, scratch = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
bad = lint(prj)
copy = os.path.join(scratch, os.path.basename(prj) + '-split')
shutil.rmtree(copy, ignore_errors=True)
shutil.copytree(prj, copy, ignore=shutil.ignore_patterns('output_files', '.git'))
n = 0
for f in os.listdir(os.path.join(copy, 'rtl')):
    if re.search(r'\.(s?v|vh|inc)$', f):
        p = os.path.join(copy, 'rtl', f)
        with open(p, encoding='utf-8', errors='surrogateescape', newline='') as fh:
            old = fh.read()
        new = split(old)
        n += new != old
        with open(p, 'w', encoding='utf-8', errors='surrogateescape', newline='') as fh:
            fh.write(new)
print('%d files with directives in the middle of a line' % n)
bad |= lint(copy)
shutil.rmtree(copy)
sys.exit(bad)
