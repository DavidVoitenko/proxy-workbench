package main

import (
	"bytes"
	"crypto/aes"
	"crypto/cipher"
	"crypto/rand"
	"crypto/tls"
	"encoding/binary"
	"encoding/hex"
	"io"
	mrand "math/rand"
	"net"
	"net/netip"
	"strings"
	"testing"
	"time"
)

var (
	person = netip.MustParseAddr("84.200.1.2")
	server = netip.MustParseAddr("5.9.10.20")
)

func hello(t *testing.T, name string) []byte {
	t.Helper()
	a, b := net.Pipe()
	defer b.Close()
	go func() { _ = tls.Client(a, &tls.Config{ServerName: name}).Handshake() }()
	head := make([]byte, 5)
	if _, err := io.ReadFull(b, head); err != nil {
		t.Fatal(err)
	}
	body := make([]byte, binary.BigEndian.Uint16(head[3:]))
	if _, err := io.ReadFull(b, body); err != nil {
		t.Fatal(err)
	}
	return append(head, body...)
}

// divided puts the same message into two TLS records.
func divided(record []byte, at int) []byte {
	head := func(part []byte) []byte {
		return append([]byte{22, 3, 1, byte(len(part) >> 8), byte(len(part))}, part...)
	}
	return append(head(record[5:5+at]), head(record[5+at:])...)
}

func stand(edit func(*profile)) (*engine, *[]map[string]any) {
	p, _ := readProfile([]byte(`{}`))
	p.Person = nets{netip.PrefixFrom(person, 32)}
	p.BlockedNames, p.ApprovedNames = names{"blocked.example"}, names{"approved.example"}
	p.HostingNets = nets{netip.MustParsePrefix("5.9.0.0/16")}
	edit(&p)
	var rows []map[string]any
	e := newEngine(p, map[string][]netip.Addr{"www.site.example": {netip.MustParseAddr("23.1.2.3")}})
	e.random = mrand.New(mrand.NewSource(1))
	e.log = func(row map[string]any) { rows = append(rows, row) }
	return e, &rows
}

type client struct {
	e    *engine
	port uint16
	seq  uint32
}

func dial(e *engine, port uint16) (*client, bool) {
	c := &client{e, port, 1000}
	passed := len(e.Handle(tcpPacket(person, server, port, 443, 1000, 0, flagSYN, nil))) == 1
	e.Handle(tcpPacket(server, person, 443, port, 5000, 1001, flagSYN|flagACK, nil))
	c.seq = 1001
	return c, passed
}

func (c *client) send(data []byte) [][]byte {
	out := c.e.Handle(tcpPacket(person, server, c.port, 443, c.seq, 5001, flagACK|flagPSH, data))
	c.seq += uint32(len(data))
	return out
}

func (c *client) receive(from, size int) bool {
	return len(c.e.Handle(tcpPacket(server, person, 443, c.port, 5001+uint32(from), c.seq, flagACK, make([]byte, size)))) == 1
}

func TestPacketsAreWhole(t *testing.T) {
	raw := tcpPacket(person, server, 1, 2, 3, 4, flagSYN, []byte("abc"))
	p, ok := parse(raw)
	if !ok || p.sport != 1 || p.dport != 2 || p.seq != 3 || p.ack != 4 || string(p.payload) != "abc" {
		t.Fatal(p, ok)
	}
	if sum(raw[:20], 0) != 0 {
		t.Fatal("the checksum of the header")
	}
	if _, ok = parse(raw[:30]); ok {
		t.Fatal("a cut packet")
	}
}

func TestNames(t *testing.T) {
	whole := hello(t, "www.blocked.example")
	for name, join := range map[string]bool{"one record": false, "one record, joined": true} {
		if found, more := tlsName(whole, join); found != "www.blocked.example" || more {
			t.Fatal(name, found, more)
		}
	}
	two := divided(whole, 20)
	if found, _ := tlsName(two, false); found != "" {
		t.Fatal("divided records are not joined here:", found)
	}
	if found, _ := tlsName(two, true); found != "www.blocked.example" {
		t.Fatal("divided records are joined here:", found)
	}
	if found, more := tlsName(whole[:60], true); found != "" || !more {
		t.Fatal("the first half", found, more)
	}
	for request, want := range map[string]string{
		"GET / HTTP/1.1\r\nHost: A.example:80\r\n\r\n":                  "a.example",
		"CONNECT b.example:443 HTTP/1.1\r\nHost: other.example\r\n\r\n": "b.example",
	} {
		if found, _ := httpName([]byte(request)); found != want {
			t.Fatal(found, want)
		}
	}
	if found := inner(append([]byte("CONNECT 1.2.3.4:443 HTTP/1.1\r\n\r\n"), whole...), true); found != "www.blocked.example" {
		t.Fatal(found)
	}
	for size := range whole { // Nothing here may read behind the end.
		tlsName(whole[:size], true)
		serverName(whole[5:max(5, size)])
	}
}

func TestSegmentsAndRecords(t *testing.T) {
	record := hello(t, "www.blocked.example")
	at := bytes.Index(record, []byte("blocked"))
	for _, test := range []struct {
		look           string
		pieces         [][]byte
		blocked, swaps bool
	}{
		{"segment", [][]byte{record}, true, false},
		{"segment", [][]byte{record[:at+3], record[at+3:]}, false, false},
		{"tcp", [][]byte{record[:at+3], record[at+3:]}, true, false},
		{"tcp", [][]byte{record[:at+3], record[at+3:]}, true, true},
		{"tcp", [][]byte{divided(record, at)}, false, false},
		{"records", [][]byte{divided(record, at)}, true, false},
		{"records", [][]byte{record[:1], record[1:at], record[at:]}, true, false},
	} {
		e, _ := stand(func(p *profile) { p.Reassembly, p.NameAction = test.look, "reset" })
		c, _ := dial(e, 40000)
		if test.swaps { // The second piece comes first.
			e.Handle(tcpPacket(person, server, c.port, 443, c.seq+uint32(len(test.pieces[0])), 5001, flagACK, test.pieces[1]))
			test.pieces = test.pieces[:1]
		}
		var last [][]byte
		for _, piece := range test.pieces {
			last = c.send(piece)
		}
		if test.blocked != (len(last) == 2) || test.blocked == c.receive(0, 10) {
			t.Fatalf("%s, %d pieces, swapped %v: %d packets", test.look, len(test.pieces), test.swaps, len(last))
		}
		if !test.blocked {
			continue
		}
		first, _ := parse(last[0])
		if first.dst != person || first.flags&flagRST == 0 || first.seq != 5001 {
			t.Fatalf("a reset that the client accepts: %+v", first)
		}
	}
}

func TestUrgentByte(t *testing.T) {
	record := hello(t, "www.blocked.example")
	at := bytes.Index(record, []byte("blocked")) + 3
	for _, urgent := range []bool{false, true} {
		e, _ := stand(func(p *profile) { p.Reassembly, p.NameAction, p.Urgent = "records", "reset", urgent })
		c, _ := dial(e, 40000)
		first := append(append([]byte(nil), record[:at]...), 'a')
		raw := tcpPacket(person, server, c.port, 443, c.seq, 5001, flagACK|flagURG, first)
		binary.BigEndian.PutUint16(raw[38:], uint16(len(first)))
		e.Handle(raw)
		c.seq += uint32(len(first))
		if blocked := len(c.send(record[at:])) == 2; blocked != urgent {
			t.Fatal(urgent, blocked)
		}
	}
}

func TestFreezeAndApprovedNames(t *testing.T) {
	limits := func(p *profile) { p.FreezeBytes = &span{16000, 20000} }
	for name, whole := range map[string]bool{"www.site.example": false, "approved.example": true} {
		e, rows := stand(limits)
		c, _ := dial(e, 40000)
		if len(c.send(hello(t, name))) != 1 {
			t.Fatal("the name is not blocked")
		}
		got := 0
		for got < 100000 && c.receive(got, 1000) {
			got += 1000
		}
		if whole != (got == 100000) || !whole && (got < 15000 || got > 20000) {
			t.Fatal(name, got)
		}
		if last := (*rows)[len(*rows)-1]["event"]; !whole && last != "freeze" {
			t.Fatal(last)
		}
	}
}

func TestPenalty(t *testing.T) {
	e, _ := stand(func(p *profile) { p.NameAction, p.Penalty = "reset", 180 })
	clock := time.Unix(1000, 0)
	e.now = func() time.Time { return clock }
	c, passed := dial(e, 40000)
	if !passed || len(c.send(hello(t, "blocked.example"))) != 2 {
		t.Fatal("a reset")
	}
	if _, passed = dial(e, 40001); passed {
		t.Fatal("the pair of addresses is closed for a while")
	}
	clock = clock.Add(181 * time.Second)
	if _, passed = dial(e, 40002); !passed {
		t.Fatal("and open afterwards")
	}
}

func TestPortsAndApprovedAddresses(t *testing.T) {
	e, _ := stand(func(p *profile) { p.TCPPorts = []int{80} })
	if _, passed := dial(e, 40000); passed {
		t.Fatal("443 is not on the list")
	}
	e, _ = stand(func(p *profile) { p.ApprovedOnly = true })
	if _, passed := dial(e, 40000); passed {
		t.Fatal("the address is not approved")
	}
	e, _ = stand(func(p *profile) { p.ApprovedOnly, p.ApprovedNets = true, p.HostingNets })
	c, passed := dial(e, 40000)
	if !passed || len(c.send(hello(t, "other.example"))) != 0 {
		t.Fatal("the address is approved and the name is not")
	}
	c, _ = dial(e, 40001)
	if len(c.send(hello(t, "approved.example"))) != 1 {
		t.Fatal("both are approved")
	}
}

func TestForeignName(t *testing.T) {
	var after []func()
	e, _ := stand(func(p *profile) { p.ForeignName = &span{2, 5} })
	e.later = func(d time.Duration, f func()) { after = append(after, f) }
	var sent [][]byte
	e.emit = func(raw []byte) { sent = append(sent, raw) }
	c, _ := dial(e, 40000)
	c.send(hello(t, "www.site.example"))
	if !c.receive(0, 100) || len(after) != 1 {
		t.Fatal("it lives at first")
	}
	after[0]()
	if len(sent) != 2 || c.receive(100, 100) {
		t.Fatal("and is reset later")
	}
}

func TestEncryptedRule(t *testing.T) {
	random := make([]byte, 400)
	for {
		_, _ = rand.Read(random)
		if fullyEncrypted(random) {
			break
		}
	}
	for name, data := range map[string][]byte{
		"text first":  append([]byte("SSH-2.0-x"), random...),
		"TLS":         hello(t, "a.example"),
		"a long word": append(append([]byte{1, 200, 3}, []byte("this is a readable sentence")...), random...),
		"few bits":    make([]byte, 100),
		"many bits":   bytes.Repeat([]byte{255}, 100),
		"a request":   []byte("GET / HTTP/1.1\r\n\r\n"),
	} {
		if fullyEncrypted(data) {
			t.Fatal(name)
		}
	}
	e, _ := stand(func(p *profile) {
		p.EncryptedShare, p.EncryptedNets, p.EncryptedBan, p.ProbeAfter = .263, p.HostingNets, 180, 2
	})
	dropped, probed := 0, 0
	e.probe = func(to netip.AddrPort, answer func(string)) { probed++ }
	for port := uint16(20000); port < 22000; port++ {
		c, _ := dial(e, port)
		if len(c.send(random)) == 0 {
			dropped++
		}
		clear(e.bans)
	}
	if dropped < 420 || dropped > 640 || probed != 1 {
		t.Fatal(dropped, probed)
	}
}

func TestDatagrams(t *testing.T) {
	first := func(e *engine, port uint16, payload []byte) bool {
		return len(e.Handle(udpPacket(person, server, 30000, port, payload))) == 1
	}
	wire := append([]byte{1, 0, 0, 0}, make([]byte, 144)...)
	vpn := append([]byte{0x38}, make([]byte, 13)...)
	quic := append([]byte{0xc3, 0, 0, 0, 1, 0, 0}, make([]byte, 1200)...)
	for i, payload := range [][]byte{wire, vpn, quic} {
		e, rows := stand(func(p *profile) { p.WireGuard, p.OpenVPN, p.QUIC = true, true, "foreign" })
		if first(e, 5000, payload) {
			t.Fatal("recognised", i, *rows)
		}
		if e, _ = stand(func(*profile) {}); !first(e, 5000, payload) {
			t.Fatal("open", i)
		}
	}
	e, _ := stand(func(p *profile) { p.WireGuard = true })
	if !first(e, 5000, make([]byte, 90)) || !first(e, 5000, wire) {
		t.Fatal("masked: other packets come first")
	}
}

func question(name string) []byte {
	out := []byte{7, 7, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0}
	for _, label := range strings.Split(name, ".") {
		out = append(append(out, byte(len(label))), label...)
	}
	return append(out, 0, 0, 1, 0, 1)
}

func TestPoison(t *testing.T) {
	e, _ := stand(func(p *profile) { p.Poison = true })
	out := e.Handle(udpPacket(person, server, 30000, 53, question("www.blocked.example")))
	if len(out) != 2 {
		t.Fatal(len(out))
	}
	forged, _ := parse(out[1])
	if forged.src != server || forged.dport != 30000 || !bytes.HasSuffix(forged.payload, []byte{31, 13, 94, 37}) {
		t.Fatalf("%+v", forged)
	}
	if out = e.Handle(udpPacket(person, server, 30001, 53, question("www.site.example"))); len(out) != 1 {
		t.Fatal("other names stay alone")
	}
}

func TestQUICName(t *testing.T) {
	id, _ := hex.DecodeString("8394c8f03e515708") // The example of RFC 9001, appendix A.
	secret := expandLabel(extract(quicSalt, id), "client in", 32)
	for label, want := range map[string]string{"quic key": "1f369613dd76d5467730efcbe3b1a22d",
		"quic hp": "9f50449e04a0e810283a1e9933adedd2", "quic iv": "fa044b2f42a3fd3b46fb255c"} {
		if got := hex.EncodeToString(expandLabel(secret, label, len(want)/2)); got != want {
			t.Fatal(label, got)
		}
	}
	message := hello(t, "www.blocked.example")[5:]
	half := len(message) / 2
	seal := func(number byte, offset int, part []byte) []byte {
		frames := []byte{6, 0x80 | byte(offset>>24), byte(offset >> 16), byte(offset >> 8), byte(offset),
			0x40 | byte(len(part)>>8), byte(len(part))}
		frames = append(append(frames, part...), make([]byte, 1100-len(part))...)
		size := len(frames) + 16 + 1
		head := append([]byte{0xc0, 0, 0, 0, 1, 8}, id...)
		head = append(head, 0, 0, 0x40|byte(size>>8), byte(size), number)
		nonce := expandLabel(secret, "quic iv", 12)
		nonce[11] ^= number
		block, _ := aes.NewCipher(expandLabel(secret, "quic key", 16))
		gcm, _ := cipher.NewGCM(block)
		body := gcm.Seal(nil, nonce, frames, head)
		mask := make([]byte, 16)
		block, _ = aes.NewCipher(expandLabel(secret, "quic hp", 16))
		block.Encrypt(mask, body[3:19])
		head[0] ^= mask[0] & 15
		head[len(head)-1] ^= mask[1]
		return append(head, body...)
	}
	e, rows := stand(func(p *profile) { p.QUIC = "name" })
	if len(e.Handle(udpPacket(person, server, 30000, 443, seal(1, half, message[half:])))) != 1 {
		t.Fatal("the second half alone says nothing")
	}
	if len(e.Handle(udpPacket(person, server, 30000, 443, seal(0, 0, message[:half])))) != 0 {
		t.Fatal("both halves name a blocked site", *rows)
	}
}

func TestShortLife(t *testing.T) {
	e, _ := stand(func(p *profile) { p.HopsBehind = 8 })
	raw := tcpPacket(person, server, 40000, 443, 1000, 0, flagSYN, nil)
	raw[8] = 4
	if len(e.Handle(raw)) != 0 {
		t.Fatal("a packet for the filter alone does not reach the server")
	}
}
