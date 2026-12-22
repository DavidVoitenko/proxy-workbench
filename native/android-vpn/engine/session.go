// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"io"
	"net/netip"
	"net/url"
	"slices"
	"sort"
	"strconv"
	"sync"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/common/utils"
	"github.com/metacubex/mihomo/component/resolver"
	"github.com/metacubex/mihomo/config"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/hub/executor"
	"github.com/metacubex/mihomo/listener"
	"github.com/metacubex/mihomo/tunnel"
)

type tested struct {
	at    int
	delay int
}

// survey measures the outbounds in parallel. It stops after the wanted number of
// answers or shortly after the first one, so a long list does not delay a
// connection. Zero waits for every result.
func survey(ctx context.Context, limit time.Duration, proxies map[int]C.Proxy, urls func(int) string, want int, progress func([]tested)) []tested {
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	queue := make([]int, 0, len(proxies))
	for at := range proxies {
		queue = append(queue, at)
	}
	sort.Ints(queue)
	jobs, results := make(chan int), make(chan tested, len(queue))
	for range min(parallel, len(queue)) {
		go func() {
			for at := range jobs {
				results <- tested{at, measure(ctx, limit, proxies[at], urls(at))}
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
	var enough <-chan time.Time
	tick := time.NewTicker(500 * time.Millisecond)
	defer tick.Stop()
	alive, shown := 0, 0
	for len(rows) < len(queue) {
		select {
		case row := <-results:
			rows = append(rows, row)
			if row.delay > 0 {
				if alive++; alive == want {
					return rows
				}
				if alive == 1 && want > 0 {
					enough = time.After(grace)
				}
			}
		case <-enough:
			return rows
		case <-tick.C:
			if len(rows) > shown {
				shown = len(rows)
				progress(rows)
			}
		case <-ctx.Done():
			return rows
		}
	}
	return rows
}

// patient lets every form of the first bytes have its turn. One test of Mihomo
// ends with its own handshake limit, the next one continues with the form that is due.
type patient struct{ C.Proxy }

func (p patient) URLTest(ctx context.Context, address string, expected utils.IntRanges[uint16]) (delay uint16, err error) {
	for range 2 {
		if delay, err = p.Proxy.URLTest(ctx, address, expected); err == nil {
			return
		}
	}
	return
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

// measure returns zero without an answer. A panic of the core costs one node, not the session.
func measure(ctx context.Context, limit time.Duration, node C.Proxy, address string) (delay int) {
	defer func() {
		if recover() != nil {
			delay = 0
		}
	}()
	attempt, stop := context.WithTimeout(ctx, limit)
	defer stop()
	if result, err := node.URLTest(attempt, address, nil); err == nil {
		delay = int(result)
	}
	return
}

// serve answers a check with a report and one result. A session continues
// until no kept node answers, then the parent starts a new selection.
func (r openRequest) serve(conn io.Writer, fd int) {
	names, sites := r.resolvers()
	resolver.DisableIPv6 = false
	resolver.DefaultResolver, resolver.ProxyServerHostResolver, resolver.DirectHostResolver = names, names, names

	nodes := map[int]map[string]any{}
	proxies := map[int]C.Proxy{}
	refused := [][2]int{}
	for at, raw := range r.Nodes {
		if r.Pick >= 0 && fd != checkOnly && at != r.Pick {
			continue
		}
		item, err := clean(raw, "n"+strconv.Itoa(at))
		if err == nil {
			proxies[at], err = adapter.ParseProxy(item)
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
	view := func(now int, rows []tested) report {
		view := report{Now: now, Rows: slices.Clone(refused)}
		for _, row := range rows {
			view.Rows = append(view.Rows, [2]int{row.at, row.delay})
		}
		return view
	}
	if len(r.Nodes) > 0 && fd != checkOnly {
		// Learn about the encrypted servers now, or the first site would wait for them.
		go func() {
			ctx, cancel := context.WithTimeout(context.Background(), 2*secureTime)
			defer cancel()
			if address, err := url.Parse(testURL); err == nil {
				_, _ = names.LookupIPv4(ctx, address.Hostname())
			}
		}()
	}
	urls := func(int) string { return testURL }
	want, limit := keep, nodeTimeout
	if len(r.Nodes) == 0 {
		cfg, err := r.config(checkOnly, nil)
		if err != nil {
			return
		}
		// One answer proves that names resolve and connections work. A check looks at blocked sites.
		want = 1
		addresses, direct := usualURLs, cfg.Proxies[openDirect]
		if fd == checkOnly {
			addresses, direct = siteURLs, patient{direct}
			limit = time.Duration(len(serverless)+1) * answerTime
		}
		urls = func(at int) string { return addresses[at] }
		for at := range addresses {
			proxies[at] = direct
		}
	}
	if fd == checkOnly {
		want = 0
	}
	rows := survey(context.Background(), limit, proxies, urls, want, func(rows []tested) { view(-1, rows).send(conn) })
	if len(r.Nodes) > 0 {
		for _, proxy := range proxies {
			proxy.Close()
		}
	}
	best := slices.DeleteFunc(slices.Clone(rows), func(row tested) bool { return row.delay == 0 })
	slices.SortStableFunc(best, func(a, b tested) int { return a.delay - b.delay })
	first := -1
	if len(best) > 0 && len(r.Nodes) > 0 {
		first = best[0].at
	}
	if view(first, rows).send(conn) != nil {
		return
	}
	// Without a server nothing leaves in another way than before, so a network that
	// opens only listed sites keeps those sites.
	if len(best) == 0 && (len(r.Nodes) > 0 || fd == checkOnly) {
		_, _ = conn.Write([]byte{'!'})
		return
	}
	if fd == checkOnly {
		_, _ = conn.Write([]byte{'+'})
		return
	}
	var members []map[string]any
	if len(r.Nodes) > 0 {
		for _, row := range best[:min(keep, len(best))] {
			members = append(members, nodes[row.at])
		}
	}
	cfg, err := r.config(fd, members)
	if err != nil {
		return
	}
	if !r.begin(cfg, names, sites) {
		return
	}
	r.watch(conn, cfg, rows, view)
}

// begin replaces the core's resolvers before the first test or packet can use them.
func (r openRequest) begin(cfg *config.Config, names, sites resolver.Resolver) bool {
	tun, providers := cfg.General.Tun, cfg.Providers
	cfg.General.Tun.Enable, cfg.Providers = false, nil
	executor.ApplyConfig(cfg, true)
	resolver.ProxyServerHostResolver, resolver.DirectHostResolver = names, sites
	if !r.Everything {
		// WireGuard resolves the names of sites itself and has no other way when the encrypted
		// servers are blocked. In the full mode the profile already asks them through the node.
		resolver.DefaultResolver = sites
	}
	var starting sync.WaitGroup
	for _, node := range cfg.Proxies {
		if node.Type() == C.WireGuard {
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

func (r openRequest) watch(conn io.Writer, cfg *config.Config, rows []tested, view func(int, []tested) report) {
	group, _ := cfg.Proxies[autoGroup].(*adapter.Proxy)
	members := map[int]C.Proxy{}
	for name, proxy := range cfg.Proxies {
		if at := position(name); at >= 0 {
			members[at] = proxy
		}
	}
	shown, sent := -1, time.Time{}
	for {
		if group != nil {
			now := group.ProxyAdapter.(relay).current()
			if !slices.ContainsFunc(maps(members), func(p C.Proxy) bool { return p.AliveForTestUrl(testURL) }) {
				fresh := survey(context.Background(), nodeTimeout, members, func(int) string { return testURL }, 0, func([]tested) {})
				if !slices.ContainsFunc(fresh, func(row tested) bool { return row.delay > 0 }) {
					_, _ = conn.Write([]byte{'!'})
					return
				}
				rows = fresh
			}
			if now != shown {
				if view(now, rows).send(conn) != nil {
					return
				}
				shown = now
			}
		}
		if time.Since(sent) > 10*time.Minute {
			if _, err := conn.Write([]byte{'+'}); err != nil {
				return
			}
			sent = time.Now()
		}
		time.Sleep(20 * time.Second)
	}
}

func maps(m map[int]C.Proxy) (values []C.Proxy) {
	for _, value := range m {
		values = append(values, value)
	}
	return
}
