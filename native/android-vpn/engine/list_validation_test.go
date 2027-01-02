// SPDX-License-Identifier: GPL-3.0-only
package main

import (
	"bytes"
	"net/http"
	"strings"
	"testing"
	"time"
)

func TestListValidation(t *testing.T) {
	swap(t, &listKeys, []string{sampleKey})
	swap(t, &signedNow, func() time.Time { return time.Date(2026, 12, 23, 19, 0, 0, 0, time.UTC) })
	const path = "/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt"
	_, stale := host(t, func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusNotModified)
	})
	_, fresh := host(t, func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("ETag", strings.Repeat("x", 4096))
		w.Write(signedSample)
	})
	_, body, _ := bytes.Cut(signedSample, []byte("\n"))
	for _, cached := range []bool{false, true} {
		task := &gatherTask{Lists: [][]string{{stale + path, fresh + path}}, Limit: 1 << 20, Wait: 10}
		if cached {
			task.Validators = map[string]validator{stale + path: {ETag: `"old"`}}
		}
		list := gather(t, task)
		if len(list) != 1 || !list[0].Whole || list[0].text != string(body) || list[0].ETag != "" {
			t.Errorf("a mirror without a signed body stopped renewal (cached=%v)", cached)
		}
	}
	task := &gatherTask{Lists: [][]string{{stale + "/other"}}, Limit: 1 << 20, Wait: 10}
	if list := gather(t, task); len(list) != 0 {
		t.Error("unsolicited 304 accepted")
	}
	task.Lists = [][]string{{fresh + "/other"}}
	if list := gather(t, task); len(list) != 1 || list[0].ETag != "" {
		t.Error("oversized validator retained")
	}
}

func TestListRedirect(t *testing.T) {
	const project = "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt"
	check := (&fetchTask{URL: project, Follow: true}).client(nil).CheckRedirect
	start, _ := http.NewRequest("GET", project, nil)
	other, _ := http.NewRequest("GET", "https://mirror.example/list", nil)
	if check(other, []*http.Request{start}) == nil {
		t.Error("the unsigned GitHub exception followed a redirect")
	}
}

func TestSpareRedirectHardening(t *testing.T) {
	for _, orig := range []string{
		"https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@spare/updates.json",
		"https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/spare/updates.json",
	} {
		check := (&fetchTask{URL: orig, Follow: true}).client(nil).CheckRedirect
		start, _ := http.NewRequest("GET", orig, nil)
		cross, _ := http.NewRequest("GET", "https://evil.example/updates.json", nil)
		if check(cross, []*http.Request{start}) == nil {
			t.Errorf("cross-host redirect from %s was allowed", orig)
		}
		same, _ := http.NewRequest("GET", orig+"?v=2", nil)
		if err := check(same, []*http.Request{start}); err != nil {
			t.Errorf("same-host redirect from %s was blocked: %v", orig, err)
		}
		portChange, _ := http.NewRequest("GET", strings.Replace(orig, ".com/", ".com:8443/", 1), nil)
		portChange.URL.Host = start.URL.Hostname() + ":8443"
		if check(portChange, []*http.Request{start}) == nil {
			t.Errorf("port-changing redirect from %s was allowed", orig)
		}
	}
	const custom = "https://mirror.example/updates.json"
	check := (&fetchTask{URL: custom, Follow: true}).client(nil).CheckRedirect
	start, _ := http.NewRequest("GET", custom, nil)
	for _, target := range []string{
		"https://127.0.0.1/updates.json",
		"https://10.0.0.1/updates.json",
		"https://100.64.0.1/updates.json",
		"https://198.18.0.1/updates.json",
		"https://localhost/updates.json",
		"https://sub.localhost/updates.json",
		"https://[::1]/updates.json",
		"https://[::ffff:127.0.0.1]/updates.json",
	} {
		next, _ := http.NewRequest("GET", target, nil)
		if check(next, []*http.Request{start}) == nil {
			t.Errorf("private/loopback redirect to %s was allowed", target)
		}
	}
}

func TestListAtByteLimitKeepsNoValidator(t *testing.T) {
	_, server := host(t, func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("ETag", `"v1"`)
		w.Header().Set("Last-Modified", "Wed, 23 Dec 2026 12:00:00 GMT")
		w.Write([]byte("first\nsecond\n"))
	})
	task := &gatherTask{Lists: [][]string{{server + "/list"}}, Limit: 6, Wait: 5}
	list := gather(t, task)
	if len(list) != 1 || !list[0].Whole || list[0].text != "first\n" || list[0].ETag != "" || list[0].Modified != "" {
		t.Fatal("a requested prefix should end the race without marking the entire file as cached")
	}
}
