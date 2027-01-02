// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"cmp"
	"context"
	"errors"
	"io"
	"maps"
	"net/netip"
	"net/url"
	"slices"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/common/utils"
	"github.com/metacubex/mihomo/component/resolver"
	"github.com/metacubex/mihomo/config"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/hub/executor"
	"github.com/metacubex/mihomo/listener"
	"github.com/metacubex/mihomo/tunnel"
)

type tested struct {
	at     int
	delay  int  // zero without an answer
	denied bool // the server answered and refused
}

const untested = -1 // the delay of a node that has not been asked yet

const soonest = 100 * time.Millisecond // between two reports about servers that have answered

// survey measures the outbounds in parallel. It stops after the wanted number of
// answers or shortly after the first one, so a long list does not delay a
// connection. Zero waits for every result. The positions in first go before the others.
// Most nodes of a public list are dead, and each would keep its place for the whole limit. After
// some silence the next test begins beside it, up to twice as many, or a slow network would choke.
func survey(ctx context.Context, limit time.Duration, proxies map[int]C.Proxy, urls func(int) string, want int, progress func([]tested), first ...int) []tested {
	return surveyed(ctx, pace{parallel, 2 * parallel, limit}, proxies, urls, want, progress, first...)
}

// pace is how many tests begin together, how many may run, and how long each of them may take.
type pace struct {
	lanes, most int
	limit       time.Duration
}

// patient suits a line on which one greeting takes seconds. Many at once would choke it.
func patient() pace { return pace{4, 4, 12 * nodeTimeout / 5} }

func surveyPace(slow, light bool, limit time.Duration) pace {
	if slow {
		return pace{patient().lanes, patient().most, limit}
	}
	if light {
		return pace{8, 12, limit}
	}
	return pace{parallel, 2 * parallel, limit}
}

func isUDPProxy(p C.Proxy) bool {
	if p == nil {
		return false
	}
	switch p.Type() {
	case C.Hysteria, C.Hysteria2, C.Tuic, C.WireGuard, C.ShadowQuic:
		return true
	}
	return false
}

func surveyed(ctx context.Context, speed pace, proxies map[int]C.Proxy, urls func(int) string, want int, progress func([]tested), first ...int) []tested {
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	queue := make([]int, 0, len(proxies))
	for at := range proxies {
		queue = append(queue, at)
	}
	sort.Ints(queue)
	for _, at := range first {
		if place := slices.Index(queue, at); place > 0 {
			queue = slices.Insert(slices.Delete(queue, place, place+1), 0, at)
		}
	}
	var udpFailed, udpAnswered, tcpAnswered atomic.Int32
	jobs, results, places := make(chan int), make(chan tested, len(queue)), make(chan struct{}, speed.most)
	for range min(speed.lanes, len(queue)) {
		go func() {
			for at := range jobs {
				places <- struct{}{}
				done := make(chan struct{})
				go func() {
					defer func() { <-places; close(done) }()
					node := proxies[at]
					udp := isUDPProxy(node)
					limit := speed.limit
					if udp && udpFailed.Load() >= 4 && udpAnswered.Load() == 0 && tcpAnswered.Load() >= 2 {
						limit = min(limit, max(time.Second, limit/3))
					}
					delay, err := measure(ctx, limit, node, urls(at))
					if delay > 0 {
						if udp {
							udpAnswered.Add(1)
						} else {
							tcpAnswered.Add(1)
						}
					} else if udp {
						udpFailed.Add(1)
					}
					results <- tested{at, delay, denied(err)}
				}()
				select {
				case <-done:
				case <-time.After(patience):
				}
			}
		}()
	}
	go func() {
		defer close(jobs)
		for _, at := range queue {
			select {
			case jobs <- at:
			case <-ctx.Done():
				return
			}
		}
	}()
	var rows []tested
	var ready <-chan time.Time
	tick := time.NewTicker(500 * time.Millisecond)
	defer tick.Stop()
	alive, shown := 0, 0
	told := time.Now().Add(-soonest) // a server that answers is told at once, because somebody waits for it. The dead ones can wait
	waiting := slices.ContainsFunc(first, func(at int) bool { return proxies[at] != nil })
	for len(rows) < len(queue) {
		select {
		case row := <-results:
			rows = append(rows, row)
			asked := slices.Contains(first, row.at)
			if asked {
				waiting = false
			}
			if row.delay > 0 {
				if alive++; time.Since(told) >= soonest && len(rows) < len(queue) { // after the last one the caller tells it
					told, shown = time.Now(), len(rows)
					progress(rows)
				}
			}
			if want == 0 || alive == 0 {
				continue
			}
			// All began together, so a node that needs more than twice the time of this one is no better.
			rest := min(grace, time.Duration(row.delay)*time.Millisecond+300*time.Millisecond)
			switch {
			case alive == want && row.delay > 0 && !waiting:
				return rows
			case asked:
				ready = time.After(rest / 3)
			case alive == want && row.delay > 0:
				ready = time.After(rest)
			case alive == 1 && row.delay > 0 && waiting: // sites keep the address they know, even of a slower node
				ready = time.After(grace)
			case alive == 1 && row.delay > 0:
				ready = time.After(rest)
			}
		case <-ready:
			return rows
		case <-tick.C:
			if len(rows) > shown {
				told, shown = time.Now(), len(rows)
				progress(rows)
			}
		case <-ctx.Done():
			return rows
		}
	}
	return rows
}

// woken starts a WireGuard node before its test. The device drops every packet until it
// runs. A TCP packet is repeated, a DNS question inside the tunnel is not.
type woken struct{ C.Proxy }

func (w woken) URLTest(ctx context.Context, address string, expected utils.IntRanges[uint16]) (uint16, error) {
	wake(ctx, w.Proxy)
	return w.Proxy.URLTest(ctx, address, expected)
}

func wake(ctx context.Context, node C.Proxy) {
	ctx, cancel := context.WithTimeout(ctx, 300*time.Millisecond)
	defer cancel()
	conn, err := node.DialContext(ctx, &C.Metadata{NetWork: C.TCP, DstIP: netip.AddrFrom4([4]byte{1, 1, 1, 1}), DstPort: 443})
	if err == nil {
		conn.Close()
	}
}

// whole is a server that also has to carry more than the first kilobytes. Filters let foreign servers answer and then
// stop every connection, and such a server opens no page.
type whole struct {
	C.Proxy
	cut *atomic.Bool
}

func (w whole) URLTest(ctx context.Context, address string, expected utils.IntRanges[uint16]) (uint16, error) {
	delay, err := w.Proxy.URLTest(ctx, address, expected)
	if err != nil || delay == 0 {
		return delay, err
	}
	got := trip(via(w.Proxy), address, nodeTimeout, true)
	if got == 0 {
		return 0, errNode
	}
	w.cut.Store(got == halfway)
	return delay, nil
}

// measure returns zero without an answer. A panic of the core costs one node, not the session.
func measure(ctx context.Context, limit time.Duration, node C.Proxy, address string) (delay int, err error) {
	defer func() {
		if recover() != nil {
			delay, err = 0, errNode
		}
	}()
	attempt, stop := context.WithTimeout(ctx, limit)
	defer stop()
	result, err := node.URLTest(attempt, address, nil)
	if err == nil {
		delay = int(result)
	}
	return
}

// oneByOne tests sealed ways. All of them carry the same key of Cloudflare, whose server answers only the one that has
// greeted it last: two at a time would take the answers from each other. It ends at the first that works, unless all are
// asked, and a way that was tested is closed before the next one greets.
func oneByOne(ctx context.Context, limit time.Duration, proxies map[int]C.Proxy, first int, all bool) (rows []tested) {
	queue := slices.Sorted(maps.Keys(proxies))
	if place := slices.Index(queue, first); place > 0 {
		queue = slices.Insert(slices.Delete(queue, place, place+1), 0, first)
	}
	for _, at := range queue {
		delay, err := measure(ctx, limit, proxies[at], testURL)
		rows = append(rows, tested{at, delay, denied(err)})
		proxies[at].Close()
		delete(proxies, at)
		time.Sleep(warpPause)
		if delay > 0 && !all {
			break
		}
	}
	return
}

// denied tells that a server answered and refused, so the failure says nothing about the network.
func denied(err error) bool {
	return err != nil && !errors.Is(err, context.DeadlineExceeded) && (errors.Is(err, syscall.ECONNREFUSED) ||
		strings.Contains(err.Error(), "connection refused") || strings.Contains(err.Error(), "authentication"))
}

// prepare cleans the nodes of a request and builds the outbounds to test.
func (r openRequest) prepare(only int) (nodes map[int]map[string]any, proxies map[int]C.Proxy, refused [][2]int) {
	nodes, proxies = map[int]map[string]any{}, map[int]C.Proxy{}
	for at, raw := range r.Nodes {
		if only >= 0 && at != only {
			continue
		}
		if slices.Contains(r.Bad, at) {
			refused = append(refused, [2]int{at, -1})
			continue
		}
		var item map[string]any
		var err error
		if raw["type"] == kindTor {
			if r.gate == nil || r.Double != nil {
				refused = append(refused, [2]int{at, -1})
				continue
			}
			item = torNode("n" + strconv.Itoa(at))
			proxies[at], err = adapter.ParseProxy(item, adapter.WithDialerForAPI(*r.gate))
		} else if item, err = r.outer(raw, at); err == nil {
			if r.CheckedOnly && r.unverified(at, item) {
				refused = append(refused, [2]int{at, -1})
				continue
			}
			proxies[at], err = outboundOf(item)
		}
		if err == nil && proxies[at].Type() == C.WireGuard {
			proxies[at] = woken{proxies[at]}
		}
		if err != nil {
			delete(proxies, at)
			refused = append(refused, [2]int{at, -1})
			continue
		}
		nodes[at] = item
	}
	return
}

func (r openRequest) install() (names, sites *ordered) {
	names, sites = r.resolvers()
	if pinnedNames != nil {
		names, sites = pinnedNames, pinnedNames
	}
	resolver.DisableIPv6 = false
	resolver.DefaultResolver, resolver.ProxyServerHostResolver, resolver.DirectHostResolver = names, r.afar(names), names
	return
}

// serve answers a check with a report and one result. A session continues until
// the parent ends it or asks for a new selection with '!'.
func (r openRequest) serve(conn io.Writer, fd int) {
	if fd != checkOnly {
		r = r.strict()
	}
	names, sites := r.install()
	if r.Double != nil && len(r.Nodes) == 0 { // the person has chosen two servers, so there is no way without any
		if (report{Now: -1, Why: "keys"}).send(conn) == nil {
			_, _ = conn.Write([]byte{'!'})
		}
		return
	}
	if len(r.Nodes) == 0 && r.Hide && fd != checkOnly { // the app never asks for that, and it would show the address
		if (report{Now: -1, Why: "keys"}).send(conn) == nil {
			_, _ = conn.Write([]byte{'!'})
		}
		return
	}
	if len(r.Nodes) == 0 {
		if fd == checkOnly {
			r.checkSites(conn)
		} else if cfg, err := r.config(fd, nil); err == nil && r.begin(cfg, names, sites) {
			// Without a server nothing leaves in another way than before, so a network that
			// opens only listed sites keeps those sites, and the start waits for nothing.
			r.pilot(conn, cfg, nil, nil).fly(names)
		}
		return
	}
	if fd == checkOnly && r.Double != nil {
		r.seek(conn)
		return
	}
	if r.Tor != nil {
		way, why := r.enter(conn, names)
		if way == nil {
			if (report{Now: -1, Why: why}).send(conn) == nil {
				_, _ = conn.Write([]byte{'!'})
			}
			return
		}
		defer way.close()
		r.gate = &gateway{passage{outbound.NewDirectWithOption(outbound.DirectOption{Name: gateOut}), way.socket}}
	}
	only := r.Pick
	if fd == checkOnly {
		only = -1
	} else {
		// Learn about the encrypted servers now, or the first site would wait for them.
		go func() {
			ctx, cancel := context.WithTimeout(context.Background(), 2*secureTime)
			defer cancel()
			if address, err := url.Parse(testURL); err == nil {
				_, _ = names.LookupIPv4(ctx, address.Hostname())
			}
		}()
	}
	nodes, proxies, refused := r.prepare(only)
	cuts, crawling, speed := map[int]*atomic.Bool{}, r.Slow, surveyPace(r.Slow, r.Light, nodeTimeout)
	if fd == checkOnly && r.Whole && !r.Proof { // the proof loads as much through a server, see weighed()
		for at, proxy := range proxies {
			cuts[at] = new(atomic.Bool)
			proxies[at] = whole{proxy, cuts[at]}
		}
	}
	country := func(int) string { return "" }
	if fd == checkOnly && r.Places {
		country = places(proxies)
	}
	udp := func(int) int { return 0 }
	loss := func(int) int { return -1 }
	if fd == checkOnly && r.Calls {
		udp = callTimes(proxies)
		loss = callLoss(proxies)
	}
	view := func(now int, rows []tested) report {
		view := report{Now: now, Rows: slices.Clone(refused), Slow: crawling}
		for _, row := range rows {
			if row.delay == untested {
				continue
			}
			view.Rows = append(view.Rows, [2]int{row.at, row.delay})
			if row.denied {
				view.Denied = append(view.Denied, row.at)
			}
			if cut := cuts[row.at]; cut != nil && row.delay > 0 && cut.Load() {
				view.Cuts = append(view.Cuts, row.at)
			}
			if place := country(row.at); place != "" && row.delay > 0 {
				if view.Places == nil {
					view.Places = map[int]string{}
				}
				view.Places[row.at] = place
			}
			if ms := udp(row.at); ms != 0 && row.delay > 0 {
				view.Udp = append(view.Udp, [2]int{row.at, ms})
				if pct := loss(row.at); pct >= 0 {
					view.Loss = append(view.Loss, [2]int{row.at, pct})
				}
			}
		}
		return view
	}
	// On a line where a greeting takes seconds every server of a check would look dead. The test begins again there, with
	// fewer at a time and more time for each.
	test := func(list map[int]C.Proxy, want int, show func([]tested)) []tested {
		usual := func(int) string { return testURL }
		ctx, calm := context.WithCancel(context.Background())
		defer calm()
		var answered, late atomic.Bool
		if fd == checkOnly && !r.Slow && r.Tor == nil && len(list) > 0 && slowNow != nil {
			go func() {
				// Only while nothing has answered: a server that works is quick enough.
				if slowNow() && !answered.Load() {
					late.Store(true)
					calm()
				}
			}()
		}
		found := surveyed(ctx, speed, list, usual, want, func(rows []tested) {
			if slices.ContainsFunc(rows, func(row tested) bool { return row.delay > 0 }) {
				answered.Store(true)
			}
			show(rows)
		}, r.Prefer-1)
		if !late.Load() || slices.ContainsFunc(found, func(row tested) bool { return row.delay > 0 }) {
			return found
		}
		crawling, speed = true, patient()
		openRequest{Slow: true}.settle()
		show(nil) // the search gives this line more time
		return surveyed(context.Background(), speed, list, usual, want, show, r.Prefer-1)
	}
	if fd == checkOnly && (r.Proof || len(r.Services) > 0) {
		r.meet(conn, proxies, test, func(now int, rows []tested, cut map[int]bool) report {
			found := view(now, rows)
			for _, row := range rows {
				if r.Whole && row.delay > 0 && cut[row.at] {
					found.Cuts = append(found.Cuts, row.at)
				}
			}
			return found
		}, udp)
		return
	}
	var rows []tested
	if alone := order(nodes); len(alone) == 1 && fd != checkOnly {
		// There is nothing to choose. The request through the running core tells whether this one works.
		rows = []tested{{at: alone[0], delay: untested}}
		proxies[alone[0]].Close()
		delete(proxies, alone[0])
	}
	want := keep
	if fd == checkOnly {
		want = 0
	}
	spare := map[int]C.Proxy{}
	for _, at := range r.Spare {
		if proxies[at] != nil && fd != checkOnly {
			spare[at] = proxies[at]
			delete(proxies, at)
		}
	}
	keepForTask := r.Task != "" && !r.isSealed() && !(r.Task == "video" && r.TaskMetered)
	keptProxies := map[int]C.Proxy{}
	for _, list := range []map[int]C.Proxy{proxies, spare} {
		if !slices.ContainsFunc(rows, func(row tested) bool { return row.delay > 0 }) {
			if r.isSealed() {
				rows = append(rows, oneByOne(context.Background(), nodeTimeout, list, r.Prefer-1, fd == checkOnly)...)
				continue
			}
			earlier := rows
			rows = append(rows, test(list, want, func(rows []tested) { view(-1, append(slices.Clone(earlier), rows...)).send(conn) })...)
		}
		for at, proxy := range list {
			if keepForTask {
				keptProxies[at] = proxy
			} else {
				proxy.Close()
			}
		}
	}
	best := slices.DeleteFunc(slices.Clone(rows), func(row tested) bool { return row.delay == 0 })
	// Somebody on the way could stand in for a server that proves nothing. It has to be faster by 300 ms.
	worth := func(row tested) int {
		if r.unverified(row.at, nodes[row.at]) {
			return row.delay + 300
		}
		return row.delay
	}
	slices.SortStableFunc(best, func(a, b tested) int {
		return cmp.Or(worth(a)-worth(b), b.delay-a.delay) // of two that are worth the same, the slower one proves itself
	})
	var taskKbps, taskUdp, taskSpread, taskLoss map[int]int
	taskMissed := false
	var taskFit map[int]int
	if keepForTask && asksForTask(len(best), fd == checkOnly) {
		candidateIDs := make([]int, len(best))
		for i, row := range best {
			candidateIDs[i] = row.at
		}
		rankedIDs, kbpsMap, udpMap, spreadMap, lossMap, matched := r.evaluateTask(context.Background(), keptProxies, candidateIDs, func(at int) bool {
			return r.unverified(at, nodes[at])
		})
		taskKbps, taskUdp, taskSpread, taskLoss = kbpsMap, udpMap, spreadMap, lossMap
		taskMissed = !matched
		if taskKbps != nil || taskUdp != nil {
			taskFit = r.ranks(rankedIDs, taskKbps, taskUdp, taskSpread, taskLoss)
		}
		byAt := make(map[int]tested, len(best))
		for _, row := range best {
			byAt[row.at] = row
		}
		reordered := make([]tested, 0, len(rankedIDs))
		for _, at := range rankedIDs {
			reordered = append(reordered, byAt[at])
		}
		best = reordered
	}
	for _, proxy := range keptProxies {
		proxy.Close()
	}
	if r.Seed != 0 && !r.Calls && r.Task == "" && len(r.Strangers) > 0 && len(best) > 1 {
		keyOf := func(at int) string {
			if at >= 0 && at < len(r.Nodes) {
				return nodeSpreadKey(r.Nodes[at], at)
			}
			return strconv.Itoa(at)
		}
		var own, strange []tested
		for _, row := range best {
			if slices.Contains(r.Strangers, row.at) {
				strange = append(strange, row)
			} else {
				own = append(own, row)
			}
		}
		real := map[int]int{}
		for i, row := range strange {
			real[row.at], strange[i].delay = row.delay, worth(row)
		}
		strange = orderGood(strange, r.Seed, keyOf)
		for i, row := range strange {
			strange[i].delay = real[row.at]
		}
		best = append(own, strange...)
	}
	// The key that worked a minute ago keeps the address that sites have already seen.
	if at := slices.IndexFunc(best, func(row tested) bool { return row.at == r.Prefer-1 }); at > 0 {
		best[0], best[at] = best[at], best[0]
	}
	first := -1
	if len(best) > 0 {
		first = best[0].at
	}
	last := view(first, rows)
	if len(taskKbps) > 0 {
		last.Kbps = pairList(taskKbps)
	}
	if len(taskUdp) > 0 {
		last.Udp = pairList(taskUdp)
	}
	if len(taskSpread) > 0 {
		last.Spread = spreadList(taskSpread)
	}
	if len(taskLoss) > 0 {
		last.Loss = lossList(taskLoss)
	}
	if taskMissed {
		last.TaskMissed = true
	}
	if last.send(conn) != nil {
		return
	}
	if fd == checkOnly {
		_, _ = conn.Write([]byte{map[bool]byte{true: '+', false: '!'}[len(best) > 0]})
		return
	}
	var members []map[string]any
	for _, row := range best[:min(keep, len(best))] {
		members = append(members, nodes[row.at])
	}
	// The rest of the places go to nodes that had no time to answer. A failed node leaves nowhere to go otherwise.
	for _, at := range order(nodes) {
		if len(best) > 0 && len(members) < keep && slices.Contains(r.Spare, at) == slices.Contains(r.Spare, first) &&
			!slices.ContainsFunc(rows, func(row tested) bool { return row.at == at }) {
			members = append(members, nodes[at])
		}
	}
	if len(best) == 0 {
		if r.Everything || len(nodes) == 0 {
			last.Why = r.why(names, "keys")
			if last.send(conn) == nil {
				_, _ = conn.Write([]byte{'!'})
			}
			return
		}
		// Sites that never use a node keep working. Those that need one stay closed.
		for _, at := range order(nodes)[:min(keep, len(nodes))] {
			members = append(members, nodes[at])
		}
	}
	cfg, err := r.config(fd, members)
	if err != nil || !r.begin(cfg, names, sites) {
		return
	}
	watch := r.pilot(conn, cfg, rows, view)
	if taskFit != nil {
		watch.fit, watch.taskMissed, watch.learnt = taskFit, taskMissed, time.Now()
	}
	watch.fly(names)
}

func order[T any](list map[int]T) (keys []int) {
	for key := range list {
		keys = append(keys, key)
	}
	sort.Ints(keys)
	return
}

// checkSites opens the test sites first with ordinary bytes and then with the divided
// ones, so the answer tells whether the bypass is needed here and which form of it works.
func (r openRequest) checkSites(conn io.Writer) {
	result := report{Now: -1, Rows: make([][2]int, len(siteURLs)), Forms: [][2]int{}}
	for at := range siteURLs {
		result.Rows[at] = [2]int{at, 0}
	}
	var mu sync.Mutex
	var group sync.WaitGroup
	alive := false
	for at, address := range siteURLs {
		group.Go(func() {
			delay, form := r.openSite(address)
			mu.Lock()
			defer mu.Unlock()
			result.Rows[at][1] = delay
			if delay > 0 {
				alive = true
				result.Forms = append(result.Forms, [2]int{at, form})
			}
			result.send(conn)
		})
	}
	group.Wait()
	_, _ = conn.Write([]byte{map[bool]byte{true: '+', false: '!'}[alive]})
}

// begin replaces the core's resolvers before the first test or packet can use them.
func (r openRequest) begin(cfg *config.Config, names, sites resolver.Resolver) bool {
	tun, providers := cfg.General.Tun, cfg.Providers
	cfg.General.Tun.Enable, cfg.Providers = false, nil
	executor.ApplyConfig(cfg, true)
	resolver.ProxyServerHostResolver, resolver.DirectHostResolver = r.afar(names), sites
	if group, ok := cfg.Proxies[autoGroup].(*adapter.Proxy); ok && r.Hide && resolver.DefaultService != nil {
		resolver.DefaultService = curtained{resolver.DefaultService, group.ProxyAdapter.(relay)}
	}
	if !r.Everything {
		// WireGuard resolves the names of sites itself and has no other way when the encrypted
		// servers are blocked. In the full mode the profile already asks them through the node.
		resolver.DefaultResolver = sites
	}
	var starting sync.WaitGroup
	for _, node := range cfg.Proxies {
		// A sealed way greets only when its turn comes, see oneByOne: a spare that has greeted together with the first one
		// would wait 15 seconds for answers that go to somebody else.
		if node.Type() == C.WireGuard && !r.isSealed() {
			starting.Go(func() { wake(context.Background(), node) })
		}
	}
	starting.Wait()
	for _, provider := range providers {
		_ = provider.Initial()
	}
	if tun.Enable {
		listener.ReCreateTun(tun, tunnel.Tunnel)
	}
	return listener.GetTunConf().Enable
}
