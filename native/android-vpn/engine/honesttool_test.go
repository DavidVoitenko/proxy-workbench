//go:build !android

// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"net/http/httptest"
	"slices"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

// dialsTo leads every name to two servers of this computer: one for port 443 and one for all others.
func dialsTo(secure, plain string) dialing {
	return func(ctx context.Context, _ string, port int) (net.Conn, error) {
		if port == 443 {
			return new(net.Dialer).DialContext(ctx, "tcp", secure)
		}
		return new(net.Dialer).DialContext(ctx, "tcp", plain)
	}
}

func TestPlacedNodesShowWhereSitesSeeThem(t *testing.T) {
	swap(t, &seedLoopback, true)
	swap(t, &nodeTimeout, 2*time.Second)
	t.Setenv("SEEDTOOL_SPEED_BUDGET", "0")
	for _, same := range []bool{true, false} {
		origin(t)
		tracer(t, same, "loc=DE\nwarp=off")
		list, _ := lines(t, 2)
		raw, _ := json.Marshal(list)
		var out bytes.Buffer
		if err := placedNodes(bytes.NewReader(raw), &out, 10*time.Second); err != nil {
			t.Fatal(err)
		}
		var got []placedResult
		if err := json.Unmarshal(out.Bytes(), &got); err != nil || len(got) != 2 {
			t.Fatal(out.String(), err)
		}
		if !strings.HasPrefix(got[0].Exit, "198.51.100.") || (got[0].Exit == got[1].Exit) != same || got[0].Country != "DE" {
			t.Fatal("two entries of one machine cannot be told from two machines", same, got)
		}
	}
	// Behind WARP the address proves nothing, so neither it nor the country is told.
	origin(t)
	tracer(t, true, "loc=DE\nwarp=on")
	list, _ := lines(t, 1)
	raw, _ := json.Marshal(list)
	var out bytes.Buffer
	if err := placedNodes(bytes.NewReader(raw), &out, 10*time.Second); err != nil || strings.Contains(out.String(), "exit") {
		t.Fatal(out.String(), err)
	}
}

func TestHonestLookTellsFalsePagesFromSilence(t *testing.T) {
	swap(t, &proxyTime, time.Second)
	swap(t, &proxySites, []string{"example.com"}) // the name in the certificate of httptest
	swap(t, &plainPages, []plainPage{
		{"http://one.example/", http.StatusOK, "<HTML>Success</HTML>"},
		{"http://two.example/", http.StatusOK, "success"},
	})
	var mode atomic.Int32
	plain := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		text := map[string]string{"one.example": "<HTML>Success</HTML>", "two.example": "success\n"}[r.Host]
		switch mode.Load() {
		case 1: // a page with something in it that its owner has not written
			text = strings.Replace(text, "</HTML>", "<script src=//ads.example/x.js></script></HTML>", 1)
		case 2: // the page stumbles only once
			if mode.Store(0); r.Host == "one.example" {
				http.Error(w, "busy", http.StatusBadGateway)
				return
			}
		case 3: // another page for everything
			w.Header().Set("Location", "http://shop.example/")
			w.WriteHeader(http.StatusFound)
			return
		}
		fmt.Fprint(w, text)
	}))
	t.Cleanup(plain.Close)
	good := trusted(t, func(http.ResponseWriter, *http.Request) {})
	stranger, _ := secureServer(t)
	silent, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	address := silent.Addr().String()
	silent.Close()

	for _, one := range []struct {
		name          string
		mode          int32
		secure, plain string
		want          honestResult
	}{
		{"honest", 0, good.Listener.Addr().String(), plain.Listener.Addr().String(), honestResult{Plain: 2}},
		{"one page changed", 1, good.Listener.Addr().String(), plain.Listener.Addr().String(), honestResult{Plain: 1, Other: 1}},
		{"a stumble", 2, good.Listener.Addr().String(), plain.Listener.Addr().String(), honestResult{Plain: 2}},
		{"a shop instead", 3, good.Listener.Addr().String(), plain.Listener.Addr().String(), honestResult{Other: 2}},
		{"a false certificate", 0, stranger, plain.Listener.Addr().String(), honestResult{Plain: 2, Forged: true}},
		{"silence", 0, address, address, honestResult{}},
	} {
		mode.Store(one.mode)
		if got := lookHonest(context.Background(), dialsTo(one.secure, one.plain), 0); got != one.want {
			t.Error(one.name, "gave", got, "and not", one.want)
		}
	}
}

func TestHonestNodesAnswersForEveryServer(t *testing.T) {
	swap(t, &seedLoopback, true)
	swap(t, &proxyTime, 2*time.Second)
	swap(t, &proxySites, nil)
	page := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { fmt.Fprintln(w, "success") }))
	t.Cleanup(page.Close)
	swap(t, &plainPages, []plainPage{{page.URL, http.StatusOK, "success"}})
	list, _ := lines(t, 2)
	raw, _ := json.Marshal(append(list, map[string]any{"type": "trojan", "server": "10.0.0.1", "port": 443, "password": "pw"}))
	var out bytes.Buffer
	if err := honestNodes(bytes.NewReader(raw), &out, 10*time.Second); err != nil {
		t.Fatal(err)
	}
	var got []honestResult
	if err := json.Unmarshal(out.Bytes(), &got); err != nil {
		t.Fatal(out.String(), err)
	}
	slices.SortFunc(got, func(a, b honestResult) int { return a.At - b.At })
	if len(got) != 2 || got[0] != (honestResult{At: 0, Plain: 1}) || got[1] != (honestResult{At: 1, Plain: 1}) {
		t.Fatal(got)
	}
	out.Reset()
	if err := honestNodes(strings.NewReader("[]"), &out, time.Second); err != nil || strings.TrimSpace(out.String()) != "[]" {
		t.Fatal(out.String(), err)
	}
}
