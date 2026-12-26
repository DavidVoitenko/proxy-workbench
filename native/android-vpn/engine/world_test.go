// SPDX-License-Identifier: GPL-3.0-only
// Local imitations of networks that close the usual places. Nothing here leaves loopback.

package main

import (
	"compress/gzip"
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"slices"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/common/utils"
	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
)

// ---- Whether only approved sites open ----

// guarded lets only some names and addresses through.
type guarded struct {
	silentNetwork
	open []string
	odd  map[string]string // another outcome of the greeting
	udp  string
}

func (guarded) systemDNS(string) answers { return answers{"ok", []string{"93.184.216.34"}} }
func (g guarded) quic(string, string) string {
	return sure(g.udp == "", "silent", g.udp)
}
func (g guarded) visit(_ string, _ int, name string, _ manner) visit {
	if word := g.odd[name]; word != "" {
		return visit{TCP: "ok", TLS: word}
	}
	if slices.Contains(g.open, name) {
		return visit{TCP: "ok", TLS: "ok"}
	}
	return visit{TCP: "ok", TLS: "timeout"}
}

func TestNetworkWithApprovedSites(t *testing.T) {
	swap(t, &largeSites, []string{"www.google.com", "www.microsoft.com", "www.apple.com"})
	swap(t, &quietSites, []string{"www.iana.org", "www.debian.org", "www.openstreetmap.org", "9.9.9.9"})
	yes, no := "yes", "no"
	for name, tc := range map[string]struct {
		country string
		net     guarded
		want    string
	}{
		"an open network":                         {"TR", guarded{open: []string{"example.com", "github.com", "1.1.1.1"}}, no},
		"one approved foreign service":            {"IR", guarded{open: []string{"github.com"}}, yes},
		"a large service, and no list at all":     {"TM", guarded{open: []string{"www.google.com"}}, yes},
		"nobody knows the country":                {"", guarded{open: []string{"www.apple.com", "8.8.8.8"}}, yes},
		"a site of the country":                   {"IR", guarded{open: []string{"aparat.com"}}, yes},
		"the same site elsewhere proves nothing":  {"TR", guarded{open: []string{"aparat.com"}}, ""},
		"the list of the desktop":                 {"RU", guarded{open: []string{"ya.ru", "vk.com"}}, yes},
		"every known site is blocked by its name": {"CN", guarded{open: []string{"www.debian.org", "www.apple.com"}}, no},
		"nothing opens":                           {"MM", guarded{}, ""},
		"a sign-in page answers everywhere": {"TR", guarded{odd: map[string]string{"example.com": "untrusted", "github.com": "untrusted",
			"www.wikipedia.org": "untrusted", "1.1.1.1": "untrusted", "8.8.8.8": "untrusted"}}, ""},
	} {
		found := openness(tc.net, tc.country)
		got := ""
		if found.Active != nil {
			got = sure(*found.Active, yes, no)
		}
		if got != tc.want {
			t.Errorf("%s: %q instead of %q, %v", name, got, tc.want, found)
		}
		if found.clock() {
			t.Error("the clock is right:", name)
		}
		if got == yes && reason(found, "keys") != "allowed_only" || tc.want == "" && name == "nothing opens" && reason(found, "keys") != "offline" {
			t.Errorf("%s: %s", name, reason(found, "keys"))
		}
	}
	for want, net := range map[string]guarded{"open": {udp: "answered"}, "closed": {open: []string{"example.com", "1.1.1.1"}}, "unknown": {}} {
		if got := look(net, "TR").UDP; got != want {
			t.Error("datagrams:", got, "instead of", want)
		}
	}
}

// A wrong date of the phone is named, and one site that has let its certificate run out is not taken for it.
func TestWrongClock(t *testing.T) {
	old := map[string]string{}
	for _, name := range controlSites {
		old[name] = "expired"
	}
	for name, tc := range map[string]struct {
		net  guarded
		want bool
	}{
		"every certificate is too old":    {guarded{odd: old}, true},
		"some of them live longer":        {guarded{open: []string{"github.com", "1.1.1.1"}, odd: map[string]string{"www.wikipedia.org": "expired", "8.8.8.8": "expired"}}, true},
		"one site has forgotten to renew": {guarded{open: []string{"github.com"}, odd: map[string]string{"example.com": "expired"}}, false},
	} {
		found := look(tc.net, "TR")
		if found.Clock != tc.want || (reason(found.allowedReport, "keys") == "clock") != tc.want {
			t.Error(name, found.Clock, reason(found.allowedReport, "keys"))
		}
	}
}

func TestSlowLineIsNoticed(t *testing.T) {
	swap(t, &slowLine, 100*time.Millisecond)
	list := []service{{"192.0.2.1", "a"}, {"192.0.2.2", "b"}}
	line := func(wait time.Duration, word string) greeter {
		return func(string, int, string, time.Duration) string { time.Sleep(wait); return word }
	}
	if !crawls(line(200*time.Millisecond, "passed"), list) || crawls(line(0, "passed"), list) || crawls(line(200*time.Millisecond, "tls_silent"), list) {
		t.Fatal("wrong pace")
	}
}

// ---- Names ----

func TestOtherAddressOfTheResolver(t *testing.T) {
	good := fixed{"a.example": "192.0.2.1"}
	for name, first := range map[string]resolver.Resolver{"silent": &quiet{}, "refused": &failing{}} {
		began := time.Now()
		names := &ordered{Resolver: &twins{first, good}, second: fixed{"a.example": "10.10.34.34"}, gate: new(gate)}
		if ips, err := names.LookupIPv4(context.Background(), "a.example"); err != nil || ips[0].String() != "192.0.2.1" || time.Since(began) > 2*time.Second {
			t.Fatal(name, ips, err, time.Since(began))
		}
	}
	other := &failing{}
	if _, err := (&twins{good, other}).LookupIPv4(context.Background(), "none.example"); !errors.Is(err, resolver.ErrIPNotFound) || other.count.Load() != 0 {
		t.Fatal("a missing name was asked again", err)
	}
	began := time.Now()
	names := &ordered{Resolver: &twins{&quiet{}, &quiet{}}, second: good, gate: new(gate)}
	if ips, err := names.LookupIPv4(context.Background(), "a.example"); err != nil || ips[0].String() != "192.0.2.1" || time.Since(began) > secureTime+time.Second {
		t.Fatal("the resolver of the network had no turn", err, time.Since(began))
	}
}

// A question with half a second in all says nothing about the resolver. The servers after it are still asked for in secret.
func TestAHurriedQuestionCondemnsNoResolver(t *testing.T) {
	names := &ordered{Resolver: &quiet{}, second: fixed{"a.example": "192.0.2.1"}, gate: new(gate)}
	hurried, cancel := context.WithTimeout(context.Background(), 450*time.Millisecond)
	defer cancel()
	if ips, err := names.LookupIPv4(hurried, "a.example"); err != nil || len(ips) != 1 || names.down.Load() {
		t.Fatal(ips, err, names.down.Load())
	}
	patient, end := context.WithTimeout(context.Background(), 1700*time.Millisecond)
	defer end()
	if _, err := names.LookupIPv4(patient, "a.example"); err != nil || !names.down.Load() {
		t.Fatal("a silent resolver holds up every question", err)
	}
	names = &ordered{Resolver: &failing{}, second: names.second, gate: new(gate)} // one that refuses has answered in time
	again, stop := context.WithTimeout(context.Background(), 450*time.Millisecond)
	defer stop()
	if _, err := names.LookupIPv4(again, "a.example"); err != nil || !names.down.Load() {
		t.Fatal(err, names.down.Load())
	}
}

// ---- Forms of the first bytes ----

// The filter stands before every site, so the form that has opened one of them is the first for the next.
func TestFormForNewSites(t *testing.T) {
	o := newOpen(serverless, nil)
	if fmt.Sprint(o.turns("a.example")) != "[0 1 2 3]" {
		t.Fatal(o.turns("a.example"))
	}
	o.proven("a.example", 2)
	if fmt.Sprint(o.turns("a.example"), o.turns("b.example")) != "[2 3] [2 0 1 3]" {
		t.Fatal(o.turns("a.example"), o.turns("b.example"))
	}
	o.proven("b.example", 0) // an old site that needs the first form
	if fmt.Sprint(o.turns("b.example"), o.turns("c.example")) != "[0 1 2 3] [2 0 1 3]" {
		t.Fatal(o.turns("b.example"), o.turns("c.example"))
	}
	o.proven("c.example", 3) // the plain form is no way around anything
	if o.best != 2 {
		t.Fatal(o.best)
	}
	if relayed := newOpen(detect, C.ProxyAdapter(o)); true {
		relayed.proven("a.example", 1)
		if fmt.Sprint(relayed.turns("a.example"), relayed.turns("b.example")) != "[1] [0 1]" {
			t.Fatal("one blocked site sent all others through the server")
		}
	}

	swap[resolver.Resolver](t, &resolver.DirectHostResolver, fixed{domain: "127.0.0.1", "www.blocked-too.example": "127.0.0.1"})
	server, settings := secureServer(t)
	// Refuses divided records and looks into whole segments, so only the second form passes.
	network := newCensor(t, server, false, func(s [][]byte) bool { return refusesDividedRecord(s) || inOneSegment(s) })
	o = newOpen(serverless, nil)
	visit := func(name string, before int32) int32 {
		conn, err := o.DialContext(context.Background(), &C.Metadata{NetWork: C.TCP, Host: name, DstPort: network.port()})
		if err != nil {
			t.Fatal(err)
		}
		defer conn.Close()
		conn.SetDeadline(time.Now().Add(10 * time.Second))
		if err = tls.Client(conn, &tls.Config{ServerName: name, InsecureSkipVerify: true, MinVersion: settings.MinVersion}).Handshake(); err != nil {
			t.Fatal(name, err)
		}
		return network.count.Load() - before
	}
	first := visit(domain, 0)
	if second := visit("www.blocked-too.example", first); first < 2 || second != 1 {
		t.Fatal("the next site took every form again", first, second)
	}
}

// ---- Lists ----

// mirror is a host with lists. The mode of its line decides what the network does to it.
func mirror(t *testing.T, text string) (*line, string) {
	return host(t, func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/none" {
			http.NotFound(w, r)
			return
		}
		io.WriteString(w, text)
	})
}

func host(t *testing.T, answer http.HandlerFunc) (*line, string) {
	server := httptest.NewUnstartedServer(answer)
	server.StartTLS()
	t.Cleanup(func() { server.CloseClientConnections(); server.Close() })
	if testRoots == nil {
		swap(t, &testRoots, x509.NewCertPool())
	}
	testRoots.AddCert(server.Certificate())
	road := newLine(t, server.Listener.Addr().String())
	return road, fmt.Sprintf("https://127.0.0.1:%d", road.port())
}

type taken struct {
	arrived
	text string
	when time.Duration
}

func tell(list []taken) (text string) {
	for _, item := range list {
		text += fmt.Sprint(item.arrived, item.when, item.text[:min(40, len(item.text))], "; ")
	}
	return
}

func gather(t *testing.T, task *gatherTask, nodes ...map[string]any) (list []taken) {
	t.Helper()
	near, far := net.Pipe()
	began := time.Now()
	if !task.valid() {
		t.Fatal("refused", task)
	}
	go func() {
		defer far.Close()
		far.Write(frame('R', task.run(openRequest{Nodes: nodes, Pick: -1}, far)))
	}()
	for {
		var head [5]byte
		if _, err := io.ReadFull(near, head[:]); err != nil {
			t.Fatal(err)
		}
		body := make([]byte, binary.BigEndian.Uint32(head[1:]))
		io.ReadFull(near, body)
		switch head[0] {
		case 'L':
			next := taken{when: time.Since(began)}
			json.Unmarshal(body, &next.arrived)
			list = append(list, next)
		case 'F':
			list[len(list)-1].text += string(body)
		case 'R':
			for _, item := range list {
				if len(item.text) != item.Size {
					t.Fatal("the frames of two lists are mixed", item.arrived, len(item.text))
				}
			}
			return
		}
	}
}

func TestListsFromAnyMirror(t *testing.T) {
	swap(t, &nextMirror, 150*time.Millisecond)
	swap(t, &nodeTurn, 400*time.Millisecond)
	swap(t, &silence, 500*time.Millisecond)
	swap(t, &answerTime, 200*time.Millisecond)
	swap(t, &nodeTimeout, time.Second)
	long := strings.Repeat("trojan://x@one.example:443\n", 2500) // 67 KB
	shut, a := mirror(t, long)
	shut.mode.Store(mute)
	good, b := mirror(t, long)
	refused, c := mirror(t, long)
	refused.mode.Store(closed)

	// The first host swallows everything and the second one refuses. The third one has the list.
	list := gather(t, &gatherTask{Lists: [][]string{{a + "/1", c + "/1", b + "/1"}}, Limit: 1 << 20, Wait: 10})
	if len(list) != 1 || !list[0].Whole || list[0].text != long || list[0].when > 2*time.Second {
		t.Fatal(tell(list))
	}
	// A host that has failed goes last for the next lists.
	known := &hosts{failed: map[string]int{}}
	known.note("https://one.example/a", false)
	known.note("https://two.example/a", true)
	if order := known.sorted([]string{"https://one.example/b", "https://new.example/b", "https://two.example/b"}); order[0] != "https://two.example/b" || order[2] != "https://one.example/b" {
		t.Fatal(order)
	}
	// Four lists, one of them nowhere. A closed one does not hold up the others.
	list = gather(t, &gatherTask{Lists: [][]string{{a + "/1"}, {b + "/2"}, {b + "/none"}, {b + "/3"}}, Limit: 1 << 20, Wait: 4})
	// They come side by side, each with its number, and whichever is ready goes first.
	slices.SortFunc(list, func(a, b taken) int { return a.At - b.At })
	if len(list) != 2 || list[0].At != 1 || list[1].At != 3 || list[1].when > 2*time.Second {
		t.Fatal(tell(list))
	}
	// Every connection stops after its first kilobytes: what has come is worth its whole lines.
	good.mode.Store(halfWay)
	list = gather(t, &gatherTask{Lists: [][]string{{b + "/1"}}, Limit: 1 << 20, Wait: 10})
	if len(list) != 1 || list[0].Whole || list[0].Size < 1000 || !strings.HasPrefix(long, list[0].text) {
		t.Fatal(tell(list))
	}
	good.mode.Store(passing)
	// A list that is too long loses its end and nothing else.
	list = gather(t, &gatherTask{Lists: [][]string{{b + "/1"}}, Limit: 10_000, Wait: 10})
	if len(list) != 1 || !list[0].Whole || list[0].text != long[:10_000] {
		t.Fatal(tell(list))
	}
	for name, bad := range map[string]gatherTask{"no address": {Lists: [][]string{{}}, Limit: 1, Wait: 1}, "in the clear": {Lists: [][]string{{"http://a.example/x"}}, Limit: 1, Wait: 1},
		"a password": {Lists: [][]string{{"https://a:b@a.example/x"}}, Limit: 1, Wait: 1}, "no lists": {Limit: 1, Wait: 1}, "no end": {Lists: [][]string{{b}}, Limit: 1}} {
		if bad.valid() {
			t.Error("accepted:", name)
		}
	}
}

// On a slow line another copy of the same list would take its half, and mobile data costs money. A list that only
// trickles is another matter: then the next address has its turn.
func TestSlowListIsAskedOnce(t *testing.T) {
	swap(t, &nextMirror, 200*time.Millisecond)
	swap(t, &nodeTurn, 300*time.Millisecond)
	swap(t, &nodeTimeout, time.Second)
	part := strings.Repeat("trojan://x@one.example:443\n", 400) // 11 KB
	slowly := func(text string) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			for range 12 {
				if _, err := io.WriteString(w, text); err != nil {
					return
				}
				w.(http.Flusher).Flush()
				time.Sleep(100 * time.Millisecond)
			}
		}
	}
	_, slow := host(t, slowly(part))
	_, trickle := host(t, slowly("trojan://"))
	road, other := mirror(t, part)
	list := gather(t, &gatherTask{Lists: [][]string{{slow + "/1", other + "/1"}}, Limit: 1 << 20, Wait: 10})
	if len(list) != 1 || !list[0].Whole || len(list[0].text) != 12*len(part) || road.count.Load() != 0 {
		t.Fatal("asked twice", road.count.Load(), tell(list))
	}
	list = gather(t, &gatherTask{Lists: [][]string{{trickle + "/1", other + "/1"}}, Limit: 1 << 20, Wait: 10})
	if len(list) != 1 || !list[0].Whole || list[0].text != part || road.count.Load() != 1 {
		t.Fatal("waits for a list that hardly comes", road.count.Load(), tell(list))
	}
}

// The hosts of the lists pack them to an eighth, so a network that stops a connection after 16 KB still lets most of them
// through, and the phone pays for less.
func TestListsArePacked(t *testing.T) {
	swap(t, &silence, 300*time.Millisecond)
	swap(t, &nextMirror, 100*time.Millisecond)
	var text strings.Builder
	for i := range 1200 { // 80 KB
		fmt.Fprintf(&text, "vless://11111111-1111-4111-8111-%012x@%d.example:443?security=tls&type=ws#%d\n", i*7919, i, i)
	}
	road, address := host(t, func(w http.ResponseWriter, r *http.Request) {
		if !strings.Contains(r.Header.Get("Accept-Encoding"), "gzip") {
			io.WriteString(w, text.String())
			return
		}
		w.Header().Set("Content-Encoding", "gzip")
		packed := gzip.NewWriter(w)
		io.WriteString(packed, text.String())
		packed.Close()
	})
	task := &gatherTask{Lists: [][]string{{address + "/1"}}, Limit: 1 << 20, Wait: 5}
	if list := gather(t, task); len(list) != 1 || !list[0].Whole || list[0].text != text.String() {
		t.Fatal(tell(list))
	}
	road.mode.Store(halfWay)
	if list := gather(t, task); len(list) != 1 || list[0].Size < 30_000 || !strings.HasPrefix(text.String(), list[0].text) {
		t.Fatal("little has come", tell(list))
	}
	road.mode.Store(passing)
	task.Limit = 10_000 // of the text, not of what comes over the line
	if list := gather(t, task); len(list) != 1 || list[0].text != text.String()[:10_000] {
		t.Fatal(tell(list))
	}
}

// Where every host of the lists is closed, a server that works brings them.
func TestListsThroughServer(t *testing.T) {
	origin(t)
	swap(t, &nextMirror, 100*time.Millisecond)
	swap(t, &nodeTurn, 200*time.Millisecond)
	swap(t, &answerTime, 200*time.Millisecond)
	swap(t, &nodeTimeout, 2*time.Second)
	list, _ := lines(t, 1)
	// The far side of the server has another way to the host than the phone, where nothing listens.
	address, settings := secureServer(t)
	swap(t, &testRoots, settings.RootCAs)
	swap(t, &pinnedNames, &ordered{Resolver: fixed{domain: "127.0.0.1"}, gate: new(gate)})
	pastCensor.Store(&address)
	task := &gatherTask{Lists: [][]string{{fmt.Sprintf("https://%s:%d/list", domain, freePort(t))}}, Limit: 1 << 20, Wait: 5}
	if found := gather(t, task); len(found) != 0 {
		t.Fatal(found)
	}
	if found := gather(t, task, list...); len(found) != 1 || !strings.HasPrefix(found[0].text, "GET "+domain) {
		t.Fatal(found)
	}
	// While a session is on, the host of a list hears only of the server, also when the direct way is open.
	road, open := mirror(t, "trojan://x@one.example:443\n")
	task = &gatherTask{Lists: [][]string{{open + "/list"}}, Limit: 1 << 20, Wait: 5, Only: true}
	if found := gather(t, task); len(found) != 0 || road.count.Load() != 0 {
		t.Fatal("the phone was shown", found)
	}
	if found := gather(t, task, list...); len(found) != 1 || road.count.Load() != 1 {
		t.Fatal(found, road.count.Load())
	}
}

func TestListsBackoffAndConditionalGet(t *testing.T) {
	swap(t, &nextMirror, 100*time.Millisecond)
	swap(t, &backoffBase, 10*time.Second)
	var busyHits, mirrorHits atomic.Int32
	_, busy := host(t, func(w http.ResponseWriter, r *http.Request) {
		busyHits.Add(1)
		w.Header().Set("Retry-After", "60")
		w.WriteHeader(http.StatusTooManyRequests)
	})
	var sawETag, sawMod atomic.Bool
	_, good := host(t, func(w http.ResponseWriter, r *http.Request) {
		mirrorHits.Add(1)
		if r.Header.Get("If-None-Match") == `"v1"` {
			sawETag.Store(true)
			if r.Header.Get("If-Modified-Since") == "Wed, 23 Dec 2026 12:00:00 GMT" {
				sawMod.Store(true)
			}
			w.WriteHeader(http.StatusNotModified)
			return
		}
		w.Header().Set("ETag", `"v1"`)
		w.Header().Set("Last-Modified", "Wed, 23 Dec 2026 12:00:00 GMT")
		io.WriteString(w, "trojan://x@one.example:443\n")
	})

	// First call hits busy (429), backs it off, and falls over to good mirror.
	// Second call sharing the same hosts table skips busy entirely.
	h := newHosts()
	task := &gatherTask{
		Lists: [][]string{{busy + "/1", good + "/1"}},
		Limit: 1 << 20,
		Wait:  5,
	}
	bypass := &open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: []step{{}}}
	direct := func() dialing { return via(bypass) }
	body1, info1 := task.raceMeta(context.Background(), h, []string{busy + "/1", good + "/1"}, direct, nil, false)
	if !info1.Whole || info1.From != 1 || len(body1) == 0 || !h.cooling(busy+"/1") || h.cooling(good+"/1") {
		t.Fatalf("first race failed: whole=%v len=%d busyCool=%v goodCool=%v", info1.Whole, len(body1), h.cooling(busy+"/1"), h.cooling(good+"/1"))
	}
	body2, info2 := task.raceMeta(context.Background(), h, []string{busy + "/2", good + "/2"}, direct, nil, false)
	if !info2.Whole || info2.From != 1 || len(body2) == 0 || busyHits.Load() != 1 || mirrorHits.Load() != 2 {
		t.Fatalf("expected backoff to skip repeated 429 hits: busy=%d mirror=%d whole=%v", busyHits.Load(), mirrorHits.Load(), info2.Whole)
	}

	// Second gather sends If-None-Match / If-Modified-Since and receives NotModified frame with size 0.
	condTask := &gatherTask{
		Lists:      [][]string{{good + "/1"}},
		Limit:      1 << 20,
		Wait:       5,
		Validators: map[string]validator{good + "/1": {ETag: `"v1"`, Modified: "Wed, 23 Dec 2026 12:00:00 GMT"}},
	}
	near, far := net.Pipe()
	go func() {
		defer far.Close()
		far.Write(frame('R', condTask.run(openRequest{Pick: -1}, far)))
	}()
	var gotNotModified bool
	for {
		var head [5]byte
		if _, err := io.ReadFull(near, head[:]); err != nil {
			t.Fatal(err)
		}
		body := make([]byte, binary.BigEndian.Uint32(head[1:]))
		io.ReadFull(near, body)
		if head[0] == 'L' {
			var info arrived
			json.Unmarshal(body, &info)
			gotNotModified = info.NotModified && info.Size == 0
		} else if head[0] == 'R' {
			break
		}
	}
	if !gotNotModified || !sawETag.Load() || !sawMod.Load() {
		t.Fatalf("conditional GET failed: notMod=%v etag=%v mod=%v", gotNotModified, sawETag.Load(), sawMod.Load())
	}
}

// A list that the network has cut must not be called the present one, or its host says "not modified" and the rest never comes.
func TestACutListKeepsNoMark(t *testing.T) {
	_, cut := host(t, func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("ETag", `"one"`)
		w.Header().Set("Content-Length", "100000")
		io.WriteString(w, strings.Repeat("trojan://x@one.example:443\n", 100))
	})
	task := &gatherTask{Lists: [][]string{{cut + "/1"}}, Limit: 1 << 20, Wait: 3}
	near, far := net.Pipe()
	go func() {
		defer far.Close()
		far.Write(frame('R', task.run(openRequest{Pick: -1}, far)))
	}()
	for {
		var head [5]byte
		if _, err := io.ReadFull(near, head[:]); err != nil {
			t.Fatal(err)
		}
		body := make([]byte, binary.BigEndian.Uint32(head[1:]))
		io.ReadFull(near, body)
		if head[0] == 'R' {
			t.Fatal("the piece did not come")
		} else if head[0] == 'L' {
			var info arrived
			json.Unmarshal(body, &info)
			if info.Whole || info.Size == 0 || info.ETag != "" || info.Modified != "" {
				t.Fatalf("%+v", info)
			}
			go io.Copy(io.Discard, near)
			return
		}
	}
}

// ---- Servers that answer and then stop ----

func checked(t *testing.T, r openRequest) (reports []report, result byte) {
	t.Chdir(t.TempDir())
	C.SetHomeDir(".")
	near, far := net.Pipe()
	go func() { defer far.Close(); r.serve(far, checkOnly) }()
	for {
		var tag [1]byte
		if _, err := io.ReadFull(near, tag[:]); err != nil {
			return
		}
		if tag[0] != 'S' {
			result = tag[0]
			continue
		}
		var size [2]byte
		io.ReadFull(near, size[:])
		body := make([]byte, binary.BigEndian.Uint16(size[:]))
		io.ReadFull(near, body)
		var found report
		json.Unmarshal(body, &found)
		reports = append(reports, found)
	}
}

func TestCheckFindsCutServers(t *testing.T) {
	origin(t)
	swap(t, &nodeTimeout, 2*time.Second)
	list, roads := lines(t, 2)
	roads[0].mode.Store(halfWay)
	reports, result := checked(t, openRequest{Nodes: list, Pick: -1, Whole: true})
	if last := reports[len(reports)-1]; result != '+' || len(last.Rows) != 2 || last.Rows[0][1] < 1 || fmt.Sprint(last.Cuts) != "[0]" {
		t.Fatal(string(result), reports)
	}
	for _, r := range reports {
		for _, row := range r.Rows {
			if row[0] == 0 && row[1] > 0 && len(r.Cuts) == 0 {
				t.Fatal("the server was told as a good one first", r)
			}
		}
	}
	if reports, _ = checked(t, openRequest{Nodes: list, Pick: -1}); len(reports[len(reports)-1].Cuts) != 0 {
		t.Fatal("asked without a reason", reports)
	}
}

func TestCheckIsPatientOnSlowLine(t *testing.T) {
	origin(t)
	swap(t, &nodeTimeout, 600*time.Millisecond)
	list, roads := lines(t, 1)
	delay := newDelay(t, roads[0].Addr().String(), 350*time.Millisecond) // each answer takes longer than one test may
	list[0]["port"] = float64(delay)
	if _, result := checked(t, openRequest{Nodes: list, Pick: -1}); result != '!' {
		t.Fatal("the line is not slow enough for this test")
	}
	swap(t, &slowNow, func() bool { time.Sleep(100 * time.Millisecond); return true })
	reports, result := checked(t, openRequest{Nodes: list, Pick: -1})
	if last := reports[len(reports)-1]; result != '+' || !last.Slow || last.Rows[0][1] < 1 {
		t.Fatal(string(result), reports)
	}
	if !slices.ContainsFunc(reports, func(r report) bool { return r.Slow && len(r.Rows) == 0 }) {
		t.Fatal("the search has not heard that it takes longer", reports)
	}
	// The same for the check of a free server, which also has to open some sites.
	swap(t, &nodeTimeout, 600*time.Millisecond)
	swap(t, &proofSites, nil)
	reports, _ = checked(t, openRequest{Nodes: list, Pick: -1, Proof: true})
	if last := reports[len(reports)-1]; !last.Slow || len(last.Rows) != 1 || last.Rows[0][1] < 1 || last.Asked != 1 {
		t.Fatal("a free server on a slow line looks dead", reports)
	}
	// The session on that line knows it from the check, or the found server would look dead.
	swap(t, &nodeTimeout, 600*time.Millisecond)
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true})
	if event, ok := s.next().(report); !ok || event.Real != 0 {
		t.Fatal("the line is not slow enough for a session", event)
	}
	s.stop()
	openRequest{Slow: true}.settle()
	s = start(t, openRequest{Nodes: list, Pick: 0, Everything: true})
	s.until("a page over the slow line", working(0))
}

// The computer that builds the app asks which servers of the lists answer.
func TestSeedsOfRelease(t *testing.T) {
	swap(t, &seedLoopback, true)
	origin(t)
	swap(t, &nodeTimeout, 2*time.Second)
	list, roads := lines(t, 3)
	roads[1].mode.Store(closed)
	body, _ := json.Marshal(append(list, map[string]any{"type": "future"}))
	var out strings.Builder
	if err := aliveNodes(strings.NewReader(string(body)), &out, 10*time.Second); err != nil {
		t.Fatal(err)
	}
	var rows [][2]int
	if json.Unmarshal([]byte(out.String()), &rows) != nil || len(rows) != 2 || rows[0][0]+rows[1][0] != 2 {
		t.Fatal(out.String())
	}
	if aliveNodes(strings.NewReader("{"), &out, time.Second) == nil {
		t.Fatal("accepted")
	}
}

// The workflow checks which servers open a page and which country sites see behind them.
func TestPlacedOfFresh(t *testing.T) {
	swap(t, &seedLoopback, true)
	origin(t)
	swap(t, &nodeTimeout, 2*time.Second)
	tracer(t, true, "loc=DE\nwarp=off")
	list, roads := lines(t, 3)
	roads[1].mode.Store(closed)
	body, _ := json.Marshal(append(list, map[string]any{"type": "future"}))
	var out strings.Builder
	if err := placedNodes(strings.NewReader(string(body)), &out, 10*time.Second); err != nil {
		t.Fatal(err)
	}
	var rows []placedResult
	if json.Unmarshal([]byte(out.String()), &rows) != nil || len(rows) != 2 || rows[0].At+rows[1].At != 2 ||
		rows[0].Delay <= 0 || rows[1].Delay <= 0 || rows[0].Country != "DE" || rows[1].Country != "DE" {
		t.Fatal(out.String())
	}
	tracer(t, true, "loc=DE\nwarp=plus")
	single, _ := json.Marshal(list[:1])
	out.Reset()
	if err := placedNodes(strings.NewReader(string(single)), &out, 10*time.Second); err != nil {
		t.Fatal(err)
	}
	rows = nil
	if json.Unmarshal([]byte(out.String()), &rows) != nil || len(rows) != 1 || rows[0].Delay <= 0 || rows[0].Country != "" {
		t.Fatal(out.String())
	}
	if placedNodes(strings.NewReader("{"), &out, time.Second) == nil {
		t.Fatal("accepted")
	}
}

// newDelay is a line on which every piece of an answer comes late.
func newDelay(t *testing.T, target string, wait time.Duration) int {
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { l.Close() })
	go func() {
		for {
			near, err := l.Accept()
			if err != nil {
				return
			}
			go func() {
				defer near.Close()
				far, err := net.Dial("tcp4", target)
				if err != nil {
					return
				}
				defer far.Close()
				go io.Copy(far, near)
				part := make([]byte, 1<<16)
				for {
					n, err := far.Read(part)
					if err != nil {
						return
					}
					time.Sleep(wait)
					if _, err = near.Write(part[:n]); err != nil {
						return
					}
				}
			}()
		}
	}()
	return l.Addr().(*net.TCPAddr).Port
}

// ---- What the last session has learned ----

func TestFormOfTheLastTimeGoesFirst(t *testing.T) {
	for asked, want := range map[int]int{0: 0, 1: 1, 2: 2, 3: 0, 99: 0, -1: 0} {
		cfg, err := openRequest{Form: asked}.config(checkOnly, nil)
		if err != nil {
			t.Fatal(err)
		}
		p := openRequest{}.pilot(io.Discard, cfg, nil, nil)
		if p.direct == nil || p.direct.first() != want {
			t.Error(asked, p.direct)
		}
		if order := p.direct.turns("new.example"); order[0] != want || len(order) != len(serverless) {
			t.Error("a form is missing", order)
		}
	}
}

var defaultTwinDNS = twinDNS // before TestMain clears twinDNS for loopback tests

func TestIndependentFallbackDoH(t *testing.T) {
	if !slices.Contains(defaultTwinDNS, "https://94.140.14.140/dns-query") || !slices.Contains(defaultTwinDNS, "https://94.140.14.141/dns-query") {
		t.Fatalf("twinDNS missing independent fallback endpoints: %v", defaultTwinDNS)
	}
	fallback := dnsServer(t)
	primary := &failing{}
	clearDNS := &failing{}
	names := &ordered{Resolver: &twins{primary, client([]string{fallback.URL + "/dns-query"}, "https", "")}, second: clearDNS, gate: new(gate)}
	ips, err := names.LookupIPv4(context.Background(), "a.example")
	if err != nil || len(ips) != 1 || ips[0].String() != "192.0.2.7" || clearDNS.count.Load() != 0 {
		t.Fatalf("expected fallback DoH without calling second: ips=%v err=%v clear=%d", ips, err, clearDNS.count.Load())
	}
}

func TestListsFailoverAcrossManyMirrors(t *testing.T) {
	swap(t, &nextMirror, 100*time.Millisecond)
	swap(t, &nodeTurn, 400*time.Millisecond)
	swap(t, &silence, 400*time.Millisecond)
	swap(t, &backoffBase, 10*time.Second)
	body := strings.Repeat("trojan://x@one.example:443\n", 1500)
	l1, m1 := mirror(t, body)
	l1.mode.Store(mute)
	l2, m2 := mirror(t, body)
	l2.mode.Store(closed)
	_, m3 := host(t, func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusTooManyRequests)
	})
	_, m4 := mirror(t, body) // /none returns 404
	l5, m5 := mirror(t, body)
	l5.mode.Store(mute)
	_, m6 := mirror(t, body)
	list := gather(t, &gatherTask{
		Lists: [][]string{{m1 + "/a", m2 + "/b", m3 + "/c", m4 + "/none", m5 + "/e", m6 + "/f"}},
		Limit: 1 << 20,
		Wait:  10,
	})
	if len(list) != 1 || !list[0].Whole || list[0].text != body {
		t.Fatalf("failed to reach 6th mirror: %s", tell(list))
	}
}

type sinkholeNet struct {
	silentNetwork
	addr string
}

func (s sinkholeNet) systemDNS(name string) answers {
	if name == "github.com" {
		return answers{"ok", []string{"140.82.121.3"}}
	}
	return answers{"ok", []string{s.addr}}
}
func (s sinkholeNet) visit(_ string, _ int, name string, _ manner) visit {
	if name == "github.com" {
		return visit{TCP: "ok", TLS: "ok"}
	}
	return visit{TCP: "timeout"}
}

func TestPoisonedDNSSinkholes(t *testing.T) {
	for _, addr := range []string{"0.0.0.0", "::", "127.0.0.1", "::1", "127.0.0.2", "d0::11"} {
		report := newInquiry(sinkholeNet{addr: addr}).diagnose("example.org", 443, "")
		if report.Code != "dns_poisoned" {
			t.Errorf("sinkhole %s: got %s, want dns_poisoned", addr, report.Code)
		}
	}
	priv := newInquiry(sinkholeNet{addr: "10.0.0.5"}).diagnose("example.org", 443, "")
	if priv.Code != "unknown" {
		t.Errorf("private 10.0.0.5: got %s, want unknown", priv.Code)
	}
}

type stubProxy struct {
	C.Proxy
	kind C.AdapterType
	wait time.Duration
	ok   bool
}

func (s stubProxy) Type() C.AdapterType { return s.kind }
func (s stubProxy) Close() error        { return nil }
func (s stubProxy) URLTest(ctx context.Context, _ string, _ utils.IntRanges[uint16]) (uint16, error) {
	if s.ok {
		return 15, nil
	}
	select {
	case <-time.After(s.wait):
		return 0, errors.New("timeout")
	case <-ctx.Done():
		return 0, ctx.Err()
	}
}

func TestSurveyCutsWaitOnSilentUDP(t *testing.T) {
	proxies := map[int]C.Proxy{
		0: stubProxy{kind: C.Trojan, ok: true},
		1: stubProxy{kind: C.Vless, ok: true},
	}
	// First 8 UDP probes fail quickly so udpFailed >= 4 before any slow UDP probe starts.
	for i := 2; i < 10; i++ {
		proxies[i] = stubProxy{kind: C.Hysteria2, wait: 40 * time.Millisecond}
	}
	for i := 10; i < 14; i++ {
		kind := C.Hysteria2
		if i%2 == 0 {
			kind = C.WireGuard
		}
		proxies[i] = stubProxy{kind: kind, wait: 10 * time.Second}
	}
	began := time.Now()
	rows := surveyed(context.Background(), pace{lanes: 4, most: 4, limit: 3 * time.Second}, proxies,
		func(int) string { return testURL }, 0, func([]tested) {})
	elapsed := time.Since(began)
	if len(rows) != len(proxies) {
		t.Fatalf("got %d rows, want %d", len(rows), len(proxies))
	}
	// With limit=3s, capped UDP tests after 4 failures + 2 TCP successes take ~1s instead of 3s.
	if elapsed >= 2200*time.Millisecond {
		t.Fatalf("silent UDP wave was not sped up: elapsed=%v", elapsed)
	}
	alive := 0
	for _, r := range rows {
		if r.delay > 0 {
			alive++
		}
	}
	if alive != 2 {
		t.Fatalf("got %d alive, want 2", alive)
	}
}
