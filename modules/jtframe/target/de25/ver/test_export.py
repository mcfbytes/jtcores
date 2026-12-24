#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of export.py's reading of RAMs with two clocks and moving of declarations. usage: test_export.py"""
import os
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import export  # noqa: E402

DE25 = {'MISTER_DE25'}


def ram(params, clk0, clk1, we1, module='jtframe_dual_ram', name='u_ram'):
    return '%s %s %s(\n    .clk0 ( %s ),\n    .we0(we[0]),\n    .clk1 ( %s ), // .clk1(x)\n    .we1 ( %s )\n);\n' % (
        module, params, name, clk0, clk1, we1)


class Ram(unittest.TestCase):
    def check(self, text, done, unknown, macros=DE25):
        new, d, u = export.ram_clocks(text, macros)
        self.assertEqual((d, len(u)), (done, unknown))
        return new

    def test_one_clock(self):
        t = ram('#(.AW(4))', 'clk', 'clk', 'we')
        self.assertEqual(self.check(t, [], 0), t)

    def test_reader(self):
        for we in ("1'b0", "2'b0", "4'h0", '0', '', ' '):
            new = self.check(ram('#(.AW(A-(2*3)),.F("a(b.hex"[0:0]))', 'clk24', 'clk', we), ['u_ram'], 0)
            self.assertIn('#(.DE25_CLK(1),.AW(A-(2*3))', new)
        self.assertIn('jtframe_dual_ram16 #(.DE25_CLK(1))  u_ram(', self.check(
            ram('', 'clk24', 'clk', "2'b0", 'jtframe_dual_ram16'), ['u_ram'], 0))

    def test_two_writers(self):
        self.check(ram('#(.AW(4))', 'clk24', 'clk', 'we'), [], 1)
        self.check(ram('#(.DE25_CLK(2),.AW(4))', 'clk24', 'clk', 'we'), [], 0)
        self.check(ram('#(4)', 'clk24', 'clk', "1'b0"), [], 1)

    def test_unreadable(self):
        self.check('jtframe_dual_ram u_r(.clk0(a),.clk1(b),.we1(w)\n', [], 1)
        self.check('module jtframe_dual_ram(input clk0);\n', [], 0)

    def test_conditions(self):
        t = '`ifdef MISTER_DE25\n%s`else\n%s`endif\n' % (ram('#(.DE25_CLK(3))', 'a', 'b', 'we'), ram('', 'a', 'b', 'we'))
        self.check(t, [], 0)
        self.check(t, [], 1, set())
        t = ('`ifdef MISTER_DE25\njtframe_dual_ram #(.DE25_CLK(2)) u_r(\n`else\njtframe_dual_ram u_r(\n`endif\n'
             '.clk0(a),.clk1(b),.we1(w)\n);\n')
        self.check(t, [], 0)
        self.check('`ifndef X `ifdef Y %s`elsif MISTER_DE25 %s`endif `endif\n' % (
            ram('', 'a', 'b', 'we'), ram('', 'a', 'b', "1'b0", name='u_y')), ['u_y'], 0)
        self.check('/* ' + ram('', 'a', 'b', 'we') + '*/\n', [], 0)

    def test_other_ports(self):
        self.check('jtframe_dual_nvram16 #(.AW(9)) u_n(.clk0(a),.clk1(b),.we1b(1\'d0),.sel_b(s));', ['u_n'], 0)
        self.check('jtframe_sys6809_dma #(.RAM_AW(9)) u_c(.clk(a),.dma_clk(b),.dma_we(w));', [], 1)


class Writers(unittest.TestCase):
    def test_list(self):
        t = ram('', 'clk', 'clk', 'we', name='u_a') + ram('', 'clk', 'clk', "1'b0", name='u_b') + ram(
            '#(.DE25_CLK(2))', 'a', 'b', 'we', name='u_c') + '// ' + ram('', 'c', 'c', 'we', name='u_d').replace('\n', ' ')
        self.assertEqual(export.two_writers(t, DE25), ['u_a', 'u_c'])


class Early(unittest.TestCase):
    def check(self, text, want, moved, files=()):
        new, m = export.early(text, DE25, dict(files).get)
        self.assertEqual((' '.join(new.split()), m), (' '.join(want.split()), moved))

    def test_wire(self):
        self.check('module a(input x);\nassign y = b[1] & x;\nwire signed [3:0] b = x ? 1 : 2, c; // b\nendmodule',
                   'module a(input x); wire signed [3:0] b, c; assign y = b[1] & x; assign b = x ? 1 : 2; // b endmodule', ['b'])

    def test_reg(self):
        self.check('module a;\nassign y = r;\nreg [1:0] r=0, m[0:3];\nendmodule',
                   'module a; reg [1:0] r=0, m[0:3]; assign y = r; endmodule', ['r'])

    def test_constant_first(self):
        self.check('module a;\nlocalparam W=3;\nassign y = r;\nreg [W-1:0] r;\nendmodule',
                   'module a; localparam W=3; reg [W-1:0] r; assign y = r; endmodule', ['r'])
        with self.assertRaises(SystemExit):
            self.check('module a;\nassign y = r;\nlocalparam W=3;\nreg [W-1:0] r;\nendmodule', '', [])

    def test_constant(self):
        self.check('module a;\nwire [W:0] r;\nlocalparam W=3;\nendmodule', 'module a; localparam W=3; wire [W:0] r; endmodule', ['W'])

    def test_untouched(self):
        for t in ('module a; wire b; assign y = b; endmodule', 'module a; x u_x(.b(1)); wire b; endmodule',
                  'module a; // b\nwire b; endmodule', 'module a; `ifdef NO\nassign y = b;\n`endif\nwire b; endmodule',
                  'module a; function logic f(input b); f=b; endfunction endmodule', 'module a(b); output reg b; endmodule',
                  'module a; typedef enum logic [1:0] {Q, R} t; endmodule', 'module a; assign y=c; endmodule module b; wire c; endmodule'):
            self.check(t, t, [])

    def test_include(self):
        self.check('module a;\n`include "u.vh"\nwire [4:0] j;\nendmodule', 'module a; wire [4:0] j; `include "u.vh" endmodule', ['j'],
                   {'u.vh': 'assign j = 1; // k\n'})
        self.check('module a import p::*;\n#(parameter W=1)(input x);\nassign y=c;\nlogic c;\nendmodule',
                   'module a import p::*; #(parameter W=1)(input x); logic c; assign y=c; endmodule', ['c'])

    def test_block(self):
        self.check('module a; generate if(1) begin : g\nassign y=c; reg c; end endgenerate endmodule',
                   'module a; generate if(1) begin : g reg c; assign y=c; end endgenerate endmodule', ['c'])


if __name__ == '__main__':
    unittest.main()
