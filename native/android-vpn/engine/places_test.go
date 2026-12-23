// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"fmt"
	"testing"
	"time"
)

func TestCheckShowsTheCountryBehindAServer(t *testing.T) {
	origin(t)
	swap(t, &nodeTimeout, 2*time.Second)
	asked := tracer(t, true, "loc=NL\nwarp=off")
	list, roads := lines(t, 2)
	roads[1].mode.Store(mute)
	reports, result := checked(t, openRequest{Nodes: list, Pick: -1, Whole: true, Places: true})
	if last := reports[len(reports)-1]; result != '+' || fmt.Sprint(last.Places) != "map[0:NL]" || asked.Load() != 1 {
		t.Fatal(string(result), asked.Load(), reports)
	}
	for _, r := range reports {
		for _, row := range r.Rows {
			if row[1] > 0 && r.Places[row[0]] == "" {
				t.Fatal("an answer came without its country", r)
			}
		}
	}
	// A service that hides the country leaves it unknown, and nobody asks without a reason.
	tracer(t, true, "warp=plus\nloc=NL")
	if reports, result = checked(t, openRequest{Nodes: list[:1], Pick: -1, Places: true}); result != '+' || len(reports[len(reports)-1].Places) != 0 {
		t.Fatal(string(result), reports)
	}
	asked = tracer(t, true, "loc=NL")
	if reports, _ = checked(t, openRequest{Nodes: list[:1], Pick: -1}); asked.Load() != 0 || len(reports[len(reports)-1].Places) != 0 {
		t.Fatal("asked without a reason", reports)
	}
}
