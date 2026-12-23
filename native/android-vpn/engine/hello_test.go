// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"math/big"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"os"
	"slices"
	"strings"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/component/dialer"
	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
	"github.com/miekg/dns"
)

// ---- First bytes ----

func clientHello(t *testing.T, name string, change func(*tls.Config)) []byte {
	client, server := net.Pipe()
	defer server.Close()
	settings := &tls.Config{ServerName: name, InsecureSkipVerify: true}
	if change != nil {
		change(settings)
	}
	go func() {
		tls.Client(client, settings).Handshake()
		client.Close()
	}()
	buffer := make([]byte, 1<<16)
	n, err := server.Read(buffer)
	if err != nil {
		t.Fatal(err)
	}
	return buffer[:n]
}

// message is an independent record parser for the checks below.
func message(t *testing.T, stream []byte) (joined []byte, records int) {
	for len(stream) > 0 && stream[0] == 0x16 {
		size := int(binary.BigEndian.Uint16(stream[3:]))
		if stream[1] != 3 || size == 0 || size > 1<<14 {
			t.Fatal("invalid record")
		}
		joined = append(joined, stream[5:5+size]...)
		stream = stream[5+size:]
		records++
	}
	return
}

func TestDividedHello(t *testing.T) {
	for _, name := range []string{"youtube.com", "www.youtube.com", "rr4---sn-ab5sznez.googlevideo.com", "news.bbc.co.uk",
		"a.io", "localhost", strings.Repeat("a.", 60) + "longlabel.example"} {
		for _, curves := range [][]tls.CurveID{nil, {tls.X25519}} {
			b := clientHello(t, name, func(c *tls.Config) { c.CurvePreferences = curves })
			original, count := message(t, b)
			if count != 1 || inspect(b) != hello {
				t.Fatal("unexpected test input")
			}
			for size := range b {
				if inspect(b[:size]) != partial {
					t.Fatalf("%s: %d bytes of the hello are not awaited", name, size)
				}
			}
			start, size := serverName(original)
			if string(original[start:start+size]) != name {
				t.Fatal("wrong place of the name")
			}
			registered := site(name)
			main, _, _ := strings.Cut(registered, ".")
			divided := cutRecords(b)
			result, records := message(t, bytes.Join(divided, nil))
			if len(divided) != 2 || records != 2 || !bytes.Equal(result, original) {
				t.Fatal("records change the handshake")
			}
			segments := cutSegments(b)
			if len(segments) != 3 || len(segments[0]) != 1 || !bytes.Equal(bytes.Join(segments, nil), b) {
				t.Fatal("segments change the bytes")
			}
			for _, piece := range append(divided, segments...) {
				if len(main) > 1 && bytes.Contains(piece, []byte(main)) {
					t.Fatalf("%s is readable in one piece", main)
				}
			}
		}
	}
	// A hello can already use several records and carry early data after them.
	b := clientHello(t, domain, nil)
	early := append(slices.Clone(b), 0x17, 3, 3, 0, 2, 9, 9)
	if inspect(early) != hello || !bytes.HasSuffix(bytes.Join(cutRecords(early), nil), []byte{0x17, 3, 3, 0, 2, 9, 9}) {
		t.Fatal("early data lost")
	}
	twice := bytes.Join(cutRecords(b), nil)
	first, _ := message(t, b)
	if again, _ := message(t, bytes.Join(cutRecords(twice), nil)); inspect(twice) != hello || !bytes.Equal(again, first) {
		t.Fatal("divided hello is not accepted")
	}
	bare := clientHello(t, "", nil)
	if whole, _ := message(t, bytes.Join(cutRecords(bare), nil)); !bytes.Equal(whole, bare[5:]) {
		t.Fatal("hello without a name changed")
	}
	for text, want := range map[string]int{"GET / HTTP/1.1\r\nHost: a.example\r\n\r\n": reading, "POST / HTTP/1.1\r\n": sending,
		"SSH-2.0-x": other, "\x16\x02\x00\x00\x01\x01": other, "\x16\x03\x01\x00\x00": other, "\x16\x03\x01\x00\x01\x02": other,
		"\x16\x03\x01\xff\xff\x01": other, "": partial, "\x16\x03": partial} {
		if inspect([]byte(text)) != want {
			t.Errorf("%q: %d instead of %d", text, inspect([]byte(text)), want)
		}
	}
	web := []byte("GET / HTTP/1.1\r\nHost: www.blocked.example\r\n\r\n")
	if pieces := cutSegments(web); !bytes.Equal(bytes.Join(pieces, nil), web) || len(pieces) != 3 ||
		!bytes.HasSuffix(pieces[1], []byte("Host: www.blo")) {
		t.Fatalf("%q", pieces)
	}
}

// An app decides how it writes a request. Every beginning must leave the phone byte for byte, and
// none may stop the core, which carries the traffic of all other apps too.
func TestRequestInPieces(t *testing.T) {
	for _, text := range []string{"GET / HTTP/1.1\r\nHost: www.a.example\r\n\r\n", "GET / HTTP/1.1\r\nhost:  \r\n\r\n", "HEAD / HTTP/1.1\r\nHost:..\r\n\r\n"} {
		for size := range len(text) + 1 {
			b := slices.Clip([]byte(text[:size]))
			for _, cut := range []func([]byte) [][]byte{cutRecords, cutSegments} {
				if got := bytes.Join(cut(b), nil); string(got) != text[:size] {
					t.Fatalf("%q became %q", text[:size], got)
				}
			}
		}
	}
}

func TestSite(t *testing.T) {
	for host, want := range map[string]string{"rr1.googlevideo.com": "googlevideo.com", "news.bbc.co.uk": "bbc.co.uk",
		"WWW.Example.COM.": "example.com", "example.com": "example.com", "1.2.3.4": "1.2.3.4", "2001:db8::1": "2001:db8::1", "": ""} {
		if site(host) != want {
			t.Errorf("%s: %s", host, site(host))
		}
	}
}

// ---- A local network that blocks by name ----

type fixed map[string]string

func (f fixed) LookupIPv4(_ context.Context, host string) ([]netip.Addr, error) {
	if address, ok := f[host]; ok {
		host = address
	}
	if ip, err := netip.ParseAddr(host); err == nil {
		return []netip.Addr{ip}, nil
	}
	return nil, resolver.ErrIPNotFound
}
func (f fixed) LookupIP(ctx context.Context, host string) ([]netip.Addr, error) {
	return f.LookupIPv4(ctx, host)
}
func (f fixed) LookupIPv6(context.Context, string) ([]netip.Addr, error) {
	return nil, resolver.ErrIPNotFound
}
func (fixed) ResolveECH(context.Context, string) ([]byte, error) { return nil, resolver.ErrIPNotFound }
func (fixed) ExchangeContext(context.Context, *dns.Msg) (*dns.Msg, error) {
	return nil, resolver.ErrIPNotFound
}
func (fixed) Invalid() bool    { return true }
func (fixed) ClearCache()      {}
func (fixed) ResetConnection() {}

// censor passes connections to a server unless blocked says otherwise for the
// first received segments. It counts the connections.
type censor struct {
	net.Listener
	count   atomic.Int32
	blocked func(segments [][]byte) bool
	silent  bool
}

func newCensor(t *testing.T, server string, silent bool, blocked func([][]byte) bool) *censor {
	swap(t, &segmentTime, 30*time.Millisecond) // a busy machine still reads the pieces separately
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	c := &censor{Listener: l, blocked: blocked, silent: silent}
	t.Cleanup(func() { l.Close() })
	go func() {
		for {
			conn, err := l.Accept()
			if err != nil {
				return
			}
			c.count.Add(1)
			go c.handle(conn.(*net.TCPConn), server)
		}
	}()
	return c
}

func (c *censor) port() uint16 { return uint16(c.Addr().(*net.TCPAddr).Port) }

func (c *censor) handle(conn *net.TCPConn, server string) {
	defer conn.Close()
	var segments [][]byte
	// Collect what arrives until the line is quiet, as separate segments.
	for {
		buffer := make([]byte, 1<<16)
		conn.SetReadDeadline(time.Now().Add(120 * time.Millisecond))
		if len(segments) == 0 {
			conn.SetReadDeadline(time.Now().Add(5 * time.Second))
		}
		n, err := conn.Read(buffer)
		if n == 0 || err != nil {
			break
		}
		segments = append(segments, buffer[:n])
	}
	if len(segments) == 0 {
		return
	}
	if c.blocked(segments) {
		if c.silent {
			conn.SetReadDeadline(time.Now().Add(3 * time.Second))
			conn.Read(make([]byte, 1))
			return
		}
		conn.SetLinger(0) // a forged reset
		return
	}
	next, err := net.Dial("tcp4", server)
	if err != nil {
		return
	}
	defer next.Close()
	next.Write(bytes.Join(segments, nil))
	conn.SetReadDeadline(time.Time{})
	go func() {
		io.Copy(next, conn)
		next.(*net.TCPConn).CloseWrite()
	}()
	io.Copy(conn, next)
}

func inOneSegment(segments [][]byte) bool {
	return slices.ContainsFunc(segments, func(b []byte) bool { return bytes.Contains(b, []byte("blocked")) })
}

func inOneRecord(segments [][]byte) bool {
	stream := bytes.Join(segments, nil)
	for len(stream) > 5 && stream[0] == 0x16 {
		size := min(len(stream), 5+int(binary.BigEndian.Uint16(stream[3:])))
		if bytes.Contains(stream[:size], []byte("blocked")) {
			return true
		}
		stream = stream[size:]
	}
	return bytes.Contains(stream, []byte("Host: www.blocked"))
}

func refusesDividedRecord(segments [][]byte) bool {
	_, _, more := handshake(bytes.Join(segments, nil))
	stream := bytes.Join(segments, nil)
	return more || 5+int(binary.BigEndian.Uint16(stream[3:])) < len(stream)
}

func secureServer(t *testing.T) (string, *tls.Config) {
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		fmt.Fprintf(w, "%s %s %d", r.Method, r.Host, len(body))
	}))
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	template := &x509.Certificate{SerialNumber: big.NewInt(1), NotAfter: time.Now().Add(time.Hour), DNSNames: []string{domain},
		IsCA: true, BasicConstraintsValid: true}
	der, err := x509.CreateCertificate(rand.Reader, template, template, key.Public(), key)
	if err != nil {
		t.Fatal(err)
	}
	server.TLS = &tls.Config{Certificates: []tls.Certificate{{Certificate: [][]byte{der}, PrivateKey: key}}}
	server.StartTLS()
	t.Cleanup(func() {
		server.CloseClientConnections() // or a failed request holds the whole run
		server.Close()
	})
	certificate, _ := x509.ParseCertificate(der)
	roots := x509.NewCertPool()
	roots.AddCert(certificate)
	return server.Listener.Addr().String(), &tls.Config{ServerName: domain, RootCAs: roots}
}

func newOpen(steps []step, node C.ProxyAdapter) *open {
	return &open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: steps, node: node}
}

// fetch makes one verified HTTPS request and returns the server's reply.
func fetch(o C.ProxyAdapter, port uint16, settings *tls.Config, payload int) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	conn, err := o.DialContext(ctx, &C.Metadata{NetWork: C.TCP, Host: domain, DstPort: port})
	if err != nil {
		return "", err
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(10 * time.Second))
	secure := net.Conn(conn)
	if settings != nil {
		secure = tls.Client(conn, settings)
	}
	request, _ := http.NewRequest("POST", "https://"+domain+"/", bytes.NewReader(make([]byte, payload)))
	if payload == 0 {
		request, _ = http.NewRequest("GET", "https://"+domain+"/", nil)
	}
	if err := request.Write(secure); err != nil {
		return "", err
	}
	reply, err := http.ReadResponse(bufio.NewReader(secure), request)
	if err != nil {
		return "", err
	}
	body, err := io.ReadAll(reply.Body)
	return string(body), err
}

func TestWithoutServer(t *testing.T) {
	swap[resolver.Resolver](t, &resolver.DirectHostResolver, fixed{domain: "127.0.0.1"})
	server, settings := secureServer(t)
	for name, tc := range map[string]struct {
		blocked func([][]byte) bool
		at      int
	}{
		"open network":         {func([][]byte) bool { return false }, 0},
		"looks at one segment": {inOneSegment, 0},
		"looks at one record":  {inOneRecord, 0},
		"old server":           {func(s [][]byte) bool { return refusesDividedRecord(s) || inOneSegment(s) }, 1},
		"strict old server":    {func(s [][]byte) bool { return refusesDividedRecord(s) || len(s) > 1 }, 3},
	} {
		t.Run(name, func(t *testing.T) {
			network := newCensor(t, server, false, tc.blocked)
			o := newOpen(serverless, nil)
			for range 2 {
				if reply, err := fetch(o, network.port(), settings, 100_000); err != nil || reply != "POST "+domain+" 100000" {
					t.Fatal(reply, err)
				}
			}
			if o.recall("blocked.example") != tc.at || int(network.count.Load()) != tc.at+2 {
				t.Fatalf("step %d after %d connections", o.recall("blocked.example"), network.count.Load())
			}
		})
	}
	network := newCensor(t, server, false, inOneRecord)
	if _, err := fetch(newOpen([]step{{}}, nil), network.port(), settings, 0); err == nil {
		t.Fatal("the test network blocks nothing")
	}
	// Plain HTTP: the host name is divided as well, a request with side effects is sent once.
	web := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { io.WriteString(w, "web") }))
	defer web.Close()
	network = newCensor(t, web.Listener.Addr().String(), false, inOneSegment)
	if reply, err := fetch(newOpen(serverless, nil), network.port(), nil, 0); err != nil || reply != "web" {
		t.Fatal(reply, err)
	}
	network = newCensor(t, web.Listener.Addr().String(), false, func([][]byte) bool { return true })
	if _, err := fetch(newOpen(serverless, nil), network.port(), nil, 5); err == nil || network.count.Load() != 1 {
		t.Fatal("a request with a body was repeated", network.count.Load())
	}
	network = newCensor(t, web.Listener.Addr().String(), false, func([][]byte) bool { return true })
	if _, err := fetch(newOpen(serverless, nil), network.port(), settings, 0); err == nil || int(network.count.Load()) != len(serverless) {
		t.Fatal("every form should be tried once", network.count.Load())
	}
}

// A network that drops every divided form without a reply.
func TestSilentNetworkIsRemembered(t *testing.T) {
	swap[resolver.Resolver](t, &resolver.DirectHostResolver, fixed{domain: "127.0.0.1"})
	swap(t, &answerTime, 500*time.Millisecond)
	server, settings := secureServer(t)
	network := newCensor(t, server, true, func(s [][]byte) bool { return refusesDividedRecord(s) || len(s) > 1 })
	o := newOpen(serverless, nil)
	conn, err := o.DialContext(context.Background(), &C.Metadata{NetWork: C.TCP, Host: domain, DstPort: network.port()})
	if err != nil {
		t.Fatal(err)
	}
	ended := make(chan struct{})
	go func() {
		io.Copy(io.Discard, conn)
		close(ended)
	}()
	conn.Write(clientHello(t, domain, nil))
	for end := time.Now().Add(4 * time.Second); o.recall("blocked.example") != 2; time.Sleep(2 * time.Millisecond) {
		if time.Now().After(end) {
			t.Fatal("other connections would wait for the refused forms as well")
		}
	}
	conn.Close() // the app gives up before the reply
	<-ended
	before := network.count.Load()
	if reply, err := fetch(o, network.port(), settings, 10); err != nil || reply != "POST "+domain+" 10" ||
		network.count.Load() != before+2 || o.recall("blocked.example") != 3 {
		t.Fatal("the next connection started again", reply, err, network.count.Load()-before)
	}
}

func TestLateSegmentKeepsLifetime(t *testing.T) {
	for _, address := range []string{"127.0.0.1:0", "[::1]:0"} {
		l, err := net.Listen("tcp", address)
		if err != nil {
			t.Skip("no loopback ", address)
		}
		defer l.Close()
		conn, err := net.Dial("tcp", l.Addr().String())
		if err != nil {
			t.Fatal(err)
		}
		defer conn.Close()
		level, option := syscall.IPPROTO_IP, syscall.IP_TTL
		if address[0] == '[' {
			level, option = syscall.IPPROTO_IPV6, syscall.IPV6_UNICAST_HOPS
		}
		lifetime := func() (value int) {
			raw, _ := conn.(*net.TCPConn).SyscallConn()
			raw.Control(func(fd uintptr) { value, _ = syscall.GetsockoptInt(int(fd), level, option) })
			return
		}
		usual := lifetime()
		restore := expire(conn)
		if usual == 1 || lifetime() != 1 { // macOS reports the IPv6 default as -1
			t.Fatal("lifetime not shortened", usual)
		}
		if restore(); lifetime() != usual {
			t.Fatal("lifetime not restored")
		}
	}
	client, server := net.Pipe()
	defer client.Close()
	defer server.Close()
	expire(client)()
}

// node is a stand-in for the automatic group. It reaches the server past the censor.
type nodeStub struct {
	*outbound.Direct
	server string
	count  atomic.Int32
	last   C.Metadata
}

func (n *nodeStub) DialContext(ctx context.Context, m *C.Metadata) (C.Conn, error) {
	n.count.Add(1)
	n.last = *m
	conn, err := dialer.DialContext(ctx, "tcp4", n.server)
	if err != nil {
		return nil, err
	}
	return outbound.NewConn(conn, n), nil
}

func TestBlockedSiteMovesToNode(t *testing.T) {
	swap[resolver.Resolver](t, &resolver.DirectHostResolver, fixed{domain: "127.0.0.1"})
	server, settings := secureServer(t)
	node := &nodeStub{Direct: outbound.NewDirect(), server: server}
	free := newCensor(t, server, false, func([][]byte) bool { return false })
	o := newOpen(detect, node)
	if reply, err := fetch(o, free.port(), settings, 10); err != nil || reply != "POST "+domain+" 10" || node.count.Load() != 0 {
		t.Fatal("an open site left the direct route", err)
	}
	network := newCensor(t, server, false, inOneRecord)
	for range 2 {
		if reply, err := fetch(o, network.port(), settings, 100_000); err != nil || reply != "POST "+domain+" 100000" {
			t.Fatal(reply, err)
		}
	}
	if network.count.Load() != 1 || node.count.Load() != 2 || node.last.Host != domain || node.last.DstPort != network.port() {
		t.Fatal("the node was not remembered or received another target")
	}
	// A network that answers in the place of the site, with an alert.
	liar, _ := net.Listen("tcp4", "127.0.0.1:0")
	defer liar.Close()
	go func() {
		for {
			conn, err := liar.Accept()
			if err != nil {
				return
			}
			conn.Read(make([]byte, 4096))
			conn.Write([]byte{0x15, 3, 3, 0, 2, 2, 40})
			conn.Close()
		}
	}()
	o = newOpen(detect, node)
	if reply, err := fetch(o, uint16(liar.Addr().(*net.TCPAddr).Port), settings, 0); err != nil || reply != "GET "+domain+" 0" {
		t.Fatal("a forged alert was taken for the answer of the site", err)
	}
	// An address that cannot be reached at all.
	closed, _ := net.Listen("tcp4", "127.0.0.1:0")
	port := uint16(closed.Addr().(*net.TCPAddr).Port)
	closed.Close()
	o = newOpen(detect, node)
	if reply, err := fetch(o, port, settings, 0); err != nil || reply != "GET "+domain+" 0" || o.recall("blocked.example") != 1 {
		t.Fatal("unreachable address did not use the node", err)
	}
	node.server = network.Addr().String()
	closed, _ = net.Listen("tcp4", "127.0.0.1:0")
	closed.Close()
	node.server = closed.Addr().String()
	if _, err := fetch(o, port, settings, 0); err == nil || o.recall("blocked.example") != 0 {
		t.Fatal("a dead node is still remembered")
	}
}

func TestSilentNetworkAndClose(t *testing.T) {
	swap[resolver.Resolver](t, &resolver.DirectHostResolver, fixed{domain: "127.0.0.1"})
	server, settings := secureServer(t)
	network := newCensor(t, server, true, func([][]byte) bool { return true })
	conn, err := newOpen(serverless, nil).DialContext(context.Background(), &C.Metadata{NetWork: C.TCP, Host: domain, DstPort: network.port()})
	if err != nil {
		t.Fatal(err)
	}
	done := make(chan error, 1)
	go func() { done <- tls.Client(conn, settings).Handshake() }()
	select {
	case <-done:
		t.Fatal("no wait for a reply")
	case <-time.After(150 * time.Millisecond):
	}
	started := time.Now()
	conn.Close()
	select {
	case err := <-done:
		if err == nil || time.Since(started) > time.Second || network.count.Load() != 1 {
			t.Fatal("a closed connection was repeated")
		}
	case <-time.After(2 * time.Second):
		t.Fatal("close does not stop the wait")
	}
	// The reader's own deadline wins over the wait for a reply.
	conn, err = newOpen(serverless, nil).DialContext(context.Background(), &C.Metadata{NetWork: C.TCP, Host: domain, DstPort: network.port()})
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	conn.SetReadDeadline(time.Now().Add(100 * time.Millisecond))
	conn.Write(clientHello(t, domain, nil))
	if _, err = conn.Read(make([]byte, 1)); !errors.Is(err, os.ErrDeadlineExceeded) {
		t.Fatal(err)
	}
}

func TestOtherProtocols(t *testing.T) {
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer l.Close()
	go func() {
		for {
			conn, err := l.Accept()
			if err != nil {
				return
			}
			go func() {
				defer conn.Close()
				io.WriteString(conn, "220 ready\n") // the server speaks first
				all, _ := io.ReadAll(conn)
				fmt.Fprintf(conn, "%d", len(all))
			}()
		}
	}()
	for _, text := range []string{"HELO x\n", "\x16\x03\x01", string(clientHello(t, domain, nil)[:200])} {
		conn, err := newOpen(serverless, nil).DialContext(context.Background(), &C.Metadata{NetWork: C.TCP,
			DstIP: netip.MustParseAddr("127.0.0.1"), DstPort: uint16(l.Addr().(*net.TCPAddr).Port)})
		if err != nil {
			t.Fatal(err)
		}
		conn.SetDeadline(time.Now().Add(5 * time.Second))
		io.WriteString(conn, text)
		reader := bufio.NewReader(conn)
		if line, err := reader.ReadString('\n'); err != nil || line != "220 ready\n" {
			t.Fatal(line, err)
		}
		io.WriteString(conn, "more")
		var half func(any) interface{ CloseWrite() error }
		half = func(c any) interface{ CloseWrite() error } {
			if w, ok := c.(interface{ CloseWrite() error }); ok {
				return w
			}
			return half(c.(interface{ Upstream() any }).Upstream())
		}
		if err := half(conn).CloseWrite(); err != nil {
			t.Fatal(err)
		}
		if count, err := io.ReadAll(reader); err != nil || string(count) != fmt.Sprint(len(text)+4) {
			t.Fatalf("%q %v instead of %d", count, err, len(text)+4)
		}
		conn.Close()
	}
}

// Bytes that only resemble a hello must not be held forever when the server waits for them.
func TestUnfinishedHello(t *testing.T) {
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer l.Close()
	go func() {
		conn, err := l.Accept()
		if err != nil {
			return
		}
		defer conn.Close()
		io.CopyN(conn, conn, 6)
	}()
	conn, err := newOpen(serverless, nil).DialContext(context.Background(), &C.Metadata{NetWork: C.TCP,
		DstIP: netip.MustParseAddr("127.0.0.1"), DstPort: uint16(l.Addr().(*net.TCPAddr).Port)})
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(3 * time.Second))
	io.WriteString(conn, "\x16\x03\x01")
	reply := make([]byte, 6)
	if _, err := io.ReadFull(conn, reply[:3]); err != nil {
		t.Fatal("held bytes were never sent: ", err)
	}
	io.WriteString(conn, "abc")
	if _, err := io.ReadFull(conn, reply[3:]); err != nil || string(reply) != "\x16\x03\x01abc" {
		t.Fatalf("%q %v", reply, err)
	}
}
