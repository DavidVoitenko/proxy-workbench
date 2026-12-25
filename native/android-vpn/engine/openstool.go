//go:build !android

// SPDX-License-Identifier: GPL-3.0-only
// Only for packaging/fresh_opens.py on the computer that builds the published list:
// which services from the desktop catalog open through each checked server right now.

package main

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net"
	"slices"
	"sync"
	"time"

	C "github.com/metacubex/mihomo/constant"
)

const opensLanes = 8

type opensRequest struct {
	Nodes []map[string]any `json:"nodes"`
	Needs []need           `json:"needs"`
	Trace string           `json:"trace"`
}

type opensResult struct {
	At      int               `json:"at"`
	Country string            `json:"country,omitempty"`
	Answers map[string]string `json:"answers"`
}

// opensNodes asks each reachable node with a visible exit country whether the requested
// services open through it, reusing the catalog rules and checker from services.go.
func opensNodes(from io.Reader, to io.Writer, limit time.Duration) error {
	var req opensRequest
	if err := json.NewDecoder(from).Decode(&req); err != nil {
		return err
	}
	if !validNeeds(req.Needs, req.Trace) {
		return errors.New("invalid needs")
	}
	found := []opensResult{}
	if len(req.Nodes) == 0 || len(req.Needs) == 0 {
		return json.NewEncoder(to).Encode(found)
	}
	r := openRequest{Nodes: req.Nodes, Pick: -1}
	markSeedStrangers(&r)
	r.install()
	_, proxies, _ := r.prepare(-1)
	defer func() {
		for _, proxy := range proxies {
			proxy.Close()
		}
	}()
	if len(proxies) == 0 {
		return json.NewEncoder(to).Encode(found)
	}
	country := places(proxies)
	ctx, cancel := context.WithTimeout(context.Background(), limit)
	defer cancel()

	queue := order(proxies)
	jobs := make(chan int, len(queue))
	for _, at := range queue {
		jobs <- at
	}
	close(jobs)

	var (
		mu    sync.Mutex
		group sync.WaitGroup
	)
	workers := min(opensLanes, len(queue))
	for range workers {
		group.Go(func() {
			for at := range jobs {
				if ctx.Err() != nil {
					return
				}
				res, ok := probeOpensNode(ctx, proxies[at], country, at, req.Needs, req.Trace)
				if !ok {
					continue
				}
				mu.Lock()
				found = append(found, res)
				mu.Unlock()
			}
		})
	}
	group.Wait()
	slices.SortFunc(found, func(a, b opensResult) int { return a.At - b.At })
	return json.NewEncoder(to).Encode(found)
}

func probeOpensNode(ctx context.Context, proxy C.Proxy, country func(int) string, at int, needs []need, trace string) (res opensResult, ok bool) {
	defer func() {
		if recover() != nil {
			res, ok = opensResult{}, false
		}
	}()
	if proxy == nil || ctx.Err() != nil {
		return opensResult{}, false
	}
	delay, _ := measure(ctx, nodeTimeout, proxy, testURL)
	if delay <= 0 || ctx.Err() != nil {
		return opensResult{}, false
	}
	place := country(at)
	if !validSeedCountry(place) {
		return opensResult{}, false
	}

	var (
		connMu sync.Mutex
		active []net.Conn
	)
	// consult uses context.Background() internally, so force deadlines on open sockets when limit expires.
	unblock := context.AfterFunc(ctx, func() {
		connMu.Lock()
		for _, c := range active {
			_ = c.SetDeadline(time.Unix(1, 0))
		}
		connMu.Unlock()
	})
	defer unblock()

	base := via(proxy)
	dial := func(dialCtx context.Context, host string, port int) (net.Conn, error) {
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		joined, stop := context.WithCancel(dialCtx)
		detach := context.AfterFunc(ctx, stop)
		conn, err := base(joined, host, port)
		detach()
		stop()
		if err != nil {
			return nil, err
		}
		if err := ctx.Err(); err != nil {
			_ = conn.Close()
			return nil, err
		}
		connMu.Lock()
		active = append(active, conn)
		connMu.Unlock()
		return conn, nil
	}

	answers := answersOf(needs, trace, consult(dial))
	if ctx.Err() != nil {
		return opensResult{}, false
	}
	return opensResult{At: at, Country: place, Answers: answers}, true
}
