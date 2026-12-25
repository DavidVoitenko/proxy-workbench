// SPDX-License-Identifier: GPL-3.0-only
// What the owner of somebody else's server must not get. He reads and changes everything that is not encrypted, so such
// connections end here, inside the phone. And he could put himself between a person and a site, so from time to time
// the core looks at the certificates of well-known sites through him. An own server is never touched.

package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/rand"
	"encoding/hex"
	"errors"
	"fmt"
	"html"
	"io"
	chance "math/rand/v2"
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

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/common/buf"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/tunnel/statistic"
)

// Files, terminals, mail, pages, directories, devices of a home and distant screens: on these ports passwords and
// contents travel as they are, or a server in between can turn the encryption off.
var plainPorts = []uint16{21, 23, 25, 80, 110, 143, 389, 587, 1883, 5900, 8080}

// plainOpen is the decision of the person, until the end of the connection. After it is taken back, recheck asks for a look
// at once, because the page shows only what has been tried since then.
var plainOpen, recheck atomic.Bool

var (
	errPlain = errors.New("not encrypted")
	errBad   = errors.New("this server has shown false certificates")
	errSpare = errors.New("this site does not go through a stranger")
)

// sentry stands in the relay. One process has one session, so there is one of them.
type sentry struct {
	strangers       map[int]bool
	spared          map[string]bool // see sparing
	kept            []string        // sites of the person, whose own lists decide
	notice          []string        // two lines for the browser in the language of the person
	stopped, raised atomic.Int32
	pages           atomic.Int32 // of `stopped`: a person was going to read them in a browser
	mark            string       // proves that an answer comes from here
	mu              sync.Mutex
	bad             map[int]bool
	secure          map[string]trial // hosts that were asked for an encrypted page
	sent            map[string]trial // pages that were sent on to it
}

type trial struct {
	at    time.Time
	good  bool
	count int
}

var ward atomic.Pointer[sentry]

func (r openRequest) sentry() *sentry {
	var noise [16]byte
	rand.Read(noise[:])
	g := &sentry{strangers: map[int]bool{}, bad: map[int]bool{}, secure: map[string]trial{}, sent: map[string]trial{},
		notice: r.Notice, mark: hex.EncodeToString(noise[:]), spared: map[string]bool{}, kept: slices.Concat(r.Domains, r.Direct)}
	for _, name := range r.Spared {
		g.spared[name] = true
	}
	for _, at := range r.Strangers {
		g.strangers[at] = true
	}
	for _, at := range r.Bad {
		g.bad[at] = true
	}
	return g
}

func (g *sentry) strange(at int) bool { return g != nil && g.strangers[at] }

func (g *sentry) banned(at int) bool {
	if g == nil {
		return false
	}
	g.mu.Lock()
	defer g.mu.Unlock()
	return g.bad[at]
}

func (g *sentry) ban(group []int) {
	g.mu.Lock()
	defer g.mu.Unlock()
	for _, at := range group {
		if g.strange(at) {
			g.bad[at] = true
		}
	}
}

// hangUp ends the connections that go through some of the nodes.
func hangUp(through func(at int) bool) {
	statistic.DefaultManager.Range(func(c statistic.Tracker) bool {
		if slices.ContainsFunc(c.Chains(), func(name string) bool { return through(position(name)) }) {
			c.Close()
		}
		return true
	})
}

// shut closes connections without encryption again. One that has begun meanwhile would go on, so everything through a
// stranger begins anew, and only what may pass comes back.
func (g *sentry) shut() {
	plainOpen.Store(false)
	recheck.Store(true)
	hangUp(g.strange)
}

// closes tells whether a connection has to end here when it would leave through this node.
func (g *sentry) closes(at int, m *C.Metadata) bool {
	return g.strange(at) && !plainOpen.Load() && slices.Contains(plainPorts, m.DstPort)
}

// spares tells whether this connection has to go past the server, because the server belongs to a stranger and the site is a
// bank or the like. What the core itself asks carries no account.
func (g *sentry) spares(at int, m *C.Metadata) bool {
	if !g.strange(at) || len(g.spared) == 0 || m.Type == C.INNER {
		return false
	}
	host := strings.ToLower(strings.TrimSuffix(m.RuleHost(), "."))
	for rest := host; rest != ""; _, rest, _ = strings.Cut(rest, ".") {
		if g.spared[rest] {
			return !slices.ContainsFunc(g.kept, func(site string) bool { return under(host, site) })
		}
	}
	return false
}

// refusing is the name under which the counters of the core see such a connection.
var refusing = outbound.NewReject()

// dial opens a connection through the group. The group may move between the question which node it uses and the
// connection, so the chain of the connection is looked at as well.
func (g *sentry) dial(ctx context.Context, r relay, m *C.Metadata) (C.Conn, error) {
	at := r.current()
	if g.banned(at) {
		return nil, errBad
	}
	if g.spares(at, m) { // the group has moved to a stranger since the rules were asked
		return past{outbound.NewDirect()}.DialContext(ctx, m)
	}
	if g.closes(at, m) {
		return g.answer(r, m), nil
	}
	conn, err := r.ProxyAdapter.DialContext(ctx, m)
	if err != nil || g == nil {
		return conn, err
	}
	for _, name := range conn.Chains() {
		used := position(name)
		if g.banned(used) {
			conn.Close()
			return nil, errBad
		}
		if g.spares(used, m) {
			conn.Close()
			return past{outbound.NewDirect()}.DialContext(ctx, m)
		}
		if g.closes(used, m) {
			conn.Close()
			return g.answer(r, m), nil
		}
		if g.strange(used) {
			return &listened{Conn: conn, guard: g, plain: slices.Contains(plainPorts, m.DstPort)}, nil
		}
	}
	return conn, nil
}

func (g *sentry) listen(ctx context.Context, r relay, m *C.Metadata) (C.PacketConn, error) {
	at := r.current()
	if g.banned(at) {
		return nil, errBad
	}
	if g.spares(at, m) {
		return nil, errSpare
	}
	if g.closes(at, m) {
		g.stopped.Add(1)
		return refusing.ListenPacketContext(ctx, m)
	}
	conn, err := r.ProxyAdapter.ListenPacketContext(ctx, m)
	if err != nil || g == nil {
		return conn, err
	}
	for _, name := range conn.Chains() {
		used := position(name)
		if g.banned(used) || g.spares(used, m) || g.closes(used, m) {
			conn.Close()
			return nil, errPlain
		}
		if g.strange(used) {
			return &sifted{PacketConn: conn, guard: g}, nil
		}
	}
	return conn, nil
}

// sifted looks at every datagram of a socket. An app may send to many places from one, and the core asks here only about the
// first of them.
type sifted struct {
	C.PacketConn
	guard *sentry
	told  atomic.Bool // the socket counts once, however often the app repeats itself
}

func (s *sifted) WriteTo(b []byte, to net.Addr) (int, error) {
	if !plainOpen.Load() && slices.Contains(plainPorts, portOf(to)) {
		if !s.told.Swap(true) {
			s.guard.stopped.Add(1)
		}
		return 0, errPlain
	}
	return s.PacketConn.WriteTo(b, to)
}

func portOf(address net.Addr) uint16 {
	if udp, ok := address.(*net.UDPAddr); ok {
		return uint16(udp.Port)
	}
	_, text, _ := net.SplitHostPort(address.String())
	port, _ := strconv.ParseUint(text, 10, 16)
	return uint16(port)
}

// listened hears the first word of a connection through a stranger. A page without encryption begins with a method, on
// whatever port.
type listened struct {
	C.Conn
	guard *sentry
	plain bool // of one of the ports above, opened while the person allowed them
	begun bool
	head  []byte // the beginning of a request, when an app writes it in pieces
}

const longestMethod = 20

// requested tells whether these first bytes ask for a page: a method, a space and an address. No list of methods is enough,
// because files over the web (WebDAV) have a dozen of their own, with the password in every request. `perhaps`: the next
// bytes decide, and until then nothing but the name of a method has been said.
func requested(head []byte) (page, perhaps bool) {
	end := bytes.IndexFunc(head, func(r rune) bool { return (r < 'A' || r > 'Z') && r != '-' })
	if end < 0 {
		return false, len(head) <= longestMethod
	}
	if end < 3 || end > longestMethod || head[end] != ' ' {
		return false, false
	}
	target := head[end+1:]
	if len(target) == 0 {
		return false, true
	}
	if first := target[0]; first == '/' || first == '*' || string(head[:end]) == http.MethodConnect && (first == '[' || first >= '0' && first <= '9' || first|32 >= 'a' && first|32 <= 'z') {
		return true, false
	}
	for _, scheme := range []string{"http://", "https://"} {
		size := min(len(scheme), len(target))
		if strings.EqualFold(string(target[:size]), scheme[:size]) {
			page, perhaps = page || size == len(scheme), perhaps || size < len(scheme)
		}
	}
	return page, perhaps && !page
}

// readable stands in the request of a browser for a page, and hardly ever in that of an app in the background.
const readable = "text/html"

func (h *listened) allows(first []byte) bool {
	if h.begun || len(first) == 0 {
		return true
	}
	h.head = append(h.head, first[:min(len(first), longestMethod+len(" https://"))]...)
	page, perhaps := requested(h.head)
	if !h.plain && perhaps {
		return true
	}
	h.begun = true
	if plainOpen.Load() {
		return true
	}
	if h.plain { // they were closed again before the first word
		h.guard.stopped.Add(1)
		h.Close()
		return false
	}
	if page {
		h.guard.stopped.Add(1)
		if bytes.Contains(first, []byte(readable)) {
			h.guard.pages.Add(1)
		}
		h.Close()
	}
	return !page
}

func (h *listened) Write(b []byte) (int, error) {
	if !h.allows(b) {
		return 0, errPlain
	}
	return h.Conn.Write(b)
}

func (h *listened) WriteBuffer(b *buf.Buffer) error {
	if !h.allows(b.Bytes()) {
		b.Release()
		return errPlain
	}
	return h.Conn.WriteBuffer(b)
}

// Upstream lets the core ask the connection inside whether it waits for the first bytes.
func (h *listened) Upstream() any           { return h.Conn }
func (h *listened) ReaderReplaceable() bool { return true }
func (h *listened) WriterReplaceable() bool { return h.begun }

// answer takes the place of the site. Nothing of the connection leaves the phone.
func (g *sentry) answer(r relay, m *C.Metadata) C.Conn {
	if m.DstPort != 80 && m.DstPort != 8080 {
		g.stopped.Add(1)
		conn, _ := refusing.DialContext(context.Background(), m)
		return conn
	}
	near, far := net.Pipe()
	go g.serve(far, via(r.ProxyAdapter), m.DstPort == 80)
	return outbound.NewConn(near, refusing)
}

const selfTest = "stop.invalid" // no such name can exist, and the request never leaves

// serve sends a browser to the encrypted page of the same site when there is one. Otherwise it says what has happened.
func (g *sentry) serve(conn net.Conn, dial dialing, usual bool) {
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(20 * time.Second))
	input := bufio.NewReader(io.LimitReader(conn, maxHeader))
	// Messengers try port 80 as well, with an encryption of their own. They hear at once that they need another port.
	first, err := input.Peek(4)
	if page, perhaps := requested(first); err == nil && !page && !perhaps {
		err = errPlain
	}
	var ask *http.Request
	if err == nil {
		ask, err = http.ReadRequest(input)
	}
	if err != nil {
		g.stopped.Add(1)
		return
	}
	go io.Copy(io.Discard, conn) // whatever the app wanted to send
	host, valid := "", false
	if address, err := url.Parse("http://" + ask.Host); err == nil && (address.Port() == "" || address.Port() == "80") {
		host, valid = hostName(address.Hostname())
	}
	_, literal := netip.ParseAddr(host)
	path := ask.URL.RequestURI()
	if own := host == selfTest; usual && valid && !own && literal != nil && (ask.Method == http.MethodGet || ask.Method == http.MethodHead) &&
		g.encrypted(host, dial) && !g.returned(host+path) {
		g.raised.Add(1)
		fmt.Fprintf(conn, "HTTP/1.1 307 Temporary Redirect\r\nLocation: https://%s%s\r\nCache-Control: no-store\r\nContent-Length: 0\r\nConnection: close\r\n\r\n",
			host, path)
		return
	} else if !own {
		g.stopped.Add(1)
		if strings.Contains(ask.Header.Get("Accept"), readable) {
			g.pages.Add(1)
		}
	}
	page := g.page()
	fmt.Fprintf(conn, "HTTP/1.1 403 Forbidden\r\nContent-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\nX-Workbench: %s\r\nContent-Length: %d\r\nConnection: close\r\n\r\n",
		map[bool]string{true: g.mark, false: "stopped"}[host == selfTest], len(page))
	if ask.Method != http.MethodHead {
		io.WriteString(conn, page)
	}
}

func (g *sentry) page() string {
	title, text := "This page was stopped", "It is not encrypted. The owner of the server could read and change it."
	if len(g.notice) == 2 {
		title, text = g.notice[0], g.notice[1]
	}
	title, text = html.EscapeString(title), html.EscapeString(text)
	return `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>` + title +
		`</title><style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#05090d;color:#eef5f3;font:17px/1.5 system-ui,sans-serif}` +
		`main{max-width:26em;padding:28px}h1{font-size:26px;line-height:1.2;margin:0 0 14px}p{margin:0;color:#a9b8b5}</style><main><h1>` + title + `</h1><p>` + text + `</p></main>`
}

// encrypted tells whether the site has the same thing on its encrypted port, with a certificate that is its own.
func (g *sentry) encrypted(host string, dial dialing) bool {
	g.mu.Lock()
	known, found := g.secure[host]
	g.mu.Unlock()
	if found && time.Since(known.at) < 10*time.Minute {
		return known.good
	}
	conn, m, _ := reach(dial, "https://"+net.JoinHostPort(host, strconv.Itoa(securePort)), nodeTimeout)
	if conn != nil {
		m.Close()
	}
	g.mu.Lock()
	defer g.mu.Unlock()
	if len(g.secure) > 256 {
		clear(g.secure)
	}
	g.secure[host] = trial{at: time.Now(), good: conn != nil}
	return conn != nil
}

// returned notices a site that sends its encrypted page back to the one without encryption.
func (g *sentry) returned(address string) bool {
	g.mu.Lock()
	defer g.mu.Unlock()
	if len(g.sent) > 256 {
		clear(g.sent)
	}
	before := g.sent[address]
	if time.Since(before.at) > 20*time.Second {
		before.count = 0
	}
	g.sent[address] = trial{at: time.Now(), count: before.count + 1}
	return before.count >= 2 // a browser may ask twice for a good reason
}

// proven opens a page without encryption the way an app does. Only the answer of this very process counts.
func (g *sentry) proven(dial dialing) bool {
	conn, err := dial(context.Background(), selfTest, 80)
	if err != nil {
		return false
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(nodeTimeout))
	ask, _ := http.NewRequest(http.MethodGet, "http://"+selfTest+"/", nil)
	if ask.Write(conn) != nil {
		return false
	}
	reply, err := http.ReadResponse(bufio.NewReader(io.LimitReader(conn, 16<<10)), ask)
	return err == nil && reply.StatusCode == http.StatusForbidden && reply.Header.Get("X-Workbench") == g.mark
}

// ---- Certificates ----

// Variables only for the loopback tests.
var (
	securePort = 443
	// Sites with certificates of different issuers, all of them known to every Android since version 10.
	watchedSites = []string{"www.wikipedia.org", "www.apple.com", "github.com", "www.mozilla.org", "www.microsoft.com", "www.cloudflare.com"}
	proofEvery   = 5 * time.Minute  // and up to twice as long, while the connection is in use
	muteEvery    = 30 * time.Second // while none of the sites answers
	inUse        = int64(64 << 10)  // bytes since the last look. A phone at rest asks nothing
)

// mutes are the looks in a row without any answer after which a server is left: whoever refuses just these sites hides something.
const mutes = 3

// finding is what a look at the certificates through one node has shown.
type finding struct {
	at     int
	word   string // genuine, forged, doubt, unclear or silent. learn() makes mute of the last one
	sites  []int  // positions of the watched sites whose certificate was good
	lost   []int  // sites that the phone knew and nobody could confirm. They are not known any more
	opened []int  // of siteURLs: opened through this node. Only of the first look
	closed bool   // a page without encryption was stopped in this process
	first  bool
	works  bool // of a silent one: the node opens the test page all the same
}

// witness asks for the certificate of one site.
func witness(dial dialing, site string, wait time.Duration) string {
	ctx, cancel := context.WithTimeout(context.Background(), wait)
	defer cancel()
	conn, err := dial(ctx, site, securePort)
	if err != nil {
		return "silent"
	}
	defer conn.Close()
	l := live{wait: wait, roots: testRoots}
	secure, outcome := l.handshake(&meter{Conn: conn}, site, l.pool(false))
	if secure != nil {
		return "ok"
	}
	return outcome
}

// examine asks for the certificates of all watched sites through a node. They are genuine only when none of them was false.
// An expired one says nothing: the clock of the phone may be wrong. A false one is certain when the phone recognises the site
// through another server (judges), and nearly so when it has recognised it lately (known). Of a site that is new to it an old
// phone may just not know the issuer. That cannot be so with many of them: the same list of issuers has accepted the test
// page through this very node.
func examine(through dialing, judges []dialing, known []int, wait time.Duration) (word string, good, lost []int) {
	words := make([]string, len(watchedSites))
	var group sync.WaitGroup
	for at, site := range watchedSites {
		group.Go(func() { words[at] = witness(through, site, wait) })
	}
	group.Wait()
	var odd, proved, strange []int
	for at, word := range words {
		if word == "ok" {
			good = append(good, at)
		} else if foreign(word) {
			odd = append(odd, at)
		}
	}
	if len(odd) == 0 {
		return map[bool]string{true: "genuine", false: "silent"}[len(good) > 0], good, nil
	}
	for _, at := range odd {
		group.Go(func() { words[at] = askOthers(judges, watchedSites[at], wait) })
	}
	group.Wait()
	for _, at := range odd {
		switch word := words[at]; {
		case word == "ok":
			proved = append(proved, at)
		case word == "" && slices.Contains(known, at):
			lost = append(lost, at)
		case word == "":
			strange = append(strange, at)
		}
	}
	switch {
	case len(proved)+len(lost) >= 2, len(proved) == 1 && foreign(witness(through, watchedSites[proved[0]], wait)):
		return "forged", good, nil
	case len(proved)+len(lost) == 1, len(odd) >= 3, len(strange) == 2 && len(good) == 0:
		return "doubt", good, lost // when the site itself has changed, the next server is not blamed for it
	}
	return "unclear", good, nil
}

func foreign(word string) bool { return word == "untrusted" || word == "mismatch" }

// askOthers asks the other servers for a site until one of them can tell. Empty when none does.
func askOthers(judges []dialing, site string, wait time.Duration) string {
	for _, judge := range judges {
		if word := witness(judge, site, wait); word == "ok" || foreign(word) {
			return word
		}
	}
	return ""
}

// visited opens the pages that people want, with a checked certificate. A page of refusal is not the site.
func visited(dial dialing, address string) bool {
	stream, m, target := reach(dial, address, nodeTimeout)
	if stream == nil {
		return false
	}
	defer m.Close()
	m.expect(nodeTimeout)
	page, _ := request(stream, m, target.Host, target.RequestURI(), false)
	return page.Status > 0 && page.Status < 400 && !page.BlockPage && !page.Captcha && (page.Outcome == "complete" || page.Outcome == "sample")
}

// watch starts a look at the certificates when it is due. While nobody uses the connection nothing is asked.
func (p *pilot) watch() {
	g := ward.Load()
	at := p.chosen
	if p.looking || at < 0 || !g.strange(at) || p.members[at] == nil {
		return
	}
	first := p.proved != at
	if first {
		p.mute = 0
	}
	_, down := statistic.DefaultManager.Total()
	if now := recheck.Swap(false); !first && !now && (time.Now().Before(p.due) || p.mute == 0 && down-p.loaded < inUse) {
		return
	}
	p.looking, p.proved, p.loaded = true, at, down
	p.due = time.Now().Add(proofEvery + chance.N(proofEvery))
	var judges []dialing
	for _, other := range p.ranked() {
		if other != at && !g.banned(other) && len(judges) < 2 {
			judges = append(judges, via(p.members[other]))
		}
	}
	through, known := via(p.members[at]), slices.Clone(p.request.Proven)
	go func() {
		found := finding{at: at, first: first, closed: !plainOpen.Load() && g.proven(throughCore(autoGroup))}
		found.word, found.sites, found.lost = examine(through, judges, known, nodeTimeout)
		if found.word == "silent" {
			found.works = trip(through, testURL, nodeTimeout, false) > 0
		}
		if first && found.word != "forged" && found.word != "doubt" {
			var group sync.WaitGroup
			good := make([]bool, len(siteURLs))
			for site, address := range siteURLs {
				group.Go(func() { good[site] = visited(through, address) })
			}
			group.Wait()
			for site := range good {
				if good[site] {
					found.opened = append(found.opened, site)
				}
			}
		}
		p.proofs <- found
	}()
}

// learn takes the result and tells the parent. After false certificates nothing goes through the node any more, and neither
// when it opens other pages but refuses all the watched sites again and again.
func (p *pilot) learn(found finding) {
	p.looking = false
	if p.members[found.at] == nil {
		return
	}
	if found.word != "silent" {
		p.mute = 0
	} else if p.due = time.Now().Add(muteEvery); found.works {
		if p.mute++; p.mute >= mutes {
			found.word = "mute"
		}
	}
	for _, site := range found.sites {
		if !slices.Contains(p.request.Proven, site) {
			p.request.Proven = append(p.request.Proven, site)
		}
	}
	p.request.Proven = slices.DeleteFunc(p.request.Proven, func(site int) bool { return slices.Contains(found.lost, site) })
	told := &attested{found.at, found.word, found.sites, found.lost, found.opened, found.first, found.closed}
	if found.word != "forged" && found.word != "doubt" && found.word != "mute" {
		p.now.Proof = told
		p.send()
		return
	}
	g := ward.Load()
	closed := []int{found.at}
	for _, aliases := range p.request.Aliases {
		if slices.Contains(aliases, found.at) {
			closed = aliases
			break
		}
	}
	g.ban(closed)
	for _, at := range closed {
		if g.banned(at) {
			p.request.Bad = append(p.request.Bad, at)
			delete(p.members, at)
		}
	}
	hangUp(g.banned)
	if g.banned(p.chosen) {
		p.chosen, p.leave = -1, true
		p.syncCarrier()
		p.now = p.view(-1, p.rows)
	}
	p.now.Proof = told
	p.send()
}

// attested is a proof for the parent.
type attested struct {
	At     int    `json:"at"`
	Word   string `json:"word"`
	Sites  []int  `json:"sites,omitempty"`
	Lost   []int  `json:"lost,omitempty"`
	Opened []int  `json:"opened,omitempty"`
	First  bool   `json:"first,omitempty"`
	Closed bool   `json:"closed,omitempty"`
}

// counted are connections without encryption that ended here, those that were sent to the encrypted page, and how many of
// the first ones were pages in a browser.
func (g *sentry) counted() (row [3]int32) {
	if g != nil {
		row = [3]int32{g.stopped.Load(), g.raised.Load(), g.pages.Load()}
	}
	return
}
