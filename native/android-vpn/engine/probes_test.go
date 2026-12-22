// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/aes"
	"crypto/cipher"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"math/big"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"slices"
	"strings"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	"github.com/miekg/dns"
	"golang.org/x/text/encoding/charmap"
)

// authority signs certificates for the loopback servers.
type authority struct {
	certificate *x509.Certificate
	key         *ecdsa.PrivateKey
	roots       *x509.CertPool
}

func newAuthority(t *testing.T, name string) *authority {
	key, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	template := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: name}, NotBefore: time.Now().Add(-time.Hour),
		NotAfter: time.Now().Add(time.Hour), IsCA: true, BasicConstraintsValid: true, KeyUsage: x509.KeyUsageCertSign}
	der, err := x509.CreateCertificate(rand.Reader, template, template, key.Public(), key)
	if err != nil {
		t.Fatal(err)
	}
	certificate, _ := x509.ParseCertificate(der)
	roots := x509.NewCertPool()
	roots.AddCert(certificate)
	return &authority{certificate, key, roots}
}

func (a *authority) sign(name string, ip net.IP, end time.Time) *tls.Config {
	key, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	template := &x509.Certificate{SerialNumber: big.NewInt(2), NotBefore: time.Now().Add(-2 * time.Hour), NotAfter: end, DNSNames: []string{name}}
	if ip != nil {
		template.IPAddresses = []net.IP{ip}
	}
	der, _ := x509.CreateCertificate(rand.Reader, template, a.certificate, key.Public(), a.key)
	return &tls.Config{Certificates: []tls.Certificate{{Certificate: [][]byte{der}, PrivateKey: key}}}
}

// serveEach answers every connection with one function.
func serveEach(t *testing.T, handle func(net.Conn)) int {
	l, err := net.Listen("tcp4", "127.0.0.1:0")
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
				conn.SetDeadline(time.Now().Add(20 * time.Second))
				handle(conn)
			}()
		}
	}()
	return l.Addr().(*net.TCPAddr).Port
}

// loop sends every probe to one local port.
func loop(port int, roots *x509.CertPool) live {
	return live{wait: 600 * time.Millisecond, roots: roots, place: func(string, int) string { return fmt.Sprint("127.0.0.1:", port) },
		ask: func(context.Context, string) answers { return answers{"ok", []string{"93.184.216.34"}} }}
}

func httpReply(conn net.Conn, text string) {
	http.ReadRequest(bufio.NewReader(conn))
	io.WriteString(conn, text)
}

func hello2(conn net.Conn) { conn.Read(make([]byte, 4096)) }

func TestVisitOutcomes(t *testing.T) {
	ca, stranger := newAuthority(t, "Test CA"), newAuthority(t, "Filter")
	hour := time.Now().Add(time.Hour)
	secure := func(settings *tls.Config, handle func(net.Conn)) func(net.Conn) {
		return func(conn net.Conn) {
			private := tls.Server(conn, settings)
			if private.Handshake() == nil && handle != nil {
				handle(private)
			}
		}
	}
	page := func(size int) string {
		return fmt.Sprintf("HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: %d\r\n\r\n%s", size, strings.Repeat("a", size))
	}
	good := ca.sign("example.org", nil, hour)
	for name, tc := range map[string]struct {
		handle func(net.Conn)
		how    manner
		want   string
	}{
		"open":            {secure(good, func(c net.Conn) { httpReply(c, page(60000)); io.Copy(io.Discard, c) }), manner{}, "ok ok sample 200"},
		"greeting":        {secure(good, nil), manner{greeting: true}, "ok ok"},
		"other name":      {secure(ca.sign("other.example", nil, hour), nil), manner{}, "ok mismatch"},
		"expired":         {secure(ca.sign("example.org", nil, time.Now().Add(-time.Minute)), nil), manner{}, "ok expired"},
		"stranger":        {secure(stranger.sign("example.org", nil, hour), nil), manner{}, "ok untrusted"},
		"expired foreign": {secure(stranger.sign("other.example", nil, time.Now().Add(-time.Minute)), nil), manner{}, "ok untrusted"},
		"silent":          {func(c net.Conn) { hello2(c); time.Sleep(time.Second) }, manner{}, "ok timeout"},
		"reset":           {func(c net.Conn) { hello2(c); c.(*net.TCPConn).SetLinger(0) }, manner{}, "ok reset"},
		"closed":          {hello2, manner{}, "ok reset"},
		"alert":           {func(c net.Conn) { hello2(c); c.Write([]byte{0x15, 3, 3, 0, 2, 2, 40}) }, manner{}, "ok alert early"},
		"text":            {func(c net.Conn) { hello2(c); io.WriteString(c, "HTTP/1.1 400 Bad Request\r\n\r\n") }, manner{}, "ok not_tls"},
		"freeze": {secure(good, func(c net.Conn) { httpReply(c, page(60000)[:16000]); time.Sleep(3 * time.Second) }), manner{},
			"ok ok stalled 200 frozen"},
		"cut short": {secure(good, func(c net.Conn) { httpReply(c, page(60000)[:16000]) }), manner{}, "ok ok truncated 200 frozen"},
		"small page and silence": {secure(good, func(c net.Conn) { httpReply(c, page(20)); io.Copy(io.Discard, c) }), manner{},
			"ok ok stalled 200 padded"},
		"small page": {secure(good, func(c net.Conn) {
			input := bufio.NewReader(c)
			for {
				r, err := http.ReadRequest(input)
				if err != nil {
					return
				}
				io.WriteString(c, map[string]string{"GET": page(20), "HEAD": "HTTP/1.1 404 Not Found\r\nContent-Length: 9\r\n\r\n"}[r.Method])
			}
		}), manner{}, "ok ok complete 200"},
		"unframed":        {secure(good, func(c net.Conn) { httpReply(c, "HTTP/1.1 200 OK\r\n\r\nhello") }), manner{}, "ok ok complete 200"},
		"not http":        {secure(good, func(c net.Conn) { httpReply(c, "SSH-2.0-x\r\n\r\n") }), manner{}, "ok ok invalid 0"},
		"no answer":       {secure(good, func(c net.Conn) { http.ReadRequest(bufio.NewReader(c)); time.Sleep(time.Second) }), manner{}, "ok ok stalled 0"},
		"endless header":  {secure(good, func(c net.Conn) { httpReply(c, "HTTP/1.1 200 OK\r\nA: "+strings.Repeat("a", 30000)) }), manner{}, "ok ok invalid 0"},
		"slow drip":       {secure(good, func(c net.Conn) { httpReply(c, "HTTP/1.1 200 OK\r\nContent-Length: 9000\r\n\r\n"); drip(c) }), manner{}, "ok ok slow 200"},
		"plain":           {func(c net.Conn) { httpReply(c, page(5)) }, manner{plain: true}, "ok  complete 200"},
		"plain and reset": {func(c net.Conn) { hello2(c); c.(*net.TCPConn).SetLinger(0) }, manner{plain: true}, "ok  reset 0"},
	} {
		t.Run(name, func(t *testing.T) {
			v := loop(serveEach(t, tc.handle), ca.roots).visit("93.184.216.34", 443, "example.org", tc.how)
			got := v.TCP + " " + v.TLS
			if v.HTTP != nil {
				got += fmt.Sprint(" ", v.HTTP.Outcome, " ", v.HTTP.Status)
			}
			for word, true := range map[string]bool{" early": v.Early, " frozen": frozen(v), " padded": v.HTTP != nil && v.HTTP.Padded} {
				if true {
					got += word
				}
			}
			if got != tc.want {
				t.Fatalf("got %q, want %q", got, tc.want)
			}
		})
	}
	if v := loop(freePort(t), nil).visit("93.184.216.34", 443, "example.org", manner{}); v.TCP != "refused" || v.TLS != "" {
		t.Fatal(v)
	}
}

func drip(c net.Conn) {
	for range 20 {
		c.Write([]byte("a"))
		time.Sleep(150 * time.Millisecond)
	}
}

func TestInspectedPages(t *testing.T) {
	header := func(pairs ...string) http.Header {
		h := http.Header{}
		for i := 0; i < len(pairs); i += 2 {
			h.Add(pairs[i], pairs[i+1])
		}
		return h
	}
	cyrillic, _ := charmap.Windows1251.NewEncoder().String("<p>Доступ к ресурсу ограничён</p>")
	for name, tc := range map[string]struct {
		status int
		header http.Header
		body   string
		want   string
	}{
		"block address":  {302, header("Location", "http://warning.rt.ru/?id=1"), "", "blockwarning.rt.ru:80"},
		"block path":     {302, header("Location", "https://vk.com/blank.php?rkn=1"), "", "blockvk.com:443"},
		"block text":     {200, header("Content-Type", "text/html"), cyrillic, "block"},
		"json":           {200, header("Content-Type", "application/json"), "доступ к ресурсу ограничен", ""},
		"captcha":        {403, header("Cf-Mitigated", "challenge"), "", "captcha"},
		"captcha form":   {200, header("Content-Type", "text/html"), `<html><form action="/a/captcha/?x=1">`, "captcha"},
		"form in text":   {200, header(), `<html><textarea><form id=captcha></textarea>`, ""},
		"form in a page": {200, header(), `<html><template><form id=captcha></form></template><form id="login">`, ""},
		"h3":             {200, header("Alt-Svc", `h2=":443", h3=":443"; ma=86400`), "", "h3"},
		"h3 withdrawn":   {200, header("Alt-Svc", `h3=":443"; ma=0`), "", ""},
		"elsewhere":      {301, header("Location", "https://www.example.org/a"), "", "www.example.org:443"},
		"same place":     {301, header("Location", "/a"), "", ""},
		"odd port":       {301, header("Location", "http://www.example.org:8080/"), "", ""},
		"not a redirect": {200, header("Location", "https://www.example.org/a"), "", ""},
		"unicode":        {301, header("Location", "https://пример.рф/"), "", ""},
	} {
		p := page{Status: tc.status}
		p.inspect(tc.header, []byte(tc.body), true)
		got := ""
		for word, true := range map[string]bool{"block": p.BlockPage, "captcha": p.Captcha, "h3": p.H3} {
			if true {
				got += word
			}
		}
		if p.Target != nil {
			got += fmt.Sprintf("%s:%d", p.Target.Host, p.Target.Port)
		}
		if got != tc.want {
			t.Errorf("%s: got %q, want %q", name, got, tc.want)
		}
	}
	if s := retryAfter("120"); s == nil || *s != 120 {
		t.Error("seconds")
	}
	if s := retryAfter(time.Now().Add(time.Minute).UTC().Format(http.TimeFormat)); s == nil || *s < 50 || *s > 61 {
		t.Error("date")
	}
	if retryAfter("soon") != nil {
		t.Error("a word is not a time")
	}
}

func TestEncryptedNames(t *testing.T) {
	ca := newAuthority(t, "Test CA")
	settings := ca.sign("dns.example", net.ParseIP("1.1.1.1"), time.Now().Add(time.Hour))
	reply := func(change func(*dns.Msg)) int {
		server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			body, _ := io.ReadAll(r.Body)
			question := new(dns.Msg)
			question.Unpack(body)
			answer := new(dns.Msg).SetReply(question)
			change(answer)
			packed, _ := answer.Pack()
			w.Header().Set("Content-Type", "application/dns-message")
			w.Write(packed)
		}))
		server.TLS = settings
		server.StartTLS()
		t.Cleanup(server.Close)
		return server.Listener.Addr().(*net.TCPAddr).Port
	}
	record := func(text string) dns.RR { r, _ := dns.NewRR(text); return r }
	for want, change := range map[string]func(*dns.Msg){
		"ok [5.6.7.8]": func(m *dns.Msg) {
			m.Answer = []dns.RR{record("Example.org. 60 IN CNAME a.example."), record("a.example. 60 IN A 5.6.7.8"), record("evil.example. 60 IN A 6.6.6.6")}
		},
		"no_data []":  func(m *dns.Msg) { m.Answer = []dns.RR{record("evil.example. 60 IN A 6.6.6.6")} },
		"nxdomain []": func(m *dns.Msg) { m.Rcode = dns.RcodeNameError },
		"invalid []": func(m *dns.Msg) {
			m.Answer = []dns.RR{record("example.org. 60 IN CNAME a.example."), record("a.example. 60 IN CNAME example.org.")}
		},
		"dns_error []": func(m *dns.Msg) { m.Rcode = dns.RcodeServerFailure },
		"ok [2001:db8::1]": func(m *dns.Msg) {
			if m.Question[0].Qtype == dns.TypeAAAA {
				m.Answer = []dns.RR{record("example.org. 60 IN AAAA 2001:db8::1")}
			}
		},
	} {
		if got := loop(reply(change), ca.roots).doh("example.org", "1.1.1.1"); fmt.Sprint(got.Outcome, " ", got.Addresses) != want {
			t.Errorf("got %v, want %s", got, want)
		}
	}
	if got := loop(reply(func(*dns.Msg) {}), newAuthority(t, "Other").roots).doh("example.org", "1.1.1.1"); got.Outcome != "untrusted" {
		t.Error(got)
	}
}

// openInitial removes the protection as a server does and returns the CRYPTO data.
func openInitial(t *testing.T, packet []byte) []byte {
	dcid := packet[6 : 6+packet[5]]
	at := 6 + len(dcid)
	at += 1 + int(packet[at]) + 1 // source ID and an empty token
	size := int(binary.BigEndian.Uint16(packet[at:]) & 0x3fff)
	at += 2
	salt := []byte{0x38, 0x76, 0x2c, 0xf7, 0xf5, 0x59, 0x34, 0xb3, 0x4d, 0x17, 0x9a, 0xe6, 0xa4, 0xc8, 0x0c, 0xad, 0xcc, 0xbb, 0x7f, 0x0a}
	secret := expand(digest(salt, dcid), "client in", 32)
	mask := make([]byte, 16)
	block, _ := aes.NewCipher(expand(secret, "quic hp", 16))
	block.Encrypt(mask, packet[at+4:at+20])
	header := slices.Clone(packet[:at+4])
	header[0] ^= mask[0] & 0x0f
	for i := range 4 {
		header[at+i] ^= mask[1+i]
	}
	block, _ = aes.NewCipher(expand(secret, "quic key", 16))
	aead, _ := cipher.NewGCM(block)
	nonce := expand(secret, "quic iv", 12)
	for i := range 4 {
		nonce[8+i] ^= header[at+i]
	}
	plain, err := aead.Open(nil, nonce, packet[at+4:at+size], header)
	if err != nil {
		t.Fatal("the packet cannot be opened", err)
	}
	return plain[4 : 4+int(binary.BigEndian.Uint16(plain[2:])&0x3fff)]
}

func TestQUIC(t *testing.T) {
	// RFC 9001 appendix A.1.
	if secret := expand(digest([]byte{0x38, 0x76, 0x2c, 0xf7, 0xf5, 0x59, 0x34, 0xb3, 0x4d, 0x17, 0x9a, 0xe6, 0xa4, 0xc8, 0x0c, 0xad,
		0xcc, 0xbb, 0x7f, 0x0a}, []byte{0x83, 0x94, 0xc8, 0xf0, 0x3e, 0x51, 0x57, 0x08}), "client in", 32); fmt.Sprintf("%x", expand(secret, "quic key", 16)) != "1f369613dd76d5467730efcbe3b1a22d" {
		t.Fatal("the key differs from the published example")
	}
	packet, _, _ := initial("www.example.org")
	hello := openInitial(t, packet)
	if start, size := serverName(hello); len(packet) != 1200 || string(hello[start:start+size]) != "www.example.org" {
		t.Fatal("no readable name in the first packet")
	}
	if packet, _, _ = initial("1.1.1.1"); bytes.Contains(openInitial(t, packet), []byte("1.1.1.1")) {
		t.Fatal("an address was sent as a name")
	}
	server, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer server.Close()
	allowOne := true
	go func() {
		buffer := make([]byte, 2048)
		for {
			n, from, err := server.ReadFrom(buffer)
			if err != nil {
				return
			}
			dcid, scid := buffer[6:14], buffer[15:23]
			switch one := bytes.Equal(buffer[1:5], []byte{0, 0, 0, 1}); {
			case n != 1200:
			case !one:
				server.WriteTo(slices.Concat([]byte{0x80, 0, 0, 0, 0, 8}, scid, []byte{8}, dcid, []byte{0, 0, 0, 1}), from)
			case allowOne:
				server.WriteTo(slices.Concat([]byte{0xc0, 0, 0, 0, 1, 8}, scid, []byte{0, 0}), from)
			}
		}
	}()
	network := loop(server.LocalAddr().(*net.UDPAddr).Port, nil)
	if first, version := network.quic("1.1.1.1", "a.example"), network.quic("1.1.1.1", ""); first != "answered" || version != "answered" {
		t.Fatal(first, version)
	}
	allowOne = false
	if first := network.quic("1.1.1.1", "a.example"); first != "silent" {
		t.Fatal(first)
	}
	if closed := loop(freePort(t), nil).quic("1.1.1.1", ""); closed != "refused" {
		t.Fatal(closed)
	}
}

func TestGreetingOutcomes(t *testing.T) {
	good := newAuthority(t, "Anybody").sign("example.org", nil, time.Now().Add(time.Hour))
	for want, handle := range map[string]func(net.Conn){
		"passed":      func(c net.Conn) { tls.Server(c, good).Handshake() },
		"passed ":     func(c net.Conn) { hello2(c); c.Write([]byte{0x15, 3, 3, 0, 2, 2, 40}) },
		"tls_silent":  func(c net.Conn) { hello2(c); time.Sleep(time.Second) },
		"tls_reset":   func(c net.Conn) { hello2(c); c.(*net.TCPConn).SetLinger(0) },
		"tls_partial": func(c net.Conn) { hello2(c); c.Write([]byte{0x16, 3, 3, 0, 90, 2}) },
		"not_tls":     func(c net.Conn) { hello2(c); io.WriteString(c, "HTTP/1.1 302 Found\r\n\r\n") },
	} {
		if got := loop(serveEach(t, handle), nil).greet("max.ru", 443, "max.ru", 500*time.Millisecond); got != strings.TrimSpace(want) {
			t.Errorf("got %s, want %s", got, want)
		}
	}
	if got := loop(freePort(t), nil).greet("93.184.216.34", 443, "max.ru", time.Second); got != "refused" {
		t.Error(got)
	}
	nowhere := loop(freePort(t), nil)
	nowhere.ask = func(context.Context, string) answers { return answers{Outcome: "not_found"} }
	if got := nowhere.greet("max.ru", 443, "max.ru", time.Second); got != "unreachable" {
		t.Error(got)
	}
}

func TestEntryTaskMatchesDesktop(t *testing.T) {
	for at, example := range examples[struct {
		Request entryTask
		Calls   map[string][]string
		Answer  any
	}](t, "tasks.json") {
		if !example.Request.valid() {
			t.Fatal(at, "a task of the desktop was refused")
		}
		var turn = make(chan struct{}, 1)
		answer := example.Request.run(func(address string, port int, name string, wait time.Duration) string {
			turn <- struct{}{}
			defer func() { <-turn }()
			return next(t, "greeting", example.Calls, address, port, name, int(wait/time.Second))
		})
		same(t, fmt.Sprint("task ", at), answer, example.Answer)
		for key, rest := range example.Calls {
			if len(rest) > 0 {
				t.Error("the desktop also asked for", key)
			}
		}
	}
	// A stranger may have written the task.
	for name, change := range map[string]func(*entryTask){
		"a page that writes down visitors": func(r *entryTask) { r.Sites[0] = "evil.example" },
		"another control":                  func(r *entryTask) { r.Control[0] = [2]string{"192.168.1.1", "github.com"} },
		"the home network":                 func(r *entryTask) { r.Target.Address = "192.168.1.1" },
		"a name instead of an address":     func(r *entryTask) { r.Target.Address = "evil.example" },
		"no names":                         func(r *entryTask) { r.Target.Names = nil },
		"an odd name":                      func(r *entryTask) { r.Target.Names[0] = "a b" },
		"no end":                           func(r *entryTask) { r.Timeout = 100 },
		"no sites":                         func(r *entryTask) { r.Sites = nil },
	} {
		r := examples[struct{ Request entryTask }](t, "tasks.json")[1].Request
		if change(&r); r.valid() {
			t.Error("accepted:", name)
		}
	}
}

// A blocked address often answers nothing at all. The keys must get their turn before the person gives up.
func TestDownloadLeavesSilentAddress(t *testing.T) {
	swap(t, &nodeTimeout, 200*time.Millisecond)
	file, result := &fetchTask{URL: "https://example.org/list", Limit: 1000}, fetched{Code: "unreachable"}
	began := time.Now()
	reached := file.get(func(ctx context.Context, _ string, _ int) (net.Conn, error) {
		select {
		case <-ctx.Done():
			return nil, ctx.Err()
		case <-time.After(20 * time.Second):
			return nil, syscall.ETIMEDOUT // the kernel gives up after two minutes
		}
	}, io.Discard, &result, 0)
	if reached || time.Since(began) > 5*time.Second || result.Code != "unreachable" {
		t.Fatal("the next way has no time left", reached, time.Since(began))
	}
}

// A session that carries the download first may have a server that takes a connection and says nothing. That must not
// hold the other ways, and a download that has begun is never cut by the same limit.
func TestDownloadThroughSession(t *testing.T) {
	var asked atomic.Int32 // connections, also those that end before a request
	origin := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		for range 6 {
			w.Write(bytes.Repeat([]byte("x"), 1000))
			w.(http.Flusher).Flush()
			time.Sleep(100 * time.Millisecond)
		}
	}))
	origin.Config.ConnState = func(_ net.Conn, state http.ConnState) {
		if state == http.StateNew {
			asked.Add(1)
		}
	}
	origin.StartTLS()
	defer origin.Close()
	roots := x509.NewCertPool()
	roots.AddCert(origin.Certificate())
	swap(t, &testRoots, roots)
	silent, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer silent.Close()
	file, result := &fetchTask{URL: origin.URL, Limit: 1 << 20}, fetched{Code: "unreachable"}
	dial := func(address string) dialing {
		return func(ctx context.Context, _ string, _ int) (net.Conn, error) {
			return (&net.Dialer{}).DialContext(ctx, "tcp4", address)
		}
	}
	began := time.Now()
	if file.get(dial(silent.Addr().String()), io.Discard, &result, 300*time.Millisecond) || result.Code != "unreachable" || time.Since(began) > 2*time.Second {
		t.Fatal("a silent server holds the others", result, time.Since(began))
	}
	if !file.get(dial(origin.Listener.Addr().String()), io.Discard, &result, 300*time.Millisecond) || result.Code != "" || result.Size != 6000 {
		t.Fatal("a running download was cut", result)
	}

	// The whole way with a real server: first with a session, then as before, and with a server that is gone.
	list := nodes(t)
	arrived := func(node map[string]any) map[string]any { // as the app sends it
		text, _ := json.Marshal(node)
		return parsed(t, string(text))
	}
	dead := arrived(map[string]any{"type": "trojan", "server": "127.0.0.1", "port": freePort(t), "password": "x"})
	session := []map[string]any{arrived(list[len(list)-3])}
	for _, tc := range []struct {
		through bool
		nodes   []map[string]any
		way     string
	}{{true, session, "node"}, {false, session, "direct"}, {true, []map[string]any{dead}, "direct"}, {true, []map[string]any{dead, session[0]}, "node"}, {true, nil, "direct"}} {
		file.Through = tc.through
		if result = file.run(openRequest{Nodes: tc.nodes, Pick: -1}, io.Discard); result.Way != tc.way || result.Size != 6000 || result.Code != "" {
			t.Error(tc.through, len(tc.nodes), "should go", tc.way, "went", result)
		}
	}

	// Whoever never wants to show the address gets no other way, whatever the server does. The site must not hear of it.
	for _, through := range []bool{true, false} {
		file.Through, file.Only = through, true
		if result = file.run(openRequest{Nodes: session, Pick: -1}, io.Discard); result.Way != "node" || result.Size != 6000 {
			t.Error("the only way does not work", result)
		}
		asked.Store(0)
		for _, list := range [][]map[string]any{{dead}, nil} {
			if result = file.run(openRequest{Nodes: list, Pick: -1}, io.Discard); result.Code != "unreachable" || result.Way != "" || asked.Load() != 0 {
				t.Error("the address was shown", result, asked.Load())
			}
		}
	}
}

// A child process answers questions through the real channel. The parent below stands in for Android.
func TestLookProcess(t *testing.T) {
	origin := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/moved" {
			http.Redirect(w, r, "/file", http.StatusFound)
			return
		}
		w.Write(bytes.Repeat([]byte("workbench "), 10000))
	}))
	defer origin.Close()
	folder := t.TempDir()
	root := folder + "/root.der"
	os.WriteFile(root, origin.Certificate().Raw, 0o600)
	ask := func(request lookRequest) (result map[string]any, body []byte, binds int, names []string) {
		t.Chdir(folder)
		os.Remove("s")
		l, err := net.ListenUnix("unix", &net.UnixAddr{Name: "s", Net: "unix"})
		if err != nil {
			t.Fatal(err)
		}
		defer l.Close()
		child := exec.Command(os.Args[0])
		child.Env = append(os.Environ(), "PWB_TEST_ENGINE=s", "PWB_TEST_ROOT="+root)
		if err := child.Start(); err != nil {
			t.Fatal(err)
		}
		defer child.Wait()
		defer child.Process.Kill()
		l.SetDeadline(time.Now().Add(10 * time.Second))
		conn, err := l.AcceptUnix()
		if err != nil {
			t.Fatal(err)
		}
		defer conn.Close()
		conn.SetDeadline(time.Now().Add(30 * time.Second))
		conn.Write(frame(5, request))
		for {
			var tag [1]byte
			rights := make([]byte, syscall.CmsgSpace(4))
			n, k, _, _, err := conn.ReadMsgUnix(tag[:], rights)
			if err != nil || n != 1 {
				return
			}
			if tag[0] == 'B' {
				control, _ := syscall.ParseSocketControlMessage(rights[:k])
				files, err := syscall.ParseUnixRights(&control[0])
				if err != nil || len(files) != 1 {
					t.Fatal("a bind request without a socket")
				}
				syscall.Close(files[0])
				binds++
				conn.Write([]byte{'B'})
				continue
			}
			var size [4]byte
			io.ReadFull(conn, size[:])
			block := make([]byte, binary.BigEndian.Uint32(size[:]))
			io.ReadFull(conn, block)
			switch tag[0] {
			case 'D':
				var question struct {
					ID   int
					Name string
				}
				json.Unmarshal(block, &question)
				names = append(names, question.Name)
				conn.Write(frame('D', map[string]any{"id": question.ID, "outcome": "ok", "addresses": []string{"127.0.0.1"}}))
			case 'F':
				body = append(body, block...)
			case 'R':
				json.Unmarshal(block, &result)
				return
			default:
				t.Fatal("unknown message", tag)
			}
		}
	}
	result, _, binds, names := ask(lookRequest{Kind: "site", Host: "example.org", Port: 443})
	if result["code"] == nil || result["bypass"] == nil || result["advice"] == nil || binds == 0 || !slices.Contains(names, "example.org") {
		t.Fatal(result, binds, names)
	}
	task := entryTask{Timeout: 1, Sites: []string{"ya.ru"}, Control: entryControl[:1]}
	if result, _, _, names = ask(lookRequest{Kind: "entry", Task: &task}); fmt.Sprint(result) != "map[control:[refused] sites:[refused] target:[]]" ||
		len(names) < 2 {
		t.Fatal(result, names)
	}
	task.Sites[0] = "evil.example"
	if result, _, binds, names = ask(lookRequest{Kind: "entry", Task: &task}); result != nil || binds+len(names) != 0 {
		t.Fatal("a task with a foreign address was run", result)
	}
	file := &fetchTask{URL: origin.URL + "/file", Limit: 1 << 20}
	result, body, binds, _ := ask(lookRequest{Kind: "fetch", Fetch: file})
	if result["status"] != 200.0 || result["code"] != "" || result["way"] != "direct" || len(body) != 100000 || result["size"] != 100000.0 || binds == 0 {
		t.Fatal(result, len(body))
	}
	file.Limit = 1000
	if result, body, _, _ = ask(lookRequest{Kind: "fetch", Fetch: file}); result["code"] != "too_large" || len(body) > 1000 {
		t.Fatal(result, len(body))
	}
	file.URL = origin.URL + "/moved"
	if result, body, _, _ = ask(lookRequest{Kind: "fetch", Fetch: file}); result["status"] != 302.0 || result["location"] != "/file" || len(body) != 0 {
		t.Fatal(result)
	}
	file.URL = strings.Replace(origin.URL, "https", "http", 1)
	if result, _, binds, _ = ask(lookRequest{Kind: "fetch", Fetch: file}); result["code"] != "invalid_url" || binds != 0 {
		t.Fatal(result)
	}
}

// Some filters count only what comes back. A sample made of requests alone passed them, and then no page opened.
func TestSampleCountsWhatComesBack(t *testing.T) {
	for name, limit := range map[string]int{"whole": 1 << 30, "stops": 16 << 10} {
		listener, err := net.Listen("tcp", "127.0.0.1:0")
		if err != nil {
			t.Fatal(err)
		}
		go func() {
			conn, err := listener.Accept()
			if err != nil {
				return
			}
			defer conn.Close()
			input, sent := bufio.NewReader(conn), 0
			for {
				if _, err := http.ReadRequest(input); err != nil {
					return
				}
				answer := "HTTP/1.1 404 Not Found\r\nContent-Length: 1500\r\n\r\n" + strings.Repeat("x", 1500)
				if sent += len(answer); sent > limit {
					continue // The bytes of the client still arrive, and nothing goes back any more.
				}
				io.WriteString(conn, answer)
			}
		}()
		conn, err := net.Dial("tcp", listener.Addr().String())
		if err != nil {
			t.Fatal(err)
		}
		m := &meter{Conn: conn}
		m.expect(300 * time.Millisecond)
		found, _ := request(m, m, "a.example", "/", true)
		if frozen(visit{HTTP: found}) != (name == "stops") || found.Status != 404 {
			t.Fatalf("%s: %+v, %d came back", name, found, m.got)
		}
		conn.Close()
		listener.Close()
	}
}
