//go:build !android

// SPDX-License-Identifier: GPL-3.0-only
// Loopback tests for the --proxies seedtool mode.

package main

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"net"
	"net/netip"
	"slices"
	"strings"
	"sync"
	"testing"
	"time"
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
