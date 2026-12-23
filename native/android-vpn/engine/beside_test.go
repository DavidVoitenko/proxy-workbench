// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bufio"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"runtime"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/metacubex/mihomo/config"
)

func readBesideEvents(t *testing.T, ch <-chan besideEvent, wantKind string) besideEvent {
	t.Helper()
	timer := time.NewTimer(3 * time.Second)
	defer timer.Stop()
	for {
		select {
		case ev := <-ch:
			if ev.Kind == wantKind {
				return ev
			}
		case <-timer.C:
			t.Fatalf("timed out waiting for beside event %q", wantKind)
		}
	}
}

func makeTestHub(t *testing.T, hasGroup bool, carrier func() int) (*besideHub, chan besideEvent) {
	t.Helper()
	near, far := net.Pipe()
	t.Cleanup(func() {
		_ = near.Close()
		_ = far.Close()
	})
	events := make(chan besideEvent, 64)
	go func() {
		for {
			var tag [1]byte
			if _, err := io.ReadFull(near, tag[:]); err != nil {
				return
			}
			var size [2]byte
			if _, err := io.ReadFull(near, size[:]); err != nil {
				return
			}
			body := make([]byte, binary.BigEndian.Uint16(size[:]))
			if _, err := io.ReadFull(near, body); err != nil {
				return
			}
			if tag[0] == 'L' {
				var ev besideEvent
				if err := unmarshalBesideEvent(body, &ev); err == nil {
					events <- ev
				}
			}
		}
	}()
	hub := newBesideHub(far, hasGroup, carrier)
	t.Cleanup(func() { hub.stop("") })
	return hub, events
}

func unmarshalBesideEvent(body []byte, ev *besideEvent) error {
	// Parse via standard helper in policy.go (json is already used by beside.go).
	return parseBesideJSON(body, ev)
}

func TestBesideListenValidationAndFallback(t *testing.T) {
	swap(t, &besideAllowLoopback, false)
	for _, good := range []string{"192.168.1.10", "192.168.43.1", "10.0.0.5", "172.16.0.2"} {
		if _, ok := validBesideHost(good); !ok {
			t.Errorf("valid private IPv4 refused: %s", good)
		}
	}
	for _, bad := range []string{
		"", "0.0.0.0", "127.0.0.1", "169.254.1.1", "100.64.0.1", "8.8.8.8",
		"224.0.0.1", "255.255.255.255", "::", "::1", "fe80::1", "fc00::1",
		"2001:db8::1", "fe80::1%wlan0", "::ffff:192.168.1.1", "not-an-ip",
	} {
		if _, ok := validBesideHost(bad); ok {
			t.Errorf("invalid listen host accepted: %s", bad)
		}
	}

	// Fallback when preferred port is already occupied.
	swap(t, &besideAllowLoopback, true)
	busy, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer busy.Close()
	busyPort := busy.Addr().(*net.TCPAddr).Port

	hub, events := makeTestHub(t, true, func() int { return 0 })
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: busyPort})
	ev := readBesideEvents(t, events, "started")
	if ev.Host != "127.0.0.1" || ev.Port <= 0 || ev.Port == busyPort {
		t.Fatalf("expected fallback port, got %+v (busy=%d)", ev, busyPort)
	}
}

func TestBesideRefusedStranger(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	hub, events := makeTestHub(t, true, func() int { return 0 })
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t)})
	started := readBesideEvents(t, events, "started")
	addr := net.JoinHostPort(started.Host, strconv.Itoa(started.Port))

	// Unknown device is closed immediately and reported once as "ask".
	conn, err := net.DialTimeout("tcp4", addr, 2*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	_ = conn.SetDeadline(time.Now().Add(2 * time.Second))
	_, _ = io.WriteString(conn, "CONNECT example.com:443 HTTP/1.1\r\nHost: example.com:443\r\n\r\n")
	if n, err := conn.Read(make([]byte, 16)); n > 0 || err == nil {
		t.Fatalf("stranger received data: n=%d err=%v", n, err)
	}
	_ = conn.Close()

	ask := readBesideEvents(t, events, "ask")
	if ask.Address != "127.0.0.1" {
		t.Fatalf("unexpected ask address: %+v", ask)
	}

	// Second attempt inside cooldown must not trigger a second ask event.
	conn2, err := net.DialTimeout("tcp4", addr, 2*time.Second)
	if err == nil {
		_ = conn2.Close()
	}
	select {
	case extra := <-events:
		if extra.Kind == "ask" {
			t.Fatalf("ask event not rate-limited: %+v", extra)
		}
	case <-time.After(150 * time.Millisecond):
	}

	// Unknown address cache is capped at besideMaxAsking (16).
	now := time.Now()
	hub.mu.Lock()
	clear(hub.asked)
	for i := 1; i <= besideMaxAsking+5; i++ {
		want := i <= besideMaxAsking
		if got := hub.recordUnknownLocked(fmt.Sprintf("192.168.1.%d", i), now); got != want {
			hub.mu.Unlock()
			t.Fatalf("index %d: got %v want %v (len=%d)", i, got, want, len(hub.asked))
		}
	}
	if len(hub.asked) != besideMaxAsking {
		hub.mu.Unlock()
		t.Fatalf("expected %d remembered unknown devices, got %d", besideMaxAsking, len(hub.asked))
	}
	// Duplicate within cooldown returns false; after cooldown it returns true again.
	if hub.recordUnknownLocked("192.168.1.1", now.Add(besideAskCooldown/2)) {
		hub.mu.Unlock()
		t.Fatal("duplicate inside cooldown returned true")
	}
	if !hub.recordUnknownLocked("192.168.1.1", now.Add(besideAskCooldown+time.Second)) {
		hub.mu.Unlock()
		t.Fatal("expired cooldown did not allow ask again")
	}
	hub.mu.Unlock()
}

func dialHTTPConnect(t *testing.T, proxyAddr, target string) (net.Conn, string) {
	t.Helper()
	conn, err := net.DialTimeout("tcp4", proxyAddr, 3*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	_ = conn.SetDeadline(time.Now().Add(5 * time.Second))
	if _, err := fmt.Fprintf(conn, "CONNECT %s HTTP/1.1\r\nHost: %s\r\n\r\n", target, target); err != nil {
		_ = conn.Close()
		t.Fatal(err)
	}
	br := bufio.NewReader(conn)
	line, err := br.ReadString('\n')
	if err != nil {
		_ = conn.Close()
		return nil, ""
	}
	for {
		hdr, err := br.ReadString('\n')
		if err != nil || hdr == "\r\n" || hdr == "\n" {
			break
		}
	}
	return conn, strings.TrimSpace(line)
}

func dialSocks5Connect(t *testing.T, proxyAddr, host string, port uint16) (net.Conn, byte) {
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
	req := []byte{0x05, 0x01, 0x00, 0x03, byte(len(host))}
	req = append(req, host...)
	req = binary.BigEndian.AppendUint16(req, port)
	if _, err := conn.Write(req); err != nil {
		_ = conn.Close()
		t.Fatal(err)
	}
	var reply [10]byte
	if _, err := io.ReadFull(conn, reply[:]); err != nil {
		_ = conn.Close()
		return nil, 0xFF
	}
	return conn, reply[1]
}

func TestBesideAllowedDevice(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	list, robbers := strangersServers(t, 1)
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, BlockAds: true, Strangers: []int{0}})
	s.until("open", func(event any) bool { return event == byte('+') })

	hub := activeBeside.Load()
	if hub == nil {
		t.Fatal("beside hub was not attached to running pilot")
	}
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t), Allowed: []string{"127.0.0.1"}})
	started := s.until("started", func(event any) bool {
		ev, ok := event.(besideEvent)
		return ok && ev.Kind == "started"
	}).(besideEvent)
	proxyAddr := net.JoinHostPort(started.Host, strconv.Itoa(started.Port))

	// HTTP CONNECT to an ordinary site goes through the selected server.
	conn, status := dialHTTPConnect(t, proxyAddr, "tv.example:8443")
	if !strings.Contains(status, "200") {
		t.Fatalf("HTTP CONNECT failed: %q", status)
	}
	_, _ = io.WriteString(conn, "hello-connect")
	reply, _ := io.ReadAll(conn)
	_ = conn.Close()
	if !robbers[0].visited("tv.example:8443") || !strings.Contains(string(reply), "200 OK") {
		t.Fatalf("HTTP CONNECT did not pass through server: visited=%v reply=%q", robbers[0].targets, string(reply))
	}

	// SOCKS5 CONNECT also goes through the selected server.
	sconn, code := dialSocks5Connect(t, proxyAddr, "console.example", 8443)
	if code != 0x00 {
		t.Fatalf("SOCKS5 CONNECT failed with code %d", code)
	}
	_, _ = io.WriteString(sconn, "hello-socks")
	sreply, _ := io.ReadAll(sconn)
	_ = sconn.Close()
	if !robbers[0].visited("console.example:8443") || !strings.Contains(string(sreply), "200 OK") {
		t.Fatalf("SOCKS5 CONNECT did not pass through server: visited=%v reply=%q", robbers[0].targets, string(sreply))
	}

	// Ad block rule applies identically to shared devices.
	aconn, _ := dialHTTPConnect(t, proxyAddr, "www.doubleclick.net:8443")
	if aconn != nil {
		data, _ := io.ReadAll(aconn)
		_ = aconn.Close()
		if len(data) > 0 || robbers[0].visited("www.doubleclick.net:8443") {
			t.Fatalf("ad domain bypassed ad block: data=%d visited=%v", len(data), robbers[0].targets)
		}
	}

	// The guard keeps pages without encryption from the owner of the server for shared devices too.
	pconn, err := net.DialTimeout("tcp4", proxyAddr, 3*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	_ = pconn.SetDeadline(time.Now().Add(5 * time.Second))
	_, _ = io.WriteString(pconn, "GET http://plain.example/ HTTP/1.1\r\nHost: plain.example\r\nProxy-Connection: keep-alive\r\n\r\n")
	plainResp, _ := io.ReadAll(pconn)
	_ = pconn.Close()
	guarded := strings.HasPrefix(string(plainResp), "HTTP/1.1 403") || // or the encrypted page of the same site
		strings.HasPrefix(string(plainResp), "HTTP/1.1 307") && strings.Contains(string(plainResp), "Location: https://plain.example/")
	if !guarded || robbers[0].visited("plain.example:80") {
		t.Fatalf("plain HTTP reached stranger: resp=%q targets=%v", string(plainResp), robbers[0].targets)
	}
	s.stop()
}

func TestBesidePrivateTargetsRefused(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	// Local listener that must never be reached by a shared device.
	trap, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer trap.Close()
	var hits sync.WaitGroup
	trapHit := make(chan struct{}, 1)
	go func() {
		for {
			c, err := trap.Accept()
			if err != nil {
				return
			}
			hits.Add(1)
			select {
			case trapHit <- struct{}{}:
			default:
			}
			_ = c.Close()
			hits.Done()
		}
	}()
	trapPort := trap.Addr().(*net.TCPAddr).Port

	blocked := []string{
		fmt.Sprintf("127.0.0.1:%d", trapPort),
		"192.168.1.1:80",
		"10.0.0.1:80",
		"172.16.0.1:80",
		"169.254.169.254:80",
		"100.64.0.1:80",
		"198.18.0.2:53",
		"[::1]:80",
		"[fe80::1]:80",
		"[fc00::1]:80",
		"[::ffff:127.0.0.1]:80",
		"localhost:80",
		"router.local:80",
		"box.lan:80",
		"127.1:80",
		"0x7f.0.0.1:80",
		"2130706433:80",
		"64:ff9b::7f00:1",
	}
	for _, entry := range blocked {
		host := entry
		port := uint16(80)
		if h, p, ok := splitBesideHostPort(entry, 80); ok {
			host, port = h, p
		}
		if _, _, ok := besideTargetAllowed(host, port); ok {
			t.Errorf("blocked target was accepted: %s", entry)
		}
	}

	hub, events := makeTestHub(t, true, func() int { return 0 })
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t), Allowed: []string{"127.0.0.1"}})
	started := readBesideEvents(t, events, "started")
	proxyAddr := net.JoinHostPort(started.Host, strconv.Itoa(started.Port))

	for _, target := range blocked[:len(blocked)-1] {
		conn, status := dialHTTPConnect(t, proxyAddr, target)
		if conn != nil {
			_ = conn.Close()
		}
		if !strings.Contains(status, "403") {
			t.Errorf("HTTP CONNECT %s: got %q, want 403", target, status)
		}
	}
	sconn, code := dialSocks5Connect(t, proxyAddr, "127.0.0.1", uint16(trapPort))
	if sconn != nil {
		_ = sconn.Close()
	}
	if code != 0x02 {
		t.Errorf("SOCKS5 127.0.0.1: got code %d, want 2", code)
	}
	select {
	case <-trapHit:
		t.Fatal("shared device reached loopback trap listener")
	case <-time.After(100 * time.Millisecond):
	}
}

func TestBesideStopClosesConnections(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	swap(t, &besideHeaderTimeout, 200*time.Millisecond)

	hub, events := makeTestHub(t, true, func() int { return 0 })
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t), Allowed: []string{"127.0.0.1"}})
	started := readBesideEvents(t, events, "started")
	proxyAddr := net.JoinHostPort(started.Host, strconv.Itoa(started.Port))

	// Idle client is closed by header timeout.
	idle, err := net.DialTimeout("tcp4", proxyAddr, 2*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	_ = idle.SetDeadline(time.Now().Add(2 * time.Second))
	if _, err := idle.Read(make([]byte, 16)); err == nil {
		t.Fatal("idle client was not closed by header timeout")
	}
	_ = idle.Close()

	// Stop closes active tracked connection immediately.
	swap(t, &besideHeaderTimeout, 10*time.Second)
	active, err := net.DialTimeout("tcp4", proxyAddr, 2*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	defer active.Close()
	time.Sleep(50 * time.Millisecond)
	hub.stop("stopped")
	stopped := readBesideEvents(t, events, "stopped")
	if stopped.Code != "stopped" {
		t.Fatalf("unexpected stop event: %+v", stopped)
	}
	_ = active.SetDeadline(time.Now().Add(2 * time.Second))
	if _, err := active.Read(make([]byte, 16)); err == nil {
		t.Fatal("active connection remained open after stop")
	}

	// Revoke closes active tracked connection for that device immediately.
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t), Allowed: []string{"127.0.0.1"}})
	started = readBesideEvents(t, events, "started")
	proxyAddr = net.JoinHostPort(started.Host, strconv.Itoa(started.Port))
	revokedConn, err := net.DialTimeout("tcp4", proxyAddr, 2*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	defer revokedConn.Close()
	time.Sleep(50 * time.Millisecond)
	hub.handle(besideCommand{Action: "revoke", Address: "127.0.0.1"})
	_ = revokedConn.SetDeadline(time.Now().Add(2 * time.Second))
	if _, err := revokedConn.Read(make([]byte, 16)); err == nil {
		t.Fatal("active connection remained open after revoke")
	}
}

func TestBesideNoDirectWayWhileHiding(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	// Serverless session refuses sharing outright.
	noServerHub, noServerEvents := makeTestHub(t, false, func() int { return -1 })
	noServerHub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t)})
	errEv := readBesideEvents(t, noServerEvents, "error")
	if errEv.Code != "no_carrier" {
		t.Fatalf("expected no_carrier error, got %+v", errEv)
	}

	// With Hide=true, nothing may pass while address comparison is pending.
	list, robbers := strangersServers(t, 1)
	hiding(t, namesMe(t, "192.0.2.1", late), namesMe(t, "", 0))
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Hide: true})
	s.until("proving", func(event any) bool { r, ok := event.(report); return ok && r.Proving })

	hub := activeBeside.Load()
	if hub == nil {
		t.Fatal("beside hub missing during proving phase")
	}
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t), Allowed: []string{"127.0.0.1"}})
	started := s.until("started", func(event any) bool {
		ev, ok := event.(besideEvent)
		return ok && ev.Kind == "started"
	}).(besideEvent)
	proxyAddr := net.JoinHostPort(started.Host, strconv.Itoa(started.Port))

	earlyConn, earlyStatus := dialHTTPConnect(t, proxyAddr, "early.example:8443")
	if earlyConn != nil {
		_ = earlyConn.Close()
	}
	earlySocks, earlyCode := dialSocks5Connect(t, proxyAddr, "early.example", 8443)
	if earlySocks != nil {
		_ = earlySocks.Close()
	}
	if !strings.Contains(earlyStatus, "503") || earlyCode != 0x03 || robbers[0].visited("early.example:8443") {
		t.Fatalf("traffic passed while hiding unverified: http=%q socks=%d visited=%v",
			earlyStatus, earlyCode, robbers[0].targets)
	}

	// After comparison succeeds, allowed device passes through the server.
	s.until("open", func(event any) bool { return event == byte('+') })
	laterConn, laterStatus := dialHTTPConnect(t, proxyAddr, "later.example:8443")
	if !strings.Contains(laterStatus, "200") {
		t.Fatalf("HTTP CONNECT failed after hiding proven: %q", laterStatus)
	}
	_, _ = io.WriteString(laterConn, "ok")
	_, _ = io.ReadAll(laterConn)
	_ = laterConn.Close()
	if !robbers[0].visited("later.example:8443") {
		t.Fatalf("allowed device did not reach server after proof: %v", robbers[0].targets)
	}
	s.stop()
}

type overlapWriter struct {
	mu       sync.Mutex
	buf      []byte
	inFlight atomic.Int32
	overlap  atomic.Bool
}

func (w *overlapWriter) Write(p []byte) (int, error) {
	if w.inFlight.Add(1) > 1 {
		w.overlap.Store(true)
	}
	defer w.inFlight.Add(-1)
	if len(p) > 1 {
		mid := len(p) / 2
		w.mu.Lock()
		w.buf = append(w.buf, p[:mid]...)
		w.mu.Unlock()
		runtime.Gosched()
		w.mu.Lock()
		w.buf = append(w.buf, p[mid:]...)
		w.mu.Unlock()
		return len(p), nil
	}
	w.mu.Lock()
	w.buf = append(w.buf, p...)
	w.mu.Unlock()
	return len(p), nil
}

func TestBesideAndPilotDoNotCorruptFrames(t *testing.T) {
	raw := &overlapWriter{}
	p := openRequest{}.pilot(raw, &config.Config{}, nil, nil)
	p.names = &ordered{gate: new(gate)}
	p.now = report{Now: 0, Real: 12}
	hub := newBesideHub(p.conn, true, func() int { return 0 })

	var wg sync.WaitGroup
	wg.Add(2)
	go func() {
		defer wg.Done()
		for range 50 {
			p.send()
		}
	}()
	go func() {
		defer wg.Done()
		for range 50 {
			hub.emit(besideEvent{Kind: "ask", Address: "192.168.1.23"})
		}
	}()
	wg.Wait()

	if raw.overlap.Load() {
		t.Fatal("concurrent writes overlapped on shared connection")
	}
	data := raw.buf
	pos, count := 0, 0
	for pos < len(data) {
		if pos+3 > len(data) {
			t.Fatalf("truncated frame header at %d/%d", pos, len(data))
		}
		tag := data[pos]
		size := int(binary.BigEndian.Uint16(data[pos+1 : pos+3]))
		pos += 3
		if pos+size > len(data) {
			t.Fatalf("truncated frame body at %d size=%d total=%d", pos, size, len(data))
		}
		body := data[pos : pos+size]
		pos += size
		switch tag {
		case 'S':
			var r report
			if err := json.Unmarshal(body, &r); err != nil {
				t.Fatalf("corrupt S frame %d: %v (%q)", count, err, string(body))
			}
		case 'L':
			var ev besideEvent
			if err := json.Unmarshal(body, &ev); err != nil {
				t.Fatalf("corrupt L frame %d: %v (%q)", count, err, string(body))
			}
		default:
			t.Fatalf("unexpected frame tag %q at frame %d", tag, count)
		}
		count++
	}
	if count != 100 {
		t.Fatalf("expected 100 frames, got %d", count)
	}
}

func TestBesideRejectsSelfPeer(t *testing.T) {
	swap(t, &besideAllowLoopback, false)
	ln, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	hub, _ := makeTestHub(t, true, func() int { return 0 })
	hub.mu.Lock()
	hub.listener = ln
	hub.host = "192.168.1.5"
	hub.allowed["192.168.1.42"] = true
	hub.mu.Unlock()

	hub.allow("192.168.1.5")
	if hub.isAllowed("192.168.1.5") {
		t.Fatal("allow() accepted the phone's own IP")
	}
	if !hub.isAllowed("192.168.1.42") {
		t.Fatal("allow() dropped a legitimate peer")
	}
}
