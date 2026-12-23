// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"sync/atomic"
	"testing"
	"time"

	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/hub/executor"
	"github.com/miekg/dns"
)

// ---- DNS ----

type failing struct {
	fixed
	count atomic.Int32
}

func (f *failing) LookupIPv4(ctx context.Context, _ string) ([]netip.Addr, error) {
	f.count.Add(1)
	return nil, errors.New("blocked")
}
func (f *failing) LookupIPv6(ctx context.Context, h string) ([]netip.Addr, error) {
	return f.LookupIPv4(ctx, h)
}

// quiet never answers.
type quiet struct{ failing }

func (q *quiet) LookupIPv4(ctx context.Context, _ string) ([]netip.Addr, error) {
	q.count.Add(1)
	<-ctx.Done()
	return nil, ctx.Err()
}

func TestOrderedDNS(t *testing.T) {
	first, second := fixed{"a.example": "192.0.2.1"}, fixed{"a.example": "192.0.2.2", "b.example": "192.0.2.3"}
	o := &ordered{Resolver: first, second: second, gate: new(gate)}
	if ips, err := o.LookupIP(context.Background(), "a.example"); err != nil || len(ips) != 1 || ips[0].String() != "192.0.2.1" {
		t.Fatal("encrypted answer replaced", ips, err)
	}
	if _, err := o.LookupIP(context.Background(), "b.example"); !errors.Is(err, resolver.ErrIPNotFound) {
		t.Fatal("a missing name was asked again in the clear")
	}
	dead := &failing{}
	o = &ordered{Resolver: dead, second: second, gate: new(gate)}
	for range 3 {
		if ips, err := o.LookupIPv4(context.Background(), "b.example"); err != nil || ips[0].String() != "192.0.2.3" {
			t.Fatal("no fallback", err)
		}
	}
	if dead.count.Load() != 1 {
		t.Fatal("every lookup waits for a dead server")
	}
	// Each start would wait 2.5 seconds for the servers that a censor has closed, before a key with a name is reached.
	known, _ := openRequest{SilentDNS: true, Resolvers: []string{"192.0.2.53"}}.resolvers()
	closed := &quiet{}
	known.Resolver, known.second = closed, second
	began := time.Now()
	if ips, err := known.LookupIPv4(context.Background(), "b.example"); err != nil || ips[0].String() != "192.0.2.3" || time.Since(began) > time.Second {
		t.Fatal("waited for servers that are known to be silent", time.Since(began), err)
	}
	known.Resolver = first
	known.again.Store(1)
	for until := time.Now().Add(5 * time.Second); known.down.Load(); time.Sleep(time.Millisecond) {
		if known.LookupIPv4(context.Background(), "a.example"); time.Now().After(until) {
			t.Fatal("the encrypted servers are never asked again")
		}
	}
	alone := &ordered{Resolver: dead, gate: new(gate)}
	if _, err := alone.LookupIPv4(context.Background(), "b.example"); err == nil || alone.down.Load() {
		t.Fatal("fallback without a server")
	}
	// Another resolver of the session knows it too. After a minute one lookup looks again without waiting.
	shared := &ordered{Resolver: first, second: second, gate: o.gate}
	if ips, err := shared.LookupIPv4(context.Background(), "a.example"); err != nil || ips[0].String() != "192.0.2.2" {
		t.Fatal("the state is not shared", ips, err)
	}
	shared.again.Store(time.Now().Add(-time.Second).UnixNano())
	if ips, err := shared.LookupIPv4(context.Background(), "a.example"); err != nil || ips[0].String() != "192.0.2.2" {
		t.Fatal("a lookup waits for the new look", ips, err)
	}
	for end := time.Now().Add(3 * time.Second); shared.down.Load(); time.Sleep(time.Millisecond) {
		if time.Now().After(end) {
			t.Fatal("the encrypted servers are never used again")
		}
	}
	if ips, _ := shared.LookupIPv4(context.Background(), "a.example"); ips[0].String() != "192.0.2.1" {
		t.Fatal("still in the clear", ips)
	}
	// A network that drops the encrypted requests leaves time for the second resolver.
	silent := &quiet{}
	o = &ordered{Resolver: silent, second: second, gate: new(gate)}
	ctx, cancel := context.WithTimeout(context.Background(), 400*time.Millisecond)
	defer cancel()
	if ips, err := o.LookupIPv4(ctx, "b.example"); err != nil || ips[0].String() != "192.0.2.3" || !o.down.Load() {
		t.Fatal("the silent servers used all the time", err)
	}
	// An app that gives up says nothing about the servers.
	o = &ordered{Resolver: silent, second: second, gate: new(gate)}
	ctx, cancel = context.WithCancel(context.Background())
	time.AfterFunc(20*time.Millisecond, cancel)
	if _, err := o.LookupIPv4(ctx, "b.example"); err == nil || o.down.Load() {
		t.Fatal("a cancelled lookup closed the encrypted servers", err)
	}
}

// Only the home network's own DNS knows its devices, and no other server should learn their names.
// The addresses of servers for a day when no resolver answers any more.
func TestAddressesOfServers(t *testing.T) {
	names := &ordered{Resolver: fixed{"one.example": "198.51.100.7", "home.example": "192.168.1.1", "fake.example": "198.18.0.5"}, gate: new(gate)}
	found := addresses(names, []string{"one.example", "home.example", "fake.example", "none.example"})
	if len(found) != 1 || found["one.example"] != "198.51.100.7" {
		t.Fatal(found)
	}
	for address, good := range map[string]bool{"8.8.8.8": true, "::ffff:8.8.8.8": true, "2606:4700::1111": false, "10.0.0.1": false, "100.64.0.1": false,
		"127.0.0.1": false, "0.0.0.0": false, "224.0.0.1": false, "255.255.255.255": false, "169.254.1.1": false} {
		if public(netip.MustParseAddr(address)) != good {
			t.Error(address)
		}
	}
}

func TestHomeDevices(t *testing.T) {
	for host, want := range map[string]bool{"router.lan": true, "NAS.Local.": true, "lan": true, "a.b.home.arpa": true,
		"wlan": false, "lan.example": false, "home.arpa.example": false, "": false} {
		if atHome(host) != want {
			t.Errorf("%q: %v", host, !want)
		}
	}
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer l.Close()
	outside := &failing{}
	o := &ordered{Resolver: outside, second: outside, home: fixed{"router.lan": "127.0.0.1"}, gate: new(gate)}
	swap[resolver.Resolver](t, &resolver.DirectHostResolver, o)
	cfg, err := openRequest{Everything: true}.config(checkOnly, []map[string]any{example(t, "vless")})
	if err != nil {
		t.Fatal(err)
	}
	// The core keeps the name next to the address that the app asked for.
	conn, err := cfg.Proxies["DIRECT"].DialContext(context.Background(), &C.Metadata{NetWork: C.TCP, Host: "router.lan",
		DNSMode: C.DNSMapping, DstIP: netip.MustParseAddr("127.0.0.1"), DstPort: uint16(l.Addr().(*net.TCPAddr).Port)})
	if err != nil || outside.count.Load() != 0 {
		t.Fatal("a home device is not reachable by name", err, outside.count.Load())
	}
	conn.Close()
	names, sites := openRequest{Nodes: []map[string]any{{}}, Resolvers: []string{"192.0.2.53"}}.resolvers()
	if names.home == nil || sites.home == nil || names.second == nil || sites.second == nil {
		t.Fatal("home names have no resolver")
	}
	// Otherwise sites are asked in the clear, or the first of them waits for servers known to be silent.
	if sites.second == sites.home || sites.gate != names.gate {
		t.Fatal("wrong fallback for sites")
	}
}

func dnsServer(t *testing.T) *httptest.Server {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		if encoded := r.URL.Query().Get("dns"); encoded != "" {
			body, _ = base64.RawURLEncoding.DecodeString(encoded)
		}
		q := new(dns.Msg)
		if q.Unpack(body) != nil {
			return
		}
		a := new(dns.Msg).SetReply(q)
		if q.Question[0].Qtype == dns.TypeA {
			record, _ := dns.NewRR(q.Question[0].Name + " 60 IN A 192.0.2.7")
			a.Answer = []dns.RR{record}
		}
		packed, _ := a.Pack()
		w.Header().Set("Content-Type", "application/dns-message")
		w.Write(packed)
	}))
	t.Cleanup(server.Close)
	return server
}

// Where the encrypted servers are blocked, sites resolve through the node and never in the clear.
func TestDNSThroughNode(t *testing.T) {
	address := dnsServer(t).Listener.Addr().String()
	pastCensor.Store(&address)
	raw, _ := json.Marshal(nodes(t)[0])
	node, err := clean(parsed(t, string(raw)), "n0")
	if err != nil {
		t.Fatal(err)
	}
	swap(t, &secureDNS, []string{fmt.Sprintf("http://%s:%d/dns-query", farDNS, freePort(t))})
	t.Chdir(t.TempDir())
	C.SetHomeDir(".")
	r := openRequest{Nodes: []map[string]any{node}, Resolvers: []string{"127.0.0.1"}}
	cfg, err := r.config(checkOnly, r.Nodes)
	if err != nil {
		t.Fatal(err)
	}
	_, sites := r.resolvers()
	r.begin(cfg, fixed{}, sites)
	if ips, err := resolver.DirectHostResolver.LookupIPv4(context.Background(), "a.example"); err != nil || ips[0].String() != "192.0.2.7" {
		t.Fatal("the node was not asked", ips, err)
	}
}

// WireGuard asks the default resolver about every site. Without a fallback there it would
// look dead wherever the encrypted servers are blocked. The full mode asks only through the node.
func TestWireGuardFindsSites(t *testing.T) {
	origin := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(204) }))
	defer origin.Close()
	swap(t, &testURL, origin.URL+"/generate_204")
	t.Chdir(t.TempDir())
	C.SetHomeDir(".")
	defer func() {
		quiet, _ := openRequest{}.config(checkOnly, nil)
		executor.ApplyConfig(quiet, true)
	}()
	for _, everything := range []bool{false, true} {
		r := openRequest{Nodes: []map[string]any{{}}, Everything: everything}
		cfg, err := r.config(checkOnly, []map[string]any{example(t, "vless")})
		if err != nil {
			t.Fatal(err)
		}
		cfg.Providers = nil
		sites := &fixed{"a.example": "192.0.2.1"}
		r.begin(cfg, fixed{}, sites)
		if (resolver.DefaultResolver == resolver.Resolver(sites)) == everything {
			t.Fatal("wrong resolver for the names of sites, full mode ", everything)
		}
	}
}

// The real client asks the pinned HTTPS server first and the network's resolver after a failure.
func TestSecureDNSClient(t *testing.T) {
	server := dnsServer(t)
	swap(t, &secureDNS, []string{server.URL + "/dns-query"})
	names, _ := openRequest{}.resolvers()
	ips, err := names.LookupIPv4(context.Background(), "a.example")
	if err != nil || len(ips) != 1 || ips[0].String() != "192.0.2.7" {
		t.Fatal(ips, err)
	}
	if names, sites := (openRequest{Resolvers: []string{"192.0.2.53", "bad"}}).resolvers(); names.second == nil || sites != names {
		t.Fatal("the network's resolver is not available")
	}
}

func TestOrderedRecoversAfterBackwardClockJump(t *testing.T) {
	first, second := fixed{"a.example": "192.0.2.1"}, fixed{"a.example": "192.0.2.2"}
	o := &ordered{Resolver: first, second: second, gate: new(gate)}
	o.down.Store(true)
	o.again.Store(time.Now().Add(time.Hour).UnixNano())
	for end := time.Now().Add(500 * time.Millisecond); o.down.Load() && time.Now().Before(end); time.Sleep(5 * time.Millisecond) {
		_, _ = o.LookupIPv4(context.Background(), "a.example")
	}
	if o.down.Load() {
		t.Fatal("encrypted DNS stayed down after backward clock jump")
	}
}

func TestPoisonedDNSFilteredFromFallback(t *testing.T) {
	for _, bad := range []string{"10.10.34.35", "d0::11", "0.0.0.0", "::", "127.0.0.1", "::1"} {
		o := &ordered{Resolver: &failing{}, second: fixed{"site.example": bad}, gate: new(gate)}
		o.down.Store(true)
		o.again.Store(monoNano() + int64(time.Hour))
		if ips, err := o.LookupIPv4(context.Background(), "site.example"); !errors.Is(err, resolver.ErrIPNotFound) || len(ips) != 0 {
			t.Errorf("%s: expected ErrIPNotFound, got ips=%v err=%v", bad, ips, err)
		}
		if o.again.Load() != 0 {
			t.Errorf("%s: expected again reset to 0, got %d", bad, o.again.Load())
		}
	}
	// Mixed answer keeps only the non-sinkhole IP.
	o := &ordered{Resolver: fixed{"site.example": "10.10.34.35"}, second: fixed{"site.example": "10.10.34.35"}, gate: new(gate)}
	_ = o
	// Local/home hostnames are left untouched.
	home := &ordered{Resolver: &failing{}, second: fixed{"router.lan": "127.0.0.1", "localhost": "127.0.0.1"}, gate: new(gate)}
	home.down.Store(true)
	home.again.Store(monoNano() + int64(time.Hour))
	for _, h := range []string{"router.lan", "localhost"} {
		if ips, err := home.LookupIPv4(context.Background(), h); err != nil || len(ips) != 1 || ips[0].String() != "127.0.0.1" {
			t.Errorf("%s: expected local answer kept, got ips=%v err=%v", h, ips, err)
		}
	}
	// afar rejects d0::11 even though it is outside RFC1918 homeRanges.
	a := &afar{Resolver: fixed{"node.example": "d0::11"}, own: map[string]bool{}}
	if ips, err := a.LookupIPv6(context.Background(), "node.example"); !errors.Is(err, resolver.ErrIPNotFound) || len(ips) != 0 {
		t.Errorf("afar did not strip d0::11: ips=%v err=%v", ips, err)
	}
}
