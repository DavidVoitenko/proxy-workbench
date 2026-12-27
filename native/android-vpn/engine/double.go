// SPDX-License-Identifier: GPL-3.0-only
// Two servers in a row. The first one knows the address of the phone and not the sites, the second one knows the sites
// and not the phone. Both belong to strangers, so this holds only while they do not belong to the same one, while the
// first cannot read what goes on to the second, and while the second never hears from the phone itself.

package main

import (
	"bufio"
	"cmp"
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"maps"
	"net/http"
	"net/netip"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/common/utils"
	"github.com/metacubex/mihomo/component/dialer"
	"github.com/metacubex/mihomo/component/proxydialer"
	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
	"github.com/miekg/dns"
)

const (
	before    = "via" // the field of a node with the server in front of it, a whole node itself
	maxPairs  = 3     // that one search returns. A phone has little memory for more
	maxFirst  = 4     // first servers that carry the tests of second ones at the same time
	perFirst  = 8     // second servers that are tested through one of them together
	fruitless = 40    // tests in vain, after which a first server gives its place away
)

// Behind two servers no operator hears from both ends: names that this phone needs itself are asked at Quad9, which runs
// nothing else, and everything that a server asks goes to the others.
// Variables only for the loopback tests.
var (
	pairNear = []string{"https://9.9.9.9/dns-query"}
	pairTwin = []string{"https://149.112.112.112/dns-query"}
	pairFar  = []string{"https://1.1.1.1/dns-query", "https://8.8.8.8/dns-query"}

	pairTime = 8 * time.Second // one request through two servers
	questEnd = 45 * time.Second
	settling = 3 * time.Second // for other pairs after the first one, which make the reserve
)

// quest is a search for pairs. An empty one marks a session that may use nothing but pairs.
type quest struct {
	Entries, Exits []int        // positions that may come first and second, in the order to try them
	Own            []int        // servers of the person, whose passwords are in no public list. Of a session: pairs with such a second one
	Open           []int        // of a session: pairs whose first server is one of a stranger
	From, To       string       // the wanted countries, or empty
	Sealed         bool         // phone -> first server -> Cloudflare WARP -> site
	Warp           *warpAccount // WARP registration for a sealed search
	Good           []string     // previously working WARP endpoints, host:port
}

// couple is a pair that has carried a page. The countries are those that sites have seen behind each half.
type couple struct {
	First      int            `json:"first"`
	Second     int            `json:"second"`
	MS         int            `json:"ms"`
	From       string         `json:"from"`
	To         string         `json:"to"`
	Node       map[string]any `json:"node,omitempty"` // inner WARP node when Sealed
	whole      time.Duration  // for a page and the 40 KB after it
	unverified bool
	kbps       int
	udpMs      int
	spreadMs   int
	lossPct    int
}

// half is one server that may take part.
type half struct {
	at      int
	item    map[string]any
	own     bool
	marks   []string     // what two servers of one owner have in common
	places  []netip.Addr // the address of the server and the one that sites see behind it
	country string
	proxy   C.Proxy // of a first server
}

// ---- What may be the second server ----

// sealed tells whether a server in front can neither read what this one gets nor answer in its place. The passwords of
// public lists are known to everybody, so an encryption that rests on nothing else protects only the person's own server.
func sealed(item map[string]any, own bool) bool {
	is := func(key string) bool { on, _ := item[key].(bool); return on }
	text := func(key string) string { value, _ := item[key].(string); return value }
	cipher := strings.ToLower(text("cipher"))
	if item["ech-opts"] != nil || text("network") == "kcp" { // a name asked from here, or datagrams
		return false
	}
	if list, ok := item["alpn"].([]any); ok && slices.Contains(list, any("h3")) {
		return false
	}
	if more, ok := item["xhttp-opts"].(map[string]any); ok && more["download-settings"] != nil {
		return false // it would open a second connection of its own
	}
	if item["shadow-tls-opts"] != nil {
		return shadowProtected(item, own)
	}
	switch text("type") {
	case "trojan", "anytls":
		return true
	// The core insists on TLS for a Reality key and leaves an empty one out, so the key alone says nothing.
	case "vless":
		return is("tls") || text("encryption") != "" && text("encryption") != "none"
	case "vmess":
		return is("tls") || own && slices.Contains([]string{"auto", "aes-128-gcm", "chacha20-poly1305"}, cipher)
	case "ss":
		return own && slices.Contains([]string{"aes-128-gcm", "aes-192-gcm", "aes-256-gcm", "chacha20-ietf-poly1305",
			"xchacha20-ietf-poly1305", "2022-blake3-aes-128-gcm", "2022-blake3-aes-256-gcm", "2022-blake3-chacha20-poly1305"}, cipher)
	case "socks5", "http":
		return is("tls")
	}
	return false // the others are made of datagrams
}

// strict is the second server as the core gets it: its certificate counts, or the server in front could pretend to be it.
func strict(item map[string]any) map[string]any {
	item = maps.Clone(item)
	if item["skip-cert-verify"] != nil {
		item["skip-cert-verify"] = false
	}
	for _, key := range []string{"ip-version", "tfo", "mptcp"} {
		delete(item, key)
	}
	if item["type"] == "socks5" || item["type"] == "ss" && item["udp-over-tcp"] != true {
		item["udp"] = false // they would go beside the encrypted connection, and the first server would read them
	}
	return item
}

// ---- Who belongs together ----

// Companies that open the encryption for the servers behind them, so the same one would see both halves.
// https://www.cloudflare.com/ips/ and https://api.fastly.com/public-ip-list
var frontRanges = ranges(`173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22 141.101.64.0/18 108.162.192.0/18
	190.93.240.0/20 188.114.96.0/20 197.234.240.0/22 198.41.128.0/17 162.158.0.0/15 104.16.0.0/13 104.24.0.0/14 172.64.0.0/13 131.0.72.0/22
	2400:cb00::/32 2606:4700::/32 2803:f800::/32 2405:b500::/32 2405:8100::/32 2a06:98c0::/29 2c0f:f248::/32`,
	`23.235.32.0/20 43.249.72.0/22 103.244.50.0/24 103.245.222.0/23 103.245.224.0/24 104.156.80.0/20 140.248.64.0/18 140.248.128.0/17
	146.75.0.0/17 151.101.0.0/16 157.52.64.0/18 167.82.0.0/17 167.82.128.0/20 172.111.64.0/18 185.31.16.0/22 199.27.72.0/21
	199.232.0.0/16 2a04:4e40::/32 2a04:4e42::/32`)

func ranges(companies ...string) (list [][]netip.Prefix) {
	for _, company := range companies {
		var own []netip.Prefix
		for _, text := range strings.Fields(company) {
			own = append(own, netip.MustParsePrefix(text))
		}
		list = append(list, own)
	}
	return
}

// near tells whether two addresses belong to one network, as far as the addresses alone can say it.
func near(a, b netip.Addr) bool {
	a, b = a.Unmap(), b.Unmap()
	if a == b {
		return true
	}
	size := 16
	if a.Is6() {
		size = 32
	}
	if first, err := a.Prefix(size); err == nil && first.Contains(b) {
		return true
	}
	for _, company := range frontRanges {
		of := func(ip netip.Addr) bool {
			return slices.ContainsFunc(company, func(p netip.Prefix) bool { return p.Contains(ip) })
		}
		if of(a) && of(b) {
			return true
		}
	}
	return false
}

var signature = regexp.MustCompile(`@[A-Za-z][A-Za-z0-9_]{3,}`)

// base is the part of a name that one owner registers. Where many share it, two servers are taken for one owner once
// too often, which costs nothing but a candidate.
func domainOf(host string) string {
	labels := strings.Split(strings.ToLower(strings.TrimSuffix(host, ".")), ".")
	keep := 2
	if len(labels) > 2 && len(labels[len(labels)-2]) <= 3 && len(labels[len(labels)-1]) == 2 {
		keep = 3
	}
	return strings.Join(labels[max(0, len(labels)-keep):], ".")
}

// marksOf collects names, accounts and the sign that the maker of a list puts into the labels.
func marksOf(item map[string]any, label string) (marks []string) {
	add := func(kind string, value any) {
		text, ok := value.(string)
		if !ok || text == "" {
			return
		}
		if kind == "name" {
			if _, err := netip.ParseAddr(text); err == nil || !strings.Contains(text, ".") {
				return
			}
			text = domainOf(text)
		}
		marks = append(marks, kind+" "+text)
	}
	add("name", item["server"])
	if item["reality-opts"] == nil && item["shadow-tls-opts"] == nil { // otherwise the name belongs to a cover site
		add("name", item["sni"])
		add("name", item["servername"])
	}
	if ws, ok := item["ws-opts"].(map[string]any); ok {
		if headers, ok := ws["headers"].(map[string]any); ok {
			for key, value := range headers {
				if strings.EqualFold(key, "host") {
					add("name", value)
				}
			}
		}
	}
	for _, key := range []string{"uuid", "password", "token", "private-key", "username"} {
		add("account", item[key])
	}
	for _, sign := range signature.FindAllString(label, -1) {
		add("sign", strings.ToLower(sign))
	}
	return
}

func halfOf(at int, item map[string]any, label string) *half {
	h := &half{at: at, item: item, marks: marksOf(item, label)}
	server, _ := item["server"].(string)
	if ip, err := netip.ParseAddr(server); err == nil {
		h.places = []netip.Addr{ip}
	}
	return h
}

// apart tells whether nothing known says that the two belong to one owner or stand in one country.
func apart(first, second *half) bool {
	if first.at == second.at || first.country != "" && first.country == second.country {
		return false
	}
	if slices.ContainsFunc(first.marks, func(mark string) bool { return slices.Contains(second.marks, mark) }) {
		return false
	}
	return !slices.ContainsFunc(first.places, func(a netip.Addr) bool {
		return slices.ContainsFunc(second.places, func(b netip.Addr) bool { return near(a, b) })
	})
}

// ---- The phone never talks to the second server ----

var errEnclosed = errors.New("only the first server is contacted from here")

// enclosure refuses every socket and every question about a name that would lead from here to a second server.
type enclosure struct {
	names     map[string]bool
	addresses map[netip.Addr]bool
	refused   atomic.Int32
}

var enclosed atomic.Pointer[enclosure]

// enclose begins before the first connection of this process.
func enclose(seconds []map[string]any) {
	e := &enclosure{names: map[string]bool{}, addresses: map[netip.Addr]bool{}}
	for _, item := range seconds {
		server, _ := item["server"].(string)
		if ip, err := netip.ParseAddr(server); err == nil {
			e.addresses[ip.Unmap()] = true
		} else {
			e.names[strings.ToLower(strings.TrimSuffix(server, "."))] = true
		}
	}
	enclosed.Store(e)
	next := dialer.DefaultSocketHook
	dialer.DefaultSocketHook = func(network, address string, raw syscall.RawConn) error {
		if to, err := netip.ParseAddrPort(address); err == nil && e.addresses[to.Addr().Unmap().WithZone("")] {
			e.refused.Add(1)
			return errEnclosed
		}
		if next != nil {
			return next(network, address, raw)
		}
		return nil
	}
}

// secret tells that nobody may be asked about this name from here.
func secret(host string) bool {
	e := enclosed.Load()
	if e == nil || !e.names[strings.ToLower(strings.TrimSuffix(host, "."))] {
		return false
	}
	e.refused.Add(1)
	return true
}

// ---- Pairs in a session ----

// services are the encrypted resolvers for the names that this phone needs itself, other addresses of them, and those that
// a server asks for the sites.
func (r openRequest) services() (near, twin, far []string) {
	if r.Double == nil {
		return secureDNS, twinDNS, secureDNS
	}
	return pairNear, pairTwin, pairFar
}

// stayApart changes the questions of this process about the network. A pair asks at Cloudflare and Google, and whoever
// hears from the phone in the same seconds could join its address with that of the second server. So the phone itself
// asks others: Quad9 answers every kind of question, and none of the names stands behind those two companies.
func stayApart() {
	controlSites = []string{"www.wikipedia.org", "github.com", "www.debian.org", "9.9.9.9", "149.112.112.112"}
	quietSites = []string{"www.debian.org", "www.openstreetmap.org", "9.9.9.9"}
	largeSites = []string{"www.microsoft.com", "www.apple.com"}
	services = []service{{"9.9.9.9", "dns.quad9.net"}, {"149.112.112.112", "dns.quad9.net"}}
	services6 = []service{{"2620:fe::fe", "dns.quad9.net"}, {"2620:fe::9", "dns.quad9.net"}}
	secureDNS, twinDNS = pairNear, pairTwin
}

// paired makes a session of nothing but pairs, and closes the direct way to their second servers.
func (r openRequest) paired() openRequest {
	if r.Sealed {
		if r.Double == nil {
			r.Double = &quest{Sealed: true}
		} else {
			r.Double.Sealed = true
		}
	}
	if r.Double == nil {
		return r
	}
	var seconds []map[string]any
	for _, node := range r.Nodes {
		if node[before] != nil {
			seconds = append(seconds, node)
		}
	}
	enclose(seconds)
	r.Everything = true // even a saved choice from before Double must not let ordinary sites out directly
	if r.Prefer == 0 && r.Pick >= 0 {
		r.Prefer = r.Pick + 1
	}
	r.Pick, r.Spare = -1, nil // the others are the reserve
	return r
}

// outer cleans a node, and the one in front of it when it has one.
func (r openRequest) outer(raw map[string]any, at int) (map[string]any, error) {
	name := strconv.Itoa(at)
	front, chained := raw[before].(map[string]any)
	if !chained {
		if r.Double != nil || r.Sealed || raw[before] != nil {
			return nil, errNode // a single server never takes the place of two
		}
		return clean(raw, "n"+name)
	}
	rest := maps.Clone(raw)
	delete(rest, before)
	item, err := clean(rest, "n"+name)
	if err != nil {
		return nil, err
	}
	first, err := clean(front, "v"+name)
	if err != nil || !apart(halfOf(0, first, ""), halfOf(1, item, "")) {
		return nil, errNode
	}
	if r.isSealed() {
		dnsList, _ := item["dns"].([]any)
		remoteDNS, _ := item["remote-dns-resolve"].(bool)
		if item["type"] != "wireguard" || !remoteDNS || len(dnsList) == 0 {
			return nil, errNode
		}
		item = strict(item)
		item[before] = first
		return item, nil
	}
	// The search has seen more than this, but a pair may also come from a file or from an earlier version.
	if !sealed(item, r.Double != nil && slices.Contains(r.Double.Own, at)) {
		return nil, errNode
	}
	item = strict(item)
	item[before] = first
	return item, nil
}

// outbounds are the entries of the profile for one node.
func outbounds(item map[string]any) []any {
	first, chained := item[before].(map[string]any)
	if !chained {
		return []any{item}
	}
	second := maps.Clone(item)
	delete(second, before)
	second["dialer-proxy"] = first["name"]
	return []any{first, second}
}

// pairedProxy is a pair without a running core.
type pairedProxy struct {
	C.Proxy
	first C.Proxy
}

func (p pairedProxy) Close() error { return errors.Join(p.Proxy.Close(), p.first.Close()) }

func outboundOf(item map[string]any) (C.Proxy, error) {
	front, chained := item[before].(map[string]any)
	if !chained {
		return adapter.ParseProxy(item)
	}
	first, err := adapter.ParseProxy(front)
	if err != nil {
		return nil, err
	}
	if first.Type() == C.WireGuard {
		first = woken{first}
	}
	if item["type"] == "wireguard" && !first.SupportUDP() {
		first.Close()
		return nil, errNode
	}
	second, err := linked(first, item)
	if err != nil {
		first.Close()
		return nil, err
	}
	if second.Type() == C.WireGuard {
		second = woken{second}
	}
	return pairedProxy{second, first}, nil
}

func linked(first C.ProxyAdapter, item map[string]any) (C.Proxy, error) {
	second := maps.Clone(item)
	delete(second, before)
	return adapter.ParseProxy(second, adapter.WithDialerForAPI(proxydialer.New(first, false)))
}

// ---- The search for pairs ----

// answering tells at once about a first server that answers. The survey itself only reports now and then.
type answering struct {
	C.Proxy
	busy *atomic.Int32
	then func()
}

func (a answering) URLTest(ctx context.Context, address string, expected utils.IntRanges[uint16]) (uint16, error) {
	delay, err := a.Proxy.URLTest(ctx, address, expected)
	if err == nil && delay > 0 {
		a.busy.Add(1)
		go func() { defer a.busy.Add(-1); a.then() }()
	}
	return delay, err
}

type search struct {
	openRequest
	ctx     context.Context
	mu      sync.Mutex
	seconds []*half
	tried   map[[2]int]bool
	tries   map[int]int // of a second server, whoever was in front of it
	taken   map[int]bool
	rows    []tested
	here    chan *exit // what sites see without a server. Nil when that way is closed or nobody has to be asked
	found   chan couple
}

func (s *search) note(at, delay int) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if place := slices.IndexFunc(s.rows, func(row tested) bool { return row.at == at }); place < 0 {
		s.rows = append(s.rows, tested{at: at, delay: delay})
	} else if delay > 0 {
		s.rows[place].delay = delay
	}
}

// next chooses the second server to try behind this first one: the least tried of those that fit, in the given order.
func (s *search) next(first *half) (best *half) {
	s.mu.Lock()
	defer s.mu.Unlock()
	for _, second := range s.seconds {
		if s.taken[second.at] || s.tried[[2]int{first.at, second.at}] || best != nil && s.tries[second.at] >= s.tries[best.at] || !apart(first, second) {
			continue
		}
		best = second
	}
	if best != nil {
		s.tried[[2]int{first.at, best.at}] = true
		s.tries[best.at]++
	}
	return
}

// self keeps the answer for the next one who asks.
func (s *search) self() *exit {
	found := <-s.here
	s.here <- found
	return found
}

// stands finds the address of a first server that is given by its name. This phone has just asked for the name to get
// there. Without the address nobody could say that one company does not open the encryption of both servers.
func (h *half) stands(ctx context.Context) bool {
	if len(h.places) == 0 {
		server, _ := h.item["server"].(string)
		h.places, _ = resolver.ProxyServerHostResolver.LookupIP(ctx, server)
	}
	return len(h.places) > 0
}

// place notes what sites see behind a half. Without an answer nobody could say who it is and where.
func (s *search) place(h *half, dial dialing) bool {
	found := seen(dial)
	if found == nil {
		found = seen(dial)
	}
	if found == nil || found.Country == "" || found.Country == "XX" || found.Country == "T1" {
		return false
	}
	if here := s.self(); here != nil && here.Address == found.Address {
		return false // a server at home. The next one, or the sites, would see the address of the phone
	}
	ip, _ := netip.ParseAddr(found.Address)
	h.country, h.places = found.Country, append(slices.Clone(h.places), ip)
	return true
}

func doubleConcurrency(light bool) (firsts, per int) {
	if light {
		return 2, 4
	}
	return maxFirst, perFirst
}

// carry tests second servers through one first server until there are enough pairs or this one leads nowhere.
func (s *search) carry(first *half) {
	var lanes sync.WaitGroup
	var vain atomic.Int32
	_, per := doubleConcurrency(s.Light)
	for range per {
		lanes.Go(func() {
			for s.ctx.Err() == nil && vain.Load() < fruitless {
				second := s.next(first)
				if second == nil {
					return
				}
				vain.Add(1)
				if pair, delay := s.try(first, second); pair != nil {
					vain.Store(0)
					select {
					case s.found <- *pair:
					case <-s.ctx.Done():
					}
				} else {
					s.note(second.at, delay)
				}
			}
		})
	}
	lanes.Wait()
}

func (s *search) try(first, second *half) (*couple, int) {
	proxy, err := linked(first.proxy, second.item)
	if err != nil {
		return nil, 0
	}
	defer proxy.Close()
	delay, _ := measure(s.ctx, pairTime, proxy, testURL)
	if delay == 0 {
		return nil, 0
	}
	last := *second
	known := false
	var questions sync.WaitGroup
	questions.Go(func() { known = s.place(&last, via(proxy)) })
	server, _ := second.item["server"].(string)
	var addresses []netip.Addr
	unknown := len(second.places) == 0
	if unknown {
		questions.Go(func() {
			for _, service := range pairFar {
				if addresses = whereabouts(via(first.proxy), service, server); len(addresses) > 0 {
					return
				}
			}
		})
	}
	times := make([]time.Duration, len(siteURLs))
	for i, address := range siteURLs {
		questions.Go(func() { times[i] = carried(via(proxy), address, pairTime) })
	}
	questions.Wait()
	var whole time.Duration
	for _, elapsed := range times {
		if elapsed > 0 && (whole == 0 || elapsed < whole) {
			whole = elapsed
		}
	}
	last.places = append(last.places, addresses...)
	if unknown && len(addresses) == 0 || !known || whole == 0 || !apart(first, &last) || s.Double.To != "" && s.Double.To != last.country {
		return nil, 0
	}
	if s.Hide && slices.Contains(s.Double.Own, second.at) && s.self() == nil && !slices.Contains(s.Sure, second.at) {
		return nil, 0 // it may stand where the phone is, and nobody can tell
	}
	if (len(s.Services) > 0 || s.Proof) && !s.serves(consult(via(proxy))) {
		return nil, 0 // the wish of the person counts for two servers as for one
	}
	pair := couple{First: first.at, Second: second.at, MS: delay, From: first.country, To: last.country, whole: whole}
	if s.Task != "" {
		pair.measureTask(s.ctx, proxy, s.Task, s.TaskMetered)
	}
	return &pair, delay
}

// carried times up to 40 KiB of a real page. A quick 204 and outgoing padding say nothing about download speed.
func carried(dial dialing, address string, wait time.Duration) time.Duration {
	began := time.Now()
	stream, m, target := reach(dial, address, wait)
	if stream == nil {
		return 0
	}
	defer m.Close()
	m.expect(wait)
	if _, err := io.WriteString(stream, head("GET", target.RequestURI(), target.Host, "")); err != nil {
		return 0
	}
	reply, err := http.ReadResponse(bufio.NewReader(io.LimitReader(stream, enough+(32<<10))), nil)
	if err != nil || reply.StatusCode != http.StatusOK {
		return 0
	}
	n, err := io.CopyN(io.Discard, reply.Body, enough)
	if err == io.EOF && n > 0 {
		return 6 * wait // a complete short page comes after every measured download
	}
	if err != nil {
		return 0
	}
	return time.Since(began)
}

// whereabouts finds the address of a second server through the first one, so nobody hears from the phone about it.
func whereabouts(dial dialing, service, host string) (list []netip.Addr) {
	// Either family can reveal that the two servers share a network. Neither lookup may use the phone's resolver.
	v6 := make(chan []netip.Addr, 1)
	go func() { v6 <- askFamily(dial, service, host, dns.TypeAAAA) }()
	return append(askFamily(dial, service, host, dns.TypeA), (<-v6)...)
}

func askFamily(dial dialing, service, host string, kind uint16) (list []netip.Addr) {
	q := new(dns.Msg).SetQuestion(dns.Fqdn(host), kind)
	q.Id = 0
	packed, err := q.Pack()
	if err != nil {
		return
	}
	stream, m, target := reach(dial, service+"?dns="+base64.RawURLEncoding.EncodeToString(packed), nodeTimeout)
	if stream == nil {
		return
	}
	defer m.Close()
	m.SetDeadline(time.Now().Add(nodeTimeout))
	request, err := http.NewRequest(http.MethodGet, target.String(), nil)
	if err != nil {
		return
	}
	request.Header.Set("Accept", "application/dns-message")
	if request.Write(stream) != nil {
		return
	}
	reply, err := http.ReadResponse(bufio.NewReader(io.LimitReader(stream, 16<<10)), request)
	if err != nil || reply.StatusCode != http.StatusOK {
		return
	}
	body, _ := io.ReadAll(io.LimitReader(reply.Body, 8<<10))
	answer := new(dns.Msg)
	if answer.Unpack(body) != nil {
		return
	}
	for _, record := range answer.Answer {
		switch a := record.(type) {
		case *dns.A:
			if ip, ok := netip.AddrFromSlice(a.A.To4()); ok && kind == dns.TypeA {
				list = append(list, ip)
			}
		case *dns.AAAA:
			if ip, ok := netip.AddrFromSlice(a.AAAA); ok && kind == dns.TypeAAAA {
				list = append(list, ip.Unmap())
			}
		}
	}
	return
}

// halves cleans the servers of a quest. A position in both lists comes first only, because the phone talks to it.
func (r openRequest) halves() (first, second []*half, refused [][2]int) {
	build := func(at int, later bool) *half {
		if at < 0 || at >= len(r.Nodes) || r.Nodes[at][before] != nil {
			return nil
		}
		item, err := clean(r.Nodes[at], "n"+strconv.Itoa(at))
		own := slices.Contains(r.Double.Own, at)
		if err != nil || later && !sealed(item, own) || !later && r.CheckedOnly && r.unverified(at, item) {
			refused = append(refused, [2]int{at, -1})
			return nil
		}
		label, _ := r.Nodes[at]["name"].(string)
		h := halfOf(at, item, label)
		h.own = own
		if later {
			h.item = strict(item)
			return h
		}
		if h.proxy, err = adapter.ParseProxy(item); err != nil {
			refused = append(refused, [2]int{at, -1})
			return nil
		}
		if h.proxy.Type() == C.WireGuard {
			h.proxy = woken{h.proxy}
		}
		return h
	}
	used := map[int]bool{}
	for turn, list := range [][]int{r.Double.Entries, r.Double.Exits} {
		for _, at := range list {
			if used[at] {
				continue
			}
			used[at] = true
			if h := build(at, turn == 1); h != nil && turn == 0 {
				first = append(first, h)
			} else if h != nil {
				second = append(second, h)
			}
		}
	}
	return
}

// seek answers a check with a quest. It tests first servers directly and second ones only through them.
func (r openRequest) seek(conn io.Writer) {
	if r.Double.Warp != nil {
		r.seekSealed(conn)
		return
	}
	first, second, refused := r.halves()
	items := make([]map[string]any, len(second))
	for i, h := range second {
		items[i] = h.item
	}
	enclose(items)
	ctx, stop := context.WithTimeout(context.Background(), questEnd)
	defer stop()
	s := &search{openRequest: r, ctx: ctx, seconds: second, tried: map[[2]int]bool{}, tries: map[int]int{}, taken: map[int]bool{},
		here: make(chan *exit, 1), found: make(chan couple)}
	if len(r.Double.Own) == 0 {
		s.here <- nil // nobody but the person has a server where this phone is, and whoever is asked would know both ends
	} else {
		go func() {
			if here := myself("", false); len(here) > 0 {
				s.here <- here[0]
			} else {
				s.here <- nil
			}
		}()
	}
	proxies, ready, asking := map[int]C.Proxy{}, make(chan *half, len(first)+1), new(atomic.Int32)
	order := make([]int, 0, len(first))
	for _, h := range first {
		order = append(order, h.at)
		proxies[h.at] = answering{h.proxy, asking, func() {
			if h.stands(ctx) && s.place(h, via(h.proxy)) && (r.Double.From == "" || r.Double.From == h.country) {
				ready <- h
			}
		}}
		defer h.proxy.Close()
	}
	speed := pace{parallel, 2 * parallel, nodeTimeout}
	if r.Slow {
		speed.lanes, speed.most = patient().lanes, patient().most
	}
	surveyed := make(chan struct{})
	go func() {
		defer close(surveyed)
		told := map[int]bool{}
		tell := func(rows []tested) {
			for _, row := range rows {
				if !told[row.at] {
					told[row.at] = true
					s.note(row.at, row.delay)
				}
			}
		}
		// The nearest ones answer first, and that is the order in which they are used.
		tell(inOrder(ctx, speed, proxies, order, tell))
	}()
	var pairs []couple
	send := func() error {
		s.mu.Lock()
		view := report{Now: -1, Rows: slices.Clone(refused), Slow: r.Slow}
		for _, row := range s.rows {
			view.Rows = append(view.Rows, [2]int{row.at, row.delay})
		}
		s.mu.Unlock()
		chosen, matched := chosenPairsForTask(pairs, r.Task, r.TaskMetered)
		view.Pairs = chosen
		if r.Task != "" && len(pairs) > 0 && !matched {
			view.TaskMissed = true
		}
		return view.send(conn)
	}
	tick := time.NewTicker(500 * time.Millisecond)
	defer tick.Stop()
	var enough <-chan time.Time
	firsts, _ := doubleConcurrency(r.Light)
	idle, running, waiting := make(chan struct{}, firsts+1), 0, []*half{}
	begin := func() {
		for running < firsts && len(waiting) > 0 {
			h := waiting[0]
			waiting = waiting[1:]
			running++
			go func() { s.carry(h); idle <- struct{}{} }()
		}
	}
	over := false
	for !over {
		select {
		case h := <-ready:
			waiting = append(waiting, h)
			begin()
		case <-idle:
			running--
			begin()
		case pair := <-s.found:
			s.mu.Lock()
			fresh := !s.taken[pair.Second]
			// One server of the person may stand behind several first ones, or the reserve would be empty.
			s.taken[pair.Second] = !slices.Contains(r.Double.Own, pair.Second)
			s.mu.Unlock()
			if fresh {
				s.note(pair.Second, pair.MS)
				pairs = append(pairs, pair)
				if len(pairs) == 1 {
					enough = time.After(settling)
				}
				over = send() != nil || len(pairs) >= 2*maxPairs
			}
		case <-enough:
			over = true
		case <-tick.C:
			over = send() != nil
			select {
			case <-surveyed:
				// The order matters: whoever has told where it stands is in the queue by then.
				over = over || asking.Load() == 0 && len(ready) == 0 && len(waiting) == 0 && running == 0
			default:
			}
		case <-ctx.Done():
			over = true
		}
		if len(second) == 0 || len(first) == 0 {
			over = true
		}
	}
	stop()
	if send() == nil {
		_, _ = conn.Write([]byte{map[bool]byte{true: '+', false: '!'}[len(pairs) > 0]})
	}
}

// inOrder is a survey in the given order instead of that of the positions.
func inOrder(ctx context.Context, speed pace, proxies map[int]C.Proxy, order []int, progress func([]tested)) []tested {
	renamed := map[int]C.Proxy{}
	for place, at := range order {
		renamed[place] = proxies[at]
	}
	back := func(rows []tested) []tested {
		rows = slices.Clone(rows)
		for i := range rows {
			rows[i].at = order[rows[i].at]
		}
		return rows
	}
	return back(surveyed(ctx, speed, renamed, func(int) string { return testURL }, 0, func(rows []tested) { progress(back(rows)) }))
}

// chosenPairs are the best ones, each with a first server of its own where that is possible: when one dies, it takes
// along only one pair. An answer says little about the speed, so the time of a longer download comes first.
func chosenPairs(found []couple) []couple {
	rest := slices.Clone(found)
	slices.SortStableFunc(rest, func(a, b couple) int {
		if c := cmp.Compare(a.whole, b.whole); c != 0 {
			return c
		}
		da, db := a.MS, b.MS
		if a.unverified {
			da += 300
		}
		if b.unverified {
			db += 300
		}
		if c := cmp.Compare(da, db); c != 0 {
			return c
		}
		if a.unverified != b.unverified {
			if a.unverified {
				return 1
			}
			return -1
		}
		return cmp.Compare(a.MS, b.MS)
	})
	var list, later []couple
	for _, pair := range rest {
		if slices.ContainsFunc(list, func(other couple) bool { return other.First == pair.First }) {
			later = append(later, pair)
		} else {
			list = append(list, pair)
		}
	}
	list = append(list, later...)
	return list[:min(maxPairs, len(list))]
}

// seekSealed finds UDP-capable first servers that reach Cloudflare WARP cleanly and pass a warp=on trace proof.
func (r openRequest) seekSealed(conn io.Writer) {
	acct := r.Double.Warp
	if acct == nil || !acct.valid() {
		_, _ = conn.Write([]byte{'!'})
		return
	}
	var first []*half
	var refused [][2]int
	used := map[int]bool{}
	for _, at := range r.Double.Entries {
		if used[at] || at < 0 || at >= len(r.Nodes) || r.Nodes[at][before] != nil {
			continue
		}
		used[at] = true
		item, err := clean(r.Nodes[at], "n"+strconv.Itoa(at))
		if err != nil || r.CheckedOnly && r.unverified(at, item) {
			refused = append(refused, [2]int{at, -1})
			continue
		}
		label, _ := r.Nodes[at]["name"].(string)
		h := halfOf(at, item, label)
		h.own = slices.Contains(r.Double.Own, at)
		h.proxy, err = adapter.ParseProxy(item)
		if err != nil || !h.proxy.SupportUDP() {
			if h.proxy != nil {
				h.proxy.Close()
			}
			refused = append(refused, [2]int{at, -1})
			continue
		}
		if h.proxy.Type() == C.WireGuard {
			h.proxy = woken{h.proxy}
		}
		first = append(first, h)
	}
	places := acct.sealedPlaces(r.Double.Good, 8)
	enclosedItems := make([]map[string]any, len(places))
	for i, place := range places {
		enclosedItems[i] = map[string]any{"server": place.Addr().String()}
	}
	enclose(enclosedItems)
	if len(first) == 0 || len(places) == 0 {
		view := report{Now: -1, Rows: slices.Clone(refused), Slow: r.Slow}
		if view.send(conn) == nil {
			_, _ = conn.Write([]byte{'!'})
		}
		return
	}
	ctx, stop := context.WithTimeout(context.Background(), questEnd)
	defer stop()
	s := &search{
		openRequest: r,
		ctx:         ctx,
		tried:       map[[2]int]bool{},
		tries:       map[int]int{},
		taken:       map[int]bool{},
		here:        make(chan *exit, 1),
		found:       make(chan couple),
	}
	s.here <- nil // never contact Cloudflare directly during a sealed search
	isCloudflare := func(ips []netip.Addr) bool {
		return slices.ContainsFunc(ips, func(ip netip.Addr) bool {
			ip = ip.Unmap()
			return slices.ContainsFunc(frontRanges[0], func(p netip.Prefix) bool { return p.Contains(ip) })
		})
	}
	proxies, ready, asking := map[int]C.Proxy{}, make(chan *half, len(first)+1), new(atomic.Int32)
	order := make([]int, 0, len(first))
	for _, h := range first {
		order = append(order, h.at)
		proxies[h.at] = answering{h.proxy, asking, func() {
			if h.stands(ctx) && !isCloudflare(h.places) && s.place(h, via(h.proxy)) && !isCloudflare(h.places) && (r.Double.From == "" || r.Double.From == h.country) {
				ready <- h
			}
		}}
		defer h.proxy.Close()
	}
	speed := pace{parallel, 2 * parallel, nodeTimeout}
	if r.Slow {
		speed.lanes, speed.most = patient().lanes, patient().most
	}
	surveyed := make(chan struct{})
	go func() {
		defer close(surveyed)
		told := map[int]bool{}
		tell := func(rows []tested) {
			for _, row := range rows {
				if !told[row.at] {
					told[row.at] = true
					s.note(row.at, row.delay)
				}
			}
		}
		tell(inOrder(ctx, speed, proxies, order, tell))
	}()
	trySealed := func(h *half) *couple {
		var chosenPlace netip.AddrPort
		for i, place := range places {
			if ctx.Err() != nil {
				return nil
			}
			if i > 0 {
				time.Sleep(warpPause)
			}
			if acct.shakeVia(ctx, h.proxy, place) {
				chosenPlace = place
				break
			}
		}
		if !chosenPlace.IsValid() {
			return nil
		}
		// Keep a 25 ms gap after any WireGuard handshake (both after shakeVia and after proxy use)
		// because WireGuard rate-limits handshakes per peer (20 ms) and our probe rounds TAI64N down (~16.8 ms).
		cool := func() bool {
			select {
			case <-time.After(25 * time.Millisecond):
				return true
			case <-ctx.Done():
				return false
			}
		}
		defer cool()
		if !cool() {
			return nil
		}
		mtu := sealedMTU(h.item)
		buildInner := func(m int) (map[string]any, C.Proxy) {
			raw := acct.sealedNode(chosenPlace, m)
			encoded, err := json.Marshal(raw)
			if err != nil {
				return nil, nil
			}
			var decoded map[string]any
			if json.Unmarshal(encoded, &decoded) != nil {
				return nil, nil
			}
			item, err := clean(decoded, "n0")
			if err != nil {
				return nil, nil
			}
			if !apart(h, &half{at: -1, item: item, places: []netip.Addr{chosenPlace.Addr()}}) {
				return nil, nil
			}
			p, err := linked(h.proxy, item)
			if err != nil {
				return nil, nil
			}
			return decoded, woken{p}
		}
		warpRaw, proxy := buildInner(mtu)
		if proxy == nil {
			return nil
		}
		delay, _ := measure(ctx, pairTime, proxy, testURL)
		if delay == 0 {
			proxy.Close()
			return nil
		}
		found := seenTrace(via(proxy), traceURL, true)
		if found == nil {
			found = seenTrace(via(proxy), traceTwin, true)
		}
		if found == nil || !found.Warp || found.Country == "" || found.Country == "XX" || found.Country == "T1" {
			proxy.Close()
			return nil
		}
		exitIP, err := netip.ParseAddr(found.Address)
		if err != nil || slices.ContainsFunc(h.places, func(p netip.Addr) bool { return p.Unmap() == exitIP.Unmap() }) {
			proxy.Close()
			return nil
		}
		if r.Double.To != "" && r.Double.To != found.Country {
			proxy.Close()
			return nil
		}
		measureWhole := func(p C.Proxy) time.Duration {
			times := make([]time.Duration, len(siteURLs))
			var wg sync.WaitGroup
			for i, addr := range siteURLs {
				wg.Go(func() { times[i] = carried(via(p), addr, pairTime) })
			}
			wg.Wait()
			var best time.Duration
			for _, elapsed := range times {
				if elapsed > 0 && (best == 0 || elapsed < best) {
					best = elapsed
				}
			}
			return best
		}
		whole := measureWhole(proxy)
		if whole == 0 && mtu > 1120 {
			proxy.Close()
			warpRaw, proxy = buildInner(1120)
			if proxy == nil {
				return nil
			}
			whole = measureWhole(proxy)
		}
		if whole == 0 {
			proxy.Close()
			return nil
		}
		if (len(s.Services) > 0 || s.Proof) && !s.serves(consult(via(proxy))) {
			proxy.Close()
			return nil
		}
		pair := couple{
			First:      h.at,
			Second:     -1,
			MS:         delay,
			From:       h.country,
			To:         found.Country,
			Node:       warpRaw,
			whole:      whole,
			unverified: r.unverified(h.at, h.item),
		}
		if s.Task != "" {
			pair.measureTask(ctx, proxy, s.Task, s.TaskMetered)
		}
		proxy.Close()
		return &pair
	}
	var pairs []couple
	send := func() error {
		s.mu.Lock()
		view := report{Now: -1, Rows: slices.Clone(refused), Slow: r.Slow}
		for _, row := range s.rows {
			view.Rows = append(view.Rows, [2]int{row.at, row.delay})
		}
		s.mu.Unlock()
		chosen, matched := chosenPairsForTask(pairs, r.Task, r.TaskMetered)
		view.Pairs = chosen
		if r.Task != "" && len(pairs) > 0 && !matched {
			view.TaskMissed = true
		}
		return view.send(conn)
	}
	tick := time.NewTicker(500 * time.Millisecond)
	defer tick.Stop()
	var enough <-chan time.Time
	idle, running, waiting := make(chan struct{}, maxFirst+1), 0, []*half{}
	begin := func() {
		// One at a time: a WireGuard server answers only the last endpoint seen for a given device key.
		for running < 1 && len(waiting) > 0 {
			h := waiting[0]
			waiting = waiting[1:]
			running++
			go func() {
				defer func() { idle <- struct{}{} }()
				if pair := trySealed(h); pair != nil {
					select {
					case s.found <- *pair:
					case <-ctx.Done():
					}
				}
			}()
		}
	}
	over := false
	for !over {
		select {
		case h := <-ready:
			waiting = append(waiting, h)
			begin()
		case <-idle:
			running--
			begin()
		case pair := <-s.found:
			pairs = append(pairs, pair)
			if len(pairs) == 1 {
				enough = time.After(settling)
			}
			over = send() != nil || len(pairs) >= 2*maxPairs
		case <-enough:
			over = true
		case <-tick.C:
			over = send() != nil
			select {
			case <-surveyed:
				over = over || asking.Load() == 0 && len(ready) == 0 && len(waiting) == 0 && running == 0
			default:
			}
		case <-ctx.Done():
			over = true
		}
	}
	stop()
	if send() == nil {
		_, _ = conn.Write([]byte{map[bool]byte{true: '+', false: '!'}[len(pairs) > 0]})
	}
}
