// SPDX-License-Identifier: GPL-3.0-only
// DNS over HTTPS and the first packet of QUIC.

package main

import (
	"bufio"
	"bytes"
	"crypto/aes"
	"crypto/cipher"
	"crypto/ecdh"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"io"
	"net/netip"
	"slices"
	"strconv"
	"strings"
	"time"

	"github.com/miekg/dns"
)

// doh asks for A, then for AAAA only when there is no A record, over one verified
// connection. A resolver with an IPv6 address means a network without IPv4.
func (l live) doh(name, resolver string) answers {
	conn, outcome := l.open("tcp", resolver, 443)
	if conn == nil {
		return answers{Outcome: outcome}
	}
	defer conn.Close()
	m := &meter{Conn: conn}
	secure, outcome := l.handshake(m, resolver, l.pool(false))
	if secure == nil {
		return answers{Outcome: outcome}
	}
	m.expect(l.wait)
	limit := &bounded{Reader: secure}
	e := &exchange{secure, m, limit, bufio.NewReader(limit)}
	authority, kinds := resolver, []uint16{dns.TypeA, dns.TypeAAAA}
	if strings.Contains(resolver, ":") {
		authority, kinds = "["+resolver+"]", []uint16{dns.TypeAAAA, dns.TypeA}
	}
	stopped := func(word string) answers {
		if better, known := map[string]string{"stalled": "timeout", "slow": "timeout", "truncated": "reset"}[word]; known {
			word = better
		}
		return answers{Outcome: word}
	}
	found := answers{Outcome: "invalid"}
	for _, kind := range kinds {
		question := new(dns.Msg).SetQuestion(dns.Fqdn(name), kind)
		question.Id = 0
		packed, err := question.Pack()
		if err != nil {
			return found
		}
		text := "POST /dns-query HTTP/1.1\r\nHost: " + authority + "\r\nAccept: application/dns-message\r\n" +
			"Content-Type: application/dns-message\r\nContent-Length: " + strconv.Itoa(len(packed)) + "\r\n\r\n"
		if _, err = secure.Write(append([]byte(text), packed...)); err != nil {
			return stopped(e.broken(err))
		}
		response, failed := e.reply("POST")
		if failed != "" {
			return stopped(failed)
		}
		media, _, _ := strings.Cut(response.Header.Get("Content-Type"), ";")
		if response.StatusCode != 200 || !strings.EqualFold(strings.TrimSpace(media), "application/dns-message") {
			return answers{Outcome: "http_error"}
		}
		body, err := io.ReadAll(io.LimitReader(response.Body, 1<<16))
		if err != nil {
			return stopped(e.broken(err))
		}
		if found = records(body, question); found.Outcome != "no_data" {
			break
		}
	}
	return found
}

// records matches the question and follows only its CNAME chain.
func records(body []byte, question *dns.Msg) answers {
	reply := new(dns.Msg)
	if reply.Unpack(body) != nil || reply.Id != 0 || !reply.Response || reply.Truncated || len(reply.Question) != 1 ||
		!strings.EqualFold(reply.Question[0].Name, question.Question[0].Name) || reply.Question[0].Qtype != question.Question[0].Qtype {
		return answers{Outcome: "invalid"}
	}
	if reply.Rcode != dns.RcodeSuccess {
		return answers{Outcome: map[bool]string{true: "nxdomain", false: "dns_error"}[reply.Rcode == dns.RcodeNameError]}
	}
	aliases, found := map[string]string{}, map[string][]string{}
	for _, item := range reply.Answer {
		owner := strings.ToLower(item.Header().Name)
		switch record := item.(type) {
		case *dns.CNAME:
			aliases[owner] = strings.ToLower(record.Target)
		case *dns.A:
			found[owner] = append(found[owner], record.A.String())
		case *dns.AAAA:
			found[owner] = append(found[owner], record.AAAA.String())
		}
	}
	name := strings.ToLower(question.Question[0].Name)
	for range len(aliases) + 1 {
		next, alias := aliases[name]
		if !alias {
			if unique := distinct(found[name]); len(unique) > 0 {
				return answers{"ok", unique}
			}
			return answers{Outcome: "no_data"}
		}
		name = next
	}
	return answers{Outcome: "invalid"} // a loop
}

func distinct(list []string) (result []string) {
	for _, item := range list {
		if !slices.Contains(result, item) {
			result = append(result, item)
		}
	}
	return
}

// ---- QUIC ----

func random(size int) []byte {
	bytes := make([]byte, size)
	rand.Read(bytes)
	return bytes
}

// versionProbe asks for a list of versions without a ClientHello, RFC 9000 sections 6, 14.1 and 15.
func versionProbe() (packet, dcid, scid []byte) {
	dcid, scid = random(8), random(8)
	packet = slices.Concat([]byte{0xc0, 0x0a, 0x1a, 0x2a, 0x3a, 8}, dcid, []byte{8}, scid, []byte{0})
	size := 1200 - len(packet) - 2
	packet = append(binary.BigEndian.AppendUint16(packet, uint16(0x4000|size)), random(size)...)
	return
}

func negotiation(data, dcid, scid []byte) bool {
	prefix := slices.Concat([]byte{0, 0, 0, 0, byte(len(scid))}, scid, []byte{byte(len(dcid))}, dcid)
	if len(data) == 0 || data[0]&0x80 == 0 || !bytes.HasPrefix(data[1:], prefix) {
		return false
	}
	versions := len(data) - 1 - len(prefix)
	return versions > 0 && versions%4 == 0
}

func digest(key, data []byte) []byte {
	mac := hmac.New(sha256.New, key)
	mac.Write(data)
	return mac.Sum(nil)
}

// expand is HKDF-Expand-Label of RFC 8446 section 7.1. One block is enough here.
func expand(secret []byte, name string, size int) []byte {
	info := append([]byte{byte(size >> 8), byte(size), byte(len(name) + 6)}, "tls13 "+name...)
	return digest(secret, append(info, 0, 1))[:size]
}

// seal protects one client Initial of 1200 bytes, RFC 9001 sections 5.2 to 5.4.
func seal(dcid, scid, payload []byte) []byte {
	salt, _ := hex.DecodeString("38762cf7f55934b34d179ae6a4c80cadccbb7f0a")
	secret := expand(digest(salt, dcid), "client in", 32)
	key, iv, mask := expand(secret, "quic key", 16), expand(secret, "quic iv", 12), expand(secret, "quic hp", 16)
	header := slices.Concat([]byte{0xc3, 0, 0, 0, 1, byte(len(dcid))}, dcid, []byte{byte(len(scid))}, scid, []byte{0})
	size := 1200 - len(header) - 2
	header = append(binary.BigEndian.AppendUint16(header, uint16(0x4000|size)), 0, 0, 0, 0) // packet number zero
	block, _ := aes.NewCipher(key)
	aead, _ := cipher.NewGCM(block)
	sealed := aead.Seal(nil, iv, append(payload, make([]byte, size-20-len(payload))...), header)
	hidden := make([]byte, 16)
	block, _ = aes.NewCipher(mask)
	block.Encrypt(hidden, sealed[:16])
	header[0] ^= hidden[0] & 0x0f
	for i := range 4 {
		header[len(header)-4+i] ^= hidden[1+i]
	}
	return append(header, sealed...)
}

func sized(width int, parts ...[]byte) []byte {
	body := slices.Concat(parts...)
	head := binary.BigEndian.AppendUint32(nil, uint32(len(body)))
	return append(head[4-width:], body...)
}

// h3Hello is a TLS 1.3 ClientHello for HTTP/3. The handshake is never finished.
func h3Hello(name string, scid []byte) []byte {
	extension := func(kind uint16, data []byte) []byte {
		return append(binary.BigEndian.AppendUint16(nil, kind), sized(2, data)...)
	}
	private, _ := ecdh.X25519().GenerateKey(rand.Reader)
	// Transport parameters, RFC 9000 section 18.2: idle 30 s, flow-control windows, source connection ID.
	limits := []byte{1, 4, 0x80, 0, 0x75, 0x30, 4, 4, 0x80, 0x10, 0, 0, 5, 4, 0x80, 4, 0, 0, 8, 1, 0x10, 0x0f}
	var extensions []byte
	if name != "" {
		extensions = extension(0, sized(2, []byte{0}, sized(2, []byte(name))))
	}
	extensions = slices.Concat(extensions, extension(10, sized(2, []byte{0, 0x1d, 0, 0x17})),
		extension(13, sized(2, []byte{4, 3, 8, 4, 4, 1, 5, 3, 8, 5, 5, 1, 8, 6, 6, 1})),
		extension(16, sized(2, sized(1, []byte("h3")))), extension(43, []byte{2, 3, 4}), extension(45, []byte{1, 1}),
		extension(51, sized(2, []byte{0, 0x1d}, sized(2, private.PublicKey().Bytes()))),
		extension(57, append(limits, sized(1, scid)...)))
	body := slices.Concat([]byte{3, 3}, random(32), []byte{0}, sized(2, []byte{0x13, 1, 0x13, 2, 0x13, 3}), []byte{1, 0}, sized(2, extensions))
	return append([]byte{1}, sized(3, body)...)
}

func initial(name string) (packet, dcid, scid []byte) {
	dcid, scid = random(8), random(8)
	if _, err := netip.ParseAddr(name); err == nil {
		name = "" // an address is never sent as a name
	}
	hello := h3Hello(name, scid)
	return seal(dcid, scid, append(binary.BigEndian.AppendUint16([]byte{6, 0}, uint16(0x4000|len(hello))), hello...)), dcid, scid
}

// longReply is any packet with a long header addressed to our connection ID.
func longReply(data, _, scid []byte) bool {
	return len(data) > 6 && data[0]&0x80 != 0 && (bytes.Equal(data[1:5], []byte{0, 0, 0, 1}) || bytes.Equal(data[1:5], []byte{0, 0, 0, 0})) &&
		bytes.HasPrefix(data[5:], append([]byte{byte(len(scid))}, scid...))
}

// quic sends version 1 for a name, or only a version probe without one. Some filters
// drop version 1 and let others through, so these are two different facts.
func (l live) quic(ip, name string) string {
	packet, dcid, scid := versionProbe()
	match := negotiation
	if name != "" {
		packet, dcid, scid = initial(name)
		match = longReply
	}
	conn, outcome := l.open("udp", ip, 443)
	if conn == nil {
		return outcome
	}
	defer conn.Close()
	buffer := make([]byte, 1<<16)
	for range 3 { // one lost datagram must not look like a filter
		_, err := conn.Write(packet)
		conn.SetReadDeadline(time.Now().Add(l.wait / 3))
		for err == nil {
			var n int
			if n, err = conn.Read(buffer); err == nil && match(buffer[:n], dcid, scid) {
				return "answered"
			}
		}
		if outcome = socketOutcome(err); outcome == "reset" {
			return "refused"
		} else if outcome != "timeout" {
			return outcome
		}
	}
	return "silent"
}
