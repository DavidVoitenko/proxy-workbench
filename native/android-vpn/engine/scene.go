// SPDX-License-Identifier: GPL-3.0-only
// What a search has to know about the network before it chooses a way: whether only approved sites open, also in a
// country whose list nobody has described, whether datagrams pass, and whether the line is slow.

package main

import (
	"slices"
	"strings"
	"sync"
	"time"
)

var (
	// Foreign services that networks with approved sites were seen to leave open. Alone they do not prove an open network.
	perhapsApproved = []string{"github.com", "8.8.8.8", "2001:4860:4860::8888"}
	// Large services that such networks open most often.
	largeSites = []string{"www.google.com", "www.microsoft.com", "www.apple.com"}
	// Everyday sites of countries where such networks were reported: net4people/bbs 586 and 626, press about 2021. They
	// serve only as a sign. A wrong one changes nothing, because all others have to be silent as well.
	nationalSites = map[string][]string{"IR": {"aparat.com", "bale.ai", "digikala.com"}, "MM": {"kbzbank.com", "ayabank.com", "www.kbzpay.com"}}
	// Services of different owners and networks. Nobody has a reason to approve them.
	quietSites = []string{"www.iana.org", "www.debian.org", "www.openstreetmap.org", "9.9.9.9"}
	// Nil in the tests, which stay on loopback.
	slowNow  = func() bool { return crawls(live{wait: paceTime}.greet, services) }
	slowLine = 2500 * time.Millisecond // for one greeting while the first servers are tested
	paceTime = 8 * time.Second
)

// scene adds to the shared report what only a phone needs.
type scene struct {
	allowedReport
	UDP   string `json:"udp"`   // open, closed or unknown
	Clock bool   `json:"clock"` // the date of the phone is wrong
}

// clock tells that the date of the phone is wrong. Then every certificate looks too old or too new, no list loads and no
// server passes a test. Two well-known sites of different owners do not let theirs run out at the same time, and nobody
// between them and the phone can show a certificate that is good except for its dates.
func (r allowedReport) clock() bool {
	found := map[string]bool{}
	for _, item := range r.Evidence {
		if item.Stage == "tls" && item.Outcome == "expired" {
			found[item.Detail] = true
		}
	}
	return len(found) >= 2
}

// openness gives the answer of the desktop, and looks further where that one needs a list of the country or trusts
// a site that is often approved.
func openness(net prober, country string) allowedReport {
	report := newInquiry(net).allowedOnly(country)
	opened := map[string]bool{}
	for _, item := range report.Evidence {
		if item.Probe == "control" && item.Stage == "tls" && item.Outcome == "ok" {
			opened[item.Detail] = true
		}
	}
	for name := range opened {
		if !slices.Contains(perhapsApproved, name) {
			return report
		}
	}
	silent := len(report.Blocked) + len(opened)
	if report.Active != nil && *report.Active || silent < len(controlSites) {
		return report // proven, or something answered in an odd way: a sign-in page or a filter with its own certificate
	}
	q := newInquiry(net)
	var large, quiet []reached
	q.together(func() {
		large = q.reachAll("large", slices.Concat(largeSites, nationalSites[strings.ToUpper(country)]))
	}, func() { quiet = q.reachAll("quiet", quietSites) })
	report.Evidence = append(report.Evidence, q.evidence()...)
	yes := true
	for _, item := range quiet {
		switch {
		case item.outcome == "ok":
			no := false
			report.Active, report.Confidence = &no, "medium"
			return report
		case !is(silentWords, item.outcome):
			report.Active, report.Confidence = nil, "low"
			return report
		}
		report.Blocked = append(report.Blocked, item.name)
	}
	for _, item := range large {
		if item.outcome == "ok" {
			report.Names = append(report.Names, item.name)
			opened[item.name] = true
		}
	}
	for _, name := range controlSites {
		if opened[name] && !literal(name) {
			report.Names = append(report.Names, name)
		}
	}
	if len(opened)+len(report.Names)+len(report.Addresses) == 0 {
		return report // nothing opens at all
	}
	report.Active, report.Confidence = &yes, "medium"
	return report
}

// look answers the question "allowed".
func look(net prober, country string) scene {
	var result scene
	var group sync.WaitGroup
	group.Go(func() { result.allowedReport = openness(net, country) })
	group.Go(func() { result.UDP = datagramsPass(net) })
	group.Wait()
	result.Clock = result.clock()
	if result.UDP == "closed" && !slices.ContainsFunc(result.Evidence, func(p proof) bool {
		return p.Outcome == "ok" && p.Stage == "tls" && slices.ContainsFunc(net.services(), func(s service) bool { return s.address == p.Detail })
	}) {
		result.UDP = "unknown" // the services themselves are closed here, so their silence says nothing about datagrams
	}
	return result
}

// datagramsPass asks services that are known to speak QUIC. One answer is enough.
func datagramsPass(net prober) string {
	list := net.services()
	answers := make(chan string, len(list))
	for _, item := range list {
		go func() { answers <- net.quic(item.address, item.name) }()
	}
	silent := 0
	for range list {
		switch <-answers {
		case "answered":
			return "open"
		case "silent", "refused":
			silent++
		}
	}
	return sure(silent > 0 && silent == len(list), "closed", "unknown")
}

// crawls measures one greeting beside the tests of the servers. A line that needs seconds for it fails every one of
// them, and they would all look dead.
func crawls(greet greeter, list []service) bool {
	began, answers := time.Now(), make(chan string, len(list))
	for _, item := range list {
		go func() { answers <- greet(item.address, 443, item.name, paceTime) }()
	}
	for range list {
		if <-answers == "passed" {
			return time.Since(began) > slowLine
		}
	}
	return false
}
