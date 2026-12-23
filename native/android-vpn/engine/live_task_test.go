// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"testing"
	"time"

	C "github.com/metacubex/mihomo/constant"
)

// The choice by task with real servers of a public list. Only with PWB_TASK, a file with a list of outbounds.
func TestRealTask(t *testing.T) {
	path := os.Getenv("PWB_TASK")
	if path == "" {
		t.Skip("no list of servers")
	}
	var nodes []map[string]any
	body, _ := os.ReadFile(path)
	if err := json.Unmarshal(body, &nodes); err != nil {
		t.Fatal(err)
	}
	swap(t, &stunServers, []string{"stun.cloudflare.com:3478", "stun.l.google.com:19302"}) // empty in the other tests
	r := openRequest{Nodes: nodes, Pick: -1, Everything: true}
	r.install()
	_, proxies, _ := r.prepare(-1)
	rows := surveyed(context.Background(), surveyPace(false, false, nodeTimeout), proxies, func(int) string { return testURL }, 24, func([]tested) {})
	living := []int{}
	for _, row := range rows {
		if row.delay > 0 {
			living = append(living, row.at)
		}
	}
	fmt.Println("asked", len(rows), "living", len(living))
	living = living[:min(len(living), 20)]
	for _, task := range []string{"video", "calls", "games"} {
		r.Task = task
		began := time.Now()
		_, kbps, udp, spread, loss, matched := r.evaluateTask(context.Background(), proxies, living, nil)
		fmt.Printf("%s matched=%v %.1f s kbps=%v udp=%v spread=%v loss=%v\n", task, matched, time.Since(began).Seconds(), kbps, udp, spread, loss)
	}
	udp, fast := 0, 0
	for _, at := range living {
		var p C.Proxy = proxies[at]
		began := time.Now()
		ctx, cancel := context.WithTimeout(context.Background(), 6*time.Second)
		k := measureTaskVideo(ctx, via(p))
		cancel()
		ctx, cancel = context.WithTimeout(context.Background(), 4*time.Second)
		u := measureTaskUDPLoss(ctx, p, stunServers)
		cancel()
		if k >= taskVideoMinKbps {
			fast++
		}
		if u.DelayMs > 0 {
			udp++
		}
		fmt.Printf("  %d %v udp=%v kbps=%d stun=%+v %.1fs\n", at, nodes[at]["type"], p.SupportUDP(), k, u, time.Since(began).Seconds())
	}
	fmt.Println("alone: fast", fast, "udp", udp, "of", len(living))
}
