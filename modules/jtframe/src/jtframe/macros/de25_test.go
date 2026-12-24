/* SPDX-License-Identifier: GPL-3.0-or-later */

package macros

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const mixed_def = `JTFRAME_ARX=1
[mist|sidi]
JTFRAME_ARX=2
[mister]
JTFRAME_ARX=5
ONLY_MISTER
[pocket]
ONLY_POCKET
[mister|sidi128]
BOTH=1
`

func write_file(t *testing.T, content string, path ...string) string {
	t.Helper()
	fname := filepath.Join(path...)
	if e := os.MkdirAll(filepath.Dir(fname), 0o755); e != nil {
		t.Fatal(e)
	}
	if e := os.WriteFile(fname, []byte(content), 0o644); e != nil {
		t.Fatal(e)
	}
	return fname
}

func parse_text(t *testing.T, content, target string) {
	t.Helper()
	fname := write_file(t, content, t.TempDir(), "macros.def")
	MakeFromMap(map[string]string{})
	if e := parse_def(fname, target); e != nil {
		t.Fatal(e)
	}
}

func Test_de25_takes_mister_sections(t *testing.T) {
	parse_text(t, mixed_def, "de25")
	if Get("JTFRAME_ARX") != "5" || !IsSet("ONLY_MISTER") || !IsSet("BOTH") {
		t.Fatal("de25 must read the mister sections")
	}
	if IsSet("ONLY_POCKET") {
		t.Fatal("de25 must not read other sections")
	}
}

func Test_de25_section_overrides_mister(t *testing.T) {
	text := mixed_def + "[de25]\nJTFRAME_ARX=7\n-ONLY_MISTER\n"
	parse_text(t, text, "de25")
	if Get("JTFRAME_ARX") != "7" || IsSet("ONLY_MISTER") {
		t.Fatal("a [de25] section must win over [mister]")
	}
	parse_text(t, text, "mister")
	if Get("JTFRAME_ARX") != "5" || !IsSet("ONLY_MISTER") {
		t.Fatal("mister must ignore the [de25] sections")
	}
}

func Test_de25_clocks_are_the_mister_ones(t *testing.T) {
	for _, pll := range []string{"5000", "6000", "6048", "6144", "6293", "6443", "6671", "7000", "7159"} {
		var mclk [2]int
		for k, target := range []string{"mister", "de25"} {
			MakeFromMap(map[string]string{"JTFRAME_PLL": "jtframe_pll" + pll})
			mclk[k] = must_clocks(t, target)
		}
		if mclk[0] != mclk[1] {
			t.Errorf("pll%s: mister %d Hz, de25 %d Hz", pll, mclk[0], mclk[1])
		}
	}
}

func Test_de25_refusals(t *testing.T) {
	root := t.TempDir()
	t.Setenv("JTROOT", root)
	MakeFromMap(map[string]string{})
	expect := func(core, target, want string) {
		t.Helper()
		e := check_de25(core, target)
		if want == "" && e != nil {
			t.Errorf("%s for %s: unexpected error %v", core, target, e)
		}
		if want != "" && (e == nil || !strings.Contains(e.Error(), want)) {
			t.Errorf("%s for %s: got %v, want an error with %q", core, target, e, want)
		}
	}
	expect("gng", "de25", "cannot tell") // no list: nothing is allowed
	expect("gng", "mister", "")
	write_file(t, "", root, ".beta.yaml")
	expect("gng", "de25", "cannot tell")
	write_file(t, "- [", root, ".beta.yaml")
	expect("gng", "de25", "cannot tell")
	write_file(t, "cps3: [ mister ]\nharier: [ pocket ]\n", root, ".beta.yaml")
	expect("cps3", "de25", "beta core")
	expect("harier", "de25", "beta core") // a beta for any target
	expect("cps3", "mister", "")
	expect("gng", "de25", "")
	Set("JTFRAME_PLL_TUNE", "")
	expect("gng", "de25", "JTFRAME_PLL_TUNE")
	expect("gng", "mister", "")
}

func Test_de25_has_no_analog_video(t *testing.T) {
	for target, want := range map[string]bool{"mister": true, "de25": false} {
		MakeFromMap(map[string]string{"JTFRAME_CRT480I": "", "JTFRAME_CRT480I_RING": "128"})
		remove_analog_only(target)
		if IsSet("JTFRAME_CRT480I") != want || IsSet("JTFRAME_CRT480I_RING") != want {
			t.Errorf("%s: CRT480I defined=%v, want %v", target, !want, want)
		}
	}
}
