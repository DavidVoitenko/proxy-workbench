//go:build !android

// SPDX-License-Identifier: GPL-3.0-only
// Only for the robots that build the published lists: which servers show false pages instead of the real ones. The core of
// the phone does not contain this file, its own look at the certificates is in guard.go.

package main

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"strings"
	"sync"
	"time"

	C "github.com/metacubex/mihomo/constant"
)

const (
	honestBudget = "SEEDTOOL_HONEST_BUDGET"
	honestLanes  = 40
)

// plainPage is a page that its owner publishes without encryption and never changes: computers look by it whether a
// network shows them pages of its own.
type plainPage struct {
	Address string
	Status  int
	Text    string
}

// plainPages is a variable only for the loopback tests.
var plainPages = []plainPage{
	{"http://captive.apple.com/hotspot-detect.html", http.StatusOK, "<HTML><HEAD><TITLE>Success</TITLE></HEAD><BODY>Success</BODY></HTML>"},
	{"http://www.msftconnecttest.com/connecttest.txt", http.StatusOK, "Microsoft Connect Test"},
	{"http://detectportal.firefox.com/success.txt", http.StatusOK, "success"},
}

// honestResult says what a server did with pages. A server that is silent here is not in the answer as spoiled: silence is
// no proof, and whether it works is a question of --placed.
type honestResult struct {
	At     int    `json:"at"`
	Forged bool   `json:"forged,omitempty"` // a false certificate for a known site, twice in a row
	Plain  int    `json:"plain"`            // how many unprotected pages came back as their owners publish them
	Other  int    `json:"other"`            // and how many came back as something else, also at the second look
	What   string `json:"what,omitempty"`
}

// plainLook opens one unprotected page. An error is silence, not a changed page.
func plainLook(ctx context.Context, client *http.Client, page plainPage) (same, other bool, what string) {
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, page.Address, nil)
	if err != nil {
		return
	}
	request.Header.Set("User-Agent", "WorkbenchVPN")
	reply, err := client.Do(request)
	if err != nil {
		return
	}
	defer reply.Body.Close()
	body, err := io.ReadAll(io.LimitReader(reply.Body, 4<<10))
	if err != nil {
		return
	}
	text := strings.TrimSpace(string(body))
	if reply.StatusCode == page.Status && text == page.Text {
		return true, false, ""
	}
	return false, true, reply.Status + " " + reply.Header.Get("Location") + " " + text[:min(len(text), 160)]
}

func lookHonest(ctx context.Context, proxy C.Proxy, at int) honestResult {
	dial, result := via(proxy), honestResult{At: at}
	forged := make(chan bool, 1)
	go func() { forged <- forges(dial) }()
	client := siteClient(dial, proxyTime)
	defer client.CloseIdleConnections()
	for _, page := range plainPages {
		same, other, _ := plainLook(ctx, client, page)
		if other {
			if same, other, result.What = plainLook(ctx, client, page); other {
				result.Other++
			}
		}
		if same {
			result.Plain++
		}
	}
	result.Forged = <-forged
	return result
}

// honestNodes reads a list of nodes and writes what each of them did with a few well-known pages.
func honestNodes(from io.Reader, to io.Writer, limit time.Duration) error {
	var r openRequest
	if err := json.NewDecoder(from).Decode(&r.Nodes); err != nil {
		return err
	}
	r.Pick = -1
	markSeedStrangers(&r)
	r.install()
	_, proxies, _ := r.prepare(-1)
	ctx, cancel := context.WithTimeout(context.Background(), limit)
	defer cancel()
	queue := order(proxies)
	jobs, results := make(chan int, len(queue)), make(chan honestResult, len(queue))
	for _, at := range queue {
		jobs <- at
	}
	close(jobs)
	var group sync.WaitGroup
	for range min(honestLanes, len(queue)) {
		group.Go(func() {
			for at := range jobs {
				if ctx.Err() != nil {
					return
				}
				results <- lookHonest(ctx, proxies[at], at)
			}
		})
	}
	group.Wait()
	close(results)
	found := []honestResult{}
	for result := range results {
		found = append(found, result)
	}
	return json.NewEncoder(to).Encode(found)
}
