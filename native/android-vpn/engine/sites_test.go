// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"errors"
	"net/netip"
	"slices"
	"testing"

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
)

// way tells where the first matching rule sends a connection.
func way(t *testing.T, r openRequest, kind C.NetWork, host string, port uint16) string {
	t.Helper()
	members := []map[string]any{}
	if len(r.Nodes) > 0 {
		members = append(members, example(t, "vless"))
	}
	cfg, err := r.config(checkOnly, members)
	if err != nil {
		t.Fatal(err)
	}
	m := &C.Metadata{NetWork: kind, Host: host, DstPort: port}
	at := slices.IndexFunc(cfg.Rules, func(rule C.Rule) bool { matched, _ := rule.Match(m, C.RuleMatchHelper{}); return matched })
	if at < 0 {
		t.Fatal("no rule for ", host)
	}
	return cfg.Rules[at].Adapter()
}

func TestSitesPastTheServer(t *testing.T) {
	nodes := []map[string]any{{}}
	for _, everything := range []bool{true, false} {
		r := openRequest{Nodes: nodes, Everything: everything, Domains: []string{"mail.bank.example", "mine.example", "own.example"},
			Direct: []string{"bank.example", "youtube.com", "old.mail.bank.example", "shop.own.example"}}
		if !r.valid() {
			t.Fatal("refused")
		}
		for host, want := range map[string]string{
			"bank.example": "DIRECT", "www.bank.example": "DIRECT", "youtube.com": "DIRECT", "www.youtube.com": "DIRECT",
			"mail.bank.example": autoGroup, "x.mail.bank.example": autoGroup, "old.mail.bank.example": "DIRECT", // the closest name decides
			"mine.example": autoGroup, "own.example": autoGroup, "shop.own.example": "DIRECT", "discord.com": autoGroup,
			"notbank.example": map[bool]string{true: autoGroup, false: openDirect}[everything],
		} {
			if got := way(t, r, C.TCP, host, 443); got != want {
				t.Errorf("%s goes to %s instead of %s (all sites: %v)", host, got, want, everything)
			}
		}
		// One datagram past the VPN would take all others of its socket along.
		if got := way(t, r, C.UDP, "www.bank.example", 5000); got != "REJECT" {
			t.Error("datagrams to a chosen site go to ", got)
		}
		if got := way(t, openRequest{Nodes: nodes, Everything: everything}, C.TCP, "bank.example", 443); got == "DIRECT" {
			t.Error("a site goes past the VPN without a list")
		}
	}
	// Without a server the same site is reached with unchanged bytes, and nothing has to be refused.
	alone := openRequest{Direct: []string{"bank.example"}, Domains: []string{"mail.bank.example"}}
	if got := way(t, alone, C.TCP, "mail.bank.example", 443); got != "DIRECT" {
		t.Error("without a server: ", got)
	}
	if got := way(t, alone, C.UDP, "bank.example", 5000); got != "DIRECT" {
		t.Error("datagrams without a server: ", got)
	}
	if (openRequest{Direct: []string{"a,b"}}).valid() || (openRequest{Direct: make([]string, 300)}).valid() {
		t.Error("a hostile list was taken")
	}
	// A browser that keeps a placeholder of an earlier process names the site only in its first bytes.
	stale := &C.Metadata{NetWork: C.TCP, DstIP: netip.MustParseAddr("198.19.3.4"), DstPort: 443}
	if _, err := (past{outbound.NewDirect()}).DialContext(context.Background(), stale); !errors.Is(err, resolver.ErrIPNotFound) {
		t.Error("a placeholder was dialed", err)
	}
}
