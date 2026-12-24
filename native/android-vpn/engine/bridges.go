// SPDX-License-Identifier: GPL-3.0-only
// Bridges of the Tor network and the transports that hide them. The transports are those of the Tor Project itself,
// linked into this process: obfs4 looks like nothing at all, WebTunnel like a web page, and Snowflake is a video call
// with a volunteer. Every connection of them uses the names and the divided first bytes of this core.

package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/rand"
	"crypto/tls"
	_ "embed"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/miekg/dns"
	utls "github.com/refraction-networking/utls"
	pt "gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/goptlib"
	"gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/lyrebird/transports/base"
	"gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/lyrebird/transports/meeklite"
	"gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/lyrebird/transports/obfs4"
	sfpt "gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/lyrebird/transports/snowflake"
	"gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/lyrebird/transports/webtunnel"
	snowflake "gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/snowflake/v2/client/lib"
	"gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/snowflake/v2/common/amp"
	"gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/snowflake/v2/common/event"
	"golang.org/x/net/http2"

	"github.com/metacubex/mihomo/component/resolver"
)

//go:embed bridges.json
var packedBridges []byte

// bridgeBook is what came with the app. Variables, because the tests put loopback in their place.
type bridgeBook struct {
	Service     string   // the Circumvention Settings of the Tor Project
	Fronts      []string // arguments of meek, the way to that service that shows only a large network
	Broker      string   // of the volunteers
	Cache       string   // a public cache of pages that also reaches the broker
	CacheFronts []string
	Bridges     []string
}

var book = func() (b bridgeBook) {
	_ = json.Unmarshal(packedBridges, &b)
	return
}()

const (
	obfs     = "obfs4"
	web      = "webtunnel"
	flake    = "snowflake"
	meek     = "meek_lite"
	maxLines = 40
)

// bridge is one line as the Tor Project writes it.
type bridge struct {
	kind, address, fingerprint string
	args                       pt.Args
	line                       string // tidy, the name of the bridge in the memory of this app
}

var (
	fingerprintForm = regexp.MustCompile(`^[0-9A-Fa-f]{40}$`)
	argumentName    = regexp.MustCompile(`^[A-Za-z0-9_-]{1,64}$`)
	errBridge       = errors.New("invalid bridge")
)

// parseBridge refuses what the transport would refuse only later, or with the end of the whole process.
func parseBridge(line string) (b bridge, err error) {
	words := strings.Fields(line)
	if len(words) > 0 && strings.EqualFold(words[0], "bridge") {
		words = words[1:]
	}
	if len(words) < 3 || len(line) > 4096 || strings.ContainsFunc(line, func(r rune) bool { return r > 126 }) {
		return b, errBridge
	}
	b.kind, b.address, b.args = strings.ToLower(words[0]), words[1], pt.Args{}
	place, err := netip.ParseAddrPort(b.address)
	if err != nil || place.Port() == 0 || place.Addr().Zone() != "" {
		return b, errBridge
	}
	rest := words[2:]
	if !strings.Contains(rest[0], "=") {
		if !fingerprintForm.MatchString(rest[0]) {
			return b, errBridge
		}
		b.fingerprint, rest = strings.ToUpper(rest[0]), rest[1:]
	}
	for _, word := range rest {
		name, value, found := strings.Cut(word, "=")
		if _, twice := b.args.Get(name); !found || twice || !argumentName.MatchString(name) {
			return b, errBridge
		}
		b.args.Add(name, value)
	}
	b.line = strings.Join(append([]string{b.kind, b.address, b.fingerprint}, rest...), " ")
	address, _ := b.args.Get("url")
	target, broken := url.Parse(address)
	secure := broken == nil && target.Scheme == "https" && target.Hostname() != "" && target.User == nil
	switch b.kind {
	case obfs: // its own reader checks the rest
	case web, meek, flake:
		// Without an address Snowflake ends the process, and a proxy or a queue of a line would lead elsewhere.
		if !secure || slices.ContainsFunc([]string{"proxy", "sqsqueue", "sqscreds", "targets"}, func(name string) bool { _, has := b.args.Get(name); return has }) {
			return b, errBridge
		}
	default:
		return b, errBridge
	}
	if b.kind == flake && b.fingerprint == "" {
		return b, errBridge
	}
	_, err = factories()[b.kind].ParseArgs(&b.args)
	return b, err
}

// parseBridges leaves out what cannot be read. A newer kind in an answer must not hide the ones that work here.
func parseBridges(lines []string) (list []bridge) {
	for _, line := range lines[:min(len(lines), 4*maxLines)] {
		if b, err := parseBridge(line); err == nil && len(list) < maxLines && !slices.ContainsFunc(list, func(o bridge) bool { return o.line == b.line }) {
			list = append(list, b)
		}
	}
	return
}

var factories = sync.OnceValue(func() map[string]base.ClientFactory {
	result := map[string]base.ClientFactory{}
	for _, transport := range []base.Transport{new(obfs4.Transport), webtunnel.Transport, new(meeklite.Transport), new(sfpt.Transport)} {
		if factory, err := transport.ClientFactory(""); err == nil {
			result[transport.Name()] = factory
		}
	}
	return result
})

// dial opens a bridge and returns when its other side has proved itself: obfs4 knows its key, WebTunnel has switched
// the web page over, and a volunteer of Snowflake has taken the call.
func (b bridge) dial(ctx context.Context, out dialing) (net.Conn, error) {
	arguments, err := factories()[b.kind].ParseArgs(&b.args)
	if err != nil {
		return nil, err
	}
	if config, ok := arguments.(snowflake.ClientConfig); ok {
		return call(ctx, config, out)
	}
	type result struct {
		conn net.Conn
		err  error
	}
	done := make(chan result, 1)
	var below []net.Conn // the transports know no context, so the end of one closes what lies under it
	var mu sync.Mutex
	dial := func(network, address string) (net.Conn, error) {
		host, port, err := net.SplitHostPort(address)
		if err != nil {
			return nil, err
		}
		number, err := strconv.Atoi(port)
		if err != nil {
			return nil, err
		}
		conn, err := out(ctx, host, number)
		if err != nil {
			return nil, err
		}
		mu.Lock()
		defer mu.Unlock()
		if below = append(below, conn); ctx.Err() != nil {
			conn.Close()
		}
		return conn, nil
	}
	if b.kind == meek { // it goes on to open connections long after this, and says that it is open before anybody has answered
		if err := b.knock(ctx, out); err != nil {
			return nil, err
		}
		dial = func(network, address string) (net.Conn, error) {
			return dialAddress(context.Background(), out, address)
		}
	}
	go func() {
		var r result
		r.err = again(func() (err error) { r.conn, err = factories()[b.kind].Dial("tcp", b.address, dial, arguments); return })
		done <- r
	}()
	select {
	case r := <-done:
		return r.conn, r.err
	case <-ctx.Done():
		mu.Lock()
		for _, conn := range below {
			conn.Close()
		}
		mu.Unlock()
		go func() {
			if r := <-done; r.conn != nil {
				r.conn.Close()
			}
		}()
		return nil, ctx.Err()
	}
}

// knock asks the other side of meek for an empty answer.
func (b bridge) knock(ctx context.Context, out dialing) error {
	address, _ := b.args.Get("url")
	front, _ := b.args.Get("front")
	request, err := http.NewRequestWithContext(ctx, http.MethodPost, address, nil)
	if err != nil {
		return err
	}
	request.Header.Set("X-Session-Id", word(rand.Text()))
	response, err := masked(request, front, out)
	if err != nil {
		return err
	}
	return response.Body.Close()
}

func dialAddress(ctx context.Context, out dialing, address string) (net.Conn, error) {
	host, port, err := net.SplitHostPort(address)
	if err != nil {
		return nil, err
	}
	number, err := strconv.Atoi(port)
	if err != nil {
		return nil, err
	}
	ctx, cancel := context.WithTimeout(ctx, 2*nodeTimeout)
	defer cancel()
	return out(ctx, host, number)
}

// ---- Snowflake ----

// ringing tells once that a volunteer has answered.
type ringing struct {
	once   sync.Once
	joined chan struct{}
}

func (l *ringing) OnNewSnowflakeEvent(e event.SnowflakeEvent) {
	if _, connected := e.(event.EventOnSnowflakeConnected); connected {
		l.once.Do(func() { close(l.joined) })
	}
}

// call finds a volunteer. The library goes on to look for others by itself when one leaves.
func call(ctx context.Context, config snowflake.ClientConfig, out dialing) (net.Conn, error) {
	transport, err := snowflake.NewSnowflakeClient(config)
	if err != nil {
		return nil, err
	}
	transport.SetRendezvousMethod(&broker{url: config.BrokerURL, fronts: config.FrontDomains, dial: out})
	heard := &ringing{joined: make(chan struct{})}
	transport.AddSnowflakeEventListener(heard)
	conn, err := transport.Dial()
	if err != nil {
		return nil, err
	}
	select {
	case <-heard.joined:
		return conn, nil
	case <-ctx.Done():
		conn.Close()
		return nil, ctx.Err()
	}
}

// broker brings the offer of this phone to the meeting point of the volunteers. The network sees only the name of a
// large service: one of the fronts, or the search engine whose cache of pages reaches the same point.
type broker struct {
	url    string
	fronts []string
	dial   dialing
	mu     sync.Mutex
	good   int // the road that has worked is taken first
}

func (b *broker) roads() (list []func(context.Context, []byte) ([]byte, error)) {
	for _, front := range append(slices.Clone(b.fronts), "") {
		if front == "" && len(b.fronts) > 0 {
			continue
		}
		list = append(list, func(ctx context.Context, offer []byte) ([]byte, error) { return b.post(ctx, front, offer) })
	}
	for _, front := range book.CacheFronts {
		list = append(list, func(ctx context.Context, offer []byte) ([]byte, error) { return b.cached(ctx, front, offer) })
	}
	return
}

// Exchange is called by the library for every new volunteer.
func (b *broker) Exchange(offer []byte) (answer []byte, err error) {
	b.mu.Lock()
	first := b.good
	b.mu.Unlock()
	roads := b.roads()
	for turn := range roads {
		at := (first + turn) % len(roads)
		ctx, cancel := context.WithTimeout(context.Background(), 25*time.Second)
		answer, err = roads[at](ctx, offer)
		cancel()
		if err == nil {
			b.mu.Lock()
			b.good = at
			b.mu.Unlock()
			return
		}
	}
	return
}

const maxAnswer = 1 << 20

func (b *broker) post(ctx context.Context, front string, offer []byte) ([]byte, error) {
	target, err := url.Parse(b.url)
	if err != nil {
		return nil, err
	}
	request, err := http.NewRequestWithContext(ctx, http.MethodPost, target.ResolveReference(&url.URL{Path: "client"}).String(), bytes.NewReader(offer))
	if err != nil {
		return nil, err
	}
	response, err := masked(request, front, b.dial)
	if err != nil {
		return nil, err
	}
	defer response.Body.Close()
	return io.ReadAll(io.LimitReader(response.Body, maxAnswer))
}

func (b *broker) cached(ctx context.Context, front string, offer []byte) ([]byte, error) {
	target, err := url.Parse(book.Broker)
	if err != nil {
		return nil, err
	}
	cache, err := url.Parse(book.Cache)
	if err != nil {
		return nil, err
	}
	target, err = amp.CacheURL(target.ResolveReference(&url.URL{Path: "amp/client/" + amp.EncodePath(offer)}), cache, "c")
	if err != nil {
		return nil, err
	}
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, target.String(), nil)
	if err != nil {
		return nil, err
	}
	response, err := masked(request, front, b.dial)
	if err != nil {
		return nil, err
	}
	defer response.Body.Close()
	if response.Header.Get("Location") != "" { // the cache would send a browser on to the broker itself
		return nil, errRequest
	}
	page, err := amp.NewArmorDecoder(io.LimitReader(response.Body, maxAnswer))
	if err != nil {
		return nil, err
	}
	return io.ReadAll(page)
}

// masked sends one request over a TLS connection that greets like a browser. The network sees the name of the front,
// and the server reads the real one inside. The certificate of the front is checked.
func masked(request *http.Request, front string, dial dialing) (*http.Response, error) {
	host, port := request.URL.Hostname(), 443
	if number, err := strconv.Atoi(request.URL.Port()); err == nil {
		port = number
	}
	if front != "" {
		host = front
		if name, number, err := net.SplitHostPort(front); err == nil {
			host = name
			port, _ = strconv.Atoi(number)
		}
	}
	ctx, cancel := context.WithTimeout(request.Context(), 2*nodeTimeout)
	defer cancel()
	var raw net.Conn
	var conn *utls.UConn
	err := again(func() (err error) {
		if raw, err = dial(ctx, host, port); err != nil {
			return
		}
		conn = utls.UClient(raw, &utls.Config{ServerName: host, RootCAs: live{roots: testRoots}.pool(false)}, utls.HelloRandomizedALPN)
		if err = conn.HandshakeContext(ctx); err == nil && !fit(conn.ConnectionState()) {
			err = errGreeting
		}
		if err != nil {
			raw.Close()
		}
		return
	})
	if err != nil {
		return nil, err
	}
	stop := context.AfterFunc(request.Context(), func() { raw.Close() })
	var response *http.Response
	if conn.ConnectionState().NegotiatedProtocol == http2.NextProtoTLS {
		var session *http2.ClientConn
		if session, err = new(http2.Transport).NewClientConn(conn); err == nil {
			response, err = session.RoundTrip(request)
		}
	} else if err = request.Write(conn); err == nil {
		response, err = http.ReadResponse(bufio.NewReader(conn), request)
	}
	if err == nil && response.StatusCode != http.StatusOK {
		err = errRequest
	}
	if err != nil {
		stop()
		raw.Close()
		return nil, err
	}
	response.Body = &ending{response.Body, func() { stop(); raw.Close() }}
	return response, nil
}

// errGreeting is a connection on which the server would refuse HTTP/2, see fit.
var errGreeting = errors.New("a greeting without a cipher for HTTP/2")

// fit tells whether HTTP/2 may go over this connection. It forbids the old ciphers (RFC 9113, appendix A), and a server
// hangs up without a word about it. An invented greeting for TLS 1.2 can lack every one of the good ones.
func fit(state utls.ConnectionState) bool {
	if state.NegotiatedProtocol != http2.NextProtoTLS || state.Version >= utls.VersionTLS13 {
		return true
	}
	switch state.CipherSuite {
	case utls.TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256, utls.TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256,
		utls.TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384, utls.TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384,
		utls.TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305, utls.TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305:
		return true
	}
	return false
}

// again repeats a step that has failed only because of the dice. The library invents a new greeting for every connection,
// and about one in seven offers a key that it cannot make when the server asks for it. Four tries in a row failed once
// in some 2500 requests, eight fail once in six million.
func again(step func() error) (err error) {
	for range 8 {
		if err = step(); err == nil || !errors.Is(err, errGreeting) && !strings.Contains(err.Error(), "unsupported curve") {
			return
		}
	}
	return
}

type ending struct {
	io.ReadCloser
	end func()
}

func (e *ending) Close() error {
	err := e.ReadCloser.Close()
	e.end()
	return err
}

// ---- The service of the Tor Project that knows which bridges pass where ----

// settings asks for bridges of a country, or of the place where the question comes from. The network sees a large
// delivery network. Inside is an ordinary TLS connection to the service, and its certificate is checked here.
func settings(ctx context.Context, country string, dial dialing) (list []bridge, err error) {
	kinds := []string{web, obfs, flake}
	err = errRequest
	for _, front := range book.Fronts {
		carrier, broken := parseBridge(meek + " 0.0.2.0:3 " + front)
		if broken != nil {
			continue
		}
		for _, method := range []string{"settings", "defaults"} {
			question := map[string]any{"transports": kinds}
			if country != "" && method == "settings" {
				question["country"] = strings.ToLower(country)
			}
			var lines []string
			if lines, err = ask(ctx, carrier, method, question, dial); err != nil {
				break // of this front
			}
			if list = parseBridges(lines); len(list) > 0 {
				return list, nil
			}
		}
		if ctx.Err() != nil {
			return nil, ctx.Err()
		}
	}
	return
}

func ask(ctx context.Context, carrier bridge, method string, question any, dial dialing) (lines []string, err error) {
	ctx, cancel := context.WithTimeout(ctx, 20*time.Second)
	defer cancel()
	service, err := url.Parse(book.Service)
	if err != nil {
		return nil, err
	}
	arguments, err := factories()[meek].ParseArgs(&carrier.args)
	if err != nil {
		return nil, err
	}
	raw, err := factories()[meek].Dial("tcp", carrier.address, func(_, address string) (net.Conn, error) { return dialAddress(ctx, dial, address) }, arguments)
	if err != nil {
		return nil, err
	}
	defer raw.Close()
	defer context.AfterFunc(ctx, func() { raw.Close() })()
	conn := tls.Client(raw, &tls.Config{ServerName: service.Hostname(), RootCAs: live{roots: testRoots}.pool(false)})
	if err = conn.HandshakeContext(ctx); err != nil {
		return nil, err
	}
	body, _ := json.Marshal(question)
	request, err := http.NewRequestWithContext(ctx, http.MethodPost, service.JoinPath(method).String(), bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	request.Header.Set("Content-Type", "application/vnd.api+json")
	if err = request.Write(conn); err != nil {
		return nil, err
	}
	response, err := http.ReadResponse(bufio.NewReader(conn), request)
	if err != nil {
		return nil, err
	}
	defer response.Body.Close()
	var answer struct {
		Settings []struct {
			Bridges struct {
				Strings []string `json:"bridge_strings"`
			}
		}
	}
	// The service reports its own errors with the status 200, and then there are no settings.
	if response.StatusCode != http.StatusOK || json.NewDecoder(io.LimitReader(response.Body, maxAnswer)).Decode(&answer) != nil {
		return nil, errRequest
	}
	for _, item := range answer.Settings {
		lines = append(lines, item.Bridges.Strings...)
	}
	return
}

// ---- Names for the libraries ----

// ownNames makes the libraries inside this process ask the resolvers of this core. Android has no file with the
// addresses of resolvers, and those of the network lie about exactly these names.
func ownNames(names resolver.Resolver) {
	net.DefaultResolver = &net.Resolver{PreferGo: true, Dial: func(context.Context, string, string) (net.Conn, error) {
		near, far := net.Pipe()
		go answerNames(far, names)
		return near, nil
	}}
}

func answerNames(raw net.Conn, names resolver.Resolver) {
	defer raw.Close()
	raw.SetDeadline(time.Now().Add(2 * nodeTimeout))
	conn := &dns.Conn{Conn: raw}
	for {
		question, err := conn.ReadMsg()
		if err != nil || len(question.Question) != 1 {
			return
		}
		answer := new(dns.Msg).SetReply(question)
		ctx, cancel := context.WithTimeout(context.Background(), nodeTimeout)
		asked := question.Question[0]
		var found []netip.Addr
		switch asked.Qtype {
		case dns.TypeA:
			found, err = names.LookupIPv4(ctx, strings.TrimSuffix(asked.Name, "."))
		case dns.TypeAAAA:
			found, err = names.LookupIPv6(ctx, strings.TrimSuffix(asked.Name, "."))
		}
		cancel()
		if err != nil && !answered(err) {
			answer.Rcode = dns.RcodeServerFailure
		}
		for _, ip := range found {
			head := dns.RR_Header{Name: asked.Name, Rrtype: asked.Qtype, Class: dns.ClassINET, Ttl: 60}
			if asked.Qtype == dns.TypeA {
				answer.Answer = append(answer.Answer, &dns.A{Hdr: head, A: ip.AsSlice()})
			} else {
				answer.Answer = append(answer.Answer, &dns.AAAA{Hdr: head, AAAA: ip.AsSlice()})
			}
		}
		if conn.WriteMsg(answer) != nil {
			return
		}
	}
}
