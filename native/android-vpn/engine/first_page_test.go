// SPDX-License-Identifier: GPL-3.0-only
// The time of a search on a slow phone line, in parts. Real servers stand behind roads that make every byte wait.

package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	C "github.com/metacubex/mihomo/constant"
)

// phoneLine is shared by all roads: a distance, and a width for everybody together.
type phoneLine struct {
	trip  time.Duration
	width float64 // bytes a second
	mu    sync.Mutex
	free  time.Time
	bytes atomic.Int64
	calls atomic.Int64
}

func (l *phoneLine) carry(size int) {
	l.bytes.Add(int64(size))
	l.mu.Lock()
	if now := time.Now(); l.free.Before(now) {
		l.free = now
	}
	l.free = l.free.Add(time.Duration(float64(size) / l.width * float64(time.Second)))
	until := l.free
	l.mu.Unlock()
	time.Sleep(time.Until(until))
}

// road leads over the line to one server. A dead one takes the connection and never says a word.
func (l *phoneLine) road(t *testing.T, target string, far time.Duration, dead bool) int {
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { listener.Close() })
	go func() {
		for {
			near, err := listener.Accept()
			if err != nil {
				return
			}
			l.calls.Add(1)
			go func() {
				defer near.Close()
				if dead {
					_, _ = io.Copy(io.Discard, near)
					return
				}
				time.Sleep(l.trip + far) // the greeting of TCP
				there, err := net.Dial("tcp4", target)
				if err != nil {
					return
				}
				defer there.Close()
				done := make(chan struct{}, 2)
				go func() { l.half(there, near, far); done <- struct{}{} }()
				go func() { l.half(near, there, far); done <- struct{}{} }()
				<-done
			}()
		}
	}()
	return listener.Addr().(*net.TCPAddr).Port
}

type parcel struct {
	body []byte
	due  time.Time
}

func (l *phoneLine) half(to io.Writer, from io.Reader, far time.Duration) {
	way := make(chan parcel, 64)
	go func() {
		defer close(way)
		for {
			block := make([]byte, 4096)
			n, err := from.Read(block)
			if n > 0 {
				way <- parcel{block[:n], time.Now().Add((l.trip + far) / 2)}
			}
			if err != nil {
				return
			}
		}
	}()
	for next := range way {
		l.carry(len(next.body))
		time.Sleep(time.Until(next.due))
		if _, err := to.Write(next.body); err != nil {
			for range way { // nobody reads any more
			}
			return
		}
	}
}

// strangers makes a list as the robots bring it: three of five servers are dead.
func (l *phoneLine) strangers(t *testing.T, count int) (list []map[string]any) {
	all := nodes(t)
	kinds := []map[string]any{all[2], all[0], all[3], all[6]}
	for at := range count {
		raw, _ := json.Marshal(kinds[at%len(kinds)])
		node := parsed(t, string(raw))
		node["port"] = float64(l.road(t, fmt.Sprint("127.0.0.1:", kinds[at%len(kinds)]["port"]), time.Duration(at%7)*20*time.Millisecond, at%5 != 1 && at%5 != 3))
		list = append(list, node)
	}
	return
}

type firstPage struct {
	found, open  time.Duration // until a server has passed, and until the session with it may open
	calls, bytes int64         // of the search
	asked        int
}

func searchAndOpen(t *testing.T, l *phoneLine, list []map[string]any) (result firstPage) {
	origin(t)
	secure := trusted(t, func(w http.ResponseWriter, r *http.Request) { w.Write(bytes.Repeat([]byte("page "), 20000)) })
	host := strings.TrimPrefix(secure.URL, "https://")
	swap(t, &proofSites, []string{host, host, host, host})
	swap(t, &traceURL, "")
	swap(t, &slowNow, func() bool { return false })
	strange := []int{}
	for at := range list {
		strange = append(strange, at)
	}
	t.Chdir(t.TempDir())
	C.SetHomeDir(".")
	near, far := net.Pipe()
	began := time.Now()
	go func() {
		defer far.Close()
		openRequest{Nodes: list, Pick: -1, Whole: true, Proof: true, Light: true, Seed: 7, Strangers: strange}.serve(far, checkOnly)
	}()
	winner := -1
	for winner < 0 {
		var tag [1]byte
		if _, err := io.ReadFull(near, tag[:]); err != nil || tag[0] != 'S' {
			t.Fatal("nobody has passed", string(tag[:]), err)
		}
		var size [2]byte
		io.ReadFull(near, size[:])
		body := make([]byte, int(size[0])<<8|int(size[1]))
		io.ReadFull(near, body)
		var found report
		if err := json.Unmarshal(body, &found); err != nil {
			t.Fatal(err)
		}
		if len(found.Passed) > 0 {
			winner = found.Passed[0]
			result = firstPage{found: time.Since(began), calls: l.calls.Load(), bytes: l.bytes.Load(), asked: found.Asked}
		}
	}
	near.Close()
	// Not as a stranger's: through one of those the page of this test, which has no encryption, would stay closed.
	s := startCalm(t, openRequest{Nodes: []map[string]any{list[winner]}, Pick: 0, Everything: true})
	s.until("open", func(event any) bool { return event == byte('+') })
	result.open = time.Since(began)
	s.stop()
	return
}

func TestFirstPageOnASlowPhoneLine(t *testing.T) {
	for _, tc := range []struct {
		name string
		line *phoneLine
	}{
		{"slow phone line", &phoneLine{trip: 250 * time.Millisecond, width: 250_000}},
		{"good line", &phoneLine{trip: 60 * time.Millisecond, width: 3_000_000}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if os.Getenv("FIRST_PAGE") == "" && tc.name != "slow phone line" {
				t.Skip("only for the table")
			}
			found := searchAndOpen(t, tc.line, tc.line.strangers(t, 24))
			fmt.Printf("FIRST_PAGE %s: found %.2f s, open %.2f s, %d connections, %d KB, %d asked\n", tc.name,
				found.found.Seconds(), found.open.Seconds(), found.calls, found.bytes/1000, found.asked)
			// On the slow line it took 7.2 seconds, 44 connections and 790 KB until a server had passed, and now 2.5 to 3
			// seconds, 26 connections and 350 KB. The limits lie between, because the computer of this test may be busy.
			if tc.name == "slow phone line" && (found.found > 6*time.Second || found.calls > 36 || found.bytes > 600_000) {
				t.Errorf("the first page takes too long again: %+v", found)
			}
		})
	}
}
