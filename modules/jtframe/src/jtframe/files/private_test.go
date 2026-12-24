/* SPDX-License-Identifier: GPL-3.0-or-later */

package files

import "testing"

func Test_check_private(t *testing.T) {
	for _, tc := range []struct {
		target, alias string
		refused       bool
	}{
		{"de25", "jt539", true},
		{"de25", "jt539/hdl", true},
		{"de25", "jt51", false},
		{"mister", "jt539", false},
	} {
		if got := check_private(tc.target, tc.alias) != nil; got != tc.refused {
			t.Errorf("%s with %s: refused=%v, want %v", tc.alias, tc.target, got, tc.refused)
		}
	}
}
