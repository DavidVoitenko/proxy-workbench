// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"errors"
	"net/netip"
	"sync/atomic"
	"time"

	"github.com/metacubex/mihomo/component/resolver"
	mdns "github.com/metacubex/mihomo/dns"
)

// gate remembers that the encrypted servers do not answer. All resolvers of a session share it.
type gate struct {
	down  atomic.Bool
	again atomic.Int64 // the next look at them
}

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
		o.again.Store(time.Now().Add(secureRest).UnixNano())
		o.down.Store(true)
	} else if now, next := time.Now(), o.again.Load(); now.UnixNano() > next && o.again.CompareAndSwap(next, now.Add(secureRest).UnixNano()) {
		go func() { // nobody waits for this look
			attempt, cancel := context.WithTimeout(context.Background(), secureTime)
			defer cancel()
			if _, err := ask(attempt, o.Resolver); answered(err) {
				o.down.Store(false)
			}
		}()
	}
	return ask(ctx, o.second)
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

// resolvers differ in the fallback. The servers of the nodes can use only the
// network's own DNS. Sites use the same encrypted servers through a node.
func (r openRequest) resolvers() (names, sites *ordered) {
	client := func(list []string, kind, through string) resolver.Resolver {
		servers := make([]mdns.NameServer, len(list))
		for i, address := range list {
			servers[i] = mdns.NameServer{Net: kind, Addr: address, ProxyName: through}
		}
		return mdns.NewResolver(mdns.Config{Main: servers, IPv6: true}).Resolver
	}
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
