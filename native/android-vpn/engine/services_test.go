// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bytes"
	"crypto/x509"
	"encoding/json"
	"io"
	"maps"
	"net/http"
	"net/http/httptest"
	"os"
	"slices"
	"sync/atomic"
	"testing"
	"time"
)

type recordedServices struct {
	Trace string
	Rules []need
	Cases []struct {
		Title   string
		Answers map[string][]json.RawMessage
		Want    map[string]string
	}
}

func recordings(t *testing.T) (table recordedServices) {
	data, err := os.ReadFile("testdata/services.json")
	if err != nil || json.Unmarshal(data, &table) != nil || len(table.Rules) != 9 || len(table.Cases) < 150 {
		t.Fatal("no recordings", err, len(table.Rules), len(table.Cases))
	}
	return
}

// Every recorded answer of the nine services means here what it means on the desktop.
func TestServices(t *testing.T) {
	table := recordings(t)
	if !validNeeds(table.Rules, table.Trace) {
		t.Fatal("the rules of the desktop are refused")
	}
	for _, tc := range table.Cases {
		var questions atomic.Int32
		found := answersOf(table.Rules, table.Trace, func(address, method string) (visit, string) {
			questions.Add(1)
			answer := tc.Answers[address]
			if answer == nil {
				return visit{TCP: "timeout"}, ""
			}
			var status int
			var fields map[string]string
			var body string
			json.Unmarshal(answer[0], &status)
			json.Unmarshal(answer[1], &fields)
			json.Unmarshal(answer[2], &body)
			header := http.Header{}
			for name, value := range fields {
				header.Set(name, value)
			}
			if method == http.MethodHead {
				body = ""
			}
			p := &page{Status: status, Outcome: "complete"}
			p.inspect(header, []byte(body), true)
			return visit{TCP: "ok", TLS: "ok", HTTP: p}, header.Get("Location") + "\n" + body
		})
		if !maps.Equal(found, tc.Want) {
			t.Errorf("%s: the desktop says %v, the phone %v", tc.Title, tc.Want, found)
		}
		if tc.Title == "all work" && questions.Load() != 13 {
			t.Error("an address is asked more than once", questions.Load())
		}
	}
}

func TestServicesRefuseForeignRules(t *testing.T) {
	table := recordings(t)
	for name, change := range map[string]func(*need){
		"plain": func(n *need) { n.Probes = []probe{{URL: "http://a.example/", Method: "GET", Statuses: []int{200}}} },
		"login": func(n *need) {
			n.Probes = []probe{{URL: "https://a:b@a.example/", Method: "GET", Statuses: []int{200}}}
		},
		"post":  func(n *need) { n.Probes = []probe{{URL: "https://a.example/", Method: "POST", Statuses: []int{200}}} },
		"empty": func(n *need) { n.Probes = nil },
	} {
		wrong := table.Rules[0]
		if change(&wrong); validNeeds([]need{wrong}, table.Trace) {
			t.Error("accepted:", name)
		}
	}
	if validNeeds(table.Rules, "") || !validNeeds(nil, "") {
		t.Error("the page about the country")
	}
}

// chatServer stands in for one service behind real servers of real protocols: it answers by the address that it sees.
func chatServer(t *testing.T) (rules []need, trace string, refuse *atomic.Bool) {
	refuse = &atomic.Bool{}
	origin := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch {
		case r.URL.Path == "/trace":
			io.WriteString(w, "ip=192.0.2.1\nloc=PL\n")
		case refuse.Load():
			w.WriteHeader(403)
			io.WriteString(w, "unsupported_country_region_territory")
		default:
			w.WriteHeader(401)
			io.WriteString(w, `{"type": "invalid_request_error"}`)
		}
	}))
	t.Cleanup(origin.Close)
	roots := x509.NewCertPool()
	roots.AddCert(origin.Certificate())
	swap(t, &testRoots, roots)
	return []need{{ID: "chat", Probes: []probe{{URL: origin.URL + "/models", Method: "GET", Contains: "invalid_request_error", Statuses: []int{401}}},
		Refusals: []refusal{{"unsupported_country_region_territory", "site_country"}}, Outside: []string{"CN"}, Decides: true}}, origin.URL + "/trace", refuse
}

func TestServicesThroughNodes(t *testing.T) {
	rules, trace, refuse := chatServer(t)
	list := []map[string]any{}
	for _, node := range nodes(t) {
		text, _ := json.Marshal(node)
		list = append(list, parsed(t, string(text)))
	}
	socks := list[len(list)-3]
	r := openRequest{Nodes: []map[string]any{socks}, Pick: -1}
	r.install()
	_, proxies, _ := r.prepare(-1)
	for _, tc := range []struct {
		refuse bool
		want   string
	}{{false, ""}, {true, "site_country"}} {
		refuse.Store(tc.refuse)
		if found := answersOf(rules, trace, consult(via(proxies[0]))); found["chat"] != tc.want {
			t.Error("through a server:", found, "wanted", tc.want)
		}
	}
	refuse.Store(false)
	if found := answersOf(rules, trace, func(address, method string) (visit, string) {
		if address == trace {
			return visit{}, "ip=1\nloc=CN\n"
		}
		return consult(via(proxies[0]))(address, method)
	}); found["chat"] != "site_country" {
		t.Error("the published list does not count", found)
	}

	// A check of several servers names those with which the service works, and says so before the slow ones have ended.
	open := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(204) }))
	defer open.Close()
	swap(t, &testURL, open.URL+"/generate_204")
	swap(t, &nodeTimeout, 2*time.Second)
	dead := parsed(t, `{"type":"trojan","server":"127.0.0.1","port":1,"password":"x"}`)
	for _, tc := range []struct {
		refuse bool
		passed []int
		end    byte
	}{{false, []int{1}, '+'}, {true, nil, '!'}} {
		refuse.Store(tc.refuse)
		var out bytes.Buffer
		r := openRequest{Nodes: []map[string]any{dead, socks}, Pick: -1, Services: rules, Trace: trace}
		if !r.valid() {
			t.Fatal("the request is refused")
		}
		r.serve(&out, checkOnly)
		reports, last := readReports(t, out.Bytes())
		end := reports[len(reports)-1]
		if last != tc.end || !slices.Equal(end.Passed, tc.passed) || end.Asked != 1 {
			t.Error("the check ends with", string(last), end)
		}
	}
}

func readReports(t *testing.T, data []byte) (list []report, last byte) {
	for len(data) > 0 {
		if data[0] != 'S' {
			return list, data[0]
		}
		size := int(data[1])<<8 | int(data[2])
		var r report
		if err := json.Unmarshal(data[3:3+size], &r); err != nil {
			t.Fatal(err)
		}
		list, data = append(list, r), data[3+size:]
	}
	return
}
