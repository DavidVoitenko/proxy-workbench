// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bufio"
	"bytes"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/json"
	"encoding/pem"
	"fmt"
	"io"
	"math/big"
	"net"
	"net/http"
	"slices"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/metacubex/mihomo/component/ca"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/listener"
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
	late      atomic.Bool // certificates of the right issuer that have expired
	odd       string      // a site whose issuer the phone does not know
	mu        sync.Mutex
	read      bytes.Buffer // everything that came without encryption
	targets   []string
}

func (r *robber) HandleUDPPacket(packet C.UDPPacket, _ *C.Metadata) { packet.Drop() }
func (r *robber) NatTable() C.NatTable                              { return nil }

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
	if m.DstPort != 443 {
		first := make([]byte, 4096)
		n, _ := conn.Read(first)
		r.note(first[:n])
		io.WriteString(conn, "HTTP/1.1 200 OK\r\nContent-Length: 7\r\nConnection: close\r\n\r\nchanged")
		return
	}
	if strings.HasPrefix(m.Host, "old.") {
		return // has no encrypted page
	}
	by := r.real
	if m.Host == r.odd || r.evil.Load() && m.Host != "test.example" { // he knows the test page of the app and leaves it alone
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
		inbound, err := listener.ParseListener(map[string]any{"type": "shadowsocks", "name": fmt.Sprint("robber", port), "listen": "127.0.0.1",
			"port": fmt.Sprint(port), "cipher": "2022-blake3-aes-128-gcm", "password": "AAAAAAAAAAAAAAAAAAAAAA=="})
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

const secret = "Cookie: password=12345"

func TestPlainConnectionsNeverReachAStranger(t *testing.T) {
	list, robbers := strangersServers(t, 1)
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Strangers: []int{0}, Notice: []string{"Stopped <here>", "Because"}})
	first := s.until("the look", proofOf("genuine")).(report)
	if !first.Proof.Closed || !first.Proof.First || !slices.Equal(first.Proof.Opened, []int{0, 1}) || len(first.Proof.Sites) != 1 {
		t.Fatal("wrong proof", *first.Proof)
	}
	page := func(host string) string {
		return "GET /a?b=1 HTTP/1.1\r\nHost: " + host + "\r\nAccept: text/html,*/*\r\n" + secret + "\r\n\r\n"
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
	// A messenger with its own encryption learns at once that port 80 is closed, and an app in the background is no page.
	began := time.Now()
	if reply := say(t, "talk.example", 80, "WA\x06\x03"+strings.Repeat("\x17", 60)); reply != "" || time.Since(began) > 3*time.Second {
		t.Fatal("a messenger waits", reply, time.Since(began))
	}
	if reply := say(t, "old.example", 80, "GET /ping HTTP/1.1\r\nHost: old.example\r\n\r\n"); !strings.HasPrefix(reply, "HTTP/1.1 403") {
		t.Fatal("an app came through", reply)
	}
	if seen := robbers[0].seen(); seen != "" {
		t.Fatalf("the stranger has read %q", seen)
	}
	// Two pages, the circle, the form, nine ports, two unusual ones, the messenger and an app. Five of them were in a browser.
	if r := s.until("the count", func(event any) bool { r, ok := event.(report); return ok && r.Plain != nil && r.Plain[0] >= 17 }).(report); *r.Plain != [3]int32{17, 3, 5} {
		t.Fatal("wrong count", *r.Plain)
	}
	// Other protocols go on.
	if say(t, "chat.example", 5222, "hello"); robbers[0].seen() != "hello" {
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
	if reply := say(t, "old.example", 80, page("old.example")); !strings.HasSuffix(reply, "changed") || !strings.Contains(robbers[0].seen(), secret) {
		t.Fatal("the experiment proves nothing", reply)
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
	// The core tests a server with a list of its own, which begins anew with every session.
	if err := ca.AddCertificate(string(pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: robbers[0].real.certificate.Raw}))); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(ca.ResetCertificate)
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

func TestExamine(t *testing.T) {
	list, robbers := strangersServers(t, 2)
	_, proxies, _ := openRequest{Nodes: list}.prepare(-1)
	one, other := via(proxies[0]), via(proxies[1])
	look := func(control dialing, known ...int) string {
		word, _ := examine(one, control, known, 3*time.Second)
		return word
	}
	if word := look(nil); word != "genuine" {
		t.Fatal(word)
	}
	// A phone that does not know every issuer must not lose good servers, but a site that it has known before counts.
	robbers[0].odd = "two.example"
	for range 10 {
		if word := look(nil); word != "genuine" {
			t.Fatal("an unknown issuer has cost a good server", word)
		}
	}
	for tries := 0; look(nil, 0, 1, 2) != "partly"; tries++ { // the order of the sites is a matter of chance
		if tries == 50 {
			t.Fatal("one false certificate was never noticed")
		}
	}
	robbers[0].odd = ""
	robbers[0].late.Store(true) // the clock of the phone is wrong
	if word := look(other, 0, 1, 2); word != "silent" {
		t.Fatal("an expired certificate has condemned a server", word)
	}
	robbers[0].late.Store(false)
	robbers[0].evil.Store(true)
	if word := look(other); word != "forged" {
		t.Fatal("another server knows better", word)
	}
	if word := look(nil, 0, 1, 2); word != "forged" {
		t.Fatal("the phone has known the sites", word)
	}
	if word := look(nil); word != "doubt" {
		t.Fatal("nobody can tell", word)
	}
	robbers[1].evil.Store(true)
	if word := look(other); word != "unclear" {
		t.Fatal("the reason may be this phone", word)
	}
	// A server through which no site opens is no good one, however quickly the test page answers.
	if carries(one, testURL) {
		t.Fatal("a server that opens nothing has passed")
	}
	robbers[0].evil.Store(false)
	if !carries(one, testURL) {
		t.Fatal("a good server was refused")
	}
}
