// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"strings"
	"sync/atomic"
	"testing"
)

// A site of the person counts only when its own page came whole.
func TestSitesThatMustOpen(t *testing.T) {
	site := func(name string) need {
		return need{ID: "site:" + name, Page: true, Probes: []probe{{URL: "https://" + name + "/", Method: "GET", Statuses: []int{200}}}}
	}
	came := func(status int, outcome, place string) func() (visit, string) {
		return func() (visit, string) {
			return visit{TCP: "ok", TLS: "ok", HTTP: &page{Status: status, Outcome: outcome, Size: 2000}}, place + "\npage"
		}
	}
	pages := map[string]func() (visit, string){
		"https://good.example/":           came(200, "complete", ""),
		"https://large.example/":          came(200, "sample", ""),
		"https://missing.example/":        came(404, "complete", ""), // its own page all the same
		"https://moved.example/":          came(301, "complete", "https://www.moved.example/start"),
		"https://near.example/":           came(302, "complete", "/start"),
		"https://near.example/start":      came(200, "complete", ""),
		"https://www.moved.example/start": came(200, "complete", ""),
		"https://refused.example/":        came(403, "complete", ""),
		"https://legal.example/":          came(451, "complete", ""),
		"https://cut.example/":            came(200, "stalled", ""),
		"https://short.example/":          came(200, "truncated", ""),
		"https://broken.example/":         came(502, "complete", ""),
		"https://later.example/":          came(429, "complete", ""),
		"https://plain.example/":          came(302, "complete", "http://portal.example/blocked"),
		"https://nowhere.example/":        came(302, "complete", ""),
		"https://round.example/":          came(302, "complete", "https://round.example/"),
		"https://sent.example/":           came(302, "complete", "https://refused.example/"),
		"https://silent.example/":         func() (visit, string) { return visit{TCP: "timeout"}, "" },
		"https://forged.example/":         func() (visit, string) { return visit{TCP: "ok", TLS: "untrusted"}, "" },
		"https://filter.example/": func() (visit, string) {
			return visit{TCP: "ok", TLS: "ok", HTTP: &page{Status: 200, Outcome: "complete", BlockPage: true}}, "\n"
		},
		"https://question.example/": func() (visit, string) {
			return visit{TCP: "ok", TLS: "ok", HTTP: &page{Status: 403, Outcome: "complete", Captcha: true}}, "\n"
		},
	}
	var asked atomic.Int32
	ask := func(address, method string) (visit, string) {
		if asked.Add(1); method != "GET" || pages[address] == nil {
			t.Fatal("asked for ", method, address)
		}
		return pages[address]()
	}
	good := "good large missing moved near question "
	for address := range pages {
		name, start := strings.CutSuffix(strings.TrimPrefix(address, "https://"), ".example/")
		if !start {
			continue
		}
		if code := site(name+".example").look(ask, nil); (code == "") != strings.Contains(good, name+" ") {
			t.Errorf("%s: %q", name, code)
		}
	}
	if asked.Store(0); site("round.example").look(ask, nil) == "" || asked.Load() != hops+1 {
		t.Error("asked for ever: ", asked.Load())
	}
	// One of two is missing, so the server will not do.
	both := []need{site("good.example"), site("refused.example")}
	if !validNeeds(both, "https://trace.example/") || allWork(answersOf(both, "https://trace.example/", ask)) || !allWork(answersOf(both[:1], "https://trace.example/", ask)) {
		t.Error("wrong answer for two sites")
	}
	if validNeeds([]need{site("a@b")}, "https://trace.example/") {
		t.Error("a hostile name was taken")
	}
}
