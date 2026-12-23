// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bytes"
	"context"
	"crypto/ecdh"
	"crypto/rand"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"maps"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"net/url"
	"slices"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	"github.com/metacubex/mihomo/component/dialer"
	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
	mdns "github.com/metacubex/mihomo/dns"
	"github.com/metacubex/mihomo/listener"
	"github.com/metacubex/mihomo/tunnel/statistic"
	"github.com/miekg/dns"
)

// ---- The choice of pairs, without any network ----

func TestSecondServerIsSealed(t *testing.T) {
	for text, want := range map[string][2]bool{ // of a stranger, of the person
		`{"type":"trojan"}`:                    {true, true},
		`{"type":"anytls"}`:                    {true, true},
		`{"type":"vless"}`:                     {false, false},
		`{"type":"vless","encryption":"none"}`: {false, false},
		`{"type":"vless","encryption":"mlkem768x25519plus.native.1rtt.key"}`:              {true, true},
		`{"type":"vless","tls":true}`:                                                     {true, true},
		`{"type":"vless","tls":true,"network":"kcp"}`:                                     {false, false},
		`{"type":"vless","tls":true,"alpn":["h3","h2"]}`:                                  {false, false},
		`{"type":"vless","tls":true,"ech-opts":{"enable":true}}`:                          {false, false},
		`{"type":"vless","tls":true,"xhttp-opts":{"download-settings":{"server":"a.b"}}}`: {false, false},
		`{"type":"vless","tls":true,"reality-opts":{"public-key":"x"}}`:                   {true, true},
		// The core leaves an empty key out, and then nothing is encrypted at all.
		`{"type":"vless","reality-opts":{"public-key":""}}`:                 {false, false},
		`{"type":"vmess","cipher":"none","reality-opts":{"public-key":""}}`: {false, false},
		// The password stands in a public list, so whoever runs the first server can read along.
		`{"type":"ss","cipher":"aes-256-gcm"}`: {false, true},
		`{"type":"ss","cipher":"none"}`:        {false, false},
		`{"type":"vmess","cipher":"auto"}`:     {false, true},
		`{"type":"vmess","cipher":"zero"}`:     {false, false},
		`{"type":"vmess","cipher":"NONE"}`:     {false, false},
		`{"type":"vmess","cipher":"Zero"}`:     {false, false},
		`{"type":"ss","cipher":"DUMMY"}`:       {false, false},
		`{"type":"ss","cipher":"Plain"}`:       {false, false},
		`{"type":"ss"}`:                        {false, false},
		// "CONNECT site" goes through the first server in the clear.
		`{"type":"socks5"}`:          {false, false},
		`{"type":"http"}`:            {false, false},
		`{"type":"http","tls":true}`: {true, true},
		`{"type":"hysteria2"}`:       {false, false},
		`{"type":"wireguard"}`:       {false, false},
	} {
		item := parsed(t, text)
		if got := [2]bool{sealed(item, false), sealed(item, true)}; got != want {
			t.Error(text, got)
		}
	}
	item := strict(parsed(t, `{"type":"trojan","skip-cert-verify":true,"tfo":true}`))
	if item["skip-cert-verify"] != false || item["tfo"] != nil {
		t.Fatal("the first server could pretend to be the second one", item)
	}
	if strict(parsed(t, `{"type":"socks5","tls":true,"udp":true}`))["udp"] != false || strict(parsed(t, `{"type":"trojan","udp":true}`))["udp"] != true {
		t.Fatal("datagrams of a proxy go beside its encrypted connection")
	}
}

func piece(at int, country, label, server string, more ...string) *half {
	item := map[string]any{"server": server}
	for i := 0; i+1 < len(more); i += 2 {
		item[more[i]] = more[i+1]
	}
	h := &half{at: at, country: country, marks: marksOf(item, label)}
	if ip, err := netip.ParseAddr(server); err == nil {
		h.places = append(h.places, ip)
	}
	return h
}

func TestPairsBelongToDifferentOwners(t *testing.T) {
	first := piece(0, "PL", "🇵🇱 one @some_channel", "192.0.2.10", "uuid", "a", "sni", "node.owner.example")
	for name, tc := range map[string]struct {
		second *half
		fits   bool
	}{
		"another one":          {piece(1, "JP", "🇯🇵", "198.51.100.7", "uuid", "b"), true},
		"nothing known yet":    {piece(1, "", "", "far.example"), true},
		"the same country":     {piece(1, "PL", "", "198.51.100.7"), false},
		"the same address":     {piece(1, "JP", "", "192.0.2.10"), false},
		"the same network":     {piece(1, "JP", "", "192.0.77.1"), false},
		"the same account":     {piece(1, "JP", "", "198.51.100.7", "password", "a"), false},
		"the same domain":      {piece(1, "JP", "", "other.owner.example"), false},
		"the same list sign":   {piece(1, "JP", "fast @Some_Channel", "198.51.100.7"), false},
		"another list sign":    {piece(1, "JP", "fast @other_channel", "198.51.100.7"), true},
		"the server itself":    {piece(0, "JP", "", "198.51.100.7"), false},
		"IPv4 inside of IPv6":  {piece(1, "JP", "", "::ffff:192.0.2.99"), false},
		"another protocol, v6": {piece(1, "JP", "", "2001:db8::1"), true},
	} {
		if apart(first, tc.second) != tc.fits || apart(tc.second, first) != tc.fits {
			t.Error(name)
		}
	}
	// One company would open the encryption of both.
	if apart(piece(0, "PL", "", "104.16.1.1"), piece(1, "JP", "", "172.67.3.4")) || !apart(piece(0, "PL", "", "104.16.1.1"), piece(1, "JP", "", "151.101.1.1")) {
		t.Error("the same front")
	}
	// Reality borrows the name of a large site, and that says nothing about the owner.
	borrowed := map[string]any{"server": "192.0.2.1", "servername": "www.large.example", "reality-opts": map[string]any{}}
	if marks := marksOf(borrowed, ""); len(marks) != 0 {
		t.Error(marks)
	}
	for host, want := range map[string]string{"a.b.example.com": "example.com", "x.example.co.uk": "example.co.uk", "example.com.": "example.com", "de.example.io": "example.io"} {
		if got := domainOf(host); got != want {
			t.Error(host, got)
		}
	}
}

func TestReserveOfPairs(t *testing.T) {
	list := chosenPairs([]couple{{First: 1, Second: 5, MS: 300}, {First: 1, Second: 6, MS: 200}, {First: 2, Second: 7, MS: 900}, {First: 1, Second: 8, MS: 250}})
	seconds := []int{}
	for _, pair := range list {
		seconds = append(seconds, pair.Second)
	}
	if !slices.Equal(seconds, []int{6, 7, 8}) {
		t.Fatal("the reserve hangs on one first server, or is too long", list)
	}
	// A quick answer and then a crawl is worse than a slow answer.
	list = chosenPairs([]couple{{First: 1, Second: 5, MS: 100, whole: 9 * time.Second}, {First: 2, Second: 6, MS: 400, whole: 2 * time.Second}, {First: 3, Second: 7, MS: 300, whole: 2 * time.Second}})
	if list[0].Second != 7 || list[2].Second != 5 {
		t.Fatal("a pair that hardly carries anything comes first", list)
	}
}

func TestPairRanksOnlyDownloadedBytes(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/page" {
			w.Write(make([]byte, enough))
		} else {
			w.WriteHeader(http.StatusNoContent)
		}
	}))
	defer server.Close()
	dial := func(ctx context.Context, host string, port int) (net.Conn, error) {
		return (&net.Dialer{}).DialContext(ctx, "tcp", server.Listener.Addr().String())
	}
	// The requests sent to fill a connection after a 204 are not downloaded bytes.
	if elapsed := carried(dial, server.URL+"/page", time.Second); elapsed <= 0 || elapsed >= time.Second {
		t.Fatal("a page was not measured", elapsed)
	}
	if elapsed := carried(dial, server.URL+"/empty", time.Second); elapsed > 0 && elapsed < time.Second {
		t.Fatal("counted outgoing padding as a download", elapsed)
	}
}

func TestPairAlwaysCoversAllSites(t *testing.T) {
	hook := dialer.DefaultSocketHook
	t.Cleanup(func() { dialer.DefaultSocketHook = hook; enclosed.Store(nil) })
	r := openRequest{Nodes: []map[string]any{{}}, Double: &quest{}, Everything: false}.paired()
	if !r.Everything || !slices.Equal(r.rules()[len(r.rules())-2:], []string{"MATCH," + autoGroup, "MATCH,REJECT"}) {
		t.Fatal("ordinary TCP or UDP could bypass the pair")
	}
	if _, err := r.config(checkOnly, nil); err == nil {
		t.Fatal("a pair with neither server may never become a direct session")
	}
}

func TestSecondServerIsTriedBehindEveryFirst(t *testing.T) {
	s := &search{seconds: []*half{piece(5, "", "", "198.51.100.1"), piece(6, "", "", "203.0.113.1")}, tried: map[[2]int]bool{}, tries: map[int]int{}, taken: map[int]bool{}}
	one, two := piece(1, "PL", "", "192.0.2.1"), piece(2, "DE", "", "192.88.0.1")
	var order []int
	for _, first := range []*half{one, one, one, two, two, two} {
		if next := s.next(first); next != nil {
			order = append(order, next.at)
		} else {
			order = append(order, -1)
		}
	}
	if !slices.Equal(order, []int{5, 6, -1, 5, 6, -1}) {
		t.Fatal(order)
	}
}

// ---- Which server sees what ----

// side is the owner of a server who writes down where its users go.
type side struct {
	C.Tunnel
	mu       sync.Mutex
	saw      []string
	way      map[string]string // of names that only this side knows
	borrowed string            // the site whose greeting Reality shows. The server itself opens it
}

func (s *side) HandleTCPConn(conn net.Conn, m *C.Metadata) {
	defer conn.Close()
	address := m.RemoteAddress()
	s.mu.Lock()
	target := s.way[address]
	if address == s.borrowed {
		target = address
	} else {
		s.saw = append(s.saw, address)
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
	go func() { io.Copy(next, conn); next.Close() }()
	io.Copy(conn, next)
}
func (*side) HandleUDPPacket(packet C.UDPPacket, _ *C.Metadata) { packet.Drop() }
func (*side) NatTable() C.NatTable                              { return nil }

func (s *side) seen() []string {
	s.mu.Lock()
	defer s.mu.Unlock()
	list := slices.Clone(s.saw)
	slices.Sort(list)
	return slices.Compact(list)
}

func (s *side) forget() {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.saw = nil
}

// world is a small internet: sites that everybody knows by name, and servers whose owners take notes.
type lands struct {
	t     *testing.T
	sites map[string]string
}

func newWorld(t *testing.T) *lands {
	w := &lands{t: t, sites: map[string]string{}}
	page := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
		if r.Host == "site.example" {
			rw.Write(make([]byte, enough))
		} else {
			rw.WriteHeader(204)
		}
	}))
	t.Cleanup(page.Close)
	w.sites["test.example:80"], w.sites["site.example:80"] = page.Listener.Addr().String(), page.Listener.Addr().String()
	w.sites["192.0.2.53:80"] = dnsServer(t).Listener.Addr().String()
	swap(t, &testURL, "http://test.example/generate_204")
	swap(t, &traceURL, "http://trace.example/cdn-cgi/trace")
	swap(t, &siteURLs, []string{"http://site.example/"})
	swap(t, &pairFar, []string{"http://192.0.2.53/dns-query"})
	swap(t, &pairNear, []string{"http://192.0.2.54/dns-query"})
	swap(t, &pairTwin, nil)
	swap(t, &settling, 300*time.Millisecond)
	// Whoever asks here about a name gets none, as this phone must not know the second server's address.
	swap(t, &pinnedNames, &ordered{Resolver: fixed{}, gate: new(gate)})
	hook := dialer.DefaultSocketHook
	t.Cleanup(func() { dialer.DefaultSocketHook = hook; enclosed.Store(nil) })
	return w
}

// server starts one real server with Reality. `ip` and `country` are what sites see behind it.
func (w *lands) server(ip, country string) (*side, map[string]any, *line) {
	trace := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
		fmt.Fprintf(rw, "ip=%s\nloc=%s\nwarp=off\n", ip, country)
	}))
	w.t.Cleanup(trace.Close)
	owner := &side{way: maps.Clone(w.sites)}
	owner.way["trace.example:80"] = trace.Listener.Addr().String()
	secure, _ := secureServer(w.t)
	owner.borrowed = secure
	key, _ := ecdh.X25519().GenerateKey(rand.Reader)
	encode, port := base64.RawURLEncoding.EncodeToString, freePort(w.t)
	user := fmt.Sprintf("b831381d-6324-4d53-ad4f-%012d", port)
	inbound, err := listener.ParseListener(map[string]any{"type": "vless", "name": ip, "listen": "127.0.0.1", "port": fmt.Sprint(port),
		"users": []any{map[string]any{"uuid": user}},
		"reality-config": map[string]any{"dest": secure, "private-key": encode(key.Bytes()), "short-id": []string{"10f897e26c4b9478"},
			"server-names": []string{domain}}})
	if err == nil {
		err = inbound.Listen(owner)
	}
	if err != nil {
		w.t.Fatal(err)
	}
	w.t.Cleanup(func() { inbound.Close() })
	road := newLine(w.t, fmt.Sprint("127.0.0.1:", port))
	return owner, parsed(w.t, fmt.Sprintf(`{"type":"vless","server":"127.0.0.1","port":%d,"uuid":%q,"tls":true,"servername":%q,
		"client-fingerprint":"chrome","reality-opts":{"public-key":%q,"short-id":"10f897e26c4b9478"}}`, road.port(), user, domain, encode(key.PublicKey().Bytes()))), road
}

// far gives a server a name that only the owners of the first servers can resolve.
func far(node map[string]any, name string, road *line, firsts ...*side) map[string]any {
	node = maps.Clone(node)
	for _, first := range firsts {
		first.way[name+":443"] = fmt.Sprint("127.0.0.1:", road.port())
	}
	node["server"], node["port"] = name, float64(443)
	return node
}

func messages(t *testing.T, stream *bytes.Buffer) (last report, result byte) {
	for {
		tag, err := stream.ReadByte()
		if err != nil {
			return
		}
		if tag != 'S' {
			result = tag
			continue
		}
		var size [2]byte
		io.ReadFull(stream, size[:])
		body := make([]byte, binary.BigEndian.Uint16(size[:]))
		io.ReadFull(stream, body)
		last = report{}
		if err := json.Unmarshal(body, &last); err != nil {
			t.Fatal(err)
		}
	}
}

func couples(node, first map[string]any, name string) map[string]any {
	node = maps.Clone(node)
	node["name"], node[before] = name, first
	return node
}

func TestNoServerSeesBothEnds(t *testing.T) {
	w := newWorld(t)
	alice, firstA, roadA := w.server("198.18.77.1", "PL")
	bob, firstB, _ := w.server("203.0.113.5", "DE")
	carol, second, roadC := w.server("192.0.2.200", "JP")
	dave, other, roadD := w.server("198.51.100.200", "SE")
	secondC, secondD := far(second, "second.example", roadC, alice, bob), far(other, "other.test", roadD, alice, bob)
	r := openRequest{Nodes: []map[string]any{firstA, firstB, secondC, secondD}, Double: &quest{Entries: []int{0, 1}, Exits: []int{2, 3}}}
	var stream bytes.Buffer
	r.seek(&stream)
	last, result := messages(t, &stream)
	if result != '+' || len(last.Pairs) != 2 {
		t.Fatal("no pair", string(result), last)
	}
	for _, pair := range last.Pairs {
		want := map[int]string{0: "PL", 1: "DE", 2: "JP", 3: "SE"}
		if pair.First > 1 || pair.Second < 2 || pair.From != want[pair.First] || pair.To != want[pair.Second] || pair.MS < 1 {
			t.Fatal(pair)
		}
	}
	if last.Pairs[0].First == last.Pairs[1].First {
		t.Log("both pairs share their first server", last.Pairs)
	}
	// ---- The session ----
	for _, owner := range []*side{alice, bob, carol, dave} {
		owner.forget()
	}
	s := start(t, openRequest{Nodes: []map[string]any{couples(secondC, firstA, "one"), couples(secondD, firstB, "two")}, Pick: 0,
		Everything: true, Double: &quest{}}.paired())
	s.until("the first pair", working(0))
	exit := s.until("what sites see", func(event any) bool { r, ok := event.(report); return ok && r.Exit != nil }).(report).Exit
	if exit.Address != "192.0.2.200" || exit.Country != "JP" {
		t.Fatal("sites see another server than the second one", exit)
	}
	conn, err := throughCore("")(t.Context(), "site.example", 80)
	if err != nil {
		t.Fatal(err)
	}
	fmt.Fprintf(conn, "GET / HTTP/1.1\r\nHost: site.example\r\n\r\n")
	if n, err := conn.Read(make([]byte, 64)); n == 0 {
		t.Fatal(err)
	}
	// The connection list of the core: whatever leads to a second server goes through the first one.
	outer, inner := 0, 0
	statistic.DefaultManager.Range(func(c statistic.Tracker) bool {
		to, chain := c.Info().Metadata.RemoteAddress(), c.Chains()
		switch {
		case to == "second.example:443" && slices.Equal(chain, []string{"v0"}):
			inner++
		case strings.HasPrefix(to, "second.example") || strings.HasPrefix(to, "other.test"):
			t.Error("a second server without the first one: ", to, chain)
		case to == "site.example:80" && slices.Contains(chain, "n0") && slices.Contains(chain, autoGroup):
			outer++
		}
		return true
	})
	conn.Close()
	if outer == 0 || inner == 0 {
		t.Error("the connections are not in the list", outer, inner)
	}
	if saw := alice.seen(); !slices.Equal(saw, []string{"second.example:443"}) {
		t.Error("the first server saw more than the second one: ", saw)
	}
	if saw := carol.seen(); !slices.Contains(saw, "site.example:80") || slices.ContainsFunc(saw, func(to string) bool { return strings.HasPrefix(to, "second") }) {
		t.Error("the second server: ", saw)
	}
	if refused := enclosed.Load().refused.Load(); refused != 0 {
		t.Error("something here wanted to talk to a second server: ", refused)
	}
	t.Logf("the first server saw %v, the second one %v", alice.seen(), carol.seen())
	// ---- One half dies ----
	if saw := dave.seen(); slices.Contains(saw, "site.example:80") {
		t.Error("the reserve carried a page while the first pair works", saw)
	}
	roadA.mode.Store(closed)
	nudge <- struct{}{}
	s.until("the pair in reserve", working(1))
	if saw := bob.seen(); !slices.Equal(saw, []string{"other.test:443"}) {
		t.Error("the first server of the reserve: ", saw)
	}
	// ---- And the other one too. Then nothing opens, and no half carries anything alone ----
	roadD.mode.Store(closed)
	carol.forget()
	nudge <- struct{}{}
	if why := s.excuse(); why.Now != -1 {
		t.Fatal(why)
	}
	s.until("the end", func(event any) bool { return event == byte('!') })
	if len(carol.seen()) > 0 {
		t.Error("a second server alone: ", carol.seen())
	}
}

// Each of these pairs answers, and each would tell somebody both ends.
func TestPairsThatProtectNobody(t *testing.T) {
	for name, tc := range map[string]struct{ ip, country, to string }{
		"the same country":            {"192.0.2.200", "PL", ""},
		"the same network behind it":  {"203.0.99.9", "JP", ""},
		"another country than wanted": {"192.0.2.200", "JP", "SE"},
		"nobody knows where":          {"192.0.2.200", "XX", ""},
	} {
		t.Run(name, func(t *testing.T) {
			w := newWorld(t)
			alice, first, _ := w.server("203.0.113.5", "PL")
			_, second, road := w.server(tc.ip, tc.country)
			var stream bytes.Buffer
			openRequest{Nodes: []map[string]any{first, far(second, "second.example", road, alice)},
				Double: &quest{Entries: []int{0}, Exits: []int{1}, To: tc.to}}.seek(&stream)
			if last, result := messages(t, &stream); result != '!' || len(last.Pairs) > 0 {
				t.Fatal(string(result), last)
			}
			if road.count.Load() == 0 {
				t.Fatal("the pair was not even tried")
			}
		})
	}
}

func moved(node map[string]any, server string) map[string]any {
	node = maps.Clone(node)
	node["server"] = server
	return node
}

// A server alone never takes the place of two, and nothing here talks to a second one, whatever asks for it.
func TestNothingWeakerThanAPair(t *testing.T) {
	w := newWorld(t)
	_, first, _ := w.server("203.0.113.5", "PL")
	_, second, road := w.server("192.0.2.200", "JP")
	second["skip-cert-verify"] = true
	first["server"] = "first.example" // the two do not share the address of this machine
	open := maps.Clone(first)
	delete(open, "reality-opts")
	open["tls"] = false
	r := openRequest{Nodes: []map[string]any{first, couples(second, first, "pair"), couples(open, second, "the first one reads along"),
		couples(second, couples(first, first, ""), "three"), couples(second, second, "one server twice"),
		couples(moved(second, "104.16.1.1"), moved(first, "172.67.3.4"), "one company opens the encryption of both")}, Pick: 0, Everything: true, Double: &quest{}}.paired()
	nodes, proxies, refused := r.prepare(r.Pick)
	if len(nodes) != 1 || proxies[1] == nil || len(refused) != 5 || r.Pick != -1 {
		t.Fatal(nodes, refused, r.Pick)
	}
	if nodes[1]["skip-cert-verify"] != false {
		t.Fatal("anybody could stand in the place of the second server")
	}
	for _, proxy := range proxies {
		proxy.Close()
	}
	// Both have the address of this machine here, and the way to it is closed for every socket of the core.
	if conn, err := dialer.DialContext(t.Context(), "tcp", fmt.Sprint("127.0.0.1:", road.port())); err == nil {
		conn.Close()
		t.Fatal("a socket to a second server")
	}
	if enclosed.Load().refused.Load() == 0 || road.count.Load() != 0 {
		t.Fatal("not refused")
	}
	enclose([]map[string]any{{"server": "Second.Example."}})
	if _, err := (&ordered{Resolver: fixed{"second.example": "192.0.2.1"}}).LookupIPv4(t.Context(), "second.example"); err == nil {
		t.Fatal("a resolver has heard the name of a second server")
	}
	// Without a pair the profile has no way out at all.
	cfg, err := r.config(checkOnly, nil)
	if err == nil && cfg.Rules[len(cfg.Rules)-1].Adapter() == openDirect {
		t.Fatal("traffic would go out directly")
	}
}

// One server of the person stands behind several first ones, and those of strangers die often.
func TestOwnSecondServerHasAReserve(t *testing.T) {
	w := newWorld(t)
	alice, firstA, _ := w.server("198.18.77.1", "PL")
	bob, firstB, _ := w.server("203.0.113.5", "DE")
	_, second, road := w.server("192.0.2.200", "JP")
	for own, want := range map[int]int{2: 2, 0: 1} {
		var stream bytes.Buffer
		openRequest{Nodes: []map[string]any{firstA, firstB, far(second, "second.example", road, alice, bob)},
			Double: &quest{Entries: []int{0, 1}, Exits: []int{2}, Own: []int{own}}}.seek(&stream)
		last, result := messages(t, &stream)
		if result != '+' || len(last.Pairs) != want || want == 2 && last.Pairs[0].First == last.Pairs[1].First {
			t.Fatal(own, string(result), last.Pairs)
		}
	}
}

// The first server is given by its name. What stands behind that name may be the network of the second one.
func TestFirstServerWithANameIsLookedUp(t *testing.T) {
	for address, want := range map[string]byte{"127.0.0.1": '+', "": '!'} {
		w := newWorld(t)
		alice, first, _ := w.server("203.0.113.5", "PL")
		_, second, road := w.server("192.0.2.200", "JP")
		swap(t, &pinnedNames, &ordered{Resolver: fixed{"first.example": "127.0.0.1"}, gate: new(gate)})
		openRequest{}.install()
		if address == "" { // the second one stands in the same network, as its name says to the first server
			lookup := httptest.NewServer(answers127(t))
			t.Cleanup(lookup.Close)
			alice.way["192.0.2.53:80"] = lookup.Listener.Addr().String()
		}
		first["server"] = "first.example"
		var stream bytes.Buffer
		openRequest{Nodes: []map[string]any{first, far(second, "second.example", road, alice)}, Double: &quest{Entries: []int{0}, Exits: []int{1}}}.seek(&stream)
		if last, result := messages(t, &stream); result != want {
			t.Fatal(address, string(result), last)
		}
		if road.count.Load() == 0 {
			t.Fatal("the pair was not even tried")
		}
	}
	h := &half{item: map[string]any{"server": "cdn.example"}}
	swap[resolver.Resolver](t, &resolver.ProxyServerHostResolver, fixed{"cdn.example": "104.16.1.1"})
	if !h.stands(t.Context()) || apart(h, piece(1, "JP", "", "172.67.3.4")) {
		t.Fatal("one company opens the encryption of both", h.places)
	}
	if (&half{item: map[string]any{"server": "unknown.example"}}).stands(t.Context()) {
		t.Fatal("nobody knows where this server stands")
	}
}

// Whoever is asked which address it sees, or for names, hears from one end only.
func TestNobodyIsAskedFromBothEnds(t *testing.T) {
	for _, own := range [][]int{{}, {0}} {
		w := newWorld(t)
		alice, first, _ := w.server("198.18.77.1", "PL")
		carol, second, road := w.server("192.0.2.200", "JP")
		second = far(second, "second.example", road, alice)
		var questions atomic.Int32
		service := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
			questions.Add(1)
			fmt.Fprint(rw, "ip=192.0.2.200\nloc=JP\nwarp=off\n")
		}))
		t.Cleanup(service.Close)
		address := service.Listener.Addr().String()
		carol.way[address] = address
		traceURL = "http://" + address + "/cdn-cgi/trace"
		var direct atomic.Int32
		next := dialer.DefaultSocketHook
		dialer.DefaultSocketHook = func(network, to string, raw syscall.RawConn) error {
			if to == address {
				direct.Add(1)
			}
			if next != nil {
				return next(network, to, raw)
			}
			return nil
		}
		s := start(t, openRequest{Nodes: []map[string]any{couples(second, first, "one")}, Pick: 0, Everything: true, Double: &quest{Own: own}}.paired())
		s.until("the pair", working(0))
		exit := s.until("what sites see", func(event any) bool {
			r, ok := event.(report)
			return ok && r.Exit != nil && (len(own) == 0 || r.Exit.Own != nil)
		}).(report).Exit
		// Wait for the next check as well. A later report may not turn a missing comparison into proof.
		nudge <- struct{}{}
		again := s.until("the next check", working(0)).(report).Exit
		if again == nil || again.Address != "192.0.2.200" || exit.Address != again.Address {
			t.Fatal("lost the measured exit", exit, again)
		}
		// Here the service gives the same answer to both, as it does when the person's own server stands where the phone is.
		if len(own) == 0 && (direct.Load() != 0 || questions.Load() != 1 || exit.Own != nil || again.Own != nil) {
			t.Fatal("one service has heard from both ends or a comparison was invented", direct.Load(), questions.Load(), exit, again)
		}
		if len(own) == 1 && (direct.Load() != 1 || !*exit.Own) {
			t.Fatal("the own server at home was not noticed", direct.Load(), *exit.Own)
		}
		s.stop()
	}
	// The search: only a server of the person can stand where the phone is.
	for own, want := range map[int]int32{0: 1, 9: 0} {
		w := newWorld(t)
		_, first, _ := w.server("203.0.113.5", "PL")
		var direct atomic.Int32
		service := httptest.NewServer(http.HandlerFunc(func(http.ResponseWriter, *http.Request) { direct.Add(1) }))
		t.Cleanup(service.Close)
		traceURL = "http://" + service.Listener.Addr().String() + "/cdn-cgi/trace"
		q := &quest{Entries: []int{0}, Exits: []int{1}}
		if own == 0 {
			q.Own = []int{0}
		}
		openRequest{Nodes: []map[string]any{first, moved(first, "second.example")}, Double: q}.seek(io.Discard)
		if direct.Load() != want {
			t.Fatal("direct questions in the search: ", direct.Load(), " own: ", own)
		}
	}
}

func TestMissingDirectAnswerProvesNothing(t *testing.T) {
	w := newWorld(t)
	alice, first, _ := w.server("198.18.77.1", "PL")
	_, second, road := w.server("192.0.2.200", "JP")
	second = far(second, "second.example", road, alice)
	// Only the second server can resolve trace.example here.
	s := start(t, openRequest{Nodes: []map[string]any{couples(second, first, "one")}, Pick: 0, Everything: true, Double: &quest{Own: []int{0}}}.paired())
	s.until("the pair", working(0))
	s.until("the exit", func(event any) bool { r, ok := event.(report); return ok && r.Exit != nil })
	nudge <- struct{}{}
	r := s.until("after the comparison", working(0)).(report)
	if r.Exit == nil || r.Exit.Address != "192.0.2.200" || r.Exit.Own != nil {
		t.Fatal("no direct answer", r.Exit)
	}
}

// noted writes down whoever this phone contacts to learn about its network. Nothing answers, so every step has its turn.
type noted struct {
	silentNetwork
	mu   *sync.Mutex
	seen map[string]bool
}

func (n noted) note(names ...string) {
	n.mu.Lock()
	defer n.mu.Unlock()
	for _, name := range names {
		n.seen[name] = true
	}
}

func (n noted) systemDNS(name string) answers {
	n.note(name)
	return answers{"ok", []string{"93.184.216.34"}}
}
func (n noted) doh(_, resolver string) answers { n.note(resolver); return answers{Outcome: "timeout"} }
func (n noted) quic(ip, name string) string    { n.note(ip, name); return "silent" }
func (n noted) visit(ip string, _ int, name string, _ manner) visit {
	n.note(ip, name)
	return visit{TCP: "timeout"}
}

// Every search looks at the network in the same seconds in which it asks 1.1.1.1 and 8.8.8.8 through the pairs.
func TestLooksAtTheNetworkStayApartFromAPair(t *testing.T) {
	swap(t, &controlSites, []string{"example.com", "github.com", "www.wikipedia.org", "1.1.1.1", "8.8.8.8"})
	swap(t, &largeSites, []string{"www.google.com", "www.microsoft.com", "www.apple.com"})
	swap(t, &quietSites, []string{"www.iana.org", "www.debian.org", "www.openstreetmap.org", "9.9.9.9"})
	swap(t, &services, services)
	swap(t, &services6, services6)
	swap(t, &secureDNS, secureDNS)
	swap(t, &twinDNS, []string{"https://1.0.0.1/dns-query"})
	swap(t, &busyTime, 0)
	swap(t, &pairTime, pairTime)
	before := [][]string{controlSites, largeSites, quietSites, secureDNS, twinDNS}
	restore := func() {
		controlSites, largeSites, quietSites, secureDNS, twinDNS = before[0], before[1], before[2], before[3], before[4]
		services = []service{{"1.1.1.1", "one.one.one.one"}, {"8.8.8.8", "dns.google"}}
	}
	// Cloudflare and Google answer through the pair, and Cloudflare also carries two of the usual names.
	both := []string{"1.1.1.1", "1.0.0.1", "8.8.8.8", "8.8.4.4", "2606:4700:4700::1111", "2001:4860:4860::8888", "one.one.one.one", "dns.google",
		"example.com", "www.iana.org", "www.google.com"}
	for name, begin := range map[string]func(){
		"a search or a session": func() { openRequest{Double: &quest{}}.settle() },
		"a look":                func() { lookRequest{Kind: "allowed", Apart: true}.open() },
	} {
		restore()
		begin()
		net := noted{mu: &sync.Mutex{}, seen: map[string]bool{}}
		if found := look(net, ""); found.Active != nil || reason(found.allowedReport, "keys") != "offline" {
			t.Error(name, "a silent network: ", found)
		}
		newInquiry(net).diagnose("site.example", 443, "")
		if len(net.seen) < 12 {
			t.Error(name, "the look has not gone through every step: ", net.seen)
		}
		for _, address := range both {
			if net.seen[address] && address != neutralName {
				t.Error(name, address, "hears from the phone and from the second server")
			}
		}
		if slices.Contains(controlSites, neutralName) || !slices.Equal(secureDNS, pairNear) || !slices.Equal(twinDNS, pairTwin) {
			t.Error(name, controlSites, secureDNS, twinDNS)
		}
		if fallback := (openRequest{Resolvers: both[:6]}).local(); len(fallback) > 0 {
			t.Error(name, "a fallback during a network check can contact a resolver of the pair", fallback)
		}
		// The answers are as good as before.
		if found := look(guarded{open: []string{"www.debian.org"}, udp: "answered"}, "TR"); found.Active == nil || *found.Active || found.UDP != "open" {
			t.Error(name, "an open network: ", found)
		}
		if found := look(guarded{open: []string{"9.9.9.9", "github.com"}}, "TR"); found.Active == nil || *found.Active || found.UDP != "closed" {
			t.Error(name, "an open network without datagrams: ", found)
		}
		if found := openness(guarded{open: []string{"github.com"}}, "TM"); found.Active == nil || !*found.Active {
			t.Error(name, "a network with approved sites: ", found)
		}
	}
	restore()
	if (lookRequest{Kind: "allowed"}).open(); controlSites[0] != neutralName || services[0].address != "1.1.1.1" {
		t.Error("an ordinary look has changed")
	}
}

// Whatever this app loads while a pair works goes through that pair, also when its second server is an ordinary one of the person.
func TestPairCarriesADownload(t *testing.T) {
	newWorld(t)
	pair := parsed(t, `{"type":"ss","server":"second.example","port":443,"cipher":"aes-256-gcm","password":"mine"}`)
	pair[before] = parsed(t, `{"type":"trojan","server":"203.0.113.5","port":443,"password":"x"}`)
	for own, want := range map[bool]int{true: 1, false: 0} {
		r := lookRequest{Kind: "fetch", Nodes: []map[string]any{pair}, Own: own}.open()
		_, proxies, _ := r.prepare(-1)
		if len(proxies) != want {
			t.Fatal("own: ", own, proxies)
		}
		for _, proxy := range proxies {
			proxy.Close()
		}
		if near, _, _ := r.services(); !slices.Equal(near, pairNear) || !secret("second.example") {
			t.Fatal("the phone asks somebody about the second server")
		}
	}
	single := lookRequest{Kind: "fetch", Nodes: []map[string]any{parsed(t, `{"type":"trojan","server":"203.0.113.5","port":443,"password":"x"}`)}}.open()
	if _, proxies, _ := single.prepare(-1); len(proxies) != 1 || single.Double != nil {
		t.Fatal("a single server no longer helps")
	}
}

// It answers every short question, and nothing larger comes through it.
func TestPairThatStopsIsNone(t *testing.T) {
	for _, most := range []int64{9 << 10, 12 << 10, 20 << 10} {
		w := newWorld(t)
		swap(t, &pairTime, time.Second)
		alice, first, _ := w.server("203.0.113.5", "PL")
		_, second, road := w.server("192.0.2.200", "JP")
		road.most.Store(most)
		road.mode.Store(halfWay)
		var stream bytes.Buffer
		openRequest{Nodes: []map[string]any{first, far(second, "second.example", road, alice)}, Double: &quest{Entries: []int{0}, Exits: []int{1}}}.seek(&stream)
		if last, result := messages(t, &stream); result != '!' || len(last.Pairs) > 0 || road.count.Load() == 0 {
			t.Error(most, string(result), last, road.count.Load())
		}
	}
}

func TestResolversOfAPairHaveOneEndEach(t *testing.T) {
	host := func(list []string) (hosts []string) {
		for _, text := range list {
			address, _ := url.Parse(text)
			hosts = append(hosts, address.Host)
		}
		return
	}
	near, twin, away := openRequest{Double: &quest{}}.services()
	for _, address := range append(host(near), host(twin)...) {
		if slices.Contains(host(away), address) || strings.Contains(traceURL, address) {
			t.Error(address, "is asked by the phone and by the second server")
		}
	}
	if near, twin, away = (openRequest{}).services(); !slices.Equal(near, secureDNS) || !slices.Equal(twin, twinDNS) || !slices.Equal(away, secureDNS) {
		t.Error("an ordinary session has changed")
	}
	w := newWorld(t)
	_, first, _ := w.server("203.0.113.5", "PL")
	_, second, road := w.server("192.0.2.200", "JP")
	r := openRequest{Nodes: []map[string]any{couples(far(second, "second.example", road), first, "pair")}, Everything: true, Double: &quest{}}
	nodes, proxies, _ := r.prepare(-1)
	proxies[0].Close()
	cfg, err := r.config(checkOnly, []map[string]any{nodes[0]})
	if err != nil {
		t.Fatal(err)
	}
	if list := cfg.DNS.NameServer; len(list) != 1 || !strings.Contains(list[0].Addr, "192.0.2.53") || list[0].ProxyName != autoGroup {
		t.Error("names of sites: ", list)
	}
	for _, list := range [][]mdns.NameServer{cfg.DNS.ProxyServerNameserver, cfg.DNS.DirectNameServer, cfg.DNS.DefaultNameserver} {
		if len(list) != 1 || !strings.Contains(list[0].Addr, "192.0.2.54") {
			t.Error("names that the phone needs itself: ", list)
		}
	}
}

func TestPairNetworkDNSCannotRejoinBothEnds(t *testing.T) {
	list := []string{"1.1.1.1", "8.8.4.4", "::ffff:8.8.8.8", "2606:4700:4700::1111", "2001:4860:4860::8888", "192.168.1.1"}
	if got := (openRequest{Resolvers: list, Double: &quest{}}).local(); !slices.Equal(got, []string{"192.168.1.1:53"}) {
		t.Fatal("the phone could ask the same DNS operator directly", got)
	}
	if got := (openRequest{Resolvers: list}).local(); len(got) != 4 || got[0] != "1.1.1.1:53" {
		t.Fatal("an ordinary session changed", got)
	}
}

func TestOnlyAAAASecondServer(t *testing.T) {
	service := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
		body, _ := base64.RawURLEncoding.DecodeString(r.URL.Query().Get("dns"))
		q := new(dns.Msg)
		if q.Unpack(body) != nil || len(q.Question) != 1 {
			t.Error("bad question")
			return
		}
		kind := q.Question[0].Qtype
		reply := new(dns.Msg).SetReply(q)
		if kind == dns.TypeAAAA {
			record, _ := dns.NewRR(q.Question[0].Name + " 60 IN AAAA 2001:db8:1::1")
			reply.Answer = []dns.RR{record}
		}
		packed, _ := reply.Pack()
		rw.Write(packed)
	}))
	defer service.Close()
	dial := func(ctx context.Context, host string, port int) (net.Conn, error) {
		return (&net.Dialer{}).DialContext(ctx, "tcp", service.Listener.Addr().String())
	}
	if got := whereabouts(dial, "http://resolver.example/dns-query", "second.example"); !slices.Equal(got, []netip.Addr{netip.MustParseAddr("2001:db8:1::1")}) {
		t.Fatal("the second server has only IPv6", got)
	}
}

func answers127(t *testing.T) http.HandlerFunc {
	return func(rw http.ResponseWriter, r *http.Request) {
		body, _ := base64.RawURLEncoding.DecodeString(r.URL.Query().Get("dns"))
		q := new(dns.Msg)
		if q.Unpack(body) != nil {
			return
		}
		a := new(dns.Msg).SetReply(q)
		record, _ := dns.NewRR(q.Question[0].Name + " 60 IN A 127.0.77.7")
		a.Answer = []dns.RR{record}
		packed, _ := a.Pack()
		rw.Header().Set("Content-Type", "application/dns-message")
		rw.Write(packed)
	}
}

func TestDoubleRejectsNestedDownloadSettingsBypass(t *testing.T) {
	raw := parsed(t, `{"type":"vless","server":"a.example","port":443,"uuid":"b831381d-6324-4d53-ad4f-8cda48b30811","tls":true,"xhttp-opts":{"Download-Settings":{"Server":"192.168.1.1"}}}`)
	if _, err := clean(raw, "n1"); err == nil {
		t.Fatal("non-canonical Download-Settings passed clean() and would bypass sealed()")
	}
}
