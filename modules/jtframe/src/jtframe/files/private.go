/* SPDX-License-Identifier: GPL-3.0-or-later */

package files

import (
	"fmt"
	"slices"
	"strings"
)

// submodules whose repository is not public
var private_modules = []string{"jt539"}

// check_private refuses private modules for the DE25-Nano, also when they are
// checked out: its releases must come with their complete source
func check_private(target, path_alias string) error {
	if target != "de25" {
		return nil
	}
	name, _, _ := strings.Cut(path_alias, "/")
	if !slices.Contains(private_modules, name) {
		return nil
	}
	return fmt.Errorf("target de25 refuses this core: it needs the private repository %s", name)
}
