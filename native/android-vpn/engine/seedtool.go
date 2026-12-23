//go:build !android

// SPDX-License-Identifier: GPL-3.0-only
// Only for release/seeds.py on the computer that builds the app: which servers of the lists answer now. The core of the
// phone does not contain this file.

package main

import (
	"context"
	"encoding/json"
	"io"
	"net/netip"
	"net/url"
	"os"
	"slices"
	"strings"
	"sync"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/component/resolver"
	"github.com/metacubex/mihomo/log"
)

const (
	seedFlag       = "--alive"
	placedFlag     = "--placed"
	proxiesFlag    = "--proxies"
	proxySeedHands = 128
	proxySeedLanes = 160
)

// init runs before main and before the tests, and does nothing without the flag.
func init() {
	if len(os.Args) != 2 || (os.Args[1] != seedFlag && os.Args[1] != placedFlag && os.Args[1] != proxiesFlag) {
		return
	}
	log.SetLevel(log.SILENT)
	var err error
	switch os.Args[1] {
	case placedFlag:
		err = placedNodes(os.Stdin, os.Stdout, 15*time.Minute)
	case proxiesFlag:
		err = checkProxies(os.Stdin, os.Stdout, 10*time.Minute, nil)
	default:
		err = aliveNodes(os.Stdin, os.Stdout, 10*time.Minute)
	}
	if err != nil {
		os.Exit(1)
	}
	os.Exit(0)
}

// seedLoopback is true only in tests, whose servers stand on this very computer.
var seedLoopback = false

func badSeedIP(value any) bool {
	raw, ok := value.(string)
	if !ok {
		return false
	}
	host := strings.Trim(strings.TrimSpace(raw), "[]")
	ip, err := netip.ParseAddr(host)
	if err != nil {
		return false
	}
	ip = ip.Unmap().WithZone("")
	if nat64.Contains(ip) {
		b := ip.As16()
		ip = netip.AddrFrom4([4]byte(b[12:]))
	}
	if seedLoopback && ip.IsLoopback() {
		return false
	}
	return !ip.IsValid() || covered(homeRanges, ip) || covered(fakeRanges, ip)
}

func badSeedNode(raw map[string]any) bool {
	if raw == nil {
		return false
	}
	kind, _ := raw["type"].(string)
	if kind == "hysteria2" && raw["realm-opts"] != nil {
		return true
	}
	xhttp, _ := raw["xhttp-opts"].(map[string]any)
	down, _ := xhttp["download-settings"].(map[string]any)
	if badSeedIP(raw["server"]) || badSeedIP(down["server"]) {
		return true
	}
	if kind == "tuic" && badSeedIP(raw["ip"]) {
		return true
	}
	if front, chained := raw[before].(map[string]any); chained {
		return badSeedNode(front)
	}
	return false
}

func markSeedStrangers(r *openRequest) {
	r.Strangers = make([]int, len(r.Nodes))
	for at, raw := range r.Nodes {
		r.Strangers[at] = at
		if badSeedNode(raw) {
			r.Bad = append(r.Bad, at)
		}
	}
}

// aliveNodes reads a list of nodes and writes the positions and milliseconds of those that have opened a page.
func aliveNodes(from io.Reader, to io.Writer, limit time.Duration) error {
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
	found := [][2]int{}
	for _, row := range surveyed(ctx, pace{32, 64, nodeTimeout}, proxies, func(int) string { return testURL }, 0, func([]tested) {}) {
		if row.delay > 0 {
			found = append(found, [2]int{row.at, row.delay})
		}
	}
	return json.NewEncoder(to).Encode(found)
}

type placedResult struct {
	At      int    `json:"at"`
	Delay   int    `json:"delay"`
	Country string `json:"country,omitempty"`
}

// placedNodes reads a list of nodes and writes the position, milliseconds and exit country
// of those that have opened a page. Country is empty when sites did not report one or WARP was on.
func placedNodes(from io.Reader, to io.Writer, limit time.Duration) error {
	var r openRequest
	if err := json.NewDecoder(from).Decode(&r.Nodes); err != nil {
		return err
	}
	r.Pick = -1
	markSeedStrangers(&r)
	r.install()
	_, proxies, _ := r.prepare(-1)
	country := places(proxies)
	ctx, cancel := context.WithTimeout(context.Background(), limit)
	defer cancel()
	found := []placedResult{}
	for _, row := range surveyed(ctx, pace{48, 96, nodeTimeout}, proxies, func(int) string { return testURL }, 0, func([]tested) {}) {
		if row.delay > 0 {
			found = append(found, placedResult{At: row.at, Delay: row.delay, Country: country(row.at)})
		}
	}
	return json.NewEncoder(to).Encode(found)
}

type proxyCandidate struct {
	Address string   `json:"address"`
	Kind    string   `json:"kind,omitempty"`
	Kinds   []string `json:"kinds,omitempty"`
}

type proxyResult struct {
	At      int    `json:"at"`
	Kind    string `json:"kind"`
	Address string `json:"address"`
	Delay   int    `json:"delay"`
	Country string `json:"country,omitempty"`
	Exit    string `json:"exit,omitempty"`
}

type proxyJob struct {
	at    int
	addr  netip.AddrPort
	kinds []string
}

func parseProxyCandidate(c proxyCandidate) (netip.AddrPort, []string, bool) {
	raw := strings.TrimSpace(c.Address)
	if raw == "" || strings.ContainsAny(raw, " \t\r\n@") {
		return netip.AddrPort{}, nil, false
	}
	var kinds []string
	sawExplicit := false
	if strings.Contains(raw, "://") {
		u, err := url.Parse(raw)
		if err != nil || u.User != nil || u.Path != "" || u.RawQuery != "" || u.Fragment != "" {
			return netip.AddrPort{}, nil, false
		}
		mapped := proxyKind[strings.ToLower(u.Scheme)]
		if mapped != "http" && mapped != "socks5" {
			return netip.AddrPort{}, nil, false
		}
		sawExplicit = true
		kinds = append(kinds, mapped)
		raw = u.Host
	}
	at, err := netip.ParseAddrPort(raw)
	if err != nil || !at.Addr().Is4() || at.Port() == 0 || !proxyGlobal(at.Addr()) {
		return netip.AddrPort{}, nil, false
	}
	words := make([]string, 0, len(c.Kinds)+1)
	words = append(words, c.Kinds...)
	if c.Kind != "" {
		words = append(words, c.Kind)
	}
	for _, word := range words {
		word = strings.TrimSpace(word)
		if word == "" {
			continue
		}
		sawExplicit = true
		mapped := proxyKind[strings.ToLower(word)]
		if (mapped == "http" || mapped == "socks5") && !slices.Contains(kinds, mapped) {
			kinds = append(kinds, mapped)
		}
	}
	if sawExplicit && len(kinds) == 0 {
		return netip.AddrPort{}, nil, false
	}
	return at, kinds, true
}

// checkProxies reads proxy candidates and writes those that open an HTTPS page twice
// using the same tryProxy checker as the phone app, with kind, delay and exit country.
func checkProxies(from io.Reader, to io.Writer, limit time.Duration, dial dialing) error {
	var raw []proxyCandidate
	if err := json.NewDecoder(from).Decode(&raw); err != nil {
		return err
	}
	jobs := make([]proxyJob, 0, len(raw))
	seen := make(map[netip.AddrPort]int, len(raw))
	for i, c := range raw {
		addr, kinds, ok := parseProxyCandidate(c)
		if !ok {
			continue
		}
		if at, exists := seen[addr]; exists {
			for _, k := range kinds {
				if !slices.Contains(jobs[at].kinds, k) {
					jobs[at].kinds = append(jobs[at].kinds, k)
				}
			}
			continue
		}
		seen[addr] = len(jobs)
		jobs = append(jobs, proxyJob{at: i, addr: addr, kinds: kinds})
	}
	found := []proxyResult{}
	if len(jobs) == 0 {
		return json.NewEncoder(to).Encode(found)
	}
	if dial == nil {
		var r openRequest
		r.Pick = -1
		names, _ := r.install()
		safe := &afar{Resolver: names}
		resolver.ProxyServerHostResolver, resolver.DirectHostResolver = safe, safe
		dial = via(outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}))
	}
	ctx, cancel := context.WithTimeout(context.Background(), limit)
	defer cancel()
	dial = (lanes{ctx: ctx, places: make(chan struct{}, proxySeedLanes)}).over(dial)

	var (
		mu     sync.Mutex
		cond   = sync.NewCond(&mu)
		taken  = make([]bool, len(jobs))
		left   = len(jobs)
		busy   = map[netip.Addr]bool{}
		silent = map[netip.Addr]int{}
		group  sync.WaitGroup
	)
	nextJob := func() (proxyJob, bool) {
		mu.Lock()
		defer mu.Unlock()
		for {
			if ctx.Err() != nil || left == 0 {
				return proxyJob{}, false
			}
			picked := -1
			for i, job := range jobs {
				if taken[i] {
					continue
				}
				ip := job.addr.Addr()
				if silent[ip] >= deadPorts {
					taken[i] = true
					left--
					continue
				}
				if busy[ip] {
					continue
				}
				picked = i
				break
			}
			if picked >= 0 {
				taken[picked] = true
				left--
				busy[jobs[picked].addr.Addr()] = true
				return jobs[picked], true
			}
			if left == 0 {
				return proxyJob{}, false
			}
			cond.Wait()
		}
	}
	finishJob := func(job proxyJob, row *proxyFound, answered bool) {
		mu.Lock()
		defer mu.Unlock()
		delete(busy, job.addr.Addr())
		if row != nil {
			found = append(found, proxyResult{
				At:      job.at,
				Kind:    row.Kind,
				Address: row.Address,
				Delay:   row.Ms,
				Country: row.Country,
				Exit:    row.Exit,
			})
		} else if !answered && ctx.Err() == nil {
			silent[job.addr.Addr()]++
		}
		cond.Broadcast()
	}

	stopWake := context.AfterFunc(ctx, func() {
		mu.Lock()
		cond.Broadcast()
		mu.Unlock()
	})
	defer stopWake()

	workers := min(proxySeedHands, len(jobs))
	for range workers {
		group.Go(func() {
			for {
				job, ok := nextJob()
				if !ok {
					return
				}
				row, answered := tryProxy(ctx, dial, job.addr, job.kinds, "")
				finishJob(job, row, answered)
			}
		})
	}
	group.Wait()
	slices.SortFunc(found, func(a, b proxyResult) int { return a.At - b.At })
	return json.NewEncoder(to).Encode(found)
}
