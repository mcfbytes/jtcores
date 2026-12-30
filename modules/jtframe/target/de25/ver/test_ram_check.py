#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of syn/jtframe_ram_check.tcl, which stops a build whose two-port RAM became registers.

usage: test_ram_check.py            the tests
       test_ram_check.py FILE...    checks finished builds, each by its log or its <rev>.syn.rpt"""
import os
import sys
import tkinter
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, '..')
HEAD = '; Synthesis Status ; Successful ;\n'
LINE = '    Info (%s): RAM logic "%s" is uninferred due to %s File: /w/rtl/%s Line: 182\n'
TDP = 'sys_top|emu|u_game|u_bram_pal|u_ram|u_mem|g_one.u_tdp|mem'


def tcl(module=None):
    t = tkinter.Tcl()
    t.eval('proc puts args {}; proc exit args {}; set argv /nowhere')
    if module:      # as Quartus runs it
        t.eval('set log {}; set stopped 0; proc post_message args { lappend ::log $args }; '
               'proc qexit args { set ::stopped 1; error stop }; set quartus(args) {%s prj rev}' % module)
    try:
        t.eval('source {%s}' % os.path.join(TOP, 'syn', 'jtframe_ram_check.tcl'))
    except tkinter.TclError:
        if t.eval('set stopped') != '1':
            raise
    return t


class Check(unittest.TestCase):
    def lost(self, text):
        return tcl().tk.call('jtframe_ram_lost', text)

    def test_lost(self):
        got = self.lost(HEAD + 2 * (LINE % ('276012', TDP, 'too many ports', 'jtframe_de25_dual_ram.v')))
        self.assertEqual(len(got), 1)
        self.assertIn('276012 ' + TDP, str(got[0]))

    def test_other(self):
        self.assertFalse(self.lost(HEAD + LINE % ('276004', TDP, 'inappropriate RAM size', 'jtframe_de25_dual_ram.v') +
                                   LINE % ('276007', 'sys_top|ascal|pal1_mem', 'asynchronous read logic', 'ascal.vhd')))

    def test_allowed(self):
        """taitox's two mailboxes pass by their full names, and nothing like them"""
        end = '|u_mailbox|u_share|u_ram|u_mem|g_one.u_tdp|mem'
        def line(name):
            return HEAD + LINE % ('276012', name, 'too many ports', 'jtframe_de25_dual_ram.v')
        for inst in ('u_hawk', 'u_sup|u_syt'):
            name = 'sys_top|emu|u_game|u_game|u_snd|' + inst + end
            self.assertFalse(self.lost(line(name)))
            for other in (name + 'x', name[:-4], name.replace('u_snd', 'u_main'), 'x|' + name, name.replace('u_mailbox', 'u_pc060')):
                self.assertEqual(len(self.lost(line(other))), 1, other)

    def test_no_report(self):
        self.assertIn('no synthesis report', tcl().tk.call('jtframe_ram_check', '/nowhere/x.syn.rpt'))

    def test_flow(self):
        t = tcl('quartus_syn')      # there is no output_files/rev.syn.rpt here: it must stop
        self.assertEqual(t.eval('set stopped'), '1')
        self.assertEqual(tcl('quartus_fit').eval('set stopped'), '0')

    def test_in_the_project(self):
        with open(os.path.join(TOP, 'de25.qsf')) as fh:
            self.assertIn('POST_MODULE_SCRIPT_FILE "quartus_sh:de25/jtframe_ram_check.tcl"', fh.read())
        with open(os.path.join(TOP, 'export.py')) as fh:
            self.assertIn("os.path.join(self.out, 'de25', 'jtframe_ram_check.tcl')", fh.read())


if __name__ == '__main__':
    if len(sys.argv) > 1 and not sys.argv[1].startswith('-'):
        bad = 0
        for f in sys.argv[1:]:
            msg = str(tcl().tk.call('jtframe_ram_check', os.path.abspath(f)))
            bad |= bool(msg)
            print('%s: %s' % (f, msg or 'ok'))
        sys.exit(bad)
    unittest.main()
