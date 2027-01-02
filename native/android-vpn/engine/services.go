// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bufio"
	"context"
	"io"
	"net/http"
	"net/url"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	C "github.com/metacubex/mihomo/constant"
)

// ---- What a server has to open ----
//
// An ordinary site has to show its page. An AI service has a rule of its own:
//
// the same questions and the same reading of the answers as in proxy_workbench/proxies/checks/ai_services.py and service_sites.py. The rules
// come with the request, from the service catalog of the desktop. Such a service may open its page and still refuse the
// country, so an ordinary visit says little. Nothing here signs in, uses a key or passes a check for people.

// need is the rule of one service, or with Site an ordinary site and no rule.
type need struct {
	ID       string
	Site     string
	Probes   []probe
	Refusals []refusal
	Outside  []string // countries that its published list leaves out
	Decides  bool     // its answers do not name the country, so that list does
}

type probe struct {
	URL, Method, Contains string
	Statuses              []int
}

type refusal struct{ Marker, Code string }

const (
	maxNeeds = 24
	asking   = 4                                                        // nodes that are asked at the same time
	banned   = "has banned the country or region your ip address is in" // error 1009 of Cloudflare
)

// proofSites are often blocked, large, and each of another owner: the list of the desktop (blocked_sites.SITES) without its
// neutral page. A free server has to open proofs of them. Not all: one of them may refuse every question of ours, directly
// and through every server, and then no server at all would do.
var proofSites = []string{"www.wikipedia.org", "www.youtube.com", "telegram.org", "www.bbc.com"}

const proofs = 2

// serviceTime is one step of one question, as on the desktop.
var serviceTime = 8 * time.Second

var inCountry = regexp.MustCompile(`(?m)^loc=([A-Z]{2})\r?$`)

func (p probe) valid() bool {
	address, err := url.Parse(p.URL)
	return err == nil && address.Scheme == "https" && address.Hostname() != "" && address.User == nil && len(p.URL) <= 500 &&
		(p.Method == http.MethodGet || p.Method == http.MethodHead) && len(p.Statuses) > 0 && len(p.Contains) <= 200
}

func (n need) valid() bool {
	if n.Site != "" {
		host, ok := hostName(n.Site)
		return ok && host == n.Site && n.ID != "" && len(n.ID) <= 253 && len(n.Probes) == 0 && !n.Decides
	}
	return n.ID != "" && len(n.ID) <= 64 && len(n.Probes) > 0 && len(n.Probes) <= 8 && len(n.Refusals) <= 16 &&
		!slices.ContainsFunc(n.Probes, func(p probe) bool { return !p.valid() })
}

func validNeeds(needs []need, trace string) bool {
	place := probe{URL: trace, Method: http.MethodGet, Statuses: []int{200}}.valid()
	return len(needs) <= maxNeeds && (place || !slices.ContainsFunc(needs, func(n need) bool { return n.Site == "" })) &&
		!slices.ContainsFunc(needs, func(n need) bool { return !n.valid() })
}

// counter asks one address. The text is the redirect and the page, in one line each. Without a method it opens the address
// like a browser: a short page is filled up to the size at which some networks stop a connection.
type counter func(address, method string) (visit, string)

// opens visits an ordinary site and follows it to another host, as service_sites.look() does.
func opens(site string, ask counter) (code string) {
	name := site
	for range 3 {
		found, _ := ask("https://"+bracketed(name)+"/", "")
		if code = judge(found); code != "" || found.HTTP.Target == nil || found.HTTP.Target.Host == name || found.HTTP.Target.Port != 443 {
			return
		}
		name = found.HTTP.Target.Host
	}
	return
}

func bracketed(name string) string {
	if strings.Count(name, ":") > 1 {
		return "[" + name + "]"
	}
	return name
}

// proven tells whether enough of the sites that are often blocked open, and stops when that is certain.
func proven(ask counter) bool {
	found := make(chan bool, len(proofSites))
	for _, site := range proofSites {
		go func() { found <- opens(site, ask) == "" }()
	}
	good := 0
	for left := len(proofSites); left > 0 && good < proofs && good+left >= proofs; left-- {
		if <-found {
			good++
		}
	}
	return good >= proofs
}

func consult(dial dialing) counter {
	return func(address, method string) (visit, string) {
		target, err := url.Parse(address)
		if err != nil {
			return visit{}, ""
		}
		port := 443
		if target.Port() != "" { // only in the tests on loopback
			port, _ = strconv.Atoi(target.Port())
		}
		ctx, cancel := context.WithTimeout(context.Background(), serviceTime)
		defer cancel()
		conn, err := dial(ctx, target.Hostname(), port)
		if err != nil {
			return visit{TCP: socketOutcome(err)}, ""
		}
		defer conn.Close()
		m, l := &meter{Conn: conn}, live{wait: serviceTime, roots: testRoots}
		secure, outcome := l.handshake(m, target.Hostname(), l.pool(false))
		if secure == nil {
			return visit{TCP: "ok", TLS: outcome}, ""
		}
		m.expect(serviceTime)
		if method == "" {
			answer, _ := request(secure, m, target.Host, target.RequestURI(), true)
			return visit{TCP: "ok", TLS: "ok", HTTP: answer}, ""
		}
		answer, text := inquire(secure, m, target.Host, target.RequestURI(), method)
		return visit{TCP: "ok", TLS: "ok", HTTP: answer}, text
	}
}

// inquire is one small request. Unlike request it is not filled up with more of them.
func inquire(conn io.ReadWriter, m *meter, authority, path, method string) (*page, string) {
	limit := &bounded{Reader: conn}
	e := &exchange{meter: m, limit: limit, input: bufio.NewReaderSize(limit, 4096)}
	result, body, header := &page{}, []byte{}, http.Header{}
	if _, err := io.WriteString(conn, head(method, path, authority, "")); err != nil {
		result.Outcome = e.broken(err)
	} else if response, failed := e.reply(method); failed != "" {
		result.Outcome = failed
	} else {
		result.Status, header = response.StatusCode, response.Header
		body, result.Outcome = e.read(response, response.ContentLength >= 0 || len(response.TransferEncoding) > 0)
	}
	result.Size = m.total
	result.inspect(header, body, true)
	return result, header.Get("Location") + "\n" + strings.ToValidUTF8(string(body), "\ufffd")
}

// judge tells what a person gets instead of a page, or nothing when it opened.
func judge(v visit) string {
	p := v.HTTP
	switch {
	case v.TCP == "ok" && slices.Contains([]string{"untrusted", "mismatch", "expired", "not_tls"}, v.TLS):
		return "tls_intercepted"
	case v.TCP != "ok" || v.TLS != "ok" || p == nil || p.Status == 0:
		return "site_unreachable"
	case p.BlockPage:
		return "block_page"
	case p.Captcha:
		return "site_captcha"
	case p.Status == 429:
		return "site_rate_limited"
	case slices.Contains([]int{401, 403, 407, 451}, p.Status):
		return "site_refused"
	case p.Status >= 500:
		return "site_error"
	case p.Outcome != "complete" && p.Outcome != "sample":
		return "throttled"
	}
	return ""
}

// found is the refusal that comes first in the text, else the expected words when they are there.
func (n need) found(p probe, text string) string {
	text = strings.ToLower(text)
	first, at := "", len(text)
	for _, marker := range append(n.markers(), banned) {
		if place := strings.Index(text, marker); place >= 0 && place < at {
			first, at = marker, place
		}
	}
	if first == "" && p.Contains != "" && strings.Contains(text, strings.ToLower(p.Contains)) {
		return strings.ToLower(p.Contains)
	}
	return first
}

func (n need) markers() (list []string) {
	for _, item := range n.Refusals {
		list = append(list, item.Marker)
	}
	return
}

// verdict is empty when the service answered this probe as it does where it works.
func (n need) verdict(p probe, status int, text string, challenge bool) string {
	for _, item := range n.Refusals {
		if item.Marker == text {
			return item.Code
		}
	}
	switch {
	case text == banned:
		return "site_country"
	case slices.Contains(p.Statuses, status) && (p.Contains == "" || strings.ToLower(p.Contains) == text):
		return ""
	case challenge:
		return "site_captcha"
	case status == 429:
		return "site_rate_limited"
	case status == 401 || status == 403 || status == 451:
		return "site_refused"
	case status >= 500:
		return "site_error"
	}
	return "site_unclear"
}

func (n need) asked(p probe, ask counter) (code string) {
	methods := []string{p.Method}
	if p.Method != http.MethodGet {
		methods = append(methods, http.MethodGet) // only a page says whether the address or the country is refused
	}
	for _, method := range methods {
		answer, text := ask(p.URL, method)
		page := answer.HTTP
		if answer.TLS != "ok" || page == nil || page.Status == 0 || page.BlockPage {
			return judge(answer)
		}
		code = n.verdict(p, page.Status, n.found(p, text), page.Captcha)
		if code == "site_unclear" && page.Outcome != "complete" && page.Outcome != "sample" {
			return "throttled"
		}
		if code != "site_refused" {
			break
		}
	}
	return
}

// look asks one service: its own answers, then its published list where they do not name the country.
func (n need) look(ask counter, country func() string) string {
	if n.Site != "" {
		return opens(n.Site, ask)
	}
	for _, p := range n.Probes {
		if code := n.asked(p, ask); code != "" {
			return code // the service has refused: it is not asked any more
		}
	}
	if n.Decides {
		switch where := country(); {
		case where == "":
			return "site_unclear"
		case slices.Contains(n.Outside, where):
			return "site_country"
		}
	}
	return ""
}

// answersOf asks all services at once. What stopped in the middle is asked again: one lost packet is not a verdict.
func answersOf(needs []need, trace string, ask counter) map[string]string {
	country := sync.OnceValue(func() string {
		for range 2 {
			if _, text := ask(trace, http.MethodGet); inCountry.MatchString(text) {
				return inCountry.FindStringSubmatch(text)[1]
			}
		}
		return ""
	})
	result, places := map[string]string{}, make(chan struct{}, 6)
	var mu sync.Mutex
	var group sync.WaitGroup
	for _, n := range needs {
		group.Go(func() {
			places <- struct{}{}
			defer func() { <-places }()
			code := n.look(ask, country)
			if code == "throttled" || code == "site_error" {
				code = n.look(ask, country)
			}
			mu.Lock()
			defer mu.Unlock()
			result[n.ID] = code
		})
	}
	group.Wait()
	return result
}

// halted tells that a page has begun and then stopped, as filters do with a foreign server after its first kilobytes.
func halted(v visit) bool {
	return v.HTTP != nil && v.HTTP.Status != 0 && (frozen(v) || is([]string{"stalled", "reset", "truncated"}, v.HTTP.Outcome))
}

// weighed tells whether a server serves, and else whether it is one that stops every page halfway. The pages of the proof
// are as long as the sample of whole, so nobody has to load that one beside them.
func (r openRequest) weighed(asks counter) (works, cut bool) {
	var stopped, carried atomic.Int32
	ask := func(address, method string) (visit, string) {
		found, text := asks(address, method)
		switch {
		case halted(found):
			stopped.Add(1)
		case found.HTTP != nil && found.HTTP.Size >= enough:
			carried.Add(1)
		}
		return found, text
	}
	works = r.serves(ask)
	return works, !works && stopped.Load() > 0 && carried.Load() == 0
}

// serves tells whether a server does everything that this check wants of it.
func (r openRequest) serves(ask counter) bool {
	proof := make(chan bool, 1)
	go func() { proof <- !r.Proof || proven(ask) }()
	for _, code := range answersOf(r.Services, r.Trace, ask) {
		if code != "" {
			return false
		}
	}
	return <-proof
}

// turns lets one server after the other open the sites. All of them at once share one line, and on that of a phone the
// pages of four servers take four times as long as those of the one that is needed. The next one begins as soon as the one
// before has ended, or beside it when that one takes long.
type turns struct {
	mu      sync.Mutex
	running int
	last    time.Time
	freed   chan struct{}
}

// Of the time that a server needed for its first answer. Its pages need about twice as long.
const besides = 2

func (t *turns) begin(delay int) {
	pause := min(max(time.Duration(besides*delay)*time.Millisecond, 400*time.Millisecond), 2*time.Second)
	for {
		t.mu.Lock()
		left := time.Until(t.last.Add(pause))
		if t.running == 0 || left <= 0 {
			t.running, t.last = t.running+1, time.Now()
			t.mu.Unlock()
			return
		}
		if t.freed == nil {
			t.freed = make(chan struct{})
		}
		freed := t.freed
		t.mu.Unlock()
		select {
		case <-freed:
		case <-time.After(left):
		}
	}
}

func (t *turns) end() {
	t.mu.Lock()
	defer t.mu.Unlock()
	t.running--
	if t.freed != nil {
		close(t.freed)
		t.freed = nil
	}
}

// meet tests the nodes and opens the wanted sites and services through everyone that answers, the fast ones first. The
// parent takes the first node that serves them all and ends this process then.
func (r openRequest) meet(conn io.Writer, proxies map[int]C.Proxy, test func(map[int]C.Proxy, int, func([]tested)) []tested, view func(int, []tested, map[int]bool) report, udp func(int) int) {
	var mu sync.Mutex
	var rows []tested
	var turn turns
	cut, news := map[int]bool{}, make(chan struct{})
	begun, passed, asked, over := map[int]bool{}, []int{}, 0, false
	doTask := r.Task != "" && !(r.Task == "video" && r.TaskMetered)
	compares := r.Calls || doTask // then the first good server is not enough, and nobody waits for his turn
	var taskOnce sync.Once
	var taskCtx context.Context
	var taskCancel context.CancelFunc
	taskClaimed := 0
	kbpsMap := map[int]int{}
	udpMap := map[int]int{}
	spreadMap := map[int]int{}
	lossMap := map[int]int{}
	lossLookup := callLoss(proxies)
	tell := func() {
		now := view(-1, rows, cut)
		now.Passed, now.Asked = passed, asked
		if len(kbpsMap) > 0 {
			now.Kbps = pairList(kbpsMap)
		}
		if len(udpMap) > 0 {
			now.Udp = pairList(udpMap)
		}
		if len(spreadMap) > 0 {
			now.Spread = spreadList(spreadMap)
		}
		if len(lossMap) > 0 {
			now.Loss = lossList(lossMap)
		}
		_ = now.send(conn)
	}
	// On every change of the rows, with the lock. Whoever has nothing to ask waits for it.
	heard := func() {
		close(news)
		news = make(chan struct{})
	}
	next := func() (best tested, last bool, more <-chan struct{}) {
		mu.Lock()
		defer mu.Unlock()
		rank := 0
		best, more = tested{at: -1}, news
		if r.Seed != 0 && !r.Calls && len(r.Strangers) > 0 {
			minOwn, minStrange := 0, 0
			for _, row := range rows {
				if row.delay <= 0 || begun[row.at] {
					continue
				}
				if slices.Contains(r.Strangers, row.at) {
					if minStrange == 0 || row.delay < minStrange {
						minStrange = row.delay
					}
				} else if minOwn == 0 || row.delay < minOwn {
					minOwn = row.delay
				}
			}
			if minOwn > 0 {
				for _, row := range rows {
					if row.delay <= 0 || begun[row.at] || slices.Contains(r.Strangers, row.at) {
						continue
					}
					if best.at < 0 || row.delay < rank {
						best, rank = row, row.delay
					}
				}
			} else if minStrange > 0 {
				limit := goodLimit(minStrange)
				var bestHash uint64
				for _, row := range rows {
					if row.delay <= 0 || begun[row.at] || row.delay > limit || !slices.Contains(r.Strangers, row.at) {
						continue
					}
					h := mix64(r.Seed, nodeSpreadKey(r.Nodes[row.at], row.at))
					if best.at < 0 || h < bestHash || (h == bestHash && row.at < best.at) {
						best, bestHash = row, h
					}
				}
			}
			begun[best.at] = true
			return best, over && best.at < 0, more
		}
		for _, row := range rows {
			if row.delay <= 0 || begun[row.at] {
				continue
			}
			score := row.delay
			if r.Calls {
				score = udp(row.at)
				if score <= 0 {
					continue
				}
				if l := lossLookup(row.at); l > 0 {
					score += lossScorePenalty(l)
				}
			}
			if best.at < 0 || score < rank {
				best, rank = row, score
			}
		}
		begun[best.at] = true
		return best, over && best.at < 0, more
	}
	mine := sync.OnceValue(func() []*exit { return myself("", true) })
	var group sync.WaitGroup
	for range asking {
		group.Go(func() {
			for {
				row, last, more := next()
				at := row.at
				if last {
					return
				}
				if at < 0 {
					select {
					case <-more:
					case <-time.After(100 * time.Millisecond): // the answers of Calls come without a word
					}
					continue
				}
				if !compares {
					turn.begin(row.delay)
				}
				dial := via(C.ProxyAdapter(proxies[at]))
				work, halfway := !r.Hide || r.harmless(at, seen(dial), mine()), false
				if work {
					work, halfway = r.weighed(consult(dial))
				}
				if !compares {
					turn.end()
				}
				measureNow := false
				if work && doTask {
					mu.Lock()
					if taskClaimed < taskCandidates {
						taskClaimed++
						measureNow = true
						taskOnce.Do(func() {
							taskCtx, taskCancel = context.WithTimeout(context.Background(), taskBudget)
						})
					}
					mu.Unlock()
				}
				var mKbps, mUdp, mSpread, mLoss int
				if measureNow {
					if r.Task == "video" {
						mKbps = measureTaskVideo(taskCtx, dial)
					} else {
						mUdp, mSpread, mLoss = measureTaskUDP(taskCtx, proxies[at], stunServers)
					}
				}
				mu.Lock()
				cut[at] = halfway
				if asked++; work {
					passed = append(passed, at)
					if measureNow {
						if r.Task == "video" && mKbps > 0 {
							kbpsMap[at] = mKbps
						} else if r.Task != "video" {
							udpMap[at] = mUdp
							if mUdp > 0 {
								spreadMap[at] = mSpread
								if mLoss >= 0 {
									lossMap[at] = mLoss
								}
							}
						}
					}
				}
				tell()
				mu.Unlock()
			}
		})
	}
	done := test(proxies, 0, func(now []tested) {
		mu.Lock()
		defer mu.Unlock()
		rows = slices.Clone(now)
		heard()
		tell()
	})
	mu.Lock()
	rows, over = done, true
	heard()
	mu.Unlock()
	group.Wait()
	if taskCancel != nil {
		taskCancel()
	}
	for _, proxy := range proxies {
		proxy.Close()
	}
	tell()
	_, _ = conn.Write([]byte{map[bool]byte{true: '+', false: '!'}[len(passed) > 0]})
}
