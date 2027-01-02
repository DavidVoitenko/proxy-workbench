// SPDX-License-Identifier: GPL-3.0-only
// One question about the network under the VPN, answered by a child process without a
// TUN. Every socket is bound by the app to the network it shows, so an answer never
// describes the tunnel.

package main

import (
	"context"
	"crypto/tls"
	"encoding/binary"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"slices"
	"strings"
	"sync"
	"syscall"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	C "github.com/metacubex/mihomo/constant"
)

// lookRequest carries one of nine kinds: site, allowed, entry, fetch, lists, names, services, proxies or warp.
type lookRequest struct {
	Kind    string
	Host    string // site
	Port    int
	Country string // site and allowed: two letters or empty
	HasNode bool   // for the advice
	Task    *entryTask
	Fetch   *fetchTask
	Lists   *gatherTask
	Proxies *proxyTask
	Warp    *warpTask
	Tor     *torTask         // fetch and lists: the session goes through Tor, and a node of that kind uses it too
	Nodes   []map[string]any // fetch, lists and warp: used when the direct way is closed
	Names   []string         // names: of servers that need an address before the resolvers are closed
	// services: through the first of Nodes, or without one as this phone itself is seen.
	Services []need
	Trace    string
	// DNS of the physical network, for fetch, lists, names and services.
	Resolvers []string
	Strangers []int // positions in Nodes, as in openRequest
	// The person has chosen two servers in a row, so nobody is asked who also hears from the second one.
	Apart bool
	// The only node is a pair, and its second server belongs to the person.
	Own bool
}

// open is the same request for the core. The pair of a running session carries a download as it carries everything else.
func (r lookRequest) open() openRequest {
	if r.Apart {
		stayApart()
	}
	request := openRequest{Nodes: r.Nodes, Pick: -1, Resolvers: r.Resolvers, Strangers: r.Strangers}
	if len(r.Nodes) != 1 || r.Nodes[0][before] == nil {
		return request
	}
	request.Double = &quest{Sealed: r.Nodes[0]["type"] == "wireguard"}
	if r.Own {
		request.Double.Own = []int{0}
	}
	return request.paired()
}

// desk asks the app for answers of Android's resolver, which the core cannot reach.
type desk struct {
	conn    net.Conn
	mu      sync.Mutex
	last    int
	waiting map[int]chan answers
}

func frame(tag byte, value any) []byte {
	body, _ := json.Marshal(value)
	return append(binary.BigEndian.AppendUint32([]byte{tag}, uint32(len(body))), body...)
}

func (d *desk) ask(ctx context.Context, name string) answers {
	reply := make(chan answers, 1)
	d.mu.Lock()
	d.last++
	id := d.last
	d.waiting[id] = reply
	d.mu.Unlock()
	defer func() {
		d.mu.Lock()
		defer d.mu.Unlock()
		delete(d.waiting, id)
	}()
	if _, err := d.conn.Write(frame('D', map[string]any{"id": id, "name": name})); err != nil {
		return answers{Outcome: "dns_error"}
	}
	select {
	case found := <-reply:
		return found
	case <-ctx.Done():
		return answers{Outcome: "timeout"}
	}
}

// answer reads one reply. An address that is not a literal one is dropped.
func (d *desk) answer(conn io.Reader) bool {
	var reply struct {
		ID int
		answers
	}
	if !framed(conn, &reply) {
		return false
	}
	reply.Addresses = slices.DeleteFunc(distinct(reply.Addresses), func(ip string) bool { return !literal(ip) })
	if reply.Outcome == "ok" && len(reply.Addresses) == 0 {
		reply.Outcome = "no_data"
	}
	d.mu.Lock()
	defer d.mu.Unlock()
	if waiting := d.waiting[reply.ID]; waiting != nil {
		waiting <- reply.answers
		delete(d.waiting, reply.ID)
	}
	return true
}

func runLook(conn *net.UnixConn) {
	var r lookRequest
	if !framed(conn, &r) {
		return
	}
	conn.SetDeadline(time.Time{})
	questions := &desk{conn: conn, waiting: map[int]chan answers{}}
	guard(conn, true, questions)
	var running *gateway
	if r.Tor != nil {
		if running = r.Tor.running(); running != nil {
			nodeTimeout = max(nodeTimeout, torTimeout/2)
		}
	}
	network, request := live{wait: nodeTimeout, roots: testRoots, ask: questions.ask}, r.open()
	request.gate = running
	var result any
	switch r.Kind {
	case "site":
		host, ok := hostName(r.Host)
		if !ok || r.Port < 1 || r.Port > 65535 {
			return
		}
		request.install()
		result = network.explain(host, r.Port, r.Country, r.HasNode)
	case "allowed":
		result = look(network, r.Country)
	case "entry":
		if r.Task == nil || !r.Task.valid() {
			return
		}
		result = r.Task.run(network.greet)
	case "fetch":
		if r.Fetch == nil || len(r.Nodes) > maxNodes {
			return
		}
		result = r.Fetch.run(request, conn)
	case "lists":
		if r.Lists == nil || !r.Lists.valid() || len(r.Nodes) > maxNodes {
			return
		}
		bindTime = 20 * time.Second
		result = r.Lists.run(request, conn)
	case "proxies":
		if r.Proxies == nil || !r.Proxies.valid() || len(r.Nodes) > maxNodes {
			return
		}
		result = r.Proxies.run(context.Background(), request, conn)
	case "warp":
		if r.Warp == nil || len(r.Nodes) > maxNodes {
			return
		}
		result = r.Warp.run(request, conn)
	case "names":
		if len(r.Names) > maxNodes {
			return
		}
		names, _ := request.install()
		result = addresses(names, r.Names)
	case "services":
		if len(r.Services) == 0 || !validNeeds(r.Services, r.Trace) || len(r.Nodes) > 1 {
			return
		}
		request.install()
		dial := via(outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}))
		if len(r.Nodes) > 0 {
			_, proxies, _ := request.prepare(-1)
			if proxies[0] == nil {
				return
			}
			dial = via(C.ProxyAdapter(proxies[0]))
		}
		result = answersOf(r.Services, r.Trace, consult(dial))
	default:
		return
	}
	_, _ = conn.Write(frame('R', result))
}

// addresses finds one public IPv4 address for every name. A name without one is missing.
func addresses(names *ordered, wanted []string) map[string]string {
	found, places := map[string]string{}, make(chan struct{}, 16)
	var mu sync.Mutex
	var group sync.WaitGroup
	for _, name := range wanted {
		group.Go(func() {
			places <- struct{}{}
			defer func() { <-places }()
			ctx, cancel := context.WithTimeout(context.Background(), nodeTimeout)
			defer cancel()
			list, err := names.LookupIPv4(ctx, name)
			if at := slices.IndexFunc(list, public); err == nil && at >= 0 {
				mu.Lock()
				defer mu.Unlock()
				found[name] = list[at].Unmap().String()
			}
		})
	}
	group.Wait()
	return found
}

func public(ip netip.Addr) bool {
	ip = ip.Unmap()
	for _, prefix := range append(strings.Fields(private), "0.0.0.0/8", "198.18.0.0/15", "240.0.0.0/4") {
		if netip.MustParsePrefix(prefix).Contains(ip) {
			return false
		}
	}
	return ip.Is4()
}

// explained adds to the report what a person can do, and whether the bypass opens the site here.
type explained struct {
	siteReport
	Advice []advice `json:"advice"`
	Bypass string   `json:"bypass"` // opens, fails or empty when it was not tried
	Form   int      `json:"form"`   // of the divided first bytes that opened it, from 1 to 3
}

func (l live) explain(host string, port int, country string, node bool) explained {
	result := explained{siteReport: newInquiry(l).diagnose(host, port, country)}
	result.Advice = result.advise(node)
	target := host
	if result.Redirect != nil {
		target = *result.Redirect
	}
	// Divided bytes and encrypted DNS are what this app can do without a server, so try them
	// instead of promising. Behind a middlebox they would only hide its certificate.
	closed := slices.ContainsFunc(result.codes(), func(code string) bool {
		return is([]string{"dns_poisoned", "sni_blocked", "block_page", "throttled", "ip_blocked"}, code)
	}) || result.Code == "unknown" && !slices.ContainsFunc(result.Evidence, func(p proof) bool { return p.Stage == "http" && p.Outcome == "ok" })
	if closed && port == 443 && !literal(target) && !is(result.codes(), "tls_intercepted") {
		bypass := &open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: serverless}
		if result.Bypass = "fails"; trip(via(bypass), "https://"+target+"/", time.Duration(len(serverless)+1)*answerTime, true) > 0 {
			result.Bypass, result.Form = "opens", (bypass.recall(site(target))+1)%len(serverless)
		}
	}
	return result
}

// ---- The task of the entry wizard, proxy_workbench/unblock/servers/entry_wizard.py ----

// entryTask was written by somebody else. Besides the target the phone contacts only
// the approved and the control sites below, whatever the task says.
type entryTask struct {
	Timeout int
	Sites   []string
	Control [][2]string
	Target  *struct {
		Address string
		Port    int
		Names   []string
	}
}

type entryAnswer struct {
	Sites   []string  `json:"sites"`
	Control []string  `json:"control"`
	Target  []*string `json:"target"` // null for a name that was not tried
}

var (
	entrySites   = strings.Fields("ya.ru vk.com max.ru ozon.ru")
	entryControl = [][2]string{{"github.com", "github.com"}, {"www.wikipedia.org", "www.wikipedia.org"},
		{"1.1.1.1", "one.one.one.one"}, {"8.8.8.8", "dns.google"}, {"9.9.9.9", "dns.quad9.net"}}
)

func (t *entryTask) valid() bool {
	known := all(t.Sites, func(name string) bool { return slices.Contains(entrySites, name) }) &&
		!slices.ContainsFunc(t.Control, func(item [2]string) bool { return !slices.Contains(entryControl, item) })
	if !known || t.Timeout < 1 || t.Timeout > 15 || len(t.Sites) < 1 || len(t.Sites) > 8 || len(t.Control) < 1 || len(t.Control) > 8 {
		return false
	}
	return t.Target == nil || global(t.Target.Address) && t.Target.Port > 0 && t.Target.Port < 65536 &&
		len(t.Target.Names) > 0 && len(t.Target.Names) <= 12 &&
		all(t.Target.Names, func(name string) bool { _, ok := hostName(name); return ok })
}

// greeter sends one TLS greeting and returns a word of whitelist.OUTCOMES.
type greeter func(address string, port int, name string, wait time.Duration) string

func (t *entryTask) run(connect greeter) entryAnswer {
	slots, wait := make(chan struct{}, 4), time.Duration(t.Timeout)*time.Second
	greet := func(address string, port int, name string, patient bool) string {
		slots <- struct{}{}
		defer func() { <-slots }()
		outcome := connect(address, port, name, wait)
		if patient && outcome != "passed" { // phones lose first packets, a false silence looks like the limits
			outcome = connect(address, port, name, 2*wait)
		}
		return outcome
	}
	answer := entryAnswer{make([]string, len(t.Sites)), make([]string, len(t.Control)), []*string{}}
	var group sync.WaitGroup
	for i, name := range t.Sites {
		group.Go(func() { answer.Sites[i] = greet(name, 443, name, true) })
	}
	for i, item := range t.Control {
		group.Go(func() { answer.Control[i] = greet(item[0], 443, item[1], true) })
	}
	if t.Target != nil {
		answer.Target = make([]*string, len(t.Target.Names))
		group.Go(func() {
			closed := true // no answer before the name was sent, so no other name can help
			for i, name := range t.Target.Names {
				outcome := greet(t.Target.Address, t.Target.Port, name, i == 0)
				answer.Target[i] = &outcome
				closed = closed && is([]string{"no_tcp", "refused", "unreachable"}, outcome)
				if outcome == "passed" || i == 2 && closed {
					break
				}
			}
		})
	}
	group.Wait()
	return answer
}

// greet is whitelist.handshake: one TCP connection and TLS greeting. Any TLS answer counts, an alert too.
func (l live) greet(address string, port int, name string, wait time.Duration) string {
	list := []string{address}
	if !literal(address) {
		ctx, cancel := context.WithTimeout(context.Background(), wait)
		list = l.ask(ctx, address).Addresses
		cancel()
	}
	l.wait = wait
	var conn net.Conn
	until, refused := time.Now().Add(wait), len(list) > 0
	for _, ip := range list {
		if l.wait = time.Until(until); l.wait <= 0 {
			break
		}
		var outcome string
		if conn, outcome = l.open("tcp", ip, port); conn != nil {
			break
		}
		refused = refused && outcome == "refused"
	}
	if conn == nil {
		if time.Until(until) <= 0 {
			return "no_tcp"
		}
		return sure(refused, "refused", "unreachable")
	}
	defer conn.Close()
	m := &meter{Conn: conn}
	ctx, cancel := context.WithTimeout(context.Background(), wait)
	defer cancel()
	// The certificate is not judged: Reality shows the one of its cover site. Nothing private is sent.
	err := tls.Client(m, &tls.Config{ServerName: name, InsecureSkipVerify: true, NextProtos: []string{"h2", "http/1.1"}}).HandshakeContext(ctx)
	answered := len(m.first) > 0
	switch {
	case err == nil:
		return "passed"
	case answered && m.first[0] != 0x15 && m.first[0] != 0x16:
		return "not_tls"
	case ctx.Err() != nil:
		return sure(answered, "tls_partial", "tls_silent")
	case errors.Is(err, io.EOF), errors.Is(err, io.ErrUnexpectedEOF), !answered:
		return sure(answered, "tls_partial", "tls_reset")
	}
	var system syscall.Errno
	if errors.As(err, &system) {
		return "tls_partial"
	}
	return "passed" // the server refused the greeting itself
}

// ---- A download that goes around a block ----

// fetchTask is one GET over https. A subscription, a release list and the APK of a new
// version must arrive where their address is blocked, and this app never uses its own VPN.
type fetchTask struct {
	URL    string
	Limit  int64
	Follow bool // false returns the address of the first redirect
	// Through asks by the nodes first, in their order. A session is on, so the site need not see this phone.
	Through bool
	// Only forbids every other way then: the person never wants to show the address of this phone.
	Only bool
}

type fetched struct {
	Status   int    `json:"status"`
	Location string `json:"location"`
	Size     int64  `json:"size"`
	Way      string `json:"way"`  // direct, bypass or node
	Code     string `json:"code"` // empty, unreachable, too_large, invalid_url or interrupted
}

func (t *fetchTask) client(dial dialing) *http.Client {
	settings := &tls.Config{RootCAs: live{roots: testRoots}.pool(false)}
	return &http.Client{Transport: &http.Transport{TLSClientConfig: settings, DisableKeepAlives: true, DisableCompression: true,
		TLSHandshakeTimeout: time.Duration(len(serverless)+1) * answerTime, ResponseHeaderTimeout: 30 * time.Second,
		DialContext: func(ctx context.Context, _, address string) (net.Conn, error) {
			host, port, err := net.SplitHostPort(address)
			if err != nil {
				return nil, err
			}
			number, err := net.LookupPort("tcp", port)
			if err != nil {
				return nil, err
			}
			// An address that swallows packets would hold the kernel for two minutes, longer than the
			// person waits. The next way needs that time.
			ctx, cancel := context.WithTimeout(ctx, 2*nodeTimeout)
			defer cancel()
			return dial(ctx, host, number)
		}},
		CheckRedirect: func(next *http.Request, via []*http.Request) error {
			if !t.Follow {
				return http.ErrUseLastResponse
			}
			// Only the original GitHub URL is trusted without a list signature.
			if ourList.MatchString(t.URL) && signedPath(t.URL) == "" {
				return errRequest
			}
			next.Header.Del("If-None-Match")
			next.Header.Del("If-Modified-Since")
			if len(via) > 5 || next.URL.Scheme != "https" || next.URL.User != nil {
				return errRequest
			}
			if len(via) > 0 {
				origHost := strings.ToLower(via[0].URL.Hostname())
				nextHost := strings.ToLower(next.URL.Hostname())
				if (origHost == "raw.githubusercontent.com" || origHost == "cdn.jsdelivr.net") && (nextHost != origHost || next.URL.Port() != via[0].URL.Port()) {
					return errRequest
				}
			}
			host := strings.TrimSuffix(strings.ToLower(next.URL.Hostname()), ".")
			if host == "localhost" || strings.HasSuffix(host, ".localhost") || host == "ip6-localhost" || strings.HasSuffix(host, ".local") {
				return errRequest
			}
			if ip, err := netip.ParseAddr(host); err == nil {
				unmapped := ip.Unmap()
				if unmapped.Is4() && !public(unmapped) || unmapped.Is6() && (!unmapped.IsGlobalUnicast() || unmapped.IsPrivate()) {
					return errRequest
				}
			}
			return nil
		}}
}

func (t *fetchTask) run(r openRequest, conn io.Writer) fetched {
	address, err := url.Parse(t.URL)
	if err != nil || address.Scheme != "https" || address.Hostname() == "" || address.User != nil || t.Limit < 1 {
		return fetched{Code: "invalid_url"}
	}
	r.install()
	result := fetched{Code: "unreachable"}
	var proxies map[int]C.Proxy
	if (t.Through || t.Only) && len(r.Nodes) > 0 {
		_, proxies, _ = r.prepare(-1)
	}
	for at := range r.Nodes {
		if proxies[at] != nil && t.get(via(C.ProxyAdapter(proxies[at])), conn, &result, 2*nodeTimeout) {
			result.Way = "node"
			return result
		}
	}
	if t.Only {
		return result
	}
	bypass := &open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: append([]step{{}}, serverless[:3]...)}
	if t.get(via(bypass), conn, &result, 0) {
		result.Way = sure(bypass.recall(site(address.Hostname())) == 0, "direct", "bypass")
		return result
	}
	if len(r.Nodes) == 0 {
		return result
	}
	if proxies == nil {
		_, proxies, _ = r.prepare(-1)
	}
	rows := survey(context.Background(), nodeTimeout, proxies, func(int) string { return testURL }, 3, func([]tested) {})
	slices.SortFunc(rows, func(a, b tested) int { return a.delay - b.delay })
	for _, row := range rows {
		if row.delay > 0 && t.get(via(C.ProxyAdapter(proxies[row.at])), conn, &result, 0) {
			result.Way = "node"
			return result
		}
	}
	return result
}

// get reports false only while nothing of the answer has reached the app, so another way may be tried.
// patience is the whole time until the answer begins. Zero leaves it to the limits of every step.
func (t *fetchTask) get(dial dialing, conn io.Writer, result *fetched, patience time.Duration) bool {
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Minute)
	defer cancel()
	begun := func() bool { return true }
	if patience > 0 {
		begun = time.AfterFunc(patience, cancel).Stop
	}
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, t.URL, nil)
	if err != nil {
		return false
	}
	request.Header.Set("User-Agent", "WorkbenchVPN")
	response, err := t.client(dial).Do(request)
	if err != nil {
		return false
	}
	defer response.Body.Close()
	if !begun() {
		return false // too late, and nothing has reached the app
	}
	result.Status, result.Location, result.Code = response.StatusCode, response.Header.Get("Location"), ""
	if response.StatusCode != http.StatusOK {
		return true
	}
	if response.ContentLength > t.Limit {
		result.Code = "too_large"
		return true
	}
	block := make([]byte, 32<<10)
	for {
		stall := time.AfterFunc(30*time.Second, cancel) // a server that sends nothing must not hold the phone
		n, err := response.Body.Read(block)
		stall.Stop()
		if result.Size += int64(n); result.Size > t.Limit {
			result.Code = "too_large"
			return true
		}
		if n > 0 {
			if _, broken := conn.Write(append(binary.BigEndian.AppendUint32([]byte{'F'}, uint32(n)), block[:n]...)); broken != nil {
				return true
			}
		}
		if err == io.EOF {
			return true
		}
		if err != nil {
			result.Code = "interrupted"
			return true
		}
	}
}
