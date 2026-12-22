// SPDX-License-Identifier: GPL-3.0-only
// What the owner of somebody else's server must not get. He reads and changes everything that is not encrypted, so such
// connections end here, inside the phone. And he could put himself between a person and a site, so from time to time
// the core looks at the certificate of a well-known site through him. An own server is never touched.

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
	dice "math/rand/v2"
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

// plainOpen is the decision of the person, until the end of the connection.
var plainOpen atomic.Bool

var (
	errPlain = errors.New("not encrypted")
	errBad   = errors.New("this server has shown false certificates")
)

// sentry stands in the relay. One process has one session, so there is one of them.
type sentry struct {
	strangers       map[int]bool
	notice          []string // two lines for the browser in the language of the person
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
		notice: r.Notice, mark: hex.EncodeToString(noise[:])}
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

func (g *sentry) ban(at int) {
	g.mu.Lock()
	defer g.mu.Unlock()
	g.bad[at] = true
}

// closes tells whether a connection has to end here when it would leave through this node.
func (g *sentry) closes(at int, m *C.Metadata) bool {
	return g.strange(at) && !plainOpen.Load() && slices.Contains(plainPorts, m.DstPort)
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
		if g.closes(used, m) {
			conn.Close()
			return g.answer(r, m), nil
		}
		if g.strange(used) {
			return &listened{Conn: conn, guard: g}, nil
		}
	}
	return conn, nil
}

func (g *sentry) listen(ctx context.Context, r relay, m *C.Metadata) (C.PacketConn, error) {
	at := r.current()
	if g.banned(at) {
		return nil, errBad
	}
	if g.closes(at, m) {
		g.stopped.Add(1)
		return refusing.ListenPacketContext(ctx, m)
	}
	conn, err := r.ProxyAdapter.ListenPacketContext(ctx, m)
	if err != nil {
		return nil, err
	}
	for _, name := range conn.Chains() {
		if used := position(name); g.banned(used) || g.closes(used, m) {
			conn.Close()
			return nil, errPlain
		}
	}
	return conn, nil
}

// listened hears the first word of a connection through a stranger. A page without encryption begins with the name of a
// method, on whatever port.
type listened struct {
	C.Conn
	guard *sentry
	begun bool
}

var spoken = [][]byte{[]byte("GET "), []byte("POST "), []byte("HEAD "), []byte("PUT "), []byte("DELETE "), []byte("OPTIONS "),
	[]byte("PATCH "), []byte("PRI * HTTP/2")}

// readable stands in the request of a browser for a page, and hardly ever in that of an app in the background.
const readable = "text/html"

func (h *listened) allows(first []byte) bool {
	if h.begun || len(first) == 0 {
		return true
	}
	h.begun = true
	if plainOpen.Load() {
		return true
	}
	for _, word := range spoken {
		if rest, found := bytes.CutPrefix(first, word); found && (len(rest) == 0 || bytes.IndexByte([]byte("/*h\r"), rest[0]) >= 0) {
			h.guard.stopped.Add(1)
			if bytes.Contains(first, []byte(readable)) {
				h.guard.pages.Add(1)
			}
			h.Close()
			return false
		}
	}
	return true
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
	if err == nil && !slices.ContainsFunc(spoken, func(word []byte) bool { return bytes.HasPrefix(word, first) }) {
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
	proofEvery   = 5 * time.Minute // and up to twice as long, while the connection is in use
	inUse        = int64(64 << 10) // bytes since the last look. A phone at rest asks nothing
)

// finding is what a look at the certificates through one node has shown.
type finding struct {
	at     int
	word   string // genuine, partly, forged, doubt, unclear or silent
	sites  []int  // positions of the watched sites whose certificate was good
	opened []int  // of siteURLs: opened through this node. Only of the first look
	closed bool   // a page without encryption was stopped in this process
	first  bool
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

// examine looks at sites through a node until one of them is genuine, or two of them are not. An expired certificate
// says nothing: the clock of the phone may be wrong. A false one counts only for a site that this phone has already
// recognised (known) or recognises through another server (control), because an old phone does not know every issuer.
func examine(through, control dialing, known []int, wait time.Duration) (word string, good []int) {
	var sure, strange []int
	for _, at := range dice.Perm(len(watchedSites)) {
		switch witness(through, watchedSites[at], wait) {
		case "ok":
			good = append(good, at)
		case "untrusted", "mismatch":
			if slices.Contains(known, at) {
				sure = append(sure, at)
			} else {
				strange = append(strange, at)
			}
		}
		if len(sure) == 2 {
			return "forged", nil
		}
		if len(good) > 0 && len(sure) == 0 {
			return "genuine", good
		}
	}
	if len(good) > 0 {
		return "partly", good
	}
	if len(sure)+len(strange) < 2 {
		return map[bool]string{true: "unclear", false: "silent"}[len(sure)+len(strange) == 1], nil
	}
	same := false
	for _, at := range strange {
		if control == nil || len(sure) == 2 {
			break
		}
		switch witness(control, watchedSites[at], wait) {
		case "ok":
			sure = append(sure, at)
		case "untrusted", "mismatch":
			same = true
		}
	}
	switch {
	case len(sure) >= 2:
		return "forged", nil
	case same:
		return "unclear", nil // another server shows the same, so the reason is not this one
	}
	return "doubt", nil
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

// carries tells whether pages really come through a server, before anybody is connected to it. The small test page alone
// proves little, so one of the well-known sites has to open too. The second one is for a site that refuses this address.
func carries(dial dialing, address string) bool {
	if trip(dial, address, nodeTimeout, true) == halfway {
		return false
	}
	order := dice.Perm(len(siteURLs))
	for _, at := range order[:min(2, len(order))] {
		if visited(dial, siteURLs[at]) {
			return true
		}
	}
	return len(order) == 0
}

// watch starts a look at the certificates when it is due. While nobody uses the connection nothing is asked.
func (p *pilot) watch() {
	g := ward.Load()
	at := p.chosen
	if p.looking || at < 0 || !g.strange(at) || p.members[at] == nil {
		return
	}
	first := p.proved != at
	_, down := statistic.DefaultManager.Total()
	if !first && (time.Now().Before(p.due) || down-p.loaded < inUse) {
		return
	}
	p.looking, p.proved, p.loaded = true, at, down
	p.due = time.Now().Add(proofEvery + dice.N(proofEvery))
	var control dialing
	for _, other := range p.ranked() {
		if other != at && !g.banned(other) {
			control = via(p.members[other])
			break
		}
	}
	through, known := via(p.members[at]), p.request.Proven
	go func() {
		found := finding{at: at, first: first, closed: !plainOpen.Load() && g.proven(throughCore(autoGroup))}
		found.word, found.sites = examine(through, control, known, nodeTimeout)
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

// learn takes the result and tells the parent. After false certificates nothing goes through the node any more.
func (p *pilot) learn(found finding) {
	p.looking = false
	if p.members[found.at] == nil {
		return
	}
	if found.word == "doubt" && p.request.Tired {
		found.word = "unclear"
	}
	for _, site := range found.sites {
		if !slices.Contains(p.request.Proven, site) {
			p.request.Proven = append(p.request.Proven, site)
		}
	}
	told := &attested{found.at, found.word, found.sites, found.opened, found.first, found.closed}
	if found.word != "forged" && found.word != "doubt" {
		p.now.Proof = told
		p.send()
		return
	}
	ward.Load().ban(found.at)
	p.request.Bad = append(p.request.Bad, found.at)
	delete(p.members, found.at)
	name := "n" + strconv.Itoa(found.at)
	statistic.DefaultManager.Range(func(c statistic.Tracker) bool {
		if slices.Contains(c.Chains(), name) {
			c.Close()
		}
		return true
	})
	if found.at == p.chosen {
		p.chosen, p.leave = -1, true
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
