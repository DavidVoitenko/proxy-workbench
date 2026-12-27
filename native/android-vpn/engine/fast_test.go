// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bufio"
	"bytes"
	"context"
	"net"
	"os"
	"runtime/debug"
	"sync"
	"syscall"
	"testing"
	"time"

	"github.com/metacubex/mihomo/component/keepalive"
)

func TestConfigureRuntimeSetsLimits(t *testing.T) {
	t.Setenv("GOGC", "")
	t.Setenv("GOMEMLIMIT", "")
	oldGC := debug.SetGCPercent(100)
	oldLimit := debug.SetMemoryLimit(1 << 40)
	oldKeep := keepalive.DisableKeepAlive()
	defer func() {
		debug.SetGCPercent(oldGC)
		debug.SetMemoryLimit(oldLimit)
		keepalive.SetDisableKeepAlive(oldKeep)
	}()

	info, _ := os.ReadFile("/proc/meminfo")
	percent, limit := lean(string(info))
	configureRuntime()
	if got := debug.SetGCPercent(-1); got != percent {
		t.Fatalf("GCPercent = %d, want %d", got, percent)
	}
	if got := debug.SetMemoryLimit(-1); got != limit {
		t.Fatalf("MemoryLimit = %d, want %d", got, limit)
	}
	if !keepalive.DisableKeepAlive() {
		t.Fatalf("DisableKeepAlive = false, want true")
	}

	// Explicit env vars must not be overridden.
	t.Setenv("GOGC", "200")
	t.Setenv("GOMEMLIMIT", "128MiB")
	debug.SetGCPercent(200)
	debug.SetMemoryLimit(128 << 20)
	configureRuntime()
	if got := debug.SetGCPercent(-1); got != 200 {
		t.Fatalf("GCPercent overrode env: got %d, want 200", got)
	}
	if got := debug.SetMemoryLimit(-1); got != 128<<20 {
		t.Fatalf("MemoryLimit overrode env: got %d, want %d", got, 128<<20)
	}
}

func TestPilotAsleepBacksOffAndWakesImmediately(t *testing.T) {
	oldGlance, oldAsleep := glance, glanceAsleep
	oldState := asleep.Load()
	glance, glanceAsleep = 15*time.Millisecond, 250*time.Millisecond
	setScreen(false)
	defer func() {
		glance, glanceAsleep = oldGlance, oldAsleep
		setScreen(!oldState)
	}()

	p := &pilot{
		exits:  make(chan located, 1),
		rings:  make(chan rung, 1),
		proofs: make(chan finding, 1),
	}

	// While asleep, wait() must not return after the awake glance interval (15ms).
	start := time.Now()
	done := make(chan bool, 1)
	go func() { done <- p.wait() }()
	select {
	case <-done:
		t.Fatalf("pilot.wait returned after %v while asleep (want backoff toward %v)", time.Since(start), glanceAsleep)
	case <-time.After(60 * time.Millisecond):
	}

	// A call goes on with a dark screen: while bytes come and go, a silence is noticed as soon as with a bright one.
	for _, talking := range []*pilot{{busy: true}, {quiet: 1}} {
		talking.exits, talking.rings, talking.proofs = p.exits, p.rings, p.proofs
		began := time.Now()
		if talking.wait(); time.Since(began) > 150*time.Millisecond {
			t.Fatalf("a silence during a call waits for %v", time.Since(began))
		}
	}

	// Sending 'Z' through watchParent wakes wait() immediately and switches back to awake mode.
	fds, err := syscall.Socketpair(syscall.AF_UNIX, syscall.SOCK_STREAM, 0)
	if err != nil {
		t.Fatal(err)
	}
	sf, cf := os.NewFile(uintptr(fds[0]), "srv"), os.NewFile(uintptr(fds[1]), "cli")
	sc, err := net.FileConn(sf)
	_ = sf.Close()
	if err != nil {
		_ = cf.Close()
		t.Fatal(err)
	}
	cc, err := net.FileConn(cf)
	_ = cf.Close()
	if err != nil {
		_ = sc.Close()
		t.Fatal(err)
	}
	server, client := sc.(*net.UnixConn), cc.(*net.UnixConn)
	defer server.Close()
	defer client.Close()

	var wg sync.WaitGroup
	wg.Add(1)
	go func() {
		defer wg.Done()
		watchParent(server, nil, nil)
	}()

	wakeAt := time.Now()
	if _, err := client.Write([]byte{'Z'}); err != nil {
		t.Fatal(err)
	}
	select {
	case asked := <-done:
		if asked {
			t.Fatalf("screen wake should not force an immediate asked=true probe")
		}
		if elapsed := time.Since(wakeAt); elapsed > 60*time.Millisecond {
			t.Fatalf("pilot.wait took %v to wake on 'Z'", elapsed)
		}
	case <-time.After(150 * time.Millisecond):
		t.Fatalf("pilot.wait did not wake on 'Z'")
	}
	if asleep.Load() {
		t.Fatalf("asleep still true after 'Z'")
	}

	// Sending 'z' puts the pilot back to sleep.
	if _, err := client.Write([]byte{'z'}); err != nil {
		t.Fatal(err)
	}
	deadline := time.Now().Add(100 * time.Millisecond)
	for !asleep.Load() && time.Now().Before(deadline) {
		time.Sleep(2 * time.Millisecond)
	}
	if !asleep.Load() {
		t.Fatalf("asleep still false after 'z'")
	}
	_ = client.Close()
	wg.Wait()
}

func TestStalledReusesTrafficMap(t *testing.T) {
	p := &pilot{}
	_ = p.stalled()
	_ = p.stalled()
	allocs := testing.AllocsPerRun(20, func() {
		_ = p.stalled()
	})
	if allocs != 0 {
		t.Fatalf("stalled() allocated %.2f times per run when idle, want 0", allocs)
	}
}

func TestFlowReplaceableAfterFirstReply(t *testing.T) {
	a, b := net.Pipe()
	defer a.Close()
	defer b.Close()

	f := &flow{
		conn:  a,
		steps: []step{{}},
		learn: func(int) {}, proven: func(int) {}, forget: func() {},
	}
	f.ctx, f.cancel = context.WithCancel(context.Background())
	defer f.cancel()

	var iface any = f
	up, ok := iface.(interface{ Upstream() any })
	if !ok || up.Upstream() != a {
		t.Fatalf("flow must implement Upstream() returning underlying conn")
	}
	rr, okR := iface.(interface{ ReaderReplaceable() bool })
	wr, okW := iface.(interface{ WriterReplaceable() bool })
	if !okR || !okW {
		t.Fatalf("flow must implement ReaderReplaceable() and WriterReplaceable()")
	}
	if rr.ReaderReplaceable() || wr.WriterReplaceable() {
		t.Fatalf("flow must not be replaceable before first reply")
	}

	// Send first flight and receive reply to transition to relaying.
	go func() {
		buf := make([]byte, 32)
		_, _ = b.Read(buf)
		_, _ = b.Write([]byte("OK"))
		_, _ = b.Read(buf)
		_, _ = b.Write([]byte("NEXT"))
	}()
	if _, err := f.Write([]byte("PING")); err != nil {
		t.Fatal(err)
	}
	reply := make([]byte, 16)
	n, err := f.Read(reply)
	if err != nil || string(reply[:n]) != "OK" {
		t.Fatalf("first read = %q, %v", reply[:n], err)
	}
	if !rr.ReaderReplaceable() || !wr.WriterReplaceable() {
		t.Fatalf("flow must be replaceable after entering relaying state")
	}
	if _, err := f.Write([]byte("MORE")); err != nil {
		t.Fatal(err)
	}
	n, err = f.Read(reply)
	if err != nil || string(reply[:n]) != "NEXT" {
		t.Fatalf("second read = %q, %v", reply[:n], err)
	}
}

func TestBufferedConnReplaceable(t *testing.T) {
	a, b := net.Pipe()
	defer a.Close()
	defer b.Close()

	br := bufio.NewReader(bytes.NewReader([]byte("abc")))
	c := &bufferedConn{Conn: a, r: br}
	var iface any = c
	rr, okR := iface.(interface{ ReaderReplaceable() bool })
	wr, okW := iface.(interface{ WriterReplaceable() bool })
	if !okR || !okW {
		t.Fatalf("bufferedConn must implement ReaderReplaceable and WriterReplaceable")
	}
	if !wr.WriterReplaceable() {
		t.Fatalf("bufferedConn WriterReplaceable should be true")
	}
	// Trigger buffering.
	if _, err := br.Peek(1); err != nil {
		t.Fatal(err)
	}
	if rr.ReaderReplaceable() {
		t.Fatalf("bufferedConn ReaderReplaceable must be false while bytes are buffered")
	}
	buf := make([]byte, 3)
	if _, err := c.Read(buf); err != nil {
		t.Fatal(err)
	}
	if !rr.ReaderReplaceable() {
		t.Fatalf("bufferedConn ReaderReplaceable should be true once buffer is empty")
	}
}

func TestLightConcurrencyBounds(t *testing.T) {
	normal := surveyPace(false, false, nodeTimeout)
	if normal.lanes != parallel || normal.most != 2*parallel {
		t.Fatalf("normal surveyPace = %+v", normal)
	}
	light := surveyPace(false, true, nodeTimeout)
	if light.lanes != 8 || light.most != 12 {
		t.Fatalf("light surveyPace = %+v, want {lanes:8 most:12}", light)
	}
	slow := surveyPace(true, true, nodeTimeout)
	if slow.lanes != 4 || slow.most != 4 {
		t.Fatalf("slow surveyPace = %+v, want {lanes:4 most:4}", slow)
	}
	pl, ph := proxyConcurrency(false)
	if pl != proxyLanes || ph != proxyHands {
		t.Fatalf("normal proxyConcurrency = (%d,%d)", pl, ph)
	}
	pl, ph = proxyConcurrency(true)
	if pl != 16 || ph != 12 {
		t.Fatalf("light proxyConcurrency = (%d,%d), want (16,12)", pl, ph)
	}
	f, per := doubleConcurrency(false)
	if f != maxFirst || per != perFirst {
		t.Fatalf("normal doubleConcurrency = (%d,%d)", f, per)
	}
	f, per = doubleConcurrency(true)
	if f != 2 || per != 4 {
		t.Fatalf("light doubleConcurrency = (%d,%d), want (2,4)", f, per)
	}
}

func BenchmarkStalledIdle(b *testing.B) {
	p := &pilot{}
	_ = p.stalled()
	b.ReportAllocs()
	for b.Loop() {
		_ = p.stalled()
	}
}

type noopConn struct{ net.Conn }

func (noopConn) Read(p []byte) (int, error)       { return len(p), nil }
func (noopConn) Write(p []byte) (int, error)      { return len(p), nil }
func (noopConn) Close() error                     { return nil }
func (noopConn) SetReadDeadline(time.Time) error  { return nil }
func (noopConn) SetWriteDeadline(time.Time) error { return nil }
func (noopConn) SetDeadline(time.Time) error      { return nil }
func (noopConn) LocalAddr() net.Addr              { return nil }
func (noopConn) RemoteAddr() net.Addr             { return nil }

func BenchmarkFlowRelay(b *testing.B) {
	f := &flow{
		conn:  noopConn{},
		state: relaying,
		steps: []step{{}},
	}
	f.relaying.Store(true)
	buf := make([]byte, 16*1024)
	b.ReportAllocs()
	b.SetBytes(int64(len(buf) * 2))
	for b.Loop() {
		_, _ = f.Write(buf)
		_, _ = f.Read(buf)
	}
}

// A phone with little memory gets a tight heap, any other one more room, and an unreadable size is not taken for a small phone.
func TestLeanFollowsTheMemoryOfThePhone(t *testing.T) {
	for text, want := range map[string]int64{
		"MemTotal:        1932412 kB\nMemFree: 1 kB": 48 << 20,
		"MemTotal:        2621440 kB\nMemFree: 1 kB": 72 << 20,
		"MemTotal:  7812040 kB\n":                   160 << 20,
		"":                                          160 << 20,
		"nothing":                                   160 << 20,
	} {
		if _, limit := lean(text); limit != want {
			t.Fatal(text, limit)
		}
	}
}

func TestDefaultGlanceIntervals(t *testing.T) {
	if glance < 15*time.Second {
		t.Fatalf("glance = %v, want >= 15s", glance)
	}
	if glanceAsleep < 5*time.Minute {
		t.Fatalf("glanceAsleep = %v, want >= 5m", glanceAsleep)
	}
}

func TestPilotAsleepWakesOnStirred(t *testing.T) {
	oldGlance, oldAsleep, oldBusy := glance, glanceAsleep, glanceBusy
	oldState := asleep.Load()
	glance, glanceAsleep, glanceBusy = 200*time.Millisecond, 500*time.Millisecond, 15*time.Millisecond
	setScreen(false)
	defer func() {
		glance, glanceAsleep, glanceBusy = oldGlance, oldAsleep, oldBusy
		setScreen(!oldState)
	}()

	p := &pilot{
		exits:  make(chan located, 1),
		rings:  make(chan rung, 1),
		proofs: make(chan finding, 1),
	}
	done := make(chan bool, 1)
	start := time.Now()
	go func() { done <- p.wait() }()
	time.Sleep(10 * time.Millisecond)
	select {
	case stirred <- struct{}{}:
	default:
	}
	select {
	case asked := <-done:
		if asked {
			t.Fatalf("stirred should not force asked=true probe")
		}
		if elapsed := time.Since(start); elapsed > 150*time.Millisecond {
			t.Fatalf("pilot.wait stayed asleep for %v after stirred", elapsed)
		}
	case <-time.After(250 * time.Millisecond):
		t.Fatalf("pilot.wait did not wake on stirred while asleep")
	}
}

func TestTrimMemoryRateLimit(t *testing.T) {
	old := lastTrimNs.Swap(0)
	defer lastTrimNs.Store(old)
	trimMemory()
	first := lastTrimNs.Load()
	if first == 0 {
		t.Fatalf("trimMemory did not record timestamp")
	}
	trimMemory()
	if second := lastTrimNs.Load(); second != first {
		t.Fatalf("trimMemory ignored 30s rate limit: %d -> %d", first, second)
	}
}
