// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"sync/atomic"
	"testing"
	"testing/synctest"
	"time"

	C "github.com/metacubex/mihomo/constant"
)

// How long an app waits for its next page after the way to the server in use has broken, with the times of a real phone.
// These tests need some seconds each, so they run together with the others only when RECOVERY is set. The
// workflow android-tv.yml sets it.
func recovery(t *testing.T, count int, limit time.Duration, damage func(roads []*line), repair func(roads []*line)) {
	t.Helper()
	if os.Getenv("RECOVERY") == "" {
		t.Skip("RECOVERY is not set")
	}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/page" {
			w.Write(make([]byte, 60000))
			return
		}
		w.WriteHeader(204)
	}))
	t.Cleanup(server.Close)
	swap(t, &testURL, server.URL+"/generate_204")
	list, roads := lines(t, count)
	s := startCalm(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true})
	s.until("the first node", working(0))
	go func() { // the events of the core are read as the app reads them
		for range s.events {
		}
	}()
	page := func() bool { return trip(throughCore(autoGroup), server.URL+"/page", 2500*time.Millisecond, true) > 0 }
	for !page() {
		time.Sleep(100 * time.Millisecond)
	}
	// An ordinary phone: three apps ask for something, again and again.
	var good atomic.Int64
	done := make(chan struct{})
	defer close(done)
	for range 3 {
		go func() {
			for {
				select {
				case <-done:
					return
				default:
				}
				if page() {
					good.Store(time.Now().UnixNano())
				}
				time.Sleep(300 * time.Millisecond)
			}
		}()
	}
	time.Sleep(2 * time.Second)
	if used := roads[0].count.Load(); used < 5 {
		t.Fatal("the pages do not go through the first server", used)
	}
	damage(roads)
	broken := time.Now().Add(300 * time.Millisecond)
	if repair != nil {
		time.AfterFunc(8*time.Second, func() { repair(roads) })
	}
	for time.Since(broken) < 90*time.Second {
		if good.Load() > broken.UnixNano() {
			took := time.Unix(0, good.Load()).Sub(broken)
			t.Logf("RECOVERY %s %.1f s", t.Name(), took.Seconds())
			if took > limit {
				t.Fatalf("took %v, more than %v", took, limit)
			}
			return
		}
		time.Sleep(50 * time.Millisecond)
	}
	t.Fatal("never")
}

func ruin(mode int32, which ...int) func([]*line) {
	return func(roads []*line) {
		for _, at := range which {
			roads[at].mode.Store(mode)
		}
	}
}

func TestRecoveryRefused(t *testing.T)   { recovery(t, 3, 3*time.Second, ruin(closed, 0), nil) }
func TestRecoverySilent(t *testing.T)    { recovery(t, 3, 8*time.Second, ruin(mute, 0), nil) }
func TestRecoveryCut(t *testing.T)       { recovery(t, 3, 25*time.Second, ruin(halfWay, 0), nil) }
func TestRecoveryTwoSilent(t *testing.T) { recovery(t, 3, 8*time.Second, ruin(mute, 0, 1), nil) }
func TestRecoveryOutage(t *testing.T) { // the network itself is gone for eight seconds
	recovery(t, 3, 14*time.Second, ruin(mute, 0, 1, 2), ruin(passing, 0, 1, 2))
}

// An app that asks a dead site again and again looks like a silent server. The questions about it become rare.
func TestSilenceThatIsNoneIsAskedLessAndLess(t *testing.T) {
	p, before := &pilot{}, time.Duration(0)
	for p.vains = 1; p.vains < 12; p.vains++ {
		if now := p.rest(); now < before || now > 5*time.Minute {
			t.Fatal(p.vains, now)
		} else {
			before = now
		}
	}
	if p.vains = 0; p.rest() != 2*glance || before != 5*time.Minute {
		t.Fatal(p.rest(), before)
	}
}

// The only server begins to refuse right after a question that it has answered well, which is the longest wait there is.
func TestRecoveryOnlyServerIsDead(t *testing.T) {
	if os.Getenv("RECOVERY") == "" {
		t.Skip("RECOVERY is not set")
	}
	server := origin(t)
	list, roads := lines(t, 1)
	s := startCalm(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true})
	s.until("the server", working(0))
	s.until("the last question of the start", working(0))
	roads[0].mode.Store(closed)
	broken := time.Now()
	done := make(chan struct{})
	defer close(done)
	go func() { // an app that asks again and again
		for {
			select {
			case <-done:
				return
			case <-time.After(300 * time.Millisecond):
				trip(throughCore(autoGroup), server.URL+"/page", 2500*time.Millisecond, false)
			}
		}
	}()
	s.until("the honest answer", func(event any) bool { r, ok := event.(report); return ok && r.Why != "" })
	took := time.Since(broken)
	t.Logf("RECOVERY %s %.1f s", t.Name(), took.Seconds())
	if took > 28*time.Second {
		t.Fatalf("took %v", took)
	}
}

// trouble lives through some time in which every connection of an app fails and tells how often the core has looked and asked.
// `alive` says that the server answers each question well, so only the site of that app is dead.
func trouble(t *testing.T, group, dark, alive bool, long time.Duration) (looks int, asked []time.Duration) {
	synctest.Test(t, func(t *testing.T) {
		localSignals(t)
		defer asleep.Store(asleep.Load())
		defer hanging.Store(hanging.Swap(0))
		asleep.Store(dark)
		p := &pilot{checked: time.Now(), heard: time.Now()}
		if group {
			p.group = &relay{failed: new(atomic.Int32)}
		}
		began := time.Now()
		for time.Since(began) < long {
			due := false
			if group {
				p.group.failed.Store(2)
				due = p.stalled()
			} else {
				p.stalled()
				due = time.Since(p.checked) >= p.patience(unservedSoon, unservedLate)
			}
			if due {
				asked = append(asked, time.Since(began))
				p.checked = time.Now()
				if !alive {
					return
				}
				p.vain = time.Now()
				p.vains++
			}
			p.wait()
			looks++
		}
	})
	return
}

func TestDeadServerIsNoticedSoonWhileSomebodyLooks(t *testing.T) {
	for _, row := range []struct {
		group, dark bool
		from, to    time.Duration
	}{
		{true, false, 15 * time.Second, 16 * time.Second},
		{false, false, 2 * time.Minute, 121 * time.Second},
		{true, true, 45 * time.Second, 5*time.Minute + time.Second},
		{false, true, 6 * time.Minute, 10*time.Minute + time.Second},
	} {
		_, asked := trouble(t, row.group, row.dark, false, time.Hour)
		if len(asked) != 1 || asked[0] < row.from || asked[0] > row.to {
			t.Errorf("server %v, dark %v: asked after %v", row.group, row.dark, asked)
		}
	}
}

// The short times must not cost the battery. A glance opens no connection, and there are as many as before: one in 15 seconds with
// the screen on, one in five minutes with a dark one. An app that asks a dead site for an hour causes fewer questions than before.
func TestDeadSiteDoesNotWakeThePhoneMoreOften(t *testing.T) {
	for _, group := range []bool{true, false} {
		before := 80 // one in 45 seconds
		if !group {
			before = 10 // one in six minutes
		}
		looks, asked := trouble(t, group, false, true, time.Hour)
		if looks > 241 || len(asked) > before { // one more where a connection of an earlier test has just ended
			t.Errorf("screen on, server %v: %d looks, questions at %v", group, looks, asked)
		}
		dark, late := trouble(t, group, true, true, time.Hour)
		if dark > 13 || len(late) > 12 {
			t.Errorf("dark, server %v: %d looks, questions at %v", group, dark, late)
		}
		t.Logf("WAKE server=%v an hour with the screen on: %d looks, %d questions. Dark: %d looks, %d questions", group, looks, len(asked), dark, len(late))
	}
}

// With a dark screen a refused connection does not wake the core.
func TestRefusedConnectionWakesOnlyWithTheScreenOn(t *testing.T) {
	for _, dark := range []bool{false, true} {
		synctest.Test(t, func(t *testing.T) {
			localSignals(t)
			defer asleep.Store(asleep.Load())
			asleep.Store(dark)
			broken := relay{ProxyAdapter: deadNode{}, failed: new(atomic.Int32)}
			for range 5 {
				if _, err := broken.DialContext(t.Context(), &C.Metadata{NetWork: C.TCP, Host: "site.example", DstPort: 443}); err == nil {
					t.Fatal("connected")
				}
			}
			if woken := len(stirred); woken != map[bool]int{true: 0, false: 1}[dark] || broken.failed.Load() != 5 {
				t.Fatal("dark", dark, "woken", woken, "failed", broken.failed.Load())
			}
		})
	}
}

// deadNode is a server that closes every connection at once.
type deadNode struct{ C.ProxyAdapter }

func (deadNode) DialContext(context.Context, *C.Metadata) (C.Conn, error) {
	return nil, errors.New("refused")
}
