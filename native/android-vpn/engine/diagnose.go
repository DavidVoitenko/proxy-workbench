// SPDX-License-Identifier: GPL-3.0-only
// Why a site does not open, and whether the network opens only approved sites. The
// steps, words and confidence are those of proxy_workbench/unblock/diagnosis/diagnose.py.
// TestDiagnosisMatchesDesktop replays the answers of the desktop module.

package main

import (
	"errors"
	"net"
	"net/netip"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"
)

const (
	maxConnections = 12
	maxNames       = 5         // per list: 5 + 5 + two follow-up probes = maxConnections
	freezeStart    = 12 * 1024 // a stall before this many raw bytes is not the 16-20 KiB pattern
	neutralName    = "example.com"
)

var (
	busyTime = 1500 * time.Millisecond // until a router that refuses everything has room for new connections
	// Services that stay open in the "allowed sites only" mode of a country.
	approvedSites = map[string][]string{"RU": {"ya.ru", "vk.com", "max.ru"}, "IR": {"aparat.com", "bale.ai", "digikala.com"},
		"MM": {"kbzbank.com", "ayabank.com", "www.kbzpay.com"}}
	// Large services that networks with approved sites were seen to leave open. Alone they prove no open network.
	perhapsApproved = []string{"github.com", "8.8.8.8", "2001:4860:4860::8888"}
	// Services of different owners and networks. Nobody has a reason to approve them.
	quietSites = []string{"www.iana.org", "www.debian.org", "www.openstreetmap.org", "9.9.9.9"}
	// Independent foreign services, by name and by address.
	controlSites = []string{neutralName, "github.com", "www.wikipedia.org", "1.1.1.1", "8.8.8.8"}
	// Nothing at all came back from the other side.
	silentWords = []string{"timeout", "refused", "reset", "unreachable", "not_tls", "unresolved"}
	// The other side finished or refused a TLS handshake itself, so the network let it through.
	answeredWords = []string{"ok", "untrusted", "expired", "mismatch", "alert"}
	confidences   = []string{"low", "medium", "high"}
	fakeRanges    = prefixes("198.18.0.0/15 fc00::/18 fdfe:dcba::/32")
	// Known DNS substitutes and non-routable sinkholes: OONI fingerprints_dns.csv and RFC loopback/unspecified.
	sinkholes = strings.Fields("10.10.34.34 10.10.34.35 10.10.34.36 d0::11 0.0.0.0 :: 127.0.0.1 ::1 127.0.0.2")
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
	report, busy := q.allowedOnce(allowed, control)
	if busy {
		time.Sleep(busyTime)
		serial := q.serial
		q = newInquiry(q.net)
		q.serial = serial
		report, _ = q.allowedOnce(allowed, control)
	}
	report.Evidence = q.evidence()
	return q.askOthers(report, control)
}

// askOthers decides when only services have opened that a list of approved sites may contain.
func (q *inquiry) askOthers(report allowedReport, control []string) allowedReport {
	perhaps := func(name string) bool { return slices.Contains(perhapsApproved, name) }
	opened := []string{}
	for _, item := range report.Evidence {
		if item.Probe == "control" && item.Outcome == "ok" && item.Stage == "tls" {
			opened = append(opened, item.Detail)
		}
	}
	if len(opened) == 0 || !all(opened, perhaps) || all(control, perhaps) || len(quietSites) == 0 {
		return report
	}
	others := newInquiry(q.net)
	others.serial = q.serial
	found := others.reachAll("other", quietSites)
	report.Evidence = append(report.Evidence, others.evidence()...)
	if slices.ContainsFunc(found, func(item reached) bool { return item.outcome == "ok" }) {
		return report
	}
	report.Active, report.Confidence = nil, "low"
	if slices.ContainsFunc(found, func(item reached) bool { return !is(silentWords, item.outcome) }) {
		return report
	}
	yes := true
	report.Active, report.Confidence = &yes, sure(len(report.Names) > 0, "medium", "low")
	for _, item := range found {
		report.Blocked = append(report.Blocked, item.name)
	}
	return report
}

// allowedOnce also tells whether the answer may come from a busy router. Refusals from everywhere at once
// come from there and not from the sites. It may have let the first connections through, and those are
// the approved sites.
func (q *inquiry) allowedOnce(allowed, control []string) (report allowedReport, busy bool) {
	names := slices.Concat(allowed, control)
	found := make([]reached, len(names))
	operations := make([]func(), len(names))
	for i, name := range names {
		probe := map[bool]string{true: "allowed", false: "control"}[i < len(allowed)]
		operations[i] = func() { found[i] = q.reach(probe, name) }
	}
	q.together(operations...)
	report = q.judge(found[:len(allowed)], found[len(allowed):])
	refused := func(item reached) bool { return item.outcome == "refused" }
	switch {
	case report.Active != nil && !*report.Active:
	case len(report.Addresses) > 0:
		busy = !slices.ContainsFunc(found[len(allowed):], func(item reached) bool { return !refused(item) })
	default:
		busy = slices.ContainsFunc(found, refused)
	}
	return
}
