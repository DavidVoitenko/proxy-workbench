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
