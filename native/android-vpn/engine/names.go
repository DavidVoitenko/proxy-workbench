// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"errors"
	"net"
	"net/netip"
	"net/url"
	"slices"
	"strings"
	"sync/atomic"
	"time"

	"github.com/metacubex/mihomo/component/resolver"
	mdns "github.com/metacubex/mihomo/dns"
)

// gate remembers that the encrypted servers do not answer. All resolvers of a session share it.
type gate struct {
	down  atomic.Bool
	again atomic.Int64 // the next look at them, monotonic nanoseconds since monoBase
}

var monoBase = time.Now()

func monoNano() int64 { return int64(time.Since(monoBase)) }

const (
	secureTime = 3 * time.Second
	secureRest = time.Minute
)

// ordered asks the second resolver only after the encrypted servers failed to
// answer. An empty encrypted answer is final.
type ordered struct {
	resolver.Resolver
	second resolver.Resolver
	home   resolver.Resolver // the only one that knows the devices of the home network
	*gate
}

// twins asks other addresses of the same operators when the first ones say nothing. Filters often close single
// addresses, and nobody new learns a name.
type twins struct {
	resolver.Resolver
	other resolver.Resolver
}

const twinTime = time.Second // of silence, before the other addresses are asked beside the first

func (t *twins) lookup(ctx context.Context, ask question) ([]netip.Addr, error) {
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	type reply struct {
		ips []netip.Addr
		err error
	}
	replies := make(chan reply, 2)
	begin := func(r resolver.Resolver) {
		ips, err := ask(ctx, r)
		replies <- reply{ips, err}
	}
	go begin(t.Resolver)
	late := time.NewTimer(twinTime)
	defer late.Stop()
	for asked, heard := 1, 0; ; {
		select {
		case <-late.C:
		case r := <-replies:
			if heard++; answered(r.err) || heard == 2 {
				return r.ips, r.err
			}
		}
		if asked == 1 {
			asked = 2
			go begin(t.other)
		}
	}
}

func (t *twins) LookupIPv4(ctx context.Context, host string) ([]netip.Addr, error) {
	return t.lookup(ctx, func(ctx context.Context, r resolver.Resolver) ([]netip.Addr, error) { return r.LookupIPv4(ctx, host) })
}

func (t *twins) LookupIPv6(ctx context.Context, host string) ([]netip.Addr, error) {
	return t.lookup(ctx, func(ctx context.Context, r resolver.Resolver) ([]netip.Addr, error) { return r.LookupIPv6(ctx, host) })
}

type question = func(context.Context, resolver.Resolver) ([]netip.Addr, error)

func answered(err error) bool {
	return err == nil || errors.Is(err, resolver.ErrIPNotFound) || errors.Is(err, resolver.ErrIPVersion)
}

func (o *ordered) lookup(ctx context.Context, host string, ask question) ([]netip.Addr, error) {
	if secret(host) {
		return nil, resolver.ErrIPNotFound
	}
	if o.home != nil && atHome(host) {
		return ask(ctx, o.home)
	}
	if o.second == nil {
		return ask(ctx, o.Resolver)
	}
	if !o.down.Load() {
		// A silent network must leave time for the second resolver and the connection.
		wait := secureTime
		if end, ok := ctx.Deadline(); ok {
			wait = min(wait, time.Until(end)/2)
		}
		attempt, cancel := context.WithTimeout(ctx, wait)
		ips, err := ask(attempt, o.Resolver)
		cancel()
		if answered(err) || ctx.Err() != nil {
			return ips, err
		}
		// A silence of some moments says nothing about the resolver, and the next questions have more time.
		if wait >= secureTime/4 || attempt.Err() != context.DeadlineExceeded {
			o.again.Store(monoNano() + int64(secureRest))
			o.down.Store(true)
		}
	} else if now, next := monoNano(), o.again.Load(); (now > next || next-now > int64(secureRest)) && o.again.CompareAndSwap(next, now+int64(secureRest)) {
		go func() { // nobody waits for this look
			attempt, cancel := context.WithTimeout(context.Background(), secureTime)
			defer cancel()
			if _, err := ask(attempt, o.Resolver); answered(err) {
				o.down.Store(false)
			}
		}()
	}
	ips, err := ask(ctx, o.second)
	if err == nil && len(ips) > 0 && !literal(host) && !isLocalHost(host) {
		clean := slices.DeleteFunc(slices.Clone(ips), poisonedIP)
		if len(clean) == 0 {
			o.again.Store(0) // re-probe encrypted resolvers on the next lookup
			return nil, resolver.ErrIPNotFound
		}
		return clean, nil
	}
	return ips, err
}

func (o *ordered) LookupIPv4(ctx context.Context, host string) ([]netip.Addr, error) {
	return o.lookup(ctx, host, func(ctx context.Context, r resolver.Resolver) ([]netip.Addr, error) { return r.LookupIPv4(ctx, host) })
}

func (o *ordered) LookupIPv6(ctx context.Context, host string) ([]netip.Addr, error) {
	return o.lookup(ctx, host, func(ctx context.Context, r resolver.Resolver) ([]netip.Addr, error) { return r.LookupIPv6(ctx, host) })
}

// Mihomo's own combined lookup reports every failure as a missing name.
func (o *ordered) LookupIP(ctx context.Context, host string) ([]netip.Addr, error) {
	other := make(chan []netip.Addr, 1)
	go func() {
		ips, _ := o.LookupIPv6(ctx, host)
		other <- ips
	}()
	ips, err := o.LookupIPv4(ctx, host)
	wait := 100 * time.Millisecond
	if err != nil {
		wait = 3 * time.Second
	}
	select {
	case more := <-other:
		ips = append(ips, more...)
	case <-time.After(wait):
	}
	if len(ips) > 0 {
		return ips, nil
	}
	return nil, err
}

// client asks these servers, through a node when one is named.
func client(list []string, kind, through string) resolver.Resolver {
	servers := make([]mdns.NameServer, len(list))
	for i, address := range list {
		servers[i] = mdns.NameServer{Net: kind, Addr: address, ProxyName: through}
	}
	return mdns.NewResolver(mdns.Config{Main: servers, IPv6: true}).Resolver
}

// resolvers differ in the fallback. The servers of the nodes can use only the
// network's own DNS. Sites use the same encrypted servers through a node.
func (r openRequest) resolvers() (names, sites *ordered) {
	near, twin, far := r.services()
	names = &ordered{Resolver: client(near, "https", ""), gate: new(gate)}
	if len(twin) > 0 {
		names.Resolver = &twins{names.Resolver, client(twin, "https", "")}
	}
	names.down.Store(r.SilentDNS) // the first question looks at them again, but does not wait
	if local := r.local(); len(local) > 0 {
		names.home = client(local, "", "")
		names.second = names.home
	}
	if len(r.Nodes) == 0 {
		return names, names
	}
	sites = &ordered{Resolver: names.Resolver, home: names.home, second: client(far, "https", autoGroup), gate: names.gate}
	return
}

// afar looks for the servers of strangers. The name of one may lead to this phone or to a device of its home network, and then
// a public list would decide what is sent there. Only endpoints exclusive to the person's own servers are exempt.
type afar struct {
	resolver.Resolver
	own map[string]bool
}

var homeRanges = prefixes(private + " 0.0.0.0/8 192.0.0.0/24 240.0.0.0/4 ::/127")
var nat64 = netip.MustParsePrefix("64:ff9b::/96")
var poisonedRanges = prefixes("0.0.0.0/8 127.0.0.0/8 ::/127 10.10.34.34/32 10.10.34.35/32 10.10.34.36/32 d0::11/128")

func unwrapAddr(ip netip.Addr) netip.Addr {
	ip = ip.Unmap().WithZone("")
	if nat64.Contains(ip) {
		raw := ip.As16()
		ip = netip.AddrFrom4([4]byte(raw[12:]))
	}
	return ip
}

func poisonedIP(ip netip.Addr) bool {
	ip = unwrapAddr(ip)
	return ip.IsValid() && covered(poisonedRanges, ip)
}

func isLocalHost(host string) bool {
	h := bareName(host)
	return h == "" || atHome(h) || h == "localhost" || strings.HasSuffix(h, ".localhost") || !strings.Contains(h, ".")
}

func (r openRequest) afar(names resolver.Resolver) resolver.Resolver {
	if len(r.Strangers) == 0 && (r.Double == nil || len(r.Double.Open) == 0) {
		return names
	}
	own, public := map[string]bool{}, map[string]bool{}
	for at, node := range r.Nodes {
		if slices.Contains(r.Strangers, at) {
			mentioned(node, public)
		} else {
			mentioned(node, own)
		}
		// Only the first of two servers is looked up here, and it may belong to a stranger although the second one does not.
		if first, chained := node[before].(map[string]any); chained {
			if slices.Contains(r.Strangers, at) || r.Double != nil && slices.Contains(r.Double.Open, at) {
				mentioned(first, public)
			} else {
				mentioned(first, own)
			}
		}
	}
	for name := range public {
		delete(own, name)
	}
	return &afar{names, own}
}

// A label, SNI or password that happens to be a hostname must never grant it an exception.
func mentioned(node map[string]any, names map[string]bool) {
	xhttp, _ := node["xhttp-opts"].(map[string]any)
	down, _ := xhttp["download-settings"].(map[string]any)
	for _, field := range []any{node["server"], down["server"], node["ip"]} {
		if name, ok := field.(string); ok && name != "" {
			names[bareName(name)] = true
		}
	}
	realm, _ := node["realm-opts"].(map[string]any)
	if raw, ok := realm["server-url"].(string); ok {
		if address, err := url.Parse(raw); err == nil {
			names[bareName(address.Hostname())] = true
		}
	}
	stun, _ := realm["stun-servers"].([]any)
	for _, item := range stun {
		server, _ := item.(string)
		if host, _, err := net.SplitHostPort(server); err == nil {
			names[bareName(host)] = true
		}
	}
}

func bareName(host string) string { return strings.ToLower(strings.TrimSuffix(host, ".")) }

func (a *afar) keep(host string, ips []netip.Addr, err error) ([]netip.Addr, error) {
	if err != nil || literal(host) || a.own[bareName(host)] { // OpenNodes.Node.closed() has judged the literal ones
		return ips, err
	}
	far := slices.DeleteFunc(slices.Clone(ips), func(ip netip.Addr) bool {
		ip = unwrapAddr(ip)
		return !ip.IsValid() || covered(homeRanges, ip) || covered(poisonedRanges, ip)
	})
	if len(far) == 0 {
		return nil, resolver.ErrIPNotFound
	}
	return far, nil
}

func (a *afar) LookupIP(ctx context.Context, host string) ([]netip.Addr, error) {
	ips, err := a.Resolver.LookupIP(ctx, host)
	return a.keep(host, ips, err)
}

func (a *afar) LookupIPv4(ctx context.Context, host string) ([]netip.Addr, error) {
	ips, err := a.Resolver.LookupIPv4(ctx, host)
	return a.keep(host, ips, err)
}

func (a *afar) LookupIPv6(ctx context.Context, host string) ([]netip.Addr, error) {
	ips, err := a.Resolver.LookupIPv6(ctx, host)
	return a.keep(host, ips, err)
}
