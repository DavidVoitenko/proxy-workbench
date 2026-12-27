// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"encoding/json"
	"net"
	"net/netip"
	"os"
	"regexp"
	"slices"
	"strings"
	"testing"
	"time"

	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/hub/executor"
	"github.com/metacubex/mihomo/tunnel"
)

// ---- Nothing goes past the VPN when all sites use the key ----

type appPacket struct {
	data []byte
	from *net.UDPAddr
}

func (p appPacket) Data() []byte                            { return p.data }
func (p appPacket) WriteBack([]byte, net.Addr) (int, error) { return 0, nil }
func (p appPacket) Drop()                                   {}
func (p appPacket) LocalAddr() net.Addr                     { return p.from }

// A web page can make a browser send its first datagram to a device of the home network and the
// next one of the same socket to a server of its choice (WebRTC). The core sends both one way.
func TestLaterDatagramStaysInTheTunnel(t *testing.T) {
	// The core has no rule for ::1, so here it stands for a public address.
	near, far := listenUDP(t, "127.0.0.1:0"), listenUDP(t, "[::1]:0")
	list := nodes(t)[:1]
	t.Chdir(t.TempDir())
	C.SetHomeDir(".")
	t.Cleanup(func() {
		quiet, _ := openRequest{}.config(checkOnly, nil)
		executor.ApplyConfig(quiet, true)
	})
	for at, everything := range []bool{false, true} {
		raw, _ := json.Marshal(list[0])
		node, err := clean(parsed(t, string(raw)), "n0")
		if err != nil {
			t.Fatal(err)
		}
		r := openRequest{Nodes: list, Everything: everything}
		cfg, err := r.config(checkOnly, []map[string]any{node})
		if err != nil {
			t.Fatal(err)
		}
		names, sites := r.install()
		r.begin(cfg, names, sites)
		source := &net.UDPAddr{IP: net.IPv4(198, 18, 0, 1), Port: 40_000 + at}
		send := func(to *net.UDPConn, text string) {
			address := to.LocalAddr().(*net.UDPAddr).AddrPort()
			tunnel.Tunnel.HandleUDPPacket(appPacket{[]byte(text), source}, &C.Metadata{NetWork: C.UDP, Type: C.TUN,
				SrcIP: netip.MustParseAddr("198.18.0.1"), SrcPort: uint16(source.Port), DstIP: address.Addr(), DstPort: address.Port()})
		}
		send(near, "first")
		first := heard(near)
		send(far, "second")
		if second := heard(far); second != "" == everything {
			t.Fatalf("all sites through the key: %t, the device heard %q, the stranger outside the VPN %q", everything, first, second)
		}
	}
}

func listenUDP(t *testing.T, address string) *net.UDPConn {
	conn, err := net.ListenPacket("udp", address)
	if err != nil {
		t.Skip("no loopback of this family", err)
	}
	t.Cleanup(func() { conn.Close() })
	return conn.(*net.UDPConn)
}

func heard(conn *net.UDPConn) string {
	block := make([]byte, 64)
	conn.SetReadDeadline(time.Now().Add(700 * time.Millisecond))
	n, _, _ := conn.ReadFrom(block)
	return string(block[:n])
}

// Every form in which the internet can be addressed uses the key: NAT64 of a network without IPv4, 6to4,
// Teredo and IPv4 inside IPv6. Only a TCP connection to a device of the same network goes there itself.
func TestEveryAddressUsesTheKey(t *testing.T) {
	cfg, err := openRequest{Nodes: []map[string]any{{}}, Everything: true}.config(checkOnly, []map[string]any{example(t, "vless")})
	if err != nil {
		t.Fatal(err)
	}
	way := func(network C.NetWork, address string) string {
		m := &C.Metadata{NetWork: network, Type: C.TUN, DstIP: netip.MustParseAddr(address), DstPort: 4000}
		return cfg.Rules[slices.IndexFunc(cfg.Rules, func(rule C.Rule) bool { matched, _ := rule.Match(m, C.RuleMatchHelper{}); return matched })].Adapter()
	}
	for _, address := range strings.Fields(`8.8.8.8 1.1.1.1 100.63.0.1 100.128.0.1 172.32.0.1 192.0.0.170 192.88.99.1 240.0.0.1
		::ffff:8.8.8.8 ::ffff:192.168.1.5 ::8.8.8.8 64:ff9b::808:808 64:ff9b::a00:1 64:ff9b:1::1 2002:808:808::1 2002:c0a8:101::1 2001:0:1::1
		2001:4860:4860::8888 2a00::1 fec0::1`) {
		if tcp, udp := way(C.TCP, address), way(C.UDP, address); tcp != autoGroup || udp != autoGroup {
			t.Error("past the key: ", address, tcp, udp)
		}
	}
	for _, address := range strings.Fields(`10.0.0.1 100.64.0.1 172.16.0.1 192.168.1.5 169.254.1.1 224.0.0.251 239.255.255.250
		255.255.255.255 fd00::1 fe80::1 ff02::fb`) {
		if tcp, udp := way(C.TCP, address), way(C.UDP, address); tcp != "DIRECT" || udp != "REJECT" {
			t.Error("a near device: ", address, tcp, udp)
		}
	}
}

// The app keeps out of the TUN what the core calls near, and nothing else.
func TestRoutesMatchTheCore(t *testing.T) {
	source, err := os.ReadFile("../src/session/TunnelRoutes.java")
	if err != nil {
		t.Skip("standalone source tree")
	}
	found := []string{}
	for _, match := range regexp.MustCompile(`"([0-9a-f.:]+/[0-9]+)"`).FindAllSubmatch(source, -1) {
		found = append(found, string(match[1]))
	}
	if !slices.Equal(found, strings.Fields(private)) {
		t.Fatal(found)
	}
}
