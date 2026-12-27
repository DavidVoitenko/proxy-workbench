// SPDX-License-Identifier: GPL-3.0-only
// Free HTTP and SOCKS5 proxies of public lists, found while the person looks at the page. A proxy counts only after a page
// with a checked certificate has come through it twice, with a pause between. Nothing here goes on without the page: the app
// ends this process when it is left.

package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/netip"
	"net/url"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/transport/socks5"
)

const (
	proxyLanes = 38 // connections at the same time. The app may check one proxy again beside a search
	proxyHands = 34 // of them for the checks, the others belong to the lists
	proxyMost  = 30 // found proxies end a search
	deadPorts  = 3  // of one address without an answer, and the others of that address are left out
	maxOffers  = 20000
)

// Variables only for the loopback tests.
var (
	proxyConnect = 3 * time.Second // the proxy itself has to answer
	proxyTime    = 7 * time.Second // and a page has to come
	proxyPause   = 5 * time.Second // before the second page
	proxyGlobal  = public
	// The same page under a name, for the networks that close the address of traceURL.
	proxyTrace = "https://www.cloudflare.com/cdn-cgi/trace"
	// Some proxies leave the usual test pages alone and forge the certificates of other sites. These are asked as well.
	proxySites = []string{"www.wikipedia.org", "www.mozilla.org", "github.com", "store.steampowered.com"}
)

func proxyConcurrency(light bool) (lanes, hands int) {
	if light {
		return 16, 12
	}
	return proxyLanes, proxyHands
}

// proxyTask searches the lists, or looks at one address again.
type proxyTask struct {
	Check   string // such as socks5://192.0.2.1:1080, and then nothing else counts
	Lists   []proxyList
	Country string   // two letters. Only sites decide where a proxy is, the lists only tell where to look first
	Kind    string   // http, socks5 or empty for both
	Skip    []string // addresses that this phone has asked a moment ago: "find more" goes on behind them
	Want    int
	Wait    int  // seconds for everything
	Only    bool // through the first server that answers: sites must never see the address of this phone, and so strangers must not
	Light   bool // reduce concurrent checks on weak phones or metered mobile data
}

type proxyList struct {
	Addresses []string // https, the same list
	Kind      string   // of an address without a word about it
}

// proxyFound is told after both pages.
type proxyFound struct {
	Kind    string `json:"kind"`
	Address string `json:"address"` // of the proxy, with its port
	Country string `json:"country"` // that a site has seen, or empty
	Exit    string `json:"exit"`    // the address that a site has seen, or empty
	Ms      int    `json:"ms"`      // until the first page began to come
}

// proxyNews tells how far the search is.
type proxyNews struct {
	Lists     int          `json:"lists"`
	Addresses int          `json:"addresses"`
	Checked   int          `json:"checked"`
	Found     []proxyFound `json:"found"` // since the last news
	Dead      []string     `json:"dead"`  // the same for those that did not open both pages
}

// proxyEnd is the answer to the question.
type proxyEnd struct {
	Lists int    `json:"lists"`
	Total int    `json:"total"` // proxies that work
	Why   string `json:"why"`   // enough, all, time, no_lists or no_server
}

// ---- Reading a list ----

// offer is what one list says about one proxy.
type offer struct {
	at            netip.AddrPort
	kind, country string
}

var (
	proxyLine = regexp.MustCompile(`(?:\b([A-Za-z0-9]+)://)?\b((?:\d{1,3}\.){3}\d{1,3}):(\d{1,5})\b`)
	proxyKind = map[string]string{"http": "http", "https": "http", "http(s)": "http", "socks5": "socks5", "socks5h": "socks5", "socks5a": "socks5",
		"socks4": "socks4", "socks4a": "socks4"}
)

func offerOf(address, port, kind, country string) (offer, bool) {
	ip, err := netip.ParseAddr(address)
	number, wrong := strconv.ParseUint(port, 10, 16)
	if err != nil || wrong != nil || number == 0 || !proxyGlobal(ip) || kind == "socks4" {
		return offer{}, false
	}
	if len(country) != 2 || strings.Trim(country, "ABCDEFGHIJKLMNOPQRSTUVWXYZ") != "" {
		country = ""
	}
	return offer{netip.AddrPortFrom(ip, uint16(number)), kind, country}, true
}

// offersIn reads lines, tables of a page and JSON. An address with a login beside it is somebody's own and is left out.
func offersIn(body []byte, kind string) []offer {
	body = bytes.TrimPrefix(bytes.TrimSpace(body), []byte("\xef\xbb\xbf"))
	if len(body) > 0 && (body[0] == '{' || body[0] == '[') {
		var document any
		if json.Unmarshal(body, &document) == nil {
			return offersOf(document, kind, 0)
		}
	}
	return offersOn(string(body), kind)
}

func offersOn(text, kind string) (found []offer) {
	for line := range strings.Lines(text) {
		for _, at := range proxyLine.FindAllStringSubmatchIndex(line, -1) {
			before, after := line[:at[0]], line[at[1]:]
			if strings.HasSuffix(before, "@") || strings.HasSuffix(before, ".") || strings.HasPrefix(after, "@") ||
				strings.HasPrefix(after, ":") && strings.Contains(after[1:], ":") {
				continue
			}
			own := kind
			if at[2] >= 0 {
				named, known := proxyKind[strings.ToLower(line[at[2]:at[3]])]
				if own = named; !known {
					own = kind
				}
			}
			if row, ok := offerOf(line[at[4]:at[5]], line[at[6]:at[7]], own, ""); ok {
				found = append(found, row)
			}
		}
	}
	return
}

// offersOf walks JSON: records with an address and a port, and lines below the name of their kind.
func offersOf(value any, kind string, depth int) (found []offer) {
	if depth > 6 {
		return
	}
	switch v := value.(type) {
	case string:
		return offersOn(v, kind)
	case []any:
		for _, item := range v {
			found = append(found, offersOf(item, kind, depth+1)...)
		}
	case map[string]any:
		text := func(names ...string) string {
			for _, name := range names {
				switch field := v[name].(type) {
				case string:
					if field != "" {
						return field
					}
				case float64:
					return strconv.FormatFloat(field, 'f', -1, 64)
				}
			}
			return ""
		}
		country := strings.ToUpper(text("country_code", "countryCode", "country"))
		kinds := []string{}
		for _, name := range []string{"protocol", "protocols", "type"} {
			words, _ := v[name].([]any)
			if word, ok := v[name].(string); ok {
				words = []any{word}
			}
			for _, word := range words {
				if known := proxyKind[strings.ToLower(fmt.Sprint(word))]; known != "" {
					kinds = append(kinds, known)
				}
			}
		}
		if len(kinds) == 0 {
			kinds = []string{kind}
		}
		if port := text("port"); port != "" {
			for _, own := range kinds {
				if row, ok := offerOf(text("ip", "host", "address"), port, own, country); ok {
					found = append(found, row)
				}
			}
			return
		}
		if whole := text("proxy", "url", "address"); whole != "" && proxyLine.MatchString(whole) {
			for _, own := range kinds {
				for _, row := range offersOn(whole, own) {
					if row, ok := offerOf(row.at.Addr().String(), strconv.Itoa(int(row.at.Port())), row.kind, country); ok {
						found = append(found, row)
					}
				}
			}
			return
		}
		for name, item := range v {
			below := kind
			if known := proxyKind[strings.ToLower(name)]; known != "" {
				below = known
			}
			found = append(found, offersOf(item, below, depth+1)...)
		}
	}
	return
}

// ---- The order of the checks ----

type candidate struct {
	at      netip.AddrPort
	kinds   []string
	lists   int // how many name it
	last    int // the list that has named it last, so that one list counts once
	country string
	nth     int // of its address: the second port waits until every address had a turn
	taken   bool
}

// stock holds what the lists have named. They come while others are already checked.
type stock struct {
	mu            sync.Mutex
	all           []*candidate
	known         map[netip.AddrPort]*candidate
	ports, silent map[netip.Addr]int
	works         map[netip.Addr]bool
	country, kind string
	checked       int
	dead          []string      // not told yet
	more          chan struct{} // closed when something has come
}

func newStock(country, kind string) *stock {
	return &stock{known: map[netip.AddrPort]*candidate{}, ports: map[netip.Addr]int{}, silent: map[netip.Addr]int{},
		works: map[netip.Addr]bool{}, country: country, kind: kind, more: make(chan struct{})}
}

func (s *stock) add(list int, offers []offer) {
	s.mu.Lock()
	defer s.mu.Unlock()
	for _, row := range offers {
		if s.kind != "" && row.kind != "" && row.kind != s.kind {
			continue
		}
		item := s.known[row.at]
		if item == nil {
			if len(s.all) == maxOffers {
				break
			}
			item = &candidate{at: row.at, last: -1, nth: s.ports[row.at.Addr()]}
			s.ports[row.at.Addr()]++
			s.known[row.at], s.all = item, append(s.all, item)
		}
		if item.last != list {
			item.last = list
			item.lists++
		}
		if row.kind != "" && !slices.Contains(item.kinds, row.kind) {
			item.kinds = append(item.kinds, row.kind)
		}
		if item.country == "" {
			item.country = row.country
		}
	}
	close(s.more)
	s.more = make(chan struct{})
}

// better says who is asked first: the wanted country, then addresses that several lists name, then one port of every address.
func (s *stock) better(a, b *candidate) bool {
	place := func(c *candidate) int {
		switch {
		case s.country == "" || c.country == s.country:
			return 0
		case c.country == "":
			return 1
		}
		return 2
	}
	if one, two := place(a), place(b); one != two {
		return one < two
	}
	if a.lists != b.lists {
		return a.lists > b.lists
	}
	return a.nth < b.nth
}

// next takes the best one that is left, or nil and what to wait for.
func (s *stock) next() (best *candidate, more <-chan struct{}) {
	s.mu.Lock()
	defer s.mu.Unlock()
	for _, item := range s.all {
		if item.taken {
			continue
		}
		if ip := item.at.Addr(); s.silent[ip] >= deadPorts || s.works[ip] {
			item.taken = true
			s.checked++
			continue
		}
		if best == nil || s.better(item, best) {
			best = item
		}
	}
	if best != nil {
		best.taken = true
	}
	return best, s.more
}

func (s *stock) done(item *candidate, answered, works bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.checked++
	if works {
		s.works[item.at.Addr()] = true
	} else {
		s.dead = append(s.dead, item.at.String())
	}
	if !answered {
		s.silent[item.at.Addr()]++
	}
}

func (s *stock) counts() (addresses, checked int) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return len(s.all), s.checked
}

// told gives away the silent ones that nobody has heard of.
func (s *stock) told() []string {
	s.mu.Lock()
	defer s.mu.Unlock()
	dead := append([]string{}, s.dead...)
	s.dead = nil
	return dead
}

// skip leaves out what was asked a moment ago.
func (s *stock) skip(addresses []string) {
	for _, text := range addresses {
		if at, err := netip.ParseAddrPort(text); err == nil {
			s.known[at] = &candidate{at: at, last: -1, taken: true}
		}
	}
}

// ---- One proxy ----

// held gives its place back when it is closed.
type held struct {
	net.Conn
	free func()
}

func (h *held) Close() error {
	h.free()
	return h.Conn.Close()
}

// lanes are the places for connections of one search. All of them end with ctx.
type lanes struct {
	ctx    context.Context
	places chan struct{}
}

func (l lanes) over(dial dialing) dialing {
	return func(limit context.Context, host string, port int) (net.Conn, error) {
		select {
		case l.places <- struct{}{}:
		case <-limit.Done():
			return nil, limit.Err()
		case <-l.ctx.Done():
			return nil, l.ctx.Err()
		}
		limit, cancel := context.WithCancel(limit)
		defer cancel()
		defer context.AfterFunc(l.ctx, cancel)()
		conn, err := dial(limit, host, port)
		if err != nil {
			<-l.places
			return nil, err
		}
		stop := context.AfterFunc(l.ctx, func() { conn.Close() })
		return &held{conn, sync.OnceFunc(func() { stop(); <-l.places })}, nil
	}
}

var errProxy = errors.New("no proxy")

// behind goes through one proxy. The two marks tell how far it came.
func behind(dial dialing, at netip.AddrPort, kind string, answered, agreed *atomic.Bool) dialing {
	return func(ctx context.Context, host string, port int) (net.Conn, error) {
		near, cancel := context.WithTimeout(ctx, proxyConnect)
		defer cancel()
		conn, err := dial(near, at.Addr().String(), int(at.Port()))
		if err != nil {
			return nil, err
		}
		answered.Store(true)
		if until, ok := ctx.Deadline(); ok {
			conn.SetDeadline(until)
		}
		target := net.JoinHostPort(host, strconv.Itoa(port))
		if kind == "socks5" {
			_, err = socks5.ClientHandshake(conn, socks5.ParseAddr(target), socks5.CmdConnect, nil)
		} else {
			err = connectThrough(conn, target)
		}
		if err != nil {
			conn.Close()
			return nil, errProxy
		}
		agreed.Store(true)
		conn.SetDeadline(time.Time{})
		return conn, nil
	}
}

// connectThrough asks an HTTP proxy for a tunnel. It reads byte by byte, because what follows belongs to the site.
func connectThrough(conn net.Conn, target string) error {
	if _, err := fmt.Fprintf(conn, "CONNECT %s HTTP/1.1\r\nHost: %s\r\n\r\n", target, target); err != nil {
		return err
	}
	head, one := []byte{}, make([]byte, 1)
	for !bytes.HasSuffix(head, []byte("\r\n\r\n")) {
		if _, err := io.ReadFull(conn, one); err != nil {
			return err
		}
		if head = append(head, one[0]); len(head) > 8<<10 || len(head) == 5 && string(head) != "HTTP/" {
			return errProxy
		}
	}
	if _, status, _ := strings.Cut(string(head[:bytes.IndexByte(head, '\r')]), " "); !strings.HasPrefix(status, "200") {
		return errProxy
	}
	return nil
}

// forges tells whether a proxy shows a false certificate for one of the well-known sites, twice in a row. Silence is no proof.
func forges(dial dialing) bool {
	var group sync.WaitGroup
	var lies atomic.Bool
	for _, site := range proxySites {
		group.Go(func() {
			if foreign(witness(dial, site, proxyTime)) && foreign(witness(dial, site, proxyTime)) {
				lies.Store(true)
			}
		})
	}
	group.Wait()
	return lies.Load()
}

// tryProxy opens two pages with a pause between them, and in the pause it looks at certificates of other sites.
// `answered`: somebody was there at all. Only two false certificates count as a forgery.
func tryProxy(ctx context.Context, dial dialing, at netip.AddrPort, kinds []string, only string) (found *proxyFound, answered, forged bool) {
	var there, agreed atomic.Bool
	order := slices.Clone(kinds)
	for _, other := range []string{"http", "socks5"} { // lists mix them up, and an open port tells which one it is
		if !slices.Contains(order, other) {
			order = append(order, other)
		}
	}
	if only != "" {
		order = []string{only}
	}
	for _, kind := range order {
		dialed := behind(dial, at, kind, &there, &agreed)
		ms := trip(dialed, testURL, proxyTime, false)
		if ms <= 0 {
			if !there.Load() || agreed.Load() || ctx.Err() != nil {
				return nil, there.Load(), false
			}
			continue
		}
		lies := make(chan bool, 1)
		go func() { lies <- forges(dialed) }()
		select {
		case <-time.After(proxyPause):
		case <-ctx.Done():
			return nil, true, false
		}
		found = &proxyFound{Kind: kind, Address: at.String(), Ms: ms}
		place := seenAt(dialed, proxyTrace)
		if place == nil {
			place = seen(dialed)
		}
		if place != nil {
			found.Country, found.Exit = place.Country, place.Address
		} else if trip(dialed, testURL, proxyTime, false) <= 0 {
			return nil, true, false
		}
		select {
		case bad := <-lies:
			if bad {
				return nil, true, true
			}
		case <-ctx.Done():
			return nil, true, false
		}
		return found, ctx.Err() == nil, false
	}
	return nil, true, false
}

// ---- The search ----

func (t *proxyTask) valid() bool {
	if t.Kind != "" && t.Kind != "http" && t.Kind != "socks5" {
		return false
	}
	if t.Check != "" {
		_, _, ok := t.single()
		return ok
	}
	lists := gatherTask{Limit: 1, Wait: t.Wait}
	for _, list := range t.Lists {
		if lists.Lists = append(lists.Lists, list.Addresses); list.Kind != "" && list.Kind != "http" && list.Kind != "socks5" {
			return false
		}
	}
	return lists.valid() && len(t.Skip) <= maxOffers && t.Want > 0 && t.Want <= proxyMost && (t.Country == "" || len(t.Country) == 2)
}

func (t *proxyTask) single() (at netip.AddrPort, kind string, ok bool) {
	address, err := url.Parse(t.Check)
	if err != nil || address.User != nil || address.Scheme != "http" && address.Scheme != "socks5" {
		return
	}
	at, err = netip.ParseAddrPort(address.Host)
	return at, address.Scheme, err == nil && proxyGlobal(at.Addr()) && at.Port() > 0
}

// way is how this phone reaches the lists and the proxies. Nil when only a server may be used and none answers.
func (t *proxyTask) way(r openRequest) dialing {
	r.install()
	if t.Only {
		return r.liveNode()
	}
	return via(outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}))
}

func (t *proxyTask) run(ctx context.Context, r openRequest, conn io.Writer) any {
	dial := t.way(r)
	if dial == nil {
		return proxyEnd{Why: "no_server"}
	}
	return t.search(ctx, r, dial, conn)
}

func (t *proxyTask) search(ctx context.Context, r openRequest, dial dialing, conn io.Writer) any {
	wait := time.Duration(max(t.Wait, 30)) * time.Second
	ctx, cancel := context.WithTimeout(ctx, wait)
	defer cancel()
	lanesLimit, handsLimit := proxyConcurrency(t.Light)
	places := lanes{ctx, make(chan struct{}, lanesLimit)}
	dial = places.over(dial)
	if at, kind, ok := t.single(); ok {
		found, _, _ := tryProxy(ctx, dial, at, nil, kind)
		return map[string]any{"proxy": found}
	}

	offers := newStock(t.Country, t.Kind)
	offers.skip(t.Skip)
	var mu sync.Mutex
	lists, total, here, fresh, exits := 0, 0, 0, []proxyFound{}, map[string]bool{}
	enough := false
	tell := func() bool {
		mu.Lock()
		defer mu.Unlock()
		news := proxyNews{Lists: lists, Found: fresh, Dead: offers.told()}
		news.Addresses, news.Checked = offers.counts()
		fresh = []proxyFound{}
		_, err := conn.Write(frame('P', news))
		return err == nil
	}

	var loading, work sync.WaitGroup
	loading.Go(func() {
		t.load(places, r, dial, func(at int, rows []offer) {
			offers.add(at, rows)
			mu.Lock()
			lists++
			mu.Unlock()
		})
	})
	loaded := make(chan struct{})
	go func() { loading.Wait(); close(loaded) }()

	found := func(row *proxyFound) {
		mu.Lock()
		defer mu.Unlock()
		// Many ports of one address, or many addresses in front of one: sites see the same.
		if enough || row.Exit != "" && exits[row.Exit] {
			return
		}
		exits[row.Exit] = row.Exit != ""
		total++
		fresh = append(fresh, *row)
		if t.Country == "" || row.Country == t.Country {
			if here++; here == t.Want {
				enough = true
				cancel()
			}
		}
	}
	for range handsLimit {
		work.Go(func() {
			for ctx.Err() == nil {
				item, more := offers.next()
				if item == nil {
					select {
					case <-more:
						continue
					case <-loaded:
						if item, _ = offers.next(); item == nil {
							return
						}
					case <-ctx.Done():
						return
					}
				}
				row, answered, _ := tryProxy(ctx, dial, item.at, item.kinds, t.Kind)
				if ctx.Err() == nil || row != nil {
					offers.done(item, answered, row != nil)
				}
				if row != nil {
					found(row)
				}
			}
		})
	}
	over := make(chan struct{})
	go func() { work.Wait(); close(over) }()
	for tick := time.NewTicker(400 * time.Millisecond); ; {
		select {
		case <-tick.C:
			if !tell() { // the page is gone
				cancel()
			}
			continue
		case <-over:
			tick.Stop()
		}
		break
	}
	cancel()
	loading.Wait()
	tell()
	end := proxyEnd{Lists: lists, Total: total, Why: "all"}
	addresses, checked := offers.counts()
	switch {
	case enough:
		end.Why = "enough"
	case lists == 0:
		end.Why = "no_lists"
	case checked < addresses:
		end.Why = "time"
	}
	return end
}

// load reads the lists beside each other, as the search for servers does, and hands over what each of them names.
func (t *proxyTask) load(l lanes, r openRequest, dial dialing, taken func(int, []offer)) {
	ways := &gatherTask{Limit: 2 << 20}
	hosts := &hosts{failed: map[string]int{}}
	direct := func() dialing { return dial }
	if !t.Only {
		bypass := l.over(via(&open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: append([]step{{}}, serverless[:3]...)}))
		direct = func() dialing { return bypass }
	}
	node := sync.OnceValue(func() dialing { return r.liveNode() })
	places := make(chan struct{}, listsTogether)
	var group sync.WaitGroup
	for at, list := range t.Lists {
		places <- struct{}{}
		group.Go(func() {
			defer func() { <-places }()
			body, _ := ways.race(l.ctx, hosts, list.Addresses, direct, node, len(r.Nodes) > 0 && !t.Only)
			if rows := offersIn(body, list.Kind); len(rows) > 0 {
				taken(at, rows)
			}
		})
	}
	group.Wait()
}
