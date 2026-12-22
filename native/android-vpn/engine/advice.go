// SPDX-License-Identifier: GPL-3.0-only
// What can help against a proven obstacle, advise() of the desktop.

package main

import (
	"fmt"
	"slices"
	"strings"
)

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
