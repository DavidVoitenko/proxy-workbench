// SPDX-License-Identifier: GPL-3.0-only
// RFC 1928 SOCKS5 UDP ASSOCIATE relay for shared devices on the local network.
// Every datagram passes the same rules as TCP (allowed device, target blocklist,
// DNS port 53 refusal, veiled and ward checks) and enters tunnel.Tunnel with
// Type C.TUN so nothing leaves past the selected server.

package main

import (
	"bufio"
	"encoding/binary"
	"net"
	"net/netip"
	"strconv"
	"sync"
	"sync/atomic"
	"time"

	N "github.com/metacubex/mihomo/common/net"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/tunnel"
	"github.com/metacubex/mihomo/tunnel/statistic"
)

const (
	besideMaxUDPAssocsPerDevice = 16
	besideMaxUDPAssocs          = 64
	besideUDPHeaderReserve      = 512
)

// Variables only for loopback tests.
var (
	besideMaxUDPDatagram               = 4096
	besideMaxUDPTargetsPerDevice       = 64
	besideUDPIdleTimeout               = 2 * time.Minute
	besideMaxUDPMemory           int64 = 4 << 20
)

var besideUDPAssocSeq atomic.Uint64

// carrierHasUDP reports whether the active sharing server can carry UDP right
// now under the same veiled and ward gates as TCP.
func (h *besideHub) carrierHasUDP() bool {
	if !h.carrierReady() {
		return false
	}
	at := h.carrier()
	if at < 0 {
		return false
	}
	proxies := tunnel.Proxies()
	if proxies == nil {
		return false
	}
	group := proxies[autoGroup]
	if group == nil || !group.SupportUDP() {
		return false
	}
	node := proxies["n"+strconv.Itoa(at)]
	if node == nil || !node.SupportUDP() {
		return false
	}
	if dialerName := node.ProxyInfo().DialerProxy; dialerName != "" {
		first := proxies[dialerName]
		if first == nil {
			return false
		}
		if node.Type() == C.WireGuard && !first.SupportUDP() {
			return false
		}
	}
	return true
}

func (h *besideHub) reserveUDPMem(n int64) bool {
	if n <= 0 {
		return true
	}
	for {
		cur := h.udpMem.Load()
		if cur+n > besideMaxUDPMemory {
			return false
		}
		if h.udpMem.CompareAndSwap(cur, cur+n) {
			return true
		}
	}
}

func (h *besideHub) releaseUDPMem(n int64) {
	if n <= 0 {
		return
	}
	h.udpMem.Add(-n)
}

func (h *besideHub) udpAssocCount() int {
	h.mu.Lock()
	defer h.mu.Unlock()
	return len(h.udpAssocs)
}

type besideUDPAssoc struct {
	hub        *besideHub
	id         uint64
	inName     string
	peerIP     netip.Addr
	peer       string
	conn       net.Conn
	pc         net.PacketConn
	bufMem     int64
	lastActive atomic.Int64
	closed     atomic.Bool
	closeOnce  sync.Once
	targets    map[string]time.Time // guarded by hub.mu
}

func (a *besideUDPAssoc) touch() {
	a.lastActive.Store(time.Now().UnixNano())
}

func closeBesideUDPTrackers(inName string) {
	statistic.DefaultManager.Range(func(c statistic.Tracker) bool {
		info := c.Info()
		if info != nil && info.Metadata != nil && info.Metadata.InName == inName {
			_ = c.Close()
		}
		return true
	})
}

func (a *besideUDPAssoc) close() {
	a.closeOnce.Do(func() {
		a.closed.Store(true)
		_ = a.pc.Close()
		_ = a.conn.Close()

		var keys []string
		a.hub.mu.Lock()
		if _, tracked := a.hub.udpAssocs[a]; tracked {
			delete(a.hub.udpAssocs, a)
			if count := a.hub.udpPerDevice[a.peer] - 1; count <= 0 {
				delete(a.hub.udpPerDevice, a.peer)
			} else {
				a.hub.udpPerDevice[a.peer] = count
			}
		}
		if len(a.targets) > 0 {
			keys = make([]string, 0, len(a.targets))
			for k := range a.targets {
				keys = append(keys, k)
			}
			clear(a.targets)
		}
		a.hub.mu.Unlock()

		a.hub.releaseUDPMem(a.bufMem)
		closeBesideUDPTrackers(a.inName)
		if nt := tunnel.NatTable(); nt != nil {
			for _, k := range keys {
				nt.Delete(a.inName + "|" + k)
			}
		}
	})
}

func (h *besideHub) closeAllUDP() {
	h.mu.Lock()
	list := make([]*besideUDPAssoc, 0, len(h.udpAssocs))
	for a := range h.udpAssocs {
		list = append(list, a)
	}
	h.mu.Unlock()
	for _, a := range list {
		a.close()
	}
}

func (h *besideHub) closePeerUDP(peer string) {
	h.mu.Lock()
	var list []*besideUDPAssoc
	for a, owner := range h.udpAssocs {
		if owner == peer {
			list = append(list, a)
		}
	}
	h.mu.Unlock()
	for _, a := range list {
		a.close()
	}
}

func (h *besideHub) allowUDPTarget(a *besideUDPAssoc, targetKey string, now time.Time) bool {
	var expired []string
	h.mu.Lock()
	if a.closed.Load() || h.listener == nil || !h.allowed[a.peer] || !h.onLinkLocked() {
		h.mu.Unlock()
		return false
	}
	if _, ok := a.targets[targetKey]; ok {
		a.targets[targetKey] = now
		h.mu.Unlock()
		return true
	}
	distinct := map[string]struct{}{}
	for other, owner := range h.udpAssocs {
		if owner != a.peer {
			continue
		}
		for k, ts := range other.targets {
			if now.Sub(ts) >= besideUDPIdleTimeout {
				delete(other.targets, k)
				expired = append(expired, other.inName+"|"+k)
				continue
			}
			distinct[k] = struct{}{}
		}
	}
	allowed := len(distinct) < besideMaxUDPTargetsPerDevice
	if allowed {
		a.targets[targetKey] = now
	}
	h.mu.Unlock()

	if len(expired) > 0 {
		if nt := tunnel.NatTable(); nt != nil {
			for _, natKey := range expired {
				nt.Delete(natKey)
			}
		}
	}
	return allowed
}

func (h *besideHub) serveSocks5UDP(conn net.Conn, lr *limitedReader, br *bufio.Reader, peerIP netip.Addr, _ uint16) {
	if !h.carrierReady() {
		socks5Reply(conn, 0x03) // network unreachable
		return
	}
	if !h.carrierHasUDP() {
		socks5Reply(conn, 0x07) // command not supported
		return
	}

	peer := peerIP.String()
	h.mu.Lock()
	bindHost := h.host
	ok := h.listener != nil && h.allowed[peer] && h.onLinkLocked() &&
		len(h.udpAssocs) < besideMaxUDPAssocs &&
		h.udpPerDevice[peer] < besideMaxUDPAssocsPerDevice
	h.mu.Unlock()
	if !ok || bindHost == "" {
		socks5Reply(conn, 0x01)
		return
	}

	bufSize := int64(besideMaxUDPDatagram + besideUDPHeaderReserve)
	if !h.reserveUDPMem(bufSize) {
		socks5Reply(conn, 0x01)
		return
	}

	pc, err := net.ListenPacket("udp4", net.JoinHostPort(bindHost, "0"))
	if err != nil {
		h.releaseUDPMem(bufSize)
		socks5Reply(conn, 0x01)
		return
	}
	udpAddr, ok := pc.LocalAddr().(*net.UDPAddr)
	if !ok || udpAddr.IP == nil {
		_ = pc.Close()
		h.releaseUDPMem(bufSize)
		socks5Reply(conn, 0x01)
		return
	}
	ip4 := udpAddr.IP.To4()
	if ip4 == nil {
		_ = pc.Close()
		h.releaseUDPMem(bufSize)
		socks5Reply(conn, 0x01)
		return
	}
	udpPort := uint16(udpAddr.Port)

	id := besideUDPAssocSeq.Add(1)
	assoc := &besideUDPAssoc{
		hub:     h,
		id:      id,
		inName:  "beside-udp-" + strconv.FormatUint(id, 10),
		peerIP:  peerIP,
		peer:    peer,
		conn:    conn,
		pc:      pc,
		bufMem:  bufSize,
		targets: map[string]time.Time{},
	}
	assoc.touch()

	h.mu.Lock()
	if h.listener == nil || !h.allowed[peer] || !h.onLinkLocked() ||
		len(h.udpAssocs) >= besideMaxUDPAssocs ||
		h.udpPerDevice[peer] >= besideMaxUDPAssocsPerDevice {
		h.mu.Unlock()
		_ = pc.Close()
		h.releaseUDPMem(bufSize)
		socks5Reply(conn, 0x01)
		return
	}
	if h.udpAssocs == nil {
		h.udpAssocs = map[*besideUDPAssoc]string{}
	}
	if h.udpPerDevice == nil {
		h.udpPerDevice = map[string]int{}
	}
	h.udpAssocs[assoc] = peer
	h.udpPerDevice[peer]++
	h.mu.Unlock()
	defer assoc.close()

	lr.active.Store(false)
	_ = conn.SetDeadline(time.Time{})

	reply := [10]byte{
		0x05, 0x00, 0x00, 0x01,
		ip4[0], ip4[1], ip4[2], ip4[3],
		byte(udpPort >> 8), byte(udpPort),
	}
	if _, err := conn.Write(reply[:]); err != nil {
		return
	}

	// RFC 1928: end the UDP association as soon as the TCP control connection closes.
	go func() {
		var b [1]byte
		_, _ = br.Read(b[:])
		assoc.close()
	}()

	assoc.readLoop()
}

func (a *besideUDPAssoc) readLoop() {
	readBuf := make([]byte, int(a.bufMem))
	for {
		if a.closed.Load() {
			return
		}
		idleTimeout := besideUDPIdleTimeout
		elapsed := time.Since(time.Unix(0, a.lastActive.Load()))
		wait := idleTimeout - elapsed
		if wait <= 0 {
			return
		}
		_ = a.pc.SetReadDeadline(time.Now().Add(wait))
		n, fromAddr, err := a.pc.ReadFrom(readBuf)
		if err != nil {
			if ne, ok := err.(net.Error); ok && ne.Timeout() {
				if time.Since(time.Unix(0, a.lastActive.Load())) >= besideUDPIdleTimeout {
					return
				}
				continue
			}
			return
		}

		udpFrom, ok := fromAddr.(*net.UDPAddr)
		if !ok || udpFrom.IP == nil {
			continue
		}
		fromIP, ok := netip.AddrFromSlice(udpFrom.IP)
		if !ok {
			continue
		}
		fromIP = fromIP.Unmap().WithZone("")
		if !fromIP.Is4() || fromIP != a.peerIP {
			continue
		}

		if !a.hub.isAllowed(a.peer) {
			return
		}
		if !a.hub.carrierHasUDP() {
			continue
		}
		// Reject potentially truncated datagrams.
		if n >= len(readBuf) {
			continue
		}

		rawHost, port, payload, ok := parseSocks5UDPDatagram(readBuf[:n])
		if !ok || len(payload) > besideMaxUDPDatagram {
			continue
		}
		// Refuse plaintext DNS over the UDP relay so queries cannot leak past the core.
		if port == 53 {
			continue
		}
		host, dstIP, ok := besideTargetAllowed(rawHost, port)
		if !ok {
			continue
		}

		targetKey := strconv.Itoa(int(port))
		if host != "" {
			targetKey = host + ":" + targetKey
		} else {
			targetKey = dstIP.String() + ":" + targetKey
		}
		now := time.Now()
		if !a.hub.allowUDPTarget(a, targetKey, now) {
			continue
		}
		a.touch()

		meta := &C.Metadata{
			NetWork:    C.UDP,
			Type:       C.TUN,
			InName:     a.inName,
			Host:       host,
			DstIP:      dstIP,
			DstPort:    port,
			SrcIP:      a.peerIP,
			SrcPort:    uint16(udpFrom.Port),
			RawSrcAddr: udpFrom,
		}
		if !besideUDPPrepareRoute(meta) {
			continue
		}

		mem := int64(len(payload))
		if !a.hub.reserveUDPMem(mem) {
			continue
		}
		data := make([]byte, len(payload))
		copy(data, payload)
		natKey := a.inName + "|" + targetKey
		pkt := &besideUDPPacket{
			assoc:        a,
			clientAddr:   udpFrom,
			localAddr:    N.NewCustomAddr("beside-udp", natKey, udpFrom),
			payload:      data,
			mem:          mem,
			fallbackIP:   dstIP,
			fallbackPort: port,
		}
		tunnel.Tunnel.HandleUDPPacket(pkt, meta)
	}
}

func parseSocks5UDPDatagram(raw []byte) (host string, port uint16, payload []byte, ok bool) {
	if len(raw) < 10 || raw[0] != 0x00 || raw[1] != 0x00 || raw[2] != 0x00 {
		return "", 0, nil, false
	}
	var off int
	switch raw[3] {
	case 0x01: // IPv4
		if len(raw) < 10 {
			return "", 0, nil, false
		}
		host = netip.AddrFrom4([4]byte(raw[4:8])).String()
		port = binary.BigEndian.Uint16(raw[8:10])
		off = 10
	case 0x03: // Domain
		dlen := int(raw[4])
		if dlen == 0 || len(raw) < 5+dlen+2 {
			return "", 0, nil, false
		}
		host = string(raw[5 : 5+dlen])
		port = binary.BigEndian.Uint16(raw[5+dlen : 7+dlen])
		off = 7 + dlen
	case 0x04: // IPv6
		if len(raw) < 22 {
			return "", 0, nil, false
		}
		host = netip.AddrFrom16([16]byte(raw[4:20])).String()
		port = binary.BigEndian.Uint16(raw[20:22])
		off = 22
	default:
		return "", 0, nil, false
	}
	return host, port, raw[off:], true
}

// besideUDPPrepareRoute guarantees shared-device UDP never leaves past the
// server even when the phone itself is in split mode (Everything=false).
func besideUDPPrepareRoute(meta *C.Metadata) bool {
	rules := tunnel.Rules()
	if len(rules) == 0 {
		return false
	}
	last := rules[len(rules)-1].Adapter()
	if last != openDirect && last != "DIRECT" {
		return true
	}
	for _, rule := range rules {
		matched, adapter := rule.Match(meta, C.RuleMatchHelper{})
		if !matched {
			continue
		}
		if adapter == "REJECT" {
			return false
		}
		if adapter == autoGroup {
			return true
		}
		// Would fall through to openDirect or DIRECT; force through the server.
		meta.SpecialProxy = autoGroup
		return true
	}
	meta.SpecialProxy = autoGroup
	return true
}

type besideUDPPacket struct {
	assoc        *besideUDPAssoc
	clientAddr   *net.UDPAddr
	localAddr    net.Addr
	payload      []byte
	mem          int64
	dropOnce     sync.Once
	fallbackIP   netip.Addr
	fallbackPort uint16
}

func (p *besideUDPPacket) Data() []byte        { return p.payload }
func (p *besideUDPPacket) LocalAddr() net.Addr { return p.localAddr }
func (p *besideUDPPacket) InAddr() net.Addr    { return p.assoc.pc.LocalAddr() }

func (p *besideUDPPacket) Drop() {
	p.dropOnce.Do(func() {
		p.payload = nil
		p.assoc.hub.releaseUDPMem(p.mem)
	})
}

func (p *besideUDPPacket) WriteBack(b []byte, addr net.Addr) (int, error) {
	if p.assoc.closed.Load() || !p.assoc.hub.isAllowed(p.assoc.peer) || !p.assoc.hub.carrierHasUDP() {
		return 0, net.ErrClosed
	}
	if len(b) > besideMaxUDPDatagram {
		return 0, nil
	}
	encoded := encodeBesideUDPResponse(addr, p.fallbackIP, p.fallbackPort, b)
	if _, err := p.assoc.pc.WriteTo(encoded, p.clientAddr); err != nil {
		return 0, err
	}
	p.assoc.touch()
	return len(b), nil
}

func encodeBesideUDPResponse(addr net.Addr, fallbackIP netip.Addr, fallbackPort uint16, payload []byte) []byte {
	var hdr []byte
	if u, ok := addr.(*net.UDPAddr); ok && u != nil && u.IP != nil {
		if ip4 := u.IP.To4(); ip4 != nil && !ip4.IsUnspecified() {
			hdr = make([]byte, 10, 10+len(payload))
			hdr[3] = 0x01
			copy(hdr[4:8], ip4)
			binary.BigEndian.PutUint16(hdr[8:10], uint16(u.Port))
		} else if ip16 := u.IP.To16(); ip16 != nil && !ip16.IsUnspecified() {
			hdr = make([]byte, 22, 22+len(payload))
			hdr[3] = 0x04
			copy(hdr[4:20], ip16)
			binary.BigEndian.PutUint16(hdr[20:22], uint16(u.Port))
		}
	}
	if hdr == nil && fallbackIP.IsValid() {
		ip := fallbackIP.Unmap()
		if ip.Is4() {
			ip4 := ip.As4()
			hdr = make([]byte, 10, 10+len(payload))
			hdr[3] = 0x01
			copy(hdr[4:8], ip4[:])
			binary.BigEndian.PutUint16(hdr[8:10], fallbackPort)
		} else if ip.Is6() {
			ip16 := ip.As16()
			hdr = make([]byte, 22, 22+len(payload))
			hdr[3] = 0x04
			copy(hdr[4:20], ip16[:])
			binary.BigEndian.PutUint16(hdr[20:22], fallbackPort)
		}
	}
	if hdr == nil {
		hdr = make([]byte, 10, 10+len(payload))
		hdr[3] = 0x01
	}
	return append(hdr, payload...)
}
