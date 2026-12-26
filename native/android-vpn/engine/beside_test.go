// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/netip"
	"os"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	"github.com/metacubex/mihomo/config"
	C "github.com/metacubex/mihomo/constant"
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

type fakePeerConn struct {
	net.Conn
	remote net.Addr
}

func (c fakePeerConn) RemoteAddr() net.Addr { return c.remote }

type fakePeerListener struct {
	conns  chan net.Conn
	closed chan struct{}
	once   sync.Once
}

func (l *fakePeerListener) Accept() (net.Conn, error) {
	select {
	case c := <-l.conns:
		return c, nil
	case <-l.closed:
		return nil, net.ErrClosed
	}
}

func (l *fakePeerListener) Close() error {
	l.once.Do(func() { close(l.closed) })
	return nil
}

func (l *fakePeerListener) Addr() net.Addr {
	return &net.TCPAddr{IP: net.IPv4(192, 168, 43, 1), Port: 8899}
}

// Run even on builders without a private address. A phone cannot become its own guest.
func TestBesideSilentForPhoneApps(t *testing.T) {
	swap(t, &besideAllowLoopback, false)
	ln := &fakePeerListener{conns: make(chan net.Conn, 1), closed: make(chan struct{})}
	hub, _ := makeTestHub(t, true, func() int { return 0 })
	hub.listener, hub.host = ln, "192.168.43.1"
	ended := make(chan struct{})
	go func() {
		defer close(ended)
		hub.acceptLoop(ln)
	}()
	defer func() {
		ln.Close()
		<-ended
	}()
	for _, ip := range []string{hub.host, "127.0.0.1"} {
		client, server := net.Pipe()
		ln.conns <- fakePeerConn{Conn: server, remote: &net.TCPAddr{IP: net.ParseIP(ip), Port: 12345}}
		client.SetDeadline(time.Now().Add(3 * time.Second))
		n, err := client.Read(make([]byte, 1))
		client.Close()
		if n != 0 || !errors.Is(err, io.EOF) {
			t.Fatal("the phone's connection was not closed silently", n, err)
		}
	}
}

func TestBesideRejectsOtherOwnIPv4(t *testing.T) {
	swap(t, &besideAllowLoopback, false)
	if !isOwnIPv4(netip.MustParseAddr("127.0.0.1")) {
		t.Fatal("expected 127.0.0.1 to be recognized as own IPv4")
	}
	if isOwnIPv4(netip.MustParseAddr("192.0.2.1")) {
		t.Fatal("expected 192.0.2.1 not to be recognized as own IPv4")
	}

	var ownIP netip.Addr
	addrs, err := net.InterfaceAddrs()
	if err != nil {
		t.Fatalf("InterfaceAddrs: %v", err)
	}
	for _, a := range addrs {
		ipNet, ok := a.(*net.IPNet)
		if !ok {
			continue
		}
		if ip, ok := netip.AddrFromSlice(ipNet.IP); ok {
			ip = ip.Unmap()
			if ip.Is4() && ip.IsPrivate() && isOwnIPv4(ip) {
				ownIP = ip
				break
			}
		}
	}
	if !ownIP.IsValid() {
		t.Skip("no private IPv4 assigned to this host")
	}

	// Pick two RFC 1918 addresses not assigned to this host.
	var otherHost, remoteIP netip.Addr
	for _, cand := range []string{"192.0.2.1", "10.254.253.1", "10.254.253.2", "172.31.253.1", "172.31.253.2"} {
		ip := netip.MustParseAddr(cand)
		if !ip.IsPrivate() || ip == ownIP || isOwnIPv4(ip) {
			continue
		}
		if !otherHost.IsValid() {
			otherHost = ip
		} else {
			remoteIP = ip
			break
		}
	}
	if !otherHost.IsValid() || !remoteIP.IsValid() {
		t.Skip("could not pick unused private IPv4 addresses")
	}

	ln := &fakePeerListener{conns: make(chan net.Conn, 4), closed: make(chan struct{})}
	hub, events := makeTestHub(t, true, func() int { return 0 })
	hub.mu.Lock()
	hub.listener = ln
	hub.host = otherHost.String()
	hub.port = 8899
	hub.mu.Unlock()
	go hub.acceptLoop(ln)

	// allow() must refuse ownIP even though it differs from hub.host.
	hub.allow(ownIP.String())
	if hub.isAllowed(ownIP.String()) {
		t.Fatalf("allow() accepted another own IPv4 %s (host=%s)", ownIP, otherHost)
	}
	if !isBesideSelf(ownIP, otherHost.String()) {
		t.Fatalf("isBesideSelf() did not flag own IPv4 %s", ownIP)
	}
	if isBesideSelf(remoteIP, otherHost.String()) {
		t.Fatalf("isBesideSelf() flagged remote IPv4 %s", remoteIP)
	}

	// acceptLoop must close a connection from ownIP immediately without emitting ask.
	for _, payload := range []string{
		"GET / HTTP/1.1\r\nHost: " + otherHost.String() + ":8899\r\n\r\n",
		"CONNECT example.com:443 HTTP/1.1\r\nHost: example.com:443\r\n\r\n",
	} {
		client, server := net.Pipe()
		ln.conns <- fakePeerConn{Conn: server, remote: &net.TCPAddr{IP: ownIP.AsSlice(), Port: 54321}}
		_ = client.SetDeadline(time.Now().Add(2 * time.Second))
		_, _ = io.WriteString(client, payload)
		if n, err := client.Read(make([]byte, 16)); n > 0 || err == nil {
			_ = client.Close()
			t.Fatalf("own IPv4 %s was not closed immediately: n=%d err=%v", ownIP, n, err)
		}
		_ = client.Close()
	}
	select {
	case ev := <-events:
		if ev.Kind == "ask" {
			t.Fatalf("unexpected ask event for own IPv4: %+v", ev)
		}
	case <-time.After(150 * time.Millisecond):
	}

	// A legitimate remote peer still gets asked on CONNECT and accepted by allow().
	client, server := net.Pipe()
	ln.conns <- fakePeerConn{Conn: server, remote: &net.TCPAddr{IP: remoteIP.AsSlice(), Port: 54322}}
	_ = client.SetDeadline(time.Now().Add(2 * time.Second))
	_, _ = io.WriteString(client, "CONNECT example.com:443 HTTP/1.1\r\nHost: example.com:443\r\n\r\n")
	if n, err := client.Read(make([]byte, 16)); n > 0 || err == nil {
		_ = client.Close()
		t.Fatalf("unknown remote peer received data: n=%d err=%v", n, err)
	}
	_ = client.Close()
	ask := readBesideEvents(t, events, "ask")
	if ask.Address != remoteIP.String() {
		t.Fatalf("unexpected ask address: got %q want %q", ask.Address, remoteIP)
	}
	hub.allow(remoteIP.String())
	if !hub.isAllowed(remoteIP.String()) {
		t.Fatalf("allow() dropped legitimate remote peer %s", remoteIP)
	}
}

func rawLocalRequest(t *testing.T, addr, method, target, hostHeader string, headers map[string]string) (string, *http.Response, []byte, error) {
	t.Helper()
	conn, err := net.DialTimeout("tcp4", addr, 2*time.Second)
	if err != nil {
		return "", nil, nil, err
	}
	defer conn.Close()
	_ = conn.SetDeadline(time.Now().Add(3 * time.Second))
	var req strings.Builder
	req.WriteString(method + " " + target + " HTTP/1.1\r\n")
	req.WriteString("Host: " + hostHeader + "\r\n")
	for k, v := range headers {
		req.WriteString(k + ": " + v + "\r\n")
	}
	req.WriteString("Connection: close\r\n\r\n")
	if _, err := io.WriteString(conn, req.String()); err != nil {
		return "", nil, nil, err
	}
	raw, err := io.ReadAll(conn)
	if err != nil {
		return "", nil, nil, err
	}
	if len(raw) == 0 {
		return "", nil, nil, io.EOF
	}
	br := bufio.NewReader(bytes.NewReader(raw))
	dummyReq, _ := http.NewRequest(method, "http://"+hostHeader+target, nil)
	resp, err := http.ReadResponse(br, dummyReq)
	if err != nil {
		return string(raw), nil, nil, err
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(resp.Body)
	return string(raw), resp, body, nil
}

func TestBesidePageByDeviceAndLang(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	apkDir := t.TempDir()
	apkName := "workbench-vpn-1.2.3-android-arm64.apk"
	apkPath := filepath.Join(apkDir, apkName)
	if err := os.WriteFile(apkPath, bytes.Repeat([]byte("A"), 2048), 0o600); err != nil {
		t.Fatal(err)
	}
	hub, events := makeTestHub(t, true, func() int { return 0 })
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t), ApkPath: apkPath, ApkName: apkName})
	started := readBesideEvents(t, events, "started")
	addr := net.JoinHostPort(started.Host, strconv.Itoa(started.Port))
	pacURL := "http://" + addr + "/proxy.pac"

	cases := []struct {
		name      string
		ua        string
		accept    string
		query     string
		wantText  string
		wantNoPac bool
		absent    string
	}{
		{"ios_en", "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)", "en-US,en;q=0.9", "", "Configure Proxy", false, "Use setup script"},
		{"ios_ru", "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X)", "ru-RU,ru;q=0.9,en;q=0.5", "", "Настройка прокси", false, "Сценарий настройки"},
		{"android_en", "Mozilla/5.0 (Linux; Android 14; Pixel 8)", "en-US", "", "Connect through this phone", true, "Configure Proxy"},
		{"android_ru", "Mozilla/5.0 (Linux; Android 14; Pixel 8)", "ru-RU", "", "Подключить через этот телефон", true, "Настройка прокси"},
		{"windows_en", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "en", "", "Use setup script", false, "Auto proxy configuration"},
		{"windows_ru", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "ru", "", "Использовать сценарий настройки", false, "Автонастройка прокси"},
		{"macos_en", "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0)", "en", "", "Auto proxy configuration", false, "Use setup script"},
		{"macos_ru", "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0)", "ru", "", "Автонастройка прокси", false, "GNOME"},
		{"linux_en", "Mozilla/5.0 (X11; Linux x86_64) Gecko/20100101 Firefox/120.0", "en", "", "Network Proxy", false, "Configure Proxy"},
		{"linux_ru", "Mozilla/5.0 (X11; Ubuntu; Linux x86_64)", "ru", "", "Сетевой прокси", false, "Configure Proxy"},
		{"chromeos_en", "Mozilla/5.0 (X11; CrOS x86_64 14541.0.0)", "en", "", "Use the same proxy for all protocols", true, "Network Proxy"},
		{"tv_ps5_en", "Mozilla/5.0 (PlayStation; PlayStation 5/9.00)", "en", "", "Proxy Server", true, "Configure Proxy"},
		{"tv_switch_ru", "Mozilla/5.0 (Nintendo Switch; WifiWebAuthApplet)", "ru", "", "Прокси-сервер", true, "Сетевой прокси"},
		{"tv_smart_en", "Mozilla/5.0 (SMART-TV; LINUX; Tizen 7.0)", "en", "", "Proxy Server", true, "Network Proxy"},
		{"other_q_ru", "CustomBrowser/1.0", "sv;q=0.9,ru;q=0.8,en;q=0.3", "", "настройку прокси", true, "Configure Proxy"},
		{"override_en", "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0)", "ru-RU", "?lang=en&device=tv", "Proxy Server", true, "Настройка прокси"},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			_, resp, body, err := rawLocalRequest(t, addr, "GET", "/"+tc.query, addr, map[string]string{
				"User-Agent":      tc.ua,
				"Accept-Language": tc.accept,
			})
			if err != nil || resp == nil {
				t.Fatalf("request failed: err=%v resp=%v", err, resp)
			}
			if resp.StatusCode != 200 {
				t.Fatalf("status = %d, want 200", resp.StatusCode)
			}
			if len(body) > besideMaxSetupPageBytes {
				t.Fatalf("page too large: %d bytes", len(body))
			}
			if resp.Header.Get("Cache-Control") != "no-store" || resp.Header.Get("X-Content-Type-Options") != "nosniff" || resp.Header.Get("Referrer-Policy") != "no-referrer" {
				t.Fatalf("missing security headers: %v", resp.Header)
			}
			if !strings.Contains(resp.Header.Get("Content-Security-Policy"), "default-src 'none'") {
				t.Fatalf("missing CSP header: %q", resp.Header.Get("Content-Security-Policy"))
			}
			text := string(body)
			if strings.Contains(text, "<script src=") || strings.Contains(text, "<link ") {
				t.Fatalf("page references external asset")
			}
			if !strings.Contains(text, "prefers-color-scheme:light") {
				t.Fatalf("missing light/dark theme support")
			}
			if strings.Contains(text, "—") {
				t.Fatalf("page contains em dash")
			}
			// Check no exclamation marks outside <!doctype html>.
			if strings.Contains(strings.TrimPrefix(text, "<!doctype html>"), "!") {
				t.Fatalf("page contains exclamation mark")
			}
			if !strings.Contains(text, tc.wantText) {
				t.Fatalf("expected %q in page", tc.wantText)
			}
			if tc.absent != "" && strings.Contains(text, tc.absent) {
				t.Fatalf("unexpected %q in page", tc.absent)
			}
			if tc.wantNoPac && strings.Contains(text, pacURL) {
				t.Fatalf("unexpected PAC URL on %s", tc.name)
			}
			if !tc.wantNoPac && !strings.Contains(text, pacURL) {
				t.Fatalf("expected PAC URL %s on %s", pacURL, tc.name)
			}
			if strings.HasPrefix(tc.name, "android_") {
				if !strings.Contains(text, "/"+apkName) || !strings.Contains(text, "/"+besidePwbName) {
					t.Fatalf("android page missing APK or .pwb link")
				}
			}
			if !strings.Contains(text, started.Host) || !strings.Contains(text, strconv.Itoa(started.Port)) {
				t.Fatalf("missing host/port on page")
			}
			if !strings.Contains(text, "How to turn it off") && !strings.Contains(text, "Как выключить") {
				t.Fatalf("missing turn-off section")
			}
			if !strings.Contains(text, "online games") && !strings.Contains(text, "онлайн-игр") {
				t.Fatalf("missing honest games/apps limitation")
			}
		})
	}

	// Wrong Host header refused with 0 bytes for unknown peer and 400 for allowed peer.
	_, resp, _, err := rawLocalRequest(t, addr, "GET", "/", "evil.example", nil)
	if err != io.EOF || resp != nil {
		t.Fatalf("unknown peer wrong Host should get EOF, got resp=%v err=%v", resp, err)
	}
	hub.handle(besideCommand{Action: "allow", Address: "127.0.0.1"})
	_, resp, _, err = rawLocalRequest(t, addr, "GET", "/", "evil.example", nil)
	if err != nil || resp == nil || resp.StatusCode != 400 {
		t.Fatalf("allowed peer wrong Host: got resp=%v err=%v", resp, err)
	}
}

func TestBesidePacFile(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	hub, events := makeTestHub(t, true, func() int { return 0 })
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t)})
	started := readBesideEvents(t, events, "started")
	addr := net.JoinHostPort(started.Host, strconv.Itoa(started.Port))

	_, resp, body, err := rawLocalRequest(t, addr, "GET", "/proxy.pac", addr, nil)
	if err != nil || resp == nil || resp.StatusCode != 200 {
		t.Fatalf("GET /proxy.pac failed: err=%v resp=%v", err, resp)
	}
	if !strings.Contains(resp.Header.Get("Content-Type"), "application/x-ns-proxy-autoconfig") {
		t.Fatalf("bad PAC content-type: %q", resp.Header.Get("Content-Type"))
	}
	if resp.Header.Get("Cache-Control") != "no-store" {
		t.Fatalf("missing no-store on PAC")
	}
	pac := string(body)
	wantProxy := `"PROXY ` + addr + `"`
	if !strings.Contains(pac, wantProxy) {
		t.Fatalf("PAC missing %s", wantProxy)
	}
	if strings.Contains(pac, "; DIRECT") || strings.Contains(pac, "dnsResolve") {
		t.Fatalf("PAC must not fallback to DIRECT or call dnsResolve: %s", pac)
	}

	_, hresp, hbody, err := rawLocalRequest(t, addr, "HEAD", "/proxy.pac", addr, nil)
	if err != nil || hresp == nil || hresp.StatusCode != 200 || len(hbody) != 0 {
		t.Fatalf("HEAD /proxy.pac failed: err=%v resp=%v body=%d", err, hresp, len(hbody))
	}
}

func TestBesideUnknownDevicePageAndPacNoAsk(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	apkDir := t.TempDir()
	apkName := "workbench-vpn-1.2.3-android-arm64.apk"
	apkPath := filepath.Join(apkDir, apkName)
	if err := os.WriteFile(apkPath, []byte("PK\x03\x04test-apk"), 0o600); err != nil {
		t.Fatal(err)
	}
	hub, events := makeTestHub(t, true, func() int { return 0 })
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t), ApkPath: apkPath, ApkName: apkName})
	started := readBesideEvents(t, events, "started")
	addr := net.JoinHostPort(started.Host, strconv.Itoa(started.Port))

	for _, p := range []string{"/", "/favicon.ico", "/proxy.pac", "/" + besidePwbName, "/" + apkName} {
		_, resp, _, err := rawLocalRequest(t, addr, "GET", p, addr, map[string]string{"User-Agent": "Mozilla/5.0 (iPhone)"})
		if err != nil || resp == nil {
			t.Fatalf("GET %s failed: err=%v resp=%v", p, err, resp)
		}
		if p == "/favicon.ico" && resp.StatusCode != 404 {
			t.Fatalf("GET /favicon.ico status=%d want 404", resp.StatusCode)
		}
		if p != "/favicon.ico" && resp.StatusCode != 200 {
			t.Fatalf("GET %s status=%d want 200", p, resp.StatusCode)
		}
	}

	// Ensure no ask event was emitted for local setup/PAC/pwb/APK requests.
	select {
	case ev := <-events:
		if ev.Kind == "ask" {
			t.Fatalf("unexpected ask event for local HTTP requests: %+v", ev)
		}
	case <-time.After(150 * time.Millisecond):
	}

	// Real HTTP CONNECT attempt from unknown peer returns 0 bytes and triggers ask.
	conn, err := net.DialTimeout("tcp4", addr, 2*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	_ = conn.SetDeadline(time.Now().Add(2 * time.Second))
	_, _ = io.WriteString(conn, "CONNECT example.com:443 HTTP/1.1\r\nHost: example.com:443\r\n\r\n")
	if n, err := conn.Read(make([]byte, 16)); n > 0 || err == nil {
		t.Fatalf("unknown CONNECT received bytes: n=%d err=%v", n, err)
	}
	_ = conn.Close()
	ask := readBesideEvents(t, events, "ask")
	if ask.Address != "127.0.0.1" {
		t.Fatalf("unexpected ask event: %+v", ask)
	}

	// Reset cooldown and verify absolute-form HTTP proxy and SOCKS5 also emit ask with 0 bytes.
	hub.mu.Lock()
	clear(hub.asked)
	hub.mu.Unlock()
	conn2, err := net.DialTimeout("tcp4", addr, 2*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	_ = conn2.SetDeadline(time.Now().Add(2 * time.Second))
	_, _ = io.WriteString(conn2, "GET http://example.com/ HTTP/1.1\r\nHost: example.com\r\n\r\n")
	if n, err := conn2.Read(make([]byte, 16)); n > 0 || err == nil {
		t.Fatalf("unknown absolute HTTP proxy received bytes: n=%d err=%v", n, err)
	}
	_ = conn2.Close()
	readBesideEvents(t, events, "ask")

	hub.mu.Lock()
	clear(hub.asked)
	hub.mu.Unlock()
	conn3, err := net.DialTimeout("tcp4", addr, 2*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	_ = conn3.SetDeadline(time.Now().Add(2 * time.Second))
	_, _ = conn3.Write([]byte{0x05, 0x01, 0x00})
	if n, err := conn3.Read(make([]byte, 16)); n > 0 || err == nil {
		t.Fatalf("unknown SOCKS5 received bytes: n=%d err=%v", n, err)
	}
	_ = conn3.Close()
	readBesideEvents(t, events, "ask")
}

func TestBesidePwbAndApkDownload(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	apkDir := t.TempDir()
	apkName := "workbench-vpn-2.0.0-android-arm64.apk"
	apkData := make([]byte, 10000)
	for i := range apkData {
		apkData[i] = byte(i % 251)
	}
	apkPath := filepath.Join(apkDir, apkName)
	if err := os.WriteFile(apkPath, apkData, 0o600); err != nil {
		t.Fatal(err)
	}

	hub, events := makeTestHub(t, true, func() int { return 0 })
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t), ApkPath: apkPath, ApkName: apkName})
	started := readBesideEvents(t, events, "started")
	addr := net.JoinHostPort(started.Host, strconv.Itoa(started.Port))

	// Check /phone-vpn.pwb JSON format.
	_, resp, body, err := rawLocalRequest(t, addr, "GET", "/"+besidePwbName+"?lang=ru", addr, nil)
	if err != nil || resp == nil || resp.StatusCode != 200 {
		t.Fatalf("GET .pwb failed: err=%v resp=%v", err, resp)
	}
	if !strings.Contains(resp.Header.Get("Content-Disposition"), besidePwbName) {
		t.Fatalf("missing attachment header: %q", resp.Header.Get("Content-Disposition"))
	}
	var doc map[string]any
	if err := json.Unmarshal(body, &doc); err != nil {
		t.Fatalf("invalid .pwb json: %v", err)
	}
	if int(doc["pwbpool"].(float64)) != 2 {
		t.Fatalf("unexpected pwbpool version: %v", doc["pwbpool"])
	}
	nodes := doc["nodes"].([]any)
	node := nodes[0].(map[string]any)
	if node["type"] != "socks5" || node["server"] != started.Host || int(node["port"].(float64)) != started.Port {
		t.Fatalf("unexpected .pwb node: %+v", node)
	}

	// Full APK download.
	_, aresp, abody, err := rawLocalRequest(t, addr, "GET", "/"+apkName, addr, nil)
	if err != nil || aresp == nil || aresp.StatusCode != 200 || !bytes.Equal(abody, apkData) {
		t.Fatalf("APK GET mismatch: err=%v status=%v len=%d", err, aresp, len(abody))
	}
	if aresp.Header.Get("Content-Type") != "application/vnd.android.package-archive" {
		t.Fatalf("bad APK content-type: %q", aresp.Header.Get("Content-Type"))
	}

	// HEAD APK.
	_, hresp, hbody, err := rawLocalRequest(t, addr, "HEAD", "/"+apkName, addr, nil)
	if err != nil || hresp == nil || hresp.StatusCode != 200 || len(hbody) != 0 || hresp.Header.Get("Content-Length") != strconv.Itoa(len(apkData)) {
		t.Fatalf("APK HEAD mismatch: err=%v resp=%v body=%d", err, hresp, len(hbody))
	}

	// Range APK download.
	_, rresp, rbody, err := rawLocalRequest(t, addr, "GET", "/"+apkName, addr, map[string]string{"Range": "bytes=9990-"})
	if err != nil || rresp == nil || rresp.StatusCode != 206 || !bytes.Equal(rbody, apkData[9990:]) {
		t.Fatalf("APK Range mismatch: err=%v resp=%v len=%d", err, rresp, len(rbody))
	}
	if rresp.Header.Get("Content-Range") != "bytes 9990-9999/10000" {
		t.Fatalf("bad Content-Range: %q", rresp.Header.Get("Content-Range"))
	}

	// Path traversal refused.
	_, tresp, _, err := rawLocalRequest(t, addr, "GET", "/../secret", addr, nil)
	if err != nil || tresp == nil || tresp.StatusCode != 404 {
		t.Fatalf("traversal should return 404, got err=%v resp=%v", err, tresp)
	}
}

func TestBesideSecondPhonePrivateProxyAndDns(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	// clean() accepts private IPv4 addresses for user-added socks5 and http nodes.
	for _, host := range []string{"192.168.43.1", "10.0.0.5", "172.16.0.2"} {
		for _, kind := range []string{"socks5", "http"} {
			if _, err := clean(map[string]any{"type": kind, "server": host, "port": float64(8899)}, "phone"); err != nil {
				t.Fatalf("clean() refused private %s node %s: %v", kind, host, err)
			}
		}
	}

	// First phone session + beside hub.
	list, robbers := strangersServers(t, 1)
	first := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, BlockAds: true, Strangers: []int{0}})
	first.until("open", func(event any) bool { return event == byte('+') })
	hub := activeBeside.Load()
	if hub == nil {
		t.Fatal("missing beside hub on first phone")
	}
	hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t), Allowed: []string{"127.0.0.1"}})
	started := first.until("started", func(event any) bool {
		ev, ok := event.(besideEvent)
		return ok && ev.Kind == "started"
	}).(besideEvent)

	// Second phone request using the first phone as its own socks5 server.
	secondNode, err := clean(map[string]any{
		"type":   "socks5",
		"server": started.Host,
		"port":   float64(started.Port),
	}, "n0")
	if err != nil {
		t.Fatal(err)
	}
	secondReq := openRequest{
		Nodes:      []map[string]any{secondNode},
		Pick:       0,
		Everything: true,
	}
	cfg, err := secondReq.config(checkOnly, []map[string]any{secondNode})
	if err != nil {
		t.Fatalf("second phone config failed: %v", err)
	}
	// Verify Mihomo DNS configuration routes nameservers through #Auto (the proxy).
	if !cfg.DNS.Enable {
		t.Fatal("second phone DNS should be enabled")
	}
	if len(cfg.DNS.NameServer) == 0 {
		t.Fatal("second phone DNS nameserver list is empty")
	}
	for _, ns := range cfg.DNS.NameServer {
		if ns.ProxyName != autoGroup && (ns.ProxyAdapter == nil || ns.ProxyAdapter.Name() != autoGroup) {
			t.Fatalf("second phone DNS nameserver not routed through proxy: %+v", ns)
		}
	}

	// Dial through second phone's socks5 outbound -> first phone's beside -> first phone's server.
	proxy := cfg.Proxies["n0"]
	if proxy == nil {
		t.Fatal("missing n0 outbound in second phone config")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	conn, err := proxy.DialContext(ctx, &C.Metadata{NetWork: C.TCP, Host: "second-phone.example", DstPort: 8443})
	if err != nil {
		t.Fatalf("second phone dial through first phone failed: %v", err)
	}
	_, _ = io.WriteString(conn, "hello-second-phone")
	reply, _ := io.ReadAll(conn)
	_ = conn.Close()
	if !robbers[0].visited("second-phone.example:8443") || !strings.Contains(string(reply), "200 OK") {
		t.Fatalf("second phone traffic did not reach first phone server: visited=%v reply=%q", robbers[0].targets, string(reply))
	}

	// When first phone stops sharing, the second phone's dial fails as refused/denied.
	hub.stop("stopped")
	ctx2, cancel2 := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel2()
	conn2, err := proxy.DialContext(ctx2, &C.Metadata{NetWork: C.TCP, Host: "after-stop.example", DstPort: 8443})
	if conn2 != nil {
		_ = conn2.Close()
		t.Fatal("dial succeeded after first phone stopped sharing")
	}
	if err == nil || (!errors.Is(err, syscall.ECONNREFUSED) && !denied(err)) {
		t.Fatalf("expected connection refused after stop, got: %v", err)
	}
	first.stop()
}

func TestBesideListenerGeneration(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	hub, events := makeTestHub(t, true, func() int { return 0 })
	check := func(kind string, want int) besideEvent {
		t.Helper()
		event := readBesideEvents(t, events, kind)
		data, err := json.Marshal(event)
		var wire struct{ Generation int }
		if err != nil || json.Unmarshal(data, &wire) != nil || wire.Generation != want {
			t.Fatalf("%s arrived for generation %d, want %d", kind, wire.Generation, want)
		}
		return event
	}
	var start besideCommand
	if err := json.Unmarshal([]byte(`{"action":"start","host":"127.0.0.1","generation":7}`), &start); err != nil {
		t.Fatal(err)
	}
	start.Port = freePort(t)
	hub.handle(start)
	started := check("started", 7)
	conn, err := net.DialTimeout("tcp4", net.JoinHostPort(started.Host, strconv.Itoa(started.Port)), time.Second)
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	if _, err := conn.Write([]byte{0x05}); err != nil {
		t.Fatal(err)
	}
	check("ask", 7)
	hub.stop("stopped")
	check("stopped", 7)
	start.Host = ""
	hub.handle(start)
	check("error", 7)
}

func TestBesideListenerLossAndLateClose(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	hub, events := makeTestHub(t, true, func() int { return 0 })
	cmd := besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t)}
	hub.handle(cmd)
	readBesideEvents(t, events, "started")
	hub.mu.Lock()
	old := hub.listener
	hub.mu.Unlock()
	if err := old.Close(); err != nil {
		t.Fatal(err)
	}
	if stopped := readBesideEvents(t, events, "stopped"); stopped.Code != "listener_lost" {
		t.Fatalf("unexpected stop: %v", stopped)
	}
	hub.handle(cmd)
	next := readBesideEvents(t, events, "started")
	hub.listenerLost(old)
	hub.mu.Lock()
	active := hub.listener != nil && hub.listener != old && hub.port == next.Port
	hub.mu.Unlock()
	if !active || next.Port != cmd.Port {
		t.Fatal("replacement listener lost")
	}
	hub.handle(besideCommand{Action: "stop"})
	if stopped := readBesideEvents(t, events, "stopped"); stopped.Code != "stopped" {
		t.Fatal("manual stop should not trigger recovery")
	}
}

func TestBesideResumeGuestLimit(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	hub, events := makeTestHub(t, true, func() int { return 0 })
	cmd := besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t)}
	for n := 1; n <= 33; n++ {
		cmd.Allowed = append(cmd.Allowed, fmt.Sprintf("192.168.43.%d", n))
	}
	hub.handle(cmd)
	started := readBesideEvents(t, events, "started")
	if len(started.Allowed) != 32 || hub.isAllowed(cmd.Allowed[32]) {
		t.Fatal("restored too many guests")
	}
	hub.allow(cmd.Allowed[32])
	if hub.isAllowed(cmd.Allowed[32]) {
		t.Fatal("accepted a guest above the limit")
	}
	hub.revoke(cmd.Allowed[0])
	hub.allow(cmd.Allowed[32])
	if !hub.isAllowed(cmd.Allowed[32]) || hub.isAllowed(cmd.Allowed[0]) {
		t.Fatal("revocation did not release a place")
	}
}

func TestBesideGuestCannotFollowRecreatedInterface(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	hub, events := makeTestHub(t, true, func() int { return 0 })
	// Same listening address after a restart, but the old interface no longer exists.
	var cmd besideCommand
	if err := json.Unmarshal([]byte(`{"action":"start","host":"127.0.0.1","interface":"ap0","index":2147483647,"allowed":["192.168.43.2"]}`), &cmd); err != nil {
		t.Fatal(err)
	}
	cmd.Port = freePort(t)
	hub.handle(cmd)
	if hub.isAllowed("192.168.43.2") {
		t.Fatal("a new interface inherited the previous guest")
	}
	if ev := readBesideEvents(t, events, "error"); ev.Code != "port_unavailable" {
		t.Fatal("interface change must wait for a fresh address check")
	}
}

func TestBesideChecksLiveInterfaceBeforeUsingGuestPermission(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	cards, err := net.Interfaces()
	if err != nil {
		t.Fatal(err)
	}
	for _, card := range cards {
		if card.Flags&net.FlagLoopback == 0 {
			continue
		}
		hub, events := makeTestHub(t, true, func() int { return 0 })
		const guest = "192.168.43.2"
		hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t),
			Interface: card.Name, Index: card.Index, Allowed: []string{guest}})
		readBesideEvents(t, events, "started")
		if !hub.isAllowed(guest) {
			t.Fatal("existing interface lost its guest")
		}
		hub.mu.Lock()
		hub.index++ // Simulate the old listener surviving a change of index.
		hub.mu.Unlock()
		if hub.isAllowed(guest) {
			t.Fatal("guest accepted before Java noticed the interface change")
		}
		// The same interface number and IP can be reused before the next Java check.
		hub.mu.Lock()
		hub.index = card.Index
		hub.mu.Unlock()
		if hub.isAllowed(guest) {
			t.Fatal("reused address restored a permission after observed link loss")
		}
		if ev := readBesideEvents(t, events, "stopped"); ev.Code != "listener_lost" {
			t.Fatal("the phone must discard the previous guest list")
		}
		hub.handle(besideCommand{Action: "start", Host: "127.0.0.1", Port: freePort(t),
			Interface: card.Name, Index: card.Index})
		readBesideEvents(t, events, "started")
		if hub.isAllowed(guest) {
			t.Fatal("new link inherited old grants")
		}
		hub.allow(guest)
		if !hub.isAllowed(guest) {
			t.Fatal("a fresh grant on the new listener failed")
		}
		return
	}
	t.Fatal("missing loopback interface")
}

func TestBesideUdpChecksLiveInterface(t *testing.T) {
	swap(t, &besideAllowLoopback, true)
	cards, err := net.Interfaces()
	if err != nil {
		t.Fatal(err)
	}
	var lo net.Interface
	for _, card := range cards {
		if card.Flags&net.FlagLoopback != 0 {
			lo = card
			break
		}
	}
	if lo.Name == "" {
		t.Fatal("missing loopback interface")
	}

	// Start a real session with a UDP-capable server so carrierHasUDP() is true.
	list, _ := strangersServers(t, 1)
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true})
	s.until("open", func(event any) bool { return event == byte('+') })
	defer s.stop()

	hub := activeBeside.Load()
	if hub == nil {
		t.Fatal("missing beside hub")
	}
	defer hub.stop("stopped")

	hub.handle(besideCommand{
		Action:    "start",
		Host:      "127.0.0.1",
		Port:      freePort(t),
		Interface: lo.Name,
		Index:     lo.Index,
		Allowed:   []string{"127.0.0.1"},
	})
	started := s.until("started", func(event any) bool {
		ev, ok := event.(besideEvent)
		return ok && ev.Kind == "started"
	}).(besideEvent)

	assoc := &besideUDPAssoc{
		hub:     hub,
		peer:    "127.0.0.1",
		targets: map[string]time.Time{},
	}
	if !hub.allowUDPTarget(assoc, "example.com:443", time.Now()) {
		t.Fatal("allowUDPTarget refused target on valid interface")
	}

	// Simulate the interface being recreated with a new index at the same IP.
	hub.mu.Lock()
	hub.index++
	hub.mu.Unlock()

	if hub.allowUDPTarget(assoc, "other.example:443", time.Now()) {
		t.Fatal("allowUDPTarget allowed target after interface index changed")
	}

	proxyAddr := net.JoinHostPort(started.Host, strconv.Itoa(started.Port))
	conn, err := net.DialTimeout("tcp4", proxyAddr, 2*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	_ = conn.SetDeadline(time.Now().Add(2 * time.Second))
	_, _ = conn.Write([]byte{0x05, 0x01, 0x00})
	var greet [2]byte
	if _, err := io.ReadFull(conn, greet[:]); err == nil && greet[0] == 0x05 && greet[1] == 0x00 {
		_, _ = conn.Write([]byte{0x05, 0x03, 0x00, 0x01, 0, 0, 0, 0, 0, 0})
		var rep [10]byte
		if n, rerr := io.ReadFull(conn, rep[:]); rerr == nil && n == 10 && rep[1] == 0x00 {
			t.Fatal("SOCKS5 UDP ASSOCIATE succeeded after interface index changed")
		}
	}
	if count := hub.udpAssocCount(); count != 0 {
		t.Fatalf("expected 0 UDP associations after interface change, got %d", count)
	}
}
