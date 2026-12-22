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
	"testing"
	"time"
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
			t.Logf("%+v  %v -> %v", pair, list.Nodes[pair.First]["type"], list.Nodes[pair.Second]["type"])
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
		load := func(dial dialing) float64 {
			client := &http.Client{Timeout: 5 * time.Second, Transport: &http.Transport{DialContext: throughDial(dial)}}
			began := time.Now()
			reply, err := client.Get("https://speed.cloudflare.com/__down?bytes=500000")
			if err != nil {
				return 0
			}
			defer reply.Body.Close()
			n, _ := io.Copy(io.Discard, reply.Body)
			return float64(n) * 8 / 1e6 / time.Since(began).Seconds()
		}
		tried, works := 0, 0
		for i := 0; i < len(living) && tried < 20; i++ {
			second := living[len(living)-1-i]
			if !sealed(nodes[second], false) {
				continue
			}
			first := living[i%min(5, len(living))]
			a := &half{at: first, item: nodes[first], marks: marksOf(nodes[first], ""), proxy: proxies[first]}
			b := &half{at: second, item: strict(nodes[second]), marks: marksOf(nodes[second], "")}
			if !apart(a, b) {
				continue
			}
			tried++
			pair, err := behind(a.proxy, b.item)
			if err != nil {
				t.Log(err)
				continue
			}
			delay, _ := measure(context.Background(), pairTime, pair, testURL)
			line := fmt.Sprintf("%d %v -> %v: alone %d and %d ms, together %d ms", tried, nodes[first]["type"], nodes[second]["type"], single[first], single[second], delay)
			if delay > 0 {
				works++
				if works <= 4 {
					line += fmt.Sprintf(", %.1f Mbit/s, the second one alone %.1f", load(via(pair)), load(via(proxies[second])))
				}
			}
			t.Log(line)
			pair.Close()
		}
		t.Logf("%d of %d pairs work", works, tried)
	}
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
