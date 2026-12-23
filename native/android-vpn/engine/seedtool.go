//go:build !android

// SPDX-License-Identifier: GPL-3.0-only
// Only for release/seeds.py on the computer that builds the app: which servers of the lists answer now. The core of the
// phone does not contain this file.

package main

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"time"

	"github.com/metacubex/mihomo/log"
)

const seedFlag = "--alive"

// init runs before main and before the tests, and does nothing without the flag.
func init() {
	if len(os.Args) == 2 && os.Args[1] == seedFlag {
		log.SetLevel(log.SILENT)
		if aliveNodes(os.Stdin, os.Stdout, 10*time.Minute) != nil {
			os.Exit(1)
		}
		os.Exit(0)
	}
}

// aliveNodes reads a list of nodes and writes the positions and milliseconds of those that have opened a page.
func aliveNodes(from io.Reader, to io.Writer, limit time.Duration) error {
	var r openRequest
	if err := json.NewDecoder(from).Decode(&r.Nodes); err != nil {
		return err
	}
	r.Pick = -1
	r.install()
	_, proxies, _ := r.prepare(-1)
	ctx, cancel := context.WithTimeout(context.Background(), limit)
	defer cancel()
	found := [][2]int{}
	for _, row := range surveyed(ctx, pace{32, 64, nodeTimeout}, proxies, func(int) string { return testURL }, 0, func([]tested) {}) {
		if row.delay > 0 {
			found = append(found, [2]int{row.at, row.delay})
		}
	}
	return json.NewEncoder(to).Encode(found)
}
