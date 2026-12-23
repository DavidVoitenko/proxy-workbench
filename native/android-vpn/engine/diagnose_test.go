// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"encoding/json"
	"fmt"
	"os"
	"reflect"
	"slices"
	"strings"
	"testing"
	"time"
)

// replay answers from a recorded example of the desktop, each list in its own order.
type replay struct {
	t     *testing.T
	six   bool
	calls struct {
		DNS, DoH    map[string][]answers
		Visit       map[string][]visit
		Certificate map[string][]*credential
		QUIC        map[string][]string
	}
}

func next[T any](t *testing.T, kind string, list map[string][]T, parts ...any) (value T) {
	key := strings.TrimSuffix(fmt.Sprintln(parts...), "\n")
	if len(list[key]) == 0 {
		t.Errorf("the desktop never asked for %s %q", kind, key)
		return
	}
	value, list[key] = list[key][0], list[key][1:]
	return
}

func (r *replay) services() []service {
	if r.six {
		return services6
	}
	return services
}
func (r *replay) systemDNS(name string) answers { return next(r.t, "dns", r.calls.DNS, name) }
func (r *replay) doh(name, resolver string) answers {
	return next(r.t, "doh", r.calls.DoH, name, resolver)
}
func (r *replay) visit(ip string, port int, name string, how manner) visit {
	word := func(value bool, yes, no string) string { return sure(value, yes, no) }
	return next(r.t, "visit", r.calls.Visit, ip, port, name, word(how.plain, "plain", "tls"),
		word(how.greeting, "greeting", "page"), word(how.system, "system", "public"))
}
func (r *replay) certificate(ip string, port int, name string) *credential {
	return next(r.t, "certificate", r.calls.Certificate, ip, port, name)
}
func (r *replay) quic(ip, name string) string {
	return next(r.t, "quic", r.calls.QUIC, ip, sure(name == "", "-", name))
}

func (r *replay) rest() (count int) {
	for _, list := range []any{r.calls.DNS, r.calls.DoH, r.calls.Visit, r.calls.Certificate, r.calls.QUIC} {
		for _, key := range reflect.ValueOf(list).MapKeys() {
			count += reflect.ValueOf(list).MapIndex(key).Len()
		}
	}
	return
}

func examples[T any](t *testing.T, name string) (list []T) {
	folder := "testdata"
	if other := os.Getenv("PWB_TEST_DATA"); other != "" { // more examples than the repository keeps
		folder = other
	}
	raw, err := os.ReadFile(folder + "/" + name)
	if err != nil {
		t.Fatal(err)
	}
	if err = json.Unmarshal(raw, &list); err != nil {
		t.Fatal(err)
	}
	return
}

func same(t *testing.T, what string, got, want any) {
	t.Helper()
	raw, _ := json.Marshal(got)
	var plain any
	json.Unmarshal(raw, &plain)
	if !reflect.DeepEqual(plain, want) {
		expected, _ := json.Marshal(want)
		t.Errorf("%s\n got %s\nwant %s", what, raw, expected)
	}
}

var quietOnes = quietSites // before TestMain takes them away from the tests that stay on loopback

func TestDiagnosisMatchesDesktop(t *testing.T) {
	swap(t, &busyTime, 0)
	swap(t, &quietSites, quietOnes)
	codes := map[string]bool{}
	for at, example := range examples[struct {
		Kind, Host, Country string
		Port                int
		Six                 bool
		Calls               json.RawMessage
		Report              any
		Advice              map[string]any
	}](t, "diagnose.json") {
		t.Run(fmt.Sprint(at), func(t *testing.T) {
			network := &replay{t: t, six: example.Six}
			if err := json.Unmarshal(example.Calls, &network.calls); err != nil {
				t.Fatal(err)
			}
			q := newInquiry(network)
			q.serial = true
			if example.Kind == "allowed" {
				report := q.allowedOnly(example.Country)
				want := example.Report.(map[string]any)
				delete(want, "passed")   // the desktop repeats names or addresses there
				network.calls.QUIC = nil // the phone asks about datagrams beside this, see look()
				same(t, "report", report, want)
			} else {
				report := q.diagnose(example.Host, example.Port, example.Country)
				if report.Whitelist != nil {
					delete(example.Report.(map[string]any)["whitelist"].(map[string]any), "passed")
				}
				same(t, "report", report, example.Report)
				same(t, "advice with a node", report.advise(true), example.Advice["true"])
				same(t, "advice without a node", report.advise(false), example.Advice["false"])
				codes[report.Code] = true
			}
			if left := network.rest(); left > 0 {
				t.Error("the desktop made", left, "more probes")
			}
		})
	}
	for _, code := range strings.Fields(`ok dns_poisoned ip_blocked sni_blocked throttled tls_intercepted block_page quic_blocked
		whitelist_only site_refused site_rate_limited offline unknown`) {
		if !codes[code] {
			t.Error("no example of", code)
		}
	}
}

// slow2 answers late, so the probes of one step overlap.
type sleepy struct{ prober }

func (s sleepy) visit(ip string, port int, name string, how manner) visit {
	time.Sleep(20 * time.Millisecond)
	return s.prober.visit(ip, port, name, how)
}

// Parallel probes keep the order of their start and never exceed the budget.
func TestInquiryTogether(t *testing.T) {
	q := newInquiry(sleepy{silentNetwork{}})
	began := time.Now()
	report := q.diagnose("example.org", 443, "")
	if report.Code != "offline" || q.remaining() < 0 || time.Since(began) > 2*time.Second {
		t.Fatal(report, q.remaining())
	}
	var order []string
	for _, item := range report.Evidence {
		order = append(order, item.Probe)
	}
	if want := "[system_dns doh doh control_dns"; !strings.HasPrefix(fmt.Sprint(order), want) {
		t.Fatal("the evidence lost its order", order)
	}
}

// A step inside a step must not wait for itself.
func TestInquiryNested(t *testing.T) {
	ended := make(chan siteReport)
	go func() { ended <- newInquiry(sleepy{openNetwork{}}).diagnose("example.org", 443, "") }()
	select {
	case report := <-ended:
		if report.Code != "ok" || report.Confidence != "high" || report.UDP != "open" || len(report.Evidence) != 6 {
			t.Fatal(report)
		}
	case <-time.After(10 * time.Second):
		t.Fatal("the probes wait for each other")
	}
}

// busyRouter refuses new connections until it had a rest.
type busyRouter struct {
	openNetwork
	free     time.Time
	approved bool // it had room for the first connections, and those are the approved sites
}

func (r busyRouter) visit(ip string, port int, name string, how manner) visit {
	if time.Now().Before(r.free) && !(r.approved && slices.Contains(approvedSites["RU"], name)) {
		return visit{TCP: "refused"}
	}
	return r.openNetwork.visit(ip, port, name, how)
}

func TestBusyRouterIsAskedAgain(t *testing.T) {
	for _, approved := range []bool{false, true} {
		began := time.Now()
		report := newInquiry(busyRouter{free: began.Add(time.Second), approved: approved}).allowedOnly("RU")
		if report.Active == nil || *report.Active || len(report.Evidence) > maxConnections+10 {
			t.Fatal("a busy router was taken for a censor", approved, report)
		}
	}
	// A network that goes on refusing is not asked for ever.
	swap(t, &busyTime, 10*time.Millisecond)
	report := newInquiry(busyRouter{free: time.Now().Add(time.Hour), approved: true}).allowedOnly("RU")
	if report.Active == nil || !*report.Active {
		t.Fatal(report)
	}
}

type openNetwork struct{ silentNetwork }

func (openNetwork) systemDNS(string) answers   { return answers{"ok", []string{"93.184.216.34"}} }
func (openNetwork) doh(string, string) answers { return answers{"ok", []string{"93.184.216.34"}} }
func (openNetwork) quic(string, string) string { return "answered" }
func (openNetwork) visit(string, int, string, manner) visit {
	return visit{TCP: "ok", TLS: "ok", HTTP: &page{Status: 200, Size: 50000, Outcome: "sample"}}
}

type silentNetwork struct{}

func (silentNetwork) services() []service                         { return services }
func (silentNetwork) systemDNS(string) answers                    { return answers{Outcome: "timeout"} }
func (silentNetwork) doh(string, string) answers                  { return answers{Outcome: "timeout"} }
func (silentNetwork) visit(string, int, string, manner) visit     { return visit{TCP: "timeout"} }
func (silentNetwork) certificate(string, int, string) *credential { return nil }
func (silentNetwork) quic(string, string) string                  { return "silent" }
