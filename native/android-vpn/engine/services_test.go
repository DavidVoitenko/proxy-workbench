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
	"strings"
	"sync/atomic"
	"testing"
	"time"

	C "github.com/metacubex/mihomo/constant"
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

func shown(status int) visit {
	return visit{TCP: "ok", TLS: "ok", HTTP: &page{Status: status, Outcome: "sample"}}
}

// An ordinary site has to show its page, also after it has led to another host.
func TestOrdinarySite(t *testing.T) {
	moved := shown(301)
	moved.HTTP.Target = &place{"www.site.example", 443}
	pages := map[string]visit{"https://site.example/": moved, "https://www.site.example/": shown(200), "https://no.example/": shown(403),
		"https://cut.example/": {TCP: "ok", TLS: "ok", HTTP: &page{Status: 200, Outcome: "stalled"}}, "https://fake.example/": {TCP: "ok", TLS: "untrusted"}}
	for site, want := range map[string]string{"site.example": "", "no.example": "site_refused", "gone.example": "site_unreachable",
		"cut.example": "throttled", "fake.example": "tls_intercepted"} {
		rule := need{ID: site, Site: site}
		if !validNeeds([]need{rule}, "") { // it needs no page about the country
			t.Error("refused:", site)
		}
		if found := answersOf([]need{rule}, "", func(address, method string) (visit, string) {
			if method != "" {
				t.Error("not like a browser:", method)
			}
			return pages[address], ""
		}); found[site] != want {
			t.Error(site, found, "wanted", want)
		}
	}
	for _, site := range []string{"a b", "HTTP://x", "site.example/path", "Site.example"} {
		if validNeeds([]need{{ID: "x", Site: site}}, "") {
			t.Error("accepted:", site)
		}
	}
}

// A site that refuses every question, directly and through every server, must not make every server fail.
func TestProofOfAServer(t *testing.T) {
	for closed := range len(proofSites) + 1 {
		found := proven(func(address, _ string) (visit, string) {
			if at := slices.IndexFunc(proofSites, func(site string) bool { return address == "https://"+site+"/" }); at < closed {
				return shown(403), ""
			}
			return shown(200), ""
		})
		if want := len(proofSites)-closed >= proofs; found != want {
			t.Error(closed, "of the sites refuse, and the server is", found)
		}
	}
	// And a server that only answers the neutral test page is none.
	open := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(204) }))
	defer open.Close()
	swap(t, &testURL, open.URL+"/generate_204")
	swap(t, &nodeTimeout, 2*time.Second)
	list := nodes(t)
	text, _ := json.Marshal(list[len(list)-3])
	node := parsed(t, string(text))
	secure := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/trace" {
			w.Write([]byte("ip=198.51.100.7\nloc=DE\nwarp=off\n"))
			return
		}
		w.Write(bytes.Repeat([]byte("page "), 20000))
	}))
	defer secure.Close()
	roots := x509.NewCertPool()
	roots.AddCert(secure.Certificate())
	swap(t, &testRoots, roots)
	host := strings.TrimPrefix(secure.URL, "https://")
	swap(t, &traceURL, secure.URL+"/trace")
	for _, tc := range []struct {
		sites []string
		end   byte
	}{{[]string{host, host, "127.0.0.1:1", "127.0.0.1:1"}, '+'}, {[]string{host, "127.0.0.1:1", "127.0.0.1:1", "127.0.0.1:1"}, '!'}} {
		swap(t, &proofSites, tc.sites)
		var out bytes.Buffer
		openRequest{Nodes: []map[string]any{node}, Pick: -1, Proof: true, Places: true}.serve(&out, checkOnly)
		reports, last := readReports(t, out.Bytes())
		end := reports[len(reports)-1]
		if last != tc.end || (len(end.Passed) == 1) != (tc.end == '+') || len(end.Rows) != 1 || end.Rows[0][1] <= 0 || end.Places[0] != "DE" {
			t.Error("the check ends with", string(last), end)
		}
	}
}

func TestMeetSpreadsGoodBandWhileCallsStaysExact(t *testing.T) {
	rawNodes := []map[string]any{
		parsed(t, `{"type":"trojan","server":"127.0.0.1","port":1,"password":"a"}`),
		parsed(t, `{"type":"trojan","server":"127.0.0.1","port":2,"password":"b"}`),
		parsed(t, `{"type":"trojan","server":"127.0.0.1","port":3,"password":"c"}`),
	}
	proxies := map[int]C.Proxy{}
	test := func(map[int]C.Proxy, int, func([]tested)) []tested {
		return []tested{{at: 0, delay: 90}, {at: 1, delay: 100}, {at: 2, delay: 500}}
	}
	view := func(now int, rows []tested, _ map[int]bool) report { return report{Now: now} }
	// With Seed and Strangers, meet picks among good nodes (0 or 1), never slow node 2 first.
	seenFirst := map[int]bool{}
	for seed := uint64(1); seed < 30; seed++ {
		var out bytes.Buffer
		r := openRequest{Nodes: rawNodes, Strangers: []int{0, 1, 2}, Seed: seed}
		r.meet(&out, proxies, test, view, func(int) int { return 0 })
		reports, _ := readReports(t, out.Bytes())
		if len(reports) == 0 {
			t.Fatal("no report")
		}
		seenFirst[seedChoice(rawNodes, r.Seed)] = true
	}
	if !seenFirst[0] || !seenFirst[1] || seenFirst[2] {
		t.Fatalf("unexpected good-band picks: %v", seenFirst)
	}
}

func seedChoice(nodes []map[string]any, seed uint64) int {
	rows := []tested{{at: 0, delay: 90}, {at: 1, delay: 100}, {at: 2, delay: 500}}
	return orderGood(rows, seed, func(at int) string { return nodeSpreadKey(nodes[at], at) })[0].at
}

// One line carries the pages of one server after the other. The next one begins when the one before has ended, or beside it
// when that one takes long.
func TestServersTakeTurns(t *testing.T) {
	var line turns
	line.begin(100)
	began, next := time.Now(), make(chan time.Duration)
	wait := func() {
		line.begin(100)
		next <- time.Since(began)
	}
	go wait()
	time.Sleep(50 * time.Millisecond)
	line.end()
	if took := <-next; took > 350*time.Millisecond {
		t.Error("nobody loads, and the next one has waited for", took)
	}
	began = time.Now()
	go wait()
	if took := <-next; took < 350*time.Millisecond || took > 5*time.Second {
		t.Error("a slow server was followed after", took)
	}
	if line.running != 2 {
		t.Error("running:", line.running)
	}
}

// The pages of the proof show too that a network stops every connection halfway. One site that stops is its own affair.
func TestTheProofTellsCutServers(t *testing.T) {
	swap(t, &proofSites, []string{"a.example", "b.example", "c.example", "d.example"})
	stopped := visit{TCP: "ok", TLS: "ok", HTTP: &page{Status: 200, Outcome: "stalled", Size: 18 << 10}}
	full := visit{TCP: "ok", TLS: "ok", HTTP: &page{Status: 200, Outcome: "sample", Size: enough}}
	for name, tc := range map[string]struct {
		answers    []visit
		works, cut bool
	}{
		"every page stops":         {[]visit{stopped, stopped, stopped, stopped}, false, true},
		"one site stops":           {[]visit{stopped, full, full, full}, true, false},
		"one page came whole":      {[]visit{full, stopped, stopped, stopped}, false, false},
		"no site lets us in":       {[]visit{shown(403), shown(403), shown(403), shown(403)}, false, false},
		"nothing answers any more": {[]visit{{TCP: "timeout"}, {TCP: "timeout"}, {TCP: "timeout"}, {TCP: "timeout"}}, false, false},
	} {
		works, cut := openRequest{Proof: true}.weighed(func(address, _ string) (visit, string) {
			at := slices.IndexFunc(proofSites, func(site string) bool { return address == "https://"+site+"/" })
			time.Sleep(time.Duration(at) * 20 * time.Millisecond) // the last one of the list answers last
			return tc.answers[at], ""
		})
		if works != tc.works || cut != tc.cut {
			t.Error(name, works, cut)
		}
	}
}
