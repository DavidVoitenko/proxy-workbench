// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"io"
	"os"
	"runtime"
	"strconv"
	"sync/atomic"
	"syscall"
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

func TestIdleCPUAfterDisconnect(t *testing.T) {
	localSignals(t)
	defer asleep.Store(asleep.Load())
	setScreen(false)
	p := &pilot{traffic: map[string]tally{"closed": {down: 12 << 10}}}
	p.stalled()
	if len(p.short) != 0 {
		t.Fatal("no server to probe after the connection closed")
	}
	// CPU time needs a real observation window. Only assert the wake reason.
	cpu := func() time.Duration {
		var usage syscall.Rusage
		if err := syscall.Getrusage(syscall.RUSAGE_SELF, &usage); err != nil {
			t.Fatal(err)
		}
		return time.Duration(usage.Utime.Nano() + usage.Stime.Nano())
	}
	start, before := time.Now(), cpu()
	open := time.AfterFunc(time.Second, func() { nudge <- struct{}{} })
	defer open.Stop()
	if !p.wait() {
		t.Fatal("idle engine polled before the app opened")
	}
	elapsed := time.Since(start)
	t.Logf("idle_cpu_percent=%.3f elapsed=%v", 100*float64(cpu()-before)/float64(elapsed), elapsed)
}

func TestIdleWhenAllServersLost(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		localSignals(t)
		defer asleep.Store(asleep.Load())
		setScreen(false)
		p := openRequest{}.pilot(io.Discard, &config.Config{}, nil, func(at int, rows []tested) report {
			return report{Now: at}
		})
		p.names = &ordered{gate: new(gate)}
		p.group = &relay{failed: new(atomic.Int32)}
		p.chosen, p.doubt = 0, "offline"
		p.busy, p.stuck, p.quiet = true, true, 1
		p.traffic["closed"] = tally{down: 12 << 10}
		p.short = []time.Time{time.Now()}
		p.lost(p.names)
		start := time.Now()
		if p.wait() || time.Since(start) != glanceAsleep || len(p.traffic)+len(p.short) != 0 {
			t.Fatalf("kept polling a lost server after %v", time.Since(start))
		}
	})
}

// Only channels created inside the bubble let its clock advance during wait.
func localSignals(t *testing.T) {
	for _, signal := range []*chan struct{}{&screenWake, &nudge, &stirred, &hung} {
		swap(t, signal, make(chan struct{}, 1))
	}
}

// The engine has no database or log of its own. Count any files it leaves behind.
func engineResources(t *testing.T, cycle int) (runtime.MemStats, int, int, int) {
	t.Helper()
	if files, err := os.ReadDir("."); err != nil || len(files) != 0 {
		t.Fatal("engine left files", len(files), err)
	}
	dir := "/proc/self/fd"
	if runtime.GOOS == "darwin" {
		dir = "/dev/fd"
	}
	fds, err := os.ReadDir(dir)
	if err != nil {
		t.Fatal(err)
	}
	open, sockets := 0, 0
	for _, entry := range fds {
		fd, err := strconv.Atoi(entry.Name())
		var info syscall.Stat_t
		if err == nil && syscall.Fstat(fd, &info) == nil { // the directory itself is already closed
			open++
			if info.Mode&syscall.S_IFMT == syscall.S_IFSOCK {
				sockets++
			}
		}
	}
	var usage syscall.Rusage
	if err := syscall.Getrusage(syscall.RUSAGE_SELF, &usage); err != nil {
		t.Fatal(err)
	}
	peak := usage.Maxrss
	if runtime.GOOS == "darwin" {
		peak /= 1024
	}
	runtime.GC()
	var mem runtime.MemStats
	runtime.ReadMemStats(&mem)
	count := runtime.NumGoroutine()
	t.Logf("cycles=%d heap=%d objects=%d goroutines=%d peak_rss_kib=%d files=%d sockets=%d",
		cycle, mem.HeapAlloc, mem.HeapObjects, count, peak, open, sockets)
	return mem, count, open, sockets
}

func TestAcceleratedWeek(t *testing.T) {
	t.Chdir(t.TempDir())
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
		var baseline, files, sockets int
		const perDay = 24 * 20
		start := time.Now()
		for i := 1; i <= 7*perDay; i++ {
			setScreen(false)
			dark := time.Now()
			time.AfterFunc(time.Minute, func() { setScreen(true) })
			if p.wait() || time.Since(dark) != time.Minute {
				t.Fatal("unexpected poll or missed screen wake")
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
				for _, proxy := range members {
					proxy.Close()
				}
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
				mem, count, open, connected := engineResources(t, i)
				if i == 10 {
					initial, baseline, files, sockets = mem, count, open, connected
				} else if mem.HeapAlloc > initial.HeapAlloc+(2<<20) || mem.HeapObjects > initial.HeapObjects+1000 ||
					count > baseline+2 || open > files || connected > sockets {
					t.Fatal("resources grew after warm-up")
				}
			}
		}
		if time.Since(start) != 7*24*time.Hour {
			t.Fatal("incomplete week")
		}
	})
}
