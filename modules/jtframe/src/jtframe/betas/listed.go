/* SPDX-License-Identifier: GPL-3.0-or-later */

package betas

import (
	"fmt"
	"os"
	"path/filepath"

	"gopkg.in/yaml.v2"
)

// IsListed tells whether the core is a beta for any target. Unlike IsBetaFor,
// it reports a list that is missing, broken or empty
func IsListed(core string) (bool, error) {
	fp := filepath.Join(os.Getenv("JTROOT"), ".beta.yaml")
	buf, e := os.ReadFile(fp)
	if e != nil {
		return false, e
	}
	listed := make(BetaCores)
	if e = yaml.Unmarshal(buf, listed); e != nil {
		return false, fmt.Errorf("%s: %w", fp, e)
	}
	if len(listed) == 0 {
		return false, fmt.Errorf("%s lists no core", fp)
	}
	_, found := listed[core]
	return found, nil
}
