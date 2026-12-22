package main

// What the first bytes of a connection say about it.

import (
	"bytes"
	"encoding/binary"
	"math/bits"
	"strings"
)

// serverName reads the name from a ClientHello message (without the record header).
// whole is false while bytes are missing.
func serverName(hello []byte) (name string, whole bool) {
	if len(hello) < 4 || hello[0] != 1 {
		return "", len(hello) >= 1 && hello[0] != 1
	}
	size := int(hello[1])<<16 | int(hello[2])<<8 | int(hello[3])
	whole = len(hello) >= 4+size
	body := hello[4:min(len(hello), 4+size)]
	skip := func(width int) bool {
		if len(body) < width {
			return false
		}
		n := 0
		for _, b := range body[:width] {
			n = n<<8 | int(b)
		}
		if len(body) < width+n {
			return false
		}
		body = body[width+n:]
		return true
	}
	if len(body) < 34 {
		return "", whole
	}
	body = body[34:]
	if !skip(1) || !skip(2) || !skip(1) || len(body) < 2 {
		return "", whole
	}
	body = body[2:]
	for len(body) >= 4 {
		kind, n := binary.BigEndian.Uint16(body), int(binary.BigEndian.Uint16(body[2:]))
		body = body[4:]
		if kind == 0 {
			if n > len(body) || n < 5 {
				return "", whole
			}
			length := int(binary.BigEndian.Uint16(body[3:]))
			if 5+length > n {
				return "", whole
			}
			return strings.ToLower(string(body[5 : 5+length])), true
		}
		if n > len(body) {
			return "", whole
		}
		body = body[n:]
	}
	return "", whole
}

// tlsName reads the name from the beginning of a TLS stream. With join a ClientHello in several records counts too.
// more says that further bytes can still change the answer.
func tlsName(stream []byte, join bool) (name string, more bool) {
	var hello []byte
	for records := 0; ; records++ {
		if len(stream) < 5 {
			return "", true
		}
		if stream[0] != 22 || stream[1] != 3 {
			return "", false
		}
		size := int(binary.BigEndian.Uint16(stream[3:]))
		part := stream[5:min(len(stream), 5+size)]
		hello = append(hello, part...)
		if found, whole := serverName(hello); found != "" || whole {
			return found, false
		}
		if len(stream) < 5+size {
			return "", true
		}
		if !join {
			return "", false // The rest of the message is in the next record, and this filter does not look there.
		}
		stream = stream[5+size:]
	}
}

func isTLS(b []byte) bool {
	return len(b) >= 3 && b[0] == 22 && b[1] == 3 && b[2] <= 3
}

var methods = []string{"GET ", "POST ", "HEAD ", "PUT ", "OPTIONS ", "DELETE ", "PATCH ", "CONNECT "}

func isHTTP(b []byte) bool {
	for _, method := range methods {
		if bytes.HasPrefix(b, []byte(method)) {
			return true
		}
	}
	return false
}

// httpName is the Host of a request, or the target of CONNECT.
func httpName(stream []byte) (name string, more bool) {
	head, _, whole := bytes.Cut(stream, []byte("\r\n\r\n"))
	lines := strings.Split(string(head), "\r\n")
	if target, found := strings.CutPrefix(lines[0], "CONNECT "); found {
		if target, _, found = strings.Cut(target, " "); found {
			return hostOnly(target), false
		}
	}
	for i, line := range lines {
		if i == 0 || i == len(lines)-1 && !whole {
			continue
		}
		if key, value, _ := strings.Cut(line, ":"); strings.EqualFold(strings.TrimSpace(key), "host") {
			return hostOnly(value), false
		}
	}
	return "", !whole
}

func hostOnly(value string) string {
	value = strings.ToLower(strings.TrimSpace(value))
	if at := strings.LastIndexByte(value, ':'); at > strings.LastIndexByte(value, ']') {
		value = value[:at]
	}
	return strings.Trim(value, "[].")
}

// inner finds a ClientHello later in the stream: behind the words of an open HTTP or SOCKS5 proxy.
func inner(stream []byte, join bool) string {
	for at := 1; at+5 < len(stream) && at < 2048; at++ {
		if isTLS(stream[at:]) && stream[at+5] == 1 {
			if name, _ := tlsName(stream[at:], join); name != "" {
				return name
			}
		}
	}
	return ""
}

func isSocks5(b []byte) bool {
	return len(b) >= 3 && b[0] == 5 && b[1] >= 1 && b[1] <= 4 && len(b) == 2+int(b[1])
}

// isOpenVPN knows the first packet of a client: P_CONTROL_HARD_RESET_CLIENT_V2 or V3, with key 0.
func isOpenVPN(b []byte, tcp bool) bool {
	if tcp {
		if len(b) < 16 || int(binary.BigEndian.Uint16(b)) != len(b)-2 {
			return false
		}
		b = b[2:]
	}
	return len(b) >= 14 && len(b) <= 1200 && (b[0] == 7<<3 || b[0] == 10<<3)
}

// isWireGuard knows the first message of the protocol by its fixed size and its fixed four first bytes.
func isWireGuard(b []byte) bool {
	return len(b) == 148 && b[0] == 1 && b[1] == 0 && b[2] == 0 && b[3] == 0
}

// fullyEncrypted is the published rule: nothing in the first bytes looks like text or like a known protocol, and the
// share of set bits is near one half. https://gfw.report/publications/usenixsecurity23/en/ (Ex1 to Ex5).
func fullyEncrypted(b []byte) bool {
	if len(b) == 0 {
		return false
	}
	ones := 0
	for _, x := range b {
		ones += bits.OnesCount8(x)
	}
	if average := float64(ones) / float64(len(b)); average <= 3.4 || average >= 4.6 {
		return false
	}
	printable := func(x byte) bool { return x >= 0x20 && x <= 0x7e }
	first, total, run, longest := len(b) >= 6, 0, 0, 0
	for i, x := range b {
		if printable(x) {
			total++
			run++
			longest = max(longest, run)
			continue
		}
		run = 0
		if i < 6 {
			first = false
		}
	}
	return !first && total*2 <= len(b) && longest <= 20 && !isTLS(b) && !isHTTP(b)
}

// dnsQuestion reads the name and the type of a query.
func dnsQuestion(b []byte) (name string, kind uint16, end int) {
	if len(b) < 17 || b[2]&0x80 != 0 || binary.BigEndian.Uint16(b[4:]) != 1 {
		return "", 0, 0
	}
	var labels []string
	at := 12
	for {
		if at >= len(b) {
			return "", 0, 0
		}
		n := int(b[at])
		at++
		if n == 0 {
			break
		}
		if n > 63 || at+n > len(b) {
			return "", 0, 0
		}
		labels = append(labels, strings.ToLower(string(b[at:at+n])))
		at += n
	}
	if at+4 > len(b) {
		return "", 0, 0
	}
	return strings.Join(labels, "."), binary.BigEndian.Uint16(b[at:]), at + 4
}

// dnsForged is the wrong answer: an address that has nothing to do with the name.
func dnsForged(query []byte, end int, kind uint16, address [4]byte) []byte {
	out := append([]byte(nil), query[:end]...)
	out[2], out[3] = 0x81, 0x80
	binary.BigEndian.PutUint16(out[6:], 0)
	binary.BigEndian.PutUint16(out[8:], 0)
	binary.BigEndian.PutUint16(out[10:], 0)
	if kind == 1 {
		binary.BigEndian.PutUint16(out[6:], 1)
		out = append(out, 0xc0, 12, 0, 1, 0, 1, 0, 0, 0, 60, 0, 4)
		out = append(out, address[:]...)
	}
	return out
}
