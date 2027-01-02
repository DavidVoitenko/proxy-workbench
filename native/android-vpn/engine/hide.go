// SPDX-License-Identifier: GPL-3.0-only
// "Always hide my address". The promise is that no site sees the address of the phone, so nothing of an app may pass before
// it is known that sites see another one. The rule stands here, below everything that can start a connection: every new core
// begins closed, compares the two addresses and opens the way only then.

package main

import (
	"context"
	"encoding/binary"
	"errors"
	"net"
	"net/netip"
	"slices"
	"strconv"
	"sync"
	"sync/atomic"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
	"github.com/miekg/dns"
)

var errVeiled = errors.New("the address is not compared yet")

// Why nothing passes through any server, for report.Why.
const (
	seenOpen  = "visible"  // sites see the very address of the phone
	seenDoubt = "unproven" // nobody can tell
)

// veil keeps the way of the apps closed. Without the setting it is nil and everything passes.
type veil struct {
	mu   sync.Mutex
	good map[int]bool // nodes behind which sites see another address
}

var veiled atomic.Pointer[veil]

func (v *veil) lift(at int) {
	v.mu.Lock()
	defer v.mu.Unlock()
	v.good[at] = true
}

func (v *veil) drop(at int) {
	v.mu.Lock()
	defer v.mu.Unlock()
	delete(v.good, at)
}

func (v *veil) lifted(at int) bool {
	if v == nil {
		return true
	}
	v.mu.Lock()
	defer v.mu.Unlock()
	return v.good[at]
}

// passes tells whether a connection may go through this node. Only the requests of the core itself are of the kind INNER, and
// its questions about names, see curtained.
func (v *veil) passes(at int, m *C.Metadata) bool {
	return v == nil || m.Type == C.INNER || v.lifted(at)
}

// through is the same for the nodes that have really carried a connection. The group may have moved in between.
func (v *veil) through(chains []string, m *C.Metadata) bool {
	return !slices.ContainsFunc(chains, func(name string) bool { at := position(name); return at >= 0 && !v.passes(at, m) })
}

// curtained answers the questions of apps about names. The core has answers of its own for A, AAAA, SVCB and HTTPS. All others it
// passes on to a resolver, through the server and with the same mark as its own requests, so they have to stop here.
type curtained struct {
	resolver.Service
	group relay
}

func (w curtained) ServeMsg(ctx context.Context, m *dns.Msg) (*dns.Msg, error) {
	local := len(m.Question) == 1 && !atHome(m.Question[0].Name) &&
		slices.Contains([]uint16{dns.TypeA, dns.TypeAAAA, dns.TypeSVCB, dns.TypeHTTPS}, m.Question[0].Qtype)
	if !local && !veiled.Load().lifted(w.group.current()) {
		return nil, errVeiled
	}
	return w.Service.ServeMsg(ctx, m)
}

// ---- The address of the phone itself ----

// hedge is how long the first page may be silent before the other ways are asked as well.
var hedge = 2 * time.Second

// lookUp finds an IPv4 address for one of the hosts below: directly, and through the node that is being judged when the
// encrypted resolvers are closed for the phone. An IPv6 address of the phone beside an IPv4 one of a server would always look like
// another place, so nothing here uses one.
func lookUp(ctx context.Context, host, through string) string {
	if literal(host) {
		return host
	}
	names := []resolver.Resolver{}
	if resolver.DirectHostResolver != nil {
		names = append(names, resolver.DirectHostResolver)
	}
	if through != "" && pinnedNames == nil {
		names = append(names, client(secureDNS, "https", through))
	}
	found := make(chan string, len(names))
	for _, r := range names {
		go func() {
			ips, err := r.LookupIPv4(ctx, host)
			if err != nil || len(ips) == 0 {
				found <- ""
				return
			}
			found <- ips[0].String()
		}()
	}
	for range names {
		select {
		case address := <-found:
			if address != "" {
				return address
			}
		case <-ctx.Done():
			return ""
		}
	}
	return ""
}

// myself asks for the address of this phone past every server. Two pages tell it, and because many networks close them, two
// servers of STUN as well (`datagrams`). `through` is the node in use, or empty. The answers are of one kind: a page is enough. Two servers of STUN
// that both answer are enough too, and one alone is only a hint, because nothing protects its answer on the way.
func myself(through string, datagrams bool) (found []*exit) {
	bare := via(outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}))
	plain := via(&open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: []step{{}}})
	pages := make(chan *exit, 2)
	go func() { pages <- seenAt(plain, traceURL) }()
	waiting := 1
	select {
	case page := <-pages:
		if page != nil {
			return []*exit{page}
		}
		waiting--
	case <-time.After(hedge):
	}
	waiting++
	go func() {
		pages <- seenAt(func(ctx context.Context, host string, port int) (net.Conn, error) {
			address := lookUp(ctx, host, through)
			if address == "" {
				return nil, resolver.ErrIPNotFound
			}
			return bare(ctx, address, port)
		}, traceTwin)
	}()
	mirrors := make(chan []*exit, 1)
	if datagrams && len(stunServers) > 0 {
		go func() { mirrors <- reflected(stunServers, through) }()
	} else {
		mirrors <- nil
	}
	for asked := true; waiting > 0 || asked; {
		select {
		case page := <-pages:
			if waiting--; page != nil {
				return []*exit{page}
			}
		case list := <-mirrors:
			if found, asked = list, false; len(list) > 1 {
				return
			}
		}
	}
	return
}

// reflected asks servers of STUN which address the phone has. A single answer is marked as weak.
func reflected(servers []string, through string) (found []*exit) {
	answers := make(chan string, len(servers))
	for _, server := range servers {
		go func() {
			defer func() {
				if recover() != nil {
					answers <- ""
				}
			}()
			answers <- askStun(server, through)
		}()
	}
	for range servers {
		if address := <-answers; address != "" {
			found = append(found, &exit{Address: address, hint: true})
		}
	}
	if len(found) == 1 {
		found[0].weak = true
	}
	return
}

func askStun(server, through string) string {
	host, text, err := net.SplitHostPort(server)
	if err != nil {
		return ""
	}
	port, _ := strconv.ParseUint(text, 10, 16)
	ctx, stop := context.WithTimeout(context.Background(), nodeTimeout)
	defer stop()
	ip, err := netip.ParseAddr(lookUp(ctx, host, through))
	if err != nil {
		return ""
	}
	m := &C.Metadata{NetWork: C.UDP, DstIP: ip, DstPort: uint16(port)}
	conn, err := outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}).ListenPacketContext(ctx, m)
	if err != nil {
		return ""
	}
	defer conn.Close()
	buffer := make([]byte, 2048)
	for range stunTries {
		question := append(binary.BigEndian.AppendUint32([]byte{0, 1, 0, 0}, stunMagic), random(12)...)
		if _, err := conn.WriteTo(question, m.UDPAddr()); err != nil {
			return ""
		}
		conn.SetReadDeadline(time.Now().Add(stunTime))
		for {
			n, _, err := conn.ReadFrom(buffer)
			if err != nil {
				break
			}
			if stunAnswer(buffer[:n], question) {
				return mapped(buffer[20:n])
			}
		}
	}
	return ""
}

// mapped reads the IPv4 address in the answer, XOR-MAPPED-ADDRESS of RFC 8489.
func mapped(rows []byte) string {
	for len(rows) >= 4 {
		kind, size := binary.BigEndian.Uint16(rows), int(binary.BigEndian.Uint16(rows[2:]))
		if len(rows) < 4+size {
			return ""
		}
		if value := rows[4 : 4+size]; kind == 0x0020 && size == 8 && value[1] == 1 {
			return netip.AddrFrom4([4]byte(binary.BigEndian.AppendUint32(nil, binary.BigEndian.Uint32(value[4:])^stunMagic))).String()
		}
		rows = rows[min(len(rows), 4+(size+3)/4*4):]
	}
	return ""
}

// ownAddress compares what sites see behind a server with the address of the phone. Nil when nobody can tell: one of them is not
// known, they are of two kinds, or only a hint says that they differ.
func ownAddress(found *exit, here ...*exit) *bool {
	if found == nil {
		return nil
	}
	sure, own := false, false
	for _, one := range here {
		if one == nil || netip.MustParseAddr(found.Address).Is4() != netip.MustParseAddr(one.Address).Is4() {
			continue
		}
		own, sure = own || subscriber(found, one), sure || !one.weak
	}
	if !own && !sure {
		return nil
	}
	return &own
}

// distant tells whether the address behind this server can be taken for another one than that of the phone without a comparison.
// Behind a server of a stranger that shows the very address at which the phone reaches it, the two could only be one if that
// stranger sat behind the same router. The lists have some six thousand servers, and the internet has billions of subscribers.
// A server of the person may well stand at home, where all three addresses are the same, so there it says nothing. A name counts
// only when an encrypted resolver has answered: the network could name its own address, which sites see of everybody in it.
func (r openRequest) sameAsFirst(at int, exitAddr string) bool {
	if at < 0 || at >= len(r.Nodes) {
		return false
	}
	front, ok := r.Nodes[at][before].(map[string]any)
	if !ok {
		return false
	}
	server, _ := front["server"].(string)
	if ip, err := netip.ParseAddr(server); err == nil {
		return ip.Unmap().WithZone("").String() == exitAddr
	}
	names := pinnedNames
	if names == nil {
		names, _ = r.resolvers()
	}
	ctx, stop := context.WithTimeout(context.Background(), nodeTimeout)
	defer stop()
	places, _ := names.Resolver.LookupIP(ctx, server)
	return slices.ContainsFunc(places, func(ip netip.Addr) bool { return ip.Unmap().WithZone("").String() == exitAddr })
}

func (r openRequest) distant(at int, found *exit) bool {
	if r.Tor != nil {
		return true // the last station of Tor is never this phone
	}
	if r.isSealed() {
		return found != nil && found.Warp && !r.sameAsFirst(at, found.Address)
	}
	if r.Double != nil {
		return !slices.Contains(r.Double.Own, at) // a pair of strangers, whose two ends the search has seen in two countries
	}
	if found == nil || !slices.Contains(r.Strangers, at) || at < 0 || at >= len(r.Nodes) {
		return false
	}
	server, _ := r.Nodes[at]["server"].(string)
	places := []netip.Addr{}
	if ip, err := netip.ParseAddr(server); err == nil {
		places = append(places, ip)
	} else {
		names := pinnedNames
		if names == nil {
			names, _ = r.resolvers()
		}
		ctx, stop := context.WithTimeout(context.Background(), nodeTimeout)
		defer stop()
		places, _ = names.Resolver.LookupIP(ctx, server)
	}
	return slices.ContainsFunc(places, func(ip netip.Addr) bool { return ip.Unmap().WithZone("").String() == found.Address })
}

// ---- The verdict ----

// decide opens the way through a node, or gives it up. `view` is nil when no page has told what sites see behind it.
func (p *pilot) decide(at int, view *exit) {
	v := veiled.Load()
	if v.lifted(at) {
		if v == nil || view == nil || view.Own == nil || !*view.Own {
			return
		}
		v.drop(at) // sites see the phone after all, also when the person has said yes
	}
	if p.request.isSealed() {
		switch {
		case view == nil && p.blind < 1:
			p.blind++
			p.asked = -1
			p.locate()
			return
		case view != nil && view.Warp && view.Own != nil && !*view.Own && !p.request.sameAsFirst(at, view.Address):
			p.blind = 0
			v.lift(at)
			return
		}
		p.blind = 0
		p.doubt = seenDoubt
		delete(p.members, at)
		hangUp(func(used int) bool { return used == at })
		if at == p.chosen {
			p.chosen, p.leave = -1, true
			p.syncCarrier()
		}
		return
	}
	switch {
	case view == nil && p.blind < 1:
		p.blind++
		p.locate() // once more, at once: nothing else happens until this is known
		return
	case view != nil && !view.Settled:
		return
	case view != nil && view.Own != nil && !*view.Own,
		(view == nil || view.Own == nil) && (view != nil && view.Apart || p.request.distant(at, view) || slices.Contains(p.request.Sure, at)):
		p.blind = 0
		v.lift(at)
		return
	}
	p.blind = 0
	p.doubt = seenDoubt
	if view != nil && view.Own != nil {
		p.doubt = seenOpen
	} else {
		p.doubted = append(p.doubted, at)
	}
	// It stays closed, and the next server gets its turn.
	delete(p.members, at)
	hangUp(func(used int) bool { return used == at })
	if at == p.chosen {
		p.chosen, p.leave = -1, true
		p.syncCarrier()
	}
}

// proven waits for the verdict about the server in use, and goes on to the next one after a refusal. False: none is left.
func (p *pilot) proven() bool {
	for !veiled.Load().lifted(p.chosen) {
		if p.now.Proving = true; !p.send() {
			return false
		}
		p.wait()
		if p.leave {
			if p.leave = false; !p.check() {
				return false
			}
		}
	}
	p.now.Proving = false
	return true
}

// opened: everything waits for the verdict about this node, and it has just come and was good. Without this the phone of somebody
// whose apps are quiet stayed closed until the next look at the counters, 15 seconds later.
func (p *pilot) opened() bool { return p.now.Proving && p.chosen >= 0 && veiled.Load().lifted(p.chosen) }

// harmless is the same rule for a check, which visits sites that the person has named: they must not see the phone either.
func (r openRequest) harmless(at int, found *exit, here []*exit) bool {
	if own := ownAddress(found, here...); own != nil {
		return !*own
	}
	return r.distant(at, found) || slices.Contains(r.Sure, at)
}

// strict makes the promise whole, whatever else a request says.
func (r openRequest) strict() openRequest {
	if r.Hide {
		r.Everything, r.Direct, r.Spared = true, nil, nil
	}
	return r
}
