// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"errors"
	"net"
	"testing"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/common/utils"
	C "github.com/metacubex/mihomo/constant"
)

// stun is a loopback server. `answer` makes the reply to one question, or nil for silence.
func stun(t *testing.T, answer func(question []byte) []byte) string {
	socket, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { socket.Close() })
	go func() {
		buffer := make([]byte, 2048)
		for {
			n, from, err := socket.ReadFrom(buffer)
			if err != nil {
				return
			}
			if reply := answer(buffer[:n]); reply != nil {
				socket.WriteTo(reply, from)
			}
		}
	}()
	return socket.LocalAddr().String()
}

func success(question []byte) []byte {
	return append([]byte{1, 1, 0, 0}, question[4:20]...)
}

type connectionsOnly struct{ C.Proxy }

func (connectionsOnly) SupportUDP() bool { return false }

func TestCallsThroughANode(t *testing.T) {
	swap(t, &stunTime, 150*time.Millisecond)
	node := adapter.NewProxy(outbound.NewDirect())
	good := stun(t, success)
	silent := stun(t, func([]byte) []byte { return nil })
	lossy, number := "", 0
	lossy = stun(t, func(question []byte) []byte { // the first datagram gets lost, as they do
		if number++; number == 1 {
			return nil
		}
		return success(question)
	})
	slow := stun(t, func(question []byte) []byte { time.Sleep(60 * time.Millisecond); return success(question) })
	for name, row := range map[string]struct {
		servers []string
		from    int
		to      int
	}{
		"good":       {[]string{good}, 1, 100},
		"silent":     {[]string{silent}, noCalls, noCalls},
		"one closed": {[]string{silent, good}, 1, 100},
		"lossy":      {[]string{lossy}, 1, 100},
		"slow":       {[]string{slow}, 60, 140},
		"no server":  {[]string{"127.0.0.1:1"}, noCalls, noCalls},
		"no name":    {[]string{"nothing"}, noCalls, noCalls},
		"another number": {[]string{stun(t, func(question []byte) []byte {
			reply := success(question)
			reply[19]++
			return reply
		})}, noCalls, noCalls},
		"an error": {[]string{stun(t, func(question []byte) []byte {
			reply := success(question)
			reply[1] = 0x11
			return reply
		})}, noCalls, noCalls},
		"an echo": {[]string{stun(t, func(question []byte) []byte { return question })}, noCalls, noCalls},
		"cut":     {[]string{stun(t, func(question []byte) []byte { return success(question)[:19] })}, noCalls, noCalls},
	} {
		if delay := calls(node, row.servers); delay < row.from || delay > row.to {
			t.Errorf("%s: %d", name, delay)
		}
	}
	if calls(connectionsOnly{node}, []string{good}) != noCalls {
		t.Error("a server without datagrams passes")
	}
}

// The session tells it after the proof of the connection, and once for every node.
func TestSessionTellsAboutCalls(t *testing.T) {
	origin(t)
	asked := make(chan bool, 100)
	server := stun(t, func(question []byte) []byte { asked <- true; return success(question) })
	list, _ := lines(t, 1)
	list[0]["udp"] = false // the loopback node carries connections only
	for _, everything := range []bool{true, false} {
		s := start(t, openRequest{Nodes: list, Pick: -1, Everything: everything})
		swap(t, &stunServers, []string{server})
		if first := s.next().(report); first.Calls != 0 || first.Real < 1 {
			t.Fatal("told before anybody could know", first)
		}
		if everything {
			s.until("the answer", func(event any) bool { r, ok := event.(report); return ok && r.Calls == noCalls && r.Real > 0 })
			nudge <- struct{}{}
			s.until("the same answer", func(event any) bool { r, ok := event.(report); return ok && r.Calls == noCalls })
		}
		s.stop()
	}
	if len(asked) != 0 {
		t.Fatal("asked past the node")
	}
}

type udpTestProxy struct {
	C.Proxy
	delay uint16
	err   error
}

func (p udpTestProxy) URLTest(context.Context, string, utils.IntRanges[uint16]) (uint16, error) {
	return p.delay, p.err
}

func TestCallTimesWrapper(t *testing.T) {
	swap(t, &stunTime, 150*time.Millisecond)
	direct := adapter.NewProxy(outbound.NewDirect())
	swap(t, &stunServers, []string{stun(t, success)})
	proxies := map[int]C.Proxy{
		0: udpTestProxy{Proxy: direct, delay: 25},
		1: udpTestProxy{Proxy: connectionsOnly{direct}, delay: 25},
		2: udpTestProxy{Proxy: direct, err: errors.New("offline")},
	}
	udp := callTimes(proxies)
	for at := range proxies {
		_, _ = proxies[at].URLTest(context.Background(), "", nil)
	}
	if delay := udp(0); delay <= 0 {
		t.Errorf("working UDP proxy: %d", delay)
	}
	if delay := udp(1); delay != noCalls {
		t.Errorf("connections-only proxy: %d", delay)
	}
	if delay := udp(2); delay != 0 {
		t.Errorf("failing proxy should not be probed: %d", delay)
	}
	swap(t, &stunServers, []string{})
	if empty := callTimes(map[int]C.Proxy{0: direct}); empty(0) != 0 {
		t.Errorf("empty stunServers: %d", empty(0))
	}
}

func TestCheckMeasuresCalls(t *testing.T) {
	origin(t)
	swap(t, &nodeTimeout, 2*time.Second)
	swap(t, &stunTime, 150*time.Millisecond)
	swap(t, &stunServers, []string{stun(t, success)})
	list, roads := lines(t, 2)
	list[0]["udp"] = false
	roads[1].mode.Store(mute)
	reports, result := checked(t, openRequest{Nodes: list, Pick: -1, Calls: true})
	last := reports[len(reports)-1]
	foundZero, foundOne := false, false
	for _, row := range last.Udp {
		if row[0] == 0 && row[1] == noCalls {
			foundZero = true
		}
		if row[0] == 1 {
			foundOne = true
		}
	}
	if result != '+' || !foundZero || foundOne {
		t.Fatal(string(result), last.Udp, reports)
	}
	if reports, _ = checked(t, openRequest{Nodes: list[:1], Pick: -1}); len(reports[len(reports)-1].Udp) != 0 {
		t.Fatal("measured UDP without asking", reports)
	}
}
