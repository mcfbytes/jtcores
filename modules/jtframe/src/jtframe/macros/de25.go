/* SPDX-License-Identifier: GPL-3.0-or-later */

package macros

import (
	"fmt"
	"path/filepath"

	"jotego/jtframe/betas"
)

const de25 = "de25" // Terasic DE25-Nano, an Agilex 5 board that follows MiSTer

// is_mister_like tells whether the target takes MiSTer's definitions
func is_mister_like(target string) bool {
	return target == "mister" || target == de25
}

// match_section compares a [section] name of a .def file with the target.
// de25 also takes the mister sections. A later [de25] section overrides them
func match_section(section, target string) (bool, error) {
	found, e := filepath.Match(section, target)
	if found || e != nil || target != de25 {
		return found, e
	}
	return filepath.Match(section, "mister")
}

// check_de25 refuses the cores that cannot be released for the DE25-Nano
func check_de25(core, target string) error {
	if target != de25 {
		return nil
	}
	beta, e := betas.IsListed(core)
	if e != nil {
		return fmt.Errorf("target de25 refuses %s: cannot tell whether it is a beta core: %w", core, e)
	}
	if beta {
		return fmt.Errorf("target de25 refuses %s: it is a beta core, listed in .beta.yaml", core)
	}
	if IsSet("JTFRAME_PLL_TUNE") {
		return fmt.Errorf("target de25 refuses JTFRAME_PLL_TUNE: the core's PLL has fixed clocks")
	}
	return nil
}

// remove_analog_only drops what only feeds the analog video output, which the board does not have
func remove_analog_only(target string) {
	if target == de25 {
		Remove("JTFRAME_CRT480I", "JTFRAME_CRT480I_RING")
	}
}
