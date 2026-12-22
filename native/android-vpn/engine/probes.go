// SPDX-License-Identifier: GPL-3.0-only
// One-shot measurements of the network under the phone, the counterpart of
// proxy_workbench/unblock/diagnose_net.py. Every method returns a closed word and
// no error text. A redirect is reported and never followed here.

package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/aes"
	"crypto/cipher"
	"crypto/ecdh"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"io"
	"math"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"

	"github.com/metacubex/mihomo/component/ca"
	"github.com/metacubex/mihomo/component/dialer"
	"github.com/miekg/dns"
	"golang.org/x/net/html"
	"golang.org/x/text/encoding/charmap"
)

const (
	// Bytes in both directions that show a connection outlived the 16-20 KiB freeze.
	enough    = 40 << 10
	maxHeader = 24 << 10
	padding   = 4096
)

// service is a public DNS over HTTPS server. Its certificate covers the literal
// address, the name is only for QUIC.
type service struct{ address, name string }

var (
	services  = []service{{"1.1.1.1", "one.one.one.one"}, {"8.8.8.8", "dns.google"}}
	services6 = []service{{"2606:4700:4700::1111", "one.one.one.one"}, {"2001:4860:4860::8888", "dns.google"}}
)

// answers is the reply to a DNS question.
type answers struct {
	Outcome   string   `json:"outcome"`
	Addresses []string `json:"addresses"`
}

func (a answers) complete() bool {
	return a.Outcome == "ok" || a.Outcome == "nxdomain" || a.Outcome == "no_data"
}

type place struct {
	Host string `json:"host"`
	Port int    `json:"port"`
}

// page is what an HTTP request showed. Size counts raw bytes in both directions,
// TLS included. Status zero means that no response head came.
type page struct {
	Status     int    `json:"status"`
	Size       int    `json:"size"`
	Outcome    string `json:"outcome"` // complete, sample, truncated, stalled, slow, reset, invalid
	BlockPage  bool   `json:"block_page"`
	Captcha    bool   `json:"captcha"`
	H3         bool   `json:"h3"`
	RetryAfter *int   `json:"retry_after"`
	Padded     bool   `json:"padded"` // stopped while small requests were filling the connection
	Target     *place `json:"target"` // of an absolute redirect, the rest is not kept
}

// visit is one connection. A stage that was not reached is empty.
type visit struct {
	TCP   string `json:"tcp"`
	TLS   string `json:"tls"`
	HTTP  *page  `json:"http"`
	Early bool   `json:"early"` // the TLS alert was the first thing that came back
}

type credential struct {
	Issuer string `json:"issuer"`
	Leaf   string `json:"leaf"`
	Covers bool   `json:"covers"`
}

// manner changes one visit. The zero value is HTTPS with the public roots.
type manner struct{ plain, greeting, system bool }

// prober is the seam of the tests.
type prober interface {
	services() []service
	systemDNS(name string) answers
	doh(name, resolver string) answers
	visit(ip string, port int, name string, how manner) visit
	certificate(ip string, port int, name string) *credential
	quic(ip, name string) string // an empty name sends only a version probe
}

// live measures the real network. A stage may take up to wait.
type live struct {
	wait time.Duration
	ask  func(ctx context.Context, name string) answers // the resolver that the apps of the phone use
	// Two seams for the tests on loopback.
	place func(ip string, port int) string
	roots *x509.CertPool
}

func socketOutcome(err error) string {
	var timeout net.Error
	switch {
	case errors.Is(err, syscall.ECONNREFUSED):
		return "refused"
	case errors.Is(err, syscall.ECONNRESET), errors.Is(err, syscall.EPIPE), errors.Is(err, syscall.ECONNABORTED):
		return "reset"
	case errors.Is(err, syscall.ENETUNREACH), errors.Is(err, syscall.EHOSTUNREACH), errors.Is(err, syscall.ENETDOWN),
		errors.Is(err, syscall.EADDRNOTAVAIL), errors.Is(err, syscall.EAFNOSUPPORT):
		return "unreachable"
	case errors.Is(err, context.DeadlineExceeded), errors.As(err, &timeout) && timeout.Timeout():
		return "timeout"
	}
	return "error"
}

// bound passes every socket to the app first when the parent asked for it.
func bound(network, address string, raw syscall.RawConn) error {
	if hook := dialer.DefaultSocketHook; hook != nil {
		return hook(network, address, raw)
	}
	return nil
}

func (l live) target(ip string, port int) string {
	if l.place != nil {
		return l.place(ip, port)
	}
	return net.JoinHostPort(ip, strconv.Itoa(port))
}

func (l live) open(network, ip string, port int) (net.Conn, string) {
	ctx, cancel := context.WithTimeout(context.Background(), l.wait)
	defer cancel()
	conn, err := (&net.Dialer{Control: bound, KeepAlive: -1}).DialContext(ctx, network, l.target(ip, port))
	if err != nil {
		return nil, socketOutcome(err)
	}
	return conn, "ok"
}

// routed tells whether the phone has a route. Connecting a UDP socket sends nothing.
func (l live) routed(ip string) bool {
	conn, outcome := l.open("udp", ip, 443)
	if conn != nil {
		conn.Close()
	}
	return outcome == "ok"
}

func (l live) services() []service {
	if l.place != nil || l.routed(services[0].address) || !l.routed(services6[0].address) {
		return services
	}
	return services6
}

func (l live) systemDNS(name string) answers {
	ctx, cancel := context.WithTimeout(context.Background(), l.wait)
	defer cancel()
	found := l.ask(ctx, name)
	if found.Outcome != "ok" {
		return found
	}
	// Apps skip a family without a route, such as IPv4 in an IPv6-only network.
	usable := slices.DeleteFunc(slices.Clone(found.Addresses), func(ip string) bool { return l.place == nil && !l.routed(ip) })
	if len(usable) > 0 {
		found.Addresses = usable
	}
	return found
}

// meter counts raw bytes. It matters because a freeze usually lands inside a TLS
// record, when the reader has not received a single byte of it.
type meter struct {
	net.Conn
	total int
	first []byte
	idle  time.Duration
	end   time.Time
	stop  string // why reading ended, when the network was the reason
}

// expect makes silence for idle a stall, and three times that the end.
func (m *meter) expect(idle time.Duration) { m.idle, m.end = idle, time.Now().Add(3*idle) }

func (m *meter) limit(set func(time.Time) error) (stalled bool) {
	if m.idle == 0 {
		return false
	}
	until := time.Now().Add(m.idle)
	if stalled = until.Before(m.end); !stalled {
		until = m.end
	}
	set(until)
	return stalled
}

func (m *meter) judge(err error, stalled bool) {
	if err == nil || errors.Is(err, io.EOF) || m.idle == 0 || m.stop != "" {
		return
	}
	m.stop = "reset"
	if socketOutcome(err) == "timeout" {
		m.stop = map[bool]string{true: "stalled", false: "slow"}[stalled]
	}
}

func (m *meter) Read(b []byte) (int, error) {
	stalled := m.limit(m.SetReadDeadline)
	n, err := m.Conn.Read(b)
	m.total += n
	if len(m.first) < 2 {
		m.first = append(m.first, b[:min(n, 2-len(m.first))]...)
	}
	m.judge(err, stalled)
	return n, err
}

func (m *meter) Write(b []byte) (int, error) {
	stalled := m.limit(m.SetWriteDeadline)
	n, err := m.Conn.Write(b)
	m.total += n
	m.judge(err, stalled)
	return n, err
}

// verdict is a judged certificate.
type verdict string

func (v verdict) Error() string { return string(v) }

func judged(chain []*x509.Certificate, name string, roots *x509.CertPool) error {
	if len(chain) == 0 {
		return verdict("untrusted")
	}
	options := x509.VerifyOptions{Roots: roots, Intermediates: x509.NewCertPool()}
	for _, certificate := range chain[1:] {
		options.Intermediates.AddCert(certificate)
	}
	_, err := chain[0].Verify(options)
	var invalid x509.CertificateInvalidError
	if errors.As(err, &invalid) && invalid.Reason == x509.Expired {
		// Go looks at the clock first, but an expired certificate of a stranger is a stranger's.
		options.CurrentTime = invalid.Cert.NotAfter
		if time.Now().Before(invalid.Cert.NotBefore) {
			options.CurrentTime = invalid.Cert.NotBefore
		}
		if _, err = chain[0].Verify(options); err == nil {
			return verdict("expired")
		}
	}
	if err != nil {
		return verdict("untrusted")
	}
	if chain[0].VerifyHostname(name) != nil {
		return verdict("mismatch")
	}
	return nil
}

var publicRoots = sync.OnceValue(func() *x509.CertPool {
	// Only the roots inside the core, so a root installed on the phone is noticed.
	if settings, err := ca.GetTLSConfig(ca.Option{ZeroTrust: true}); err == nil {
		return settings.RootCAs
	}
	return x509.NewCertPool()
})

// systemRoots also holds the certificates that the owner of the phone or an
// administrator has installed.
var systemRoots = sync.OnceValue(func() *x509.CertPool {
	pool, err := x509.SystemCertPool()
	if err != nil {
		pool = x509.NewCertPool()
	}
	for _, folder := range []string{"/apex/com.android.conscrypt/cacerts", "/data/misc/user/0/cacerts-added"} {
		files, _ := filepath.Glob(folder + "/*")
		for _, file := range files {
			if raw, err := os.ReadFile(file); err != nil {
				continue
			} else if !pool.AppendCertsFromPEM(raw) {
				if certificate, err := x509.ParseCertificate(raw); err == nil {
					pool.AddCert(certificate)
				}
			}
		}
	}
	return pool
})

func (l live) handshake(m *meter, name string, roots *x509.CertPool) (*tls.Conn, string) {
	conn := tls.Client(m, &tls.Config{ServerName: name, InsecureSkipVerify: true, NextProtos: []string{"http/1.1"},
		VerifyConnection: func(state tls.ConnectionState) error {
			if roots == nil {
				return nil
			}
			return judged(state.PeerCertificates, name, roots)
		}})
	ctx, cancel := context.WithTimeout(context.Background(), l.wait)
	defer cancel()
	err := conn.HandshakeContext(ctx)
	if err == nil {
		return conn, "ok"
	}
	return nil, tlsOutcome(ctx, err, m.first)
}

// tlsOutcome reads a failed handshake. first is how the reply began: an alert or a
// handshake record comes from a TLS server.
func tlsOutcome(ctx context.Context, err error, first []byte) string {
	var found verdict
	if errors.As(err, &found) {
		return string(found)
	}
	if ctx.Err() != nil {
		return "timeout"
	}
	if errors.Is(err, io.EOF) || errors.Is(err, io.ErrUnexpectedEOF) {
		return "reset"
	}
	if outcome := socketOutcome(err); outcome != "error" {
		return outcome
	}
	if len(first) == 2 && (first[0] == 0x15 || first[0] == 0x16) && first[1] == 3 {
		return "alert" // refused, or no common version
	}
	return "not_tls"
}

func (l live) pool(system bool) *x509.CertPool {
	switch {
	case system:
		return systemRoots()
	case l.roots != nil:
		return l.roots
	}
	return publicRoots()
}

func (l live) visit(ip string, port int, name string, how manner) visit {
	conn, outcome := l.open("tcp", ip, port)
	if conn == nil {
		return visit{TCP: outcome}
	}
	defer conn.Close()
	m := &meter{Conn: conn}
	result, stream := visit{TCP: "ok"}, net.Conn(m)
	if !how.plain {
		secure, outcome := l.handshake(m, name, l.pool(how.system))
		result.TLS = outcome
		result.Early = outcome == "alert" && m.first[0] == 0x15
		if secure == nil {
			return result
		}
		stream = secure
	}
	if how.greeting {
		return result
	}
	authority, usual := name, 443
	if how.plain {
		usual = 80
	}
	if strings.Contains(name, ":") {
		authority = "[" + name + "]"
	}
	if port != usual {
		authority += ":" + strconv.Itoa(port)
	}
	m.expect(l.wait)
	result.HTTP, _ = request(stream, m, authority, "/", !how.plain)
	return result
}

func (l live) certificate(ip string, port int, name string) *credential {
	conn, _ := l.open("tcp", ip, port)
	if conn == nil {
		return nil
	}
	defer conn.Close()
	secure, _ := l.handshake(&meter{Conn: conn}, name, nil)
	if secure == nil {
		return nil
	}
	leaf := secure.ConnectionState().PeerCertificates[0]
	issuer := strings.Map(func(r rune) rune {
		if strconv.IsPrint(r) {
			return r
		}
		return ' '
	}, leaf.Issuer.String())
	digest := sha256.Sum256(leaf.Raw)
	_, parent, _ := strings.Cut(name, ".")
	return &credential{Issuer: issuer[:min(len(issuer), 160)], Leaf: hex.EncodeToString(digest[:]),
		Covers: slices.ContainsFunc(leaf.DNSNames, func(item string) bool {
			item = strings.ToLower(item)
			return item == name || item == "*."+parent
		})}
}

// ---- HTTP ----

var errLong = errors.New("the header is too long")

// bounded refuses an endless header. A body has its own limit.
type bounded struct {
	io.Reader
	left int
	open bool
}

func (b *bounded) Read(p []byte) (int, error) {
	if b.open {
		return b.Reader.Read(p)
	}
	if b.left <= 0 {
		return 0, errLong
	}
	n, err := b.Reader.Read(p[:min(len(p), b.left)])
	b.left -= n
	return n, err
}

type exchange struct {
	conn  net.Conn
	meter *meter
	limit *bounded
	input *bufio.Reader
}

func head(method, path, authority, extra string) string {
	return method + " " + path + " HTTP/1.1\r\nHost: " + authority + "\r\nUser-Agent: Mozilla/5.0\r\nAccept: */*\r\n" +
		"Accept-Encoding: identity\r\n" + extra + "\r\n"
}

func (e *exchange) broken(err error) string {
	switch {
	case e.meter.stop != "":
		return e.meter.stop
	case errors.Is(err, io.EOF), errors.Is(err, io.ErrUnexpectedEOF):
		return "truncated"
	}
	return "invalid"
}

func (e *exchange) reply(method string) (*http.Response, string) {
	for range 4 {
		e.limit.left, e.limit.open = maxHeader, false
		response, err := http.ReadResponse(e.input, &http.Request{Method: method})
		if err != nil {
			return nil, e.broken(err)
		}
		e.limit.open = true
		if response.ProtoMajor != 1 || response.StatusCode < 100 || response.StatusCode > 599 {
			return nil, "invalid"
		}
		if response.StatusCode >= 200 {
			return response, ""
		}
	}
	return nil, "invalid"
}

func persistent(r *http.Response) bool {
	return r.ProtoMinor == 1 && !r.Close && !strings.Contains(strings.ToLower(r.Header.Get("Connection")), "close")
}

// request makes one GET. secure also brings the connection up to the sample.
func request(conn net.Conn, m *meter, authority, path string, secure bool) (result *page, first time.Time) {
	limit := &bounded{Reader: conn}
	e := &exchange{conn, m, limit, bufio.NewReaderSize(limit, 4096)}
	result = &page{}
	body, header := []byte{}, http.Header{}
	if _, err := io.WriteString(conn, head("GET", path, authority, "")); err != nil {
		result.Outcome = e.broken(err)
	} else if response, failed := e.reply("GET"); failed != "" {
		result.Outcome = failed
	} else {
		first = time.Now()
		result.Status, header = response.StatusCode, response.Header
		framed := response.ContentLength >= 0 || len(response.TransferEncoding) > 0
		body, result.Outcome = e.read(response, framed)
		if secure && result.Outcome == "complete" && framed && persistent(response) && (result.Status < 400 || result.Status == 404) &&
			e.fill(authority) == "stalled" { // a server may refuse extra requests: only silence is evidence
			result.Outcome, result.Padded = "stalled", true
		}
	}
	result.Size = m.total
	result.inspect(header, body, secure)
	return
}

func (e *exchange) read(r *http.Response, framed bool) (body []byte, outcome string) {
	block := make([]byte, 8192)
	for {
		if e.meter.total >= enough && r.ContentLength != 0 {
			return body, "sample"
		}
		n, err := r.Body.Read(block)
		body = append(body, block[:n]...)
		switch {
		case err == io.EOF:
			return body, "complete"
		case err != nil && e.meter.stop == "" && !framed && errors.Is(err, io.ErrUnexpectedEOF):
			return body, "complete" // the end of the connection is the end of the page
		case err != nil:
			return body, e.broken(err)
		}
	}
}

// fill brings a short response up to the sample, since a freeze counts bytes in both directions.
func (e *exchange) fill(authority string) string {
	noise := make([]byte, padding/2)
	rand.Read(noise)
	text := head("HEAD", "/", authority, "X-Padding: "+hex.EncodeToString(noise)+"\r\n")
	for e.meter.total < enough {
		if _, err := io.WriteString(e.conn, text); err != nil {
			return e.broken(err)
		}
		response, failed := e.reply("HEAD")
		if failed != "" || !persistent(response) {
			return failed
		}
	}
	return ""
}

// Published block pages: OONI blocking-fingerprints, fingerprints_http.csv.
var (
	blockHosts = strings.Fields(`warning.rt.ru block.rt.ru block.ip.center.rt.ru blocked.mts.ru unblock.mts.ru
blackhole.beeline.ru m.megafonpro.ru forbidden.yota.ru t2blocked.com blocked.tinkoff.ru lawfilter.ertelecom.ru fz139.ttk.ru
blocked.mgts.ru block.mgts.ru blocked.netbynet.ru blocked.akado.ru site-blocked.ru erblock.crimea.com reestr.mitc.uz
internetpositif.uzone.id internet-positif.org mercusuar.uzone.id lamanlabuh.aduankonten.id blockpage.xl.co.id lighthouse.du.ae`)
	blockPaths = strings.Fields(`vk.com/blank.php?rkn= internet.mts.by/blocked www.a1.by/mininfo www.ufanet.ru/blocking.html
internetbaik.telkomsel.com/block`)
	blockTexts = []string{"eais.rkn.gov.ru", "subblock.mts.ru", "данный ресурс включен в единый реестр",
		"доступ к запрашиваемому ресурсу закрыт", "доступ к сайту ограничен в соответствии с федеральными законами",
		"доступ к ресурсу ограничен", "доступ к данному ресурсу закрыт", "доступ к данному ресурсу ограничен",
		"доступ к ресурсу заблокирован", "доступ к сайту заблокирован", `iframe src="http://10.10`, "peyvandha.ir/1-2",
		"internet.ir/1-2", "trustpositif.kominfo.go.id", "internetpositif.uzone.id", "proxy.etisalat.ae/",
		"administration measure has been taken", "bu siteye erişim engellenmiştir",
		"access to this website has been blocked", "blocked by your internet service provider",
		"this site has been blocked by order", "blocked by your network administrator"}
	captchaTexts = []string{"<title>captcha", "<title>verify you are human", `id="challenge-form"`,
		"<title>just a moment...</title>", "подтвердите, что вы не робот"}
	h3Offer   = regexp.MustCompile(`^\s*h3(?:-\d+)?\s*=\s*":443"`)
	h3Expired = regexp.MustCompile(`;\s*ma\s*=\s*0(?:\s*;|\s*$)`)
	digits    = regexp.MustCompile(`^[0-9]{1,10}$`)
)

func (p *page) inspect(header http.Header, body []byte, secure bool) {
	media, _, _ := strings.Cut(header.Get("Content-Type"), ";")
	media = strings.ToLower(strings.TrimSpace(media))
	text := ""
	if slices.Contains([]string{"", "text/html", "text/plain", "application/xhtml+xml"}, media) {
		text = strings.ToValidUTF8(string(body), "\ufffd")
		if strings.Contains(text, "\ufffd") { // providers still serve block pages in the old Windows encodings
			for _, table := range []*charmap.Charmap{charmap.Windows1251, charmap.Windows1254} {
				old, _ := table.NewDecoder().Bytes(body)
				text += " " + string(old)
			}
		}
		text = strings.Join(strings.Fields(strings.ReplaceAll(strings.ToLower(text), "ё", "е")), " ")
	}
	p.BlockPage = blockPage(header.Get("Location"), text)
	p.Captcha = strings.EqualFold(header.Get("Cf-Mitigated"), "challenge") || verificationForm(body, media) ||
		slices.ContainsFunc(captchaTexts, func(mark string) bool { return strings.Contains(text, mark) })
	for _, value := range header.Values("Alt-Svc") {
		for _, item := range strings.Split(value, ",") {
			p.H3 = p.H3 || h3Offer.MatchString(item) && !h3Expired.MatchString(item)
		}
	}
	p.RetryAfter = retryAfter(header.Get("Retry-After"))
	p.Target = redirect(p.Status, header.Get("Location"), secure)
}

func blockPage(location, text string) bool {
	_, location, _ = strings.Cut(strings.ToLower(strings.TrimSpace(location)), "://")
	name := location
	if end := strings.IndexAny(name, ":/?#"); end >= 0 {
		name = name[:end]
	}
	return slices.Contains(blockHosts, name) ||
		slices.ContainsFunc(blockPaths, func(path string) bool { return strings.HasPrefix(location, path) }) ||
		slices.ContainsFunc(blockTexts, func(mark string) bool { return strings.Contains(text, mark) })
}

func retryAfter(value string) *int {
	value = strings.TrimSpace(value)
	seconds := 0
	if digits.MatchString(value) {
		seconds, _ = strconv.Atoi(value)
	} else if date, err := http.ParseTime(value); err == nil {
		seconds = max(0, int(math.Ceil(time.Until(date).Seconds())))
	} else {
		return nil
	}
	return &seconds
}

// redirect tells where an absolute address leads. Only TLS, or plain HTTP on its own port, can be measured there.
func redirect(status int, location string, secure bool) *place {
	if !slices.Contains([]int{301, 302, 303, 307, 308}, status) {
		return nil
	}
	address, err := url.Parse(strings.TrimSpace(location))
	if err != nil || address.Hostname() == "" {
		return nil
	}
	scheme := strings.ToLower(address.Scheme)
	if scheme == "" {
		scheme = map[bool]string{true: "https", false: "http"}[secure]
	}
	port, known := map[string]int{"https": 443, "http": 80}[scheme]
	if !known {
		return nil
	}
	if address.Port() != "" && address.Port() != "0" {
		if port, err = strconv.Atoi(address.Port()); err != nil || port > 65535 {
			return nil
		}
	}
	name, ok := hostName(address.Hostname())
	if !ok || (scheme == "http") != (port == 80) {
		return nil
	}
	return &place{name, port}
}

var label = regexp.MustCompile(`^[a-z0-9_-]{1,63}$`)

// hostName accepts a literal address or an ASCII name. The app has already
// converted other scripts, so a redirect to such a name is not followed.
func hostName(text string) (string, bool) {
	text = strings.TrimSuffix(strings.ToLower(text), ".")
	if ip, err := netip.ParseAddr(text); err == nil {
		return text, ip.Zone() == ""
	}
	if len(text) > 253 || strings.Trim(text, "0123456789.") == "" {
		return "", false
	}
	for _, part := range strings.Split(text, ".") {
		if !label.MatchString(part) || part[0] == '-' || part[len(part)-1] == '-' {
			return "", false
		}
	}
	return text, true
}

// verificationForm finds explicit form identifiers, never mentions in text, scripts or comments.
func verificationForm(body []byte, media string) bool {
	prefix := bytes.ToLower(body[:min(len(body), 16384)])
	if !slices.Contains([]string{"", "text/html", "application/xhtml+xml"}, media) || !bytes.Contains(prefix, []byte("<form")) ||
		media == "" && !bytes.HasPrefix(bytes.TrimSpace(prefix), []byte("<")) {
		return false
	}
	marks := []string{"captcha", "captcha-form", "verification", "verification-form", "human-verification", "verify-human"}
	templates := 0
	for tokens := html.NewTokenizer(bytes.NewReader(prefix)); ; {
		switch tokens.Next() {
		case html.ErrorToken:
			return false
		case html.EndTagToken:
			if name, _ := tokens.TagName(); string(name) == "template" && templates > 0 {
				templates--
			}
		case html.StartTagToken, html.SelfClosingTagToken:
			token := tokens.Token()
			if token.Data == "template" {
				templates++
			}
			if token.Data != "form" || templates > 0 {
				continue
			}
			for _, field := range token.Attr {
				value := strings.ReplaceAll(field.Val, "_", "-")
				if !slices.Contains([]string{"id", "name", "class", "action"}, field.Key) {
					continue
				}
				if field.Key == "action" {
					value, _, _ = strings.Cut(value, "?")
					value = strings.TrimRight(value, "/")
					value = value[strings.LastIndexByte(value, '/')+1:]
				}
				if slices.ContainsFunc(strings.Fields(value), func(word string) bool { return slices.Contains(marks, word) }) {
					return true
				}
			}
		}
	}
}

// ---- DNS over HTTPS ----

// doh asks for A, then for AAAA only when there is no A record, over one verified
// connection. A resolver with an IPv6 address means a network without IPv4.
func (l live) doh(name, resolver string) answers {
	conn, outcome := l.open("tcp", resolver, 443)
	if conn == nil {
		return answers{Outcome: outcome}
	}
	defer conn.Close()
	m := &meter{Conn: conn}
	secure, outcome := l.handshake(m, resolver, l.pool(false))
	if secure == nil {
		return answers{Outcome: outcome}
	}
	m.expect(l.wait)
	limit := &bounded{Reader: secure}
	e := &exchange{secure, m, limit, bufio.NewReader(limit)}
	authority, kinds := resolver, []uint16{dns.TypeA, dns.TypeAAAA}
	if strings.Contains(resolver, ":") {
		authority, kinds = "["+resolver+"]", []uint16{dns.TypeAAAA, dns.TypeA}
	}
	stopped := func(word string) answers {
		if better, known := map[string]string{"stalled": "timeout", "slow": "timeout", "truncated": "reset"}[word]; known {
			word = better
		}
		return answers{Outcome: word}
	}
	found := answers{Outcome: "invalid"}
	for _, kind := range kinds {
		question := new(dns.Msg).SetQuestion(dns.Fqdn(name), kind)
		question.Id = 0
		packed, err := question.Pack()
		if err != nil {
			return found
		}
		text := "POST /dns-query HTTP/1.1\r\nHost: " + authority + "\r\nAccept: application/dns-message\r\n" +
			"Content-Type: application/dns-message\r\nContent-Length: " + strconv.Itoa(len(packed)) + "\r\n\r\n"
		if _, err = secure.Write(append([]byte(text), packed...)); err != nil {
			return stopped(e.broken(err))
		}
		response, failed := e.reply("POST")
		if failed != "" {
			return stopped(failed)
		}
		media, _, _ := strings.Cut(response.Header.Get("Content-Type"), ";")
		if response.StatusCode != 200 || !strings.EqualFold(strings.TrimSpace(media), "application/dns-message") {
			return answers{Outcome: "http_error"}
		}
		body, err := io.ReadAll(io.LimitReader(response.Body, 1<<16))
		if err != nil {
			return stopped(e.broken(err))
		}
		if found = records(body, question); found.Outcome != "no_data" {
			break
		}
	}
	return found
}

// records matches the question and follows only its CNAME chain.
func records(body []byte, question *dns.Msg) answers {
	reply := new(dns.Msg)
	if reply.Unpack(body) != nil || reply.Id != 0 || !reply.Response || reply.Truncated || len(reply.Question) != 1 ||
		!strings.EqualFold(reply.Question[0].Name, question.Question[0].Name) || reply.Question[0].Qtype != question.Question[0].Qtype {
		return answers{Outcome: "invalid"}
	}
	if reply.Rcode != dns.RcodeSuccess {
		return answers{Outcome: map[bool]string{true: "nxdomain", false: "dns_error"}[reply.Rcode == dns.RcodeNameError]}
	}
	aliases, found := map[string]string{}, map[string][]string{}
	for _, item := range reply.Answer {
		owner := strings.ToLower(item.Header().Name)
		switch record := item.(type) {
		case *dns.CNAME:
			aliases[owner] = strings.ToLower(record.Target)
		case *dns.A:
			found[owner] = append(found[owner], record.A.String())
		case *dns.AAAA:
			found[owner] = append(found[owner], record.AAAA.String())
		}
	}
	name := strings.ToLower(question.Question[0].Name)
	for range len(aliases) + 1 {
		next, alias := aliases[name]
		if !alias {
			if unique := distinct(found[name]); len(unique) > 0 {
				return answers{"ok", unique}
			}
			return answers{Outcome: "no_data"}
		}
		name = next
	}
	return answers{Outcome: "invalid"} // a loop
}

func distinct(list []string) (result []string) {
	for _, item := range list {
		if !slices.Contains(result, item) {
			result = append(result, item)
		}
	}
	return
}

// ---- QUIC ----

func random(size int) []byte {
	bytes := make([]byte, size)
	rand.Read(bytes)
	return bytes
}

// versionProbe asks for a list of versions without a ClientHello, RFC 9000 sections 6, 14.1 and 15.
func versionProbe() (packet, dcid, scid []byte) {
	dcid, scid = random(8), random(8)
	packet = slices.Concat([]byte{0xc0, 0x0a, 0x1a, 0x2a, 0x3a, 8}, dcid, []byte{8}, scid, []byte{0})
	size := 1200 - len(packet) - 2
	packet = append(binary.BigEndian.AppendUint16(packet, uint16(0x4000|size)), random(size)...)
	return
}

func negotiation(data, dcid, scid []byte) bool {
	prefix := slices.Concat([]byte{0, 0, 0, 0, byte(len(scid))}, scid, []byte{byte(len(dcid))}, dcid)
	if len(data) == 0 || data[0]&0x80 == 0 || !bytes.HasPrefix(data[1:], prefix) {
		return false
	}
	versions := len(data) - 1 - len(prefix)
	return versions > 0 && versions%4 == 0
}

func digest(key, data []byte) []byte {
	mac := hmac.New(sha256.New, key)
	mac.Write(data)
	return mac.Sum(nil)
}

// expand is HKDF-Expand-Label of RFC 8446 section 7.1. One block is enough here.
func expand(secret []byte, name string, size int) []byte {
	info := append([]byte{byte(size >> 8), byte(size), byte(len(name) + 6)}, "tls13 "+name...)
	return digest(secret, append(info, 0, 1))[:size]
}

// seal protects one client Initial of 1200 bytes, RFC 9001 sections 5.2 to 5.4.
func seal(dcid, scid, payload []byte) []byte {
	salt, _ := hex.DecodeString("38762cf7f55934b34d179ae6a4c80cadccbb7f0a")
	secret := expand(digest(salt, dcid), "client in", 32)
	key, iv, mask := expand(secret, "quic key", 16), expand(secret, "quic iv", 12), expand(secret, "quic hp", 16)
	header := slices.Concat([]byte{0xc3, 0, 0, 0, 1, byte(len(dcid))}, dcid, []byte{byte(len(scid))}, scid, []byte{0})
	size := 1200 - len(header) - 2
	header = append(binary.BigEndian.AppendUint16(header, uint16(0x4000|size)), 0, 0, 0, 0) // packet number zero
	block, _ := aes.NewCipher(key)
	aead, _ := cipher.NewGCM(block)
	sealed := aead.Seal(nil, iv, append(payload, make([]byte, size-20-len(payload))...), header)
	hidden := make([]byte, 16)
	block, _ = aes.NewCipher(mask)
	block.Encrypt(hidden, sealed[:16])
	header[0] ^= hidden[0] & 0x0f
	for i := range 4 {
		header[len(header)-4+i] ^= hidden[1+i]
	}
	return append(header, sealed...)
}

func sized(width int, parts ...[]byte) []byte {
	body := slices.Concat(parts...)
	head := binary.BigEndian.AppendUint32(nil, uint32(len(body)))
	return append(head[4-width:], body...)
}

// h3Hello is a TLS 1.3 ClientHello for HTTP/3. The handshake is never finished.
func h3Hello(name string, scid []byte) []byte {
	extension := func(kind uint16, data []byte) []byte {
		return append(binary.BigEndian.AppendUint16(nil, kind), sized(2, data)...)
	}
	private, _ := ecdh.X25519().GenerateKey(rand.Reader)
	// Transport parameters, RFC 9000 section 18.2: idle 30 s, flow-control windows, source connection ID.
	limits := []byte{1, 4, 0x80, 0, 0x75, 0x30, 4, 4, 0x80, 0x10, 0, 0, 5, 4, 0x80, 4, 0, 0, 8, 1, 0x10, 0x0f}
	var extensions []byte
	if name != "" {
		extensions = extension(0, sized(2, []byte{0}, sized(2, []byte(name))))
	}
	extensions = slices.Concat(extensions, extension(10, sized(2, []byte{0, 0x1d, 0, 0x17})),
		extension(13, sized(2, []byte{4, 3, 8, 4, 4, 1, 5, 3, 8, 5, 5, 1, 8, 6, 6, 1})),
		extension(16, sized(2, sized(1, []byte("h3")))), extension(43, []byte{2, 3, 4}), extension(45, []byte{1, 1}),
		extension(51, sized(2, []byte{0, 0x1d}, sized(2, private.PublicKey().Bytes()))),
		extension(57, append(limits, sized(1, scid)...)))
	body := slices.Concat([]byte{3, 3}, random(32), []byte{0}, sized(2, []byte{0x13, 1, 0x13, 2, 0x13, 3}), []byte{1, 0}, sized(2, extensions))
	return append([]byte{1}, sized(3, body)...)
}

func initial(name string) (packet, dcid, scid []byte) {
	dcid, scid = random(8), random(8)
	if _, err := netip.ParseAddr(name); err == nil {
		name = "" // an address is never sent as a name
	}
	hello := h3Hello(name, scid)
	return seal(dcid, scid, append(binary.BigEndian.AppendUint16([]byte{6, 0}, uint16(0x4000|len(hello))), hello...)), dcid, scid
}

// longReply is any packet with a long header addressed to our connection ID.
func longReply(data, _, scid []byte) bool {
	return len(data) > 6 && data[0]&0x80 != 0 && (bytes.Equal(data[1:5], []byte{0, 0, 0, 1}) || bytes.Equal(data[1:5], []byte{0, 0, 0, 0})) &&
		bytes.HasPrefix(data[5:], append([]byte{byte(len(scid))}, scid...))
}

// quic sends version 1 for a name, or only a version probe without one. Some filters
// drop version 1 and let others through, so these are two different facts.
func (l live) quic(ip, name string) string {
	packet, dcid, scid := versionProbe()
	match := negotiation
	if name != "" {
		packet, dcid, scid = initial(name)
		match = longReply
	}
	conn, outcome := l.open("udp", ip, 443)
	if conn == nil {
		return outcome
	}
	defer conn.Close()
	buffer := make([]byte, 1<<16)
	for range 3 { // one lost datagram must not look like a filter
		_, err := conn.Write(packet)
		conn.SetReadDeadline(time.Now().Add(l.wait / 3))
		for err == nil {
			var n int
			if n, err = conn.Read(buffer); err == nil && match(buffer[:n], dcid, scid) {
				return "answered"
			}
		}
		if outcome = socketOutcome(err); outcome == "reset" {
			return "refused"
		} else if outcome != "timeout" {
			return outcome
		}
	}
	return "silent"
}
