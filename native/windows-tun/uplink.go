// SPDX-License-Identifier: MIT
package main

import "net/netip"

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
