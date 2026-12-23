// SPDX-License-Identifier: AGPL-3.0-only
package main

import "net/netip"

// IP Helper reports best routes by interface index, but WFP uses LUIDs.
// Check the named adapter and its identity on both sides of the route
// reads so that an index reused during reconnect cannot pass the sample.
type routeProbe struct {
	link     func() (int, bool, error)
	luid     func(int) uint64
	best     func() (uint32, uint32)
	external func(uint64) uplink
}

func (p routeProbe) sample() routePath {
	index, up, err := p.link()
	if err != nil || !up || index <= 0 || int(uint32(index)) != index {
		return routePath{}
	}
	tunnel := p.luid(index)
	if tunnel == 0 {
		return routePath{}
	}
	v4, v6 := p.best()
	if v4 != uint32(index) || v6 != v4 {
		return routePath{}
	}
	external := p.external(tunnel)
	current, up, err := p.link()
	if err != nil || !up || current != index || p.luid(current) != tunnel {
		return routePath{}
	}
	return routePath{tunnel, external}
}

// Mihomo binds its outbound sockets to the external interface. An
// unconstrained query can legitimately return the TUN itself. Compare
// the external default with the most specific route for the approved IP.
type uplink struct {
	luid             uint64
	gateway, nextHop netip.Addr
}

type externalRoute struct {
	luid    uint64
	prefix  netip.Prefix
	nextHop netip.Addr
	cost    uint64
}

type bestRoute struct {
	externalRoute
	ambiguous bool
}

func (b *bestRoute) consider(r externalRoute) {
	bits, current := r.prefix.Bits(), b.prefix.Bits()
	if bits > current || bits == current && r.cost < b.cost {
		*b = bestRoute{externalRoute: r}
	} else if bits == current && r.cost == b.cost && (r.luid != b.luid || r.nextHop != b.nextHop) {
		b.ambiguous = true
	}
}

func selectUplink(exit netip.Addr, tunnel uint64, routes []externalRoute) uplink {
	var primary, target bestRoute
	for _, r := range routes {
		if r.luid == 0 || r.luid == tunnel || !r.nextHop.Is4() || !r.prefix.Contains(exit) {
			continue
		}
		if r.prefix.Bits() == 0 {
			primary.consider(r)
		}
		target.consider(r)
	}
	if primary.ambiguous || target.ambiguous || primary.luid == 0 || target.luid != primary.luid {
		return uplink{}
	}
	return uplink{primary.luid, primary.nextHop, target.nextHop}
}
