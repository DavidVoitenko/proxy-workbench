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
	"maps"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"slices"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/config"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/listener/inner"
	"github.com/metacubex/mihomo/tunnel"
	"github.com/metacubex/mihomo/tunnel/statistic"
)

// Variables only for the loopback tests.
var (
	glance       = 15 * time.Second // a look at the counters, without any traffic
	glanceAsleep = 5 * time.Minute  // slower polling while the screen is off
	glanceBusy   = time.Second      // while apps exchange bytes, so that a silence does not last
	cutPause     = 3 * time.Minute  // between two proofs that a way carries more than the first kilobytes, while they come out well
	checkup      = 5 * time.Minute  // a request after bytes that nobody has answered
	idle         = 30 * time.Minute // and while nobody uses the session. Traffic that comes back needs no request
	retry        = 30 * time.Second // the first new attempt when nothing works
	// How long after the last question a dead server may go unnoticed. They were multiples of glance once, and grew with it.
	// The short times count while the screen is on and apps get nothing at all. With a dark screen nobody waits for the answer.
	refusedSoon  = 15 * time.Second // connections that fail one after another
	refusedLate  = 45 * time.Second
	unservedSoon = 2 * time.Minute // without a server: no byte comes back past the block
	unservedLate = 6 * time.Minute
	testRoots    *x509.CertPool
	// Names of loopback servers instead of the encrypted resolvers.
	pinnedNames *ordered
)

var (
	asleep     atomic.Bool
	screenWake = make(chan struct{}, 1)
)

func setScreen(awake bool) {
	asleep.Store(!awake)
	if awake {
		select {
		case screenWake <- struct{}{}:
		default:
		}
	}
}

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
		m.end = time.Now().Add(max(time.Until(began.Add(wait)), wait/2))
	}
	page, first := request(stream, m, target.Host, target.RequestURI(), sample)
	if page.Status == 0 {
		return 0
	}
	if sample && (frozen(visit{HTTP: page}) || page.Outcome == "stalled" || page.Outcome == "reset" || page.Outcome == "truncated") {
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
	Warp    bool `json:"warp,omitempty"`    // trace reported warp=on or warp=plus
	hint    bool // of the phone itself: told by STUN, which nothing protects on the way
	weak    bool // and by one server only
}

// seen asks for the address that a request comes from. Behind WARP the answer proves nothing: the
// service knows the real address there.
func seen(dial dialing) *exit { return seenTrace(dial, traceURL, false) }

func seenAt(dial dialing, address string) *exit { return seenTrace(dial, address, false) }

func seenTrace(dial dialing, address string, allowWarp bool) *exit {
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
	isWarp := rows["warp"] == "on" || rows["warp"] == "plus"
	ip, err := netip.ParseAddr(rows["ip"])
	if err != nil || !allowWarp && rows["warp"] != "off" {
		return nil
	}
	found := &exit{Address: ip.Unmap().WithZone("").String(), Warp: isWarp}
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
	short   []time.Time  // last three short connections since one got further
	carried time.Time    // when one got further
	proof   time.Time    // the last proof that the way is whole
	pause   time.Duration
	busy    bool      // apps exchange bytes just now
	stuck   bool      // a connection stands still where filters stop foreign servers
	vain    time.Time // when a silence turned out to be none
	vains   int       // how many times in a row
	now     report
	checked time.Time
	heard   time.Time // the last bytes that came back to an app, the best proof of all
	used    bool      // bytes left since then
	quiet   int       // glances in a row that saw only outgoing bytes
	traffic map[string]tally
	seen    map[string]tally
	names   *ordered
	running bool   // the app has been told that the session works
	exit    *exit  // of the node `asked`
	asked   int    // the node whose exit is known or on the way, else -1
	round   uint64 // a delayed answer must not follow a switch away and back to the same node
	// "Always hide my address", see hide.go.
	doubt   string // why a node was given up, or empty
	doubted []int  // nodes of which nobody could tell
	blind   int    // questions in a row that no page behind the node has answered
	exits   chan located
	call    int // of the node `called`: milliseconds, noCalls or zero while nobody knows, see calls.go
	called  int
	rings   chan rung
	// The looks at certificates through a stranger's server, see guard.go.
	looking    bool
	proved     int // the node of the last look, else -1
	due        time.Time
	loaded     int64 // bytes that had come before it
	mute       int   // looks in a row in which none of the sites has answered
	proofs     chan finding
	leave      bool        // the node in use is closed since a moment ago
	taskMissed bool        // no server fit the requested task during spare selection
	fit        map[int]int // the places of the servers that fit the task, from 1; nil until they are measured
	fits       chan map[int]int
	learnt     time.Time
	plain      [3]int32              // as the parent knows it
	carrier    atomic.Int32          // node exposed to shared local devices, -1 when unavailable
	test       func(sample bool) int // one request through the node in use
}

func (p *pilot) syncCarrier() {
	if p.group != nil && p.running && p.chosen >= 0 {
		p.carrier.Store(int32(p.chosen))
	} else {
		p.carrier.Store(-1)
	}
}

type syncWriter struct {
	mu sync.Mutex
	w  io.Writer
}

func (s *syncWriter) Write(p []byte) (int, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.w.Write(p)
}

func lockedWriter(w io.Writer) io.Writer {
	if w == nil {
		return nil
	}
	if sw, ok := w.(*syncWriter); ok {
		return sw
	}
	return &syncWriter{w: w}
}

func (r openRequest) pilot(conn io.Writer, cfg *config.Config, rows []tested, view func(int, []tested) report) *pilot {
	p := &pilot{request: r, conn: lockedWriter(conn), members: map[int]C.Proxy{}, view: view, rows: rows, chosen: -1, cut: map[int]bool{},
		traffic: map[string]tally{}, now: report{Now: -1}, asked: -1, exits: make(chan located, 16),
		called: -1, rings: make(chan rung, 16), proved: -1, proofs: make(chan finding, 1), fits: make(chan map[int]int, 1)}
	p.carrier.Store(-1)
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
		if sample {
			return trip(throughCore(autoGroup), testURL, nodeTimeout*2/5, true)
		}
		return trip(throughCore(autoGroup), testURL, nodeTimeout, false)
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
	p.now.TaskMissed = p.taskMissed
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
	if p.chosen != at && p.request.isSealed() {
		time.Sleep(warpPause)
		wake(context.Background(), p.members[at])
	}
	if p.chosen >= 0 && p.chosen != at {
		old := "n" + strconv.Itoa(p.chosen)
		statistic.DefaultManager.Range(func(c statistic.Tracker) bool {
			if slices.Contains(c.Chains(), old) {
				c.Close()
			}
			return true
		})
	}
	if p.chosen != at {
		another()
	}
	p.chosen = at
	p.syncCarrier()
}

// ranked lists the nodes that answered, those with whole connections first and then by delay (preferring verified servers within 300 ms).
func (p *pilot) ranked() (list []int) {
	rows := slices.DeleteFunc(slices.Clone(p.rows), func(row tested) bool { return row.delay == 0 || p.members[row.at] == nil })
	unverified := func(at int) bool {
		return at >= 0 && at < len(p.request.Nodes) && p.request.unverified(at, p.request.Nodes[at])
	}
	slices.SortStableFunc(rows, func(a, b tested) int {
		if p.cut[a.at] != p.cut[b.at] {
			return map[bool]int{true: 1, false: -1}[p.cut[a.at]]
		}
		ua, ub := unverified(a.at), unverified(b.at)
		da, db := a.delay, b.delay
		if ua {
			da += 300
		}
		if ub {
			db += 300
		}
		if da != db {
			return da - db
		}
		if ua != ub {
			if ua {
				return 1
			}
			return -1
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
	urgent := hanging.Swap(0) >= 2 // apps have waited already, so nobody waits for the node in use alone
	var rest map[int]C.Proxy       // that are still to be asked
	if p.chosen >= 0 {
		if p.request.isSealed() || len(p.members) == 1 {
			if real := p.test(false); real > 0 {
				p.report(real)
				return true
			}
			p.search() // until then nothing is connected
			if len(p.members) == 1 && time.Since(p.checked) > nodeTimeout*9/10 {
				// The only node was silent for the whole limit, so the same question again would only take as long.
				p.rows, p.chosen = []tested{{at: p.chosen}}, -1
				p.syncCarrier()
				return false
			}
		} else if real, rows := p.race(urgent); real > 0 {
			p.report(real)
			return true
		} else {
			p.search()
			p.rows, rest = rows, map[int]C.Proxy{}
		}
	}
	if p.request.isSealed() {
		return p.relieve()
	}
	if rest == nil {
		p.rows = surveyed(context.Background(), surveyPace(p.request.Slow, p.request.Light, nodeTimeout), p.members, func(int) string { return testURL }, 0, func([]tested) {})
	}
	for _, at := range p.rankForTask(p.ranked()) {
		p.use(at)
		if real := p.test(false); real > 0 {
			p.report(real)
			return true
		}
		p.search()
	}
	p.chosen = -1
	p.syncCarrier()
	return false
}

// race asks the node in use and, when it hesitates, all others at the same time: whoever waits for a dead server until the
// end of its limit loses these seconds. The node in use wins when it answers at all before another one has answered and
// half of the limit is over. Otherwise it returns zero and what the others have said.
func (p *pilot) race(urgent bool) (int, []tested) {
	alone, least := nodeTimeout*3/10, nodeTimeout/2
	if urgent {
		alone, least = nodeTimeout/50, nodeTimeout/4
	}
	mine, others := make(chan int, 1), make(chan []tested, 1)
	go func() { mine <- p.test(false) }()
	select {
	case real := <-mine:
		if real > 0 {
			return real, nil
		}
		mine <- 0
	case <-time.After(alone):
	}
	list := maps.Clone(p.members)
	delete(list, p.chosen)
	ctx, stop := context.WithCancel(context.Background())
	defer stop()
	go func() {
		others <- surveyed(ctx, surveyPace(p.request.Slow, p.request.Light, nodeTimeout), list, func(int) string { return testURL }, 1, func([]tested) {})
	}()
	began, end := time.Now().Add(-alone), time.After(time.Hour)
	var rows []tested
	for asked, heard, over := true, false, false; asked || !heard; {
		select {
		case real := <-mine:
			if real > 0 {
				return real, nil
			}
			asked = false
		case rows = <-others:
			heard, others = true, nil
			best := 0
			for _, row := range rows {
				if row.delay > 0 && (best == 0 || row.delay < best) {
					best = row.delay
				}
			}
			if best > 0 { // on a slow line everybody is slow, so the node in use has twice the time of the other one
				limit := max(least, 2*time.Duration(best)*time.Millisecond)
				end = time.After(time.Until(began.Add(limit)))
			}
		case <-end:
			over = true
		}
		if heard && (over || !asked) && slices.ContainsFunc(rows, func(row tested) bool { return row.delay > 0 }) {
			break
		}
	}
	return 0, append(rows, tested{at: p.chosen})
}

// relieve tries the other sealed ways one after the other, see oneByOne, and the silent one again at the end.
func (p *pilot) relieve() bool {
	silent, queue := p.chosen, slices.Sorted(maps.Keys(p.members))
	slices.SortStableFunc(queue, func(a, b int) int {
		rank := func(at int) int {
			switch {
			case at == silent:
				return 2
			case at < len(p.request.Nodes) && p.request.unverified(at, p.request.Nodes[at]):
				return 1
			}
			return 0
		}
		return rank(a) - rank(b)
	})
	p.rows = nil
	for _, at := range queue {
		p.use(at)
		real := p.test(false)
		p.rows = append(p.rows, tested{at: at, delay: real})
		if real > 0 {
			p.report(real)
			return true
		}
		p.search()
	}
	p.chosen = -1
	p.syncCarrier()
	return false
}

// search tells the parent that no node is in use while the next step takes some seconds. The parent
// ends a start that is silent for half a minute, and a network that answers nothing needs that long.
func (p *pilot) search() {
	p.carrier.Store(-1)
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
	p.syncCarrier()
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
	if request.isSealed() {
		go func() {
			dial := throughCore("n" + strconv.Itoa(at))
			found := seenTrace(dial, traceURL, true)
			if found == nil {
				found = seenTrace(dial, traceTwin, true)
			}
			if found == nil || !found.Warp || request.sameAsFirst(at, found.Address) {
				p.exits <- located{at, round, nil}
				return
			}
			own := false
			view := exit{Address: found.Address, Country: found.Country, Own: &own, Apart: true, Settled: true, Warp: true}
			p.exits <- located{at, round, &view}
		}()
		return
	}
	// A direct question would tell one service both ends. Only compare a pair with a personal exit.
	silent := p.request.Double != nil && !slices.Contains(p.request.Double.Own, at)
	go func() {
		direct := make(chan []*exit, 1)
		if !silent {
			through := "n" + strconv.Itoa(at)
			if p.request.Double != nil {
				through = "" // or one resolver would hear from both ends
			}
			go func() { direct <- myself(through, p.request.Double == nil) }()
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
			here := <-direct
			last.Own = ownAddress(found, here...)
			// Two servers of STUN are enough to open the way, but not to call the address hidden: the network could have written both.
			if last.Own != nil && !*last.Own && !slices.ContainsFunc(here, func(one *exit) bool { return !one.hint }) {
				last.Own, last.Apart = nil, true
			}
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
	p.decide(row.at, row.exit)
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
		if next := p.rankForTask(p.ranked()); len(next) > 0 && next[0] != at {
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
	if p.seen == nil {
		p.seen = map[string]tally{}
	} else {
		clear(p.seen)
	}
	seen, up, down, now := p.seen, int64(0), int64(0), time.Now()
	// Some paths skip clipped entirely. Stale evidence must not keep busy polling on.
	p.short = slices.DeleteFunc(p.short, func(at time.Time) bool { return now.Sub(at) > 30*time.Second })
	p.stuck = false
	through := autoGroup
	if p.group == nil {
		through = openDirect
	}
	statistic.DefaultManager.Range(func(c statistic.Tracker) bool {
		if slices.Contains(c.Chains(), through) {
			info, before := c.Info(), p.traffic[c.ID()]
			f := tally{up: info.UploadTotal.Load(), down: info.DownloadTotal.Load(), moved: before.moved, told: before.told}
			if f.up != before.up || f.down != before.down || f.moved.IsZero() {
				f.moved = now
			}
			if f.down > before.down && f.down >= whole64 {
				p.short, p.carried = p.short[:0], now // this way carries more than the first kilobytes
			}
			if !f.told && f.short() {
				if now.Sub(f.moved) >= 3*glanceBusy {
					f.told = true
					p.noteShort(now)
				} else {
					p.stuck = true // the next looks will tell
				}
			}
			seen[c.ID()] = f
			up, down = up+f.up-before.up, down+f.down-before.down
		}
		return true
	})
	for id, before := range p.traffic {
		if _, open := seen[id]; !open && !before.told && before.short() {
			p.noteShort(now) // closed by the app, which has waited in vain
		}
	}
	p.traffic, p.seen = seen, p.traffic
	p.busy = up > 0 || down > 0
	if down > 0 {
		p.quiet, p.used, p.heard = 0, false, now
	} else if up > 0 || p.quiet > 0 && len(seen) > 0 {
		p.used = true
		p.quiet++
	} else {
		p.quiet = 0 // the last app stopped waiting
	}
	// A long upload is silent as well, so after a good answer the next question waits.
	silent := now.Sub(p.vain) > p.rest() && p.quiet >= int(min(3, max(2, 3*glanceBusy/min(glance, glanceBusy))))
	// Some nodes report an unreachable site in the same way, so a new look at them has to wait.
	if down > 0 {
		p.vains = 0
	} else if hanging.Load() >= 2 && now.Sub(p.vain) > p.rest() {
		silent = true // while others get bytes it is only the site that does not answer
	}
	return silent || p.group != nil && p.group.failed.Load() >= 2 && now.Sub(p.checked) >= p.patience(refusedSoon, refusedLate)
}

// patience is the time between two questions about the same trouble. Each one that was answered well doubles it, because then
// only the site of that app is dead, and an app can ask for a dead site for hours.
func (p *pilot) patience(soon, late time.Duration) time.Duration {
	if asleep.Load() || time.Since(p.heard) < soon { // bytes for another app prove that the way itself is alive
		return late
	}
	return min(soon<<min(p.vains, 5), max(late, 5*time.Minute))
}

// rest is the time after a silence that was none, until the next one is looked at. An app that asks a dead site for hours
// must not cost a question through every server each time.
func (p *pilot) rest() time.Duration {
	return min(2*glance<<min(max(p.vains-1, 0), 5), 5*time.Minute)
}

// tally is what one connection of an app has carried.
type tally struct {
	up, down int64
	moved    time.Time // when its last byte went
	told     bool      // counted as short already
}

const whole64 = 64 << 10

// short tells that a connection has ended or stands still about where filters stop foreign servers.
func (f tally) short() bool { return f.down >= 6<<10 && f.down <= 48<<10 }

func (p *pilot) noteShort(now time.Time) {
	if p.group == nil || p.request.isSealed() {
		return
	}
	if len(p.short) == 3 {
		copy(p.short, p.short[1:])
		p.short = p.short[:2]
	}
	p.short = append(p.short, now)
}

// clipped tells that a filter may have begun to stop connections after their first kilobytes: several have ended there in
// a row and none has got further. Small pages look the same, so a proof follows, and it is seldom while it comes out well.
func (p *pilot) clipped() bool {
	return len(p.short) >= 3 && time.Since(p.short[0]) <= 30*time.Second &&
		p.group != nil && !p.request.isSealed() && time.Since(p.proof) > p.pause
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
	hub := newBesideHub(p.conn, p.group != nil, func() int { return int(p.carrier.Load()) })
	activeBeside.Store(hub)
	defer func() {
		activeBeside.CompareAndSwap(hub, nil)
		hub.stop("ended")
	}()
	go p.request.examine(ctx, p.conn)
	pause, beat := retry, time.Now()
	// A look at a long list of silent servers takes minutes, and the app ends a core that is silent for longer than BEAT_MS.
	alive := func([]tested) { p.beat(&beat) }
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
				if !p.beat(&beat) || p.wait() {
					break
				}
				if p.stalled() && p.now.Real > 0 && time.Since(p.checked) >= p.patience(unservedSoon, unservedLate) {
					p.vain = time.Now()
					p.vains++ // until bytes come back again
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
	if p.chosen >= 0 && p.check() && p.proven() {
		if !p.send() || !p.say('+') {
			return
		}
		p.running = true
		p.syncCarrier()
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
	p.syncCarrier()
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
				if p.request.answers(alive) {
					p.say('!')
					return
				}
			}
			continue
		}
		moved := !leave && position(p.group.now()) != p.chosen
		quiet := p.stalled()
		if !leave && !quiet && !moved && p.running && p.clipped() {
			before := p.chosen
			p.proof, p.short = time.Now(), p.short[:0]
			delete(p.cut, p.chosen)
			p.sample()
			if p.pause = min(max(2*p.pause, cutPause), idle); p.chosen != before || p.cut[p.chosen] {
				p.pause = 0 // the next way is looked at just as soon
			}
			if !p.send() {
				return
			}
			continue
		}
		silence := min(time.Since(p.checked), time.Since(p.heard))
		due := (!asleep.Load() && silence > idle) || p.used && silence > checkup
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
			again := p.request.answers(alive)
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
		if !p.proven() { // another node begins closed as well
			if p.lost(names); p.send() {
				p.say('!')
			}
			return
		}
		if quiet && p.chosen == before {
			p.vain = time.Now()
			p.vains++
		} else if p.chosen != before {
			p.vains = 0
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
	// Without a node the loop skips stalled, so these would keep it polling every second.
	p.busy, p.stuck, p.quiet = false, false, 0
	p.traffic, p.seen, p.short = nil, nil, nil
	p.syncCarrier()
	p.search()
	if p.now.Why = p.doubt; p.doubt == "" {
		p.now.Why = p.request.why(names, "keys")
	}
	p.now.Doubt = p.doubted
}

// answers tells whether any node of the list works again. alive is called again and again meanwhile.
func (r openRequest) answers(alive func([]tested)) bool {
	_, proxies, _ := r.prepare(r.Pick)
	if r.isSealed() {
		rows := oneByOne(context.Background(), nodeTimeout, proxies, r.Prefer-1, false)
		for _, proxy := range proxies {
			proxy.Close()
		}
		return slices.ContainsFunc(rows, func(row tested) bool { return row.delay > 0 })
	}
	rows := surveyed(context.Background(), surveyPace(r.Slow, r.Light, nodeTimeout), proxies, func(int) string { return testURL }, 1, alive)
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
	step := glance
	if p.busy || p.quiet > 0 || p.stuck || len(p.short) > 0 {
		step = min(glance, glanceBusy) // with a dark screen too: that is how a call is held, and it must not stay silent for minutes
	} else if asleep.Load() {
		step = glanceAsleep
	}
	p.learnTask()
	began := time.Now()
	timer := time.NewTimer(step)
	defer timer.Stop()
	select { // whoever has come since the last look has been counted there
	case <-stirred:
	default:
	}
	for {
		select {
		case <-nudge:
			return true
		case <-stirred: // apps begin after a rest, so the next look is due soon
			if step > glanceBusy {
				step = glanceBusy
				timer.Reset(max(0, step-time.Since(began)))
			}
		case <-screenWake:
			return false
		case <-hung:
			return false
		case row := <-p.exits:
			if p.hear(row); p.leave || p.opened() {
				return false // sites would see the phone behind that node, or nobody can tell. Or proven() has what it waits for
			}
		case row := <-p.rings:
			p.picked(row)
		case fit := <-p.fits:
			p.fitted(fit)
		case found := <-p.proofs:
			if p.learn(found); p.leave {
				return false // nothing goes through that node any more, so the next one is due now
			}
		case <-timer.C:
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
