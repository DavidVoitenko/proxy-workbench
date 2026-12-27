// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"errors"
	"io"
	"net"
	"net/netip"
	"slices"
	"strconv"
	"testing"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/component/resolver"
	"github.com/metacubex/mihomo/config"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/tunnel"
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

// decided tells what the rules really do with a connection. A rule may decide by more than its name.
func decided(t *testing.T, cfg *config.Config, m *C.Metadata) string {
	t.Helper()
	for _, rule := range cfg.Rules {
		if matched, adapter := rule.Match(m, C.RuleMatchHelper{}); matched {
			return adapter
		}
	}
	t.Fatal("no rule for ", m.RuleHost())
	return ""
}

func TestBanksAndSellersNeverUseAStranger(t *testing.T) {
	defer ward.Store(nil)
	member := []map[string]any{example(t, "vless")} // it stands at the place 3
	spared := []string{"pay.example", "seller.shop.example"}
	for _, everything := range []bool{true, false} {
		usual := map[bool]string{true: autoGroup, false: openDirect}[everything]
		for _, row := range []struct {
			name string
			r    openRequest
			want string
		}{
			{"a stranger", openRequest{Strangers: []int{3}}, "DIRECT"},
			{"an own server", openRequest{}, usual},
			{"always hide", openRequest{Strangers: []int{3}, Hide: true}, autoGroup},
			{"a site of the person", openRequest{Strangers: []int{3}, Domains: []string{"www.pay.example"}}, autoGroup},
		} {
			r := row.r
			r.Nodes, r.Everything, r.Spared = []map[string]any{{}}, everything, spared
			if !r.valid() {
				t.Fatal("refused")
			}
			cfg, err := r.config(checkOnly, member)
			if err != nil {
				t.Fatal(err)
			}
			for _, m := range []*C.Metadata{{Host: "www.pay.example"},
				{DstIP: netip.MustParseAddr("192.0.2.7"), SniffHost: "www.pay.example"}} { // an app with names of its own shows the site only in its first bytes
				m.NetWork, m.DstPort = C.TCP, 443
				if got := decided(t, cfg, m); got != row.want {
					t.Errorf("%s, all sites %v: %s%s goes to %s instead of %s", row.name, everything, m.Host, m.SniffHost, got, row.want)
				}
			}
			if row.want != "DIRECT" {
				continue
			}
			if got := decided(t, cfg, &C.Metadata{NetWork: C.UDP, Host: "pay.example", DstPort: 443}); got != "REJECT" {
				t.Error("datagrams go to ", got)
			}
			for host, want := range map[string]string{"seller.shop.example": "DIRECT", "shop.example": usual, "notpay.example": usual, "pay.example.other.example": usual} {
				if got := decided(t, cfg, &C.Metadata{NetWork: C.TCP, Host: host, DstPort: 443}); got != want {
					t.Errorf("%s goes to %s instead of %s", host, got, want)
				}
			}
		}
	}
	if (openRequest{Spared: []string{"a,b"}}).valid() || (openRequest{Spared: make([]string, 2000)}).valid() {
		t.Error("a hostile list was taken")
	}
}

// The server may change between the rule and the connection. Then the connection still goes past the stranger.
func TestAStrangerIsNeverDialedForABank(t *testing.T) {
	list, robbers := strangersServers(t, 1)
	swap(t, &pinnedNames, &ordered{Resolver: fixed{"www.pay.example": "127.0.0.1"}, gate: new(gate)})
	bank, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer bank.Close()
	port := bank.Addr().(*net.TCPAddr).Port
	heard := make(chan string, 1)
	go func() {
		conn, err := bank.Accept()
		if err != nil {
			return
		}
		defer conn.Close()
		first := make([]byte, 5)
		io.ReadFull(conn, first)
		heard <- string(first)
	}()
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Strangers: []int{0}, Spared: []string{"pay.example"}})
	s.until("the connection", working(0))
	// The rules have already said "through the server".
	app := func(host string, port int) net.Conn {
		near, away := net.Pipe()
		go tunnel.Tunnel.HandleTCPConn(away, &C.Metadata{NetWork: C.TCP, Type: C.TUN, Host: host, DstPort: uint16(port),
			SrcIP: netip.MustParseAddr("198.18.0.1"), SrcPort: 1, SpecialProxy: autoGroup})
		near.SetDeadline(time.Now().Add(20 * time.Second))
		io.WriteString(near, "hello")
		return near
	}
	defer app("www.pay.example", port).Close()
	select {
	case word := <-heard:
		if word != "hello" {
			t.Fatal("the bank has heard ", word)
		}
	case <-time.After(20 * time.Second):
		t.Fatal("the bank was not reached")
	}
	defer app("chat.example", 5222).Close()
	if !settledVisit(robbers[0], "chat.example:5222") {
		t.Fatal("another site was stopped, so this proves nothing")
	}
	if robbers[0].visited("www.pay.example:" + strconv.Itoa(port)) {
		t.Fatal("a stranger was dialed for a bank", robbers[0].targets)
	}
}
