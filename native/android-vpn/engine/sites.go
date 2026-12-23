// SPDX-License-Identifier: GPL-3.0-only
// Sites that the person has sent past the server, such as a bank that refuses visitors from abroad.

package main

import (
	"context"
	"slices"
	"strings"

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/component/dialer"
	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
)

func under(host, site string) bool { return host == site || strings.HasSuffix(host, "."+site) }

// chosen are the rules for the sites past the nodes. They stand before every list of sites for the nodes. A part of such a
// site that the person has sent through a node keeps its way: the longer name is the closer one and goes first.
func (r openRequest) chosen() (rules []string) {
	if len(r.Direct) == 0 {
		return
	}
	names := slices.Clone(r.Direct)
	if len(r.Nodes) > 0 {
		for _, name := range r.Domains {
			if !slices.Contains(names, name) && slices.ContainsFunc(r.Direct, func(site string) bool { return under(name, site) }) {
				names = append(names, name)
			}
		}
	}
	slices.SortStableFunc(names, func(a, b string) int { return len(b) - len(a) })
	for _, name := range names {
		if !slices.Contains(r.Direct, name) {
			rules = append(rules, "DOMAIN-SUFFIX,"+name+","+autoGroup, "DOMAIN-SUFFIX,"+name+",REJECT")
			continue
		}
		if len(r.Nodes) > 0 {
			// The core sends every datagram of one local socket the way of the first one, see rules(). A site that is
			// refused over UDP comes again over TCP.
			rules = append(rules, "AND,((NETWORK,UDP),(DOMAIN-SUFFIX,"+name+")),REJECT")
		}
		// Not through openDirect, which takes a closed site to a node.
		rules = append(rules, "DOMAIN-SUFFIX,"+name+",DIRECT")
	}
	return
}

// past is the plain way out. It leaves the phone through the same sockets as openDirect does, outside of the VPN.
type past struct{ *outbound.Direct }

func (p past) DialContext(ctx context.Context, m *C.Metadata) (C.Conn, error) {
	target, err := named(m)
	if err != nil {
		return nil, err
	}
	if fromBeside(target) {
		if target.DstIP.IsValid() && isBlockedTargetIP(target.DstIP) {
			return nil, errBesideTarget
		}
		if resolver.DirectHostResolver != nil {
			conn, err := dialer.DialContext(ctx, "tcp", target.RemoteAddress(),
				dialer.WithResolver(&afar{Resolver: resolver.DirectHostResolver}))
			if err != nil {
				return nil, err
			}
			return outbound.NewConn(conn, p), nil
		}
	}
	return p.Direct.DialContext(ctx, target)
}
