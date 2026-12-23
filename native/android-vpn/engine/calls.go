// SPDX-License-Identifier: GPL-3.0-only
// Whether calls and games get through the node in use. They send datagrams, and many servers carry only connections: then
// messages arrive and a call does not begin. A question of STUN (RFC 8489) through that node shows it in a second.

package main

import (
	"context"
	"encoding/binary"
	"net"
	"strconv"
	"sync/atomic"
	"time"

	"github.com/metacubex/mihomo/common/utils"
	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
)

const (
	noCalls   = -1 // no datagram has come back
	stunMagic = 0x2112a442
	stunTries = 3
)

var (
	// Two operators, because one may be closed for this server. Empty in the tests, which stay on loopback.
	stunServers = []string{"stun.cloudflare.com:3478", "stun.l.google.com:19302"}
	stunTime    = 1500 * time.Millisecond // for one answer
)

// rung is the answer for one node.
type rung struct{ at, delay int }

// ring asks once for every node in use. The answer comes through rings, so nothing waits for it. Only where all sites go
// through the node: otherwise a call may take the ordinary way, and nobody could say what it will find.
func (p *pilot) ring() {
	if len(stunServers) == 0 || !p.request.Everything || p.chosen < 0 || p.called == p.chosen || p.members[p.chosen] == nil {
		return
	}
	p.called, p.call = p.chosen, 0
	at, node := p.chosen, p.members[p.chosen]
	go func() { p.rings <- rung{at, calls(node, stunServers)} }()
}

func (p *pilot) picked(row rung) {
	if row.at != p.called {
		return // of the node before
	}
	if p.call = row.delay; p.running {
		p.send()
	}
}

// calls gives the shortest way there and back in milliseconds, or noCalls. It never leaves by another way than this node.
func calls(node C.Proxy, servers []string) int {
	if !node.SupportUDP() {
		return noCalls
	}
	answers := make(chan int, len(servers))
	for _, server := range servers {
		go func() {
			defer func() {
				if recover() != nil { // a panic of the core costs one answer, not the session
					answers <- noCalls
				}
			}()
			answers <- echo(node, server)
		}()
	}
	best := noCalls
	var enough <-chan time.Time
	for range servers {
		select {
		case delay := <-answers:
			if delay > 0 && (best < 0 || delay < best) {
				best = delay
				enough = time.After(stunTime / 5) // one operator is proof, and the other may be silent for seconds
			}
		case <-enough:
			return best
		}
	}
	return best
}

func echo(node C.Proxy, server string) int {
	host, text, err := net.SplitHostPort(server)
	if err != nil {
		return noCalls
	}
	port, _ := strconv.ParseUint(text, 10, 16)
	ctx, cancel := context.WithTimeout(context.Background(), nodeTimeout)
	defer cancel()
	address, err := resolver.ResolveIPv4(ctx, host)
	if err != nil {
		return noCalls
	}
	m := &C.Metadata{NetWork: C.UDP, Host: host, DstIP: address, DstPort: uint16(port)}
	conn, err := node.ListenPacketContext(ctx, m)
	if err != nil {
		return noCalls
	}
	defer conn.Close()
	best, buffer := noCalls, make([]byte, 2048)
	for range stunTries {
		question, began := append(binary.BigEndian.AppendUint32([]byte{0, 1, 0, 0}, stunMagic), random(12)...), time.Now()
		if _, err := conn.WriteTo(question, m.UDPAddr()); err != nil {
			return best
		}
		conn.SetReadDeadline(began.Add(stunTime))
		for {
			n, _, err := conn.ReadFrom(buffer)
			if err != nil {
				break
			}
			if !stunAnswer(buffer[:n], question) {
				continue
			}
			// The first datagram also builds the way, so the shortest one tells how it will feel.
			if delay := max(1, int(time.Since(began)/time.Millisecond)); best < 0 || delay < best {
				best = delay
			}
			break
		}
	}
	return best
}

// stunAnswer accepts only a success with the number of this very question.
func stunAnswer(data, question []byte) bool {
	return len(data) >= 20 && data[0] == 1 && data[1] == 1 && int(binary.BigEndian.Uint16(data[2:])) == len(data)-20 &&
		string(data[4:20]) == string(question[4:20])
}

// calling is a server that also has to report how fast datagrams answer through it. Nobody asks one that does not answer.
type calling struct {
	C.Proxy
	udp  *atomic.Int32
	loss *atomic.Int32
}

func (c calling) URLTest(ctx context.Context, address string, expected utils.IntRanges[uint16]) (uint16, error) {
	delay, err := c.Proxy.URLTest(ctx, address, expected)
	if err != nil || delay == 0 {
		return delay, err
	}
	res := probeCallsLoss(c.Proxy, stunServers)
	c.udp.Store(int32(res.DelayMs))
	if res.DelayMs > 0 && res.LossPct >= 0 && c.loss != nil {
		c.loss.Store(int32(res.LossPct))
	}
	return delay, nil
}

// callTimes wraps the outbounds of a check. The lookup returns milliseconds, noCalls when nothing came back, or 0 while unknown.
func callTimes(proxies map[int]C.Proxy) func(at int) int {
	if len(stunServers) == 0 {
		return func(int) int { return 0 }
	}
	known := map[int]*atomic.Int32{}
	for at, proxy := range proxies {
		known[at] = new(atomic.Int32)
		loss := new(atomic.Int32)
		loss.Store(-1)
		proxies[at] = calling{proxy, known[at], loss}
	}
	return func(at int) int {
		if delay := known[at]; delay != nil {
			return int(delay.Load())
		}
		return 0
	}
}
