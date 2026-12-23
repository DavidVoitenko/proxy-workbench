// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"net/http"
	"net/http/httptest"
	"os"
	"sync/atomic"
	"testing"
	"time"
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
