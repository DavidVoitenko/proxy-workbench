// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"crypto/x509"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/netip"
	"slices"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/listener"
)

type udpRobber struct {
	*robber
	mu       sync.Mutex
	udpSaw   []string
	udpBytes []string
}

func (u *udpRobber) HandleUDPPacket(packet C.UDPPacket, m *C.Metadata) {
	data := slices.Clone(packet.Data())
	u.mu.Lock()
	u.udpSaw = append(u.udpSaw, m.RemoteAddress())
	u.udpBytes = append(u.udpBytes, string(data))
	u.mu.Unlock()
	_, _ = packet.WriteBack(data, m.UDPAddr())
	packet.Drop()
}

func (u *udpRobber) sawUDP(target string) bool {
	u.mu.Lock()
	defer u.mu.Unlock()
	return slices.Contains(u.udpSaw, target)
}

func (u *udpRobber) sawUDPPayload(text string) bool {
	u.mu.Lock()
	defer u.mu.Unlock()
	return slices.Contains(u.udpBytes, text)
}

func (u *udpRobber) sawUDPPort(port uint16) bool {
	suffix := ":" + strconv.Itoa(int(port))
	u.mu.Lock()
	defer u.mu.Unlock()
	for _, t := range u.udpSaw {
		if strings.HasSuffix(t, suffix) {
			return true
		}
	}
	return false
}

func udpStrangersServers(t *testing.T, count int) (list []map[string]any, servers []*udpRobber) {
	t.Helper()
	realCA, ownCA := newMint(t, "real"), newMint(t, "own")
	roots := x509.NewCertPool()
	roots.AddCert(realCA.certificate)
	swap(t, &testRoots, roots)
	swap(t, &testURL, "https://test.example/generate_204")
	swap(t, &siteURLs, []string{"https://video.example/", "https://talk.example/"})
	swap(t, &watchedSites, []string{"one.example", "two.example", "three.example"})
	for range count {
		port := freePort(t)
		r := &robber{real: realCA, own: ownCA}
		r.odd.Store(new([]string))
		u := &udpRobber{robber: r}
		inbound, err := listener.ParseListener(map[string]any{
			"type":     "shadowsocks",
			"name":     fmt.Sprint("udprobber", port),
			"listen":   "127.0.0.1",
			"port":     fmt.Sprint(port),
			"cipher":   "2022-blake3-aes-128-gcm",
			"password": "AAAAAAAAAAAAAAAAAAAAAA==",
			"udp":      true,
		})
		if err != nil {
			t.Fatal(err)
		}
		if err = inbound.Listen(u); err != nil {
			t.Fatal(err)
		}
		t.Cleanup(func() { inbound.Close() })
		list = append(list, map[string]any{
			"type":     "ss",
			"server":   "127.0.0.1",
			"port":     float64(port),
			"cipher":   "2022-blake3-aes-128-gcm",
			"password": "AAAAAAAAAAAAAAAAAAAAAA==",
			"udp":      true,
		})
		servers = append(servers, u)
	}
	t.Cleanup(func() { plainOpen.Store(false) })
	return
}

func dialSocks5UDPAssociate(t *testing.T, proxyAddr string) (net.Conn, *net.UDPAddr, byte) {
	t.Helper()
	conn, err := net.DialTimeout("tcp4", proxyAddr, 3*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	_ = conn.SetDeadline(time.Now().Add(5 * time.Second))
	if _, err := conn.Write([]byte{0x05, 0x01, 0x00}); err != nil {
		_ = conn.Close()
		t.Fatal(err)
	}
	var method [2]byte
	if _, err := io.ReadFull(conn, method[:]); err != nil || method != [2]byte{0x05, 0x00} {
		_ = conn.Close()
		t.Fatalf("socks5 greeting failed: %v %x", err, method)
	}
	req := []byte{0x05, 0x03, 0x00, 0x01, 0, 0, 0, 0, 0, 0}
	if _, err := conn.Write(req); err != nil {
		_ = conn.Close()
		t.Fatal(err)
	}
	var reply [10]byte
	if _, err := io.ReadFull(conn, reply[:]); err != nil {
		_ = conn.Close()
		return nil, nil, 0xFF
	}
	if reply[1] != 0x00 {
		return conn, nil, reply[1]
	}
	_ = conn.SetDeadline(time.Time{})
	ip := net.IPv4(reply[4], reply[5], reply[6], reply[7])
	port := int(binary.BigEndian.Uint16(reply[8:10]))
	return conn, &net.UDPAddr{IP: ip, Port: port}, 0x00
}

func buildSocks5UDPPacket(rsv [2]byte, frag byte, host string, port uint16, payload []byte) []byte {
	pkt := []byte{rsv[0], rsv[1], frag}
	if ip, err := netip.ParseAddr(host); err == nil {
		if ip.Is4() {
			ip4 := ip.As4()
			pkt = append(pkt, 0x01, ip4[0], ip4[1], ip4[2], ip4[3])
		} else {
			ip16 := ip.As16()
			pkt = append(pkt, 0x04)
			pkt = append(pkt, ip16[:]...)
		}
	} else {
		pkt = append(pkt, 0x03, byte(len(host)))
		pkt = append(pkt, host...)
	}
	pkt = binary.BigEndian.AppendUint16(pkt, port)
	return append(pkt, payload...)
}

func readSocks5UDPEcho(pc net.PacketConn, wait time.Duration) ([]byte, bool) {
	buf := make([]byte, 8192)
	_ = pc.SetReadDeadline(time.Now().Add(wait))
	n, _, err := pc.ReadFrom(buf)
	if err != nil {
		return nil, false
	}
	_, _, payload, ok := parseSocks5UDPDatagram(buf[:n])
	if !ok {
		return nil, false
	}
	return slices.Clone(payload), true
}

func fetchPwbNode(t *testing.T, addr string) map[string]any {
	t.Helper()
	_, resp, body, err := rawLocalRequest(t, addr, "GET", "/"+besidePwbName+"?lang=en", addr, nil)
	if err != nil || resp == nil || resp.StatusCode != 200 {
		t.Fatalf("GET %s failed: err=%v resp=%v", besidePwbName, err, resp)
	}
	var doc map[string]any
	if err := json.Unmarshal(body, &doc); err != nil {
		t.Fatalf("invalid pwb json: %v", err)
	}
	nodes := doc["nodes"].([]any)
	return nodes[0].(map[string]any)
}

func startBesideUDP(t *testing.T, list []map[string]any, req openRequest) (*session, *besideHub, string) {
	t.Helper()
	swap(t, &besideAllowLoopback, true)
	req.Nodes = list
	req.Pick = 0
	s := start(t, req)
	s.until("open", func(event any) bool { return event == byte('+') })
	hub := activeBeside.Load()
	if hub == nil {
		t.Fatal("beside hub missing")
	}
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t), Allowed: []string{"127.0.0.1"}})
	started := s.until("started", func(event any) bool {
		ev, ok := event.(besideEvent)
		return ok && ev.Kind == "started"
	}).(besideEvent)
	return s, hub, net.JoinHostPort(started.Host, strconv.Itoa(started.Port))
}

func waitUntil(t *testing.T, timeout time.Duration, desc string, cond func() bool) {
	t.Helper()
	deadline := time.Now().Add(timeout)
	for {
		if cond() {
			return
		}
		if time.Now().After(deadline) {
			t.Fatalf("timed out waiting for %s", desc)
		}
		time.Sleep(15 * time.Millisecond)
	}
}

func TestBesideUDPAssociateAndEcho(t *testing.T) {
	list, servers := udpStrangersServers(t, 1)
	s, hub, proxyAddr := startBesideUDP(t, list, openRequest{Everything: true})
	defer s.stop()

	node := fetchPwbNode(t, proxyAddr)
	if udpFlag, ok := node["udp"].(bool); !ok || !udpFlag {
		t.Fatalf("expected pwb node udp=true, got %+v", node)
	}

	tcpConn, relayAddr, code := dialSocks5UDPAssociate(t, proxyAddr)
	if code != 0x00 || relayAddr == nil {
		t.Fatalf("UDP ASSOCIATE failed: code=%d addr=%v", code, relayAddr)
	}
	defer tcpConn.Close()
	if !relayAddr.IP.Equal(net.IPv4(127, 0, 0, 1)) || relayAddr.Port <= 0 {
		t.Fatalf("unexpected relay bind address: %v", relayAddr)
	}

	pc, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer pc.Close()

	// IPv4 echo through core.
	pkt := buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.5", 3478, []byte("voice-v4"))
	if _, err := pc.WriteTo(pkt, relayAddr); err != nil {
		t.Fatal(err)
	}
	got, ok := readSocks5UDPEcho(pc, 2*time.Second)
	if !ok || string(got) != "voice-v4" || !servers[0].sawUDP("203.0.113.5:3478") {
		t.Fatalf("IPv4 UDP echo failed: ok=%v got=%q saw=%v", ok, string(got), servers[0].udpSaw)
	}

	// Domain echo through core (pin offline resolver for loopback test).
	swap(t, &resolver.DefaultResolver, resolver.Resolver(fixed{"voice.example": "203.0.113.5"}))
	dpkt := buildSocks5UDPPacket([2]byte{0, 0}, 0, "voice.example", 3478, []byte("voice-domain"))
	if _, err := pc.WriteTo(dpkt, relayAddr); err != nil {
		t.Fatal(err)
	}
	dgot, dok := readSocks5UDPEcho(pc, 2*time.Second)
	if !dok || string(dgot) != "voice-domain" || !servers[0].sawUDPPayload("voice-domain") {
		t.Fatalf("domain UDP echo failed: ok=%v got=%q saw=%v", dok, string(dgot), servers[0].udpSaw)
	}

	// Second phone socks5 outbound with udp=true echoes through first phone.
	host, portStr, _ := net.SplitHostPort(proxyAddr)
	port, _ := strconv.Atoi(portStr)
	secondNode, err := clean(map[string]any{
		"type":   "socks5",
		"server": host,
		"port":   float64(port),
		"udp":    true,
	}, "n0")
	if err != nil {
		t.Fatal(err)
	}
	secondReq := openRequest{Nodes: []map[string]any{secondNode}, Pick: 0, Everything: true}
	cfg, err := secondReq.config(checkOnly, []map[string]any{secondNode})
	if err != nil {
		t.Fatal(err)
	}
	proxy := cfg.Proxies["n0"]
	if proxy == nil || !proxy.SupportUDP() {
		t.Fatalf("second phone socks5 outbound should support UDP: %v", proxy)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	dst := &C.Metadata{NetWork: C.UDP, DstIP: netip.MustParseAddr("203.0.113.6"), DstPort: 3478}
	secondPC, err := proxy.ListenPacketContext(ctx, dst)
	if err != nil {
		t.Fatalf("second phone ListenPacketContext failed: %v", err)
	}
	defer secondPC.Close()
	if _, err := secondPC.WriteTo([]byte("phone-two"), dst.UDPAddr()); err != nil {
		t.Fatal(err)
	}
	rbuf := make([]byte, 2048)
	_ = secondPC.SetReadDeadline(time.Now().Add(2 * time.Second))
	rn, _, err := secondPC.ReadFrom(rbuf)
	if err != nil || string(rbuf[:rn]) != "phone-two" {
		t.Fatalf("second phone UDP echo failed: err=%v got=%q", err, string(rbuf[:rn]))
	}
	_ = tcpConn.Close()
	_ = secondPC.Close()
	waitUntil(t, 2*time.Second, "UDP associations cleaned", func() bool {
		return hub.udpAssocCount() == 0 && hub.udpMem.Load() == 0
	})
}

func TestBesideUDPStrangerDatagram(t *testing.T) {
	list, servers := udpStrangersServers(t, 1)
	s, hub, proxyAddr := startBesideUDP(t, list, openRequest{Everything: true})
	defer s.stop()

	// Unallowed device attempting UDP ASSOCIATE gets 0 bytes and triggers ask.
	hub.handle(besideCommand{Action: "revoke", Address: "127.0.0.1"})
	conn, err := net.DialTimeout("tcp4", proxyAddr, 2*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	_ = conn.SetDeadline(time.Now().Add(2 * time.Second))
	_, _ = conn.Write([]byte{0x05, 0x01, 0x00})
	if n, rerr := conn.Read(make([]byte, 8)); n > 0 || rerr == nil {
		t.Fatalf("stranger received bytes: n=%d err=%v", n, rerr)
	}
	_ = conn.Close()
	s.until("ask", func(event any) bool {
		ev, ok := event.(besideEvent)
		return ok && ev.Kind == "ask" && ev.Address == "127.0.0.1"
	})

	// Active relay bound on loopback drops datagrams from a different IP (127.0.0.1 != 192.168.1.20).
	pc, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer pc.Close()
	near, far := net.Pipe()
	defer near.Close()
	defer far.Close()
	assoc := &besideUDPAssoc{
		hub:     hub,
		id:      besideUDPAssocSeq.Add(1),
		inName:  "beside-udp-stranger-test",
		peerIP:  netip.MustParseAddr("192.168.1.20"),
		peer:    "192.168.1.20",
		conn:    near,
		pc:      pc,
		bufMem:  int64(besideMaxUDPDatagram + besideUDPHeaderReserve),
		targets: map[string]time.Time{},
	}
	assoc.touch()
	hub.mu.Lock()
	hub.allowed["192.168.1.20"] = true
	if hub.udpAssocs == nil {
		hub.udpAssocs = map[*besideUDPAssoc]string{}
	}
	if hub.udpPerDevice == nil {
		hub.udpPerDevice = map[string]int{}
	}
	hub.udpAssocs[assoc] = assoc.peer
	hub.udpPerDevice[assoc.peer]++
	hub.mu.Unlock()
	done := make(chan struct{})
	go func() {
		defer close(done)
		assoc.readLoop()
	}()

	sender, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer sender.Close()
	pkt := buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.5", 3478, []byte("from-stranger"))
	if _, err := sender.WriteTo(pkt, pc.LocalAddr()); err != nil {
		t.Fatal(err)
	}
	if _, ok := readSocks5UDPEcho(sender, 200*time.Millisecond); ok {
		t.Fatal("stranger datagram was echoed")
	}
	if servers[0].sawUDPPayload("from-stranger") {
		t.Fatal("stranger datagram reached server")
	}
	assoc.close()
	<-done
}

func TestBesideUDPPrivateTargetsAndDNSRefused(t *testing.T) {
	list, servers := udpStrangersServers(t, 1)
	s, _, proxyAddr := startBesideUDP(t, list, openRequest{Everything: true})
	defer s.stop()

	trap, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer trap.Close()
	trapPort := uint16(trap.LocalAddr().(*net.UDPAddr).Port)
	trapHit := make(chan struct{}, 1)
	go func() {
		buf := make([]byte, 256)
		n, _, err := trap.ReadFrom(buf)
		if err == nil && n > 0 {
			trapHit <- struct{}{}
		}
	}()

	tcpConn, relayAddr, code := dialSocks5UDPAssociate(t, proxyAddr)
	if code != 0x00 {
		t.Fatalf("UDP ASSOCIATE failed: %d", code)
	}
	defer tcpConn.Close()
	pc, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer pc.Close()

	blocked := []struct {
		host string
		port uint16
	}{
		{"127.0.0.1", trapPort},
		{"192.168.1.1", 3478},
		{"10.0.0.1", 3478},
		{"172.16.0.1", 3478},
		{"169.254.169.254", 3478},
		{"100.64.0.1", 3478},
		{"198.18.0.2", 53},
		{"::1", 3478},
		{"fe80::1", 3478},
		{"fc00::1", 3478},
		{"::ffff:127.0.0.1", 3478},
		{"64:ff9b::7f00:1", 3478},
		{"localhost", 3478},
		{"router.local", 3478},
		{"box.lan", 3478},
		// DNS port 53 must be refused over the UDP relay.
		{"1.1.1.1", 53},
		{"8.8.8.8", 53},
		{"dns.example", 53},
	}
	for _, tc := range blocked {
		pkt := buildSocks5UDPPacket([2]byte{0, 0}, 0, tc.host, tc.port, []byte("blocked-probe"))
		if _, err := pc.WriteTo(pkt, relayAddr); err != nil {
			t.Fatal(err)
		}
	}

	// Valid target proves the relay is alive and processed earlier datagrams.
	okPkt := buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.5", 3478, []byte("valid-after-blocked"))
	if _, err := pc.WriteTo(okPkt, relayAddr); err != nil {
		t.Fatal(err)
	}
	got, ok := readSocks5UDPEcho(pc, 2*time.Second)
	if !ok || string(got) != "valid-after-blocked" {
		t.Fatalf("valid datagram failed: ok=%v got=%q", ok, string(got))
	}
	if servers[0].sawUDPPayload("blocked-probe") || servers[0].sawUDPPort(53) {
		t.Fatalf("blocked target or DNS port 53 reached server: %v", servers[0].udpSaw)
	}
	select {
	case <-trapHit:
		t.Fatal("shared device UDP reached loopback trap")
	case <-time.After(100 * time.Millisecond):
	}
}

func TestBesideUDPFragmentRefused(t *testing.T) {
	list, servers := udpStrangersServers(t, 1)
	s, _, proxyAddr := startBesideUDP(t, list, openRequest{Everything: true})
	defer s.stop()

	tcpConn, relayAddr, code := dialSocks5UDPAssociate(t, proxyAddr)
	if code != 0x00 {
		t.Fatalf("UDP ASSOCIATE failed: %d", code)
	}
	defer tcpConn.Close()
	pc, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer pc.Close()

	bad := [][]byte{
		buildSocks5UDPPacket([2]byte{0, 0}, 1, "203.0.113.5", 3478, []byte("frag-one")),
		buildSocks5UDPPacket([2]byte{0, 0}, 0x80, "203.0.113.5", 3478, []byte("frag-80")),
		buildSocks5UDPPacket([2]byte{0x01, 0}, 0, "203.0.113.5", 3478, []byte("bad-rsv")),
	}
	for _, pkt := range bad {
		if _, err := pc.WriteTo(pkt, relayAddr); err != nil {
			t.Fatal(err)
		}
	}
	good := buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.5", 3478, []byte("frag-zero"))
	if _, err := pc.WriteTo(good, relayAddr); err != nil {
		t.Fatal(err)
	}
	got, ok := readSocks5UDPEcho(pc, 2*time.Second)
	if !ok || string(got) != "frag-zero" {
		t.Fatalf("valid unfragmented datagram failed: ok=%v got=%q", ok, string(got))
	}
	for _, text := range []string{"frag-one", "frag-80", "bad-rsv"} {
		if servers[0].sawUDPPayload(text) {
			t.Fatalf("invalid datagram %q reached server", text)
		}
	}
}

func TestBesideUDPTCPCloseEndsRelay(t *testing.T) {
	list, servers := udpStrangersServers(t, 1)
	s, hub, proxyAddr := startBesideUDP(t, list, openRequest{Everything: true})
	defer s.stop()

	// Closing TCP ends relay and frees memory.
	tcpConn, relayAddr, code := dialSocks5UDPAssociate(t, proxyAddr)
	if code != 0x00 {
		t.Fatalf("UDP ASSOCIATE failed: %d", code)
	}
	pc, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer pc.Close()
	if _, err := pc.WriteTo(buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.5", 3478, []byte("before-close")), relayAddr); err != nil {
		t.Fatal(err)
	}
	if got, ok := readSocks5UDPEcho(pc, 2*time.Second); !ok || string(got) != "before-close" {
		t.Fatalf("initial echo failed: ok=%v got=%q", ok, string(got))
	}
	_ = tcpConn.Close()
	waitUntil(t, 2*time.Second, "TCP close tears down UDP assoc", func() bool {
		return hub.udpAssocCount() == 0 && hub.udpMem.Load() == 0
	})
	if _, err := pc.WriteTo(buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.5", 3478, []byte("after-close")), relayAddr); err != nil {
		t.Fatal(err)
	}
	if _, ok := readSocks5UDPEcho(pc, 200*time.Millisecond); ok || servers[0].sawUDPPayload("after-close") {
		t.Fatal("datagram passed after TCP connection closed")
	}

	// Revoke closes active UDP association.
	tcpConn2, _, code := dialSocks5UDPAssociate(t, proxyAddr)
	if code != 0x00 {
		t.Fatalf("second UDP ASSOCIATE failed: %d", code)
	}
	defer tcpConn2.Close()
	hub.handle(besideCommand{Action: "revoke", Address: "127.0.0.1"})
	waitUntil(t, 2*time.Second, "revoke tears down UDP assoc", func() bool {
		return hub.udpAssocCount() == 0 && hub.udpMem.Load() == 0
	})

	// Stop closes active UDP association.
	hub.handle(besideCommand{Action: "allow", Address: "127.0.0.1"})
	tcpConn3, _, code := dialSocks5UDPAssociate(t, proxyAddr)
	if code != 0x00 {
		t.Fatalf("third UDP ASSOCIATE failed: %d", code)
	}
	defer tcpConn3.Close()
	hub.stop("stopped")
	waitUntil(t, 2*time.Second, "stop tears down UDP assoc", func() bool {
		return hub.udpAssocCount() == 0 && hub.udpMem.Load() == 0
	})
}

func TestBesideUDPNoUDPServerAndRules(t *testing.T) {
	t.Run("tcp_only_server", func(t *testing.T) {
		list, _ := udpStrangersServers(t, 1)
		list[0]["udp"] = false
		s, _, proxyAddr := startBesideUDP(t, list, openRequest{Everything: true})
		defer s.stop()

		node := fetchPwbNode(t, proxyAddr)
		if _, hasUDP := node["udp"]; hasUDP {
			t.Fatalf("tcp-only server should omit udp in pwb: %+v", node)
		}
		tcpConn, _, code := dialSocks5UDPAssociate(t, proxyAddr)
		if tcpConn != nil {
			_ = tcpConn.Close()
		}
		if code != 0x07 {
			t.Fatalf("expected command not supported (0x07), got 0x%02x", code)
		}
	})

	t.Run("hide_proving_then_open", func(t *testing.T) {
		swap(t, &besideAllowLoopback, true)
		list, _ := udpStrangersServers(t, 1)
		hiding(t, namesMe(t, "192.0.2.1", late), namesMe(t, "", 0))
		s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Hide: true})
		defer s.stop()
		s.until("proving", func(event any) bool { r, ok := event.(report); return ok && r.Proving })

		hub := activeBeside.Load()
		hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t), Allowed: []string{"127.0.0.1"}})
		started := s.until("started", func(event any) bool {
			ev, ok := event.(besideEvent)
			return ok && ev.Kind == "started"
		}).(besideEvent)
		proxyAddr := net.JoinHostPort(started.Host, strconv.Itoa(started.Port))

		nodeBefore := fetchPwbNode(t, proxyAddr)
		if _, hasUDP := nodeBefore["udp"]; hasUDP {
			t.Fatalf("proving hide session must omit udp in pwb: %+v", nodeBefore)
		}
		earlyConn, _, earlyCode := dialSocks5UDPAssociate(t, proxyAddr)
		if earlyConn != nil {
			_ = earlyConn.Close()
		}
		if earlyCode != 0x03 {
			t.Fatalf("expected 0x03 while proving, got 0x%02x", earlyCode)
		}

		s.until("open", func(event any) bool { return event == byte('+') })
		nodeAfter := fetchPwbNode(t, proxyAddr)
		if udpFlag, ok := nodeAfter["udp"].(bool); !ok || !udpFlag {
			t.Fatalf("expected udp=true after hide proven, got %+v", nodeAfter)
		}
		tcpConn, relayAddr, code := dialSocks5UDPAssociate(t, proxyAddr)
		if code != 0x00 {
			t.Fatalf("UDP ASSOCIATE after hide proven failed: %d", code)
		}
		defer tcpConn.Close()
		pc, err := net.ListenPacket("udp4", "127.0.0.1:0")
		if err != nil {
			t.Fatal(err)
		}
		defer pc.Close()
		if _, err := pc.WriteTo(buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.5", 3478, []byte("after-hide")), relayAddr); err != nil {
			t.Fatal(err)
		}
		if got, ok := readSocks5UDPEcho(pc, 2*time.Second); !ok || string(got) != "after-hide" {
			t.Fatalf("UDP echo after hide proven failed: ok=%v got=%q", ok, string(got))
		}
	})

	t.Run("ward_and_ad_block", func(t *testing.T) {
		list, servers := udpStrangersServers(t, 1)
		s, _, proxyAddr := startBesideUDP(t, list, openRequest{Everything: true, BlockAds: true, Strangers: []int{0}})
		defer s.stop()

		tcpConn, relayAddr, code := dialSocks5UDPAssociate(t, proxyAddr)
		if code != 0x00 {
			t.Fatalf("UDP ASSOCIATE failed: %d", code)
		}
		defer tcpConn.Close()
		pc, err := net.ListenPacket("udp4", "127.0.0.1:0")
		if err != nil {
			t.Fatal(err)
		}
		defer pc.Close()

		// Plain ports blocked by ward, ad domain blocked by adRule on the same assoc.
		for _, tc := range []struct {
			host string
			port uint16
			text string
		}{
			{"203.0.113.5", 3478, "call-ok"},
			{"203.0.113.5", 80, "plain-80"},
			{"203.0.113.5", 389, "plain-389"},
			{"www.doubleclick.net", 3478, "ad-udp"},
		} {
			if _, err := pc.WriteTo(buildSocks5UDPPacket([2]byte{0, 0}, 0, tc.host, tc.port, []byte(tc.text)), relayAddr); err != nil {
				t.Fatal(err)
			}
		}
		if got, ok := readSocks5UDPEcho(pc, 2*time.Second); !ok || string(got) != "call-ok" {
			t.Fatalf("expected call-ok echo: ok=%v got=%q", ok, string(got))
		}
		// Give tunnel goroutines a brief moment to drop blocked packets.
		time.Sleep(150 * time.Millisecond)
		for _, bad := range []string{"plain-80", "plain-389", "ad-udp"} {
			if servers[0].sawUDPPayload(bad) {
				t.Fatalf("blocked packet %q reached stranger server", bad)
			}
		}
	})

	t.Run("split_mode_stays_in_server", func(t *testing.T) {
		list, servers := udpStrangersServers(t, 1)
		s, _, proxyAddr := startBesideUDP(t, list, openRequest{Everything: false})
		defer s.stop()

		tcpConn, relayAddr, code := dialSocks5UDPAssociate(t, proxyAddr)
		if code != 0x00 {
			t.Fatalf("UDP ASSOCIATE failed in split mode: %d", code)
		}
		defer tcpConn.Close()
		pc, err := net.ListenPacket("udp4", "127.0.0.1:0")
		if err != nil {
			t.Fatal(err)
		}
		defer pc.Close()
		if _, err := pc.WriteTo(buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.9", 3478, []byte("split-through-server")), relayAddr); err != nil {
			t.Fatal(err)
		}
		got, ok := readSocks5UDPEcho(pc, 2*time.Second)
		if !ok || string(got) != "split-through-server" || !servers[0].sawUDP("203.0.113.9:3478") {
			t.Fatalf("split-mode UDP did not go through server: ok=%v got=%q saw=%v", ok, string(got), servers[0].udpSaw)
		}
	})
}

func TestBesideUDPLimits(t *testing.T) {
	t.Run("datagram_size_and_targets", func(t *testing.T) {
		swap(t, &besideMaxUDPTargetsPerDevice, 2)
		list, servers := udpStrangersServers(t, 1)
		s, _, proxyAddr := startBesideUDP(t, list, openRequest{Everything: true})
		defer s.stop()

		tcpConn, relayAddr, code := dialSocks5UDPAssociate(t, proxyAddr)
		if code != 0x00 {
			t.Fatalf("UDP ASSOCIATE failed: %d", code)
		}
		defer tcpConn.Close()
		pc, err := net.ListenPacket("udp4", "127.0.0.1:0")
		if err != nil {
			t.Fatal(err)
		}
		defer pc.Close()

		// Oversized datagram is dropped.
		big := make([]byte, besideMaxUDPDatagram+100)
		copy(big, "oversized-marker")
		_, _ = pc.WriteTo(buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.1", 3478, big), relayAddr)
		if _, ok := readSocks5UDPEcho(pc, 150*time.Millisecond); ok {
			t.Fatal("oversized datagram was echoed")
		}

		// Two distinct targets allowed; third dropped; first still works.
		for _, pair := range []struct {
			host string
			msg  string
		}{
			{"203.0.113.1", "t1"},
			{"203.0.113.2", "t2"},
		} {
			if _, err := pc.WriteTo(buildSocks5UDPPacket([2]byte{0, 0}, 0, pair.host, 3478, []byte(pair.msg)), relayAddr); err != nil {
				t.Fatal(err)
			}
			got, ok := readSocks5UDPEcho(pc, 2*time.Second)
			if !ok || string(got) != pair.msg {
				t.Fatalf("target %s failed: ok=%v got=%q", pair.host, ok, string(got))
			}
		}
		if _, err := pc.WriteTo(buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.3", 3478, []byte("t3-dropped")), relayAddr); err != nil {
			t.Fatal(err)
		}
		if _, ok := readSocks5UDPEcho(pc, 150*time.Millisecond); ok || servers[0].sawUDP("203.0.113.3:3478") {
			t.Fatal("third target exceeded per-device limit")
		}
		if _, err := pc.WriteTo(buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.1", 3478, []byte("t1-again")), relayAddr); err != nil {
			t.Fatal(err)
		}
		if got, ok := readSocks5UDPEcho(pc, 2*time.Second); !ok || string(got) != "t1-again" {
			t.Fatalf("existing target failed after cap reached: ok=%v got=%q", ok, string(got))
		}
	})

	t.Run("idle_timeout", func(t *testing.T) {
		swap(t, &besideUDPIdleTimeout, 150*time.Millisecond)
		list, _ := udpStrangersServers(t, 1)
		s, hub, proxyAddr := startBesideUDP(t, list, openRequest{Everything: true})
		defer s.stop()

		tcpConn, _, code := dialSocks5UDPAssociate(t, proxyAddr)
		if code != 0x00 {
			t.Fatalf("UDP ASSOCIATE failed: %d", code)
		}
		defer tcpConn.Close()
		_ = tcpConn.SetReadDeadline(time.Now().Add(2 * time.Second))
		if _, err := tcpConn.Read(make([]byte, 8)); err == nil {
			t.Fatal("idle UDP association did not close TCP control connection")
		}
		waitUntil(t, 2*time.Second, "idle timeout frees assoc and mem", func() bool {
			return hub.udpAssocCount() == 0 && hub.udpMem.Load() == 0
		})
	})

	t.Run("total_memory_limit", func(t *testing.T) {
		list, _ := udpStrangersServers(t, 1)
		s, hub, proxyAddr := startBesideUDP(t, list, openRequest{Everything: true})
		defer s.stop()

		// Budget too small for even one relay buffer refuses association.
		swap(t, &besideMaxUDPMemory, 128)
		conn, _, code := dialSocks5UDPAssociate(t, proxyAddr)
		if conn != nil {
			_ = conn.Close()
		}
		if code != 0x01 {
			t.Fatalf("expected failure 0x01 under memory limit, got 0x%02x", code)
		}

		// Budget fits buffer + small packet; larger packet is dropped.
		swap(t, &besideMaxUDPMemory, int64(besideMaxUDPDatagram+besideUDPHeaderReserve+16))
		tcpConn, relayAddr, code := dialSocks5UDPAssociate(t, proxyAddr)
		if code != 0x00 {
			t.Fatalf("UDP ASSOCIATE failed with tight budget: %d", code)
		}
		pc, err := net.ListenPacket("udp4", "127.0.0.1:0")
		if err != nil {
			t.Fatal(err)
		}
		defer pc.Close()
		if _, err := pc.WriteTo(buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.5", 3478, []byte("small-ok")), relayAddr); err != nil {
			t.Fatal(err)
		}
		if got, ok := readSocks5UDPEcho(pc, 2*time.Second); !ok || string(got) != "small-ok" {
			t.Fatalf("small packet failed under tight budget: ok=%v got=%q", ok, string(got))
		}
		if _, err := pc.WriteTo(buildSocks5UDPPacket([2]byte{0, 0}, 0, "203.0.113.5", 3478, make([]byte, 100)), relayAddr); err != nil {
			t.Fatal(err)
		}
		if _, ok := readSocks5UDPEcho(pc, 150*time.Millisecond); ok {
			t.Fatal("packet exceeding memory budget was echoed")
		}
		_ = tcpConn.Close()
		waitUntil(t, 2*time.Second, "memory returns to zero", func() bool {
			return hub.udpAssocCount() == 0 && hub.udpMem.Load() == 0
		})
	})
}
