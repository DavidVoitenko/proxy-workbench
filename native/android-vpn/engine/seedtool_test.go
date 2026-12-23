//go:build !android

// SPDX-License-Identifier: GPL-3.0-only
// Loopback tests for the --proxies seedtool mode.

package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/netip"
	"slices"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/metacubex/mihomo/component/resolver"
)

func TestParseProxyCandidate(t *testing.T) {
	good := []struct {
		name  string
		in    proxyCandidate
		addr  string
		kinds []string
	}{
		{"bare", proxyCandidate{Address: "203.0.113.1:8080"}, "203.0.113.1:8080", nil},
		{"http scheme", proxyCandidate{Address: "http://203.0.113.2:3128"}, "203.0.113.2:3128", []string{"http"}},
		{"https scheme", proxyCandidate{Address: "https://203.0.113.3:443"}, "203.0.113.3:443", []string{"http"}},
		{"socks5 scheme", proxyCandidate{Address: "socks5://203.0.113.4:1080"}, "203.0.113.4:1080", []string{"socks5"}},
		{"socks5h scheme", proxyCandidate{Address: "socks5h://203.0.113.5:1080"}, "203.0.113.5:1080", []string{"socks5"}},
		{"explicit kind", proxyCandidate{Address: "203.0.113.6:80", Kind: "HTTP"}, "203.0.113.6:80", []string{"http"}},
		{"mixed kinds", proxyCandidate{Address: "203.0.113.7:1080", Kinds: []string{"socks4", "socks5", "http", "socks5"}}, "203.0.113.7:1080", []string{"socks5", "http"}},
		{"scheme plus kind", proxyCandidate{Address: "http://203.0.113.8:80", Kind: "socks5"}, "203.0.113.8:80", []string{"http", "socks5"}},
	}
	for _, tc := range good {
		addr, kinds, ok := parseProxyCandidate(tc.in)
		if !ok || addr != netip.MustParseAddrPort(tc.addr) || !slices.Equal(kinds, tc.kinds) {
			t.Errorf("%s: got (%v, %v, %v), want (%s, %v, true)", tc.name, addr, kinds, ok, tc.addr, tc.kinds)
		}
	}

	bad := []proxyCandidate{
		{Address: ""},
		{Address: "not-an-address"},
		{Address: "example.com:8080"},
		{Address: "http://user:pass@203.0.113.1:8080"},
		{Address: "user:pass@203.0.113.1:8080"},
		{Address: "socks4://203.0.113.1:1080"},
		{Address: "socks4a://203.0.113.1:1080"},
		{Address: "203.0.113.1:1080", Kind: "socks4"},
		{Address: "203.0.113.1:1080", Kinds: []string{"socks4"}},
		{Address: "203.0.113.1:1080", Kind: "unknown"},
		{Address: "127.0.0.1:8080"},
		{Address: "10.0.0.1:8080"},
		{Address: "172.16.0.1:8080"},
		{Address: "192.168.1.1:8080"},
		{Address: "100.64.0.1:8080"},
		{Address: "169.254.1.1:8080"},
		{Address: "0.0.0.0:8080"},
		{Address: "203.0.113.1:0"},
		{Address: "203.0.113.1:8080/path"},
		{Address: "http://203.0.113.1:8080?x=1"},
		{Address: "http://203.0.113.1:8080#frag"},
		{Address: "http://203.0.113.1:8080 extra"},
		{Address: "[2001:db8::1]:8080"},
		{Address: "[::ffff:203.0.113.1]:8080"},
	}
	for _, c := range bad {
		if addr, kinds, ok := parseProxyCandidate(c); ok {
			t.Errorf("expected reject for %+v, got (%v, %v)", c, addr, kinds)
		}
	}
}

func TestCheckProxiesFlag(t *testing.T) {
	c, _ := world(t, "203.0.113.1:101\n")
	input := `[
		{"address":"203.0.113.1:101","kind":"http"},
		{"address":"203.0.113.2:102","kind":"http"},
		{"address":"203.0.113.3:103","kind":"http"},
		{"address":"203.0.113.4:104","kind":"http"},
		{"address":"203.0.113.5:80","kind":"http"},
		{"address":"socks5://203.0.113.6:201"},
		{"address":"203.0.113.7:201","kind":"http"},
		{"address":"203.0.113.1:101","kind":"http"},
		{"address":"127.0.0.1:101","kind":"http"},
		{"address":"http://a:b@203.0.113.8:101"},
		{"address":"socks4://203.0.113.9:201"}
	]`
	var out bytes.Buffer
	if err := checkProxies(strings.NewReader(input), &out, 30*time.Second, c.dial); err != nil {
		t.Fatal(err)
	}
	var got []proxyResult
	if err := json.Unmarshal(out.Bytes(), &got); err != nil {
		t.Fatalf("invalid json %q: %v", out.String(), err)
	}
	if len(got) != 3 {
		t.Fatalf("got %d results: %+v", len(got), got)
	}
	want := []struct {
		at      int
		kind    string
		address string
		country string
		exit    string
	}{
		{0, "http", "203.0.113.1:101", "JP", "203.0.113.1"},
		{5, "socks5", "203.0.113.6:201", "NL", "203.0.113.6"},
		{6, "socks5", "203.0.113.7:201", "JP", "203.0.113.7"},
	}
	for i, w := range want {
		r := got[i]
		if r.At != w.at || r.Kind != w.kind || r.Address != w.address || r.Country != w.country || r.Exit != w.exit || r.Delay < 1 {
			t.Errorf("row %d: got %+v, want %+v (delay >= 1)", i, r, w)
		}
	}

	out.Reset()
	if err := checkProxies(strings.NewReader("[]"), &out, 5*time.Second, c.dial); err != nil {
		t.Fatal(err)
	}
	if strings.TrimSpace(out.String()) != "[]" {
		t.Fatalf("empty input encoded as %q", out.String())
	}

	if err := checkProxies(strings.NewReader("{"), &out, 5*time.Second, c.dial); err == nil {
		t.Fatal("expected error for broken JSON")
	}
}

func TestCheckProxiesStopsAfterDeadPorts(t *testing.T) {
	var (
		mu    sync.Mutex
		calls = map[string]int{}
	)
	silentDial := func(ctx context.Context, host string, port int) (net.Conn, error) {
		mu.Lock()
		calls[host]++
		mu.Unlock()
		return nil, io.ErrClosedPipe
	}
	input := `[
		{"address":"203.0.113.20:80"},
		{"address":"203.0.113.20:81"},
		{"address":"203.0.113.20:82"},
		{"address":"203.0.113.20:83"},
		{"address":"203.0.113.20:84"}
	]`
	var out bytes.Buffer
	if err := checkProxies(strings.NewReader(input), &out, 5*time.Second, silentDial); err != nil {
		t.Fatal(err)
	}
	if strings.TrimSpace(out.String()) != "[]" {
		t.Fatalf("expected [], got %q", out.String())
	}
	mu.Lock()
	defer mu.Unlock()
	if calls["203.0.113.20"] != deadPorts {
		t.Fatalf("expected %d attempts on dead IP, got %d", deadPorts, calls["203.0.113.20"])
	}
}

func TestSeedtoolRefusesLocalAndMetadataTargets(t *testing.T) {
	ln, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { ln.Close() })
	port := ln.Addr().(*net.TCPAddr).Port
	var hits atomic.Int32
	go func() {
		for {
			conn, err := ln.Accept()
			if err != nil {
				return
			}
			hits.Add(1)
			conn.Close()
		}
	}()

	swap[resolver.Resolver](t, &resolver.DefaultResolver, resolver.DefaultResolver)
	swap[resolver.Resolver](t, &resolver.ProxyServerHostResolver, resolver.ProxyServerHostResolver)
	swap[resolver.Resolver](t, &resolver.DirectHostResolver, resolver.DirectHostResolver)
	swap(t, &pinnedNames, &ordered{
		Resolver: fixed{
			"loop.example":     "127.0.0.1",
			"private.example":  "10.0.0.1",
			"home.example":     "192.168.1.1",
			"cgnat.example":    "100.64.0.1",
			"link.example":     "169.254.1.1",
			"metadata.example": "169.254.169.254",
			"v6loop.example":   "::1",
			"v6link.example":   "fe80::1",
			"v6meta.example":   "fd00:ec2::254",
			"public.example":   "203.0.113.9",
		},
		gate: new(gate),
	})

	blockedHosts := []string{
		"loop.example",
		"private.example",
		"home.example",
		"cgnat.example",
		"link.example",
		"metadata.example",
		"v6loop.example",
		"v6link.example",
		"v6meta.example",
	}

	input := fmt.Sprintf(`[
		{"type":"trojan","server":"loop.example","port":%d,"password":"pw","sni":"sni.example"},
		{"type":"trojan","server":"127.0.0.1","port":%d,"password":"pw","sni":"sni.example"},
		{"type":"trojan","server":"169.254.169.254","port":80,"password":"pw","sni":"sni.example"},
		{"type":"trojan","server":"10.0.0.1","port":443,"password":"pw","sni":"sni.example"},
		{"type":"trojan","server":"::1","port":443,"password":"pw","sni":"sni.example"},
		{"type":"trojan","server":"::ffff:169.254.169.254","port":80,"password":"pw","sni":"sni.example"},
		{"type":"vless","server":"203.0.113.9","port":443,"uuid":"11111111-1111-4111-8111-111111111111","tls":true,"network":"xhttp","xhttp-opts":{"download-settings":{"server":"127.0.0.1","port":%d}}},
		{"type":"vless","server":"loop.example","port":%d,"uuid":"11111111-1111-4111-8111-111111111111","tls":true,"network":"xhttp","xhttp-opts":{"download-settings":{"server":"metadata.example","port":80}}},
		{"type":"tuic","server":"public.example","port":443,"uuid":"11111111-1111-4111-8111-111111111111","password":"pw","ip":"127.0.0.1"},
		{"type":"hysteria2","server":"public.example","port":443,"password":"pw","realm-opts":{"server-url":"https://127.0.0.1:443"}}
	]`, port, port, port, port)

	checkBlocked := func(label string, r resolver.Resolver) {
		t.Helper()
		for _, host := range blockedHosts {
			ips, err := r.LookupIP(context.Background(), host)
			if !errors.Is(err, resolver.ErrIPNotFound) || len(ips) != 0 {
				t.Errorf("%s resolved blocked host %s to %v (err=%v), want ErrIPNotFound", label, host, ips, err)
			}
		}
		ips, err := r.LookupIP(context.Background(), "public.example")
		if err != nil || len(ips) != 1 || ips[0] != netip.MustParseAddr("203.0.113.9") {
			t.Errorf("%s resolved public.example to %v (err=%v), want [203.0.113.9]", label, ips, err)
		}
	}

	for _, mode := range []struct {
		name string
		fn   func(io.Reader, io.Writer, time.Duration) error
	}{
		{"aliveNodes", aliveNodes},
		{"placedNodes", placedNodes},
	} {
		hits.Store(0)
		var out bytes.Buffer
		if err := mode.fn(strings.NewReader(input), &out, 2*time.Second); err != nil {
			t.Fatalf("%s failed: %v", mode.name, err)
		}
		if strings.TrimSpace(out.String()) != "[]" {
			t.Errorf("%s returned %q, want []", mode.name, out.String())
		}
		if got := hits.Load(); got != 0 {
			t.Errorf("%s dialed loopback listener %d times, want 0", mode.name, got)
		}
		checkBlocked(mode.name+" ProxyServerHostResolver", resolver.ProxyServerHostResolver)
	}

	// Valid WireGuard node with a public endpoint and a local tunnel IP must not be rejected.
	wgInput := `[{"type":"wireguard","server":"203.0.113.9","port":51820,"ip":"10.8.1.2","private-key":"eCtXsJZ27+4PbhDkHnB923tkUn2Gj59wZw5wFA75MnU=","public-key":"Cr8hWlKvtDt7nrvf+f0brNQQzabAqrjfBvas9pmowjo="}]`
	var wgReq openRequest
	if err := json.Unmarshal([]byte(wgInput), &wgReq.Nodes); err != nil {
		t.Fatal(err)
	}
	wgReq.Pick = -1
	markSeedStrangers(&wgReq)
	if slices.Contains(wgReq.Bad, 0) {
		t.Errorf("valid wireguard node with tunnel ip 10.8.1.2 was marked bad")
	}
	if _, wgProxies, _ := wgReq.prepare(-1); len(wgProxies) != 1 {
		t.Errorf("expected wireguard node to prepare cleanly, got %d proxies", len(wgProxies))
	}

	// --proxies with dial == nil must reject hostname/private/metadata targets and install safe DirectHostResolver.
	hits.Store(0)
	proxyInput := fmt.Sprintf(`[
		{"address":"loop.example:%d"},
		{"address":"http://loop.example:%d"},
		{"address":"socks5://private.example:1080"},
		{"address":"link.example:8080"},
		{"address":"metadata.example:80"},
		{"address":"v6loop.example:8080"},
		{"address":"127.0.0.1:%d"},
		{"address":"169.254.169.254:80"},
		{"address":"10.0.0.1:8080"},
		{"address":"169.254.1.1:8080"}
	]`, port, port, port)
	var out bytes.Buffer
	if err := checkProxies(strings.NewReader(proxyInput), &out, 2*time.Second, nil); err != nil {
		t.Fatalf("checkProxies failed: %v", err)
	}
	if strings.TrimSpace(out.String()) != "[]" {
		t.Errorf("checkProxies returned %q, want []", out.String())
	}
	if got := hits.Load(); got != 0 {
		t.Errorf("checkProxies dialed loopback listener %d times, want 0", got)
	}

	out.Reset()
	if err := checkProxies(strings.NewReader(`[{"address":"203.0.113.1:8080","kind":"http"}]`), &out, time.Nanosecond, nil); err != nil {
		t.Fatalf("checkProxies setup failed: %v", err)
	}
	checkBlocked("checkProxies DirectHostResolver", resolver.DirectHostResolver)
}
