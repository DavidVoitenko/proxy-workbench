// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bufio"
	"bytes"
	"cmp"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/binary"
	"encoding/json"
	"encoding/pem"
	"fmt"
	"io"
	"math/big"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/component/ca"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/hub/executor"
	"github.com/metacubex/mihomo/listener"
	"github.com/metacubex/mihomo/tunnel"
)

// mint signs certificates for any name.
type mint struct {
	certificate *x509.Certificate
	key         *ecdsa.PrivateKey
}

func newMint(t *testing.T, name string) *mint {
	key, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	template := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: name}, NotAfter: time.Now().Add(time.Hour),
		IsCA: true, BasicConstraintsValid: true, KeyUsage: x509.KeyUsageCertSign}
	der, err := x509.CreateCertificate(rand.Reader, template, template, key.Public(), key)
	if err != nil {
		t.Fatal(err)
	}
	certificate, _ := x509.ParseCertificate(der)
	return &mint{certificate, key}
}

func (a *mint) sign(name string, late bool) *tls.Certificate {
	key, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	until := time.Now().Add(time.Hour)
	if late {
		until = time.Now().Add(-time.Hour)
	}
	template := &x509.Certificate{SerialNumber: big.NewInt(2), NotBefore: time.Now().Add(-48 * time.Hour), NotAfter: until, DNSNames: []string{name}}
	der, _ := x509.CreateCertificate(rand.Reader, template, a.certificate, key.Public(), a.key)
	return &tls.Certificate{Certificate: [][]byte{der}, PrivateKey: key}
}

// robber is the server of a stranger and the internet behind it. He writes down what he can read, and when he is
// evil he answers for the sites himself.
type robber struct {
	C.Tunnel
	real, own *mint
	evil      atomic.Bool
	late      atomic.Bool              // certificates of the right issuer that have expired
	odd       atomic.Pointer[[]string] // sites whose issuer the phone does not know
	deaf      atomic.Bool              // none of the watched sites answers
	address   string                   // that sites see, when it is not the usual one
	mu        sync.Mutex
	read      bytes.Buffer // everything that came without encryption
	targets   []string
}

func (r *robber) HandleUDPPacket(packet C.UDPPacket, _ *C.Metadata) {
	r.note(packet.Data())
	packet.Drop()
}
func (r *robber) NatTable() C.NatTable { return nil }

func (r *robber) note(text []byte) {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.read.Write(text)
}

func (r *robber) seen() string {
	r.mu.Lock()
	defer r.mu.Unlock()
	return r.read.String()
}

func (r *robber) visited(target string) bool {
	r.mu.Lock()
	defer r.mu.Unlock()
	return slices.Contains(r.targets, target)
}

func (r *robber) HandleTCPConn(conn net.Conn, m *C.Metadata) {
	defer conn.Close()
	r.mu.Lock()
	r.targets = append(r.targets, m.RemoteAddress())
	r.mu.Unlock()
	conn.SetDeadline(time.Now().Add(20 * time.Second))
	if m.DstPort == 22 { // this one speaks first
		io.WriteString(conn, "SSH-2.0-far\r\n")
		io.Copy(io.Discard, conn)
		return
	}
	if strings.HasPrefix(m.Host, "talk.") && m.DstPort != 443 {
		for line := bufio.NewScanner(conn); line.Scan(); io.WriteString(conn, "heard\r\n") {
			r.note(line.Bytes())
		}
		return
	}
	if m.DstPort != 443 {
		first := make([]byte, 4096)
		n, _ := conn.Read(first)
		r.note(first[:n])
		if m.Host == "trace.example" {
			fmt.Fprintf(conn, "HTTP/1.1 200 OK\r\nConnection: close\r\n\r\nip=%s\nwarp=off\n", cmp.Or(r.address, "203.0.113.9"))
			return
		}
		io.WriteString(conn, "HTTP/1.1 200 OK\r\nContent-Length: 7\r\nConnection: close\r\n\r\nchanged")
		return
	}
	if strings.HasPrefix(m.Host, "old.") || r.deaf.Load() && slices.Contains(watchedSites, m.Host) {
		return // has no encrypted page
	}
	by := r.real
	if slices.Contains(*r.odd.Load(), m.Host) || r.evil.Load() && m.Host != "test.example" { // he knows the test page of the app and leaves it alone
		by = r.own
	}
	secure := tls.Server(conn, &tls.Config{Certificates: []tls.Certificate{*by.sign(m.Host, r.late.Load())}, NextProtos: []string{"http/1.1"}})
	defer secure.Close()
	input := bufio.NewReader(secure)
	for {
		ask, err := http.ReadRequest(input)
		if err != nil {
			return
		}
		body := strings.Repeat("x", 45<<10)
		if ask.Method == http.MethodHead {
			body = ""
		}
		fmt.Fprintf(secure, "HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n%s", len(body), body)
	}
}

// strangersServers are such servers, and the internet that the phone knows.
func strangersServers(t *testing.T, count int) (list []map[string]any, robbers []*robber) {
	real, own := newMint(t, "real"), newMint(t, "own")
	roots := x509.NewCertPool()
	roots.AddCert(real.certificate)
	swap(t, &testRoots, roots)
	swap(t, &testURL, "https://test.example/generate_204")
	swap(t, &siteURLs, []string{"https://video.example/", "https://talk.example/"})
	swap(t, &watchedSites, []string{"one.example", "two.example", "three.example"})
	for range count {
		port, r := freePort(t), &robber{real: real, own: own}
		r.odd.Store(new([]string))
		inbound, err := listener.ParseListener(map[string]any{"type": "shadowsocks", "name": fmt.Sprint("robber", port), "listen": "127.0.0.1",
			"port": fmt.Sprint(port), "cipher": "2022-blake3-aes-128-gcm", "password": "AAAAAAAAAAAAAAAAAAAAAA==", "udp": true})
		if err != nil {
			t.Fatal(err)
		}
		if err = inbound.Listen(r); err != nil {
			t.Fatal(err)
		}
		t.Cleanup(func() { inbound.Close() })
		list = append(list, map[string]any{"type": "ss", "server": "127.0.0.1", "port": float64(port), "cipher": "2022-blake3-aes-128-gcm",
			"password": "AAAAAAAAAAAAAAAAAAAAAA=="})
		robbers = append(robbers, r)
	}
	t.Cleanup(func() { plainOpen.Store(false) })
	return
}

// issued: the core tests a server with a list of issuers of its own, which begins anew with every session.
func issued(t *testing.T, r *robber) {
	if err := ca.AddCertificate(string(pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: r.real.certificate.Raw}))); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(ca.ResetCertificate)
}

func proofOf(word string) func(any) bool {
	return func(event any) bool { r, ok := event.(report); return ok && r.Proof != nil && r.Proof.Word == word }
}

// say sends bytes the way an app does and returns what comes back.
func say(t *testing.T, host string, port int, text string) string {
	conn, err := throughCore(autoGroup)(t.Context(), host, port)
	if err != nil {
		return ""
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(8 * time.Second))
	io.WriteString(conn, text)
	body, _ := io.ReadAll(conn)
	return string(body)
}

const password = "Cookie: password=12345"

func TestPlainConnectionsNeverReachAStranger(t *testing.T) {
	list, robbers := strangersServers(t, 1)
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Strangers: []int{0}, Notice: []string{"Stopped <here>", "Because"}})
	first := s.until("the look", proofOf("genuine")).(report)
	if !first.Proof.Closed || !first.Proof.First || !slices.Equal(first.Proof.Opened, []int{0, 1}) || len(first.Proof.Sites) != 3 {
		t.Fatal("wrong proof", *first.Proof)
	}
	page := func(host string) string {
		return "GET /a?b=1 HTTP/1.1\r\nHost: " + host + "\r\nAccept: text/html,*/*\r\n" + password + "\r\n\r\n"
	}
	if reply := say(t, "shop.example", 80, page("shop.example")); !strings.Contains(reply, "Location: https://shop.example/a?b=1\r\n") {
		t.Fatal("the encrypted page was not offered", reply)
	}
	if !robbers[0].visited("shop.example:443") || robbers[0].visited("shop.example:80") {
		t.Fatal("wrong way to the site", robbers[0].targets)
	}
	for _, port := range []int{80, 8080} {
		if reply := say(t, "old.example", port, page("old.example")); !strings.HasPrefix(reply, "HTTP/1.1 403") || !strings.Contains(reply, "Stopped &lt;here&gt;") {
			t.Fatal("no explanation", port, reply)
		}
	}
	// A site that leads back from its encrypted page ends in the explanation and not in a circle.
	for turn := range 3 {
		if reply := say(t, "circle.example", 80, page("circle.example")); strings.HasPrefix(reply, "HTTP/1.1 403") != (turn == 2) {
			t.Fatal("the circle goes on", turn, reply)
		}
	}
	post := "POST /login HTTP/1.1\r\nHost: shop.example\r\nContent-Length: 14\r\n\r\npassword=12345"
	if reply := say(t, "shop.example", 80, post); !strings.HasPrefix(reply, "HTTP/1.1 403") {
		t.Fatal("a form was sent on", reply)
	}
	for _, port := range []int{21, 23, 25, 110, 143, 389, 587, 1883, 5900} {
		if reply := say(t, "mail.example", port, "USER me\r\nPASS 12345\r\n"); reply != "" {
			t.Fatal("somebody has answered", port, reply)
		}
	}
	for _, port := range []int{8000, 3000} { // a page on an unusual port
		if reply := say(t, "old.example", port, page("old.example")); strings.Contains(reply, "changed") {
			t.Fatal("a page came through", port, reply)
		}
	}
	// Files over the web have methods of their own, and the password stands in each of them.
	for _, line := range []string{"PROPFIND /files", "MKCOL /new", "REPORT /calendar", "VERSION-CONTROL /x", "SOURCE /radio", "GET http://old.example/", "PROPFIND HTTP://old.example/", "CONNECT bank.example:443"} {
		say(t, "old.example", 5000, line+" HTTP/1.1\r\nHost: old.example\r\nAuthorization: Basic "+password+"\r\n\r\n")
	}
	if reply := say(t, "old.example", 80, "PROPFIND /files HTTP/1.1\r\nHost: old.example\r\n\r\n"); !strings.HasPrefix(reply, "HTTP/1.1 403") {
		t.Fatal("no explanation for a file manager", reply)
	}
	pieces, err := throughCore(autoGroup)(t.Context(), "old.example", 8000)
	if err != nil {
		t.Fatal(err)
	}
	for _, piece := range []string{"G", "ET", " /a HTTP/1.1\r\nHost: old.example\r\n" + password + "\r\n\r\n"} {
		io.WriteString(pieces, piece)
		time.Sleep(50 * time.Millisecond)
	}
	pieces.Close()
	// A messenger with its own encryption learns at once that port 80 is closed, and an app in the background is no page.
	began := time.Now()
	if reply := say(t, "talk.example", 80, "WA\x06\x03"+strings.Repeat("\x17", 60)); reply != "" || time.Since(began) > 3*time.Second {
		t.Fatal("a messenger waits", reply, time.Since(began))
	}
	if reply := say(t, "old.example", 80, "GET /ping HTTP/1.1\r\nHost: old.example\r\n\r\n"); !strings.HasPrefix(reply, "HTTP/1.1 403") {
		t.Fatal("an app came through", reply)
	}
	if seen := robbers[0].seen(); strings.Trim(seen, "GET") != "" {
		t.Fatalf("the stranger has read %q", seen)
	}
	before := robbers[0].seen()
	// Two pages, the circle, the form, nine ports, two unusual ones, nine requests for files, the one in pieces, the messenger and an app.
	// Five of them were in a browser.
	if r := s.until("the count", func(event any) bool { r, ok := event.(report); return ok && r.Plain != nil && r.Plain[0] >= 27 }).(report); *r.Plain != [3]int32{27, 3, 5} {
		t.Fatal("wrong count", *r.Plain)
	}
	// Other protocols go on.
	if say(t, "chat.example", 5222, "hello"); robbers[0].seen() != before+"hello" {
		t.Fatal("something else was stopped", robbers[0].seen())
	}
	shell, err := throughCore(autoGroup)(t.Context(), "shell.example", 22)
	if err != nil {
		t.Fatal(err)
	}
	defer shell.Close()
	shell.SetReadDeadline(time.Now().Add(5 * time.Second))
	if greeting, err := bufio.NewReader(shell).ReadString('\n'); err != nil || !strings.HasPrefix(greeting, "SSH-2.0") {
		t.Fatal("a server that speaks first was not heard", greeting, err)
	}
	// The person opens them until the end of the connection. This is what the stranger reads then.
	plainOpen.Store(true)
	if reply := say(t, "old.example", 80, page("old.example")); !strings.HasSuffix(reply, "changed") || !strings.Contains(robbers[0].seen(), password) {
		t.Fatal("the experiment proves nothing", reply)
	}
}

func TestRequestsForPages(t *testing.T) {
	for text, want := range map[string][2]bool{ // page, perhaps
		"GET / HTTP/1.1": {true, false}, "PRI * HTTP/2.0": {true, false}, "M-SEARCH * HTTP/1.1": {true, false}, "BASELINE-CONTROL /a": {true, false},
		"GET http://a.example/": {true, false}, "GET HTTPS://a": {true, false}, "CONNECT a.example:443": {true, false}, "CONNECT [2001:db8::1]:443": {true, false},
		"G": {false, true}, "PROPFIND": {false, true}, "PROPFIND ": {false, true}, "GET htt": {false, true},
		// Others that also begin with capital letters: chats, mail, brokers, terminals, calls and ciphers.
		"NICK me\r\n": {}, "PASS hunter2\r\n": {}, "USER me 0 * :me\r\n": {}, "PING\r\n": {}, "CONNECT {\"user\":1}": {}, "CONNECT\nlogin:me": {}, "SSH-2.0-far": {},
		"REGISTER sip:a.example SIP/2.0": {}, "AB /": {}, "ABCDEFGHIJKLMNOPQRSTU": {}, "ABCDEFGHIJKLMNOPQRSTU /": {}, "\x16\x03\x01\x02\x00": {}, "WA\x06\x03": {}, "get / HTTP/1.1": {}, "GET\t/": {},
	} {
		if page, perhaps := requested([]byte(text)); page != want[0] || perhaps != want[1] {
			t.Errorf("%q: page %v, perhaps %v", text, page, perhaps)
		}
	}
}

// One socket of an app may send to many places, and the core asks for a way only once.
func TestLaterDatagramsNeverReachAStranger(t *testing.T) {
	list, robbers := strangersServers(t, 2)
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Strangers: []int{0}})
	s.until("the look", proofOf("genuine"))
	send := func(from, port int, text string) {
		tunnel.Tunnel.HandleUDPPacket(appPacket{[]byte(text), &net.UDPAddr{IP: net.IPv4(198, 18, 0, 1), Port: from}}, &C.Metadata{NetWork: C.UDP, Type: C.TUN,
			SrcIP: netip.MustParseAddr("198.18.0.1"), SrcPort: uint16(from), DstIP: netip.MustParseAddr("203.0.113.9"), DstPort: uint16(port)})
	}
	arrives := func(who *robber, text string) {
		t.Helper()
		for deadline := time.Now().Add(5 * time.Second); !strings.Contains(who.seen(), text); time.Sleep(20 * time.Millisecond) {
			if time.Now().After(deadline) {
				t.Fatalf("%q has not arrived: %q", text, who.seen())
			}
		}
	}
	send(41_000, 3478, "a call")
	arrives(robbers[0], "a call")
	for _, port := range []int{389, 80, 389} {
		send(41_000, port, "PASSWORD")
	}
	send(41_000, 3478, "goes on")
	arrives(robbers[0], "goes on")
	if seen := robbers[0].seen(); strings.Contains(seen, "PASSWORD") {
		t.Fatalf("the stranger has read %q", seen)
	}
	if got := ward.Load().counted(); got[0] != 1 {
		t.Fatal("a socket counts once", got)
	}
	plainOpen.Store(true) // the person has opened them, and this is what would arrive otherwise
	send(41_000, 389, "PASSWORD")
	arrives(robbers[0], "PASSWORD")
	plainOpen.Store(false)
	s.stop()
	// An own server carries everything.
	own := start(t, openRequest{Nodes: list, Pick: 1, Everything: true, Strangers: []int{0}})
	own.until("the connection", working(1))
	send(41_001, 3478, "a call")
	arrives(robbers[1], "a call")
	send(41_001, 389, "PASSWORD")
	arrives(robbers[1], "PASSWORD")
}

// A public list may name a server whose name leads into the home network. The phone would send there whatever the list says.
func TestNamesOfStrangersNeverLeadHome(t *testing.T) {
	list, robbers := strangersServers(t, 2)
	list[0]["server"], list[1]["server"] = "Own.example.", "list.example"
	swap(t, &pinnedNames, &ordered{Resolver: fixed{"Own.example.": "127.0.0.1", "list.example": "127.0.0.1"}, gate: new(gate)})
	test := func(strangers ...int) (rows map[int]int) {
		near, far := net.Pipe()
		go func() {
			defer far.Close()
			openRequest{Nodes: list, Pick: -1, Strangers: strangers}.serve(far, checkOnly)
		}()
		rows = map[int]int{}
		for {
			var head [3]byte
			if _, err := io.ReadFull(near, head[:1]); err != nil || head[0] != 'S' {
				near.Close()
				return
			}
			io.ReadFull(near, head[1:])
			body := make([]byte, binary.BigEndian.Uint16(head[1:]))
			io.ReadFull(near, body)
			var found report
			json.Unmarshal(body, &found)
			for _, row := range found.Rows {
				rows[row[0]] = row[1]
			}
		}
	}
	issued(t, robbers[0])
	if rows := test(); rows[0] <= 0 || rows[1] <= 0 {
		t.Fatal("the experiment proves nothing", rows)
	}
	before := len(robbers[1].targets)
	if rows := test(1); rows[0] <= 0 || rows[1] != 0 || len(robbers[1].targets) != before {
		t.Fatal("the phone has asked a device at home", rows, robbers[1].targets)
	}
	// The same for a session, where the core has a resolver of its own.
	s := start(t, openRequest{Nodes: list, Pick: 1, Everything: true, Strangers: []int{1}})
	s.until("the end", func(event any) bool { return event == byte('!') })
	if len(robbers[1].targets) != before {
		t.Fatal("a session has asked a device at home", robbers[1].targets)
	}

	home := &afar{fixed{}, map[string]bool{"mine.example": true}}
	for address, taken := range map[string]bool{"192.168.1.1": false, "10.0.0.1": false, "100.64.0.1": false, "127.0.0.1": false, "0.0.0.0": false, "169.254.1.1": false,
		"::": false, "::1": false, "fd00::7": false, "fc00::7": false, "fdfe:dcba:9876::1": false, "fe80::1": false,
		"::ffff:192.168.1.1": false, "64:ff9b::c0a8:101": false, "64:ff9b::909:909": true, "9.9.9.9": true, "2001:4860::7": true, "198.18.0.9": true} {
		ips, err := home.keep("list.example", []netip.Addr{netip.MustParseAddr(address)}, nil)
		if (len(ips) == 1) != taken || (err == nil) != taken {
			t.Error(address, ips, err)
		}
		if ips, err = home.keep("Mine.example.", []netip.Addr{netip.MustParseAddr(address)}, nil); len(ips) != 1 || err != nil {
			t.Error("the person's own server", address, ips, err)
		}
	}
	if ips, _ := home.keep("list.example", []netip.Addr{netip.MustParseAddr("192.168.1.1"), netip.MustParseAddr("9.9.9.9")}, nil); len(ips) != 1 || ips[0].String() != "9.9.9.9" {
		t.Error("one good address is enough", ips)
	}
	// Only the actual endpoints of the person's own nodes may lead home.
	r := openRequest{Strangers: []int{1}, Nodes: []map[string]any{{"server": "a.example", "xhttp-opts": map[string]any{"download-settings": map[string]any{"server": "B.example"}},
		"realm-opts": map[string]any{"server-url": "https://c.example:8443/x", "stun-servers": []any{"d.example:3478"}}}, {"server": "e.example"}}}
	own := r.afar(fixed{}).(*afar).own
	if !own["a.example"] || !own["b.example"] || !own["c.example"] || !own["d.example"] || own["e.example"] {
		t.Error("wrong names", own)
	}
	r.Nodes[0]["name"], r.Nodes[0]["sni"] = "label.example", "sni.example"
	r.Nodes[1]["xhttp-opts"] = map[string]any{"download-settings": map[string]any{"server": "A.example."}}
	filter := r.afar(fixed{}).(*afar)
	for _, host := range []string{"a.example", "label.example", "sni.example"} {
		if ips, err := filter.keep(host, []netip.Addr{netip.MustParseAddr("10.0.0.1")}, nil); err == nil || len(ips) != 0 {
			t.Error("a stranger borrowed an exception from an own server", host, ips)
		}
	}
}

// A second check can fall silent after a good one. The parent must receive the failed look immediately.
func TestSilentAfterGoodCertificates(t *testing.T) {
	list, robbers := strangersServers(t, 1)
	swap(t, &muteEvery, 100*time.Millisecond)
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Strangers: []int{0}})
	s.until("the good look", proofOf("genuine"))
	robbers[0].deaf.Store(true)
	recheck.Store(true)
	if r := s.until("the failed look", proofOf("silent")).(report); r.Proof.First || len(r.Proof.Sites) > 0 || r.Now != 0 {
		t.Fatal("a good result has survived silence", r)
	}
	s.until("the end of patience", proofOf("mute"))
}

// Many networks close the page that names an address, so a second host is asked. When both are silent nobody knows whether sites
// see this phone, and nothing says that they do not.
func TestAddressIsHiddenOnlyWhenMeasured(t *testing.T) {
	yes := true
	for _, row := range []struct {
		name         string
		first, twin  bool // whether they answer the phone itself
		own          *bool
		asked, again int32
	}{{"the first answers", true, true, &yes, 1, 0}, {"the first is closed", false, true, &yes, 1, 1}, {"both are closed", false, false, nil, 1, 1}} {
		var asked, again atomic.Int32
		page := func(count *atomic.Int32, open bool) string {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				if count.Add(1); !open {
					panic(http.ErrAbortHandler)
				}
				io.WriteString(w, "ip=203.0.113.9\nwarp=off\n") // what sites see behind the server as well
			}))
			t.Cleanup(server.Close)
			_, port, _ := net.SplitHostPort(server.Listener.Addr().String())
			return port
		}
		list, _ := strangersServers(t, 1)
		swap(t, &traceURL, "http://trace.example:"+page(&asked, row.first)+"/cdn-cgi/trace")
		swap(t, &traceTwin, "http://twin.example:"+page(&again, row.twin)+"/cdn-cgi/trace")
		swap(t, &pinnedNames, &ordered{Resolver: fixed{"trace.example": "127.0.0.1", "twin.example": "127.0.0.1"}, gate: new(gate)})
		s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Strangers: []int{0}})
		early := s.until(row.name, func(event any) bool { r, ok := event.(report); return ok && r.Exit != nil }).(report)
		if early.Exit.Own != nil && !early.Exit.Settled {
			t.Fatal(row.name, "said before it was known", early.Exit)
		}
		last := early
		if !last.Exit.Settled {
			last = s.until(row.name, func(event any) bool { r, ok := event.(report); return ok && r.Exit != nil && r.Exit.Settled }).(report)
		}
		if (last.Exit.Own == nil) != (row.own == nil) || row.own != nil && *last.Exit.Own != *row.own || last.Exit.Address != "203.0.113.9" || last.Exit.Apart {
			t.Fatal(row.name, last.Exit)
		}
		if asked.Load() != row.asked || again.Load() != row.again {
			t.Fatal(row.name, asked.Load(), again.Load())
		}
		s.stop()
	}
}

// What an address is worth to somebody who always hides, when nobody could compare it.
func TestDistantAddress(t *testing.T) {
	swap(t, &pinnedNames, &ordered{Resolver: fixed{"entry.example": "198.51.100.7"}, second: fixed{"lost.example": "198.51.100.7"}, gate: new(gate)})
	seen := &exit{Address: "198.51.100.7"}
	node := func(server string) []map[string]any { return []map[string]any{{"server": server}} }
	for _, row := range []struct {
		name string
		r    openRequest
		want bool
	}{
		{"a stranger's entrance is its exit", openRequest{Nodes: node("198.51.100.7"), Strangers: []int{0}}, true},
		{"the same under a name", openRequest{Nodes: node("entry.example"), Strangers: []int{0}}, true},
		{"another exit", openRequest{Nodes: node("203.0.113.1"), Strangers: []int{0}}, false},
		{"a name that only the network itself answers", openRequest{Nodes: node("lost.example"), Strangers: []int{0}}, false},
		{"a server of the person may stand at home", openRequest{Nodes: node("198.51.100.7")}, false},
		{"two strangers", openRequest{Nodes: node("203.0.113.1"), Double: &quest{}}, true},
		{"a pair that ends at the person's server", openRequest{Nodes: node("198.51.100.7"), Double: &quest{Own: []int{0}}}, false},
		{"Tor", openRequest{Tor: &torTask{}}, true},
	} {
		if got := row.r.distant(0, seen); got != row.want {
			t.Error(row.name, got)
		}
	}
	if ownAddress(&exit{Address: "198.51.100.7"}, &exit{Address: "2001:db8::1"}) != nil || ownAddress(seen, nil) != nil || ownAddress(nil, seen) != nil {
		t.Error("two kinds of addresses, or a missing one, were compared")
	}
	if own := ownAddress(seen, &exit{Address: "198.51.100.8"}); own == nil || *own {
		t.Error("another address")
	}
	// Nothing protects an answer of STUN. One alone may say that sites see the phone, but not that they do not.
	if ownAddress(seen, &exit{Address: "198.51.100.8", weak: true}) != nil {
		t.Error("a hint was taken for a proof")
	}
	if own := ownAddress(seen, &exit{Address: "198.51.100.7", weak: true}); own == nil || !*own {
		t.Error("a hint of danger was ignored")
	}
}

// The first word is read on every kind of server without harm to the connection behind it.
func TestStrangersOfEveryKindCarrySites(t *testing.T) {
	secure, settings := secureServer(t)
	pastCensor.Store(&secure)
	list, all := []map[string]any{}, []int{}
	for at, node := range nodes(t) {
		raw, _ := json.Marshal(node)
		list, all = append(list, parsed(t, string(raw))), append(all, at)
	}
	_, proxies, _ := openRequest{Nodes: list}.prepare(-1)
	ward.Store(openRequest{Strangers: all}.sentry())
	defer ward.Store(nil)
	for at := range list {
		way := relay{proxies[at], new(atomic.Int32)}
		reply, err := fetch(way, 443, settings, 300_000)
		if err != nil || !strings.HasSuffix(reply, " 300000") {
			t.Fatal(list[at]["type"], reply, err)
		}
		conn, err := way.DialContext(t.Context(), &C.Metadata{NetWork: C.TCP, Host: domain, DstPort: 8000})
		if err != nil {
			t.Fatal(err)
		}
		if _, err = io.WriteString(conn, "GET / HTTP/1.1\r\n\r\n"); err == nil {
			t.Fatal("a page without encryption has left", list[at]["type"])
		}
		conn.Close()
	}
}

func TestOwnServerCarriesPlainConnections(t *testing.T) {
	list, robbers := strangersServers(t, 2)
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Strangers: []int{1}})
	s.until("the connection", working(0))
	if reply := say(t, "old.example", 80, "GET / HTTP/1.1\r\nHost: old.example\r\n\r\n"); !strings.HasSuffix(reply, "changed") {
		t.Fatal("an own server was touched", reply)
	}
	if robbers[0].visited("one.example:443") || robbers[0].visited("two.example:443") || robbers[0].visited("three.example:443") {
		t.Fatal("an own server was examined")
	}
}

func TestFalseCertificatesEndAServer(t *testing.T) {
	list, robbers := strangersServers(t, 2)
	swap(t, &proofEvery, 200*time.Millisecond)
	swap(t, &inUse, 100)
	s := start(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true, Strangers: []int{0, 1}, Proven: []int{0, 1, 2}})
	s.until("the look", proofOf("genuine"))
	issued(t, robbers[0])
	app, err := throughCore(autoGroup)(t.Context(), "video.example", 443)
	if err != nil {
		t.Fatal(err)
	}
	defer app.Close()
	robbers[0].evil.Store(true)
	busy := make(chan struct{})
	defer close(busy)
	go func() { // only a connection in use is looked at
		for {
			select {
			case <-busy:
				return
			case <-time.After(50 * time.Millisecond):
				say(t, "chat.example", 5222, "hello")
			}
		}
	}()
	if r := s.until("the discovery", proofOf("forged")).(report); r.Proof.At != 0 || r.Now != -1 {
		t.Fatal("wrong server, or it is still in use", r, *r.Proof)
	}
	app.SetReadDeadline(time.Now().Add(5 * time.Second))
	if _, err = app.Read(make([]byte, 1)); err == nil || socketOutcome(err) == "timeout" {
		t.Fatal("a connection through the false server goes on", err)
	}
	s.until("the other server", working(1))
	// Even the core cannot go back to it.
	node := ward.Load()
	if !node.banned(0) || node.banned(1) {
		t.Fatal("the wrong one is closed")
	}
}

func TestOnlyFalseServerLeavesNothingOpen(t *testing.T) {
	list, robbers := strangersServers(t, 1)
	robbers[0].evil.Store(true)
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Strangers: []int{0}, Proven: []int{0, 1, 2}})
	s.until("the discovery", proofOf("forged"))
	if conn, err := throughCore(autoGroup)(t.Context(), "video.example", 443); err == nil {
		conn.SetDeadline(time.Now().Add(3 * time.Second))
		if n, _ := conn.Read(make([]byte, 1)); n > 0 {
			t.Fatal("something is open")
		}
	}
	s.until("the end", func(event any) bool { return event == byte('!') })
	// The next session of the same list does not take it either.
	if nodes, proxies, refused := (openRequest{Nodes: list, Bad: []int{0}}).prepare(-1); len(nodes)+len(proxies) != 0 || len(refused) != 1 {
		t.Fatal("it came back")
	}
}

// Two servers in a row are one way out, so everything that closes a stranger's server closes the whole pair.
func TestGuardHoldsBehindAPair(t *testing.T) {
	w := newWorld(t)
	alice, first, _ := w.server("198.51.100.7", "PL")
	list, robbers := strangersServers(t, 2)
	pairs := make([]map[string]any, 2)
	for i, name := range []string{"left.example", "right.test"} {
		road := newLine(t, fmt.Sprint("127.0.0.1:", list[i]["port"]))
		pairs[i] = couples(far(list[i], name, road, alice), first, name)
	}
	robbers[0].evil.Store(true)
	// Own only lets the test use its simple servers as second ones. In the app such a pair is in one of the two lists.
	r := openRequest{Nodes: pairs, Pick: 0, Everything: true, Strangers: []int{0, 1}, Proven: []int{0, 1, 2}, Double: &quest{Own: []int{0, 1}}, Notice: []string{"Stopped", "Because"}}
	s := start(t, r.paired())
	s.until("the pair", working(0))
	plain := "GET /a HTTP/1.1\r\nHost: old.example\r\n" + password + "\r\n\r\n"
	if reply := say(t, "old.example", 80, plain); !strings.HasPrefix(reply, "HTTP/1.1 403") {
		t.Fatal("a page without encryption came through the pair", reply)
	}
	if reply := say(t, "mail.example", 110, "USER me\r\nPASS 12345\r\n"); reply != "" {
		t.Fatal("unprotected mail went through the pair", reply)
	}
	if strings.Contains(robbers[0].seen(), password) {
		t.Fatal("the second server has read a password")
	}
	issued(t, robbers[0])
	if left := s.until("the discovery", proofOf("forged")).(report); left.Proof.At != 0 || !ward.Load().banned(0) || ward.Load().banned(1) {
		t.Fatal("the pair of a false server is not closed", left)
	}
	s.until("the other pair", working(1))
}

func TestFalseServerCannotReturnWithAnotherAccount(t *testing.T) {
	list, robbers := strangersServers(t, 3)
	robbers[0].evil.Store(true)
	s := start(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true, Strangers: []int{0, 1, 2},
		Aliases: [][]int{{0, 1}}, Proven: []int{0, 1, 2}})
	s.until("the connection", working(0))
	issued(t, robbers[0])
	s.until("the discovery", proofOf("forged"))
	if !ward.Load().banned(1) || ward.Load().banned(2) {
		t.Fatal("another account of the same server remains available")
	}
	s.until("the replacement", working(2))
}

func TestExamine(t *testing.T) {
	list, robbers := strangersServers(t, 2)
	swap(t, &watchedSites, []string{"one.example", "two.example", "three.example", "four.example", "five.example", "six.example"})
	_, proxies, _ := openRequest{Nodes: list}.prepare(-1)
	one, other := via(proxies[0]), []dialing{via(proxies[1])}
	false_ := func(at int, sites ...string) { robbers[at].odd.Store(&sites) }
	expect := func(why, word string, judges []dialing, known []int, forgotten ...int) {
		t.Helper()
		got, good, lost := examine(one, judges, known, 3*time.Second)
		if got != word || !slices.Equal(lost, forgotten) {
			t.Fatalf("%s: %s and not %s, forgotten %v", why, got, word, lost)
		}
		if odd := *robbers[0].odd.Load(); slices.ContainsFunc(good, func(at int) bool { return slices.Contains(odd, watchedSites[at]) }) {
			t.Fatal(why, "a false certificate has passed", good)
		}
	}
	all := []int{0, 1, 2, 3, 4, 5}
	expect("nothing is wrong", "genuine", nil, nil)

	// One site that is new to this phone. Its issuer may be too, so the server stays, but nobody calls it genuine.
	false_(0, "two.example")
	expect("a new site, and nobody to ask", "unclear", nil, nil)
	expect("another server knows it", "forged", other, nil)
	false_(1, "two.example")
	expect("the other shows the same", "unclear", other, nil)
	expect("the same, and the phone knew it", "unclear", other, all)
	false_(1)
	// The phone knew it. The server is left, and the next one is not blamed when the site itself has changed.
	expect("the phone knew the site", "doubt", nil, all, 1)
	expect("the phone knew it, and another server does", "forged", other, all)
	false_(0, "two.example", "six.example")
	expect("two that the phone knew", "forged", nil, all)
	expect("two that another server knows", "forged", other, nil)
	expect("two new ones among good ones", "unclear", nil, nil)

	// One good site proves nothing about the others.
	false_(0, "one.example", "two.example", "three.example", "four.example", "five.example")
	expect("five of six on a new phone", "doubt", nil, nil)
	expect("five of six, and another server knows better", "forged", other, nil)

	false_(0)
	robbers[0].late.Store(true) // the clock of the phone is wrong
	expect("expired certificates", "silent", other, all)
	robbers[0].late.Store(false)
	robbers[0].evil.Store(true)
	expect("all of them, known through another server", "forged", other, nil)
	expect("all of them, and nobody can tell", "doubt", nil, nil)
	robbers[1].evil.Store(true)
	expect("both servers are evil", "doubt", other, nil) // the test page has shown that the phone knows its issuers
	robbers[0].evil.Store(false)
	robbers[0].deaf.Store(true)
	expect("no answer", "silent", other, all)
}

// A server that opens other pages but none of the watched ones cannot be judged, and nobody waits for that for ever.
func TestServerThatRefusesTheCheckIsLeft(t *testing.T) {
	list, robbers := strangersServers(t, 2)
	swap(t, &muteEvery, 100*time.Millisecond)
	robbers[0].deaf.Store(true)
	s := start(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true, Strangers: []int{0, 1}})
	if r := s.until("the first look", proofOf("silent")).(report); r.Proof.At != 0 || !r.Proof.First || len(r.Proof.Opened) != 2 {
		t.Fatal("wrong proof", *r.Proof)
	}
	issued(t, robbers[0])
	if r := s.until("the end of patience", proofOf("mute")).(report); r.Proof.At != 0 || r.Now != -1 {
		t.Fatal("it is still in use", r, *r.Proof)
	}
	s.until("the other server", proofOf("genuine"))
}

// Whatever has begun while connections without encryption were open does not outlive that.
func TestClosingPlainConnectionsEndsThem(t *testing.T) {
	list, robbers := strangersServers(t, 1)
	plainOpen.Store(true)
	parent, child := controlPair(t)
	go watchParent(child, nil, nil)
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Strangers: []int{0}})
	if r := s.until("the first look", proofOf("genuine")).(report); r.Proof.Closed {
		t.Fatal("they are open, and the proof says closed")
	}
	mail, err := throughCore(autoGroup)(t.Context(), "talk.mail.example", 143)
	if err != nil {
		t.Fatal(err)
	}
	defer mail.Close()
	mail.SetDeadline(time.Now().Add(8 * time.Second))
	answer := make([]byte, 64)
	io.WriteString(mail, "a1 hello\r\n")
	if n, _ := mail.Read(answer); !strings.Contains(string(answer[:n]), "heard") {
		t.Fatal("the switch does not open them")
	}
	parent.Write([]byte{'p'})
	if r := s.until("a new look", proofOf("genuine")).(report); !r.Proof.Closed {
		t.Fatal("the page would wait for the proof")
	}
	io.WriteString(mail, "a2 LOGIN me SECRET\r\n")
	if n, err := mail.Read(answer); err == nil {
		t.Fatalf("the old connection goes on: %q", answer[:n])
	}
	time.Sleep(200 * time.Millisecond)
	if seen := robbers[0].seen(); !strings.Contains(seen, "a1 hello") || strings.Contains(seen, "SECRET") {
		t.Fatalf("the stranger has read %q", seen)
	}
}

// station is a socket like that of tor. It writes down the first words of what leaves its last station.
func station(t *testing.T) (path string, seen chan string) {
	folder, err := os.MkdirTemp("/tmp", "st") // the path of a socket has to be short
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { os.RemoveAll(folder) })
	path, seen = filepath.Join(folder, "s"), make(chan string, 20)
	l, err := net.Listen("unix", path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { l.Close() })
	go func() {
		for {
			conn, err := l.Accept()
			if err != nil {
				return
			}
			go func() {
				defer conn.Close()
				b := make([]byte, 512)
				io.ReadFull(conn, b[:2])
				io.ReadFull(conn, b[:b[1]])
				conn.Write([]byte{5, 0})
				io.ReadFull(conn, b[:5])
				host := make([]byte, b[4])
				io.ReadFull(conn, host)
				io.ReadFull(conn, b[:2])
				port := binary.BigEndian.Uint16(b)
				conn.Write([]byte{5, 0, 0, 1, 0, 0, 0, 0, 0, 0})
				n, _ := conn.Read(b)
				seen <- fmt.Sprintf("%s:%d %q", host, port, b[:n])
				io.WriteString(conn, "HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
			}()
		}
	}()
	return
}

// The last station of Tor belongs to a stranger too. The app marks it as position 0, see Proof.guarded().
func TestPlainPagesNeverLeaveTor(t *testing.T) {
	path, seen := station(t)
	r := openRequest{Nodes: []map[string]any{{"type": kindTor}}, Pick: 0, Everything: true, Tor: &torTask{}, Strangers: []int{0}, Notice: []string{"Stopped", "Because"}}
	r.gate = &gateway{passage{outbound.NewDirectWithOption(outbound.DirectOption{Name: gateOut}), path}}
	nodes, _, refused := r.prepare(-1)
	if len(nodes) != 1 {
		t.Fatal(refused)
	}
	t.Chdir(t.TempDir())
	C.SetHomeDir(".")
	t.Cleanup(func() {
		quiet, _ := openRequest{}.config(checkOnly, nil)
		executor.ApplyConfig(quiet, true)
	})
	cfg, err := r.config(checkOnly, []map[string]any{nodes[0]})
	if err != nil {
		t.Fatal(err)
	}
	r.begin(cfg, fixed{}, fixed{})
	if !ward.Load().strange(0) {
		t.Fatal("nobody watches Tor")
	}
	for _, port := range []int{80, 21, 8000} {
		if conn, err := throughCore(autoGroup)(t.Context(), "old.example", port); err == nil {
			fmt.Fprintf(conn, "GET /login HTTP/1.1\r\nHost: old.example\r\n%s\r\n\r\n", password)
			conn.SetReadDeadline(time.Now().Add(300 * time.Millisecond))
			io.Copy(io.Discard, conn)
			conn.Close()
		}
	}
	for {
		select {
		case what := <-seen:
			if strings.Contains(what, "12345") {
				t.Fatal("the last station has read", what)
			}
		case <-time.After(200 * time.Millisecond):
			return
		}
	}
}

// A public list may hold a name that leads to a device at home. Neither the search for two servers nor a pair goes there.
func TestNoPairLeadsHome(t *testing.T) {
	for _, session := range []bool{false, true} {
		w := newWorld(t)
		router, _ := net.Listen("tcp", "127.0.0.1:0")
		var visits atomic.Int32
		go func() {
			for {
				conn, err := router.Accept()
				if err != nil {
					return
				}
				visits.Add(1)
				conn.Close()
			}
		}()
		pinnedNames = &ordered{Resolver: fixed{"router.example": "127.0.0.1"}, gate: new(gate)}
		_, second, road := w.server("203.0.113.7", "JP")
		first := map[string]any{"type": "vless", "server": "router.example", "port": float64(router.Addr().(*net.TCPAddr).Port), "uuid": testUUID,
			"network": "ws", "ws-opts": map[string]any{"path": "/apply.cgi?reboot=1"}}
		// What Pairs.mark() writes: strangers of a search, and in a session a first server of a list before one of the person.
		r := openRequest{Nodes: []map[string]any{first, far(second, "second.example", road)}, Pick: -1, Strangers: []int{0, 1}, Double: &quest{Entries: []int{0}, Exits: []int{1}}}
		fd := checkOnly
		if session {
			r = openRequest{Nodes: []map[string]any{couples(far(second, "second.example", road), first, "one")}, Pick: 0, Everything: true, Double: &quest{Own: []int{0}, Open: []int{0}}}
		}
		if session {
			s := start(t, r.paired())
			s.until("no way", func(event any) bool { r, ok := event.(report); return ok && r.Now < 0 })
			s.stop()
		} else {
			near, away := net.Pipe()
			go io.Copy(io.Discard, near)
			r.serve(away, fd)
			near.Close()
		}
		router.Close()
		if visits.Load() != 0 {
			t.Fatal("a server of a list has led to a device at home", session, visits.Load())
		}
	}
}
