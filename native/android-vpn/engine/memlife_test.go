// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"io"
	"runtime"
	"sync/atomic"
	"testing"
	"testing/synctest"
	"time"

	"github.com/metacubex/mihomo/config"
)

func TestShortConnectionHistory(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		for _, mode := range []string{"direct", "sealed", "group"} {
			p := &pilot{traffic: map[string]tally{}}
			if mode != "direct" {
				p.group = &relay{failed: new(atomic.Int32)}
			}
			p.request.Sealed = mode == "sealed"
			for i := range 2000 {
				p.traffic["closed"] = tally{down: 12 << 10}
				p.stalled()
				if i == 1997 {
					time.Sleep(29 * time.Second)
				}
			}
			if mode != "group" {
				if len(p.short) != 0 {
					t.Errorf("%s: retained %d unused timestamps", mode, len(p.short))
				}
				continue
			}
			if len(p.short) != 3 || !p.clipped() {
				t.Errorf("need just the newest three timestamps, have %d", len(p.short))
			}
			time.Sleep(2 * time.Second)
			p.stalled()
			if p.clipped() || len(p.short) != 2 {
				t.Fatal("only two connections in the last 30 seconds")
			}
			time.Sleep(29 * time.Second)
			p.stalled()
			if len(p.short) != 0 {
				t.Error("expired timestamps kept busy polling active")
			}
		}
	})
}

func TestIdleAfterUpload(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		localSignals(t)
		defer asleep.Store(asleep.Load())
		setScreen(false)
		p := &pilot{quiet: 1, traffic: map[string]tally{"closed": {up: 100}}}
		p.stalled()
		start := time.Now()
		if p.wait() || time.Since(start) != glanceAsleep {
			t.Fatalf("idle after last connection closed: next poll in %v", time.Since(start))
		}
	})
}

// Only channels created inside the bubble let its clock advance during wait.
func localSignals(t *testing.T) {
	for _, signal := range []*chan struct{}{&screenWake, &nudge, &stirred, &hung} {
		swap(t, signal, make(chan struct{}, 1))
	}
}

func TestAcceleratedWeek(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		localSignals(t)
		defer asleep.Store(asleep.Load())
		defer hanging.Store(hanging.Swap(0))
		old := changed.Swap(nil)
		defer func() {
			if last := changed.Swap(old); last != nil {
				last.end()
			}
		}()
		p := openRequest{}.pilot(io.Discard, &config.Config{}, nil, func(at int, rows []tested) report {
			return report{Now: at}
		})
		p.names = &ordered{gate: new(gate)}
		p.group, p.running = &relay{failed: new(atomic.Int32)}, true
		p.use(0)
		var running, most atomic.Int32
		var initial runtime.MemStats
		var baseline int
		const perDay = 24 * 20
		start := time.Now()
		for i := 1; i <= 7*perDay; i++ {
			setScreen(false)
			time.Sleep(time.Minute)
			setScreen(true)
			if p.wait() {
				t.Fatal("screen wake triggered a probe")
			}
			nudge <- struct{}{}
			if !p.wait() {
				t.Fatal("app open missed")
			}
			// Real list parsing and fallback selection, only the wire is simulated.
			p.request.Nodes = []map[string]any{
				{"type": "socks5", "server": "192.0.2.1", "port": float64(8000 + i)},
				{"type": "socks5", "server": "192.0.2.2", "port": float64(8000 + i)},
			}
			_, members, refused := p.request.prepare(-1)
			if len(refused) != 0 || len(members) != 2 {
				t.Fatal("list refused")
			}
			want := 1 - p.chosen
			for at, proxy := range members {
				members[at] = slow{Proxy: proxy, delay: 1, running: &running, most: &most}
			}
			p.members = members
			p.test = func(bool) int {
				if p.chosen == want {
					return 1
				}
				return 0
			}
			ok := p.check()
			synctest.Wait()
			for _, proxy := range members {
				proxy.Close()
			}
			if !ok || p.chosen != want || p.now.Now != want || running.Load() != 0 {
				t.Fatalf("failover %d did not finish", i)
			}
			p.traffic["closed"] = tally{down: 12 << 10}
			p.stalled()
			time.Sleep(time.Until(start.Add(time.Duration(i) * 3 * time.Minute)))
			p.stalled()
			if len(p.short) != 0 {
				t.Fatal("stale connection history after idle")
			}
			if i == 10 || i%perDay == 0 {
				synctest.Wait()
				runtime.GC()
				var mem runtime.MemStats
				runtime.ReadMemStats(&mem)
				count := runtime.NumGoroutine()
				t.Logf("cycles=%d heap=%d objects=%d goroutines=%d", i, mem.HeapAlloc, mem.HeapObjects, count)
				if i == 10 {
					initial, baseline = mem, count
				} else if mem.HeapAlloc > initial.HeapAlloc+(2<<20) || mem.HeapObjects > initial.HeapObjects+1000 || count > baseline+2 {
					t.Fatal("resources grew after warm-up")
				}
			}
		}
		if time.Since(start) != 7*24*time.Hour {
			t.Fatal("incomplete week")
		}
	})
}
