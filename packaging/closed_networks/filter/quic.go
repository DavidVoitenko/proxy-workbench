package main

// The first packet of a QUIC version 1 client is encrypted with keys that anybody can compute (RFC 9001, section 5.2).
// A filter that wants the name decrypts it, and so does this one.

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/binary"
)

var quicSalt = []byte{0x38, 0x76, 0x2c, 0xf7, 0xf5, 0x59, 0x34, 0xb3, 0x4d, 0x17, 0x9a, 0xe6, 0xa4, 0xc8, 0x0c, 0xad,
	0xcc, 0xbb, 0x7f, 0x0a}

func isQUIC(b []byte) bool {
	return len(b) >= 7 && b[0]&0xc0 == 0xc0 && binary.BigEndian.Uint32(b[1:]) == 1
}

func extract(salt, secret []byte) []byte {
	mac := hmac.New(sha256.New, salt)
	mac.Write(secret)
	return mac.Sum(nil)
}

func expandLabel(secret []byte, label string, size int) []byte {
	label = "tls13 " + label
	info := append([]byte{byte(size >> 8), byte(size), byte(len(label))}, label...)
	info = append(info, 0, 1)
	mac := hmac.New(sha256.New, secret)
	mac.Write(info)
	return mac.Sum(nil)[:size]
}

func varint(b []byte) (value uint64, rest []byte, ok bool) {
	if len(b) == 0 {
		return 0, nil, false
	}
	size := 1 << (b[0] >> 6)
	if len(b) < size {
		return 0, nil, false
	}
	value = uint64(b[0] & 0x3f)
	for _, x := range b[1:size] {
		value = value<<8 | uint64(x)
	}
	return value, b[size:], true
}

// quicCrypto decrypts one client Initial and calls add for every piece of the ClientHello in it.
func quicCrypto(datagram []byte, dcid []byte, add func(offset uint64, data []byte)) (id []byte, ok bool) {
	if !isQUIC(datagram) || datagram[0]&0x30 != 0 {
		return nil, false
	}
	rest := datagram[5:]
	n := int(rest[0])
	if n > 20 || len(rest) < 1+n+1 {
		return nil, false
	}
	id, rest = rest[1:1+n], rest[1+n:]
	if dcid == nil {
		dcid = id // The keys come from the first identifier, also for the later packets of the client.
	}
	n = int(rest[0])
	if len(rest) < 1+n {
		return id, false
	}
	rest = rest[1+n:]
	token, rest, good := varint(rest)
	if !good || uint64(len(rest)) < token {
		return id, false
	}
	size, rest, good := varint(rest[token:])
	if !good || uint64(len(rest)) < size || size < 20 {
		return id, false
	}
	secret := expandLabel(extract(quicSalt, dcid), "client in", 32)
	mask := make([]byte, 16)
	block, _ := aes.NewCipher(expandLabel(secret, "quic hp", 16))
	block.Encrypt(mask, rest[4:20])
	head := append([]byte(nil), datagram[:len(datagram)-len(rest)+4]...)
	head[0] ^= mask[0] & 0x0f
	width, at := int(head[0]&3)+1, len(head)-4
	number := uint32(0)
	for i := range width {
		head[at+i] ^= mask[1+i]
		number = number<<8 | uint32(head[at+i])
	}
	nonce := expandLabel(secret, "quic iv", 12)
	binary.BigEndian.PutUint32(nonce[8:], binary.BigEndian.Uint32(nonce[8:])^number)
	block, _ = aes.NewCipher(expandLabel(secret, "quic key", 16))
	gcm, _ := cipher.NewGCM(block)
	frames, err := gcm.Open(nil, nonce, rest[width:size], head[:at+width])
	if err != nil {
		return id, false
	}
	for len(frames) > 0 {
		kind := frames[0]
		frames = frames[1:]
		switch kind {
		case 0, 1: // PADDING, PING
		case 6: // CRYPTO
			offset, more, a := varint(frames)
			length, data, b := varint(more)
			if !a || !b || uint64(len(data)) < length {
				return id, false
			}
			add(offset, data[:length])
			frames = data[length:]
		default:
			return id, true
		}
	}
	return id, true
}
