// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/http/httptest"
	"net/url"
	"slices"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/hub/executor"
)

// line is the way to one server. It can close, fall silent or stop every
// connection after its first kilobytes, as filters do with foreign addresses.
type line struct {
	net.Listener
	mode  atomic.Int32
	count atomic.Int32
	most  atomic.Int64 // bytes of a connection before halfWay stops it
}

const (
	passing = iota
	closed
	mute
	halfWay
)

func newLine(t *testing.T, target string) *line {
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	road := &line{Listener: l}
	road.most.Store(16 << 10)
	t.Cleanup(func() { l.Close() })
	go func() {
		for {
			conn, err := l.Accept()
			if err != nil {
				return
			}
			road.count.Add(1)
			go road.carry(conn, target)
		}
	}()
	return road
}

func (l *line) carry(near net.Conn, target string) {
	defer near.Close()
	if l.mode.Load() == closed {
		near.(*net.TCPConn).SetLinger(0)
		return
	}
	far, err := net.Dial("tcp4", target)
	if err != nil {
		return
	}
	defer far.Close()
	var total atomic.Int64
	copy := func(to, from net.Conn, done chan<- struct{}) {
		defer func() { done <- struct{}{} }()
		block := make([]byte, 4096)
		for {
			n, err := from.Read(block)
			if err != nil {
				return
			}
			if total.Add(int64(n)); l.mode.Load() == mute || l.mode.Load() == halfWay && total.Load() > l.most.Load() {
				continue // the bytes are lost, nobody is told
			}
			if _, err = to.Write(block[:n]); err != nil {
				return
			}
		}
	}
	done := make(chan struct{}, 2)
	go copy(far, near, done)
	go copy(near, far, done)
	<-done
}

func (l *line) port() int { return l.Addr().(*net.TCPAddr).Port }

// session flies the pilot of the shipped configuration. Only the TUN is missing.
type session struct {
	t      *testing.T
	conn   net.Conn
	events chan any // report or byte
	stop   func()   // ends the session as the app does
}

func start(t *testing.T, r openRequest) *session {
	swap(t, &glance, 100*time.Millisecond)
	swap(t, &retry, 200*time.Millisecond)
	for _, late := range []*time.Duration{&refusedSoon, &refusedLate} {
		swap(t, late, 300*time.Millisecond)
	}
	for _, late := range []*time.Duration{&unservedSoon, &unservedLate} {
		swap(t, late, 2400*time.Millisecond)
	}
	return startCalm(t, r)
}

// startCalm is start with the times that people have on their phones.
func startCalm(t *testing.T, r openRequest) *session {
	swap(t, &approvedSites, map[string][]string{"RU": {"127.0.0.1"}})
	swap(t, &controlSites, []string{"127.0.0.1"})
	t.Chdir(t.TempDir())
	C.SetHomeDir(".")
	near, far := net.Pipe()
	s := &session{t: t, conn: near, events: make(chan any, 100)}
	go func() {
		defer close(s.events)
		for {
			var tag [1]byte
			if _, err := io.ReadFull(near, tag[:]); err != nil {
				return
			}
			if tag[0] != 'S' && tag[0] != 'Q' && tag[0] != 'L' {
				s.events <- tag[0]
				continue
			}
			var size [2]byte
			io.ReadFull(near, size[:])
			body := make([]byte, binary.BigEndian.Uint16(size[:]))
			io.ReadFull(near, body)
			if tag[0] == 'Q' {
				var answer map[string]any
				json.Unmarshal(body, &answer)
				s.events <- answer
				continue
			}
			if tag[0] == 'L' {
				var event besideEvent
				json.Unmarshal(body, &event)
				s.events <- event
				continue
			}
			var found report
			json.Unmarshal(body, &found)
			s.events <- found
		}
	}()
	stopped := make(chan struct{})
	go func() {
		defer close(stopped)
		defer far.Close()
		r.fly(far)
	}()
	s.stop = sync.OnceFunc(func() {
		near.Close()
		// The process ends with its parent. Here a question makes the pilot notice it.
		for deadline := time.Now().Add(30 * time.Second); ; {
			select {
			case nudge <- struct{}{}:
			case <-stopped:
			}
			select {
			case <-stopped:
			case <-time.After(100 * time.Millisecond):
				if time.Now().Before(deadline) {
					continue
				}
				t.Error("the session outlived its parent")
			}
			break
		}
		select {
		case <-nudge:
		default:
		}
		quiet, _ := openRequest{}.config(checkOnly, nil)
		executor.ApplyConfig(quiet, true)
	})
	t.Cleanup(s.stop)
	return s
}

// fly is serve without a TUN.
func (r openRequest) fly(conn io.Writer) {
	names, sites := r.install()
	var members []map[string]any
	var rows []tested
	nodes, _, _ := r.prepare(r.Pick)
	for _, at := range order(nodes) {
		members = append(members, nodes[at])
		rows = append(rows, tested{at: at, delay: 1 + at})
	}
	cfg, err := r.config(checkOnly, members)
	if err != nil {
		return
	}
	r.begin(cfg, names, sites)
	r.pilot(conn, cfg, rows, func(now int, rows []tested) report {
		result := report{Now: now}
		for _, row := range rows {
			result.Rows = append(result.Rows, [2]int{row.at, row.delay})
		}
		return result
	}).fly(names)
}

func (s *session) next() any {
	s.t.Helper()
	select {
	case event, ok := <-s.events:
		if !ok {
			s.t.Fatal("the session has ended")
		}
		return event
	case <-time.After(30 * time.Second):
		s.t.Fatal("no message")
	}
	return nil
}

// until skips messages that do not matter.
func (s *session) until(what string, match func(any) bool) any {
	s.t.Helper()
	var seen []any
	for range 20 {
		event := s.next()
		if match(event) {
			return event
		}
		seen = append(seen, event)
	}
	s.t.Fatal("never saw: ", what, seen)
	return nil
}

// excuse is the reason why nothing works. No result may come before it.
func (s *session) excuse() report {
	s.t.Helper()
	return s.until("the reason", func(event any) bool {
		r, ok := event.(report)
		if !ok {
			s.t.Fatal("a result without a reason", event)
		}
		return r.Why != ""
	}).(report)
}

func working(at int) func(any) bool {
	return func(event any) bool { r, ok := event.(report); return ok && r.Now == at && r.Real > 0 }
}

func origin(t *testing.T) *httptest.Server {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(204) }))
	t.Cleanup(server.Close)
	swap(t, &testURL, server.URL+"/generate_204")
	return server
}

// lines puts a road with a switch in front of several real servers.
func lines(t *testing.T, count int) (list []map[string]any, roads []*line) {
	all := nodes(t)[:count]
	for _, node := range all {
		raw, _ := json.Marshal(node)
		copied := parsed(t, string(raw))
		road := newLine(t, fmt.Sprint("127.0.0.1:", node["port"]))
		copied["port"] = float64(road.port())
		list, roads = append(list, copied), append(roads, road)
	}
	return
}

func TestSessionProvesTheWholeWay(t *testing.T) {
	origin(t)
	list, _ := lines(t, 2)
	s := start(t, openRequest{Nodes: list, Pick: -1, Prefer: 2, Everything: true})
	// The answer of a request comes before the app may say that it is connected.
	first := s.next().(report)
	if first.Now != 1 || first.Real < 1 || first.Why != "" {
		t.Fatal("no proof before the result, or another key than the last one", first)
	}
	if event := s.next(); event != byte('+') {
		t.Fatal(event)
	}
	if whole := s.next().(report); whole.Cut || whole.Now != 1 {
		t.Fatal("whole connections were judged as cut", whole)
	}
	// Without traffic and questions nothing is sent.
	select {
	case event := <-s.events:
		t.Fatal("an idle session made a request", event)
	case <-time.After(500 * time.Millisecond):
	}
}

// tracer answers like the service that tells an address. Every caller gets the next address, or all the same one.
func tracer(t *testing.T, same bool, more string) *atomic.Int32 {
	asked := &atomic.Int32{}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		number := asked.Add(1)
		if same {
			number = 1
		}
		fmt.Fprintf(w, "fl=1\nip=198.51.100.%d\nts=1\n%s\n", number, more)
	}))
	t.Cleanup(server.Close)
	swap(t, &traceURL, server.URL+"/cdn-cgi/trace")
	return asked
}

func TestSessionTellsWhatSitesSee(t *testing.T) {
	for _, same := range []bool{true, false} {
		origin(t)
		asked := tracer(t, same, "loc=NL\nwarp=off")
		list, roads := lines(t, 2)
		s := start(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true})
		if first := s.next().(report); first.Exit != nil || first.Real < 1 {
			t.Fatal("the connection waited for the address", first)
		}
		known := func(at int) func(any) bool {
			return func(event any) bool {
				r, ok := event.(report)
				return ok && r.Now == at && r.Exit != nil && r.Exit.Own != nil
			}
		}
		r := s.until("the exit", known(0)).(report)
		if *r.Exit.Own != same || r.Exit.Country != "NL" || !strings.HasPrefix(r.Exit.Address, "198.51.100.") || r.Real < 1 {
			t.Fatal("wrong exit", *r.Exit, *r.Exit.Own, r)
		}
		nudge <- struct{}{} // the person opens the app
		if again := s.until("the check", working(0)).(report); again.Exit == nil || again.Exit.Address != r.Exit.Address || asked.Load() != 2 {
			t.Fatal("asked again for the same node", again, asked.Load())
		}
		// Another node has another exit, and nobody sees the old one beside it.
		roads[0].mode.Store(closed)
		nudge <- struct{}{}
		moved := s.until("another node", working(1)).(report)
		if moved.Exit != nil && moved.Exit.Address == r.Exit.Address && !same {
			t.Fatal("the exit of the node before", *moved.Exit)
		}
		if r := s.until("its exit", known(1)).(report); *r.Exit.Own != same || asked.Load() != 4 {
			t.Fatal("wrong exit of the second node", *r.Exit, asked.Load())
		}
		s.stop()
	}
}

// The page "check the connection" goes the way of every app: through the server, and past it only to compare.
func TestSessionExaminesItself(t *testing.T) {
	files := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == http.MethodPost {
			io.Copy(io.Discard, r.Body)
			return
		}
		size, _ := strconv.Atoi(r.URL.Query().Get("bytes"))
		w.Write(make([]byte, size))
	}))
	defer files.Close()
	swap(t, &speedSources, []speedSource{{Name: "files", Down: files.URL + "/?bytes=%d", Up: files.URL}})
	swap(t, &traceURL6, "")
	swap(t, &resolverNames, nil)
	for _, same := range []bool{true, false} {
		origin(t)
		tracer(t, same, "loc=NL\nwarp=off")
		list, roads := lines(t, 1)
		s := start(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true})
		s.until("a connection", working(0))
		last := func(kind string) func(any) bool {
			return func(event any) bool {
				answer, ok := event.(map[string]any)
				return ok && answer["kind"] == kind && (kind != "speed" || answer["step"] == "done")
			}
		}
		examinations <- examination{1, "leaks"}
		if answer := s.until("the leaks", last("leaks")).(map[string]any); answer["address"] != sure(same, "visible", "hidden") || answer["names"] != "unknown" {
			t.Fatal(same, answer)
		}
		before := roads[0].count.Load()
		examinations <- examination{2, "speed"}
		answer := s.until("the speed", last("speed")).(map[string]any)
		if speed, _ := answer["down"].(float64); speed < 1000 || answer["source"] != "files" || answer["id"] != 2.0 {
			t.Fatal(answer)
		}
		if roads[0].count.Load() == before {
			t.Fatal("the speed of another way")
		}
		s.stop()
	}
}

func TestExitFromEarlierUseOfSameServerIsIgnored(t *testing.T) {
	p := pilot{chosen: 1, asked: 1, round: 3}
	p.hear(located{at: 1, round: 1, exit: &exit{Address: "203.0.113.1"}})
	if p.exit != nil {
		t.Fatal("an old exit appeared after two switches")
	}
	p.hear(located{at: 1, round: 3, exit: &exit{Address: "203.0.113.2"}})
	if p.exit == nil || p.exit.Address != "203.0.113.2" {
		t.Fatal("the current exit was ignored")
	}
}

// Without a server nothing asks the network again while sites open. A network that begins to let only approved
// sites through is noticed by apps that ask and hear nothing.
func TestSessionWithoutServerNoticesSilence(t *testing.T) {
	road := newLine(t, strings.TrimPrefix(origin(t).URL, "http://"))
	const domain = "open.example" // an address of this machine would not take the way of foreign sites
	swap(t, &pinnedNames, &ordered{Resolver: fixed{domain: "127.0.0.1"}, gate: new(gate)})
	swap(t, &siteURLs, []string{fmt.Sprint("http://", domain, ":", road.port(), "/")})
	swap(t, &answerTime, 200*time.Millisecond)
	s := start(t, openRequest{})
	opened := func(event any) bool { r, ok := event.(report); return ok && r.Real > 0 }
	s.until("an open site", opened)
	seen := road.count.Load()
	app := func() {
		conn, err := throughCore("")(t.Context(), domain, road.port())
		if err != nil {
			t.Error(err)
			return
		}
		defer conn.Close()
		for range 40 { // an app that repeats its question
			conn.Write([]byte("GET / HTTP/1.1\r\nHost: x\r\n"))
			time.Sleep(100 * time.Millisecond)
		}
	}
	road.mode.Store(mute)
	go app()
	if r := s.until("the reason", func(event any) bool { r, ok := event.(report); return ok && r.Real == 0 && r.Why != "" }).(report); r.Now != -1 {
		t.Fatal(r)
	}
	if road.count.Load() < seen+2 {
		t.Fatal("nobody asked the site again")
	}
}

func TestSeenTrustsNobodyElse(t *testing.T) {
	direct := via(outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}))
	for _, row := range []struct{ more, country string }{
		{"loc=DE\nwarp=off", "DE"}, {"loc=de", ""}, {"", ""}, {"loc=DEU", ""}, {"loc=DE\nwarp=on", "nothing"}, {"loc=DE\nwarp=plus", "nothing"},
		{"ip=page", "nothing"}, {"ip=", "nothing"},
	} {
		tracer(t, true, row.more)
		found := seen(direct)
		if found == nil != (row.country == "nothing") || found != nil && (found.Country != row.country || found.Address != "198.51.100.1" || found.Own != nil) {
			t.Error(row, found)
		}
	}
	refusal := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { http.Error(w, "ip=198.51.100.1", 403) }))
	defer refusal.Close()
	stranger := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { fmt.Fprint(w, "ip=198.51.100.1\nloc=DE\n") }))
	stranger.Config.ErrorLog = log.New(io.Discard, "", 0)
	defer stranger.Close()
	for _, address := range []string{refusal.URL, stranger.URL, "http://127.0.0.1:1/", "%"} {
		swap(t, &traceURL, address)
		if found := seen(direct); found != nil {
			t.Error("believed", address, found)
		}
	}
	// The same holds for the page that proves a connection.
	if trip(direct, stranger.URL, nodeTimeout, false) != 0 {
		t.Error("a page with a certificate of nobody proves a connection")
	}
}

func TestSessionLeavesClosedServer(t *testing.T) {
	origin(t)
	list, roads := lines(t, 3)
	s := start(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true})
	s.until("the first node", working(0))
	s.until("the result", func(event any) bool { return event == byte('+') })
	s.next()
	roads[0].mode.Store(closed)
	nudge <- struct{}{} // the person opens the app
	r := s.until("another node", func(event any) bool { r, ok := event.(report); return ok && r.Now > 0 && r.Real > 0 }).(report)
	if slices.ContainsFunc(r.Rows, func(row [2]int) bool { return row[0] == 0 && row[1] > 0 }) {
		t.Fatal("the closed server is still shown as working", r)
	}
}

// Bytes leave and nothing comes back. No connection fails, so only the counters show it.
func TestSessionNoticesSilence(t *testing.T) {
	server := origin(t)
	swap(t, &nodeTimeout, 2*time.Second)
	list, roads := lines(t, 2)
	s := start(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true})
	s.until("the first node", working(0))
	s.until("the result", func(event any) bool { return event == byte('+') })
	s.next()
	address, _ := url.Parse(server.URL)
	conn, err := throughCore(autoGroup)(t.Context(), address.Hostname(), roadPort(address))
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	io.WriteString(conn, "GET / HTTP/1.1\r\nHost: a\r\n\r\n")
	conn.SetReadDeadline(time.Now().Add(10 * time.Second))
	if _, err = conn.Read(make([]byte, 100)); err != nil {
		t.Fatal("the app has no way out", err)
	}
	roads[0].mode.Store(mute)
	ended := make(chan struct{})
	go func() {
		io.Copy(io.Discard, conn)
		close(ended)
	}()
	for range 20 {
		if _, err = io.WriteString(conn, "GET / HTTP/1.1\r\nHost: a\r\n\r\n"); err != nil {
			break
		}
		time.Sleep(50 * time.Millisecond)
	}
	// The screen stops saying "connected" before the next node is found.
	s.until("the loss", func(event any) bool { r, ok := event.(report); return ok && r.Now == -1 && r.Real == 0 })
	s.until("the other node", working(1))
	select {
	case <-ended: // the app learns at once and connects again
	case <-time.After(5 * time.Second):
		t.Fatal("a connection through the dead node was left open")
	}
}

// Every request wakes the radio of the phone. Pages that arrive prove the same for free, and a phone at rest asks nothing.
func TestSessionInUseMakesNoRequests(t *testing.T) {
	var tests, pages atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/page" {
			pages.Add(1)
			w.Write(make([]byte, 3000))
			return
		}
		tests.Add(1)
		w.WriteHeader(204)
	}))
	t.Cleanup(server.Close)
	swap(t, &testURL, server.URL+"/generate_204")
	swap(t, &checkup, 300*time.Millisecond)
	list, _ := lines(t, 1)
	s := start(t, openRequest{Nodes: list, Pick: -1, Everything: true})
	s.until("the result", func(event any) bool { return event == byte('+') })
	s.until("the sample", working(0))
	before := tests.Load()
	for until := time.Now().Add(2 * time.Second); time.Now().Before(until); time.Sleep(50 * time.Millisecond) {
		if trip(throughCore(""), server.URL+"/page", nodeTimeout, false) == 0 {
			t.Fatal("the session does not work")
		}
	}
	time.Sleep(time.Second)
	if tests.Load() != before || pages.Load() < 5 {
		t.Fatal("requests beside the traffic: ", tests.Load()-before, pages.Load())
	}
}

// With one key there is no other node to move to, and a refused connection leaves no bytes
// to count. The word "connected" must not stay until the next regular request.
func TestSessionNoticesRefusal(t *testing.T) {
	server := origin(t)
	swap(t, &nodeTimeout, time.Second)
	list, roads := lines(t, 1)
	s := start(t, openRequest{Nodes: list, Pick: 0})
	s.until("the first node", working(0))
	s.until("the result", func(event any) bool { return event == byte('+') })
	s.next()
	roads[0].mode.Store(closed)
	address, _ := url.Parse(server.URL)
	for range 3 { // an app that tries again
		if conn, err := throughCore(autoGroup)(t.Context(), address.Hostname(), roadPort(address)); err == nil {
			conn.SetReadDeadline(time.Now().Add(time.Second))
			conn.Read(make([]byte, 1))
			conn.Close()
		}
	}
	s.until("the loss", func(event any) bool { r, ok := event.(report); return ok && r.Now == -1 && r.Real == 0 })
	roads[0].mode.Store(passing)
	s.until("a new selection", func(event any) bool { return event == byte('!') })
}

func roadPort(address *url.URL) (port int) {
	fmt.Sscan(address.Port(), &port)
	return
}

func TestSessionAvoidsCutConnections(t *testing.T) {
	origin(t)
	swap(t, &nodeTimeout, 2*time.Second)
	list, roads := lines(t, 2)
	roads[0].mode.Store(halfWay)
	s := start(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true})
	s.until("the first node", working(0))
	if r := s.until("the node with whole connections", working(1)).(report); r.Cut {
		t.Fatal(r)
	}
	// When every node is cut, the app says so instead of a plain success.
	s.stop()
	roads[1].mode.Store(halfWay)
	s = start(t, openRequest{Nodes: list, Pick: 1, Everything: true})
	s.until("the first answer", working(1))
	if r := s.until("the warning", func(event any) bool { r, ok := event.(report); return ok && r.Cut }).(report); r.Now != 1 || r.Real < 1 {
		t.Fatal(r)
	}
}

func TestSessionWithoutWorkingNodes(t *testing.T) {
	origin(t)
	swap(t, &nodeTimeout, time.Second)
	list, roads := lines(t, 2)
	for _, road := range roads {
		road.mode.Store(closed)
	}
	s := start(t, openRequest{Nodes: list, Pick: -1, Everything: true})
	if r := s.excuse(); r.Now != -1 || r.Real != 0 || r.Why != "offline" {
		t.Fatal(r)
	}
	if event := s.next(); event != byte('!') {
		t.Fatal("traffic that must use a node was let out", event)
	}
	// Otherwise ordinary sites keep working, the state is honest, and a node that returns starts a new selection.
	s.stop()
	s = start(t, openRequest{Nodes: list, Pick: -1})
	if r := s.excuse(); r.Now != -1 || r.Real != 0 {
		t.Fatal(r)
	}
	if event := s.next(); event != byte('+') {
		t.Fatal(event)
	}
	roads[1].mode.Store(passing)
	s.until("a new selection", func(event any) bool { return event == byte('!') })
}

// Every server closes while the session works.
func TestSessionLosesEverything(t *testing.T) {
	origin(t)
	swap(t, &nodeTimeout, time.Second)
	list, roads := lines(t, 2)
	for _, everything := range []bool{true, false} {
		for _, road := range roads {
			road.mode.Store(passing)
		}
		s := start(t, openRequest{Nodes: list, Pick: -1, Everything: everything})
		s.until("the result", func(event any) bool { return event == byte('+') })
		s.next()
		for _, road := range roads {
			road.mode.Store(closed)
		}
		nudge <- struct{}{}
		lost := s.until("the reason", func(event any) bool { r, ok := event.(report); return ok && r.Why != "" }).(report)
		if lost.Now != -1 || lost.Real != 0 {
			t.Fatal(lost)
		}
		if everything {
			if event := s.next(); event != byte('!') {
				t.Fatal("the session went on without a node", event)
			}
		} else {
			select {
			case event := <-s.events:
				t.Fatal("ordinary sites were closed", event)
			case <-time.After(150 * time.Millisecond):
			}
			roads[0].mode.Store(passing)
			s.until("a new selection", func(event any) bool { return event == byte('!') })
		}
		s.stop()
	}
}

func TestSessionWithoutServer(t *testing.T) {
	secure, settings := secureServer(t)
	swap(t, &testRoots, settings.RootCAs)
	swap(t, &answerTime, time.Second)
	network := newCensor(t, secure, false, inOneRecord)
	strict := newCensor(t, secure, false, func([][]byte) bool { return true })
	swap(t, &siteURLs, []string{fmt.Sprintf("https://%s:%d/", domain, network.port()), fmt.Sprintf("https://%s:%d/", domain, strict.port())})
	names := &ordered{Resolver: fixed{domain: "127.0.0.1"}, gate: new(gate)}
	var early time.Time
	fly := func() report {
		s := start(t, openRequest{})
		if event := s.next(); event != byte('+') {
			t.Fatal("the start waited", event)
		}
		if r := s.next().(report); r.Real != 0 || len(r.Sites) != 0 {
			t.Fatal("a claim before the first request", r)
		}
		defer s.stop()
		r := s.next().(report)
		if r.Real > 0 && len(r.Sites) == 1 { // told before the strict site has used up its time
			early = time.Now()
			r = s.next().(report)
		}
		return r
	}
	swap(t, &pinnedNames, names)
	if r := fly(); r.Sites[0][1] < 1 || r.Sites[1][1] != 0 || r.Real != r.Sites[0][1] || r.Why != "" {
		t.Fatal(r)
	}
	if early.IsZero() || time.Since(early) < answerTime {
		t.Fatal("an open site waited for a silent one", early)
	}
	// The mode is on, but it does not help here.
	network.blocked = func([][]byte) bool { return true }
	if r := fly(); r.Real != 0 || r.Why != "offline" {
		t.Fatal(r)
	}
}

// A silent network needs the third form. One request waits for all of them.
func TestSiteTestIsPatient(t *testing.T) {
	swap(t, &answerTime, 300*time.Millisecond)
	secure, settings := secureServer(t)
	swap(t, &testRoots, settings.RootCAs)
	attempts := new(atomic.Int32)
	network := newCensor(t, secure, true, func([][]byte) bool { return attempts.Add(1) < 4 })
	swap(t, &pinnedNames, &ordered{Resolver: fixed{domain: "127.0.0.1"}, gate: new(gate)})
	r := openRequest{}
	r.install()
	delay, form := r.openSite(fmt.Sprintf("https://%s:%d/", domain, network.port()))
	if delay < 1 || form != 3 {
		t.Fatal(delay, form, attempts.Load())
	}
	// Ordinary bytes come first, so a network without a block needs no bypass.
	network.blocked = func([][]byte) bool { return false }
	if delay, form = r.openSite(fmt.Sprintf("https://%s:%d/", domain, network.port())); delay < 1 || form != 0 {
		t.Fatal(delay, form)
	}
}

func TestReason(t *testing.T) {
	yes, no := true, false
	for want, report := range map[string]allowedReport{
		"allowed_only": {Active: &yes, Names: []string{"ya.ru"}},
		"keys":         {Active: &no},
		"offline":      {Blocked: controlSites},
		"unclear":      {Blocked: controlSites, Names: []string{"ya.ru"}},
	} {
		if got := reason(report, "keys"); got != want {
			t.Error(want, got)
		}
	}
	if got := reason(allowedReport{Blocked: controlSites[1:]}, "keys"); got != "unclear" {
		t.Error(got)
	}
}

func TestDenied(t *testing.T) {
	_, err := net.DialTimeout("tcp4", fmt.Sprint("127.0.0.1:", freePort(t)), time.Second)
	if !denied(err) || denied(nil) || denied(fmt.Errorf("x509: certificate signed by unknown authority")) ||
		!strings.Contains(err.Error(), "refused") {
		t.Fatal(err)
	}
}

func TestSessionAvoidsEarlyStall(t *testing.T) {
	origin(t)
	swap(t, &nodeTimeout, 1500*time.Millisecond)
	list, roads := lines(t, 2)
	roads[0].mode.Store(halfWay)
	roads[0].most.Store(4 << 10)
	s := start(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true})
	s.until("the first node", working(0))
	if r := s.until("the node with whole connections", working(1)).(report); r.Cut {
		t.Fatal(r)
	}
}

func TestSessionNoticesSingleWriteSilence(t *testing.T) {
	server := origin(t)
	swap(t, &nodeTimeout, 2*time.Second)
	list, roads := lines(t, 2)
	s := start(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true})
	s.until("the first node", working(0))
	s.until("the result", func(event any) bool { return event == byte('+') })
	s.next()
	address, _ := url.Parse(server.URL)
	conn, err := throughCore(autoGroup)(t.Context(), address.Hostname(), roadPort(address))
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	io.WriteString(conn, "GET / HTTP/1.1\r\nHost: a\r\n\r\n")
	conn.SetReadDeadline(time.Now().Add(10 * time.Second))
	if _, err = conn.Read(make([]byte, 100)); err != nil {
		t.Fatal("the app has no way out", err)
	}
	time.Sleep(250 * time.Millisecond) // let pilot observe the first reply before muting
	roads[0].mode.Store(mute)
	if _, err = io.WriteString(conn, "GET / HTTP/1.1\r\nHost: a\r\n\r\n"); err != nil {
		t.Fatal(err)
	}
	deadline := time.After(5 * time.Second)
	sawLoss := false
	for !sawLoss {
		select {
		case event := <-s.events:
			if r, ok := event.(report); ok && r.Now == -1 && r.Real == 0 {
				sawLoss = true
			}
		case <-deadline:
			t.Fatal("single write silence was not detected within 5s")
		}
	}
	s.until("the other node", working(1))
}

type slowFirstReadConn struct {
	net.Conn
	delay time.Duration
	once  sync.Once
}

func (c *slowFirstReadConn) Read(p []byte) (int, error) {
	c.once.Do(func() { time.Sleep(c.delay) })
	return c.Conn.Read(p)
}

func TestTripSucceedsWhenHandshakeUsesMostOfWait(t *testing.T) {
	addr, settings := secureServer(t)
	swap(t, &testRoots, settings.RootCAs)
	_, port, _ := net.SplitHostPort(addr)
	dial := func(ctx context.Context, host string, _ int) (net.Conn, error) {
		time.Sleep(250 * time.Millisecond)
		var d net.Dialer
		conn, err := d.DialContext(ctx, "tcp4", addr)
		if err != nil {
			return nil, err
		}
		return &slowFirstReadConn{Conn: conn, delay: 150 * time.Millisecond}, nil
	}
	if got := trip(dial, "https://"+net.JoinHostPort(domain, port)+"/generate_204", 350*time.Millisecond, false); got <= 0 {
		t.Fatalf("trip returned %d when handshake used most of wait", got)
	}
}
