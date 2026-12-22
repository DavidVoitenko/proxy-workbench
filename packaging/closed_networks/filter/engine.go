package main

// The rules. Every packet between the person's machine and the rest of the world passes Handle, which answers with the
// packets that go on. The settings of a profile are in ../profiles, each with the source of its numbers.

import (
	"encoding/json"
	"math/rand"
	"net/netip"
	"strings"
	"sync"
	"time"
)

type nets []netip.Prefix

func (n nets) has(a netip.Addr) bool {
	for _, item := range n {
		if item.Contains(a) {
			return true
		}
	}
	return false
}

type names []string

// has knows a name and everything below it.
func (n names) has(name string) bool {
	for _, item := range n {
		if name == item || strings.HasSuffix(name, "."+item) {
			return true
		}
	}
	return false
}

type span struct{ Min, Max float64 }

func (s span) pick(r *rand.Rand) float64 { return s.Min + r.Float64()*(s.Max-s.Min) }

type profile struct {
	ID string `json:"id"`

	// Which machine is the person's, and which DNS servers belong to the network itself.
	Person    nets `json:"person"`
	Resolvers nets `json:"resolvers"`

	BlockedNames  names `json:"blocked_names"`
	BlockedNets   nets  `json:"blocked_nets"` // Silence from the first packet on.
	ApprovedNames names `json:"approved_names"`
	ApprovedNets  nets  `json:"approved_nets"`
	HostingNets   nets  `json:"hosting_nets"`
	CDNNets       nets  `json:"cdn_nets"`

	Reassembly string  `json:"reassembly"`      // segment, tcp or records
	NameAction string  `json:"name_action"`     // drop or reset
	Penalty    float64 `json:"penalty_seconds"` // after a reset: for this pair of addresses and this port
	Urgent     bool    `json:"urgent"`          // leaves the urgent byte out, as the machine at the other end does
	HopsBehind int     `json:"hops_behind"`     // a packet that would not live this long is judged and never arrives

	FreezeBytes   *span   `json:"freeze_bytes"`   // hosting addresses, a name that is not approved
	TCPPorts      []int   `json:"tcp_ports"`      // when given, only these pass
	UDPShare      float64 `json:"udp_share"`      // the share of UDP connections that pass
	QUIC          string  `json:"quic"`           // pass, foreign (all closed) or name
	OpenVPN       bool    `json:"openvpn"`        // recognised and dropped
	WireGuard     bool    `json:"wireguard"`      // the same
	Socks5        bool    `json:"socks5"`         // the same
	InsideProxies bool    `json:"inside_proxies"` // looks for names behind the words of an open proxy

	Poison         bool    `json:"poison"`          // wrong answers for blocked names, at every DNS server
	EncryptedShare float64 `json:"encrypted_share"` // fully encrypted first packets: this share is dropped
	EncryptedNets  nets    `json:"encrypted_nets"`
	EncryptedBan   float64 `json:"encrypted_ban_seconds"`
	ProbeAfter     int     `json:"probe_after"` // so many suspicious connections bring an active probe
	ApprovedOnly   bool    `json:"approved_only"`
	CDNPackets     int     `json:"cdn_packets"`         // towards a CDN a name that is not approved lives for so many packets
	ForeignName    *span   `json:"foreign_name_resets"` // seconds until a reset when the name belongs to other addresses
}

type key struct {
	proto      byte
	local      uint16
	server     netip.Addr
	serverPort uint16
}

type pair struct {
	proto  byte
	server netip.Addr
	port   uint16
}

type flow struct {
	started    time.Time
	isn        uint32 // the first byte of the client
	next       uint32 // what the client sends next, and what it expects
	expects    uint32
	pieces     map[uint32][]byte
	first      []byte // the first segment, whatever its place
	stream     []byte
	urgent     map[uint32]bool // places of urgent bytes in it
	judged     bool
	name       string
	dead       bool
	limit      int // bytes from the server until silence
	received   int
	packets    int // from the server
	packetsMax int
	quicID     []byte
	hello      map[uint64][]byte
}

type engine struct {
	sync.Mutex
	profile
	flows   map[key]*flow
	bans    map[pair]time.Time
	suspect map[pair]int
	places  map[string][]netip.Addr // where the names of the laboratory really are
	now     func() time.Time
	random  *rand.Rand
	emit    func([]byte)                       // packets that come later
	later   func(time.Duration, func())        // a clock that tests can replace
	probe   func(netip.AddrPort, func(string)) // connects as an active prober and tells what the server is
	log     func(map[string]any)
}

func newEngine(p profile, places map[string][]netip.Addr) *engine {
	e := &engine{profile: p, places: places, flows: map[key]*flow{}, bans: map[pair]time.Time{},
		suspect: map[pair]int{}, now: time.Now, random: rand.New(rand.NewSource(time.Now().UnixNano())),
		emit: func([]byte) {}, log: func(map[string]any) {}}
	e.later = func(d time.Duration, f func()) { time.AfterFunc(d, func() { e.Lock(); defer e.Unlock(); f() }) }
	return e
}

func (e *engine) note(event string, k key, more ...any) {
	row := map[string]any{"t": float64(e.now().UnixMilli()) / 1000, "event": event, "to": k.server.String(),
		"port": k.serverPort, "from_port": k.local, "proto": map[byte]string{protoTCP: "tcp", protoUDP: "udp"}[k.proto]}
	for i := 0; i+1 < len(more); i += 2 {
		row[more[i].(string)] = more[i+1]
	}
	e.log(row)
}

// Handle takes one packet and returns those that go on now.
func (e *engine) Handle(raw []byte) [][]byte {
	p, ok := parse(raw)
	if !ok {
		return nil
	}
	e.Lock()
	defer e.Unlock()
	out := e.Person.has(p.src)
	if !out && !e.Person.has(p.dst) {
		return nil
	}
	far := p.dst
	if !out {
		far = p.src
	}
	var pass bool
	var extra [][]byte
	switch p.proto {
	case protoTCP:
		pass, extra = e.tcp(p, out)
	case protoUDP:
		pass, extra = e.udp(p, out)
	case protoICMP:
		pass = !e.BlockedNets.has(far) && (!e.ApprovedOnly || e.ApprovedNets.has(far))
	}
	if pass && out && int(p.ttl) <= e.HopsBehind {
		pass = false // It was seen here and dies on its way.
	}
	if pass {
		return append([][]byte{p.raw}, extra...)
	}
	return extra
}

func (e *engine) tcp(p packet, out bool) (bool, [][]byte) {
	k := key{protoTCP, p.sport, p.dst, p.dport}
	if !out {
		k = key{protoTCP, p.dport, p.src, p.sport}
	}
	f := e.flows[k]
	if out && p.flags&(flagSYN|flagACK) == flagSYN {
		if f == nil || p.seq+1 != f.isn {
			f = &flow{started: e.now(), isn: p.seq + 1, next: p.seq + 1, pieces: map[uint32][]byte{}}
			e.flows[k] = f
			e.open(k, f)
		}
		return !f.dead, nil
	}
	if f == nil {
		return false, nil // The middle of something that began before this filter: nobody knows it.
	}
	if f.dead {
		return false, nil
	}
	if !out {
		if p.flags&flagSYN != 0 {
			f.expects = p.seq + 1
			return true, nil
		}
		if len(p.payload) > 0 {
			if end := p.seq + uint32(len(p.payload)); int32(end-f.expects) > 0 {
				f.expects = end
			}
			f.received += len(p.payload)
			f.packets++
			if f.limit > 0 && f.received > f.limit {
				f.dead = true
				e.note("freeze", k, "name", f.name, "bytes", f.received)
				return false, nil
			}
			if f.packetsMax > 0 && f.packets > f.packetsMax {
				f.dead = true
				e.note("cut", k, "name", f.name, "why", "cdn_name", "packets", f.packets)
				return false, nil
			}
		}
		return true, nil
	}
	if len(p.payload) == 0 {
		return true, nil
	}
	if end := p.seq + uint32(len(p.payload)); int32(end-f.next) > 0 {
		f.next = end
	}
	if f.judged {
		return true, nil
	}
	return e.first(k, f, p)
}

// open is the decision that needs only the address.
func (e *engine) open(k key, f *flow) {
	why := ""
	allowed := len(e.TCPPorts) == 0 || k.proto != protoTCP
	for _, port := range e.TCPPorts {
		allowed = allowed || int(k.serverPort) == port
	}
	switch {
	case e.BlockedNets.has(k.server):
		why = "address"
	case e.ApprovedOnly && !e.ApprovedNets.has(k.server):
		why = "not_approved"
	case !allowed:
		why = "port"
	case e.now().Before(e.bans[pair{k.proto, k.server, k.serverPort}]):
		why = "penalty"
	}
	f.dead = why != ""
	if why != "" {
		e.note("closed", k, "why", why)
	} else {
		e.note("open", k)
	}
}

func (e *engine) first(k key, f *flow, p packet) (bool, [][]byte) {
	at := p.seq - f.isn
	if int32(at) < 0 || at > 1<<15 {
		return true, nil
	}
	if _, seen := f.pieces[at]; !seen {
		f.pieces[at] = append([]byte(nil), p.payload...)
	}
	for {
		piece, found := f.pieces[uint32(len(f.stream))]
		if !found || len(piece) == 0 {
			break
		}
		f.stream = append(f.stream, piece...)
	}
	if f.first == nil {
		f.first = append([]byte(nil), p.payload...)
	}
	if e.Urgent && p.urgent > 0 {
		if f.urgent == nil {
			f.urgent = map[uint32]bool{}
		}
		f.urgent[at+uint32(p.urgent)-1] = true
	}
	join := e.Reassembly == "records"
	look := f.stream
	if len(f.urgent) > 0 {
		look = nil
		for i, b := range f.stream {
			if !f.urgent[uint32(i)] {
				look = append(look, b)
			}
		}
	}
	if e.Reassembly == "segment" {
		look = p.payload // Each piece by itself. A name that is divided between two of them is not seen.
	}
	var name string
	var more bool
	switch {
	case isTLS(look):
		name, more = tlsName(look, join)
	case isHTTP(look):
		name, more = httpName(look)
		if !more && strings.HasPrefix(string(look), "CONNECT ") && e.InsideProxies && name == "" {
			name = inner(look, join)
		}
	case len(f.stream) == 0 || len(f.stream) < 3 && e.Reassembly != "segment":
		return true, nil // The beginning is still on its way.
	case isOpenVPN(f.stream, true):
		if e.OpenVPN {
			return e.end(k, f, "drop", "openvpn", "")
		}
	case isSocks5(f.first):
		if e.Socks5 {
			return e.end(k, f, "drop", "socks5", "")
		}
		if e.InsideProxies {
			name = inner(look, join)
			more = name == "" && len(f.stream) < 2048
		}
	case isTLS(f.first) || isHTTP(f.first):
		more = false // Divided first bytes, and this filter does not put them together again.
	case e.EncryptedShare > 0 && fullyEncrypted(f.first) && e.EncryptedNets.has(k.server):
		if done, pass, extra := e.encrypted(k, f); done {
			return pass, extra
		}
	}
	if name == "" && more && len(f.stream) < 1<<14 {
		return true, nil
	}
	f.judged, f.name = true, name
	f.pieces = nil
	return e.named(k, f, name)
}

// named is the decision that needs the name. An empty one was not to be found.
func (e *engine) named(k key, f *flow, name string) (bool, [][]byte) {
	approved := name != "" && e.ApprovedNames.has(name)
	switch {
	case name != "" && e.BlockedNames.has(name):
		return e.end(k, f, e.NameAction, "name", name)
	case e.ApprovedOnly && !approved:
		return e.end(k, f, e.NameAction, "not_approved", name)
	}
	if e.CDNPackets > 0 && !approved && e.CDNNets.has(k.server) {
		f.packetsMax = e.CDNPackets
	}
	if e.FreezeBytes != nil && !approved && e.HostingNets.has(k.server) {
		f.limit = int(e.FreezeBytes.pick(e.random))
	}
	if e.ForeignName != nil && isTLS(f.stream) && name != "" && !approved && !e.CDNNets.has(k.server) && e.elsewhere(name, k.server) {
		e.later(time.Duration(e.ForeignName.pick(e.random)*float64(time.Second)), func() {
			if !f.dead {
				_, extra := e.end(k, f, "reset", "foreign_name", name)
				for _, raw := range extra {
					e.emit(raw)
				}
			}
		})
	}
	e.note("passed", k, "name", name)
	return true, nil
}

// elsewhere: the name is known, and its site is at other addresses.
func (e *engine) elsewhere(name string, at netip.Addr) bool {
	places := e.places[name]
	for _, place := range places {
		if place == at {
			return false
		}
	}
	return len(places) > 0
}

func (e *engine) end(k key, f *flow, action, why, name string) (bool, [][]byte) {
	f.judged, f.dead, f.name = true, true, name
	e.note(action, k, "why", why, "name", name)
	if action != "reset" {
		return false, nil
	}
	if e.Penalty > 0 {
		e.bans[pair{k.proto, k.server, k.serverPort}] = e.now().Add(time.Duration(e.Penalty * float64(time.Second)))
	}
	person := e.Person[0].Addr()
	return false, [][]byte{
		tcpPacket(k.server, person, k.serverPort, k.local, f.expects, f.next, flagRST|flagACK, nil),
		tcpPacket(person, k.server, k.local, k.serverPort, f.next, f.expects, flagRST|flagACK, nil)}
}

// encrypted: nothing is known about these bytes, and that is what makes them suspicious.
func (e *engine) encrypted(k key, f *flow) (done, pass bool, extra [][]byte) {
	at := pair{k.proto, k.server, k.serverPort}
	e.suspect[at]++
	if e.ProbeAfter > 0 && e.suspect[at] == e.ProbeAfter && e.probe != nil {
		e.probe(netip.AddrPortFrom(k.server, k.serverPort), func(found string) {
			e.Lock()
			defer e.Unlock()
			e.note("probe", k, "found", found)
			if found == "silent" {
				e.bans[at] = e.now().Add(12 * time.Hour)
				for other, item := range e.flows {
					if other.proto == k.proto && other.server == k.server && other.serverPort == k.serverPort {
						item.dead = true
					}
				}
			}
		})
	}
	if e.random.Float64() >= e.EncryptedShare {
		return false, true, nil
	}
	e.bans[at] = e.now().Add(time.Duration(e.EncryptedBan * float64(time.Second)))
	pass, extra = e.end(k, f, "drop", "encrypted", "")
	return true, pass, extra
}

func (e *engine) udp(p packet, out bool) (bool, [][]byte) {
	k := key{protoUDP, p.sport, p.dst, p.dport}
	if !out {
		k = key{protoUDP, p.dport, p.src, p.sport}
	}
	f := e.flows[k]
	if !out {
		return f != nil && !f.dead, nil
	}
	own := e.Resolvers.has(k.server) && k.serverPort == 53
	if k.serverPort == 53 {
		if name, kind, end := dnsQuestion(p.payload); end > 0 {
			e.note("dns", k, "name", name)
			if e.Poison && e.BlockedNames.has(name) {
				e.note("poison", k, "name", name)
				// The forged answer comes first. The real one follows, and nobody waits for it.
				forged := udpPacket(k.server, p.src, 53, p.sport, dnsForged(p.payload, end, kind, [4]byte{31, 13, 94, 37}))
				if e.flows[k] == nil {
					e.flows[k] = &flow{started: e.now()}
				}
				return !own, [][]byte{forged}
			}
		}
	}
	if own {
		if f == nil {
			e.flows[k] = &flow{started: e.now()}
		}
		return true, nil
	}
	if f == nil {
		f = &flow{started: e.now()}
		e.flows[k] = f
		e.open(k, f)
		switch {
		case f.dead:
		case e.WireGuard && isWireGuard(p.payload):
			e.end(k, f, "drop", "wireguard", "")
		case e.OpenVPN && isOpenVPN(p.payload, false):
			e.end(k, f, "drop", "openvpn", "")
		case e.QUIC == "foreign" && isQUIC(p.payload):
			e.end(k, f, "drop", "quic", "")
		case e.UDPShare < 1 && e.random.Float64() >= e.UDPShare:
			e.end(k, f, "drop", "udp", "")
		}
	}
	if f.dead {
		return false, nil
	}
	// The first message may come after other packets of the same connection: masking sends them on purpose. The known
	// filters judge the first packet only, and so does this one.
	if e.QUIC == "name" && !f.judged && isQUIC(p.payload) {
		if f.hello == nil {
			f.hello = map[uint64][]byte{}
		}
		id, _ := quicCrypto(p.payload, f.quicID, func(offset uint64, data []byte) {
			f.hello[offset] = append([]byte(nil), data...)
		})
		if f.quicID == nil {
			f.quicID = id
		}
		var hello []byte
		for moved := true; moved; {
			moved = false
			for offset, data := range f.hello {
				if offset <= uint64(len(hello)) && offset+uint64(len(data)) > uint64(len(hello)) {
					hello = append(hello, data[uint64(len(hello))-offset:]...)
					moved = true
				}
			}
		}
		if name, whole := serverName(hello); name != "" || whole {
			f.judged, f.name = true, name
			if e.BlockedNames.has(name) {
				e.end(k, f, "drop", "name", name)
				e.bans[pair{k.proto, k.server, k.serverPort}] = e.now().Add(time.Duration(e.Penalty * float64(time.Second)))
				return false, nil
			}
			e.note("passed", k, "name", name)
		}
	}
	return true, nil
}

func readProfile(raw []byte) (p profile, err error) {
	p.UDPShare, p.QUIC, p.Reassembly, p.NameAction = 1, "pass", "tcp", "drop"
	err = json.Unmarshal(raw, &p)
	return
}
