//go:build !android

// SPDX-License-Identifier: GPL-3.0-only
// Loopback tests for the --opens seedtool mode.

package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestOpensNodesLoopback(t *testing.T) {
	swap(t, &seedLoopback, true)
	swap(t, &nodeTimeout, 2*time.Second)
	swap(t, &serviceTime, 2*time.Second)
	origin(t)

	var traceBody atomic.Value
	traceBody.Store("ip=198.51.100.1\nloc=DE\nwarp=off\n")
	srv := trusted(t, func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/trace":
			w.WriteHeader(http.StatusOK)
			_, _ = io.WriteString(w, traceBody.Load().(string))
		case "/chatgpt":
			w.WriteHeader(http.StatusOK)
			_, _ = io.WriteString(w, "ok")
		case "/claude":
			w.WriteHeader(http.StatusForbidden)
			_, _ = io.WriteString(w, "app-unavailable-in-region")
		case "/gemini":
			w.WriteHeader(http.StatusOK)
			_, _ = io.WriteString(w, "ok")
		case "/captcha":
			w.Header().Set("cf-mitigated", "challenge")
			w.WriteHeader(http.StatusForbidden)
			_, _ = io.WriteString(w, "<title>Just a moment...</title>")
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	})
	swap(t, &traceURL, srv.URL+"/trace")

	needs := []need{
		{ID: "chatgpt", Probes: []probe{{URL: srv.URL + "/chatgpt", Method: http.MethodGet, Statuses: []int{200}}}},
		{ID: "claude", Probes: []probe{{URL: srv.URL + "/claude", Method: http.MethodGet, Statuses: []int{200}}},
			Refusals: []refusal{{Marker: "app-unavailable-in-region", Code: "site_country"}}},
		{ID: "gemini", Probes: []probe{{URL: srv.URL + "/gemini", Method: http.MethodGet, Statuses: []int{200}}},
			Outside: []string{"CN"}, Decides: true},
		{ID: "captcha", Probes: []probe{{URL: srv.URL + "/captcha", Method: http.MethodGet, Statuses: []int{200}}}},
	}

	list, roads := lines(t, 3)
	roads[1].mode.Store(mute)

	reqBytes, err := json.Marshal(opensRequest{Nodes: list, Needs: needs, Trace: srv.URL + "/trace"})
	if err != nil {
		t.Fatal(err)
	}
	var out bytes.Buffer
	if err := opensNodes(bytes.NewReader(reqBytes), &out, 15*time.Second); err != nil {
		t.Fatal(err)
	}
	rawOut := out.String()
	if strings.Contains(rawOut, "127.0.0.1") || strings.Contains(rawOut, testUUID) || strings.Contains(rawOut, "Example-Key1") {
		t.Fatalf("output leaked node address or key: %s", rawOut)
	}
	var got []opensResult
	if err := json.Unmarshal(out.Bytes(), &got); err != nil {
		t.Fatalf("invalid json %q: %v", rawOut, err)
	}
	if len(got) != 2 || got[0].At != 0 || got[1].At != 2 {
		t.Fatalf("expected results at 0 and 2, got %+v", got)
	}
	for _, row := range got {
		if row.Country != "DE" {
			t.Errorf("row %d: country=%q, want DE", row.At, row.Country)
		}
		if row.Answers["chatgpt"] != "" || row.Answers["claude"] != "site_country" ||
			row.Answers["gemini"] != "" || row.Answers["captcha"] != "site_captcha" {
			t.Errorf("row %d: unexpected answers %+v", row.At, row.Answers)
		}
	}

	// Country from published outside list marks gemini as site_country.
	traceBody.Store("ip=198.51.100.2\nloc=CN\nwarp=off\n")
	out.Reset()
	oneReq, _ := json.Marshal(opensRequest{Nodes: list[:1], Needs: needs, Trace: srv.URL + "/trace"})
	if err := opensNodes(bytes.NewReader(oneReq), &out, 15*time.Second); err != nil {
		t.Fatal(err)
	}
	got = nil
	if err := json.Unmarshal(out.Bytes(), &got); err != nil {
		t.Fatal(err)
	}
	if len(got) != 1 || got[0].Country != "CN" || got[0].Answers["gemini"] != "site_country" {
		t.Fatalf("expected CN gemini refusal, got %+v", got)
	}

	// WARP hides exit country, so node is skipped.
	traceBody.Store("ip=198.51.100.3\nloc=NL\nwarp=plus\n")
	out.Reset()
	if err := opensNodes(bytes.NewReader(oneReq), &out, 15*time.Second); err != nil {
		t.Fatal(err)
	}
	if strings.TrimSpace(out.String()) != "[]" {
		t.Fatalf("expected [] under WARP, got %s", out.String())
	}
}

func TestOpensNodesStrangeInputAndValidation(t *testing.T) {
	var out bytes.Buffer
	if err := opensNodes(strings.NewReader("{"), &out, 5*time.Second); err == nil {
		t.Fatal("expected error for broken JSON")
	}

	for name, body := range map[string]string{
		"plain http probe": `{"nodes":[],"needs":[{"ID":"a","Probes":[{"URL":"http://example.com/","Method":"GET","Statuses":[200]}]}],"trace":"https://example.com/trace"}`,
		"post method":      `{"nodes":[],"needs":[{"ID":"a","Probes":[{"URL":"https://example.com/","Method":"POST","Statuses":[200]}]}],"trace":"https://example.com/trace"}`,
		"empty trace":      `{"nodes":[],"needs":[{"ID":"a","Probes":[{"URL":"https://example.com/","Method":"GET","Statuses":[200]}]}],"trace":""}`,
	} {
		out.Reset()
		if err := opensNodes(strings.NewReader(body), &out, 5*time.Second); err == nil {
			t.Errorf("%s: expected validation error", name)
		}
	}

	for name, body := range map[string]string{
		"empty nodes": `{"nodes":[],"needs":[{"ID":"a","Probes":[{"URL":"https://example.com/","Method":"GET","Statuses":[200]}]}],"trace":"https://example.com/trace"}`,
		"empty needs": `{"nodes":[{"type":"unknown"}],"needs":[],"trace":""}`,
	} {
		out.Reset()
		if err := opensNodes(strings.NewReader(body), &out, 5*time.Second); err != nil {
			t.Errorf("%s: unexpected error %v", name, err)
		} else if strings.TrimSpace(out.String()) != "[]" {
			t.Errorf("%s: got %q, want []", name, out.String())
		}
	}

	// With seedLoopback false, local and private targets must never be dialed.
	ln, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { ln.Close() })
	port := ln.Addr().(*net.TCPAddr).Port
	var hits atomic.Int32
	go func() {
		for {
			conn, err := ln.Accept()
			if err != nil {
				return
			}
			hits.Add(1)
			conn.Close()
		}
	}()

	strange := fmt.Sprintf(`{
		"nodes":[
			null,
			{},
			{"type":"unknown"},
			{"type":"trojan","server":"127.0.0.1","port":%d,"password":"pw","sni":"sni.example"},
			{"type":"trojan","server":"169.254.169.254","port":80,"password":"pw","sni":"sni.example"},
			{"type":"trojan","server":"10.0.0.1","port":443,"password":"pw","sni":"sni.example"}
		],
		"needs":[{"ID":"a","Probes":[{"URL":"https://example.com/","Method":"GET","Statuses":[200]}]}],
		"trace":"https://example.com/trace"
	}`, port)
	out.Reset()
	if err := opensNodes(strings.NewReader(strange), &out, 3*time.Second); err != nil {
		t.Fatalf("strange input failed: %v", err)
	}
	if strings.TrimSpace(out.String()) != "[]" {
		t.Fatalf("expected [], got %s", out.String())
	}
	if hits.Load() != 0 {
		t.Fatalf("loopback listener was dialed %d times, want 0", hits.Load())
	}
}

func TestOpensNodesConcurrencyAndBudget(t *testing.T) {
	swap(t, &seedLoopback, true)
	swap(t, &nodeTimeout, 2*time.Second)
	swap(t, &serviceTime, 2*time.Second)
	origin(t)

	var inFlight, maxInFlight atomic.Int32
	var sleepFor atomic.Int64
	sleepFor.Store(int64(80 * time.Millisecond))
	srv := trusted(t, func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/trace" {
			w.WriteHeader(http.StatusOK)
			_, _ = io.WriteString(w, "ip=198.51.100.1\nloc=DE\nwarp=off\n")
			return
		}
		cur := inFlight.Add(1)
		for {
			prev := maxInFlight.Load()
			if cur <= prev || maxInFlight.CompareAndSwap(prev, cur) {
				break
			}
		}
		defer inFlight.Add(-1)
		select {
		case <-time.After(time.Duration(sleepFor.Load())):
		case <-r.Context().Done():
			return
		}
		w.WriteHeader(http.StatusOK)
	})
	swap(t, &traceURL, srv.URL+"/trace")

	base, _ := lines(t, 1)
	clones := make([]map[string]any, 12)
	for i := range clones {
		clones[i] = base[0]
	}
	reqBytes, err := json.Marshal(opensRequest{
		Nodes: clones,
		Needs: []need{{ID: "s", Probes: []probe{{URL: srv.URL + "/s", Method: http.MethodGet, Statuses: []int{200}}}}},
		Trace: srv.URL + "/trace",
	})
	if err != nil {
		t.Fatal(err)
	}
	var out bytes.Buffer
	if err := opensNodes(bytes.NewReader(reqBytes), &out, 15*time.Second); err != nil {
		t.Fatal(err)
	}
	var got []opensResult
	if err := json.Unmarshal(out.Bytes(), &got); err != nil {
		t.Fatal(err)
	}
	if len(got) != 12 {
		t.Fatalf("got %d results, want 12", len(got))
	}
	if peak := maxInFlight.Load(); peak > opensLanes {
		t.Fatalf("max concurrency %d exceeded opensLanes %d", peak, opensLanes)
	}

	// Tight budget must stop promptly and emit a valid JSON list.
	sleepFor.Store(int64(2 * time.Second))
	out.Reset()
	began := time.Now()
	if err := opensNodes(bytes.NewReader(reqBytes), &out, 200*time.Millisecond); err != nil {
		t.Fatal(err)
	}
	if took := time.Since(began); took >= time.Second {
		t.Fatalf("opensNodes did not stop within budget: took %v", took)
	}
	got = nil
	if err := json.Unmarshal(out.Bytes(), &got); err != nil {
		t.Fatalf("invalid JSON after budget expiry: %q (%v)", out.String(), err)
	}
}
