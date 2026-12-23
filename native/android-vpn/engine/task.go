// SPDX-License-Identifier: GPL-3.0-only
// Task-aware candidate measurement and ranking: bounded video downloads (at most 1 MB each,
// skipped on metered networks) and multi-probe STUN UDP delay and spread for calls and games.

package main

import (
	"cmp"
	"context"
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"maps"
	"net"
	"net/http"
	"slices"
	"strconv"
	"sync"
	"time"

	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
)

var (
	taskBudget         = 6 * time.Second
	taskCandidates     = 5
	taskVideoBytes     = int64(1_000_000)
	taskVideoMinBytes  = int64(64 << 10)
	taskVideoWait      = 4 * time.Second
	taskVideoMinKbps   = 2000
	taskUdpProbes      = 4
	taskUdpWait        = 1200 * time.Millisecond
	taskCallsMaxMs     = 250
	taskCallsMaxSpread = 80
	taskGamesMaxMs     = 180
	taskGamesMaxSpread = 60
)

func validTask(task string) bool {
	return task == "" || task == "video" || task == "calls" || task == "games"
}

// measureTaskVideo runs at most one bounded download (<= taskVideoBytes) through dial.
// It returns measured kbps, or 0 when unreachable, too short, or a broken burst.
func measureTaskVideo(ctx context.Context, dial dialing) int {
	if ctx.Err() != nil || taskVideoBytes <= 0 || taskVideoWait <= 0 {
		return 0
	}
	limitBytes := min(taskVideoBytes, int64(1_000_000))
	reqCtx, cancel := context.WithTimeout(ctx, taskVideoWait)
	defer cancel()
	client := siteClient(dial, taskVideoWait)
	defer client.CloseIdleConnections()
	for _, source := range speedSources {
		if reqCtx.Err() != nil {
			return 0
		}
		address := source.Down
		if !source.Range {
			address = fmt.Sprintf(source.Down, limitBytes)
		}
		req, err := http.NewRequestWithContext(reqCtx, http.MethodGet, address, nil)
		if err != nil {
			continue
		}
		req.Header.Set("User-Agent", "WorkbenchVPN")
		if source.Range {
			req.Header.Set("Range", fmt.Sprintf("bytes=0-%d", max(limitBytes, 1)-1))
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
		body := io.LimitReader(reply.Body, limitBytes)
		buf := make([]byte, 32<<10)
		var got int64
		var readErr error
		for got < limitBytes {
			n, err := body.Read(buf)
			got += int64(n)
			if err != nil {
				readErr = err
				break
			}
			if reqCtx.Err() != nil {
				readErr = reqCtx.Err()
				break
			}
		}
		took := time.Since(began)
		reply.Body.Close()
		if got < taskVideoMinBytes {
			return 0
		}
		if got < limitBytes && readErr != nil &&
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

// measureTaskUDP sends up to taskUdpProbes small STUN Binding Requests through node
// and returns median round-trip ms and spread (max-min ms), or (noCalls, -1) if none replies.
func measureTaskUDP(ctx context.Context, node C.Proxy, servers []string) (delayMs, spreadMs int) {
	if node == nil || !node.SupportUDP() || len(servers) == 0 || ctx.Err() != nil || taskUdpProbes <= 0 {
		return noCalls, -1
	}
	for _, server := range servers {
		if ctx.Err() != nil {
			return noCalls, -1
		}
		host, text, err := net.SplitHostPort(server)
		if err != nil {
			continue
		}
		port, err := strconv.ParseUint(text, 10, 16)
		if err != nil || port == 0 {
			continue
		}
		resCtx, resCancel := context.WithTimeout(ctx, taskUdpWait)
		address, err := resolver.ResolveIPv4(resCtx, host)
		resCancel()
		if err != nil {
			continue
		}
		m := &C.Metadata{NetWork: C.UDP, Host: host, DstIP: address, DstPort: uint16(port)}
		conn, err := node.ListenPacketContext(ctx, m)
		if err != nil {
			continue
		}
		samples := probeStunSamples(ctx, conn, m.UDPAddr(), taskUdpProbes, taskUdpWait)
		conn.Close()
		if len(samples) == 0 {
			continue
		}
		slices.Sort(samples)
		median := samples[len(samples)/2]
		spread := samples[len(samples)-1] - samples[0]
		return median, spread
	}
	return noCalls, -1
}

func probeStunSamples(ctx context.Context, conn net.PacketConn, addr net.Addr, probes int, wait time.Duration) []int {
	if addr == nil || probes <= 0 {
		return nil
	}
	var samples []int
	buffer := make([]byte, 2048)
	for range probes {
		if ctx.Err() != nil {
			break
		}
		deadline := time.Now().Add(wait)
		if d, ok := ctx.Deadline(); ok && d.Before(deadline) {
			deadline = d
		}
		question := append(binary.BigEndian.AppendUint32([]byte{0, 1, 0, 0}, stunMagic), random(12)...)
		began := time.Now()
		if _, err := conn.WriteTo(question, addr); err != nil {
			break
		}
		if err := conn.SetReadDeadline(deadline); err != nil {
			break
		}
		for {
			n, _, err := conn.ReadFrom(buffer)
			if err != nil {
				break
			}
			if !stunAnswer(buffer[:n], question) {
				continue
			}
			samples = append(samples, max(1, int(time.Since(began)/time.Millisecond)))
			break
		}
	}
	return samples
}

func taskFits(task string, kbps, udpMs, spreadMs int) bool {
	switch task {
	case "video":
		return kbps >= taskVideoMinKbps
	case "calls":
		return udpMs > 0 && udpMs <= taskCallsMaxMs && spreadMs >= 0 && spreadMs <= taskCallsMaxSpread
	case "games":
		return udpMs > 0 && udpMs <= taskGamesMaxMs && spreadMs >= 0 && spreadMs <= taskGamesMaxSpread
	}
	return false
}

// evaluateTask measures the top taskCandidates nodes in parallel under taskBudget
// and puts those that fit the task first. Never drops candidates; returns matched=false on fallback.
func (r openRequest) evaluateTask(ctx context.Context, proxies map[int]C.Proxy, candidates []int, unverified func(int) bool) (ordered []int, kbps, udp, spread map[int]int, matched bool) {
	if r.Task == "" || len(candidates) == 0 || (r.Task == "video" && r.TaskMetered) {
		return candidates, nil, nil, nil, true
	}
	sample := candidates[:min(len(candidates), taskCandidates)]
	budgetCtx, cancel := context.WithTimeout(ctx, taskBudget)
	defer cancel()

	kbps = map[int]int{}
	udp = map[int]int{}
	spread = map[int]int{}
	var mu sync.Mutex
	var group sync.WaitGroup
	for _, at := range sample {
		proxy := proxies[at]
		if proxy == nil {
			continue
		}
		group.Go(func() {
			defer func() { _ = recover() }()
			if r.Task == "video" {
				rate := measureTaskVideo(budgetCtx, via(proxy))
				if rate > 0 {
					mu.Lock()
					kbps[at] = rate
					mu.Unlock()
				}
				return
			}
			d, s := measureTaskUDP(budgetCtx, proxy, stunServers)
			mu.Lock()
			udp[at] = d
			if d > 0 {
				spread[at] = s
			}
			mu.Unlock()
		})
	}
	group.Wait()

	var fit, rest []int
	for _, at := range candidates {
		if taskFits(r.Task, kbps[at], udp[at], spread[at]) {
			fit = append(fit, at)
		} else {
			rest = append(rest, at)
		}
	}
	if len(fit) == 0 {
		return candidates, kbps, udp, spread, false
	}
	slices.SortStableFunc(fit, func(a, b int) int {
		ua, ub := unverified != nil && unverified(a), unverified != nil && unverified(b)
		if r.Task == "video" {
			ea, eb := kbps[a], kbps[b]
			if ua {
				ea = (ea * 85) / 100
			}
			if ub {
				eb = (eb * 85) / 100
			}
			if c := cmp.Compare(eb, ea); c != 0 {
				return c
			}
			if ua != ub {
				if ua {
					return 1
				}
				return -1
			}
			return cmp.Compare(kbps[b], kbps[a])
		}
		weight := 1
		if r.Task == "calls" {
			weight = 2
		}
		sa, sb := max(0, spread[a]), max(0, spread[b])
		ra := udp[a] + weight*sa
		rb := udp[b] + weight*sb
		if ua {
			ra += 120
		}
		if ub {
			rb += 120
		}
		if c := cmp.Compare(ra, rb); c != 0 {
			return c
		}
		if r.Task == "calls" {
			return cmp.Or(cmp.Compare(sa, sb), cmp.Compare(udp[a], udp[b]))
		}
		return cmp.Or(cmp.Compare(udp[a], udp[b]), cmp.Compare(sa, sb))
	})
	return append(fit, rest...), kbps, udp, spread, true
}

// rankForTask puts the servers first that are known to fit the task. It asks nobody: when the server in use has died, a call
// must not wait for measurements. learn has made them before, while everything worked.
func (p *pilot) rankForTask(order []int) []int {
	p.taskMissed = false
	if p.request.Task == "" || len(order) == 0 || p.fit == nil {
		return order
	}
	list := slices.Clone(order)
	slices.SortStableFunc(list, func(a, b int) int {
		ra, rb := p.fit[a], p.fit[b]
		if ra == 0 || rb == 0 {
			return cmp.Compare(rb, ra) // one that does not fit has no rank
		}
		return cmp.Compare(ra, rb)
	})
	p.taskMissed = p.fit[list[0]] == 0
	return list
}

// ranks turns an evaluation into the places of the servers that fit, from 1.
func (r openRequest) ranks(order []int, kbps, udp, spread map[int]int) map[int]int {
	fit := map[int]int{}
	for _, at := range order {
		if taskFits(r.Task, kbps[at], udp[at], spread[at]) {
			fit[at] = len(fit) + 1
		}
	}
	return fit
}

// Variables only for the loopback tests.
var (
	taskLearns = 15 * time.Minute // between two evaluations of the spare servers, for small questions
	taskLoads  = 2 * time.Hour    // and for those that download something
)

// learn measures the servers for the task in the background, so that the next one is known before it is wanted.
func (p *pilot) learnTask() {
	every := taskLearns
	if p.request.Task == "video" {
		every = taskLoads
	}
	if p.request.Task == "" || p.request.isSealed() || p.request.Task == "video" && p.request.TaskMetered || len(p.members) < 2 ||
		!p.running || p.chosen < 0 || p.busy || asleep.Load() || time.Since(p.learnt) < every {
		return
	}
	p.learnt = time.Now()
	members, order := maps.Clone(p.members), p.ranked()
	go func() {
		order, kbps, udp, spread, _ := p.request.evaluateTask(context.Background(), members, order, func(at int) bool {
			return at >= 0 && at < len(p.request.Nodes) && nodeUnverified(p.request.Nodes[at])
		})
		p.fits <- p.request.ranks(order, kbps, udp, spread)
	}()
}

// fitted takes the places over. A server that does not fit is left only while no app uses the connection.
func (p *pilot) fitted(fit map[int]int) {
	p.fit = fit
	order := p.rankForTask(p.ranked())
	if before := p.chosen; p.running && before >= 0 && len(order) > 0 && fit[before] == 0 && fit[order[0]] > 0 && !p.busy {
		if p.use(order[0]); p.test(false) == 0 {
			p.use(before)
		}
	}
	p.taskMissed = p.chosen >= 0 && fit[p.chosen] == 0
	if p.running {
		p.send()
	}
}

func (c *couple) measureTask(ctx context.Context, proxy C.Proxy, task string, metered bool) {
	if c == nil || proxy == nil || task == "" || (task == "video" && metered) {
		return
	}
	limit := min(taskBudget/2, 3*time.Second)
	tCtx, cancel := context.WithTimeout(ctx, limit)
	defer cancel()
	if task == "video" {
		c.kbps = measureTaskVideo(tCtx, via(proxy))
		return
	}
	d, s := measureTaskUDP(tCtx, proxy, stunServers)
	c.udpMs = d
	if d > 0 {
		c.spreadMs = s
	}
}

func chosenPairsForTask(found []couple, task string, metered bool) ([]couple, bool) {
	if task == "" || len(found) == 0 || (task == "video" && metered) {
		return chosenPairs(found), true
	}
	var fit, rest []couple
	for _, pair := range found {
		if taskFits(task, pair.kbps, pair.udpMs, pair.spreadMs) {
			fit = append(fit, pair)
		} else {
			rest = append(rest, pair)
		}
	}
	if len(fit) == 0 {
		return chosenPairs(found), false
	}
	slices.SortStableFunc(fit, func(a, b couple) int {
		if task == "video" {
			ea, eb := a.kbps, b.kbps
			if a.unverified {
				ea = (ea * 85) / 100
			}
			if b.unverified {
				eb = (eb * 85) / 100
			}
			if c := cmp.Compare(eb, ea); c != 0 {
				return c
			}
			return cmp.Compare(b.kbps, a.kbps)
		}
		weight := 1
		if task == "calls" {
			weight = 2
		}
		ra := a.udpMs + weight*max(0, a.spreadMs)
		rb := b.udpMs + weight*max(0, b.spreadMs)
		if a.unverified {
			ra += 120
		}
		if b.unverified {
			rb += 120
		}
		if c := cmp.Compare(ra, rb); c != 0 {
			return c
		}
		return cmp.Or(cmp.Compare(a.udpMs, b.udpMs), cmp.Compare(a.spreadMs, b.spreadMs))
	})
	var list, later []couple
	for _, pair := range fit {
		if slices.ContainsFunc(list, func(other couple) bool { return other.First == pair.First }) {
			later = append(later, pair)
		} else {
			list = append(list, pair)
		}
	}
	list = append(list, later...)
	for _, pair := range chosenPairs(rest) {
		if len(list) >= maxPairs {
			break
		}
		list = append(list, pair)
	}
	return list[:min(maxPairs, len(list))], true
}

func pairList(values map[int]int) [][2]int {
	if len(values) == 0 {
		return nil
	}
	var out [][2]int
	for at, val := range values {
		if val != 0 {
			out = append(out, [2]int{at, val})
		}
	}
	return out
}

func spreadList(values map[int]int) [][2]int {
	if len(values) == 0 {
		return nil
	}
	var out [][2]int
	for at, val := range values {
		if val >= 0 {
			out = append(out, [2]int{at, val})
		}
	}
	slices.SortFunc(out, func(a, b [2]int) int { return cmp.Compare(a[0], b[0]) })
	return out
}
