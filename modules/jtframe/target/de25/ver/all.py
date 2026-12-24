#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exports cores and runs the checks that need no Quartus on each: port-check.py, the lint, and the elaboration of the
real top with the check of the RAMs' clocks (ver/top/run.py --elab).

usage: all.py <scratch folder> [--baseline <a project's de25 folder>] [--no-elab] [--table FILE] [core...]
Default: every core with a configuration. Results are kept in <scratch>/results.json; a later run with some core names
replaces those alone. --baseline names a project in which de25/tools/fetch-baseline.sh has run, for the lint."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORES = os.environ['CORES']


def run(args, cwd=None):
    r = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return r.returncode, r.stdout


def summary(log, prj):
    """the first lines that say what is wrong"""
    x = [y.strip().replace(prj + '/', '') for y in log.splitlines()]
    bad = [y for y in x if re.search(r'FAIL|[Ee]rror|sorry|Unable|unsupported', y)] or x[-3:]
    return '; '.join(bad[:6])[:900]


def check(core, a):
    prj, py = os.path.join(a.scratch, 'prj', core), sys.executable
    code, log = run([py, os.path.join(HERE, '..', 'export.py'), core, '-o', prj])
    if code:
        m = re.search(r'^(target de25 refuses.*?)(?: while parsing.*)?$', log, re.M)
        return {'export': m.group(1) if m else re.sub(r'\s*\n\s*', ' ', log.strip())[-600:]}
    out = {'export': 'ok'}
    with open(os.path.join(prj, 'EXPORT')) as fh:
        out['clocks'] = re.search(r'^clocks\s+(.*)$', fh.read(), re.M).group(1)
    qsf = [f for f in os.listdir(prj) if f.endswith('_DE25.qsf')][0]
    with open(os.path.join(prj, qsf)) as fh:
        out['macros'] = dict(re.findall(r'^set_global_assignment -name VERILOG_MACRO "(\w+)=?(.*)"', fh.read(), re.M))
    with open(os.path.join(prj, 'de25', 'sdc_disposition')) as fh:
        out['sdc'] = [x.split('|')[0] for x in fh if '|dropped|' in x and x[0] != '#']
    code, log = run([py, '-I', 'de25/tools/port-check.py', '--pre', qsf[:-4]], prj)
    out['port-check'] = 'ok' if not code else '; '.join(x for x in log.splitlines() if ': info' not in x)[:600]
    if a.baseline:
        shutil.copyfile(os.path.join(a.baseline, 'baseline_hps.tcl'), os.path.join(prj, 'de25', 'baseline_hps.tcl'))
        os.symlink(os.path.join(os.path.abspath(a.baseline), 'baseline'), os.path.join(prj, 'de25', 'baseline'))
        code, log = run([py, os.path.join(HERE, 'lint.py'), prj, os.path.join(a.scratch, 'lint')])
        out['lint'] = 'ok' if not code else '; '.join(sorted({x.strip() for x in log.splitlines() if ' ERROR ' in x}))[:600]
    if not a.no_elab:
        sim = os.path.join(a.scratch, 'sim', core)
        code, log = run([py, os.path.join(HERE, 'top', 'run.py'), prj, '--elab', '--no-scaler', '--out', sim, '--ascal',
                         os.path.join(a.scratch, 'ascal_nl.v')])
        out['elab'] = 'ok' if not code else summary(log, prj)
        g = re.search(r'(\d+) M20K at most', log)
        out['m20k'] = int(g.group(1)) if g else None
        shutil.rmtree(sim, ignore_errors=True)
    shutil.rmtree(prj, ignore_errors=True)
    return out


def table(res):
    out = ['| core | base clock, MHz | SDRAM, MHz | uses | export | port-check | lint | elaboration and RAM clocks | M20K in the core\'s arrays, at most |',
           '|---|---|---|---|---|---|---|---|---|']
    note = []
    for core, r in sorted(res.items()):
        if r['export'] != 'ok':
            note.append('- %s: %s' % (core, r['export']))
            continue
        c, m = r['clocks'].split(), r['macros']
        uses = [t for k, t in (('JTFRAME_VERTICAL', 'vertical'), ('JTFRAME_MR_DDRLOAD', 'DDR load'),
                               ('JTFRAME_LF_BUFFER', 'line frame buffer'), ('JTFRAME_MR_GAME_DDR', 'game in DDR'),
                               ('JTFRAME_SDRAM_CACHE', 'burst SDRAM')) if k in m]
        cell = []
        for k in ('port-check', 'lint', 'elab'):
            v = r.get(k, 'not run')
            cell.append(v if v in ('ok', 'not run') else 'no')
            if cell[-1] == 'no':
                note.append('- %s, %s: %s' % (core, k, v))
        out.append('| %s | %.2f | %.2f | %s | ok | %s | %s |' % (core, float(c[0]), float(c[3].split('@')[0]),
                                                            ', '.join(uses) or '-', ' | '.join(cell), r.get('m20k') or '-'))
    return '\n'.join(out + [''] + note) + '\n'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('scratch')
    p.add_argument('core', nargs='*')
    p.add_argument('--baseline')
    p.add_argument('--no-elab', action='store_true')
    p.add_argument('--table')
    a = p.parse_args()
    a.scratch = os.path.abspath(a.scratch)
    os.makedirs(os.path.join(a.scratch, 'lint'), exist_ok=True)
    store = os.path.join(a.scratch, 'results.json')
    res = {}
    if os.path.exists(store):
        with open(store) as fh:
            res = json.load(fh)
    cores = a.core or sorted(c for c in os.listdir(CORES) if os.path.exists(os.path.join(CORES, c, 'cfg', 'macros.def')))
    for c in cores:
        res[c] = check(c, a)
        with open(store, 'w') as fh:
            json.dump(res, fh, indent=1)
        print('%-8s %s' % (c, '  '.join('%s: %s' % (k, res[c][k]) for k in ('export', 'port-check', 'lint', 'elab') if k in res[c])), flush=True)
    if a.table:
        with open(a.table, 'w') as fh:
            fh.write(table(res))
    done = [r for r in res.values() if r['export'] == 'ok']
    good = [r for r in done if all(r.get(k) in ('ok', None) for k in ('port-check', 'lint', 'elab'))]
    print('%d cores: %d exported, %d of them pass' % (len(res), len(done), len(good)))
    sys.exit(len(good) != len(done))


if __name__ == '__main__':
    main()
