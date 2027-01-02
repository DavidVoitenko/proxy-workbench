// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"encoding/binary"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"testing"
	"time"

	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/tunnel"
	"github.com/miekg/dns"
)

// anApp opens a connection as an app of the phone does, by the TUN and not like the core itself. It tells whether anything came.
func anApp(t *testing.T, host string) bool {
	near, away := net.Pipe()
	defer near.Close()
	go tunnel.Tunnel.HandleTCPConn(away, &C.Metadata{NetWork: C.TCP, Type: C.TUN, Host: host, DstPort: 8000,
		SrcIP: netip.MustParseAddr("198.18.0.1"), SrcPort: 1})
	near.SetDeadline(time.Now().Add(200 * time.Millisecond))
	_, err := io.WriteString(near, "hello")
	return err == nil
}

// namesMe imitates the pages that name an address. Without an address they are closed.
func namesMe(t *testing.T, address string, wait time.Duration) string {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-time.After(wait):
		case <-r.Context().Done():
			return
		}
		if address == "" {
			panic(http.ErrAbortHandler)
		}
		fmt.Fprintf(w, "ip=%s\nwarp=off\n", address)
	}))
	t.Cleanup(func() { server.CloseClientConnections(); server.Close() })
	_, port, _ := net.SplitHostPort(server.Listener.Addr().String())
	return port
}

// late is the time until an answer.
const late = 700 * time.Millisecond

// reflector is a server of STUN that names this address.
func reflector(t *testing.T, address string) string {
	conn, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { conn.Close() })
	go func() {
		for b := make([]byte, 1500); ; {
			n, from, err := conn.ReadFrom(b)
			if err != nil {
				return
			}
			if n < 20 || address == "" {
				continue
			}
			ip := netip.MustParseAddr(address).As4()
			answer := append([]byte{1, 1, 0, 20}, b[4:20]...)
			answer = append(answer, 0x80, 0x22, 0, 3, 'a', 'b', 'c', 0) // an attribute before it, with its padding
			answer = append(answer, 0, 0x20, 0, 8, 0, 1, 0, 0)
			answer = binary.BigEndian.AppendUint32(answer, binary.BigEndian.Uint32(ip[:])^stunMagic)
			time.Sleep(late / 2)
			conn.WriteTo(answer, from)
		}
	}()
	return conn.LocalAddr().String()
}

const exitOfThem = "203.0.113.9" // what sites see behind the servers of strangersServers

func hiding(t *testing.T, first, twin string, stuns ...string) {
	swap(t, &traceURL, "http://trace.example:"+first+"/cdn-cgi/trace")
	swap(t, &traceTwin, "http://twin.example:"+twin+"/cdn-cgi/trace")
	swap(t, &stunServers, stuns)
	swap(t, &hedge, 50*time.Millisecond)
	swap(t, &pinnedNames, &ordered{Resolver: fixed{"trace.example": "127.0.0.1", "twin.example": "127.0.0.1"}, gate: new(gate)})
}

// With "always hide my address" not one byte of an app passes before sites are known to see another address.
func TestNothingPassesBeforeTheComparison(t *testing.T) {
	quick := func(address string) string { return namesMe(t, address, late) } // late enough to see whether anybody passes before
	for _, row := range []struct {
		name        string
		first, twin string
		stuns       []string
		strangers   []int
		sure        []int
		why         string // empty: the way opens
	}{
		{"another address", quick("192.0.2.1"), quick(""), nil, nil, nil, ""},
		{"the address of the phone", quick(exitOfThem), quick(""), nil, nil, nil, seenOpen},
		{"slow, and another one", namesMe(t, "192.0.2.1", 2*late), quick(""), nil, nil, nil, ""},
		{"only the second page", quick(""), quick("192.0.2.1"), nil, nil, nil, ""},
		{"only two servers of STUN", quick(""), quick(""), []string{reflector(t, "192.0.2.1"), reflector(t, "192.0.2.1")}, nil, nil, ""},
		{"two servers of STUN, and it is the phone", quick(""), quick(""), []string{reflector(t, exitOfThem), reflector(t, exitOfThem)}, nil, nil, seenOpen},
		{"one server of STUN is a hint", quick(""), quick(""), []string{reflector(t, "192.0.2.1"), reflector(t, "")}, nil, nil, seenDoubt},
		{"nobody tells", quick(""), quick(""), nil, nil, nil, seenDoubt},
		{"nobody tells, about a stranger", quick(""), quick(""), nil, []int{0}, nil, seenDoubt},
		{"nobody tells, and the person has said yes", quick(""), quick(""), nil, nil, []int{0}, ""},
		{"the phone is seen, and a yes does not count", quick(exitOfThem), quick(""), nil, nil, []int{0}, seenOpen},
	} {
		t.Run(row.name, func(t *testing.T) {
			swap(t, &stunTime, late*2/3)
			list, robbers := strangersServers(t, 1)
			hiding(t, row.first, row.twin, row.stuns...)
			s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Hide: true, Strangers: row.strangers, Sure: row.sure})
			r := s.until("the question", func(event any) bool { r, ok := event.(report); return ok && r.Proving }).(report)
			if r.Now != 0 || r.Real < 1 {
				t.Fatal("no page has come through it", r)
			}
			anApp(t, "early.example")
			if robbers[0].visited("early.example:8000") {
				t.Fatal("an app has passed before the comparison")
			}
			if row.why == "" {
				s.until("open", func(event any) bool { return event == byte('+') })
				if anApp(t, "later.example"); !settledVisit(robbers[0], "later.example:8000") {
					t.Fatal("the way stays closed after the proof")
				}
			} else {
				last := s.until("the refusal", func(event any) bool { r, ok := event.(report); return ok && r.Why != "" }).(report)
				if last.Why != row.why || (last.Doubt != nil) != (row.why == seenDoubt) {
					t.Fatal(last.Why, last.Doubt)
				}
				if event := s.next(); event != byte('!') {
					t.Fatal(event)
				}
				anApp(t, "later.example")
				time.Sleep(50 * time.Millisecond)
				if robbers[0].visited("later.example:8000") {
					t.Fatal("a refused server still carries apps")
				}
			}
			if row.why != "" && robbers[0].visited("early.example:8000") {
				t.Fatal("an app has passed although the server was refused")
			}
			s.stop()
		})
	}
}

// With the times that people have on their phones, and no app that says anything: the good verdict itself ends the waiting.
// The laboratory has found it, packaging/closed_networks: 15 seconds instead of one.
func TestTheWayOpensWithTheVerdict(t *testing.T) {
	list, robbers := strangersServers(t, 1)
	hiding(t, namesMe(t, "192.0.2.1", late), namesMe(t, "", 0))
	s := startCalm(t, openRequest{Nodes: list, Pick: 0, Everything: true, Hide: true})
	s.until("the question", func(event any) bool { r, ok := event.(report); return ok && r.Proving })
	asked := time.Now()
	s.until("open", func(event any) bool { return event == byte('+') })
	if took := time.Since(asked); took > late+3*time.Second {
		t.Fatal("the proof was there, and the way stayed closed for", took)
	}
	if anApp(t, "later.example"); !settledVisit(robbers[0], "later.example:8000") {
		t.Fatal("the way stays closed after the proof")
	}
	s.stop()
}

func settledVisit(r *robber, target string) bool {
	for range 40 {
		if r.visited(target) {
			return true
		}
		time.Sleep(25 * time.Millisecond)
	}
	return false
}

// The next server gets its turn after a refusal, and it begins closed too. The refused one carries nothing meanwhile.
func TestAnotherServerAfterARefusal(t *testing.T) {
	list, robbers := strangersServers(t, 2)
	robbers[1].address = "198.51.100.44"
	hiding(t, namesMe(t, exitOfThem, late), namesMe(t, "", 0))
	s := start(t, openRequest{Nodes: list, Pick: -1, Prefer: 1, Everything: true, Hide: true})
	s.until("the first one", func(event any) bool { r, ok := event.(report); return ok && r.Proving && r.Now == 0 })
	issued(t, robbers[1])
	s.until("the second one", func(event any) bool { r, ok := event.(report); return ok && r.Now == 1 && !r.Proving })
	s.until("open", func(event any) bool { return event == byte('+') })
	if anApp(t, "later.example"); !settledVisit(robbers[1], "later.example:8000") || robbers[0].visited("later.example:8000") {
		t.Fatal("wrong way", robbers[0].targets, robbers[1].targets)
	}
}

// Without the setting nothing waits, and without a server a core with it does not even begin.
func TestWithoutHidingNothingWaits(t *testing.T) {
	list, robbers := strangersServers(t, 1)
	// Hold both answers until the app has passed, then finish the comparison before
	// cleanup restores the real resolvers and the next session reuses n0.
	release, answer := context.WithCancel(t.Context())
	defer answer()
	page := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-release.Done():
			fmt.Fprint(w, "ip=192.0.2.1\nwarp=off\n")
		case <-r.Context().Done():
		}
	}))
	t.Cleanup(page.Close)
	_, port, _ := net.SplitHostPort(page.Listener.Addr().String())
	hiding(t, port, port)
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true})
	s.until("open", func(event any) bool { return event == byte('+') })
	if anApp(t, "now.example"); !settledVisit(robbers[0], "now.example:8000") {
		t.Fatal("an app had to wait")
	}
	answer()
	s.until("the comparison", func(event any) bool {
		r, ok := event.(report)
		return ok && r.Exit != nil && r.Exit.Settled
	})
	s.stop()
	near, away := net.Pipe()
	go openRequest{Everything: true, Hide: true}.serve(away, checkOnly+100)
	near.SetReadDeadline(time.Now().Add(5 * time.Second))
	if all, _ := io.ReadAll(io.LimitReader(near, 1)); string(all) != "S" {
		t.Fatal("no reason", all)
	}
	var size [2]byte
	io.ReadFull(near, size[:])
	io.CopyN(io.Discard, near, int64(binary.BigEndian.Uint16(size[:])))
	if last, _ := io.ReadAll(io.LimitReader(near, 1)); string(last) != "!" {
		t.Fatalf("a session without a server has begun %q", last)
	}
	near.Close()
}

func TestMappedAddress(t *testing.T) {
	good := binary.BigEndian.AppendUint32([]byte{0, 0x20, 0, 8, 0, 1, 0, 0}, 0xc0000201^stunMagic)
	for _, row := range []struct {
		name string
		rows []byte
		want string
	}{
		{"an address", good, "192.0.2.1"}, {"after another attribute", append([]byte{0x80, 0x22, 0, 1, 'x', 0, 0, 0}, good...), "192.0.2.1"},
		{"IPv6", append([]byte{0, 0x20, 0, 20, 0, 2, 0, 0}, make([]byte, 16)...), ""}, {"cut off", good[:9], ""}, {"nothing", nil, ""},
		{"a length beyond the end", []byte{0, 0x20, 0xff, 0xff, 0, 1}, ""}, {"no end of attributes", []byte{0x80, 0x22, 0, 0, 0x80}, ""},
	} {
		if got := mapped(row.rows); got != row.want {
			t.Error(row.name, got)
		}
	}
}

// The core passes most kinds of questions about names on to a resolver by itself. While the way is closed the questions of apps stay
// in the phone.
func TestNamesOfAppsWaitToo(t *testing.T) {
	list, robbers := strangersServers(t, 1)
	hiding(t, namesMe(t, exitOfThem, 2*late), namesMe(t, "", 2*late))
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Hide: true})
	s.until("the question", func(event any) bool { r, ok := event.(report); return ok && r.Proving })
	for _, kind := range []uint16{dns.TypeA, dns.TypeAAAA, dns.TypeHTTPS, dns.TypeTXT, dns.TypeSRV, dns.TypeMX, dns.TypePTR} {
		ctx, stop := context.WithTimeout(t.Context(), 100*time.Millisecond)
		resolver.ServeMsg(ctx, new(dns.Msg).SetQuestion("bank.example.", kind))
		stop()
		if veiled.Load().lifted(0) {
			t.Fatal("the way is open already, so this proves nothing")
		}
		for _, server := range []string{"1.1.1.1:443", "8.8.8.8:443", "9.9.9.9:443"} {
			if robbers[0].visited(server) {
				t.Fatal("a question of an app has gone through the server", dns.TypeToString[kind], server)
			}
		}
	}
	s.stop()
}

// Said yes to while nobody could compare. When a later look sees the phone behind the server, the way closes.
func TestYesEndsWhenThePhoneIsSeen(t *testing.T) {
	list, robbers := strangersServers(t, 1)
	hiding(t, namesMe(t, "", 0), namesMe(t, "", 0))
	good := namesMe(t, exitOfThem, 0)
	traceURL = "http://closed.example:1/cdn-cgi/trace" // neither the phone nor the server gets an answer
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Hide: true, Sure: []int{0}})
	s.until("open", func(event any) bool { return event == byte('+') })
	if anApp(t, "before.example"); !settledVisit(robbers[0], "before.example:8000") {
		t.Fatal("the yes does not count")
	}
	traceURL = "http://trace.example:" + good + "/cdn-cgi/trace"
	nudge <- struct{}{}
	last := s.until("the refusal", func(event any) bool { r, ok := event.(report); return ok && r.Why != "" }).(report)
	anApp(t, "after.example")
	time.Sleep(100 * time.Millisecond)
	if last.Why != seenOpen || veiled.Load().lifted(0) || robbers[0].visited("after.example:8000") {
		t.Fatal("sites see the phone, and the way is open", last.Why, veiled.Load().lifted(0))
	}
}

// A check opens the sites that the person has named. For somebody who always hides none of them may see the phone behind a server.
func TestCheckShowsNoSiteThePhone(t *testing.T) {
	for _, row := range []struct {
		name  string
		phone string // empty: nobody tells
		sure  []int
		opens bool
	}{{"another address", "192.0.2.1", nil, true}, {"the phone", exitOfThem, nil, false}, {"nobody tells", "", nil, false}, {"nobody tells, and a yes", "", []int{0}, true}} {
		list, robbers := strangersServers(t, 1)
		hiding(t, namesMe(t, row.phone, 0), namesMe(t, "", 0))
		issued(t, robbers[0])
		near, away := net.Pipe()
		go io.Copy(io.Discard, near)
		openRequest{Nodes: list, Pick: -1, Hide: true, Sure: row.sure, Services: []need{{ID: "bank.example", Site: "bank.example"}}}.serve(away, checkOnly)
		near.Close()
		if robbers[0].visited("bank.example:443") != row.opens {
			t.Fatal(row.name, robbers[0].targets)
		}
	}
}

func TestHidingIsWhole(t *testing.T) {
	r := openRequest{Nodes: []map[string]any{{}}, Hide: true, Direct: []string{"bank.example"}}.strict()
	if rules := r.rules(); rules[len(rules)-1] != "MATCH,REJECT" || len(r.chosen()) != 0 {
		t.Fatal("a rule leads past the server", rules[len(rules)-1], r.chosen())
	}
	if r = (openRequest{Direct: []string{"bank.example"}}).strict(); r.Everything || len(r.Direct) != 1 {
		t.Fatal("a choice without that promise has changed")
	}
}

func TestHomeZonesWaitWhileVeiled(t *testing.T) {
	list, _ := strangersServers(t, 1)
	hiding(t, namesMe(t, exitOfThem, 2*late), namesMe(t, "", 2*late))
	s := start(t, openRequest{Nodes: list, Pick: 0, Everything: true, Hide: true})
	s.until("the question", func(event any) bool { r, ok := event.(report); return ok && r.Proving })
	for _, host := range []string{"printer.local.", "router.lan.", "nas.home.arpa."} {
		ctx, stop := context.WithTimeout(t.Context(), 100*time.Millisecond)
		_, err := resolver.ServeMsg(ctx, new(dns.Msg).SetQuestion(host, dns.TypeA))
		stop()
		if err != errVeiled {
			t.Errorf("%s was not blocked while veiled: err=%v", host, err)
		}
	}
	s.stop()
}
