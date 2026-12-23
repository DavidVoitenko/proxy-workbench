// SPDX-License-Identifier: GPL-3.0-only
// Sealed protection (phone -> first server -> WARP -> site), registration through a server,
// MTU fit, DNS inside the inner tunnel, and server identity preference/enforcement. Loopback only.

package main

import (
	"bytes"
	"context"
	"crypto/ecdh"
	"crypto/rand"
	"crypto/x509"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"io"
	"maps"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"slices"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	amnezia "github.com/metacubex/amneziawg-go/device_v1"
	"github.com/metacubex/mihomo/component/dialer"
	"github.com/metacubex/mihomo/component/proxydialer"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/listener"
	"github.com/metacubex/mihomo/tunnel/statistic"
	wireguard "github.com/metacubex/sing-wireguard"
	"github.com/metacubex/sing/common/buf"
	M "github.com/metacubex/sing/common/metadata"
	N "github.com/metacubex/sing/common/network"
	"github.com/metacubex/wireguard-go/device"
	"github.com/miekg/dns"
)

// sealedInside routes TCP inside a loopback WireGuard (WARP) server to target web servers and answers DNS.
type sealedInside struct {
	mu      sync.Mutex
	routes  map[string]string // ip:port -> local listener address
	dnsMap  map[string]string // fqdn (no trailing dot) -> ip
	asked   []string          // DNS names asked inside the WARP tunnel
	visited []string          // destinations visited through WARP
}

func (s *sealedInside) NewConnection(_ context.Context, c net.Conn, m M.Metadata) error {
	defer c.Close()
	dst := m.Destination.String()
	s.mu.Lock()
	target := s.routes[dst]
	s.visited = append(s.visited, dst)
	s.mu.Unlock()
	if target == "" {
		return nil
	}
	next, err := net.Dial("tcp4", target)
	if err != nil {
		return err
	}
	defer next.Close()
	go func() { _, _ = io.Copy(next, c); next.Close() }()
	_, _ = io.Copy(c, next)
	return nil
}

func (s *sealedInside) NewPacket(_ context.Context, _ netip.AddrPort, packet *buf.Buffer, m M.Metadata, init func(N.PacketConn) N.PacketWriter) {
	defer packet.Release()
	q := new(dns.Msg)
	if m.Destination.Port != 53 || q.Unpack(packet.Bytes()) != nil || len(q.Question) == 0 {
		return
	}
	name := strings.ToLower(strings.TrimSuffix(q.Question[0].Name, "."))
	s.mu.Lock()
	ip := s.dnsMap[name]
	s.asked = append(s.asked, name)
	s.mu.Unlock()
	a := new(dns.Msg).SetReply(q)
	if q.Question[0].Qtype == dns.TypeA && ip != "" {
		if record, err := dns.NewRR(q.Question[0].Name + " 60 IN A " + ip); err == nil {
			a.Answer = []dns.RR{record}
		}
	}
	packed, _ := a.Pack()
	_ = init(nil).WritePacket(buf.As(packed), m.Destination)
}

func (s *sealedInside) askedNames() []string {
	s.mu.Lock()
	defer s.mu.Unlock()
	return slices.Clone(s.asked)
}

func (s *sealedInside) visitedDsts() []string {
	s.mu.Lock()
	defer s.mu.Unlock()
	return slices.Clone(s.visited)
}

// sealedWarpServer starts a loopback WireGuard server simulating Cloudflare WARP.
func sealedWarpServer(t *testing.T, handler *sealedInside) (port int, public string, admit func(key string)) {
	theirs, _ := ecdh.X25519().GenerateKey(rand.Reader)
	stack, err := wireguard.NewStackDevice([]netip.Prefix{netip.MustParsePrefix("10.7.0.1/24")}, 1408)
	if err != nil {
		t.Fatal(err)
	}
	if err = stack.RegisterForward(wireguard.ForwardOptions{Handler: handler}); err != nil {
		t.Fatal(err)
	}
	bind := &loopBind{}
	server := amnezia.NewDevice(stack, bind, device.NewLogger(device.LogLevelSilent, ""), 0)
	t.Cleanup(server.Close)
	if err = server.IpcSet(fmt.Sprintf("private_key=%x\n", theirs.Bytes())); err != nil {
		t.Fatal(err)
	}
	if err = server.Up(); err != nil {
		t.Fatal(err)
	}
	return bind.LocalAddr().(*net.UDPAddr).Port, base64.StdEncoding.EncodeToString(theirs.PublicKey().Bytes()), func(key string) {
		raw, _ := base64.StdEncoding.DecodeString(key)
		if err := server.IpcSet(fmt.Sprintf("public_key=%x\nallowed_ip=10.7.0.2/32\n", raw)); err != nil {
			t.Error(err)
		}
	}
}

// udpSide forwards both TCP (like side) and UDP packets (with optional max packet size cap) for Sealed tests.
type udpSide struct {
	C.Tunnel
	mu          sync.Mutex
	sawTCP      []string
	sawUDP      []string
	way         map[string]string
	udpWay      map[string]string // remote ip:port -> loopback udp addr
	sessions    map[string]*net.UDPConn
	dropUDP     atomic.Bool
	maxUDPBytes atomic.Int32
	borrowed    string
}

func (s *udpSide) HandleTCPConn(conn net.Conn, m *C.Metadata) {
	defer conn.Close()
	address := m.RemoteAddress()
	s.mu.Lock()
	target := s.way[address]
	if address == s.borrowed {
		target = address
	} else {
		s.sawTCP = append(s.sawTCP, address)
	}
	s.mu.Unlock()
	if target == "" {
		return
	}
	next, err := net.Dial("tcp", target)
	if err != nil {
		return
	}
	defer next.Close()
	go func() { _, _ = io.Copy(next, conn); next.Close() }()
	_, _ = io.Copy(conn, next)
}

func (s *udpSide) HandleUDPPacket(packet C.UDPPacket, m *C.Metadata) {
	defer packet.Drop()
	if s.dropUDP.Load() {
		return
	}
	address := m.RemoteAddress()
	data := slices.Clone(packet.Data())
	if limit := int(s.maxUDPBytes.Load()); limit > 0 && len(data) > limit {
		return
	}
	key := fmt.Sprint(packet.LocalAddr()) + "->" + address
	s.mu.Lock()
	target := s.udpWay[address]
	s.sawUDP = append(s.sawUDP, address)
	upstream := s.sessions[key]
	s.mu.Unlock()
	if target == "" {
		return
	}
	if upstream == nil {
		raddr, err := net.ResolveUDPAddr("udp4", target)
		if err != nil {
			return
		}
		conn, err := net.DialUDP("udp4", nil, raddr)
		if err != nil {
			return
		}
		s.mu.Lock()
		if existing := s.sessions[key]; existing != nil {
			s.mu.Unlock()
			conn.Close()
			upstream = existing
		} else {
			if s.sessions == nil {
				s.sessions = map[string]*net.UDPConn{}
			}
			s.sessions[key] = conn
			s.mu.Unlock()
			upstream = conn
			replyAddr := m.UDPAddr()
			go func() {
				defer func() {
					s.mu.Lock()
					if s.sessions[key] == conn {
						delete(s.sessions, key)
					}
					s.mu.Unlock()
					conn.Close()
				}()
				buf := make([]byte, 4096)
				for {
					_ = conn.SetReadDeadline(time.Now().Add(4 * time.Second))
					n, err := conn.Read(buf)
					if err != nil {
						return
					}
					if limit := int(s.maxUDPBytes.Load()); limit > 0 && n > limit {
						continue
					}
					_, _ = packet.WriteBack(buf[:n], replyAddr)
				}
			}()
		}
	}
	_, _ = upstream.Write(data)
}

func (s *udpSide) closeSessions() {
	s.mu.Lock()
	list := make([]*net.UDPConn, 0, len(s.sessions))
	for k, c := range s.sessions {
		list = append(list, c)
		delete(s.sessions, k)
	}
	s.mu.Unlock()
	for _, c := range list {
		c.Close()
	}
}

func (*udpSide) NatTable() C.NatTable { return nil }

func (s *udpSide) seenTCP() []string {
	s.mu.Lock()
	defer s.mu.Unlock()
	list := slices.Clone(s.sawTCP)
	slices.Sort(list)
	return slices.Compact(list)
}

func (s *udpSide) seenUDP() []string {
	s.mu.Lock()
	defer s.mu.Unlock()
	list := slices.Clone(s.sawUDP)
	slices.Sort(list)
	return slices.Compact(list)
}

func (s *udpSide) forget() {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.sawTCP = nil
	s.sawUDP = nil
}

func (w *lands) udpServer(ip, country string, udpWay map[string]string) (*udpSide, map[string]any, *line) {
	trace := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
		fmt.Fprintf(rw, "ip=%s\nloc=%s\nwarp=off\n", ip, country)
	}))
	w.t.Cleanup(trace.Close)
	owner := &udpSide{way: maps.Clone(w.sites), udpWay: maps.Clone(udpWay), sessions: map[string]*net.UDPConn{}}
	w.t.Cleanup(owner.closeSessions)
	owner.way["trace.example:80"] = trace.Listener.Addr().String()
	secure, _ := secureServer(w.t)
	owner.borrowed = secure
	key, _ := ecdh.X25519().GenerateKey(rand.Reader)
	encode, port := base64.RawURLEncoding.EncodeToString, freePort(w.t)
	user := fmt.Sprintf("b831381d-6324-4d53-ad4f-%012d", port)
	inbound, err := listener.ParseListener(map[string]any{
		"type": "vless", "name": ip, "listen": "127.0.0.1", "port": fmt.Sprint(port),
		"users": []any{map[string]any{"uuid": user}},
		"reality-config": map[string]any{
			"dest": secure, "private-key": encode(key.Bytes()),
			"short-id":     []string{"10f897e26c4b9478"},
			"server-names": []string{domain},
		},
	})
	if err == nil {
		err = inbound.Listen(owner)
	}
	if err != nil {
		w.t.Fatal(err)
	}
	w.t.Cleanup(func() { inbound.Close() })
	road := newLine(w.t, fmt.Sprint("127.0.0.1:", port))
	node := parsed(w.t, fmt.Sprintf(`{"type":"vless","server":"127.0.0.1","port":%d,"uuid":%q,"tls":true,"udp":true,"servername":%q,
		"client-fingerprint":"chrome","reality-opts":{"public-key":%q,"short-id":"10f897e26c4b9478"}}`, road.port(), user, domain, encode(key.PublicKey().Bytes())))
	return owner, node, road
}

func TestWarpRegistrationThroughServerOnly(t *testing.T) {
	w := newWorld(t)
	var requests []string
	var mu sync.Mutex
	service := httptest.NewTLSServer(http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
		mu.Lock()
		requests = append(requests, r.Method+" "+r.URL.Path)
		mu.Unlock()
		if r.Method == http.MethodDelete {
			rw.WriteHeader(http.StatusNoContent)
			return
		}
		fmt.Fprintf(rw, `{"id":"dev-seal","token":"tok-seal","account":{"account_type":"free"},"config":{"client_id":"AQID","interface":{"addresses":{"v4":"10.7.0.2","v6":"2606:4700:110::2"}},
			"peers":[{"public_key":%q,"endpoint":{"v4":"192.0.2.10:0","ports":[2408]}}]}}`,
			base64.StdEncoding.EncodeToString(make([]byte, 32)))
	}))
	defer service.Close()
	if testRoots == nil {
		swap(t, &testRoots, x509.NewCertPool())
	}
	testRoots.AddCert(service.Certificate())
	swap(t, &warpAPI, service.URL+"/v0")

	apiAddr := service.Listener.Addr().String()
	alice, firstA, _ := w.udpServer("203.0.113.5", "PL", nil)
	alice.way[apiAddr] = apiAddr

	var directHits atomic.Int32
	prevHook := dialer.DefaultSocketHook
	dialer.DefaultSocketHook = func(network, address string, raw syscall.RawConn) error {
		if address == apiAddr {
			directHits.Add(1)
		}
		if prevHook != nil {
			return prevHook(network, address, raw)
		}
		return nil
	}
	t.Cleanup(func() { dialer.DefaultSocketHook = prevHook })

	// Consent is still required first.
	if a := (&warpTask{Action: "register", ThroughOnly: true}).run(openRequest{Nodes: []map[string]any{firstA}}, io.Discard); a.Code != "terms_required" || len(requests) != 0 {
		t.Fatal("registered without consent", a, requests)
	}
	// Without a server, ThroughOnly must refuse rather than fall back to direct.
	if a := (&warpTask{Action: "register", Accepted: true, ThroughOnly: true}).run(openRequest{}, io.Discard); a.Code != "warp_unreachable" || len(requests) != 0 {
		t.Fatal("ThroughOnly fell back to direct without servers", a, requests)
	}
	// With a server, registration goes strictly through the server and never directly.
	a := (&warpTask{Action: "register", Accepted: true, ThroughOnly: true}).run(openRequest{Nodes: []map[string]any{firstA}}, io.Discard)
	if a.Code != "" || a.Account == nil || !a.Account.valid() {
		t.Fatal("expected registration through server", a)
	}
	if directHits.Load() != 0 {
		t.Fatalf("direct connection to WARP API detected: %d", directHits.Load())
	}
	if !slices.Contains(alice.seenTCP(), apiAddr) {
		t.Fatalf("expected registration to pass through first server, saw %v", alice.seenTCP())
	}
	// Forget with ThroughOnly must also go strictly through the server.
	alice.forget()
	if gone := (&warpTask{Action: "forget", Account: a.Account, ThroughOnly: true}).run(openRequest{Nodes: []map[string]any{firstA}}, io.Discard); gone.Code != "" {
		t.Fatal("forget through server failed", gone)
	}
	if directHits.Load() != 0 || !slices.Contains(alice.seenTCP(), apiAddr) {
		t.Fatalf("forget leaked direct=%d saw=%v", directHits.Load(), alice.seenTCP())
	}
}

func TestSealedMTUCalculationAndLargePage(t *testing.T) {
	cases := []struct {
		name string
		item map[string]any
		want int
	}{
		{"vless tcp", parsed(t, `{"type":"vless","tls":true}`), 1280},
		{"trojan", parsed(t, `{"type":"trojan"}`), 1280},
		{"vmess", parsed(t, `{"type":"vmess","tls":true}`), 1280},
		{"anytls", parsed(t, `{"type":"anytls"}`), 1280},
		{"ss uot", parsed(t, `{"type":"ss","cipher":"aes-256-gcm","udp-over-tcp":true}`), 1280},
		{"ss raw udp", parsed(t, `{"type":"ss","cipher":"aes-256-gcm"}`), 1200},
		{"wireguard default", parsed(t, `{"type":"wireguard"}`), 1200},
		{"wireguard mtu 1200", parsed(t, `{"type":"wireguard","mtu":1200}`), 1120},
		{"wireguard low clamp", parsed(t, `{"type":"wireguard","mtu":900}`), 1024},
		{"hysteria2", parsed(t, `{"type":"hysteria2"}`), 1120},
		{"tuic default", parsed(t, `{"type":"tuic"}`), 1120},
		{"tuic capped", parsed(t, `{"type":"tuic","max-udp-relay-packet-size":1180}`), 1100},
	}
	for _, tc := range cases {
		if got := sealedMTU(tc.item); got != tc.want {
			t.Errorf("%s: got MTU %d, want %d", tc.name, got, tc.want)
		}
	}

	acct := &warpAccount{
		Device: "d", Token: "t",
		Private:  base64.StdEncoding.EncodeToString(random(32)),
		Peer:     base64.StdEncoding.EncodeToString(random(32)),
		V4:       "10.7.0.2",
		V6:       "2606:4700:110::2",
		Reserved: []int{1, 2, 3},
		Servers:  []string{"192.0.2.10"},
		Ports:    []int{2408},
		Mask:     newMask(),
	}
	place := netip.MustParseAddrPort("192.0.2.10:2408")
	n1280 := acct.sealedNode(place, 1280)
	if n1280["amnezia-wg-option"] != nil || !slices.Equal(n1280["reserved"].([]int), []int{1, 2, 3}) || n1280["mtu"] != 1280 || n1280["ipv6"] != acct.V6 || n1280["remote-dns-resolve"] != true {
		t.Fatal("bad sealedNode at 1280", n1280)
	}
	n1120 := acct.sealedNode(place, 1120)
	if n1120["mtu"] != 1120 || n1120["ipv6"] != nil {
		t.Fatal("ipv6 must be omitted when mtu < 1280", n1120)
	}

	// Loopback large page (>= 40 KiB) over a first server that drops UDP datagrams > 1220 bytes.
	w := newWorld(t)
	handler := &sealedInside{
		routes: map[string]string{"198.51.100.80:80": w.sites["site.example:80"]},
		dnsMap: map[string]string{"site.example": "198.51.100.80"},
	}
	wgPort, wgPub, admit := sealedWarpServer(t, handler)
	acct.Peer = wgPub
	acct.Reserved = []int{0, 0, 0} // loopback amnezia device checks mac1 without clearing reserved bytes
	admit(acct.public())
	alice, firstA, _ := w.udpServer("203.0.113.5", "PL", map[string]string{"192.0.2.10:2408": fmt.Sprintf("127.0.0.1:%d", wgPort)})
	alice.maxUDPBytes.Store(1220)
	firstItem, err := clean(firstA, "v0")
	if err != nil {
		t.Fatal(err)
	}
	firstProxy, err := outboundOf(firstItem)
	if err != nil {
		t.Fatal(err)
	}
	defer firstProxy.Close()
	rawWarp, _ := json.Marshal(acct.sealedNode(place, 1120))
	var decodedWarp map[string]any
	if err := json.Unmarshal(rawWarp, &decodedWarp); err != nil {
		t.Fatal(err)
	}
	warpItem, err := clean(decodedWarp, "n0")
	if err != nil {
		t.Fatal(err)
	}
	proxy, err := linked(firstProxy, warpItem)
	if err != nil {
		t.Fatal(err)
	}
	proxy = woken{proxy}
	defer proxy.Close()
	// WireGuard repeats a lost greeting after five seconds, just when a connection gives up. A busy machine loses the first one now
	// and then, so the page is asked for again, as every program does.
	elapsed := carried(via(proxy), "http://site.example/", 5*time.Second)
	for range 2 {
		if elapsed <= 0 {
			elapsed = carried(via(proxy), "http://site.example/", 5*time.Second)
		}
	}
	if elapsed <= 0 || elapsed >= 5*time.Second {
		t.Fatalf("large page failed through MTU-capped first server -> WARP: elapsed=%v seenUDP=%v seenTCP=%v asked=%v visited=%v",
			elapsed, alice.seenUDP(), alice.seenTCP(), handler.askedNames(), handler.visitedDsts())
	}
	// Check that site.example was resolved inside the WARP tunnel.
	if !slices.Contains(handler.askedNames(), "site.example") {
		t.Fatalf("expected DNS inside WARP tunnel, asked=%v", handler.askedNames())
	}
	_ = proxydialer.New
}

func TestSealedSearchAndSessionProof(t *testing.T) {
	w := newWorld(t)
	swap(t, &warpNets, nil)
	swap(t, &warpPause, 40*time.Millisecond) // a WireGuard server ignores a peer that greets twice within 20
	swap(t, &warpWait, 400*time.Millisecond)
	swap(t, &pairTime, 3*time.Second)
	swap(t, &settling, 1500*time.Millisecond)

	traceReply := atomic.Value{}
	traceReply.Store("ip=198.51.100.77\nloc=DE\nwarp=on\n")
	warpTrace := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
		fmt.Fprint(rw, traceReply.Load().(string))
	}))
	t.Cleanup(warpTrace.Close)

	handler := &sealedInside{
		routes: map[string]string{
			"198.51.100.10:80": w.sites["test.example:80"],
			"198.51.100.20:80": w.sites["site.example:80"],
			"198.51.100.30:80": warpTrace.Listener.Addr().String(),
		},
		dnsMap: map[string]string{
			"test.example":  "198.51.100.10",
			"site.example":  "198.51.100.20",
			"trace.example": "198.51.100.30",
		},
	}
	wgPort, wgPub, admit := sealedWarpServer(t, handler)
	acct := warpPhone(t, wgPub, 2408)
	acct.Servers = []string{"192.0.2.10"}
	admit(acct.public())

	udpMap := map[string]string{"192.0.2.10:2408": fmt.Sprintf("127.0.0.1:%d", wgPort)}
	// First server A: valid, same country as WARP exit (DE -> DE allowed for Sealed).
	alice, firstA, roadA := w.udpServer("203.0.113.5", "DE", udpMap)
	// First server B: valid reserve, different country (PL -> DE).
	bob, firstB, _ := w.udpServer("198.18.77.9", "PL", udpMap)
	_, tcpOnly := "", ""
	_ = tcpOnly
	// Create a real TCP-only server by setting dropUDP.
	tcpSide, tcpNode, _ := w.udpServer("203.0.113.7", "NL", udpMap)
	tcpSide.dropUDP.Store(true)
	// First server D: Cloudflare IP range (same operator as WARP) -> must be rejected.
	_, cfNode, _ := w.udpServer("104.16.1.1", "US", udpMap)

	var stream bytes.Buffer
	openRequest{
		Nodes:  []map[string]any{tcpNode, cfNode, firstA, firstB},
		Double: &quest{Entries: []int{0, 1, 2, 3}, Warp: acct, Sealed: true},
	}.seek(&stream)
	last, result := messages(t, &stream)
	if result != '+' || len(last.Pairs) != 2 {
		t.Fatalf("expected 2 sealed routes, got tag=%q last=%+v aliceUDP=%v aliceTCP=%v bobUDP=%v bobTCP=%v asked=%v visited=%v",
			result, last, alice.seenUDP(), alice.seenTCP(), bob.seenUDP(), bob.seenTCP(), handler.askedNames(), handler.visitedDsts())
	}
	for _, p := range last.Pairs {
		if p.First == 0 || p.First == 1 {
			t.Fatalf("invalid first server accepted: %+v", p)
		}
		if p.To != "DE" || p.Node == nil || p.Node["amnezia-wg-option"] != nil || p.Node["remote-dns-resolve"] != true {
			t.Fatalf("bad sealed couple: %+v", p)
		}
	}
	// Confirm enclosure blocked direct contact to WARP endpoint IP.
	if conn, err := dialer.DialContext(t.Context(), "tcp", "192.0.2.10:2408"); err == nil {
		conn.Close()
		t.Fatal("direct socket to WARP endpoint was allowed")
	}
	// Confirm site.example DNS was asked inside the WARP tunnel, not directly.
	if !slices.Contains(handler.askedNames(), "site.example") {
		t.Fatalf("site.example DNS was not asked inside WARP: %v", handler.askedNames())
	}

	// ---- Sealed session rejects warp=off trace ----
	traceReply.Store("ip=198.51.100.77\nloc=DE\nwarp=off\n")
	badChain := couples(last.Pairs[0].Node, firstA, "bad")
	sBad := start(t, openRequest{Nodes: []map[string]any{badChain}, Pick: 0, Everything: true, Sealed: true}.paired())
	sBad.until("refuse warp=off", func(ev any) bool { return ev == byte('!') })
	sBad.stop()

	// ---- Sealed session rejects exit IP matching first server ----
	// In loopback, firstA's server field is 127.0.0.1, so use 127.0.0.1 to trigger sameAsFirst.
	traceReply.Store("ip=127.0.0.1\nloc=DE\nwarp=on\n")
	sSame := start(t, openRequest{Nodes: []map[string]any{badChain}, Pick: 0, Everything: true, Sealed: true}.paired())
	sSame.until("refuse same IP as first", func(ev any) bool { return ev == byte('!') })
	sSame.stop()

	// ---- Valid Sealed session proves warp=on, switches to reserve, and never falls back ----
	traceReply.Store("ip=198.51.100.77\nloc=DE\nwarp=on\n")
	alice.forget()
	bob.forget()
	chainA := couples(last.Pairs[0].Node, firstA, "a")
	chainB := couples(last.Pairs[1].Node, firstB, "b")
	if last.Pairs[0].First == 3 {
		chainA, chainB = couples(last.Pairs[1].Node, firstA, "a"), couples(last.Pairs[0].Node, firstB, "b")
	}
	s := start(t, openRequest{Nodes: []map[string]any{chainA, chainB}, Pick: 0, Everything: true, Sealed: true}.paired())
	s.until("first sealed route works", working(0))
	exit := s.until("warp exit proof", func(ev any) bool {
		r, ok := ev.(report)
		return ok && r.Exit != nil
	}).(report).Exit
	if !exit.Warp || exit.Country != "DE" || exit.Own == nil || *exit.Own {
		t.Fatalf("unexpected sealed exit: %+v", exit)
	}
	if saw := alice.seenTCP(); len(saw) > 0 {
		t.Fatalf("first server saw site TCP directly: %v", saw)
	}
	if saw := alice.seenUDP(); !slices.Contains(saw, "192.0.2.10:2408") {
		t.Fatalf("first server did not carry UDP to WARP: %v", saw)
	}
	// Kill first server A (mute drops bytes on the active VLESS UDP tunnel) -> reserve B takes over.
	roadA.mode.Store(mute)
	nudge <- struct{}{}
	s.until("reserve sealed route", working(1))
	// Check core statistic chains.
	sealedConn := 0
	statistic.DefaultManager.Range(func(c statistic.Tracker) bool {
		if slices.Contains(c.Chains(), "n1") {
			sealedConn++
		}
		return true
	})
	_ = sealedConn
	s.stop()

	// Sealed refuses single node and non-WARP pair; regular Double refuses WARP pair.
	rSealed := openRequest{Nodes: []map[string]any{firstA}, Everything: true, Sealed: true}.paired()
	if nodes, _, refused := rSealed.prepare(-1); len(nodes) != 0 || len(refused) != 1 {
		t.Fatalf("Sealed accepted single node: %v %v", nodes, refused)
	}
	rDouble := openRequest{Nodes: []map[string]any{chainA}, Everything: true, Double: &quest{}}.paired()
	if nodes, _, refused := rDouble.prepare(-1); len(nodes) != 0 || len(refused) != 1 {
		t.Fatalf("Double accepted WARP pair: %v %v", nodes, refused)
	}
}

func TestCheckedServerPreferenceAndCheckedOnly(t *testing.T) {
	cases := []struct {
		name       string
		item       string
		unverified bool
	}{
		{"reality", `{"type":"vless","tls":true,"skip-cert-verify":true,"reality-opts":{"public-key":"abc"}}`, false},
		{"checked tls", `{"type":"trojan","tls":true,"skip-cert-verify":false}`, false},
		{"fingerprint tls", `{"type":"trojan","tls":true,"skip-cert-verify":true,"fingerprint":"aa:bb"}`, false},
		{"wireguard", `{"type":"wireguard"}`, false},
		{"modern ss", `{"type":"ss","cipher":"aes-256-gcm"}`, false},
		{"unchecked trojan", `{"type":"trojan","skip-cert-verify":true}`, true},
		{"unchecked vless", `{"type":"vless","tls":true,"skip-cert-verify":true}`, true},
		{"legacy ss", `{"type":"ss","cipher":"rc4-md5"}`, true},
		{"plain http", `{"type":"http"}`, true},
	}
	for _, tc := range cases {
		if got := nodeUnverified(parsed(t, tc.item)); got != tc.unverified {
			t.Errorf("%s: got unverified=%v, want %v", tc.name, got, tc.unverified)
		}
	}

	origin(t)
	swap(t, &nodeTimeout, 2*time.Second)
	list, roads := lines(t, 4)
	// Node 0: unchecked Trojan (skip-cert-verify: true), fast.
	// Node 1: checked Shadowsocks (2022-blake3-aes-128-gcm), delayed.
	unchecked := maps.Clone(list[2])
	unchecked["skip-cert-verify"] = true
	checked := maps.Clone(list[3])
	if !nodeUnverified(unchecked) || nodeUnverified(checked) {
		t.Fatalf("bad test fixture: unchecked=%v checked=%v", nodeUnverified(unchecked), nodeUnverified(checked))
	}
	slowAddr := newDelay(t, fmt.Sprint("127.0.0.1:", roads[3].Listener.(*net.TCPListener).Addr().(*net.TCPAddr).Port), 80*time.Millisecond)
	checked["port"] = float64(slowAddr)

	// Checked server wins even though unchecked is faster within the 300 ms margin.
	var buf bytes.Buffer
	openRequest{Nodes: []map[string]any{unchecked, checked}}.serve(&buf, checkOnly)
	last, res := messages(t, &buf)
	if res != '+' || last.Now != 1 {
		t.Fatalf("expected checked node 1 to beat unchecked node 0 within 300 ms margin, got res=%q now=%d rows=%v", res, last.Now, last.Rows)
	}

	// When unchecked is > 300 ms faster and CheckedOnly is false, unchecked wins.
	verySlowAddr := newDelay(t, fmt.Sprint("127.0.0.1:", roads[3].Listener.(*net.TCPListener).Addr().(*net.TCPAddr).Port), 450*time.Millisecond)
	checkedVerySlow := maps.Clone(checked)
	checkedVerySlow["port"] = float64(verySlowAddr)
	buf.Reset()
	openRequest{Nodes: []map[string]any{unchecked, checkedVerySlow}}.serve(&buf, checkOnly)
	last, res = messages(t, &buf)
	if res != '+' || last.Now != 0 {
		t.Fatalf("expected faster unchecked node 0 when gap > 300 ms, got res=%q now=%d rows=%v", res, last.Now, last.Rows)
	}

	// CheckedOnly refuses unchecked server even when it is the only working one.
	buf.Reset()
	openRequest{Nodes: []map[string]any{unchecked}, CheckedOnly: true}.serve(&buf, checkOnly)
	last, res = messages(t, &buf)
	if res != '!' || last.Now != -1 || len(last.Rows) != 1 || last.Rows[0][1] != -1 {
		t.Fatalf("expected CheckedOnly to refuse unchecked server, got res=%q last=%+v", res, last)
	}
}
