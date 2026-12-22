// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"slices"
	"strconv"
	"sync"
	"testing"
	"time"

	C "github.com/metacubex/mihomo/constant"
)

// Two servers in a row with real ones of public lists. Only with PWB_PAIRS, a file {"Nodes":[...],"Sealed":[...]} with
// the outbounds of such a list. It says how long the first pair takes, how many pairs of living servers work and what
// they cost.
func TestRealPairs(t *testing.T) {
	path := os.Getenv("PWB_PAIRS")
	if path == "" {
		t.Skip("no list of servers")
	}
	var list struct {
		Nodes  []map[string]any
		Sealed []int
	}
	body, _ := os.ReadFile(path)
	if err := json.Unmarshal(body, &list); err != nil {
		t.Fatal(err)
	}
	swap(t, &traceURL, "https://1.1.1.1/cdn-cgi/trace")
	swap(t, &secureDNS, []string{"https://1.1.1.1/dns-query", "https://8.8.8.8/dns-query"})
	r := openRequest{Nodes: list.Nodes, Pick: -1}
	r.install()
	load := func(dial dialing) float64 {
		client := &http.Client{Timeout: 4 * time.Second, Transport: &http.Transport{DialContext: throughDial(dial)}}
		began := time.Now()
		reply, err := client.Get("https://speed.cloudflare.com/__down?bytes=500000")
		if err != nil {
			return 0
		}
		defer reply.Body.Close()
		n, _ := io.Copy(io.Discard, reply.Body)
		return float64(n) * 8 / 1e6 / time.Since(began).Seconds()
	}
	var living []int
	switch os.Getenv("PWB_PAIRS_STEP") {
	case "search":
		q := &quest{}
		for at := range list.Nodes {
			if slices.Contains(list.Sealed, at) && len(q.Exits) < 300 {
				q.Exits = append(q.Exits, at)
			} else {
				q.Entries = append(q.Entries, at)
			}
		}
		r.Double = q
		began := time.Now()
		watch := &stopwatch{began: began}
		r.seek(watch)
		last, result := messages(t, &watch.Buffer)
		t.Logf("%d first and %d second servers, %c after %s, the first pair after %s", len(q.Entries), len(q.Exits), result, time.Since(began), watch.first)
		for _, pair := range last.Pairs {
			first, err := outboundOf(must(clean(list.Nodes[pair.First], "v0")))
			if err != nil {
				t.Fatal(err)
			}
			both, _ := behind(first, strict(must(clean(list.Nodes[pair.Second], "n0"))))
			t.Logf("%+v  %v -> %v, %.1f Mbit/s, the first one alone %.1f", pair, list.Nodes[pair.First]["type"], list.Nodes[pair.Second]["type"],
				load(via(both)), load(via(first)))
		}
		t.Log("answers here: ", len(slices.DeleteFunc(last.Rows, func(row [2]int) bool { return row[1] <= 0 })), "of", len(last.Rows))
	case "pairs":
		some := openRequest{Nodes: list.Nodes[:min(200, len(list.Nodes))], Pick: -1}
		nodes, proxies, _ := some.prepare(-1)
		rows := survey(context.Background(), nodeTimeout, proxies, func(int) string { return testURL }, 0, func([]tested) {})
		rows = slices.DeleteFunc(rows, func(row tested) bool { return row.delay == 0 })
		slices.SortFunc(rows, func(a, b tested) int { return a.delay - b.delay })
		single := map[int]int{}
		for _, row := range rows {
			living = append(living, row.at)
			single[row.at] = row.delay
		}
		t.Logf("%d of %d servers answer", len(living), len(nodes))
		type trial struct {
			first, second, delay int
			pair                 C.Proxy
		}
		var trials []*trial
		for i := 0; i < len(living) && len(trials) < 20; i++ {
			second := living[len(living)-1-i]
			first := living[len(trials)%min(5, len(living))]
			if first == second || !sealed(nodes[second], false) ||
				!apart(&half{at: first, marks: marksOf(nodes[first], "")}, &half{at: second, marks: marksOf(nodes[second], "")}) {
				continue
			}
			if pair, err := behind(proxies[first], strict(nodes[second])); err == nil {
				trials = append(trials, &trial{first: first, second: second, pair: pair})
			}
		}
		var lanes sync.WaitGroup
		places := make(chan struct{}, 5)
		for _, one := range trials {
			lanes.Go(func() {
				places <- struct{}{}
				one.delay, _ = measure(context.Background(), pairTime, one.pair, testURL)
				<-places
			})
		}
		lanes.Wait()
		works := 0
		for number, one := range trials {
			line := fmt.Sprintf("%d %v -> %v: alone %d and %d ms, together %d ms", number+1, nodes[one.first]["type"], nodes[one.second]["type"],
				single[one.first], single[one.second], one.delay)
			if one.delay > 0 {
				if works++; works <= 4 {
					line += fmt.Sprintf(", %.1f Mbit/s, the first one alone %.1f, the second one alone %.1f", load(via(one.pair)), load(via(proxies[one.first])), load(via(proxies[one.second])))
				}
			}
			t.Log(line)
			one.pair.Close()
		}
		t.Logf("%d of %d pairs work", works, len(trials))
	}
}

func must(item map[string]any, err error) map[string]any {
	if err != nil {
		panic(err)
	}
	return item
}

type stopwatch struct {
	bytes.Buffer
	began time.Time
	first time.Duration
}

func (s *stopwatch) Write(p []byte) (int, error) {
	if s.first == 0 && bytes.Contains(p, []byte(`"pairs"`)) {
		s.first = time.Since(s.began)
	}
	return s.Buffer.Write(p)
}

func throughDial(dial dialing) func(context.Context, string, string) (net.Conn, error) {
	return func(ctx context.Context, _, address string) (net.Conn, error) {
		host, text, _ := net.SplitHostPort(address)
		port, _ := strconv.Atoi(text)
		return dial(ctx, host, port)
	}
}
