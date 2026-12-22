package main

// Reading and writing of IPv4 packets. The laboratory has no IPv6: the person's machine gets none.

import (
	"encoding/binary"
	"net/netip"
)

const (
	protoICMP = 1
	protoTCP  = 6
	protoUDP  = 17

	flagFIN = 1
	flagSYN = 2
	flagRST = 4
	flagPSH = 8
	flagACK = 16
	flagURG = 32
)

type packet struct {
	raw      []byte
	src, dst netip.Addr
	proto    byte
	ttl      byte
	sport    uint16
	dport    uint16
	flags    byte
	seq, ack uint32
	payload  []byte
	urgent   int // the place of the urgent byte in the payload plus one, or 0
}

func parse(raw []byte) (p packet, ok bool) {
	if len(raw) < 20 || raw[0]>>4 != 4 {
		return p, false
	}
	head, total := int(raw[0]&15)*4, int(binary.BigEndian.Uint16(raw[2:]))
	if head < 20 || total < head || total > len(raw) {
		return p, false
	}
	p = packet{raw: raw[:total], ttl: raw[8], proto: raw[9],
		src: netip.AddrFrom4([4]byte(raw[12:16])), dst: netip.AddrFrom4([4]byte(raw[16:20]))}
	if binary.BigEndian.Uint16(raw[6:])&0x3fff != 0 {
		return p, true // A fragment. Its ports are unknown, and `sport` stays 0.
	}
	body := p.raw[head:]
	switch p.proto {
	case protoTCP:
		if len(body) < 20 {
			return p, false
		}
		offset := int(body[12]>>4) * 4
		if offset < 20 || offset > len(body) {
			return p, false
		}
		p.sport, p.dport = binary.BigEndian.Uint16(body), binary.BigEndian.Uint16(body[2:])
		p.seq, p.ack = binary.BigEndian.Uint32(body[4:]), binary.BigEndian.Uint32(body[8:])
		p.flags, p.payload = body[13]&31, body[offset:]
		if at := int(binary.BigEndian.Uint16(body[18:])); body[13]&flagURG != 0 && at <= len(p.payload) {
			p.urgent = at
		}
	case protoUDP:
		if len(body) < 8 {
			return p, false
		}
		p.sport, p.dport = binary.BigEndian.Uint16(body), binary.BigEndian.Uint16(body[2:])
		p.payload = body[8:]
	}
	return p, true
}

func sum(data []byte, start uint32) uint16 {
	for ; len(data) > 1; data = data[2:] {
		start += uint32(binary.BigEndian.Uint16(data))
	}
	if len(data) == 1 {
		start += uint32(data[0]) << 8
	}
	for start > 0xffff {
		start = start>>16 + start&0xffff
	}
	return ^uint16(start)
}

func build(proto byte, src, dst netip.Addr, segment []byte, check int) []byte {
	out := make([]byte, 20+len(segment))
	out[0], out[8], out[9] = 0x45, 64, proto
	binary.BigEndian.PutUint16(out[2:], uint16(len(out)))
	a, b := src.As4(), dst.As4()
	copy(out[12:], a[:])
	copy(out[16:], b[:])
	binary.BigEndian.PutUint16(out[10:], sum(out[:20], 0))
	copy(out[20:], segment)
	var pseudo uint32
	for i := 12; i < 20; i += 2 {
		pseudo += uint32(binary.BigEndian.Uint16(out[i:]))
	}
	pseudo += uint32(proto) + uint32(len(segment))
	binary.BigEndian.PutUint16(out[20+check:], sum(out[20:], pseudo))
	return out
}

func tcpPacket(src, dst netip.Addr, sport, dport uint16, seq, ack uint32, flags byte, payload []byte) []byte {
	segment := make([]byte, 20+len(payload))
	binary.BigEndian.PutUint16(segment, sport)
	binary.BigEndian.PutUint16(segment[2:], dport)
	binary.BigEndian.PutUint32(segment[4:], seq)
	binary.BigEndian.PutUint32(segment[8:], ack)
	segment[12], segment[13] = 5<<4, flags
	binary.BigEndian.PutUint16(segment[14:], 65535)
	copy(segment[20:], payload)
	return build(protoTCP, src, dst, segment, 16)
}

func udpPacket(src, dst netip.Addr, sport, dport uint16, payload []byte) []byte {
	segment := make([]byte, 8+len(payload))
	binary.BigEndian.PutUint16(segment, sport)
	binary.BigEndian.PutUint16(segment[2:], dport)
	binary.BigEndian.PutUint16(segment[4:], uint16(len(segment)))
	copy(segment[8:], payload)
	return build(protoUDP, src, dst, segment, 6)
}
