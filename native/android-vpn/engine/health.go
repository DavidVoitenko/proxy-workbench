// SPDX-License-Identifier: GPL-3.0-only
// Whether the session works. A request goes the whole way through the rules, the names
// and the outbound of this core before the app may say "connected", and again when
// traffic stops coming back.

package main

import (
	"bufio"
	"context"
	"crypto/x509"
	"io"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"slices"
	"strconv"
	"strings"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/component/resolver"
	"github.com/metacubex/mihomo/config"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/listener/inner"
	"github.com/metacubex/mihomo/tunnel"
	"github.com/metacubex/mihomo/tunnel/statistic"
)

// Variables only for the loopback tests.
var (
	glance    = 5 * time.Second  // a look at the counters, without any traffic
	checkup   = 5 * time.Minute  // a request after bytes that nobody has answered
	idle      = 30 * time.Minute // and while nobody uses the session. Traffic that comes back needs no request
	retry     = 30 * time.Second // the first new attempt when nothing works
	testRoots *x509.CertPool
	// Names of loopback servers instead of the encrypted resolvers.
	pinnedNames *ordered
)

// dialing opens a connection to a site by its name.
type dialing func(ctx context.Context, host string, port int) (net.Conn, error)

// throughCore goes through the running core like an app of the phone does.
func throughCore(through string) dialing {
	return func(_ context.Context, host string, port int) (net.Conn, error) {
		return inner.HandleTcp(tunnel.Tunnel, net.JoinHostPort(host, strconv.Itoa(port)), through)
	}
}

// via uses one outbound without a running core.
func via(proxy C.ProxyAdapter) dialing {
	return func(ctx context.Context, host string, port int) (net.Conn, error) {
		return proxy.DialContext(ctx, &C.Metadata{NetWork: C.TCP, Host: host, DstPort: uint16(port)})
	}
}

// trip requests a page. Zero means that nothing came, halfway that the
// connection stopped after its first kilobytes, as filters do with foreign servers.
const halfway = -2

func trip(dial dialing, address string, wait time.Duration, sample bool) int {
	began := time.Now()
	stream, m, target := reach(dial, address, wait)
	if stream == nil {
		return 0
	}
	defer m.Close()
	if m.expect(wait); !sample {
		m.end = began.Add(wait) // one limit for the whole way, a sample has its own
	}
	page, first := request(stream, m, target.Host, target.RequestURI(), sample)
	if page.Status == 0 {
		return 0
	}
	if sample && frozen(visit{HTTP: page}) {
		return halfway
	}
	return max(1, int(first.Sub(began)/time.Millisecond))
}

// reach connects to the server of an address, for https with TLS and a checked certificate.
func reach(dial dialing, address string, wait time.Duration) (net.Conn, *meter, *url.URL) {
	target, err := url.Parse(address)
	if err != nil {
		return nil, nil, nil
	}
	secure, port := target.Scheme == "https", 80
	if secure {
		port = 443
	}
	if target.Port() != "" {
		port, _ = strconv.Atoi(target.Port())
	}
	ctx, cancel := context.WithTimeout(context.Background(), wait)
	defer cancel()
	conn, err := dial(ctx, target.Hostname(), port)
	if err != nil {
		return nil, nil, nil
	}
	m := &meter{Conn: conn}
	if !secure {
		return m, m, target
	}
	l := live{wait: wait, roots: testRoots}
	if private, _ := l.handshake(m, target.Hostname(), l.pool(false)); private != nil {
		return private, m, target
	}
	conn.Close()
	return nil, nil, nil
}

// exit is what sites see through a node. It goes to the parent and nowhere else.
type exit struct {
	Address string `json:"ip"`
	Country string `json:"country,omitempty"` // two letters
	Own     *bool  `json:"own,omitempty"`     // sites see the address of the phone itself. Nil until both were measured
	// Nobody has compared the addresses, but this one is hardly that of the phone: see distant(). It is no proof, and no page may
	// call the address hidden because of it. Only the search for somebody who always hides decides by it.
	Apart   bool `json:"apart,omitempty"`
	Settled bool `json:"settled,omitempty"` // nothing more will be known about this server
}

// seen asks for the address that a request comes from. Behind WARP the answer proves nothing: the
// service knows the real address there.
func seen(dial dialing) *exit { return seenAt(dial, traceURL) }

// hedge is how long the first page may be silent before the second one is asked as well.
var hedge = 2 * time.Second

// myself asks for the address of this phone past every server. Two hosts tell it, because many networks close the first. The
// second has a name, and only its IPv4 address is used: an IPv6 address of the phone beside an IPv4 one of a server would
// always look like another place.
func myself() *exit {
	bare := via(&open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: []step{{}}})
	first := make(chan *exit, 1)
	go func() { first <- seenAt(bare, traceURL) }()
	select {
	case found := <-first:
		if found != nil {
			return found
		}
		first <- nil
	case <-time.After(hedge):
	}
	if found := seenAt(func(ctx context.Context, host string, port int) (net.Conn, error) {
		if resolver.DirectHostResolver == nil {
			return nil, resolver.ErrIPNotFound
		}
		ips, err := resolver.DirectHostResolver.LookupIPv4(ctx, host)
		if err != nil || len(ips) == 0 {
			return nil, resolver.ErrIPNotFound
		}
		return bare(ctx, ips[0].String(), port)
	}, traceTwin); found != nil {
		return found
	}
	return <-first
}

// ownAddress compares what sites see behind a server with the address of the phone. Nil when nobody can tell: one of them is
// not known, or they are of two kinds.
func ownAddress(found, here *exit) *bool {
	if found == nil || here == nil {
		return nil
	}
	a, b := netip.MustParseAddr(found.Address), netip.MustParseAddr(here.Address)
	if a.Is4() != b.Is4() {
		return nil
	}
	own := subscriber(found, here)
	return &own
}

// distant tells whether the address behind this server can be taken for another one than that of the phone without a comparison.
// Behind a server of a stranger that shows the very address at which the phone reaches it, the two could only be one if that
// stranger sat behind the same router. The lists have some six thousand servers, and the internet has billions of subscribers.
// A server of the person may well stand at home, where all three addresses are the same, so there it says nothing.
func (r openRequest) distant(at int, found *exit) bool {
	if r.Tor != nil {
		return true // the last station of Tor is never this phone
	}
	if r.Double != nil {
		return !slices.Contains(r.Double.Own, at) // a pair of strangers, whose two ends the search has seen in two countries
	}
	if !slices.Contains(r.Strangers, at) || at < 0 || at >= len(r.Nodes) {
		return false
	}
	server, _ := r.Nodes[at]["server"].(string)
	places := []netip.Addr{}
	if ip, err := netip.ParseAddr(server); err == nil {
		places = append(places, ip)
	} else {
		ctx, stop := context.WithTimeout(context.Background(), nodeTimeout)
		defer stop()
		places, _ = resolver.ProxyServerHostResolver.LookupIP(ctx, server)
	}
	return slices.ContainsFunc(places, func(ip netip.Addr) bool { return ip.Unmap().WithZone("").String() == found.Address })
}

func seenAt(dial dialing, address string) *exit {
	stream, m, target := reach(dial, address, nodeTimeout)
	if stream == nil {
		return nil
	}
	defer m.Close()
	m.SetDeadline(time.Now().Add(nodeTimeout))
	ask, err := http.NewRequest(http.MethodGet, target.String(), nil)
	if err != nil || ask.Write(stream) != nil {
		return nil
	}
	reply, err := http.ReadResponse(bufio.NewReader(io.LimitReader(stream, 16<<10)), ask)
	if err != nil || reply.StatusCode != http.StatusOK {
		return nil
	}
	body, _ := io.ReadAll(io.LimitReader(reply.Body, 4<<10))
	rows := map[string]string{"warp": "off"}
	for line := range strings.Lines(string(body)) {
		name, value, _ := strings.Cut(strings.TrimSpace(line), "=")
		rows[name] = value
	}
	ip, err := netip.ParseAddr(rows["ip"])
	if err != nil || rows["warp"] != "off" {
		return nil
	}
	found := &exit{Address: ip.Unmap().WithZone("").String()}
	if place := rows["loc"]; len(place) == 2 && place == strings.ToUpper(place) {
		found.Country = place
	}
	return found
}

// openSite tells how a test site opens on this network: with ordinary bytes (form zero)
// or with a form of the divided ones, counted from one.
func (r openRequest) openSite(address string) (delay, form int) {
	direct := func(steps []step) *open {
		return &open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: steps}
	}
	if delay = trip(via(direct([]step{{}})), address, nodeTimeout, true); delay > 0 {
		return delay, 0
	}
	// Every form gets its turn, so this takes longer than one answer.
	bypass := direct(serverless)
	delay = trip(via(bypass), address, time.Duration(len(serverless)+1)*answerTime, true)
	if target, err := url.Parse(address); err == nil && delay > 0 {
		form = (bypass.recall(site(target.Hostname())) + 1) % len(serverless)
	}
	return
}

// why explains a session in which nothing answers. usual is the word for a network that is fine.
func (r openRequest) why(names *ordered, usual string) string {
	local := names.second
	if local == nil {
		local = names
	}
	network := live{wait: min(nodeTimeout, 4*time.Second), roots: testRoots, ask: func(ctx context.Context, name string) answers {
		found, err := local.LookupIP(ctx, name)
		if err != nil {
			return answers{Outcome: sure(ctx.Err() != nil, "timeout", "dns_error")}
		}
		result := answers{Outcome: "ok"}
		for _, ip := range found {
			result.Addresses = append(result.Addresses, ip.String())
		}
		return result
	}}
	return reason(openness(network, r.Country), usual)
}

func reason(report allowedReport, usual string) string {
	switch {
	case report.clock():
		return "clock"
	case report.Active != nil && *report.Active:
		return "allowed_only"
	case report.Active != nil:
		return usual
	case len(report.Names)+len(report.Addresses) > 0 || len(report.Blocked) < len(controlSites):
		return "unclear" // something answered, so the network is there
	}
	return "offline"
}

// pilot keeps one node in use while it works and moves to another one when it does not.
type pilot struct {
	request openRequest
	conn    io.Writer
	group   *relay // nil without nodes
	direct  *open  // the way past them
	members map[int]C.Proxy
	view    func(int, []tested) report
	rows    []tested
	chosen  int          // the node in use, -1 while none answers
	cut     map[int]bool // nodes whose connections stop halfway
	now     report
	checked time.Time
	heard   time.Time // the last bytes that came back to an app, the best proof of all
	used    bool      // bytes left since then
	quiet   int       // glances in a row that saw only outgoing bytes
	traffic map[string][2]int64
	names   *ordered
	running bool   // the app has been told that the session works
	exit    *exit  // of the node `asked`
	asked   int    // the node whose exit is known or on the way, else -1
	round   uint64 // a delayed answer must not follow a switch away and back to the same node
	exits   chan located
	call    int // of the node `called`: milliseconds, noCalls or zero while nobody knows, see calls.go
	called  int
	rings   chan rung
	// The looks at certificates through a stranger's server, see guard.go.
	looking bool
	proved  int // the node of the last look, else -1
	due     time.Time
	loaded  int64 // bytes that had come before it
	mute    int   // looks in a row in which none of the sites has answered
	proofs  chan finding
	leave   bool                  // the node in use is closed since a moment ago
	plain   [3]int32              // as the parent knows it
	test    func(sample bool) int // one request through the node in use
}

func (r openRequest) pilot(conn io.Writer, cfg *config.Config, rows []tested, view func(int, []tested) report) *pilot {
	p := &pilot{request: r, conn: conn, members: map[int]C.Proxy{}, view: view, rows: rows, chosen: -1, cut: map[int]bool{},
		traffic: map[string][2]int64{}, now: report{Now: -1}, asked: -1, exits: make(chan located, 16),
		called: -1, rings: make(chan rung, 16), proved: -1, proofs: make(chan finding, 1)}
	for name, proxy := range cfg.Proxies {
		if at := position(name); at >= 0 {
			p.members[at] = proxy
		}
	}
	if group, ok := cfg.Proxies[autoGroup].(*adapter.Proxy); ok {
		found := group.ProxyAdapter.(relay)
		p.group = &found
	}
	if proxy, ok := cfg.Proxies[openDirect].(*adapter.Proxy); ok {
		p.direct, _ = proxy.ProxyAdapter.(*open)
	}
	p.test = func(sample bool) int {
		return trip(throughCore(autoGroup), testURL, nodeTimeout, sample)
	}
	return p
}

func (p *pilot) send() bool {
	p.now.Silent = p.names.down.Load()
	if p.now.Exit = nil; p.chosen >= 0 && p.asked == p.chosen {
		p.now.Exit = p.exit
	}
	if p.now.Calls = 0; p.chosen >= 0 && p.called == p.chosen {
		p.now.Calls = p.call
	}
	if p.plain = ward.Load().counted(); p.plain != [3]int32{} {
		p.now.Plain = &[3]int32{p.plain[0], p.plain[1], p.plain[2]}
	}
	err := p.now.send(p.conn)
	p.now.Proof = nil // told once
	return err == nil
}

func (p *pilot) say(tag byte) bool {
	_, err := p.conn.Write([]byte{tag})
	return err == nil
}

// use sends new connections through a node and ends those of the previous one, or apps
// would wait for a dead server until their own limit.
func (p *pilot) use(at int) {
	if p.chosen != at {
		p.asked, p.exit = -1, nil
	}
	p.group.set("n" + strconv.Itoa(at))
	if p.chosen >= 0 && p.chosen != at {
		old := "n" + strconv.Itoa(p.chosen)
		statistic.DefaultManager.Range(func(c statistic.Tracker) bool {
			if slices.Contains(c.Chains(), old) {
				c.Close()
			}
			return true
		})
	}
	p.chosen = at
}

// ranked lists the nodes that answered, those with whole connections first and then by delay.
func (p *pilot) ranked() (list []int) {
	rows := slices.DeleteFunc(slices.Clone(p.rows), func(row tested) bool { return row.delay == 0 || p.members[row.at] == nil })
	slices.SortStableFunc(rows, func(a, b tested) int {
		if p.cut[a.at] != p.cut[b.at] {
			return map[bool]int{true: 1, false: -1}[p.cut[a.at]]
		}
		return a.delay - b.delay
	})
	for _, row := range rows {
		list = append(list, row.at)
	}
	return
}

// check makes a request through the node in use, then tests all of them and tries the others.
func (p *pilot) check() bool {
	p.checked, p.used, p.quiet = time.Now(), false, 0
	if p.chosen >= 0 {
		if real := p.test(false); real > 0 {
			p.report(real)
			return true
		}
		p.search() // until then nothing is connected
		if len(p.members) == 1 && time.Since(p.checked) > nodeTimeout*9/10 {
			// The only node was silent for the whole limit, so the same question again would only take as long.
			p.rows, p.chosen = []tested{{at: p.chosen}}, -1
			return false
		}
	}
	p.rows = survey(context.Background(), nodeTimeout, p.members, func(int) string { return testURL }, 0, func([]tested) {})
	for _, at := range p.ranked() {
		p.use(at)
		if real := p.test(false); real > 0 {
			p.report(real)
			return true
		}
		p.search()
	}
	p.chosen = -1
	return false
}

// search tells the parent that no node is in use while the next step takes some seconds. The parent
// ends a start that is silent for half a minute, and a network that answers nothing needs that long.
func (p *pilot) search() {
	p.asked, p.exit = -1, nil
	p.now = p.view(-1, p.rows)
	p.send()
}

func (p *pilot) report(real int) {
	if at := slices.IndexFunc(p.rows, func(row tested) bool { return row.at == p.chosen && row.delay == untested }); at >= 0 {
		p.rows[at].delay = real
	}
	p.now = p.view(p.chosen, p.rows)
	p.now.Real, p.now.Cut = real, p.cut[p.chosen]
	p.locate()
}

// located is the exit of one node, nil when nobody could tell.
type located struct {
	at    int
	round uint64
	exit  *exit
}

// locate measures the exit of the node in use. A comparison is optional and requires both answers.
func (p *pilot) locate() {
	if traceURL == "" || p.asked == p.chosen {
		return
	}
	p.asked, p.exit = p.chosen, nil
	p.round++
	at, round, request := p.chosen, p.round, p.request
	// A direct question would tell one service both ends. Only compare a pair with a personal exit.
	silent := p.request.Double != nil && !slices.Contains(p.request.Double.Own, at)
	go func() {
		direct := make(chan *exit, 1)
		if !silent {
			go func() { direct <- myself() }()
		}
		// The automatic group can switch while the question is in flight.
		dial := throughCore("n" + strconv.Itoa(at))
		found := seen(dial)
		if found == nil {
			found = seenAt(dial, traceTwin) // or the page would stay without a country
		}
		if found == nil {
			p.exits <- located{at, round, nil}
			return
		}
		view := exit{Address: found.Address, Country: found.Country, Apart: request.distant(at, found)}
		p.exits <- located{at, round, &view}
		// What nobody has measured is not said: "not known" is not "hidden". Behind a pair of strangers nobody is asked at all,
		// because one service would learn both ends.
		last := view
		if last.Settled = true; !silent {
			last.Own = ownAddress(found, <-direct)
		}
		p.exits <- located{at, round, &last}
	}()
}

func (p *pilot) hear(row located) {
	if row.at != p.asked || row.round != p.round {
		return // of the node before
	}
	if p.exit = row.exit; p.exit == nil {
		p.asked = -1 // the next check asks again
	} else if p.running {
		p.send()
	}
}

// sample sends enough bytes to notice a network that lets a connection begin and then
// stops it. Such a node is left as soon as another one does better.
func (p *pilot) sample() {
	for range p.members {
		at := p.chosen
		if p.cut[at] {
			break
		}
		if result := p.test(true); result != halfway {
			if result == 0 {
				p.checked = time.Time{} // it has just stopped answering, so the next glance looks again
			}
			break
		}
		p.cut[at] = true
		if next := p.ranked(); len(next) > 0 && next[0] != at {
			p.use(next[0])
			if p.test(false) == 0 {
				p.use(at)
				break
			}
		}
	}
	p.report(max(1, p.now.Real))
	p.ring()
}

// stalled notices bytes that leave through a node, or past them without any, while nothing comes back, and
// connections that fail one after another. It opens no connection.
func (p *pilot) stalled() bool {
	seen, up, down := map[string][2]int64{}, int64(0), int64(0)
	through := autoGroup
	if p.group == nil {
		through = openDirect
	}
	statistic.DefaultManager.Range(func(c statistic.Tracker) bool {
		if slices.Contains(c.Chains(), through) {
			info, before := c.Info(), p.traffic[c.ID()]
			now := [2]int64{info.UploadTotal.Load(), info.DownloadTotal.Load()}
			seen[c.ID()] = now
			up, down = up+now[0]-before[0], down+now[1]-before[1]
		}
		return true
	})
	p.traffic = seen
	if down > 0 {
		p.quiet, p.used, p.heard = 0, false, time.Now()
	} else if up > 0 {
		p.used = true
		p.quiet++
	}
	// Some nodes report an unreachable site in the same way, so a new look at them has to wait.
	return p.quiet >= 2 || p.group != nil && p.group.failed.Load() >= 2 && time.Since(p.checked) > 3*glance
}

// tour opens the test sites through the running core, with the divided first bytes. A site that opens is
// told at once: a silent one takes every form in turn, and that is a quarter of a minute.
func (p *pilot) tour(names *ordered) {
	p.checked, p.quiet = time.Now(), 0
	found := make(chan [2]int)
	for at, address := range siteURLs {
		go func() {
			found <- [2]int{at, trip(throughCore(""), address, time.Duration(len(serverless)+1)*answerTime, true)}
		}()
	}
	p.now = report{Now: -1}
	for left := len(siteURLs) - 1; left >= 0; left-- {
		row := <-found
		p.now.Sites = append(p.now.Sites, row)
		slices.SortFunc(p.now.Sites, func(a, b [2]int) int { return a[0] - b[0] })
		if row[1] > 0 && (p.now.Real == 0 || row[1] < p.now.Real) {
			p.now.Real = row[1]
		}
		if row[1] > 0 && left > 0 {
			p.send()
		}
	}
	if p.now.Real == 0 {
		p.now.Why = p.request.why(names, "blocked")
	} else if p.direct != nil {
		p.now.Form = p.direct.first()
	}
}

// fly runs until the parent closes the connection or a new selection is due.
func (p *pilot) fly(names *ordered) {
	p.names = names
	ctx, done := context.WithCancel(context.Background())
	defer done()
	go p.request.examine(ctx, p.conn)
	pause, beat := retry, time.Now()
	if p.group == nil {
		if !p.say('+') || !p.send() {
			return
		}
		for {
			p.tour(names)
			if !p.send() {
				return
			}
			// A bypass that worked is not tested again: these requests are visible to the network.
			due := time.Now().Add(pause)
			for p.now.Real > 0 || time.Now().Before(due) {
				// Unless apps ask and not one byte comes back: a network can begin to let only approved sites through.
				if !p.beat(&beat) || p.wait() || p.stalled() && p.now.Real > 0 && time.Since(p.checked) > 24*glance {
					break
				}
			}
			if p.now.Real == 0 {
				pause = min(2*pause, idle)
			}
		}
	}
	if len(p.rows) > 0 {
		if list := p.ranked(); len(list) > 0 {
			if preferred := p.request.Prefer - 1; slices.Contains(list, preferred) {
				list[0] = preferred
			}
			p.use(list[0])
		}
	}
	if p.chosen >= 0 && p.check() {
		if !p.send() || !p.say('+') {
			return
		}
		p.running = true
		p.sample()
		if !p.send() {
			return
		}
	} else {
		p.lost(names)
		if !p.send() || !p.say(map[bool]byte{true: '!', false: '+'}[p.request.Everything]) || p.request.Everything {
			return
		}
	}
	p.running = true
	for {
		p.watch()
		asked := p.wait()
		if !p.beat(&beat) || p.running && p.plain != ward.Load().counted() && !p.send() {
			return
		}
		leave := p.leave
		p.leave = false
		if p.chosen < 0 && !leave {
			// Ordinary sites still work. Look for a node and start again with it.
			if asked || time.Since(p.checked) > pause {
				p.checked, pause = time.Now(), min(2*pause, idle)
				if p.request.answers() {
					p.say('!')
					return
				}
			}
			continue
		}
		moved := !leave && position(p.group.now()) != p.chosen
		quiet := p.stalled()
		silence := min(time.Since(p.checked), time.Since(p.heard))
		due := silence > idle || p.used && silence > checkup
		if !asked && !moved && !quiet && !due && !leave {
			continue
		}
		if moved { // the core has left a node that refused connections
			if at := slices.IndexFunc(p.rows, func(row tested) bool { return row.at == p.chosen }); at >= 0 {
				p.rows[at].delay = 0
			}
			p.use(position(p.group.now()))
		}
		before := p.chosen
		if !p.check() {
			// Another node of a long list may work. Without one ordinary sites stay open.
			again := p.request.answers()
			if !again {
				p.lost(names)
				if !p.send() {
					return
				}
				pause = retry
			}
			if again || p.request.Everything {
				p.say('!')
				return
			}
			continue
		}
		if moved || p.chosen != before {
			p.sample()
		}
		if !p.send() {
			return
		}
	}
}

func (p *pilot) lost(names *ordered) {
	p.chosen = -1
	p.search()
	p.now.Why = p.request.why(names, "keys")
}

// answers tells whether any node of the list works again.
func (r openRequest) answers() bool {
	_, proxies, _ := r.prepare(r.Pick)
	rows := survey(context.Background(), nodeTimeout, proxies, func(int) string { return testURL }, 1, func([]tested) {})
	for _, proxy := range proxies {
		proxy.Close()
	}
	return slices.ContainsFunc(rows, func(row tested) bool { return row.delay > 0 })
}

// beat shows the parent that the core is alive.
func (p *pilot) beat(last *time.Time) bool {
	if time.Since(*last) < 10*time.Minute {
		return true
	}
	*last = time.Now()
	return p.say('+')
}

// nudge is a request of the parent to look now, for example when the person opens the app.
var nudge = make(chan struct{}, 1)

func (p *pilot) wait() (asked bool) {
	for over := time.After(glance); ; {
		select {
		case <-nudge:
			return true
		case row := <-p.exits:
			p.hear(row)
		case row := <-p.rings:
			p.picked(row)
		case found := <-p.proofs:
			if p.learn(found); p.leave {
				return false // nothing goes through that node any more, so the next one is due now
			}
		case <-over:
			return false
		}
	}
}

func (r relay) now() string {
	if group, ok := r.ProxyAdapter.(interface{ Now() string }); ok {
		return group.Now()
	}
	return ""
}

func (r relay) set(name string) {
	if group, ok := r.ProxyAdapter.(interface{ ForceSet(string) }); ok {
		group.ForceSet(name)
	}
}
