// SPDX-License-Identifier: GPL-3.0-only
// Why a site does not open, and whether the network opens only approved sites. The
// steps, words and confidence are those of proxy_workbench/unblock/diagnose.py.
// TestDiagnosisMatchesDesktop replays the answers of the desktop module.

package main

import (
	"errors"
	"fmt"
	"net"
	"net/netip"
	"slices"
	"strconv"
	"strings"
	"sync"
)

const (
	maxConnections = 12
	maxNames       = 5         // per list: 5 + 5 + two follow-up probes = maxConnections
	freezeStart    = 12 * 1024 // a stall before this many raw bytes is not the 16-20 KiB pattern
	neutralName    = "example.com"
)

var (
	// Services that stay open in the "allowed sites only" mode of a country.
	approvedSites = map[string][]string{"RU": {"ya.ru", "vk.com", "max.ru"}}
	// Independent foreign services, by name and by address.
	controlSites = []string{neutralName, "github.com", "www.wikipedia.org", "1.1.1.1", "8.8.8.8"}
	// Nothing at all came back from the other side.
	silentWords = []string{"timeout", "refused", "reset", "unreachable", "not_tls", "unresolved"}
	// The other side finished or refused a TLS handshake itself, so the network let it through.
	answeredWords = []string{"ok", "untrusted", "expired", "mismatch", "alert"}
	confidences   = []string{"low", "medium", "high"}
	fakeRanges    = prefixes("198.18.0.0/15 fc00::/18 fdfe:dcba::/32")
	// The substitute Iranian networks give for a blocked name: OONI, fingerprints_dns.csv.
	sinkholes = strings.Fields("10.10.34.34 10.10.34.35 10.10.34.36 d0::11")
	// Python's ipaddress.is_global.
	closedRanges = prefixes(`0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12 192.0.0.0/24
192.0.2.0/24 192.168.0.0/16 198.18.0.0/15 198.51.100.0/24 203.0.113.0/24 240.0.0.0/4 ::/127 64:ff9b:1::/48 100::/64
2001::/23 2001:db8::/32 2002::/16 3fff::/20 fc00::/7 fe80::/10`)
	openRanges = prefixes(`192.0.0.9/32 192.0.0.10/32 2001:1::1/128 2001:1::2/128 2001:3::/32 2001:4:112::/48
2001:20::/28 2001:30::/28`)
)

func prefixes(text string) (list []netip.Prefix) {
	for _, item := range strings.Fields(text) {
		list = append(list, netip.MustParsePrefix(item))
	}
	return
}

func covered(list []netip.Prefix, ip netip.Addr) bool {
	return slices.ContainsFunc(list, func(p netip.Prefix) bool { return p.Contains(ip) })
}

func literal(text string) bool {
	_, err := netip.ParseAddr(text)
	return err == nil
}

func global(text string) bool {
	ip, err := netip.ParseAddr(text)
	if err != nil {
		return false
	}
	ip = ip.Unmap()
	return covered(openRanges, ip) || !covered(closedRanges, ip)
}

func fake(text string) bool {
	ip, err := netip.ParseAddr(text)
	return err == nil && covered(fakeRanges, ip)
}

func is(words []string, word string) bool { return slices.Contains(words, word) }

// proof is one probe. Stage is dns, tcp, tls, http or udp, and Outcome is a closed word.
type proof struct {
	Probe   string `json:"probe"`
	Stage   string `json:"stage"`
	Outcome string `json:"outcome"`
	Target  string `json:"target"`
	Detail  string `json:"detail"` // an issuer name comes from the network
}

// allowedReport tells whether only approved sites work. Active is nil when the
// probes prove neither mode.
type allowedReport struct {
	Active        *bool    `json:"active"`
	Confidence    string   `json:"confidence"`
	Names         []string `json:"names"`
	Addresses     []string `json:"addresses"`
	NamePasses    *bool    `json:"name_passes"`    // an allowed name opens at a foreign address
	AddressPasses *bool    `json:"address_passes"` // an allowed address accepts a foreign name
	Blocked       []string `json:"blocked"`        // control sites that gave no answer
	Evidence      []proof  `json:"evidence"`
}

// siteReport names the obstacle to solve first in Code and other proven findings in Also.
type siteReport struct {
	Host       string         `json:"host"`
	Port       int            `json:"port"`
	Code       string         `json:"code"`
	Confidence string         `json:"confidence"`
	Also       []string       `json:"also"`
	UDP        string         `json:"udp"`
	RetryAfter *int           `json:"retry_after"`
	Addresses  []string       `json:"addresses"`
	ViaTunnel  bool           `json:"via_tunnel"` // a VPN answered DNS, so this describes its route
	Evidence   []proof        `json:"evidence"`
	Whitelist  *allowedReport `json:"whitelist"`
	Redirect   *string        `json:"redirect"` // the site opened and led here, the rest is about this host
}

func (r *siteReport) saw(probe, outcome string) bool {
	return slices.ContainsFunc(r.Evidence, func(p proof) bool { return p.Probe == probe && p.Outcome == outcome })
}

func (r *siteReport) codes() []string { return append([]string{r.Code}, r.Also...) }

func opened(v *visit) bool {
	return v != nil && (v.TLS == "ok" || v.TLS == "" && v.HTTP != nil && v.HTTP.Status > 0)
}

func progress(v *visit) int {
	switch {
	case v == nil || v.TCP != "ok":
		return 0
	case opened(v):
		return 2
	}
	return 1
}

// cut tells that the other side gave no sign of life on this connection.
func cut(v visit) bool {
	switch {
	case v.TCP != "ok":
		return is(silentWords, v.TCP)
	case v.TLS != "":
		return is(silentWords, v.TLS)
	}
	return v.HTTP == nil || v.HTTP.Status == 0
}

func frozen(v visit) bool {
	return v.HTTP != nil && v.HTTP.Size >= freezeStart && v.HTTP.Size < enough &&
		is([]string{"stalled", "reset", "truncated"}, v.HTTP.Outcome)
}

// inquiry keeps the connection budget and the evidence in the order the probes were started.
type inquiry struct {
	net    prober
	serial bool // tests replay the order of the desktop

	mu      sync.Mutex
	left    int
	slots   []*proof
	waiting map[chan struct{}]bool // of steps inside steps
}

func newInquiry(net prober) *inquiry {
	return &inquiry{net: net, left: maxConnections, waiting: map[chan struct{}]bool{}}
}

// together runs the operations at the same time. Each one takes its place in the
// evidence before the next one starts.
func (q *inquiry) together(operations ...func()) {
	var group sync.WaitGroup
	for _, operation := range operations {
		if q.serial {
			operation()
			continue
		}
		began := make(chan struct{})
		q.mu.Lock()
		q.waiting[began] = true
		q.mu.Unlock()
		group.Go(func() {
			defer q.release(began)
			operation()
		})
		<-began
	}
	group.Wait()
}

// release lets the next operation start: this one has ended, or without a channel some probe has its place.
func (q *inquiry) release(began chan struct{}) {
	q.mu.Lock()
	defer q.mu.Unlock()
	for channel := range q.waiting {
		if began == nil || channel == began {
			close(channel)
			delete(q.waiting, channel)
		}
	}
}

func (q *inquiry) slot(connection bool) (at int, allowed bool) {
	q.mu.Lock()
	q.slots = append(q.slots, nil)
	at, allowed = len(q.slots)-1, !connection || q.left > 0
	if connection && allowed {
		q.left--
	}
	q.mu.Unlock()
	q.release(nil)
	return
}

func (q *inquiry) note(at int, p proof) {
	q.mu.Lock()
	defer q.mu.Unlock()
	q.slots[at] = &p
}

func (q *inquiry) evidence() []proof {
	q.mu.Lock()
	defer q.mu.Unlock()
	list := []proof{}
	for _, item := range q.slots {
		if item != nil {
			list = append(list, *item)
		}
	}
	return list
}

func (q *inquiry) remaining() int {
	q.mu.Lock()
	defer q.mu.Unlock()
	return q.left
}

// systemDNS is a question of the phone itself, so it is not one of our connections.
func (q *inquiry) systemDNS(probe, name string) answers {
	at, _ := q.slot(false)
	found := q.net.systemDNS(name)
	q.note(at, proof{probe, "dns", found.Outcome, name, strings.Join(found.Addresses[:min(4, len(found.Addresses))], " ")})
	return found
}

func (q *inquiry) doh(name, resolver string) answers {
	at, allowed := q.slot(true)
	if !allowed {
		return answers{Outcome: "skipped"}
	}
	found := q.net.doh(name, resolver)
	q.note(at, proof{"doh", "dns", found.Outcome, resolver, strings.Join(found.Addresses[:min(4, len(found.Addresses))], " ")})
	return found
}

func (q *inquiry) visit(probe, ip string, port int, name string, how manner) visit {
	at, allowed := q.slot(true)
	if !allowed {
		return visit{TCP: "skipped"}
	}
	v := q.net.visit(ip, port, name, how)
	target := net.JoinHostPort(ip, strconv.Itoa(port))
	switch {
	case v.HTTP != nil:
		outcome, detail := v.HTTP.Outcome, strconv.Itoa(v.HTTP.Size)
		if v.HTTP.Status > 0 {
			detail = strconv.Itoa(v.HTTP.Status) + " " + detail
			if outcome == "complete" || outcome == "sample" {
				outcome = "ok"
			}
		}
		q.note(at, proof{probe, "http", outcome, target, detail})
	case v.TLS != "":
		q.note(at, proof{probe, "tls", v.TLS, target, name})
	default:
		q.note(at, proof{probe, "tcp", v.TCP, target, ""})
	}
	return v
}

func (q *inquiry) certificate(probe, ip string, port int, name string) *credential {
	at, allowed := q.slot(true)
	if !allowed {
		return nil
	}
	found := q.net.certificate(ip, port, name)
	p := proof{probe, "tls", "no_answer", net.JoinHostPort(ip, strconv.Itoa(port)), ""}
	if found != nil {
		p.Outcome, p.Detail = "read", found.Issuer
	}
	q.note(at, p)
	return found
}

func (q *inquiry) quic(probe, ip, name string) string {
	at, allowed := q.slot(true)
	if !allowed {
		return "skipped"
	}
	outcome := q.net.quic(ip, name)
	q.note(at, proof{probe, "udp", outcome, net.JoinHostPort(ip, "443"), name})
	return outcome
}

// ---- Allowed sites only ----

var errRequest = errors.New("invalid request")

// approved lists the approved sites of a country, none when nobody has described
// them. An unknown country has the Russian list, because the sites then prove it.
func approved(country string) []string {
	if country == "" {
		country = "RU"
	}
	return approvedSites[strings.ToUpper(country)]
}

type reached struct{ name, address, outcome string }

func (q *inquiry) reach(probe, name string) reached {
	address := name
	if !literal(name) {
		found := q.systemDNS(probe+"_dns", name)
		usable := slices.DeleteFunc(slices.Clone(found.Addresses), func(ip string) bool { return !global(ip) && !fake(ip) })
		if len(usable) == 0 {
			return reached{name, "", "unresolved"}
		}
		address = usable[max(0, slices.IndexFunc(usable, func(ip string) bool { return !strings.Contains(ip, ":") }))]
	}
	v := q.visit(probe, address, 443, name, manner{greeting: true})
	if v.TLS != "" {
		return reached{name, address, v.TLS}
	}
	return reached{name, address, v.TCP}
}

func (q *inquiry) reachAll(probe string, names []string) []reached {
	found := make([]reached, len(names))
	operations := make([]func(), len(names))
	for i, name := range names {
		operations[i] = func() { found[i] = q.reach(probe, name) }
	}
	q.together(operations...)
	return found
}

func (q *inquiry) judge(allowed, control []reached) allowedReport {
	report := allowedReport{Confidence: "low", Names: []string{}, Addresses: []string{}, Blocked: []string{}}
	passed := 0
	for _, item := range allowed {
		if item.outcome != "ok" {
			continue
		}
		passed++
		if !literal(item.name) {
			report.Names = append(report.Names, item.name)
		}
		if !slices.Contains(report.Addresses, item.address) {
			report.Addresses = append(report.Addresses, item.address)
		}
	}
	// A foreign certificate at a control address may be a portal or an interception: not a silent block.
	var silent, byAddress []reached
	open := false
	for _, item := range control {
		open = open || item.outcome == "ok"
		if is(silentWords, item.outcome) {
			silent = append(silent, item)
			report.Blocked = append(report.Blocked, item.name)
			if literal(item.name) {
				byAddress = append(byAddress, item)
			}
		}
	}
	active := !open
	if open {
		report.Active, report.Confidence = &active, "high"
		return report
	}
	if passed == 0 || len(silent) != len(control) {
		return report
	}
	report.Active = &active
	if passed >= 2 && len(byAddress) > 0 && len(byAddress) < len(silent) {
		report.Confidence = "high"
	} else if passed >= 2 && len(silent) >= 2 {
		report.Confidence = "medium"
	}
	foreign, name := "", ""
	if len(byAddress) == 0 {
		byAddress = silent
	}
	for _, item := range byAddress {
		if foreign == "" {
			foreign = item.address
		}
	}
	if len(report.Names) > 0 {
		name = report.Names[0]
	}
	crosses := func(probe, address, name string, result **bool) func() {
		return func() {
			if address == "" || name == "" {
				return
			}
			if v := q.visit(probe, address, 443, name, manner{greeting: true}); v.TCP != "skipped" {
				passes := is(answeredWords, v.TLS)
				*result = &passes
			}
		}
	}
	q.together(crosses("allowed_name_foreign_address", foreign, name, &report.NamePasses),
		crosses("foreign_name_allowed_address", report.Addresses[0], neutralName, &report.AddressPasses))
	return report
}

// allowedOnly tells whether only allowed sites work here. Without a list for the
// country the answer is false or nil, never true.
func (q *inquiry) allowedOnly(country string) allowedReport {
	allowed, control := approved(country), slices.Clone(controlSites)
	for i, item := range q.net.services() { // a network may have only IPv6
		if at := slices.Index(control, services[i].address); at >= 0 {
			control[at] = item.address
		}
	}
	names := slices.Concat(allowed, control)
	found := make([]reached, len(names))
	operations := make([]func(), len(names))
	for i, name := range names {
		probe := map[bool]string{true: "allowed", false: "control"}[i < len(allowed)]
		operations[i] = func() { found[i] = q.reach(probe, name) }
	}
	q.together(operations...)
	report := q.judge(found[:len(allowed)], found[len(allowed):])
	report.Evidence = q.evidence()
	return report
}

// ---- One site ----

type verdictOf struct{ code, confidence string }

var unknown = verdictOf{"unknown", "low"}

// matter is what is known so far about one host.
type matter struct {
	*inquiry
	name         string
	port         int
	country      string
	trusted      []string // addresses believed to belong to the site
	known        []string // those of them that an encrypted resolver named
	foreignRoots bool     // even the DoH service showed an untrusted certificate
	online       string   // the address of a DoH service that answered with its own certificate
	also         []string
	retryAfter   *int
	page         *visit // the connection that was judged as an answer
	whitelist    *allowedReport
}

func (m *matter) secure() bool  { return m.port != 80 }
func (m *matter) usual() manner { return manner{plain: !m.secure()} }

func (m *matter) other(ip string) string {
	for _, item := range m.trusted {
		if item != ip {
			return item
		}
	}
	return ""
}

// sure picks a confidence.
func sure(certain bool, yes, no string) string {
	if certain {
		return yes
	}
	return no
}

func (m *matter) answered(ip string, v visit) verdictOf {
	page := v.HTTP
	m.page = &v
	if page == nil {
		return verdictOf{"ok", "low"}
	}
	if frozen(v) {
		again := m.visit("site_repeat", ip, m.port, m.name, m.usual())
		if frozen(again) {
			certain := !page.Padded && page.Outcome == "stalled" && again.HTTP.Outcome == "stalled"
			return verdictOf{"throttled", sure(certain, "high", "medium")}
		}
		if opened(&again) && again.HTTP != nil && (again.HTTP.Outcome == "complete" || again.HTTP.Outcome == "sample") {
			return verdictOf{"ok", "medium"}
		}
		return unknown
	}
	if page.Status == 0 {
		return unknown // connected, but no response head
	}
	if !m.secure() && page.BlockPage {
		return verdictOf{"block_page", "high"}
	}
	// Behind a verified certificate only the site can refuse. Without one it may be the network.
	certain := sure(m.secure(), "high", "medium")
	switch {
	case page.Status == 429:
		m.retryAfter = page.RetryAfter
		return verdictOf{"site_rate_limited", certain}
	case page.Status == 451 && m.secure():
		return verdictOf{"site_refused", "high"}
	case page.Status == 451:
		return verdictOf{"block_page", "low"}
	case page.Status == 403 || page.Captcha:
		return verdictOf{"site_refused", "medium"} // a site may refuse this plain client and accept a browser
	case page.Status >= 500 || page.Outcome != "complete" && page.Outcome != "sample" && !page.Padded:
		return unknown
	case page.Padded:
		return verdictOf{"ok", "medium"} // the page came whole, only our extra requests got no answer
	}
	return verdictOf{"ok", certain}
}

func (m *matter) failed(ip string, v visit, plain *visit) verdictOf {
	if v.TCP != "ok" {
		return m.noConnection(ip, v)
	}
	if !m.secure() {
		outcome := "reset"
		if v.HTTP != nil {
			outcome = v.HTTP.Outcome
		}
		return m.nameOrAddress(ip, outcome, nil)
	}
	if literal(m.name) && is(answeredWords, v.TLS) && !(v.TLS == "untrusted" && m.foreignRoots) {
		return verdictOf{"ok", "medium"} // certificates rarely cover an address, but it answers
	}
	switch {
	case v.TLS == "untrusted":
		return m.foreignCertificate(ip, plain)
	case v.TLS == "alert" && v.Early:
		return m.refusedName(ip, plain)
	case v.TLS == "mismatch" || v.TLS == "expired" || v.TLS == "alert":
		if plain == nil {
			found := m.plain(ip)
			plain = &found
		}
		if blocked(plain) {
			return verdictOf{"block_page", "high"}
		}
		return unknown
	}
	return m.nameOrAddress(ip, v.TLS, plain)
}

func (m *matter) plain(ip string) visit {
	return m.visit("site_plain", ip, 80, m.name, manner{plain: true})
}

func blocked(plain *visit) bool { return plain != nil && plain.HTTP != nil && plain.HTTP.BlockPage }

// neutral asks the same address for a neutral name: did it answer, and how TCP went.
func (m *matter) neutral(ip string) (answer *bool, tcp string) {
	v := m.visit("site_neutral_name", ip, m.port, neutralName, manner{plain: !m.secure(), greeting: m.secure()})
	if v.TCP == "skipped" {
		return nil, v.TCP
	}
	found := is(answeredWords, v.TLS)
	if !m.secure() {
		found = v.HTTP != nil && v.HTTP.Status > 0
	}
	return &found, v.TCP
}

// refusedName judges an alert in reply to the first message. It comes from the
// server or from a filter that read the name in it.
func (m *matter) refusedName(ip string, plain *visit) verdictOf {
	var neutral visit
	m.together(func() { neutral = m.visit("site_neutral_name", ip, m.port, neutralName, manner{greeting: true}) },
		func() {
			if plain == nil {
				found := m.plain(ip)
				plain = &found
			}
		})
	page := blocked(plain)
	if is(answeredWords, neutral.TLS) && neutral.TLS != "alert" {
		if again := m.visit("site_repeat", ip, m.port, m.name, manner{greeting: true}); again.TLS == "alert" && again.Early {
			if page {
				m.also = append(m.also, "block_page")
			}
			// A server that shows a certificate for a foreign name and refuses its own is broken or not itself.
			return verdictOf{"sni_blocked", sure(page, "high", sure(slices.Contains(m.known, ip), "medium", "low"))}
		}
	}
	if page {
		return verdictOf{"block_page", "high"}
	}
	return unknown
}

func (m *matter) nameOrAddress(ip, outcome string, plain *visit) verdictOf {
	var neutral *bool
	var tcp string
	m.together(func() { neutral, tcp = m.neutral(ip) },
		func() {
			if m.secure() && plain == nil {
				found := m.plain(ip)
				plain = &found
			}
		})
	page := blocked(plain)
	if neutral != nil && *neutral && literal(m.name) {
		return verdictOf{"ok", "low"} // the address works, its server only wants some name
	}
	again := manner{plain: !m.secure(), greeting: m.secure()}
	if neutral != nil && *neutral {
		v := m.visit("site_repeat", ip, m.port, m.name, again)
		if cut(v) {
			if page {
				m.also = append(m.also, "block_page")
			}
			word := v.TLS
			if word == "" {
				word = v.TCP
			}
			return verdictOf{"sni_blocked", sure(page || word == outcome, "high", "medium")}
		}
		if page {
			return verdictOf{"block_page", "high"}
		}
		return unknown
	}
	if page {
		return verdictOf{"block_page", "high"}
	}
	// A filter may punish the whole address for a while after the first name, so ask another one.
	if other := m.other(ip); other != "" && neutral != nil && m.remaining() >= 2 {
		if answer, _ := m.neutral(other); answer != nil && *answer {
			second := m.visit("site_other_address", other, m.port, m.name, again)
			switch {
			case opened(&second):
				return verdictOf{"ip_blocked", "low"} // a browser does not leave an address that accepted TCP
			case cut(second):
				return verdictOf{"sni_blocked", "medium"}
			}
			return unknown
		}
	}
	works := plain != nil && plain.HTTP != nil && plain.HTTP.Status > 0
	if outcome == "reset" && is([]string{"timeout", "reset", "refused"}, tcp) && !literal(m.name) {
		// The address accepted TCP until it was sent the name: the same punishment, with nothing to compare.
		return verdictOf{"sni_blocked", sure(works, "medium", "low")}
	}
	if works || neutral == nil {
		return unknown // HTTP works here, so the address is not blocked as a whole
	}
	return verdictOf{"ip_blocked", sure(plain != nil, "medium", "low")}
}

func (m *matter) foreignCertificate(ip string, plain *visit) verdictOf {
	var local visit
	var own, neutral *credential
	m.together(func() { local = m.visit("system_trust", ip, m.port, m.name, manner{greeting: true, system: true}) },
		func() { own = m.certificate("certificate", ip, m.port, m.name) },
		func() { neutral = m.certificate("certificate_neutral", ip, m.port, neutralName) },
		func() {
			if plain == nil {
				found := m.plain(ip)
				plain = &found
			}
		})
	if blocked(plain) {
		return verdictOf{"block_page", "high"}
	}
	// A certificate made on the fly for a name the site does not own is the sign of a middlebox.
	forged := own != nil && neutral != nil && neutral.Covers && own.Issuer == neutral.Issuer && own.Leaf != neutral.Leaf
	if m.foreignRoots || forged {
		return verdictOf{"tls_intercepted", "high"}
	}
	// A root installed here is a filter, or a site with a private or national authority. Filters
	// seldom spare the DoH services, so their own certificates speak for the second.
	return verdictOf{"tls_intercepted", sure(local.TLS == "ok" && m.online == "", "medium", "low")}
}

func (m *matter) noConnection(ip string, v visit) verdictOf {
	var second, plain *visit
	other := m.other(ip)
	m.together(func() {
		if other != "" {
			found := m.visit("site_other_address", other, m.port, m.name, m.usual())
			second = &found
		}
	}, func() {
		if m.secure() {
			found := m.plain(ip)
			plain = &found
		}
	})
	if opened(second) { // a browser also moves on to the next address
		verdict := m.answered(other, *second)
		if verdict.confidence == "high" {
			verdict.confidence = "medium"
		}
		return verdict
	}
	if blocked(plain) {
		return verdictOf{"block_page", "high"}
	}
	if second != nil && second.TCP == "ok" {
		return m.failed(other, *second, plain)
	}
	if plain != nil && plain.TCP == "ok" {
		if v.TCP == "refused" {
			return unknown
		}
		return verdictOf{"ip_blocked", "low"}
	}
	failures := []string{"timeout", "reset", "refused"}
	if m.online != "" && strings.Contains(ip, ":") == strings.Contains(m.online, ":") {
		failures = append(failures, "unreachable") // this IP version works, so a router on the way rejects the address
	}
	found, lost := false, 0
	for _, item := range []*visit{&v, second, plain} {
		if item != nil {
			found = found || is(failures, item.TCP)
			if item.TCP == "timeout" || item.TCP == "reset" {
				lost++
			}
		}
	}
	if !found {
		return unknown // no route from this phone, for example an IPv6-only site
	}
	return verdictOf{"ip_blocked", sure(lost >= 2, "medium", "low")}
}

type resolved struct {
	ip    string
	reply answers
}

// isolated returns nil when an independent site opens, so the problem is about this host.
func (m *matter) isolated(resolvers []resolved, v *visit) *verdictOf {
	var names []string
	for _, name := range controlSites {
		if !literal(name) && len(names) < 3 {
			names = append(names, name)
		}
	}
	control := make([]reached, len(names))
	operations := make([]func(), 0, len(names)+1)
	for i, name := range names {
		operations = append(operations, func() { control[i] = m.reach("control", name) })
	}
	var dns answers
	m.together(append(operations, func() { dns = m.systemDNS("system_dns_control", neutralName) })...)
	for _, item := range resolvers {
		control = append(control, reached{item.ip, item.ip, item.reply.Outcome})
	}
	if slices.ContainsFunc(control, func(item reached) bool { return item.outcome == "ok" }) {
		return nil
	}
	sites := approved(m.country)
	allowed := m.reachAll("allowed", sites[:min(3, len(sites))])
	report := m.judge(allowed, control)
	report.Evidence = []proof{}
	for _, item := range m.evidence() {
		for _, start := range []string{"allowed", "control", "foreign", "doh"} {
			if strings.HasPrefix(item.Probe, start) {
				report.Evidence = append(report.Evidence, item)
			}
		}
	}
	m.whitelist = &report
	if report.Active != nil && *report.Active {
		return &verdictOf{"whitelist_only", report.Confidence}
	}
	if v != nil && v.TCP == "ok" || slices.ContainsFunc(append(allowed, control...), func(item reached) bool { return !is(silentWords, item.outcome) }) {
		return &unknown // something answered, but the picture is not clear
	}
	if len(sites) == 0 { // the approved sites of this country are not known, so nobody asked them
		return &verdictOf{"offline", sure(len(dns.Addresses) > 0, "low", "medium")}
	}
	return &verdictOf{"offline", sure(len(dns.Addresses) > 0, "medium", "high")}
}

// bare is the IPv4 address that NAT64 has put into the end of an IPv6 one, to compare answers.
func bare(text string) string {
	ip, err := netip.ParseAddr(text)
	if err != nil || ip.Is4() {
		return text
	}
	raw := ip.As16()
	if raw[12] == 0 {
		return text
	}
	return netip.AddrFrom4([4]byte(raw[12:])).String()
}

func shares(a, b []string, same func(string) string) bool {
	return slices.ContainsFunc(a, func(x string) bool {
		return slices.ContainsFunc(b, func(y string) bool { return same(x) == same(y) })
	})
}

func all(list []string, test func(string) bool) bool {
	return !slices.ContainsFunc(list, func(item string) bool { return !test(item) })
}

// dnsSign tells how the answer of the phone contradicts DoH.
func dnsSign(system, truth answers) string {
	switch {
	case shares(sinkholes, system.Addresses, strings.ToLower):
		return "private" // a published substitute needs no comparison
	case truth.Outcome != "ok":
		return ""
	case system.Outcome == "not_found" || system.Outcome == "no_data" || system.Outcome == "nxdomain":
		return "missing"
	case system.Outcome != "ok":
		return "no_answer"
	case slices.ContainsFunc(system.Addresses, fake) || shares(system.Addresses, truth.Addresses, bare):
		return ""
	case !slices.ContainsFunc(system.Addresses, global):
		return map[bool]string{true: "private"}[all(truth.Addresses, global)]
	}
	return "differs"
}

// merge joins the answers of the encrypted resolvers.
func merge(replies []resolved) answers {
	var addresses []string
	for _, item := range replies {
		if item.reply.Outcome == "ok" {
			addresses = append(addresses, item.reply.Addresses...)
		}
	}
	if len(addresses) > 0 {
		return answers{"ok", distinct(addresses)}
	}
	for _, item := range replies {
		if item.reply.complete() {
			return item.reply
		}
	}
	return replies[0].reply
}

// datagrams asks a service that is known to speak QUIC, with version 1 and with an unknown version.
func (q *inquiry) datagrams(resolver *service) string {
	if resolver == nil {
		return "unknown"
	}
	var first, version string
	q.together(func() { first = q.quic("quic_control", resolver.address, resolver.name) },
		func() { version = q.quic("udp_control", resolver.address, "") })
	switch {
	case first == "answered":
		return "open"
	case first != "silent" && first != "refused": // the service listens, so a refusal comes from a filter
		return "unknown"
	case version == "answered":
		return "filtered"
	case version == "silent" || version == "refused":
		return "closed"
	}
	return "unknown"
}

// acquaintance is what the first host showed about the network. The second one does not measure it again.
type acquaintance struct {
	alive        *service
	foreignRoots bool
	udp          string
}

// diagnose measures one host.
func (q *inquiry) diagnose(name string, port int, country string) siteReport {
	first, target, known := q.host(name, port, country, nil)
	if target == nil {
		return first
	}
	q.mu.Lock()
	for _, item := range q.slots { // set the probes made so far apart from those of the next host
		if item != nil {
			item.Probe = "redirect_" + item.Probe
		}
	}
	q.mu.Unlock()
	report, _, _ := q.host(target.Host, target.Port, country, &known)
	switch report.Code {
	case "offline":
		report.Code, report.Confidence = "unknown", "low" // the first site has just answered
	case "ok":
		report.Confidence = confidences[min(slices.Index(confidences, first.Confidence), slices.Index(confidences, report.Confidence))]
	}
	report.Also = slices.DeleteFunc(distinct(append(first.Also, report.Also...)), func(code string) bool { return code == report.Code })
	if report.Also == nil {
		report.Also = []string{}
	}
	report.Host, report.Port, report.Redirect = name, port, &target.Host
	report.ViaTunnel = report.ViaTunnel || first.ViaTunnel
	return report
}

// elsewhere is the other host an open site leads to, if it is not one inside the local network.
func elsewhere(name string, v *visit, code string) *place {
	if v == nil || v.HTTP == nil || code != "ok" || v.HTTP.Target == nil {
		return nil
	}
	target := v.HTTP.Target
	if target.Host == name || literal(target.Host) && !global(target.Host) {
		return nil
	}
	return target
}

func (q *inquiry) host(name string, port int, country string, before *acquaintance) (siteReport, *place, acquaintance) {
	m := &matter{inquiry: q, name: name, port: port, country: country}
	numeric := literal(name)

	// 1. DNS. For a literal address DoH only shows whether the internet is there at all.
	var asked []service
	if before == nil {
		asked = q.net.services()
	} else if before.alive != nil && !numeric {
		asked = []service{*before.alive}
	}
	var system *answers
	resolvers := make([]resolved, len(asked))
	operations := []func(){func() {
		if !numeric {
			found := q.systemDNS("system_dns", name)
			system = &found
		}
	}}
	wanted := name
	if numeric {
		wanted = neutralName
	}
	for i, item := range asked {
		operations = append(operations, func() { resolvers[i] = resolved{item.address, q.doh(wanted, item.address)} })
	}
	q.together(operations...)
	var alive *service
	if before != nil {
		alive, m.foreignRoots = before.alive, before.foreignRoots
	} else {
		for i := range asked {
			if alive == nil && resolvers[i].reply.complete() {
				alive = &asked[i]
			}
			m.foreignRoots = m.foreignRoots || resolvers[i].reply.Outcome == "untrusted"
		}
	}
	if alive != nil {
		m.online = alive.address
	}
	truth := answers{Outcome: "skipped"}
	if numeric {
		truth = answers{"ok", []string{name}}
	} else if len(resolvers) > 0 {
		truth = merge(resolvers)
	}
	if system == nil {
		system = &truth
	}
	sign := ""
	if !numeric {
		sign = dnsSign(*system, truth)
	}
	if sign == "no_answer" { // one lost datagram must not look like a block
		again := q.systemDNS("system_dns_repeat", name)
		system = &again
		sign = dnsSign(again, truth)
	}
	tunnel := slices.ContainsFunc(system.Addresses, fake)
	mine := slices.Clone(system.Addresses)
	if sign == "private" {
		mine = nil
	}
	m.known = slices.Clone(truth.Addresses)
	if before != nil { // a site must not point the probes at the local network
		inside := func(ip string) bool { return !global(ip) && !fake(ip) }
		mine, m.known = slices.DeleteFunc(mine, inside), slices.DeleteFunc(m.known, inside)
	}
	rank := func(tests ...bool) (value int) {
		for _, test := range tests {
			value *= 2
			if test {
				value++
			}
		}
		return
	}
	order := func(list []string, key func(string) int) {
		slices.SortStableFunc(list, func(a, b string) int { return key(a) - key(b) })
	}
	order(mine, func(ip string) int { return rank(!slices.Contains(m.known, ip), strings.Contains(ip, ":")) })
	six := strings.Contains(m.online, ":")
	// Without IPv4 the addresses of the system come first: NAT64 has made them of those that DoH names.
	if tunnel || len(m.known) == 0 || six && sign == "" {
		m.trusted = mine
	} else {
		m.trusted = slices.Clone(m.known)
		order(m.trusted, func(ip string) int { return rank(strings.Contains(ip, ":") != six) })
	}

	// 2. The site at the address apps use and, if they differ, at the address from DoH.
	ip, real := "", ""
	if len(mine) > 0 {
		ip = mine[0]
	}
	if len(m.trusted) > 0 && (sign != "" || ip == "") {
		real = m.trusted[0]
	}
	var first, second *visit
	udp := ""
	q.together(func() {
		if ip != "" {
			found := q.visit("site", ip, port, name, m.usual())
			first = &found
		}
	}, func() {
		if real != "" {
			found := q.visit("site_real_address", real, port, name, m.usual())
			second = &found
		}
	}, func() {
		if before == nil {
			udp = q.datagrams(alive)
		}
	})
	if before != nil {
		udp = before.udp
	}
	poisoned := sign != "" && (sign != "differs" || progress(second) == 2 && progress(first) < 2)
	if sign == "differs" && max(progress(first), progress(second)) < 2 {
		// Different answers are normal for a CDN. A block page at the system answer is not.
		stub := q.visit("system_plain", ip, 80, name, manner{plain: true})
		poisoned = stub.HTTP != nil && stub.HTTP.BlockPage
	}
	if progress(first) == 2 || second == nil {
		real, second = ip, first
	}

	// 3. The verdict.
	var verdict *verdictOf
	give := func(v verdictOf) { verdict = &v }
	if second == nil {
		if alive == nil {
			verdict = m.isolated(resolvers, nil)
		}
		if verdict == nil {
			give(unknown) // the name does not exist, or no resolver answered
		}
	} else if opened(second) {
		give(m.answered(real, *second))
	} else {
		if alive == nil && !is(answeredWords, second.TLS) {
			verdict = m.isolated(resolvers, second)
		}
		if verdict == nil && (truth.Outcome == "nxdomain" || truth.Outcome == "no_data" || !tunnel && !global(real)) {
			give(unknown) // no such public name, or a local service: nothing to block
		}
		if verdict == nil {
			give(m.failed(real, *second, nil))
		}
	}
	code, confidence := verdict.code, verdict.confidence
	if code == "ip_blocked" && truth.Outcome != "ok" || tunnel && (code == "ip_blocked" || code == "sni_blocked") {
		confidence = "low" // the address may be a substitute, or belongs to the VPN
	}

	// 4. QUIC to the site itself matters only when the site offers it and is not just a signpost.
	var target *place
	if before == nil && !poisoned {
		target = elsewhere(name, m.page, code)
	}
	if port == 443 && second != nil && second.HTTP != nil && second.HTTP.H3 && code != "throttled" && target == nil {
		switch answer := q.quic("quic", real, name); {
		case answer == "answered":
			if udp == "unknown" {
				udp = "open"
			}
		case answer == "silent" && code == "ok":
			code, confidence = "quic_blocked", sure(udp == "closed" || udp == "filtered", "high", "medium")
		case answer == "silent":
			m.also = append(m.also, "quic_blocked")
		}
	}
	if udp == "closed" || udp == "filtered" {
		m.also = append(m.also, "quic_blocked")
	}
	if poisoned {
		// Encrypted DNS is the whole answer only when the real address then works.
		// A silent system address may also be one blocked address of a CDN, not a substitute.
		proven := progress(second) == 2 && (sign != "differs" || first != nil && is(answeredWords, first.TLS))
		certain := sure(proven, "high", "medium")
		if (sign == "missing" || sign == "no_answer") && len(q.systemDNS("system_dns_control", neutralName).Addresses) == 0 {
			certain = "low" // the resolver fails for every name: broken, not necessarily poisoned
		}
		if is([]string{"ok", "quic_blocked", "site_refused", "site_rate_limited", "unknown"}, code) {
			m.also = append([]string{code}, m.also...)
			code, confidence = "dns_poisoned", certain
		} else {
			m.also = append([]string{"dns_poisoned"}, m.also...)
		}
	}
	also := []string{}
	for _, item := range m.also {
		if item != code && item != "ok" && item != "unknown" && !slices.Contains(also, item) {
			also = append(also, item)
		}
	}
	report := siteReport{Host: name, Port: port, Code: code, Confidence: confidence, Also: also, UDP: udp, RetryAfter: m.retryAfter,
		Addresses: append([]string{}, m.trusted...), ViaTunnel: tunnel, Evidence: q.evidence(), Whitelist: m.whitelist}
	return report, target, acquaintance{alive, m.foreignRoots, udp}
}

// ---- Advice ----

// advice names what is missing in Needs: node, own_server or domain. Empty means ready to use.
type advice struct {
	Action  string   `json:"action"`
	Reason  string   `json:"reason"`
	Needs   []string `json:"needs"`
	Seconds *int     `json:"seconds"` // wait_retry_after only: the pause the site asked for
}

var (
	actionNeeds = map[string][]string{"use_node": {"node"}, "use_tcp_node": {"node"}, "chain": {"node"},
		"use_reality": {"own_server"}, "turn_relay": {"own_server"}, "cdn_front": {"own_server", "domain"},
		"dns_tunnel": {"own_server", "domain"}}
	// The first action is the best one. Splitting packets does not help against a byte limit,
	// and nothing local helps against a blocked address.
	plans = map[string][]string{
		"dns_poisoned":      {"encrypted_dns", "use_node"},
		"sni_blocked":       {"desync", "use_node", "use_reality", "cdn_front"},
		"ip_blocked":        {"use_node", "use_reality", "cdn_front", "chain"},
		"throttled":         {"use_node", "chain", "use_reality"},
		"tls_intercepted":   {"use_node", "use_reality"},
		"block_page":        {"desync", "use_node", "use_reality"},
		"quic_blocked":      {"use_tcp_node"},
		"site_refused":      {"change_exit_ip"},
		"site_rate_limited": {"wait_retry_after", "change_exit_ip"},
	}
)

func allowedPlan(report *allowedReport) []string {
	plan := []string{"use_node"}
	if report != nil && report.NamePasses != nil && *report.NamePasses {
		plan = append(plan, "use_reality") // a Reality server may show an allowed name
	}
	if report != nil && report.AddressPasses != nil && *report.AddressPasses {
		plan = append(plan, "chain") // an entry at an allowed address forwards to any other
	}
	return append(plan, "cdn_front", "turn_relay", "dns_tunnel")
}

// advise orders the actions. Those that lack a node, a server or a domain come last and say so.
func (r *siteReport) advise(nodes bool) []advice {
	type hint struct{ action, code string }
	var steps []hint
	add := func(code string, plan ...string) {
		for _, action := range plan {
			steps = append(steps, hint{action, code})
		}
	}
	asked, heard := false, false
	for _, item := range r.Evidence {
		if item.Probe == "doh" {
			asked = true
			heard = heard || (answers{Outcome: item.Outcome}).complete()
		}
	}
	deaf := asked && !heard // public encrypted DNS is blocked too
	codes := r.codes()
	if slices.Contains(codes, "dns_poisoned") { // name resolution comes before any other step
		if deaf {
			add("dns_poisoned", "use_node")
		}
		add("dns_poisoned", "encrypted_dns")
		codes = append(slices.DeleteFunc(codes, func(code string) bool { return code == "dns_poisoned" }), "dns_poisoned")
	}
	for _, code := range codes {
		switch {
		case code == "whitelist_only":
			add(code, allowedPlan(r.Whitelist)...)
		case code == "offline":
			// Names still resolve, so a tunnel inside DNS is worth a try.
			if slices.ContainsFunc(r.Evidence, func(p proof) bool {
				return p.Stage == "dns" && strings.HasPrefix(p.Probe, "system") && p.Outcome == "ok"
			}) {
				add(code, "dns_tunnel")
			}
		case code == "unknown":
			reached := slices.ContainsFunc(r.Evidence, func(p proof) bool {
				return p.Stage == "http" && is([]string{"site", "site_real_address", "site_other_address"}, p.Probe) && p.Outcome == "ok"
			})
			if !reached && !r.saw("doh", "nxdomain") && !r.saw("doh", "no_data") {
				add(code, "use_node")
			}
		case code == "quic_blocked" && r.UDP == "open": // only this site's QUIC is closed: a browser falls back to TCP
		case code == "block_page" && !r.saw("doh", "ok"): // the address itself may be a substitute
			if deaf {
				add(code, "use_node")
			}
			add(code, "encrypted_dns")
			add(code, plans[code]...)
		default:
			add(code, plans[code]...)
		}
	}
	result := []advice{}
	for _, step := range steps {
		if slices.Contains(r.codes(), "tls_intercepted") && (step.action == "desync" || step.action == "encrypted_dns") {
			continue // a local change keeps the traffic readable
		}
		if (r.UDP == "closed" || r.UDP == "filtered") && step.action == "use_node" {
			step.action = "use_tcp_node"
		}
		if slices.ContainsFunc(result, func(a advice) bool { return a.Action == step.action }) {
			continue
		}
		item := advice{Action: step.action, Reason: step.code, Needs: []string{}}
		for _, need := range actionNeeds[step.action] {
			if need != "node" || !nodes {
				item.Needs = append(item.Needs, need)
			}
		}
		if step.action == "wait_retry_after" {
			item.Seconds = r.RetryAfter
		}
		result = append(result, item)
	}
	slices.SortStableFunc(result, func(a, b advice) int { return min(1, len(a.Needs)) - min(1, len(b.Needs)) })
	return result
}

func (p proof) String() string {
	return fmt.Sprint(p.Probe, " ", p.Outcome, " ", p.Target, " ", p.Detail)
}
