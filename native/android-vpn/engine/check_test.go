// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"crypto/x509"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"strconv"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"github.com/miekg/dns"
)

// loopback opens connections without a core.
func loopback(_ context.Context, host string, port int) (net.Conn, error) {
	return net.Dial("tcp", net.JoinHostPort(host, strconv.Itoa(port)))
}

func trusted(t *testing.T, handler http.HandlerFunc) *httptest.Server {
	server := httptest.NewTLSServer(handler)
	t.Cleanup(server.Close)
	pool := x509.NewCertPool()
	pool.AddCert(server.Certificate())
	swap(t, &testRoots, pool)
	return server
}

func TestSpeed(t *testing.T) {
	var refused, received atomic.Int64
	server := trusted(t, func(w http.ResponseWriter, r *http.Request) {
		switch {
		case r.URL.Path == "/closed":
			refused.Add(1)
			w.WriteHeader(http.StatusTooManyRequests)
		case r.Method == http.MethodPost:
			size, _ := io.Copy(io.Discard, r.Body)
			received.Add(size)
			time.Sleep(150 * time.Millisecond)
		default:
			// 40 Mbit/s for each of four connections.
			size, _ := strconv.Atoi(r.URL.Query().Get("bytes"))
			for block := make([]byte, 50_000); size > 0; size -= len(block) {
				if _, err := w.Write(block[:min(size, len(block))]); err != nil {
					return
				}
				w.(http.Flusher).Flush()
				time.Sleep(10 * time.Millisecond)
			}
		}
	})
	swap(t, &speedTime, 4*time.Second)
	swap(t, &speedSources, []speedSource{{Name: "closed", Down: server.URL + "/closed", Range: true},
		{Name: "open", Down: server.URL + "/file?bytes=%d", Up: server.URL + "/up"}})
	var steps []string
	var last map[string]any
	began := time.Now()
	newSpeedometer(loopback).run(context.Background(), func(answer map[string]any) {
		if last = answer; len(steps) == 0 || steps[len(steps)-1] != answer["step"] {
			steps = append(steps, answer["step"].(string))
		}
	})
	if took := time.Since(began); took > 5*time.Second {
		t.Fatal("too long", took)
	}
	if text := strings.Join(steps, " "); text != "delay down up done" || last["source"] != "open" || refused.Load() == 0 {
		t.Fatal(text, last)
	}
	down, up := last["down"].(float64), last["up"].(float64)
	if down < 40 || down > 170 || up <= 0 || last["delay"].(int) < 1 {
		t.Fatal(last)
	}
	if total := last["bytes"].(int64); total > 25_000_000 || received.Load() == 0 {
		t.Fatal("more than a person has agreed to", total)
	}
}

func TestSpeedOfClosedNetwork(t *testing.T) {
	swap(t, &speedSources, []speedSource{{Name: "nowhere", Down: "https://127.0.0.1:1/%d", Up: "https://127.0.0.1:1/"}})
	var last map[string]any
	newSpeedometer(loopback).run(context.Background(), func(answer map[string]any) { last = answer })
	if last["step"] != "done" || last["down"] != nil || last["up"] != nil || last["delay"] != nil {
		t.Fatal("a speed that nobody has measured", last)
	}
}

func zoneAnswer(question *dns.Msg, answers map[string]string) *dns.Msg {
	reply := new(dns.Msg).SetReply(question)
	found, ok := answers[question.Question[0].Name]
	if !ok {
		reply.Rcode = dns.RcodeNameError
		return reply
	}
	reply.Answer = []dns.RR{&dns.A{Hdr: dns.RR_Header{Name: question.Question[0].Name, Rrtype: dns.TypeA, Class: dns.ClassINET, Ttl: 1}, A: net.ParseIP(found)}}
	return reply
}

func TestReputation(t *testing.T) {
	first, second := "", ""
	lists := map[string]string{}
	server := trusted(t, func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/trace":
			fmt.Fprint(w, "ip=192.0.2.7\nloc=NL\nwarp=off\n")
		case "/first/192.0.2.7":
			fmt.Fprint(w, first)
		case "/second/192.0.2.7":
			fmt.Fprint(w, second)
		case "/tor":
			fmt.Fprint(w, `{"IsTor":false,"IP":"192.0.2.7"}`)
		case "/dns":
			body, _ := io.ReadAll(r.Body)
			question := new(dns.Msg)
			question.Unpack(body)
			packed, _ := zoneAnswer(question, lists).Pack()
			w.Write(packed)
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	})
	swap(t, &traceURL, server.URL+"/trace")
	swap(t, &knownURL, server.URL+"/first/")
	swap(t, &secondURL, server.URL+"/second/")
	swap(t, &torURL, server.URL+"/tor")
	swap(t, &secureDNS, []string{server.URL + "/dns"})
	swap(t, &blackLists, []string{"one.test", "two.test", "three.test"})
	one := func(country, kind string, vpn, hosting bool) string {
		return fmt.Sprintf(`{"status":"ok","192.0.2.7":{"network":{"provider":"Example\nNet","type":%q},"location":{"country_code":%q},
			"detections":{"proxy":false,"vpn":%t,"tor":false,"hosting":%t}}}`, kind, country, vpn, hosting)
	}
	two := func(country string, vpn, center bool) string {
		return fmt.Sprintf(`{"isp":{"org":"Other"},"location":{"country_code":%q},"risk":{"is_mobile":false,"is_vpn":%t,"is_tor":false,"is_proxy":false,"is_datacenter":%t}}`, country, vpn, center)
	}
	for _, tc := range []struct {
		name, first, second string
		lists               map[string]string
		want                string
	}{
		{"a home", one("NL", "Residential", false, false), two("NL", false, false), nil,
			`{"asked":3,"country":"NL","known":"no","lists":0,"place":"home","provider":"Example Net","tor":false}`},
		{"a known server", one("NL", "Hosting", true, true), two("DE", true, true), map[string]string{"7.2.0.192.two.test.": "127.0.0.3"},
			`{"asked":3,"country":"NL","known":"yes","lists":1,"other":"DE","place":"center","provider":"Example Net","tor":false}`},
		{"they disagree", one("DE", "Residential", true, false), two("SE", false, true), map[string]string{"7.2.0.192.one.test.": "127.255.255.254"},
			`{"asked":2,"known":"some","lists":0,"place":"","provider":"Example Net","tor":false}`},
		{"one is silent", "", two("NL", true, true), nil,
			`{"asked":3,"country":"NL","known":"","lists":0,"place":"","provider":"Other","tor":false}`},
		{"no flags", `{"status":"ok","192.0.2.7":{"network":{"type":"Hosting"},"detections":{}}}`, `{"risk":{}}`, nil,
			`{"asked":3,"known":"","lists":0,"place":""}`},
	} {
		first, second, lists = tc.first, tc.second, tc.lists
		got, _ := json.Marshal(reputation(context.Background(), loopback))
		if string(got) != tc.want {
			t.Errorf("%s:\n%s\n%s", tc.name, got, tc.want)
		}
	}
	swap(t, &traceURL, server.URL+"/nothing")
	if got := reputation(context.Background(), loopback); got["code"] != "silent" || len(got) != 1 {
		t.Fatal("facts about an address that nobody has seen", got)
	}
}

func TestLeaksAreCompared(t *testing.T) {
	ips := func(text string) (list []netip.Addr) {
		for _, one := range strings.Fields(text) {
			list = append(list, netip.MustParseAddr(one))
		}
		return
	}
	for _, tc := range [][3]string{
		{"", "192.0.2.1", "unknown"},
		{"198.51.100.4", "192.0.2.1", "hidden"},
		{"198.51.100.4", "", "hidden"},
		{"198.51.100.4 192.0.2.200", "192.0.2.1", "visible"},
		{"172.64.199.9", "172.64.199.20", "unknown"}, // the same public resolver on both ways
		{"2001:db8:1:2::1", "2001:db8:1:9::7", "visible"},
	} {
		if got := compareNames(ips(tc[0]), ips(tc[1])); got != tc[2] {
			t.Error(tc, got)
		}
	}
	at := func(ip string) *exit { return &exit{Address: ip} }
	if subscriber(at("192.0.2.1"), at("192.0.2.2")) || !subscriber(at("192.0.2.1"), at("192.0.2.1")) || subscriber(nil, at("192.0.2.1")) ||
		!subscriber(at("2001:db8:1:2::1"), at("2001:db8:1:2::99")) || subscriber(at("2001:db8:1::1"), at("192.0.2.1")) {
		t.Fatal("two subscribers taken for one, or one for two")
	}
	answer := func(_ context.Context, question *dns.Msg) (*dns.Msg, error) {
		reply := new(dns.Msg).SetReply(question)
		for _, words := range [][]string{{"ecs", "192.0.2.0/24/24"}, {"ip", "192.0.2.5"}, {"ns", "198.51.100.9"}} {
			reply.Answer = append(reply.Answer, &dns.TXT{Txt: words})
		}
		return reply, nil
	}
	if list := whoAsked(context.Background(), answer); len(list) != 2 || list[0].String() != "198.51.100.9" {
		t.Fatal(list)
	}
}

// The page asks over the channel of the session, and every answer has its number.
func TestExamination(t *testing.T) {
	server := trusted(t, func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(http.StatusNotFound) })
	swap(t, &traceURL, server.URL)
	swap(t, &traceURL6, server.URL)
	swap(t, &torURL, server.URL)
	swap(t, &resolverNames, nil)
	near, far := net.Pipe()
	defer near.Close()
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	go openRequest{}.examine(ctx, far)
	for id, kind := range []string{"leaks", "clean"} {
		examinations <- examination{id + 7, kind}
		var head [3]byte
		near.SetDeadline(time.Now().Add(30 * time.Second))
		if _, err := io.ReadFull(near, head[:]); err != nil || head[0] != 'Q' {
			t.Fatal(err, head)
		}
		body := make([]byte, binary.BigEndian.Uint16(head[1:]))
		io.ReadFull(near, body)
		var answer struct {
			ID                              int
			Kind, Code, Address, Six, Names string
		}
		if err := json.Unmarshal(body, &answer); err != nil || answer.ID != id+7 || answer.Kind != kind {
			t.Fatal(err, string(body))
		}
		if kind == "leaks" && (answer.Address != "unknown" || answer.Six != "unknown" || answer.Names != "unknown") || kind == "clean" && answer.Code != "silent" {
			t.Fatal("a silent network proves nothing", string(body))
		}
	}
}
