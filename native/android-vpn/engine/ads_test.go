// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bytes"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"runtime"
	"slices"
	"strings"
	"testing"

	C "github.com/metacubex/mihomo/constant"
)

// TestMain empties some of these lists, so they are kept as they are shipped.
var shippedNames = slices.Concat(controlSites, largeSites, quietSites, perhapsApproved, []string{"stun.cloudflare.com", "stun.l.google.com"})

func TestAdsAreRefused(t *testing.T) {
	nodes := []map[string]any{{}}
	for _, r := range []openRequest{{Nodes: nodes, Everything: true}, {Nodes: nodes}, {}} {
		usual := way(t, r, C.TCP, "www.doubleclick.net", 443)
		if usual == "REJECT" {
			t.Fatal("refused without the switch")
		}
		r.BlockAds = true
		before := adsBlocked.Load()
		for _, name := range []string{"www.doubleclick.net", "WWW.DoubleClick.net", "www.google-analytics.com"} {
			if way(t, r, C.TCP, name, 443) != "REJECT" || way(t, r, C.UDP, name, 443) != "REJECT" {
				t.Error("an ad passes: ", name)
			}
		}
		if adsBlocked.Load() != before+6 {
			t.Error("wrong count")
		}
		// The names beside them and everything without a name go their usual way.
		for _, name := range []string{"example.com", "neighbour.www.doubleclick.net", "xdoubleclick.net", "www.google.com"} {
			plain := r
			plain.BlockAds = false
			if way(t, r, C.TCP, name, 443) != way(t, plain, C.TCP, name, 443) {
				t.Error("changed the way of ", name)
			}
		}
		// What the person has written down is stronger than the list.
		own := r
		own.Domains = []string{"doubleclick.net"}
		if way(t, own, C.TCP, "www.doubleclick.net", 443) == "REJECT" {
			t.Error("a site of the person is blocked")
		}
		own = r
		own.Direct = []string{"www.doubleclick.net"}
		if way(t, own, C.TCP, "www.doubleclick.net", 443) != "DIRECT" {
			t.Error("a site past the server is blocked")
		}
	}
}

// Nothing that the app itself or a site of its lists needs may be in the list, or the switch would look like a broken server.
func TestAdsLeaveTheAppAlone(t *testing.T) {
	names := ads()
	if names == nil || !strings.Contains(adsLicense, "MIT License") {
		t.Fatal("no list, or a list without its licence")
	}
	needed := slices.Concat(strings.Fields(listed), shippedNames)
	for _, list := range approvedSites {
		needed = append(needed, list...)
	}
	for _, address := range slices.Concat(siteURLs, secureDNS, twinDNS, []string{testURL, traceURL}) {
		target, _ := url.Parse(address)
		needed = append(needed, target.Hostname())
	}
	pages, _ := filepath.Glob("../src/*.java")
	pages = append(pages, "../../../proxy_workbench/unblock/public_sources.json")
	link := regexp.MustCompile(`https://([a-z0-9.-]+\.[a-z]+)`)
	for _, file := range pages {
		text, err := os.ReadFile(file)
		if err != nil {
			continue // a standalone source tree
		}
		for _, found := range link.FindAllSubmatch(text, -1) {
			needed = append(needed, string(found[1]))
		}
	}
	if len(needed) < 120 {
		t.Fatal("the names of the app were not found: ", len(needed))
	}
	for _, name := range needed {
		for _, name := range []string{name, "www." + name, "api." + name, "cdn." + name, "m." + name} {
			if names.Has(name) {
				t.Error("needed and blocked: ", name)
			}
		}
	}
}

func TestAdNamesOfAHostsFile(t *testing.T) {
	names, err := adNames(strings.NewReader("# title\n127.0.0.1 localhost\n0.0.0.0 0.0.0.0\n0.0.0.0 ads.example # why\n0.0.0.0 local\n" +
		"::1 ip6-localhost\n0.0.0.0 Track.Example\n0.0.0.0 a/b.example\n0.0.0.0 two.example three.example\n0.0.0.0 *.wild.example\n"))
	if err != nil || !slices.Equal(names, []string{"ads.example", "track.example"}) {
		t.Fatal(names, err)
	}
	var packed bytes.Buffer
	if err := packAds(strings.NewReader("0.0.0.0 ads.example\n"), &packed); err != nil {
		t.Fatal(err)
	}
	swap(t, &adsPacked, packed.Bytes())
	if set := ads(); !set.Has("ads.example") || set.Has("x.ads.example") || set.Has("example") {
		t.Fatal("packed wrongly")
	}
	swap(t, &adsPacked, packed.Bytes()[:20])
	if ads() != nil || len(openRequest{BlockAds: true}.blocking(nil)) != 0 {
		t.Fatal("a damaged list must not stop the session")
	}
}

// The list lives as long as the session, so it has to be small.
func TestAdsAreLight(t *testing.T) {
	var before, after runtime.MemStats
	runtime.GC()
	runtime.ReadMemStats(&before)
	names := ads()
	runtime.GC()
	runtime.ReadMemStats(&after)
	grown := int64(after.HeapAlloc) - int64(before.HeapAlloc)
	t.Logf("%d KiB stay, %d KiB passed through", grown>>10, (after.TotalAlloc-before.TotalAlloc)>>10)
	if grown > 4<<20 {
		t.Error("too heavy: ", grown)
	}
	runtime.KeepAlive(names)
}
