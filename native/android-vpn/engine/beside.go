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
	"html"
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
	Action  string   `json:"action"` // start, stop, allow, revoke
	Host    string   `json:"host,omitempty"`
	Port    int      `json:"port,omitempty"`
	Address string   `json:"address,omitempty"`
	Allowed []string `json:"allowed,omitempty"`
	ApkPath string   `json:"apk_path,omitempty"`
	ApkName string   `json:"apk_name,omitempty"`
}

type besideEvent struct {
	Kind    string   `json:"kind"` // started, stopped, ask, error
	Host    string   `json:"host,omitempty"`
	Port    int      `json:"port,omitempty"`
	Address string   `json:"address,omitempty"`
	Allowed []string `json:"allowed,omitempty"`
	Code    string   `json:"code,omitempty"`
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
	out      io.Writer
	writeMu  sync.Mutex
	hasGroup bool
	carrier  func() int

	mu               sync.Mutex
	listener         net.Listener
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
	return h.listener != nil && h.allowed[peer]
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
	if !h.hasGroup {
		h.emit(besideEvent{Kind: "error", Code: "no_carrier"})
		return
	}
	ip, ok := validBesideHost(cmd.Host)
	if !ok {
		h.emit(besideEvent{Kind: "error", Code: "invalid_host"})
		return
	}
	// Close any previous listener and connections cleanly before binding anew.
	h.stop("")

	preferred := cmd.Port
	if preferred <= 0 || preferred > 65535 {
		preferred = besideDefaultPort
	}
	ln, err := net.Listen("tcp4", net.JoinHostPort(ip.String(), strconv.Itoa(preferred)))
	if err != nil {
		ln, err = net.Listen("tcp4", net.JoinHostPort(ip.String(), "0"))
	}
	if err != nil {
		h.emit(besideEvent{Kind: "error", Code: "port_unavailable"})
		return
	}
	port := ln.Addr().(*net.TCPAddr).Port

	var apkPath, apkName string
	var apkSize int64
	if validBesideApkName(cmd.ApkName) && cmd.ApkPath != "" {
		if info, err := os.Stat(cmd.ApkPath); err == nil && info.Mode().IsRegular() && info.Size() > 0 && info.Size() <= besideMaxApkSize {
			apkPath = cmd.ApkPath
			apkName = cmd.ApkName
			apkSize = info.Size()
		}
	}

	h.mu.Lock()
	h.listener = ln
	h.host = ip.String()
	h.port = port
	h.apkPath = apkPath
	h.apkName = apkName
	h.apkSize = apkSize
	clear(h.allowed)
	clear(h.asked)
	for _, raw := range cmd.Allowed {
		if a, good := validBesideHost(raw); good && (besideAllowLoopback || a.String() != ip.String()) {
			h.allowed[a.String()] = true
		}
	}
	allowed := h.allowedListLocked()
	h.mu.Unlock()

	h.emit(besideEvent{Kind: "started", Host: ip.String(), Port: port, Allowed: allowed})
	go h.acceptLoop(ln)
}

func (h *besideHub) stop(code string) {
	h.mu.Lock()
	ln := h.listener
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
	if ln != nil && code != "" {
		h.emit(besideEvent{Kind: "stopped", Code: code})
	}
}

func (h *besideHub) allow(raw string) {
	ip, ok := validBesideHost(raw)
	if !ok {
		return
	}
	addr := ip.String()
	h.mu.Lock()
	if h.listener == nil || (!besideAllowLoopback && addr == h.host) {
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
}

func (h *besideHub) askUnknown(peer string) {
	h.mu.Lock()
	if h.listener == nil || h.allowed[peer] {
		h.mu.Unlock()
		return
	}
	shouldAsk := h.recordUnknownLocked(peer, time.Now())
	h.mu.Unlock()
	if shouldAsk {
		h.emit(besideEvent{Kind: "ask", Address: peer})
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
			return
		}
		peerIP, peerPort, ok := validBesidePeer(conn.RemoteAddr())
		if !ok {
			_ = conn.Close()
			continue
		}
		peer := peerIP.String()
		h.mu.Lock()
		if h.listener != ln || (!besideAllowLoopback && peer == h.host) {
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
			h.askUnknown(peer)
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
		h.askUnknown(peer)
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
	if req[1] != 0x01 { // TCP CONNECT only; refuse BIND and UDP ASSOCIATE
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
	isAllowed := h.allowed[peer]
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
		body := besidePwbBody(host, port, lang)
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

func besidePacBody(host string, port int) string {
	proxy := "PROXY " + host + ":" + strconv.Itoa(port)
	return "function FindProxyForURL(url, host) {\n" +
		"  var h = (host || \"\").toLowerCase();\n" +
		"  if (h.charAt(0) === \"[\" && h.charAt(h.length - 1) === \"]\") {\n" +
		"    h = h.slice(1, -1);\n" +
		"  }\n" +
		"  if (h.charAt(h.length - 1) === \".\") {\n" +
		"    h = h.slice(0, -1);\n" +
		"  }\n" +
		"  if (h.indexOf(\":\") >= 0) {\n" +
		"    if (h === \"::1\") {\n" +
		"      return \"DIRECT\";\n" +
		"    }\n" +
		"    var mapped = h.match(/^::ffff:(\\d+\\.\\d+\\.\\d+\\.\\d+)$/);\n" +
		"    if (mapped) {\n" +
		"      h = mapped[1];\n" +
		"    } else {\n" +
		"      var first = h.split(\":\")[0];\n" +
		"      if (/^[0-9a-f]{1,4}$/.test(first)) {\n" +
		"        var val = parseInt(first, 16);\n" +
		"        if ((val >= 0xfc00 && val <= 0xfdff) || (val >= 0xfe80 && val <= 0xfebf)) {\n" +
		"          return \"DIRECT\";\n" +
		"        }\n" +
		"      }\n" +
		"      return \"" + proxy + "\";\n" +
		"    }\n" +
		"  }\n" +
		"  if (isPlainHostName(h) || h === \"localhost\" ||\n" +
		"      shExpMatch(h, \"*.localhost\") || shExpMatch(h, \"*.local\") ||\n" +
		"      shExpMatch(h, \"*.localdomain\") || shExpMatch(h, \"*.lan\") ||\n" +
		"      shExpMatch(h, \"*.home\") || shExpMatch(h, \"*.home.arpa\") ||\n" +
		"      shExpMatch(h, \"*.internal\") || shExpMatch(h, \"*.corp\") ||\n" +
		"      shExpMatch(h, \"*.invalid\")) {\n" +
		"    return \"DIRECT\";\n" +
		"  }\n" +
		"  var m = h.match(/^(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})$/);\n" +
		"  if (m) {\n" +
		"    var a = parseInt(m[1], 10), b = parseInt(m[2], 10);\n" +
		"    var c = parseInt(m[3], 10), d = parseInt(m[4], 10);\n" +
		"    if (a <= 255 && b <= 255 && c <= 255 && d <= 255) {\n" +
		"      if (a === 0 || a === 10 || a === 127 ||\n" +
		"          (a === 100 && b >= 64 && b <= 127) ||\n" +
		"          (a === 169 && b === 254) ||\n" +
		"          (a === 172 && b >= 16 && b <= 31) ||\n" +
		"          (a === 192 && b === 168)) {\n" +
		"        return \"DIRECT\";\n" +
		"      }\n" +
		"    }\n" +
		"  }\n" +
		"  return \"" + proxy + "\";\n" +
		"}\n"
}

func besidePwbBody(host string, port int, lang string) []byte {
	name := "VPN through nearby phone (" + host + ")"
	if lang == "ru" {
		name = "VPN через телефон рядом (" + host + ")"
	}
	doc := map[string]any{
		"pwbpool": 2,
		"nodes": []map[string]any{
			{
				"name":   name,
				"type":   "socks5",
				"server": host,
				"port":   port,
			},
		},
	}
	body, err := json.Marshal(doc)
	if err != nil {
		return nil
	}
	return body
}

func besideLang(queryLang, acceptLang string) string {
	switch strings.ToLower(strings.TrimSpace(queryLang)) {
	case "ru":
		return "ru"
	case "en":
		return "en"
	}
	best := "en"
	bestQ := -1.0
	for _, part := range strings.Split(acceptLang, ",") {
		part = strings.TrimSpace(part)
		if part == "" {
			continue
		}
		tag := part
		q := 1.0
		if t, params, ok := strings.Cut(part, ";"); ok {
			tag = strings.TrimSpace(t)
			for _, p := range strings.Split(params, ";") {
				p = strings.TrimSpace(strings.ToLower(p))
				if strings.HasPrefix(p, "q=") {
					if v, err := strconv.ParseFloat(strings.TrimSpace(p[2:]), 64); err == nil && v >= 0 && v <= 1 {
						q = v
					}
				}
			}
		}
		tag = strings.ToLower(tag)
		var lang string
		switch {
		case tag == "ru" || strings.HasPrefix(tag, "ru-"):
			lang = "ru"
		case tag == "en" || strings.HasPrefix(tag, "en-"):
			lang = "en"
		default:
			continue
		}
		if q > bestQ {
			bestQ = q
			best = lang
		}
	}
	return best
}

func detectBesideDevice(ua string) string {
	u := strings.ToLower(ua)
	tvMarks := []string{
		"playstation", "ps4", "ps5", "nintendo", "switch", "xbox",
		"smart-tv", "smarttv", "tizen", "web0s", "webos", "appletv",
		"aftm", "aftb", "afts", "aftt", "bravia", "hbbtv", "netcast",
		"viera", "roku", "googletv", "android tv", "crkey", "dtv",
	}
	for _, m := range tvMarks {
		if strings.Contains(u, m) {
			return "tv"
		}
	}
	for _, m := range []string{"iphone", "ipad", "ipod", "cpu os", "cpu iphone os"} {
		if strings.Contains(u, m) {
			return "ios"
		}
	}
	if strings.Contains(u, "cros") {
		return "chromeos"
	}
	if strings.Contains(u, "android") {
		return "android"
	}
	for _, m := range []string{"windows", "win64", "win32", "wow64"} {
		if strings.Contains(u, m) {
			return "windows"
		}
	}
	for _, m := range []string{"macintosh", "mac os x", "macos"} {
		if strings.Contains(u, m) {
			return "macos"
		}
	}
	for _, m := range []string{"linux", "x11", "ubuntu", "fedora", "debian", "arch"} {
		if strings.Contains(u, m) {
			return "linux"
		}
	}
	return "other"
}

func validBesideDevice(dev string) string {
	switch strings.ToLower(strings.TrimSpace(dev)) {
	case "ios", "android", "windows", "macos", "linux", "chromeos", "tv", "other":
		return strings.ToLower(strings.TrimSpace(dev))
	default:
		return ""
	}
}

func besideFormatBytes(size int64) string {
	if size <= 0 {
		return ""
	}
	mb := float64(size) / (1024.0 * 1024.0)
	if mb >= 1 {
		return strconv.FormatFloat(mb, 'f', 1, 64) + " MB"
	}
	kb := size / 1024
	if kb < 1 {
		kb = 1
	}
	return strconv.FormatInt(kb, 10) + " KB"
}

func besideDeviceLabel(dev, lang string) string {
	if lang == "ru" {
		switch dev {
		case "ios":
			return "iPhone / iPad"
		case "android":
			return "Android"
		case "windows":
			return "Windows"
		case "macos":
			return "macOS"
		case "linux":
			return "Linux"
		case "chromeos":
			return "ChromeOS"
		case "tv":
			return "ТВ / Приставка"
		default:
			return "Другое устройство"
		}
	}
	switch dev {
	case "ios":
		return "iPhone / iPad"
	case "android":
		return "Android"
	case "windows":
		return "Windows"
	case "macos":
		return "macOS"
	case "linux":
		return "Linux"
	case "chromeos":
		return "ChromeOS"
	case "tv":
		return "TV / Console"
	default:
		return "Other device"
	}
}

func besideSwitchHref(dev, lang string, explicitDev bool) string {
	if explicitDev && dev != "" {
		return "/?device=" + dev + "&amp;lang=" + lang
	}
	return "/?lang=" + lang
}

func besideCopyRow(label, value, copyLabel, copiedLabel string) string {
	escLabel := html.EscapeString(label)
	escVal := html.EscapeString(value)
	escCopy := html.EscapeString(copyLabel)
	escCopied := html.EscapeString(copiedLabel)
	return `<div class="val-row"><div class="val-text"><span class="val-label">` + escLabel +
		`</span><code class="val-code">` + escVal +
		`</code></div><button type="button" class="btn copy" data-copy="` + escVal +
		`" data-ok="` + escCopied + `">` + escCopy + `</button></div>`
}

func besideStepsList(items []string) string {
	var b strings.Builder
	b.WriteString(`<ol class="steps">`)
	for _, item := range items {
		b.WriteString(`<li>`)
		b.WriteString(item)
		b.WriteString(`</li>`)
	}
	b.WriteString(`</ol>`)
	return b.String()
}

func besidePageHTML(host string, port int, apkName string, apkSize int64, ua, lang, queryDevice string) []byte {
	ru := lang == "ru"
	explicitDev := validBesideDevice(queryDevice)
	dev := explicitDev
	if dev == "" {
		dev = detectBesideDevice(ua)
	}
	portStr := strconv.Itoa(port)
	pacURL := "http://" + host + ":" + portStr + "/proxy.pac"
	socksURL := "socks5://" + host + ":" + portStr
	showPac := dev == "ios" || dev == "windows" || dev == "macos" || dev == "linux"

	copyLabel, copiedLabel := "Copy", "Copied"
	addrLabel, portLabel, pacLabel := "Address", "Port", "Automatic setup (PAC)"
	titleText, leadText := "Share the VPN", "Use this phone VPN in the same Wi-Fi or hotspot."
	setupHeading, offHeading := "Setup steps", "How to turn it off"
	honestText := "Browsers, video and downloads go through this phone. Most online games and apps that ignore a proxy go past it."
	allowOnce := "When this device tries the proxy, tap Yes, allow on the first phone."
	otherDevLabel := "Another device"
	if ru {
		copyLabel, copiedLabel = "Копировать", "Скопировано"
		addrLabel, portLabel, pacLabel = "Адрес", "Порт", "Автоматическая настройка (PAC)"
		titleText, leadText = "Раздать VPN", "Используйте VPN этого телефона в той же сети Wi-Fi или на точке доступа."
		setupHeading, offHeading = "Шаги настройки", "Как выключить"
		honestText = "Браузеры, видео и загрузки идут через телефон. Большинство онлайн-игр и приложения, которые игнорируют прокси, идут мимо."
		allowOnce = "Когда устройство обратится к прокси, нажмите «Да, разрешить» на первом телефоне."
		otherDevLabel = "Другое устройство"
	}

	var b strings.Builder
	b.Grow(6144)
	b.WriteString(`<!doctype html><html lang="` + lang + `"><head><meta charset="utf-8">` +
		`<meta name="viewport" content="width=device-width,initial-scale=1">` +
		`<meta name="color-scheme" content="dark light">` +
		`<title>Workbench VPN</title>` +
		`<style>` +
		`:root{color-scheme:dark light;--bg:#0b1116;--card:#141d25;--line:#25333f;--text:#f0f5f9;--muted:#9fb0be;--accent:#4bf0ae;--accent-ink:#06281c;--btn:#1f2c38;--btn-text:#f0f5f9;--ok-bg:#144d38;--ok-text:#6ef5be;--warn-bg:#2a2214;--warn-line:#5e4a20;--warn-text:#f5cc74}` +
		`@media (prefers-color-scheme:light){:root{--bg:#f4f7f6;--card:#ffffff;--line:#d8e3df;--text:#12241f;--muted:#4f6860;--accent:#0a7c56;--accent-ink:#ffffff;--btn:#e8f0ed;--btn-text:#12241f;--ok-bg:#d6f5e6;--ok-text:#06573b;--warn-bg:#fff8e6;--warn-line:#ead296;--warn-text:#6b4b08}}` +
		`*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}` +
		`.wrap{max-width:640px;margin:0 auto;padding:16px 16px 32px}` +
		`.top{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:14px}` +
		`.brand{font-size:18px;font-weight:700;letter-spacing:-.01em}` +
		`.top-r{display:flex;align-items:center;gap:8px;flex-wrap:wrap}` +
		`.pill{font-size:13px;font-weight:600;color:var(--muted);border:1px solid var(--line);border-radius:999px;padding:4px 10px;background:var(--card)}` +
		`.langs{display:inline-flex;border:1px solid var(--line);border-radius:999px;overflow:hidden;background:var(--card)}` +
		`.langs a{padding:5px 10px;font-size:13px;font-weight:600;text-decoration:none;color:var(--muted)}` +
		`.langs a.on{background:var(--accent);color:var(--accent-ink)}` +
		`h1{font-size:24px;line-height:1.2;margin:4px 0 6px}h2{font-size:17px;line-height:1.25;margin:0 0 10px}` +
		`.lead{margin:0 0 16px;color:var(--muted)}` +
		`.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px;margin:12px 0}` +
		`.val-row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 0}` +
		`.val-row+.val-row{border-top:1px solid var(--line)}` +
		`.val-text{min-width:0;flex:1}.val-label{display:block;font-size:13px;color:var(--muted);margin-bottom:2px}` +
		`.val-code{display:block;font:700 20px/1.25 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;overflow-wrap:anywhere;word-break:break-word;direction:ltr;text-align:left}` +
		`.val-row.small .val-code{font-size:15px}` +
		`.btn{display:inline-flex;align-items:center;justify-content:center;min-height:48px;padding:10px 16px;border-radius:12px;border:1px solid var(--line);background:var(--btn);color:var(--btn-text);font:600 15px/1.2 inherit;text-decoration:none;cursor:pointer;text-align:center}` +
		`.btn.copy{flex-shrink:0;min-width:108px}` +
		`.btn.primary{display:flex;width:100%;background:var(--accent);color:var(--accent-ink);border-color:transparent;margin:10px 0}` +
		`.btn.full{display:flex;width:100%;margin:8px 0}` +
		`.btn.ok{background:var(--ok-bg);color:var(--ok-text);border-color:transparent}` +
		`.btn:active{opacity:.85}` +
		`.steps{margin:0;padding-left:20px}.steps li{margin:8px 0;overflow-wrap:anywhere}` +
		`.note{font-size:14px;color:var(--muted);margin:8px 0 0}` +
		`.warn{background:var(--warn-bg);border:1px solid var(--warn-line);color:var(--warn-text);border-radius:14px;padding:12px 14px;font-size:14px;margin:12px 0}` +
		`details{margin-top:10px}details.card{padding:12px 14px}` +
		`summary{cursor:pointer;font-weight:600;min-height:36px;display:flex;align-items:center;list-style:none}` +
		`summary::-webkit-details-marker{display:none}summary::after{content:"+";margin-left:auto;color:var(--muted);font-size:18px}details[open] summary::after{content:"-"}` +
		`.dev-links{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}` +
		`.dev-links a{font-size:14px;text-decoration:none;color:var(--text);background:var(--btn);border:1px solid var(--line);border-radius:999px;padding:7px 12px}` +
		`.dev-links a.on{border-color:var(--accent);color:var(--accent)}` +
		`code.inline{font:600 14px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--btn);padding:2px 6px;border-radius:6px;direction:ltr;display:inline-block;overflow-wrap:anywhere}` +
		`@media (max-width:430px){.val-row{flex-direction:column;align-items:stretch}.btn.copy{width:100%}.val-code{font-size:21px}}` +
		`</style></head><body><div class="wrap">`)

	// Header
	b.WriteString(`<header class="top"><span class="brand">Workbench VPN</span><div class="top-r"><span class="pill">`)
	b.WriteString(html.EscapeString(besideDeviceLabel(dev, lang)))
	b.WriteString(`</span><nav class="langs" aria-label="Language"><a href="`)
	b.WriteString(besideSwitchHref(explicitDev, "ru", explicitDev != ""))
	if ru {
		b.WriteString(`" class="on`)
	}
	b.WriteString(`">RU</a><a href="`)
	b.WriteString(besideSwitchHref(explicitDev, "en", explicitDev != ""))
	if !ru {
		b.WriteString(`" class="on`)
	}
	b.WriteString(`">EN</a></nav></div></header>`)

	b.WriteString(`<h1>` + html.EscapeString(titleText) + `</h1><p class="lead">` + html.EscapeString(leadText) + `</p>`)

	// Values card
	b.WriteString(`<section class="card">`)
	b.WriteString(besideCopyRow(addrLabel, host, copyLabel, copiedLabel))
	b.WriteString(besideCopyRow(portLabel, portStr, copyLabel, copiedLabel))
	if showPac {
		b.WriteString(strings.Replace(besideCopyRow(pacLabel, pacURL, copyLabel, copiedLabel), `class="val-row"`, `class="val-row small"`, 1))
	}
	b.WriteString(`</section>`)

	// Device-specific section
	b.WriteString(`<section class="card"><h2>` + html.EscapeString(setupHeading) + `</h2>`)
	var offText string
	switch dev {
	case "ios":
		if ru {
			b.WriteString(besideStepsList([]string{
				`Откройте <b>Настройки</b>, затем <b>Wi-Fi</b>.`,
				`Нажмите значок <b>i</b> рядом с вашей сетью.`,
				`Выберите <b>Настройка прокси</b>, затем <b>Автоматически</b>.`,
				`Вставьте адрес PAC выше в поле <b>URL</b> и нажмите <b>Сохранить</b>.`,
				html.EscapeString(allowOnce),
			}))
			b.WriteString(`<details><summary>Вручную (если без PAC)</summary>`)
			b.WriteString(besideStepsList([]string{
				`В разделе <b>Настройка прокси</b> выберите <b>Вручную</b>.`,
				`Впишите адрес и порт выше. Поле <b>Аутентификация</b> оставьте выключенным.`,
				`Нажмите <b>Сохранить</b>.`,
			}))
			b.WriteString(`</details>`)
			offText = `Настройки, Wi-Fi, значок i рядом с сетью, Настройка прокси, Выкл., Сохранить.`
		} else {
			b.WriteString(besideStepsList([]string{
				`Open <b>Settings</b>, then <b>Wi-Fi</b>.`,
				`Tap the <b>i</b> button next to your network.`,
				`Tap <b>Configure Proxy</b>, then <b>Automatic</b>.`,
				`Paste the PAC address above into <b>URL</b> and tap <b>Save</b>.`,
				html.EscapeString(allowOnce),
			}))
			b.WriteString(`<details><summary>Manual setup</summary>`)
			b.WriteString(besideStepsList([]string{
				`Under <b>Configure Proxy</b>, choose <b>Manual</b>.`,
				`Enter the address and port above. Leave <b>Authentication</b> turned off.`,
				`Tap <b>Save</b>.`,
			}))
			b.WriteString(`</details>`)
			offText = `Settings, Wi-Fi, the i button next to your network, Configure Proxy, Off, Save.`
		}
	case "android":
		apkHref := besideReleasesURL
		apkBtn := "Download Workbench VPN"
		if ru {
			apkBtn = "Скачать Workbench VPN"
		}
		if apkName != "" {
			apkHref = "/" + html.EscapeString(apkName)
			sizeStr := besideFormatBytes(apkSize)
			if ru {
				apkBtn = "Скачать Workbench VPN с этого телефона"
			} else {
				apkBtn = "Download Workbench VPN from this phone"
			}
			if sizeStr != "" {
				apkBtn += " (" + sizeStr + ")"
			}
		}
		pwbHref := "/" + besidePwbName + "?lang=" + lang
		if ru {
			b.WriteString(`<p class="note" style="margin:0 0 10px">Этот телефон передаст трафик и DNS через первый телефон в той же сети.</p>`)
			b.WriteString(`<a class="btn full" href="` + apkHref + `">` + html.EscapeString(apkBtn) + `</a>`)
			b.WriteString(`<a class="btn primary" href="` + pwbHref + `">Подключить через этот телефон</a>`)
			b.WriteString(`<p class="note" style="margin:0 0 8px">Откройте скачанный файл в Workbench VPN, нажмите <b>Добавить и подключить</b> и разрешите устройство на первом телефоне.</p>`)
			b.WriteString(`<details><summary>Ссылка для вставки вручную</summary>`)
			b.WriteString(strings.Replace(besideCopyRow("SOCKS5", socksURL, copyLabel, copiedLabel), `class="val-row"`, `class="val-row small"`, 1))
			b.WriteString(`</details>`)
			b.WriteString(`<details><summary>Через настройки Wi-Fi (без приложения)</summary>`)
			b.WriteString(besideStepsList([]string{
				`Откройте <b>Настройки</b>, затем <b>Сеть и интернет</b> или <b>Wi-Fi</b>.`,
				`Откройте вашу сеть, нажмите значок карандаша и <b>Дополнительно</b>.`,
				`В разделе <b>Прокси</b> выберите <b>Вручную</b>.`,
				`Впишите адрес и порт выше и сохраните.`,
				html.EscapeString(allowOnce),
			}))
			b.WriteString(`</details>`)
			offText = `В приложении нажмите «Отключить» (или удалите сервер). Если задавали прокси в Wi-Fi: Настройки, Wi-Fi, ваша сеть, Прокси, Нет.`
		} else {
			b.WriteString(`<p class="note" style="margin:0 0 10px">This phone sends traffic and DNS through the first phone on the same network.</p>`)
			b.WriteString(`<a class="btn full" href="` + apkHref + `">` + html.EscapeString(apkBtn) + `</a>`)
			b.WriteString(`<a class="btn primary" href="` + pwbHref + `">Connect through this phone</a>`)
			b.WriteString(`<p class="note" style="margin:0 0 8px">Open the downloaded file in Workbench VPN, tap <b>Add and connect</b>, then allow this device on the first phone.</p>`)
			b.WriteString(`<details><summary>Link to paste manually</summary>`)
			b.WriteString(strings.Replace(besideCopyRow("SOCKS5", socksURL, copyLabel, copiedLabel), `class="val-row"`, `class="val-row small"`, 1))
			b.WriteString(`</details>`)
			b.WriteString(`<details><summary>Through Wi-Fi settings (without the app)</summary>`)
			b.WriteString(besideStepsList([]string{
				`Open <b>Settings</b>, then <b>Network and internet</b> or <b>Wi-Fi</b>.`,
				`Open your network, tap the edit icon and <b>Advanced</b>.`,
				`Under <b>Proxy</b>, choose <b>Manual</b>.`,
				`Enter the address and port above and save.`,
				html.EscapeString(allowOnce),
			}))
			b.WriteString(`</details>`)
			offText = `In the app, tap Disconnect (or delete the server). For Wi-Fi proxy: Settings, Wi-Fi, your network, Proxy, None.`
		}
	case "windows":
		if ru {
			b.WriteString(besideStepsList([]string{
				`Откройте <b>Параметры</b>, <b>Сеть и Интернет</b>, <b>Прокси-сервер</b>.`,
				`В разделе <b>Использовать сценарий настройки</b> нажмите <b>Настроить</b>.`,
				`Включите переключатель, вставьте адрес PAC выше и нажмите <b>Сохранить</b>.`,
				html.EscapeString(allowOnce),
			}))
			b.WriteString(`<details><summary>Вручную</summary>`)
			b.WriteString(besideStepsList([]string{
				`В разделе <b>Использовать прокси-сервер</b> нажмите <b>Настроить</b>.`,
				`Впишите адрес и порт выше и нажмите <b>Сохранить</b>.`,
			}))
			b.WriteString(`</details>`)
			b.WriteString(`<p class="note">Также можно использовать программу Proxy Workbench на компьютере.</p>`)
			offText = `Параметры, Сеть и Интернет, Прокси-сервер, выключите «Использовать сценарий настройки» (или ручной прокси).`
		} else {
			b.WriteString(besideStepsList([]string{
				`Open <b>Settings</b>, <b>Network and internet</b>, <b>Proxy</b>.`,
				`Under <b>Use setup script</b>, click <b>Set up</b>.`,
				`Turn it on, paste the PAC address above and click <b>Save</b>.`,
				html.EscapeString(allowOnce),
			}))
			b.WriteString(`<details><summary>Manual setup</summary>`)
			b.WriteString(besideStepsList([]string{
				`Under <b>Use a proxy server</b>, click <b>Set up</b>.`,
				`Enter the address and port above and click <b>Save</b>.`,
			}))
			b.WriteString(`</details>`)
			b.WriteString(`<p class="note">You can also use the Proxy Workbench program on this computer.</p>`)
			offText = `Settings, Network and internet, Proxy, turn off Use setup script (or Use a proxy server).`
		}
	case "macos":
		if ru {
			b.WriteString(besideStepsList([]string{
				`Откройте <b>Системные настройки</b>, <b>Wi-Fi</b>.`,
				`Нажмите <b>Подробнее…</b> рядом с вашей сетью и выберите <b>Прокси</b>.`,
				`Включите <b>Автонастройка прокси</b>, вставьте адрес PAC выше и нажмите <b>ОК</b>.`,
				html.EscapeString(allowOnce),
			}))
			b.WriteString(`<details><summary>Вручную</summary>`)
			b.WriteString(besideStepsList([]string{
				`В разделе <b>Прокси</b> включите <b>Веб-прокси (HTTP)</b> и <b>Защищённый веб-прокси (HTTPS)</b>.`,
				`Впишите адрес и порт выше для обоих и нажмите <b>ОК</b>.`,
			}))
			b.WriteString(`</details>`)
			b.WriteString(`<p class="note">Также можно использовать программу Proxy Workbench на компьютере.</p>`)
			offText = `Системные настройки, Wi-Fi, Подробнее…, Прокси, выключите «Автонастройка прокси» (или HTTP/HTTPS), ОК.`
		} else {
			b.WriteString(besideStepsList([]string{
				`Open <b>System Settings</b>, <b>Wi-Fi</b>.`,
				`Click <b>Details…</b> next to your network and select <b>Proxies</b>.`,
				`Turn on <b>Auto proxy configuration</b>, paste the PAC address above and click <b>OK</b>.`,
				html.EscapeString(allowOnce),
			}))
			b.WriteString(`<details><summary>Manual setup</summary>`)
			b.WriteString(besideStepsList([]string{
				`Under <b>Proxies</b>, turn on <b>Web proxy (HTTP)</b> and <b>Secure web proxy (HTTPS)</b>.`,
				`Enter the address and port above for both and click <b>OK</b>.`,
			}))
			b.WriteString(`</details>`)
			b.WriteString(`<p class="note">You can also use the Proxy Workbench program on this computer.</p>`)
			offText = `System Settings, Wi-Fi, Details…, Proxies, turn off Auto proxy configuration (or HTTP/HTTPS), OK.`
		}
	case "linux":
		exportCmd := "export http_proxy=http://" + host + ":" + portStr + " https_proxy=http://" + host + ":" + portStr
		if ru {
			b.WriteString(besideStepsList([]string{
				`<b>GNOME:</b> <b>Настройки</b>, <b>Сеть</b>, <b>Сетевой прокси</b>, выберите <b>Автоматически</b> и вставьте адрес PAC выше.`,
				`<b>KDE:</b> <b>Параметры системы</b>, <b>Сеть</b>, <b>Прокси</b>, выберите <b>Использовать сценарий автонастройки прокси</b> и вставьте адрес PAC выше.`,
				html.EscapeString(allowOnce),
			}))
			b.WriteString(`<details><summary>Вручную и для терминала</summary>`)
			b.WriteString(`<p class="note">В режиме <b>Вручную</b> впишите адрес и порт выше для HTTP и HTTPS.</p>`)
			b.WriteString(strings.Replace(besideCopyRow("Терминал", exportCmd, copyLabel, copiedLabel), `class="val-row"`, `class="val-row small"`, 1))
			b.WriteString(`</details>`)
			b.WriteString(`<p class="note">Также можно использовать программу Proxy Workbench на компьютере.</p>`)
			offText = `В настройках прокси выберите «Выключен» (GNOME) или «Без прокси» (KDE). В терминале: unset http_proxy https_proxy.`
		} else {
			b.WriteString(besideStepsList([]string{
				`<b>GNOME:</b> <b>Settings</b>, <b>Network</b>, <b>Network Proxy</b>, choose <b>Automatic</b> and paste the PAC address above.`,
				`<b>KDE:</b> <b>System Settings</b>, <b>Network</b>, <b>Proxy</b>, choose <b>Use proxy auto configuration URL</b> and paste the PAC address above.`,
				html.EscapeString(allowOnce),
			}))
			b.WriteString(`<details><summary>Manual setup and terminal</summary>`)
			b.WriteString(`<p class="note">In <b>Manual</b> mode, enter the address and port above for HTTP and HTTPS.</p>`)
			b.WriteString(strings.Replace(besideCopyRow("Terminal", exportCmd, copyLabel, copiedLabel), `class="val-row"`, `class="val-row small"`, 1))
			b.WriteString(`</details>`)
			b.WriteString(`<p class="note">You can also use the Proxy Workbench program on this computer.</p>`)
			offText = `In proxy settings, choose Disabled (GNOME) or No proxy (KDE). In a terminal: unset http_proxy https_proxy.`
		}
	case "chromeos":
		if ru {
			b.WriteString(besideStepsList([]string{
				`Откройте <b>Настройки</b>, <b>Сеть</b>, <b>Wi-Fi</b> и выберите вашу сеть.`,
				`Раскройте раздел <b>Прокси</b>.`,
				`Выберите <b>Настроить прокси вручную</b> и отметьте <b>Использовать один прокси для всех протоколов</b>.`,
				`Впишите адрес и порт выше.`,
				html.EscapeString(allowOnce),
			}))
			offText = `Настройки, Сеть, Wi-Fi, ваша сеть, Прокси, Прямое подключение к интернету.`
		} else {
			b.WriteString(besideStepsList([]string{
				`Open <b>Settings</b>, <b>Network</b>, <b>Wi-Fi</b> and select your network.`,
				`Expand <b>Proxy</b>.`,
				`Choose <b>Manual proxy configuration</b> and turn on <b>Use the same proxy for all protocols</b>.`,
				`Enter the address and port above.`,
				html.EscapeString(allowOnce),
			}))
			offText = `Settings, Network, Wi-Fi, your network, Proxy, Direct internet connection.`
		}
	case "tv":
		if ru {
			b.WriteString(besideStepsList([]string{
				`Откройте настройки сети телевизора или приставки и выберите эту сеть Wi-Fi или точку доступа.`,
				`В разделе <b>Прокси-сервер</b> выберите <b>Использовать</b> или <b>Вручную</b>.`,
				`Впишите адрес и порт выше. Логин и пароль оставьте пустыми.`,
				`Запустите проверку интернета. На первом телефоне нажмите <b>Да, разрешить</b>.`,
				`Запустите проверку интернета ещё раз.`,
			}))
			b.WriteString(`<p class="note">На Android TV можно поставить Workbench VPN прямо на телевизор.</p>`)
			offText = `В настройках сети выберите Прокси-сервер: Не использовать (или Выкл.).`
		} else {
			b.WriteString(besideStepsList([]string{
				`Open the network settings on the TV or console and select this Wi-Fi or hotspot.`,
				`Under <b>Proxy Server</b>, choose <b>Use</b> or <b>Manual</b>.`,
				`Enter the address and port above. Leave login and password empty.`,
				`Run the internet connection test. On the first phone, tap <b>Yes, allow</b>.`,
				`Run the connection test once more.`,
			}))
			b.WriteString(`<p class="note">On Android TV, you can install Workbench VPN directly on the TV.</p>`)
			offText = `In network settings, set Proxy Server to Do Not Use (or Off).`
		}
	default:
		if ru {
			b.WriteString(besideStepsList([]string{
				`Откройте настройки сети устройства и подключитесь к тому же Wi-Fi или точке доступа.`,
				`Выберите настройку прокси вручную.`,
				`Впишите адрес <code class="inline">` + html.EscapeString(host) + `</code> и порт <code class="inline">` + portStr + `</code>. Логин и пароль оставьте пустыми.`,
				html.EscapeString(allowOnce),
			}))
			offText = `После выключения раздачи отключите прокси в настройках сети устройства.`
		} else {
			b.WriteString(besideStepsList([]string{
				`Open the network settings on the device and connect to the same Wi-Fi or hotspot.`,
				`Choose manual proxy setup.`,
				`Enter address <code class="inline">` + html.EscapeString(host) + `</code> and port <code class="inline">` + portStr + `</code>. Leave login and password empty.`,
				html.EscapeString(allowOnce),
			}))
			offText = `When sharing stops, turn the proxy off in the device network settings.`
		}
	}
	b.WriteString(`</section>`)

	// Turn off card
	b.WriteString(`<section class="card"><h2>` + html.EscapeString(offHeading) + `</h2><p class="note" style="margin:0">` + html.EscapeString(offText) + `</p></section>`)

	// Honest limitation
	b.WriteString(`<p class="warn">` + html.EscapeString(honestText) + `</p>`)

	// Collapsed switcher for another device
	b.WriteString(`<details class="card"><summary>` + html.EscapeString(otherDevLabel) + `</summary><div class="dev-links">`)
	for _, d := range []string{"ios", "android", "windows", "macos", "linux", "chromeos", "tv"} {
		b.WriteString(`<a href="/?device=` + d + `&amp;lang=` + lang + `"`)
		if d == dev {
			b.WriteString(` class="on"`)
		}
		b.WriteString(`>` + html.EscapeString(besideDeviceLabel(d, lang)) + `</a>`)
	}
	b.WriteString(`</div></details>`)

	// Inline copy helper (works on plain HTTP LAN without navigator.clipboard)
	b.WriteString(`<script>(function(){function m(b){var o=b.getAttribute('data-label')||b.textContent;b.setAttribute('data-label',o);b.textContent=b.getAttribute('data-ok');b.classList.add('ok');setTimeout(function(){b.textContent=o;b.classList.remove('ok');},2000);}function f(t,b){var a=document.createElement('textarea');a.value=t;a.setAttribute('readonly','');a.style.position='fixed';a.style.top='-9999px';document.body.appendChild(a);a.select();try{a.setSelectionRange(0,t.length);}catch(e){}try{if(document.execCommand('copy'))m(b);}catch(e){}document.body.removeChild(a);}var s=document.querySelectorAll('[data-copy]');for(var i=0;i<s.length;i++){s[i].addEventListener('click',function(){var b=this,t=b.getAttribute('data-copy');if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(t).then(function(){m(b);},function(){f(t,b);});}else{f(t,b);}});}})();</script>`)
	b.WriteString(`</div></body></html>`)
	return []byte(b.String())
}
