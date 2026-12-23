// SPDX-License-Identifier: GPL-3.0-only
// What a search has to know about the network before it chooses a way: whether only approved sites open, also in a
// country whose list nobody has described, whether datagrams pass, and whether the line is slow.

package main

import (
	"slices"
	"sync"
	"time"
)

var (
	// Large services that such networks open most often.
	largeSites = []string{"www.google.com", "www.microsoft.com", "www.apple.com"}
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

// openness gives the answer of the desktop. When everything that it asks is silent, large services show whether the
// network is dead or opens only approved sites. No list of the country is needed.
func openness(net prober, country string) allowedReport {
	report := newInquiry(net).allowedOnly(country)
	if report.Active != nil || len(report.Blocked) < len(controlSites) || len(largeSites) == 0 {
		return report
	}
	q := newInquiry(net)
	var large, quiet []reached
	q.together(func() { large = q.reachAll("large", largeSites) }, func() { quiet = q.reachAll("other", quietSites) })
	report.Evidence = append(report.Evidence, q.evidence()...)
	for _, item := range quiet {
		if item.outcome == "ok" {
			no := false
			report.Active, report.Confidence = &no, "medium"
			return report
		}
		if !is(silentWords, item.outcome) {
			return report
		}
		report.Blocked = append(report.Blocked, item.name)
	}
	for _, item := range large {
		if item.outcome == "ok" {
			yes := true
			report.Active, report.Confidence = &yes, "medium"
			report.Names = append(report.Names, item.name)
		}
	}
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
