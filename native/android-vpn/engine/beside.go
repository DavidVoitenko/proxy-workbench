// SPDX-License-Identifier: GPL-3.0-only
// Optional mixed (HTTP + SOCKS5) inbound for a TV, console or tablet on the
// same local network or phone hotspot. Off by default. Every accepted TCP
// connection enters tunnel.Tunnel with Type C.TUN so it obeys the exact same
// rules as apps on the phone (server selection, ad block, stranger guard and
// always-hide). Private, loopback, link-local and core-internal targets are
// refused. Only allowed device addresses may pass; unknown devices are closed
// immediately and reported to Java at most once per cooldown (up to 16).

package main

import (
	"bufio"
	"bytes"
	"encoding/binary"
	"encoding/json"
	"errors"
	"io"
	"math"
	"net"
	"net/http"
	"net/netip"
	"os"
	"slices"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/tunnel"
)

const (
	besideDefaultPort       = 8899
	besideMaxAsking         = 16
	besideMaxAllowed        = 32
	besideMaxPerDevice      = 32
	besideMaxConns          = 128
	besideMaxUnknownPerDev  = 4
	besideMaxUnknownConns   = 16
	besideMaxHeader         = 32 << 10
	besideMaxApkSize        = 200 << 20
	besideMaxSetupPageBytes = 30 << 10
	besideHeaderDefault     = 10 * time.Second
	besideStreamTimeout     = 5 * time.Minute
	besideAskCooldown       = 15 * time.Second
	besidePwbName           = "phone-vpn.pwb"
	besideReleasesURL       = "https://github.com/DavidVoitenko/proxy-workbench/releases/latest"
)

// Variables only for loopback tests.
var (
	besideAllowLoopback = false
	besideHeaderTimeout = besideHeaderDefault
)

var (
	errBesideTarget = errors.New("target not allowed for shared device")
	errBesideHeader = errors.New("request header too large")

	besideBlockedRanges = prefixes(private + " 0.0.0.0/8 192.0.0.0/24 198.18.0.0/15 240.0.0.0/4 ::/127 100::/64")

	// activeBeside holds the hub of the running open session, if any.
	activeBeside atomic.Pointer[besideHub]
)

type besideCommand struct {
	Action     string   `json:"action"` // start, stop, allow, revoke
	Generation int64    `json:"generation,omitempty"`
	Interface  string   `json:"interface,omitempty"`
	Index      int      `json:"index,omitempty"`
	Host       string   `json:"host,omitempty"`
	Port       int      `json:"port,omitempty"`
	Address    string   `json:"address,omitempty"`
	Allowed    []string `json:"allowed,omitempty"`
	ApkPath    string   `json:"apk_path,omitempty"`
	ApkName    string   `json:"apk_name,omitempty"`
}

type besideEvent struct {
	Kind       string   `json:"kind"` // started, stopped, ask, error
	Generation int64    `json:"generation,omitempty"`
	Host       string   `json:"host,omitempty"`
	Port       int      `json:"port,omitempty"`
	Address    string   `json:"address,omitempty"`
	Allowed    []string `json:"allowed,omitempty"`
	Code       string   `json:"code,omitempty"`
}

// validBesideHost accepts only an RFC 1918 IPv4 address (no zone, never 0.0.0.0,
// never multicast, link-local, CGNAT or IPv6). Loopback is permitted only when
// besideAllowLoopback is enabled by unit tests.
func validBesideHost(raw string) (netip.Addr, bool) {
	ip, err := netip.ParseAddr(strings.TrimSpace(raw))
	if err != nil || ip.Zone() != "" || !ip.Is4() {
		return netip.Addr{}, false
	}
	if ip.IsUnspecified() || ip.IsMulticast() || ip.IsLinkLocalUnicast() || ip.IsLinkLocalMulticast() {
		return netip.Addr{}, false
	}
	if ip.IsPrivate() {
		return ip, true
	}
	if besideAllowLoopback && ip.IsLoopback() {
		return ip, true
	}
	return netip.Addr{}, false
}

// validBesidePeer accepts only an IPv4 private peer address (or loopback when
// besideAllowLoopback is enabled in unit tests).
func validBesidePeer(addr net.Addr) (netip.Addr, uint16, bool) {
	tcp, ok := addr.(*net.TCPAddr)
	if !ok || tcp.IP == nil {
		return netip.Addr{}, 0, false
	}
	ip, ok := netip.AddrFromSlice(tcp.IP)
	if !ok {
		return netip.Addr{}, 0, false
	}
	ip = ip.Unmap().WithZone("")
	if !ip.Is4() {
		return netip.Addr{}, 0, false
	}
	if ip.IsPrivate() || besideAllowLoopback && ip.IsLoopback() {
		return ip, uint16(tcp.Port), true
	}
	return netip.Addr{}, 0, false
}

// isOwnIPv4 reports whether ip is assigned to any interface of this device
// (including mobile data or another Wi-Fi) by testing an ephemeral UDP bind
// and closing the socket at once. Works on Android without netlink access.
func isOwnIPv4(ip netip.Addr) bool {
	if !ip.Is4() {
		return false
	}
	pc, err := net.ListenUDP("udp4", &net.UDPAddr{IP: ip.AsSlice(), Port: 0})
	if err != nil {
		return false
	}
	_ = pc.Close()
	return true
}

func isBesideSelf(ip netip.Addr, host string) bool {
	return !besideAllowLoopback && (ip.String() == host || isOwnIPv4(ip))
}

func isBlockedTargetIP(ip netip.Addr) bool {
	if !ip.IsValid() || ip.Zone() != "" {
		return true
	}
	ip = ip.Unmap()
	if nat64.Contains(ip) {
		raw := ip.As16()
		ip = netip.AddrFrom4([4]byte(raw[12:]))
	}
	return ip.IsUnspecified() || ip.IsLoopback() || ip.IsMulticast() ||
		ip.IsLinkLocalUnicast() || ip.IsLinkLocalMulticast() || ip.IsPrivate() ||
		covered(besideBlockedRanges, ip)
}

var blockedTargetSuffixes = []string{
	"localhost", "local", "localdomain", "lan", "home", "internal", "corp", "invalid", "arpa",
}

func isAllDigits(s string) bool {
	if s == "" {
		return false
	}
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return false
		}
	}
	return true
}

func isHexPrefix(s string) bool {
	if !strings.HasPrefix(s, "0x") {
		return false
	}
	for i := 2; i < len(s); i++ {
		c := s[i]
		if !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')) {
			return false
		}
	}
	return true
}

func validDNSLabel(label string) bool {
	if len(label) == 0 || len(label) > 63 {
		return false
	}
	for i := 0; i < len(label); i++ {
		c := label[i]
		alphaNum := (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')
		if !alphaNum && c != '-' && c != '_' {
			return false
		}
		if (i == 0 || i == len(label)-1) && !alphaNum {
			return false
		}
	}
	return true
}

// besideTargetAllowed rejects loopback, private, link-local, multicast,
// core-internal (198.18.0.0/15), single-label, numeric/hex IP tricks and local
// domain suffixes. For literal IPs it returns host="" and the unmapped DstIP.
func besideTargetAllowed(raw string, port uint16) (host string, dstIP netip.Addr, ok bool) {
	if port == 0 {
		return "", netip.Addr{}, false
	}
	h := strings.TrimSuffix(strings.ToLower(strings.TrimSpace(raw)), ".")
	if h == "" || len(h) > 253 || strings.ContainsAny(h, "% \t\r\n/@\\") {
		return "", netip.Addr{}, false
	}
	if strings.HasPrefix(h, "[") && strings.HasSuffix(h, "]") {
		h = h[1 : len(h)-1]
	}
	if ip, err := netip.ParseAddr(h); err == nil {
		if ip.Zone() != "" || isBlockedTargetIP(ip) {
			return "", netip.Addr{}, false
		}
		return "", ip.Unmap(), true
	}
	labels := strings.Split(h, ".")
	if len(labels) < 2 {
		return "", netip.Addr{}, false
	}
	last := labels[len(labels)-1]
	if slices.Contains(blockedTargetSuffixes, last) || isAllDigits(last) || isHexPrefix(last) {
		return "", netip.Addr{}, false
	}
	for _, label := range labels {
		if !validDNSLabel(label) {
			return "", netip.Addr{}, false
		}
	}
	return h, netip.Addr{}, true
}

func fromBeside(m *C.Metadata) bool {
	if m == nil || !m.SrcIP.IsValid() {
		return false
	}
	h := activeBeside.Load()
	if h == nil {
		return false
	}
	return h.isAllowed(m.SrcIP.Unmap().String())
}

type besideHub struct {
	out       io.Writer
	writeMu   sync.Mutex
	lifecycle sync.Mutex
	hasGroup  bool
	carrier   func() int

	mu               sync.Mutex
	listener         net.Listener
	generation       int64
	link             string
	linkLost         bool
	index            int
	host             string
	port             int
	apkPath          string
	apkName          string
	apkSize          int64
	allowed          map[string]bool
	asked            map[string]time.Time
	conns            map[net.Conn]string
	perDevice        map[string]int
	unknownConns     map[net.Conn]string
	unknownPerDevice map[string]int
	udpAssocs        map[*besideUDPAssoc]string
	udpPerDevice     map[string]int
	udpMem           atomic.Int64
}

func newBesideHub(out io.Writer, hasGroup bool, carrier func() int) *besideHub {
	return &besideHub{
		out:              out,
		hasGroup:         hasGroup,
		carrier:          carrier,
		allowed:          map[string]bool{},
		asked:            map[string]time.Time{},
		conns:            map[net.Conn]string{},
		perDevice:        map[string]int{},
		unknownConns:     map[net.Conn]string{},
		unknownPerDevice: map[string]int{},
	}
}

func (h *besideHub) emit(ev besideEvent) {
	body, err := json.Marshal(ev)
	if err != nil || len(body) > math.MaxUint16 {
		return
	}
	frame := binary.BigEndian.AppendUint16([]byte{'L'}, uint16(len(body)))
	h.writeMu.Lock()
	defer h.writeMu.Unlock()
	if h.out != nil {
		_, _ = h.out.Write(append(frame, body...))
	}
}

func parseBesideJSON(body []byte, ev *besideEvent) error {
	return json.Unmarshal(body, ev)
}

func (h *besideHub) isAllowed(peer string) bool {
	h.mu.Lock()
	defer h.mu.Unlock()
	return h.allowed[peer] && h.onLinkLocked()
}

// Android may reuse the same host and guest IPs between two Java network callbacks.
func (h *besideHub) onLinkLocked() bool {
	if h.listener == nil || h.linkLost {
		return false
	}
	if besideSameLink(h.listener, h.link, h.index, h.host) {
		return true
	}
	// A later match can be a new lease. Deny all traffic until Java reopens the listener.
	h.linkLost = true
	clear(h.allowed)
	clients := make([]net.Conn, 0, len(h.conns))
	for conn := range h.conns {
		clients = append(clients, conn)
	}
	go func(generation int64) {
		for _, conn := range clients {
			_ = conn.Close()
		}
		h.emit(besideEvent{Kind: "stopped", Generation: generation, Code: "listener_lost"})
	}(h.generation)
	return false
}

func (h *besideHub) allowedListLocked() []string {
	if len(h.allowed) == 0 {
		return nil
	}
	list := make([]string, 0, len(h.allowed))
	for addr := range h.allowed {
		list = append(list, addr)
	}
	sort.Strings(list)
	return list
}

func (h *besideHub) carrierReady() bool {
	if !h.hasGroup || h.carrier == nil {
		return false
	}
	at := h.carrier()
	if at < 0 {
		return false
	}
	if !veiled.Load().lifted(at) {
		return false
	}
	if ward.Load().banned(at) {
		return false
	}
	return true
}

func (h *besideHub) handle(cmd besideCommand) {
	switch cmd.Action {
	case "start":
		h.start(cmd)
	case "stop":
		h.stop("stopped")
	case "allow":
		h.allow(cmd.Address)
	case "revoke":
		h.revoke(cmd.Address)
	}
}

func (h *besideHub) start(cmd besideCommand) {
	h.lifecycle.Lock()
	defer h.lifecycle.Unlock()
	if !h.hasGroup {
		h.emit(besideEvent{Kind: "error", Generation: cmd.Generation, Code: "no_carrier"})
		return
	}
	ip, ok := validBesideHost(cmd.Host)
	if !ok {
		h.emit(besideEvent{Kind: "error", Generation: cmd.Generation, Code: "invalid_host"})
		return
	}
	// Close any previous listener and connections cleanly before binding anew.
	h.closeListener("")

	preferred := cmd.Port
	if preferred <= 0 || preferred > 65535 {
		preferred = besideDefaultPort
	}
	ln, err := net.Listen("tcp4", net.JoinHostPort(ip.String(), strconv.Itoa(preferred)))
	if err != nil {
		ln, err = net.Listen("tcp4", net.JoinHostPort(ip.String(), "0"))
	}
	if err != nil {
		h.emit(besideEvent{Kind: "error", Generation: cmd.Generation, Code: "port_unavailable"})
		return
	}
	port := ln.Addr().(*net.TCPAddr).Port
	if !besideSameLink(ln, cmd.Interface, cmd.Index, ip.String()) {
		_ = ln.Close()
		h.emit(besideEvent{Kind: "error", Generation: cmd.Generation, Code: "port_unavailable"})
		return
	}

	var apkPath, apkName string
	var apkSize int64
	if validBesideApkName(cmd.ApkName) && cmd.ApkPath != "" {
		if info, err := os.Stat(cmd.ApkPath); err == nil && info.Mode().IsRegular() && info.Size() > 0 && info.Size() <= besideMaxApkSize {
			apkPath = cmd.ApkPath
			apkName = cmd.ApkName
			apkSize = info.Size()
		}
	}

	var initialAllowed []string
	for _, raw := range cmd.Allowed {
		if len(initialAllowed) >= besideMaxAllowed {
			break
		}
		if a, good := validBesideHost(raw); good && !isBesideSelf(a, ip.String()) {
			initialAllowed = append(initialAllowed, a.String())
		}
	}

	h.mu.Lock()
	h.listener = ln
	h.generation = cmd.Generation
	h.linkLost = false
	h.link, h.index = cmd.Interface, cmd.Index
	h.host = ip.String()
	h.port = port
	h.apkPath = apkPath
	h.apkName = apkName
	h.apkSize = apkSize
	clear(h.allowed)
	clear(h.asked)
	for _, addr := range initialAllowed {
		h.allowed[addr] = true
	}
	allowed := h.allowedListLocked()
	h.mu.Unlock()

	h.emit(besideEvent{Kind: "started", Generation: cmd.Generation, Host: ip.String(), Port: port, Allowed: allowed})
	go h.acceptLoop(ln)
}

func (h *besideHub) stop(code string) {
	h.lifecycle.Lock()
	defer h.lifecycle.Unlock()
	h.closeListener(code)
}

// A late error from a replaced listener must not tear down its successor.
func (h *besideHub) listenerLost(ln net.Listener) {
	h.lifecycle.Lock()
	defer h.lifecycle.Unlock()
	h.mu.Lock()
	current := h.listener == ln
	h.mu.Unlock()
	if current {
		h.closeListener("listener_lost")
	}
}

func (h *besideHub) closeListener(code string) {
	h.mu.Lock()
	ln, generation := h.listener, h.generation
	h.listener = nil
	h.host = ""
	h.port = 0
	h.apkPath = ""
	h.apkName = ""
	h.apkSize = 0
	clear(h.allowed)
	clear(h.asked)
	toClose := make([]net.Conn, 0, len(h.conns))
	for conn := range h.conns {
		toClose = append(toClose, conn)
	}
	clear(h.conns)
	clear(h.perDevice)
	clear(h.unknownConns)
	clear(h.unknownPerDevice)
	h.mu.Unlock()

	if ln != nil {
		_ = ln.Close()
	}
	for _, conn := range toClose {
		_ = conn.Close()
	}
	h.closeAllUDP()
	if ln != nil && code != "" {
		h.emit(besideEvent{Kind: "stopped", Generation: generation, Code: code})
	}
}

func (h *besideHub) allow(raw string) {
	ip, ok := validBesideHost(raw)
	if !ok {
		return
	}
	addr := ip.String()
	h.mu.Lock()
	listener, host := h.listener, h.host
	h.mu.Unlock()
	if listener == nil || isBesideSelf(ip, host) {
		return
	}
	h.mu.Lock()
	if h.listener != listener || len(h.allowed) >= besideMaxAllowed || !h.onLinkLocked() {
		h.mu.Unlock()
		return
	}
	h.allowed[addr] = true
	delete(h.asked, addr)
	h.mu.Unlock()
}

func (h *besideHub) revoke(raw string) {
	ip, ok := validBesideHost(raw)
	if !ok {
		return
	}
	addr := ip.String()
	h.mu.Lock()
	delete(h.allowed, addr)
	delete(h.asked, addr)
	var toClose []net.Conn
	for conn, peer := range h.conns {
		if peer == addr {
			toClose = append(toClose, conn)
			delete(h.conns, conn)
			delete(h.unknownConns, conn)
		}
	}
	delete(h.perDevice, addr)
	delete(h.unknownPerDevice, addr)
	h.mu.Unlock()

	for _, conn := range toClose {
		_ = conn.Close()
	}
	h.closePeerUDP(addr)
}

func (h *besideHub) askUnknown(conn net.Conn, peer string) {
	h.mu.Lock()
	if h.conns[conn] != peer || h.allowed[peer] || !h.onLinkLocked() {
		h.mu.Unlock()
		return
	}
	generation := h.generation
	shouldAsk := h.recordUnknownLocked(peer, time.Now())
	h.mu.Unlock()
	if shouldAsk {
		h.emit(besideEvent{Kind: "ask", Generation: generation, Address: peer})
	}
}

func (h *besideHub) recordUnknownLocked(peer string, now time.Time) bool {
	for addr, last := range h.asked {
		if now.Sub(last) >= besideAskCooldown {
			delete(h.asked, addr)
		}
	}
	if last, seen := h.asked[peer]; seen && now.Sub(last) < besideAskCooldown {
		return false
	}
	if len(h.asked) >= besideMaxAsking {
		return false
	}
	h.asked[peer] = now
	return true
}

func (h *besideHub) acceptLoop(ln net.Listener) {
	for {
		conn, err := ln.Accept()
		if err != nil {
			h.listenerLost(ln)
			return
		}
		peerIP, peerPort, ok := validBesidePeer(conn.RemoteAddr())
		if !ok {
			_ = conn.Close()
			continue
		}
		peer := peerIP.String()
		h.mu.Lock()
		same, host := h.listener == ln, h.host
		h.mu.Unlock()
		if !same || (!besideAllowLoopback && (peer == host || isOwnIPv4(peerIP))) {
			_ = conn.Close()
			continue
		}
		h.mu.Lock()
		if h.listener != ln || !h.onLinkLocked() {
			h.mu.Unlock()
			_ = conn.Close()
			continue
		}
		isAllowed := h.allowed[peer]
		if len(h.conns) >= besideMaxConns || h.perDevice[peer] >= besideMaxPerDevice {
			h.mu.Unlock()
			_ = conn.Close()
			continue
		}
		if !isAllowed && (len(h.unknownConns) >= besideMaxUnknownConns || h.unknownPerDevice[peer] >= besideMaxUnknownPerDev) {
			h.mu.Unlock()
			_ = conn.Close()
			continue
		}
		h.conns[conn] = peer
		h.perDevice[peer]++
		if !isAllowed {
			h.unknownConns[conn] = peer
			h.unknownPerDevice[peer]++
		}
		h.mu.Unlock()

		go h.serveConn(conn, peerIP, peerPort)
	}
}

func (h *besideHub) release(conn net.Conn, peer string) {
	h.mu.Lock()
	if _, tracked := h.conns[conn]; tracked {
		delete(h.conns, conn)
		if count := h.perDevice[peer] - 1; count <= 0 {
			delete(h.perDevice, peer)
		} else {
			h.perDevice[peer] = count
		}
	}
	if _, unk := h.unknownConns[conn]; unk {
		delete(h.unknownConns, conn)
		if count := h.unknownPerDevice[peer] - 1; count <= 0 {
			delete(h.unknownPerDevice, peer)
		} else {
			h.unknownPerDevice[peer] = count
		}
	}
	h.mu.Unlock()
	_ = conn.Close()
}

type limitedReader struct {
	r      io.Reader
	left   int64
	active atomic.Bool
}

func (l *limitedReader) Read(p []byte) (int, error) {
	if !l.active.Load() {
		return l.r.Read(p)
	}
	if l.left <= 0 {
		return 0, errBesideHeader
	}
	if int64(len(p)) > l.left {
		p = p[:l.left]
	}
	n, err := l.r.Read(p)
	l.left -= int64(n)
	return n, err
}

type bufferedConn struct {
	net.Conn
	r io.Reader
}

func (c *bufferedConn) Read(p []byte) (int, error) { return c.r.Read(p) }
func (c *bufferedConn) Upstream() any              { return c.Conn }
func (c *bufferedConn) WriterReplaceable() bool    { return true }
func (c *bufferedConn) ReaderReplaceable() bool {
	br, ok := c.r.(*bufio.Reader)
	return ok && br.Buffered() == 0
}

func (h *besideHub) serveConn(conn net.Conn, peerIP netip.Addr, peerPort uint16) {
	peer := peerIP.String()
	defer h.release(conn, peer)

	_ = conn.SetDeadline(time.Now().Add(besideHeaderTimeout))
	lr := &limitedReader{r: conn, left: besideMaxHeader}
	lr.active.Store(true)
	br := bufio.NewReader(lr)

	first, err := br.Peek(1)
	if err != nil {
		return
	}
	if first[0] == 0x05 {
		if !h.isAllowed(peer) {
			h.askUnknown(conn, peer)
			return
		}
		h.serveSocks5(conn, lr, br, peerIP, peerPort)
		return
	}

	req, err := http.ReadRequest(br)
	if err != nil {
		if h.isAllowed(peer) {
			httpError(conn, "400 Bad Request")
		}
		return
	}

	if req.Method != http.MethodConnect && req.URL != nil && req.URL.Scheme == "" && req.URL.Host == "" {
		h.serveLocal(conn, req, peer)
		return
	}

	if !h.isAllowed(peer) {
		h.askUnknown(conn, peer)
		return
	}
	h.serveHTTPReq(conn, lr, br, req, peerIP, peerPort)
}

func socks5Reply(conn net.Conn, code byte) {
	_, _ = conn.Write([]byte{0x05, code, 0x00, 0x01, 0, 0, 0, 0, 0, 0})
}

func (h *besideHub) serveSocks5(conn net.Conn, lr *limitedReader, br *bufio.Reader, peerIP netip.Addr, peerPort uint16) {
	var greeting [2]byte
	if _, err := io.ReadFull(br, greeting[:]); err != nil || greeting[0] != 0x05 || greeting[1] == 0 {
		return
	}
	methods := make([]byte, greeting[1])
	if _, err := io.ReadFull(br, methods); err != nil {
		return
	}
	if !slices.Contains(methods, 0x00) {
		_, _ = conn.Write([]byte{0x05, 0xFF})
		return
	}
	if _, err := conn.Write([]byte{0x05, 0x00}); err != nil {
		return
	}

	var req [4]byte
	if _, err := io.ReadFull(br, req[:]); err != nil || req[0] != 0x05 || req[2] != 0x00 {
		return
	}
	if req[1] != 0x01 && req[1] != 0x03 { // TCP CONNECT and UDP ASSOCIATE only; refuse BIND
		socks5Reply(conn, 0x07)
		return
	}

	var rawHost string
	switch req[3] {
	case 0x01: // IPv4
		var b [4]byte
		if _, err := io.ReadFull(br, b[:]); err != nil {
			return
		}
		rawHost = netip.AddrFrom4(b).String()
	case 0x03: // Domain
		size, err := br.ReadByte()
		if err != nil || size == 0 {
			return
		}
		name := make([]byte, size)
		if _, err := io.ReadFull(br, name); err != nil {
			return
		}
		rawHost = string(name)
	case 0x04: // IPv6
		var b [16]byte
		if _, err := io.ReadFull(br, b[:]); err != nil {
			return
		}
		rawHost = netip.AddrFrom16(b).String()
	default:
		socks5Reply(conn, 0x08)
		return
	}
	var portBuf [2]byte
	if _, err := io.ReadFull(br, portBuf[:]); err != nil {
		return
	}
	port := binary.BigEndian.Uint16(portBuf[:])
	if req[1] == 0x03 {
		h.serveSocks5UDP(conn, lr, br, peerIP, peerPort)
		return
	}

	host, dstIP, ok := besideTargetAllowed(rawHost, port)
	if !ok {
		socks5Reply(conn, 0x02) // connection not allowed by ruleset
		return
	}
	if !h.carrierReady() {
		socks5Reply(conn, 0x03) // network unreachable
		return
	}
	lr.active.Store(false)
	_ = conn.SetDeadline(time.Time{})
	if _, err := conn.Write([]byte{0x05, 0x00, 0x00, 0x01, 0, 0, 0, 0, 0, 0}); err != nil {
		return
	}
	meta := &C.Metadata{
		NetWork: C.TCP,
		Type:    C.TUN,
		Host:    host,
		DstIP:   dstIP,
		DstPort: port,
		SrcIP:   peerIP,
		SrcPort: peerPort,
	}
	tunnel.Tunnel.HandleTCPConn(&bufferedConn{Conn: conn, r: br}, meta)
}

func splitBesideHostPort(raw string, defaultPort uint16) (string, uint16, bool) {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return "", 0, false
	}
	if h, p, err := net.SplitHostPort(raw); err == nil {
		n, err := strconv.Atoi(p)
		if err != nil || n < 1 || n > 65535 {
			return "", 0, false
		}
		return h, uint16(n), true
	}
	if defaultPort == 0 {
		return "", 0, false
	}
	if strings.HasPrefix(raw, "[") && strings.HasSuffix(raw, "]") {
		return raw[1 : len(raw)-1], defaultPort, true
	}
	if strings.Contains(raw, ":") {
		return "", 0, false
	}
	return raw, defaultPort, true
}

func httpError(conn net.Conn, status string) {
	_, _ = io.WriteString(conn, "HTTP/1.1 "+status+"\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
}

func (h *besideHub) serveHTTPReq(conn net.Conn, lr *limitedReader, br *bufio.Reader, req *http.Request, peerIP netip.Addr, peerPort uint16) {
	if req.Method == http.MethodConnect {
		rawHost, port, ok := splitBesideHostPort(req.Host, 0)
		if !ok {
			httpError(conn, "400 Bad Request")
			return
		}
		host, dstIP, ok := besideTargetAllowed(rawHost, port)
		if !ok {
			httpError(conn, "403 Forbidden")
			return
		}
		if !h.carrierReady() {
			httpError(conn, "503 Service Unavailable")
			return
		}
		lr.active.Store(false)
		_ = conn.SetDeadline(time.Time{})
		if _, err := io.WriteString(conn, "HTTP/1.1 200 Connection Established\r\n\r\n"); err != nil {
			return
		}
		meta := &C.Metadata{
			NetWork: C.TCP,
			Type:    C.TUN,
			Host:    host,
			DstIP:   dstIP,
			DstPort: port,
			SrcIP:   peerIP,
			SrcPort: peerPort,
		}
		tunnel.Tunnel.HandleTCPConn(&bufferedConn{Conn: conn, r: br}, meta)
		return
	}

	if req.URL == nil || !strings.EqualFold(req.URL.Scheme, "http") || req.URL.Host == "" {
		httpError(conn, "400 Bad Request")
		return
	}
	rawHost, port, ok := splitBesideHostPort(req.URL.Host, 80)
	if !ok {
		httpError(conn, "400 Bad Request")
		return
	}
	host, dstIP, ok := besideTargetAllowed(rawHost, port)
	if !ok {
		httpError(conn, "403 Forbidden")
		return
	}
	if !h.carrierReady() {
		httpError(conn, "503 Service Unavailable")
		return
	}

	skip := map[string]bool{
		"host":                true,
		"connection":          true,
		"proxy-connection":    true,
		"proxy-authorization": true,
		"keep-alive":          true,
		"te":                  true,
		"trailer":             true,
		"trailers":            true,
		"upgrade":             true,
	}
	for _, value := range req.Header.Values("Connection") {
		for _, item := range strings.Split(value, ",") {
			if name := strings.ToLower(strings.TrimSpace(item)); name != "" {
				skip[name] = true
			}
		}
	}

	target := req.URL.RequestURI()
	if target == "" {
		target = "/"
	}
	hostHeader := req.URL.Host
	var head bytes.Buffer
	head.WriteString(req.Method)
	head.WriteByte(' ')
	head.WriteString(target)
	head.WriteString(" HTTP/1.1\r\nHost: ")
	head.WriteString(hostHeader)
	head.WriteString("\r\nConnection: close\r\n")
	if slices.Contains(req.TransferEncoding, "chunked") { // ReadRequest has taken this line away, and the body follows as it came
		head.WriteString("Transfer-Encoding: chunked\r\n")
	}
	for name, values := range req.Header {
		if skip[strings.ToLower(name)] {
			continue
		}
		for _, value := range values {
			head.WriteString(name)
			head.WriteString(": ")
			head.WriteString(value)
			head.WriteString("\r\n")
		}
	}
	head.WriteString("\r\n")

	lr.active.Store(false)
	_ = conn.SetDeadline(time.Time{})
	meta := &C.Metadata{
		NetWork: C.TCP,
		Type:    C.TUN,
		Host:    host,
		DstIP:   dstIP,
		DstPort: port,
		SrcIP:   peerIP,
		SrcPort: peerPort,
	}
	tunnel.Tunnel.HandleTCPConn(&bufferedConn{Conn: conn, r: io.MultiReader(bytes.NewReader(head.Bytes()), br)}, meta)
}

func validBesideApkName(name string) bool {
	if len(name) < 5 || len(name) > 104 || !strings.HasSuffix(name, ".apk") || strings.Contains(name, "..") {
		return false
	}
	for i := 0; i < len(name); i++ {
		c := name[i]
		ok := (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-'
		if !ok {
			return false
		}
	}
	return true
}

func (h *besideHub) serveLocal(conn net.Conn, req *http.Request, peer string) {
	h.mu.Lock()
	host, port := h.host, h.port
	apkPath, apkName, apkSize := h.apkPath, h.apkName, h.apkSize
	isAllowed := h.allowed[peer] && h.onLinkLocked()
	h.mu.Unlock()

	if host == "" || port <= 0 {
		return
	}
	expectedHost := net.JoinHostPort(host, strconv.Itoa(port))
	headOnly := req.Method == http.MethodHead
	if (!headOnly && req.Method != http.MethodGet) || !strings.EqualFold(strings.TrimSpace(req.Host), expectedHost) {
		if isAllowed {
			httpError(conn, "400 Bad Request")
		}
		return
	}

	path := req.URL.Path
	query := req.URL.Query()
	lang := besideLang(query.Get("lang"), req.Header.Get("Accept-Language"))

	switch {
	case path == "/" || path == "/index.html":
		body := besidePageHTML(host, port, apkName, apkSize, req.Header.Get("User-Agent"), lang, query.Get("device"))
		writeLocal(conn, "200 OK", "text/html; charset=utf-8", body,
			"Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'\r\n", headOnly)
	case path == "/proxy.pac":
		body := []byte(besidePacBody(host, port))
		writeLocal(conn, "200 OK", "application/x-ns-proxy-autoconfig; charset=utf-8", body, "", headOnly)
	case path == "/"+besidePwbName:
		body := besidePwbBody(host, port, lang, h.carrierHasUDP())
		writeLocal(conn, "200 OK", "application/octet-stream", body,
			"Content-Disposition: attachment; filename=\""+besidePwbName+"\"\r\n", headOnly)
	case apkName != "" && path == "/"+apkName:
		serveLocalApk(conn, req, apkPath, apkName, apkSize, headOnly)
	default:
		writeLocal(conn, "404 Not Found", "text/plain; charset=utf-8", nil, "", headOnly)
	}
}

func writeLocal(conn net.Conn, status, contentType string, body []byte, extra string, headOnly bool) {
	var hdr strings.Builder
	hdr.WriteString("HTTP/1.1 ")
	hdr.WriteString(status)
	hdr.WriteString("\r\nContent-Type: ")
	hdr.WriteString(contentType)
	hdr.WriteString("\r\nContent-Length: ")
	hdr.WriteString(strconv.Itoa(len(body)))
	hdr.WriteString("\r\n")
	hdr.WriteString(extra)
	hdr.WriteString("Cache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n")
	_, _ = io.WriteString(conn, hdr.String())
	if !headOnly && len(body) > 0 {
		_, _ = conn.Write(body)
	}
}

func serveLocalApk(conn net.Conn, req *http.Request, apkPath, apkName string, apkSize int64, headOnly bool) {
	file, err := os.Open(apkPath)
	if err != nil {
		writeLocal(conn, "404 Not Found", "text/plain; charset=utf-8", nil, "", headOnly)
		return
	}
	defer file.Close()
	info, err := file.Stat()
	if err != nil || !info.Mode().IsRegular() || info.Size() <= 0 {
		writeLocal(conn, "404 Not Found", "text/plain; charset=utf-8", nil, "", headOnly)
		return
	}
	size := info.Size()
	if apkSize > 0 && size != apkSize {
		writeLocal(conn, "404 Not Found", "text/plain; charset=utf-8", nil, "", headOnly)
		return
	}
	var start, end int64
	end = size - 1
	status := "200 OK"
	rangeHdr := ""
	if r := strings.TrimSpace(req.Header.Get("Range")); strings.HasPrefix(strings.ToLower(r), "bytes=") {
		spec := strings.TrimSpace(r[6:])
		if !strings.Contains(spec, ",") {
			if fromStr, toStr, ok := strings.Cut(spec, "-"); ok && fromStr != "" {
				from, ferr := strconv.ParseInt(fromStr, 10, 64)
				if ferr == nil && from >= 0 && from < size {
					to := size - 1
					if toStr != "" {
						if parsed, terr := strconv.ParseInt(toStr, 10, 64); terr == nil && parsed >= from && parsed < size {
							to = parsed
						} else if terr != nil || parsed < from {
							to = -1
						}
					}
					if to >= from {
						start, end = from, to
						if start > 0 || end < size-1 {
							status = "206 Partial Content"
							rangeHdr = "Content-Range: bytes " + strconv.FormatInt(start, 10) + "-" + strconv.FormatInt(end, 10) + "/" + strconv.FormatInt(size, 10) + "\r\n"
						}
					}
				}
			}
		}
	}
	length := end - start + 1
	var hdr strings.Builder
	hdr.WriteString("HTTP/1.1 ")
	hdr.WriteString(status)
	hdr.WriteString("\r\nContent-Type: application/vnd.android.package-archive\r\nContent-Length: ")
	hdr.WriteString(strconv.FormatInt(length, 10))
	hdr.WriteString("\r\nAccept-Ranges: bytes\r\n")
	hdr.WriteString(rangeHdr)
	hdr.WriteString("Content-Disposition: attachment; filename=\"")
	hdr.WriteString(apkName)
	hdr.WriteString("\"\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nX-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n")
	_ = conn.SetDeadline(time.Now().Add(besideStreamTimeout))
	if _, err := io.WriteString(conn, hdr.String()); err != nil || headOnly {
		return
	}
	if start > 0 {
		if _, err := file.Seek(start, io.SeekStart); err != nil {
			return
		}
	}
	_, _ = io.CopyN(conn, file, length)
}
