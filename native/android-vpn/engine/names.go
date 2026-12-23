// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"errors"
	"net/netip"
	"sync"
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
	listTime   = time.Second // of silence, before the network is asked for the host of a list beside the encrypted servers
)

// ordered asks the second resolver only after the encrypted servers failed to
// answer. An empty encrypted answer is final.
type ordered struct {
	resolver.Resolver
	second resolver.Resolver
	home   resolver.Resolver // the only one that knows the devices of the home network
	// Not 0 only while lists are loaded: so long the encrypted servers are asked alone. A wrong address meets the
	// certificate of the host there, and many networks close every encrypted server.
	beside time.Duration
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
		if o.beside > 0 {
			return o.both(ctx, wait, ask)
		}
		attempt, cancel := context.WithTimeout(ctx, wait)
		ips, err := ask(attempt, o.Resolver)
		cancel()
		if answered(err) || ctx.Err() != nil {
			return ips, err
		}
		o.silent()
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

// silent tells every resolver of the session that the encrypted servers do not answer.
func (g *gate) silent() {
	g.again.Store(time.Now().Add(secureRest).UnixNano())
	g.down.Store(true)
}

// both takes the first address. An answer that there is none counts only from an encrypted server, or when those are silent.
func (o *ordered) both(ctx context.Context, wait time.Duration, ask question) ([]netip.Addr, error) {
	type reply struct {
		ips []netip.Addr
		err error
	}
	secure, plain := make(chan reply, 1), make(chan reply, 1)
	go func() { // to its end, so that the next name does not wait again
		attempt, cancel := context.WithTimeout(context.WithoutCancel(ctx), wait)
		defer cancel()
		ips, err := ask(attempt, o.Resolver)
		if !answered(err) {
			o.silent()
		}
		secure <- reply{ips, err}
	}()
	late := time.NewTimer(o.beside)
	defer late.Stop()
	begin := sync.OnceFunc(func() {
		go func() {
			ips, err := ask(ctx, o.second)
			plain <- reply{ips, err}
		}()
	})
	for {
		select {
		case <-ctx.Done():
			return nil, ctx.Err()
		case <-late.C:
			begin()
		case r := <-secure:
			if answered(r.err) {
				return r.ips, r.err
			}
			begin()
			select {
			case r = <-plain:
				return r.ips, r.err
			case <-ctx.Done():
				return nil, ctx.Err()
			}
		case r := <-plain:
			if r.err == nil && len(r.ips) > 0 {
				return r.ips, nil
			}
			select {
			case s := <-secure:
				if answered(s.err) {
					return s.ips, s.err
				}
				return r.ips, r.err
			case <-ctx.Done():
				return nil, ctx.Err()
			}
		}
	}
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
	names = &ordered{Resolver: client(secureDNS, "https", ""), gate: new(gate)}
	if len(twinDNS) > 0 {
		names.Resolver = &twins{names.Resolver, client(twinDNS, "https", "")}
	}
	names.down.Store(r.SilentDNS) // the first question looks at them again, but does not wait
	if local := r.local(); len(local) > 0 {
		names.home = client(local, "", "")
		names.second = names.home
	}
	if len(r.Nodes) == 0 {
		return names, names
	}
	sites = &ordered{Resolver: names.Resolver, home: names.home, second: client(secureDNS, "https", autoGroup), gate: names.gate}
	return
}
