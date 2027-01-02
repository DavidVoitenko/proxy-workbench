//go:build !android

// SPDX-License-Identifier: GPL-3.0-only
// Only for release/seeds.py on the computer that builds the app: which servers of the lists answer now. The core of the
// phone does not contain this file.

package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/netip"
	"net/url"
	"os"
	"slices"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/common/utils"
	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/log"
)

const (
	seedFlag       = "--alive"
	placedFlag     = "--placed"
	proxiesFlag    = "--proxies"
	opensFlag      = "--opens"
	honestFlag     = "--honest"
	proxySeedHands = 128
	proxySeedLanes = 160
)

// init runs before main and before the tests, and does nothing without the flag.
func init() {
	if len(os.Args) != 2 || (os.Args[1] != seedFlag && os.Args[1] != placedFlag && os.Args[1] != proxiesFlag && os.Args[1] != opensFlag && os.Args[1] != honestFlag) {
		return
	}
	log.SetLevel(log.SILENT)
	var err error
	switch os.Args[1] {
	case placedFlag:
		err = placedNodes(os.Stdin, os.Stdout, 15*time.Minute)
	case proxiesFlag:
		err = checkProxies(os.Stdin, os.Stdout, os.Stderr, 10*time.Minute, nil)
	case opensFlag:
		err = opensNodes(os.Stdin, os.Stdout, 10*time.Minute)
	case honestFlag:
		err = honestNodes(os.Stdin, os.Stdout, seedSeconds(honestBudget, 3*time.Minute))
	default:
		err = aliveNodes(os.Stdin, os.Stdout, 10*time.Minute)
	}
	if err != nil {
		os.Exit(1)
	}
	os.Exit(0)
}

// seedLoopback is true only in tests, whose servers stand on this very computer.
var (
	seedLoopback              = false
	seedSpeedBytes      int64 = 512_000
	seedSpeedWait             = 4 * time.Second
	seedSpeedEarly            = 1500 * time.Millisecond
	seedSpeedEnough     int64 = 64 << 10
	seedSpeedMin        int64 = 32 << 10
	seedSpeedLanes            = 32
	seedSpeedBudget           = 4 * time.Minute
	seedSpeedPerCountry       = 400
)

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
	// Two entries with the same address behind them are one server. Only packaging/fresh_quality.py compares it, nobody publishes it.
	Exit string `json:"exit,omitempty"`
	Kbps int    `json:"kbps,omitempty"`
}

func validSeedCountry(code string) bool {
	if len(code) != 2 || code[0] < 'A' || code[0] > 'Z' || code[1] < 'A' || code[1] > 'Z' {
		return false
	}
	switch code {
	case "XX", "T1", "AP", "EU", "UN", "ZZ":
		return false
	}
	return true
}

// seedSeconds reads a time limit that the robot has set for this run.
func seedSeconds(name string, usual time.Duration) time.Duration {
	if secs, err := strconv.Atoi(strings.TrimSpace(os.Getenv(name))); err == nil && secs >= 0 {
		return time.Duration(secs) * time.Second
	}
	return usual
}

func seedSpeedLimit(remaining time.Duration) time.Duration {
	if remaining <= 0 {
		return 0
	}
	budget := seedSeconds("SEEDTOOL_SPEED_BUDGET", seedSpeedBudget)
	if budget <= 0 {
		return 0
	}
	return min(budget, remaining)
}

func seedSpeedOrder(found []placedResult, perCountry int) []int {
	if perCountry <= 0 {
		return nil
	}
	byCountry := map[string][]int{}
	for i := range found {
		if !validSeedCountry(found[i].Country) {
			continue
		}
		byCountry[found[i].Country] = append(byCountry[found[i].Country], i)
	}
	if len(byCountry) == 0 {
		return nil
	}
	codes := make([]string, 0, len(byCountry))
	maxLen := 0
	for code, idxs := range byCountry {
		slices.SortFunc(idxs, func(a, b int) int {
			if found[a].Delay != found[b].Delay {
				return found[a].Delay - found[b].Delay
			}
			return found[a].At - found[b].At
		})
		if len(idxs) > perCountry {
			idxs = idxs[:perCountry]
		}
		byCountry[code] = idxs
		codes = append(codes, code)
		if len(idxs) > maxLen {
			maxLen = len(idxs)
		}
	}
	slices.Sort(codes)
	ordered := make([]int, 0, len(found))
	for turn := range maxLen {
		for _, code := range codes {
			idxs := byCountry[code]
			if turn < len(idxs) {
				ordered = append(ordered, idxs[turn])
			}
		}
	}
	return ordered
}

// measureSeedSpeed runs at most one small download per server through the given dialer.
// It stops early after enough bytes arrive or after seedSpeedWait, and rejects short broken bursts.
func measureSeedSpeed(ctx context.Context, dial dialing) int {
	if ctx.Err() != nil || seedSpeedBytes <= 0 || seedSpeedWait <= 0 {
		return 0
	}
	reqCtx, cancel := context.WithTimeout(ctx, seedSpeedWait)
	defer cancel()
	client := siteClient(dial, seedSpeedWait)
	defer client.CloseIdleConnections()
	for _, source := range speedSources {
		if reqCtx.Err() != nil {
			return 0
		}
		address := source.Down
		if !source.Range {
			address = fmt.Sprintf(source.Down, seedSpeedBytes)
		}
		req, err := http.NewRequestWithContext(reqCtx, http.MethodGet, address, nil)
		if err != nil {
			continue
		}
		req.Header.Set("User-Agent", "WorkbenchVPN")
		if source.Range {
			req.Header.Set("Range", fmt.Sprintf("bytes=0-%d", max(seedSpeedBytes, 1)-1))
		}
		reply, err := client.Do(req)
		if err != nil {
			continue
		}
		if reply.StatusCode != http.StatusOK && reply.StatusCode != http.StatusPartialContent {
			reply.Body.Close()
			continue
		}
		began := time.Now()
		body := io.LimitReader(reply.Body, seedSpeedBytes)
		buf := make([]byte, 32<<10)
		var got int64
		var readErr error
		for got < seedSpeedBytes {
			n, err := body.Read(buf)
			got += int64(n)
			if err != nil {
				readErr = err
				break
			}
			if got >= seedSpeedEnough && time.Since(began) >= seedSpeedEarly {
				break
			}
			if reqCtx.Err() != nil {
				readErr = reqCtx.Err()
				break
			}
		}
		took := time.Since(began)
		reply.Body.Close()
		if got < seedSpeedMin {
			return 0
		}
		if got < seedSpeedBytes && readErr != nil &&
			!errors.Is(readErr, io.EOF) &&
			!errors.Is(readErr, context.DeadlineExceeded) &&
			!errors.Is(readErr, context.Canceled) &&
			took < 500*time.Millisecond {
			return 0
		}
		return kilobits(got, took)
	}
	return 0
}

func measurePlacedSpeeds(ctx context.Context, budget time.Duration, proxies map[int]C.Proxy, found []placedResult) {
	if budget <= 0 || len(found) == 0 {
		return
	}
	order := seedSpeedOrder(found, seedSpeedPerCountry)
	if len(order) == 0 {
		return
	}
	speedCtx, cancel := context.WithTimeout(ctx, budget)
	defer cancel()
	jobs := make(chan int, len(order))
	for _, idx := range order {
		jobs <- idx
	}
	close(jobs)
	workers := min(max(1, seedSpeedLanes), len(order))
	var group sync.WaitGroup
	for range workers {
		group.Go(func() {
			for idx := range jobs {
				if speedCtx.Err() != nil {
					return
				}
				proxy := proxies[found[idx].At]
				if proxy == nil {
					continue
				}
				if kbps := measureSeedSpeed(speedCtx, via(proxy)); kbps > 0 {
					found[idx].Kbps = kbps
				}
			}
		})
	}
	group.Wait()
}

// seedPlaced is a server that also has to show where sites see it. The phone keeps only the country, see places.go.
type seedPlaced struct {
	C.Proxy
	at *atomic.Pointer[exit]
}

func (p seedPlaced) URLTest(ctx context.Context, address string, expected utils.IntRanges[uint16]) (uint16, error) {
	delay, err := p.Proxy.URLTest(ctx, address, expected)
	if err != nil || delay == 0 {
		return delay, err
	}
	if found := seen(via(p.Proxy)); found != nil {
		p.at.Store(found)
	}
	return delay, nil
}

// placedNodes reads a list of nodes and writes the position, milliseconds, exit country, exit address,
// and optional download speed (kbps) of those that have opened a page.
// Country is empty when sites did not report one or WARP was on.
func placedNodes(from io.Reader, to io.Writer, limit time.Duration) error {
	var r openRequest
	if err := json.NewDecoder(from).Decode(&r.Nodes); err != nil {
		return err
	}
	r.Pick = -1
	markSeedStrangers(&r)
	r.install()
	_, proxies, _ := r.prepare(-1)
	behind := make(map[int]*atomic.Pointer[exit], len(proxies))
	for at, proxy := range proxies {
		behind[at] = new(atomic.Pointer[exit])
		proxies[at] = seedPlaced{proxy, behind[at]}
	}
	deadline := time.Now().Add(limit)
	ctx, cancel := context.WithDeadline(context.Background(), deadline)
	defer cancel()
	found := []placedResult{}
	for _, row := range surveyed(ctx, pace{48, 96, nodeTimeout}, proxies, func(int) string { return testURL }, 0, func([]tested) {}) {
		if row.delay > 0 {
			result := placedResult{At: row.at, Delay: row.delay}
			if place := behind[row.at].Load(); place != nil {
				result.Country, result.Exit = place.Country, place.Address
			}
			found = append(found, result)
		}
	}
	measurePlacedSpeeds(ctx, seedSpeedLimit(time.Until(deadline)), proxies, found)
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
// Keep the totals separate so stdout remains a list of working proxies only.
func checkProxies(from io.Reader, to, totals io.Writer, limit time.Duration, dial dialing) error {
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
	var tested, forged int
	defer func() { fmt.Fprintf(totals, "tested=%d forged=%d\n", tested, forged) }()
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
	finishJob := func(job proxyJob, row *proxyFound, answered, bad bool) {
		mu.Lock()
		defer mu.Unlock()
		delete(busy, job.addr.Addr())
		tested++
		if bad {
			forged++
		}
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
				row, answered, bad := tryProxy(ctx, dial, job.addr, job.kinds, "")
				finishJob(job, row, answered, bad)
			}
		})
	}
	group.Wait()
	slices.SortFunc(found, func(a, b proxyResult) int { return a.At - b.At })
	return json.NewEncoder(to).Encode(found)
}
