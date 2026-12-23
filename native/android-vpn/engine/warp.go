// SPDX-License-Identifier: GPL-3.0-only
// Cloudflare WARP as one more server, the same way as proxy_workbench/unblock/ways/warp.py on the desktop. The interface of
// the 1.1.1.1 application has no public contract, so the address, the headers and the fields follow wgcf v2.3.1. Nothing
// is sent before the app passes on that the person has accepted the terms. This project is not affiliated with Cloudflare.
//
// Networks that block WARP know its handshake or some of its addresses. The packets before the handshake look like another
// protocol, a little different on every phone, and several addresses and ports are tried with a real handshake. Only an
// address through which a page has opened is given to the app.

package main

import (
	"bytes"
	"context"
	"crypto/ecdh"
	"crypto/hmac"
	"crypto/rand"
	"crypto/tls"
	"encoding/base64"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"hash"
	"io"
	"math/big"
	"net/http"
	"net/netip"
	"regexp"
	"slices"
	"strings"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/adapter/outbound"
	C "github.com/metacubex/mihomo/constant"
	"golang.org/x/crypto/blake2s"
	"golang.org/x/crypto/chacha20poly1305"
)

// warpTask registers this phone, removes the registration, or finds an address that works.
type warpTask struct {
	Action      string // register, forget or find
	Accepted    bool   // the person has accepted the terms of the service
	ThroughOnly bool   // never contact Cloudflare directly; use a server from r.Nodes only
	Account     *warpAccount
	Good        []string // addresses that have worked here, host:port
}

// warpAccount is one registered device. The app keeps it sealed: whoever has it can use and delete the registration.
type warpAccount struct {
	Device   string   `json:"device"`
	Token    string   `json:"token"`
	Private  string   `json:"private"`
	Peer     string   `json:"peer"`
	V4       string   `json:"v4"`
	V6       string   `json:"v6"`
	Reserved []int    `json:"reserved"`
	Servers  []string `json:"servers"`
	Ports    []int    `json:"ports"`
	Accepted string   `json:"accepted"` // when the person accepted the terms
	Mask     warpMask `json:"mask"`     // of this phone
}

// warpMask is what goes out before a handshake. An ordinary WireGuard server ignores all of it.
type warpMask struct {
	Jc    int    `json:"jc"`
	Jmin  int    `json:"jmin"`
	Jmax  int    `json:"jmax"`
	Hello string `json:"hello"` // the first packet in hex: it opens a connection of HTTP/3 to an ordinary site
}

type warpAnswer struct {
	Code    string         `json:"code"` // empty, or why it did not work
	Account *warpAccount   `json:"account,omitempty"`
	Node    map[string]any `json:"node,omitempty"`
	Ms      int            `json:"ms,omitempty"`
}

// Variables only for the loopback tests.
var (
	warpAPI  = "https://api.cloudflareclient.com/v0a5641"
	warpHead = map[string]string{"User-Agent": "1.1.1.1/6.38.9-5641 (Android 16.0.0)", "CF-Client-Version": "a-6.38.9-5641"}
	// Consumer WARP, then Cloudflare One over WireGuard.
	warpNets  = []string{"162.159.192.0", "162.159.193.0"}
	warpPorts = []int{2408, 500, 1701, 4500}
	// Ports without a document that answered users of other clients.
	warpMore = []int{854, 859, 864, 878, 880, 890, 891, 894, 903, 908, 928, 934, 939, 942, 943, 945, 946, 955, 968, 987, 988, 1002, 1010, 1014,
		1018, 1070, 1074, 1180, 1387, 1843, 2371, 2506, 3138, 3476, 3581, 3854, 4177, 4198, 4233, 5279, 5956, 7103, 7152, 7156, 7281, 7559, 8319,
		8742, 8854, 8886}
	warpPause = 100 * time.Millisecond // between two handshakes. The server ignores one peer that is too quick
	warpWait  = 1500 * time.Millisecond
	// Ordinary sites with HTTP/3. One of them is chosen for this phone.
	warpNames = strings.Fields(`www.google.com www.gstatic.com fonts.googleapis.com ajax.googleapis.com www.microsoft.com
		www.bing.com cdnjs.cloudflare.com www.apple.com`)
)

func (t *warpTask) run(r openRequest, conn io.Writer) warpAnswer {
	r.install()
	switch t.Action {
	case "register":
		if !t.Accepted {
			return warpAnswer{Code: "terms_required"}
		}
		return t.register(r)
	case "forget":
		if t.Account == nil {
			return warpAnswer{Code: "warp_invalid"}
		}
		_, code := t.call(r, http.MethodDelete, "/reg/"+t.Account.Device, t.Account.Token, nil)
		if code == "warp_gone" {
			code = ""
		}
		return warpAnswer{Code: code}
	case "find":
		if t.Account == nil || !t.Account.valid() {
			return warpAnswer{Code: "warp_invalid"}
		}
		return t.find(conn)
	}
	return warpAnswer{Code: "warp_invalid"}
}

// ---- The registration ----

var (
	safeID    = regexp.MustCompile(`^[A-Za-z0-9._-]{1,128}$`)
	safeToken = regexp.MustCompile(`^[\x21-\x7e]{1,1000}$`)
)

func key32(text string) []byte {
	raw, err := base64.StdEncoding.DecodeString(text)
	if err != nil || len(raw) != 32 {
		return nil
	}
	return raw
}

func (a *warpAccount) valid() bool {
	v4, err := netip.ParseAddr(a.V4)
	if err != nil || !v4.Is4() || key32(a.Private) == nil || key32(a.Peer) == nil || !safeID.MatchString(a.Device) || !safeToken.MatchString(a.Token) ||
		len(a.Reserved) != 3 || len(a.Servers) > 8 || len(a.Ports) < 1 || len(a.Ports) > 64 {
		return false
	}
	if v6, err := netip.ParseAddr(a.V6); a.V6 != "" && (err != nil || !v6.Is6()) {
		return false
	}
	hello, err := hex.DecodeString(a.Mask.Hello)
	return err == nil && len(hello) <= 1280 && a.Mask.Jc >= 1 && a.Mask.Jc <= 16 && a.Mask.Jmin >= 1 && a.Mask.Jmin < a.Mask.Jmax && a.Mask.Jmax <= 1280 &&
		!slices.ContainsFunc(a.Ports, func(port int) bool { return port < 1 || port > 65535 }) &&
		!slices.ContainsFunc(a.Reserved, func(b int) bool { return b < 0 || b > 255 }) &&
		!slices.ContainsFunc(a.Servers, func(text string) bool { ip, err := netip.ParseAddr(text); return err != nil || ip.Zone() != "" })
}

func dice(from, to int) int {
	n, err := rand.Int(rand.Reader, big.NewInt(int64(to-from+1)))
	if err != nil {
		return from
	}
	return from + int(n.Int64())
}

func newMask() warpMask {
	low := dice(24, 90)
	packet, _, _ := initial(warpNames[dice(0, len(warpNames)-1)])
	return warpMask{Jc: dice(3, 8), Jmin: low, Jmax: low + dice(40, 400), Hello: hex.EncodeToString(packet)}
}

// call sends one request. When ThroughOnly is set, Cloudflare is never contacted directly.
func (t *warpTask) call(r openRequest, method, path, token string, body any) (reply map[string]any, code string) {
	var content []byte
	if body != nil {
		content, _ = json.Marshal(body)
	}
	if t.ThroughOnly {
		ways, closeAll := r.liveNodes(3)
		defer closeAll()
		code = "warp_unreachable"
		for _, dial := range ways {
			if reply, code = warpAsk(dial, method, path, token, content); code != "warp_unreachable" {
				break
			}
		}
		return
	}
	bypass := &open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: append([]step{{}}, serverless[:3]...)}
	for _, way := range []func() dialing{func() dialing { return via(bypass) }, r.liveNode} {
		dial := way()
		if dial == nil {
			break
		}
		if reply, code = warpAsk(dial, method, path, token, content); code != "warp_unreachable" {
			break
		}
	}
	return
}

func warpAsk(dial dialing, method, path, token string, body []byte) (map[string]any, string) {
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	request, err := http.NewRequestWithContext(ctx, method, warpAPI+path, bytes.NewReader(body))
	if err != nil {
		return nil, "warp_invalid"
	}
	for name, value := range warpHead {
		request.Header.Set(name, value)
	}
	if token != "" {
		request.Header.Set("Authorization", "Bearer "+token)
	}
	if body != nil {
		request.Header.Set("Content-Type", "application/json; charset=UTF-8")
	}
	client := (&fetchTask{URL: warpAPI, Limit: 1}).client(dial)
	// The combination that the service expects.
	client.Transport.(*http.Transport).TLSClientConfig = &tls.Config{RootCAs: live{roots: testRoots}.pool(false), MaxVersion: tls.VersionTLS12}
	response, err := client.Do(request)
	if err != nil {
		return nil, "warp_unreachable"
	}
	defer response.Body.Close()
	switch status := response.StatusCode; {
	case status == http.StatusUnauthorized || status == http.StatusNotFound:
		return nil, "warp_gone"
	case status == http.StatusTooManyRequests:
		return nil, "warp_busy"
	case status >= 500:
		return nil, "warp_down"
	case status < 200 || status >= 300:
		return nil, "warp_refused"
	case status == http.StatusNoContent:
		return map[string]any{}, ""
	}
	var reply map[string]any
	raw, err := io.ReadAll(io.LimitReader(response.Body, maxAnswer))
	if err != nil || len(raw) > 0 && json.Unmarshal(raw, &reply) != nil {
		return nil, "warp_answer"
	}
	// Some methods of the same interface wrap the object.
	if inner, wrapped := reply["result"].(map[string]any); wrapped {
		reply = inner
	}
	return reply, ""
}

func (t *warpTask) register(r openRequest) warpAnswer {
	private, err := ecdh.X25519().GenerateKey(rand.Reader)
	if err != nil {
		return warpAnswer{Code: "warp_invalid"}
	}
	accepted := time.Now().UTC().Format("2006-01-02T15:04:05.000000Z")
	reply, code := t.call(r, http.MethodPost, "/reg", "", map[string]any{"fcm_token": "", "install_id": "",
		"key": base64.StdEncoding.EncodeToString(private.PublicKey().Bytes()), "locale": "en_US", "model": "PC", "tos": accepted, "serial_number": "",
		"os_version": "16.0.0", "key_type": "curve25519", "tunnel_type": "wireguard"})
	if code != "" {
		return warpAnswer{Code: code}
	}
	device, _ := reply["id"].(string)
	token, _ := reply["token"].(string)
	if !safeID.MatchString(device) || !safeToken.MatchString(token) {
		return warpAnswer{Code: "warp_answer"}
	}
	if reply["config"] == nil {
		reply, code = t.call(r, http.MethodGet, "/reg/"+device, token, nil)
	}
	account := readAccount(reply)
	if account != nil {
		account.Device, account.Token, account.Accepted, account.Mask = device, token, accepted, newMask()
		account.Private = base64.StdEncoding.EncodeToString(private.Bytes())
	}
	if code != "" || account == nil || !account.valid() {
		// The person never gets this registration, so nobody could delete it later.
		_, _ = t.call(r, http.MethodDelete, "/reg/"+device, token, nil)
		return warpAnswer{Code: "warp_answer"}
	}
	return warpAnswer{Account: account}
}

// readAccount reads the settings of a registration.
func readAccount(reply map[string]any) *warpAccount {
	raw, _ := json.Marshal(reply)
	var form struct {
		Config struct {
			Client    string `json:"client_id"`
			Interface struct {
				Addresses struct{ V4, V6 string }
			}
			Peers []struct {
				Key      string `json:"public_key"`
				Endpoint struct {
					V4, V6 string
					Ports  []int
				}
			}
		}
	}
	if json.Unmarshal(raw, &form) != nil || len(form.Config.Peers) == 0 {
		return nil
	}
	account := &warpAccount{Peer: form.Config.Peers[0].Key, Ports: form.Config.Peers[0].Endpoint.Ports, Servers: []string{}}
	account.V4, _, _ = strings.Cut(form.Config.Interface.Addresses.V4, "/")
	account.V6, _, _ = strings.Cut(form.Config.Interface.Addresses.V6, "/")
	client, err := base64.StdEncoding.DecodeString(form.Config.Client)
	if err != nil || len(client) != 3 {
		return nil
	}
	for _, b := range client {
		account.Reserved = append(account.Reserved, int(b))
	}
	for _, text := range []string{form.Config.Peers[0].Endpoint.V4, form.Config.Peers[0].Endpoint.V6} {
		if place, err := netip.ParseAddrPort(text); err == nil {
			account.Servers = append(account.Servers, place.Addr().String())
		} else if ip, err := netip.ParseAddr(text); err == nil {
			account.Servers = append(account.Servers, ip.String())
		}
	}
	if len(account.Ports) == 0 {
		account.Ports = slices.Clone(warpPorts)
	}
	return account
}

// ---- An address that works ----

// shape is how the first packets look: masked as another protocol, among random packets, or plain.
type shape int

const (
	masking shape = iota
	noise
	undisguised
)

func (a *warpAccount) options(s shape) map[string]any {
	if s == undisguised {
		return nil
	}
	mask := map[string]any{"jc": a.Mask.Jc, "jmin": a.Mask.Jmin, "jmax": a.Mask.Jmax, "s1": 0, "s2": 0, "h1": 1, "h2": 2, "h3": 3, "h4": 4}
	if s == masking && a.Mask.Hello != "" {
		mask["i1"] = "<b 0x" + a.Mask.Hello + ">"
	}
	return mask
}

func (a *warpAccount) before(s shape) (packets [][]byte) {
	if hello, err := hex.DecodeString(a.Mask.Hello); s == masking && err == nil && len(hello) > 0 {
		packets = append(packets, hello)
	}
	for range map[bool]int{true: a.Mask.Jc}[s != undisguised] {
		packets = append(packets, random(dice(a.Mask.Jmin, a.Mask.Jmax-1)))
	}
	return
}

func (a *warpAccount) node(place netip.AddrPort, s shape) map[string]any {
	node := map[string]any{"type": "wireguard", "server": place.Addr().String(), "port": place.Port(), "udp": true, "ip": a.V4,
		"private-key": a.Private, "public-key": a.Peer, "mtu": 1280, "remote-dns-resolve": true, "dns": []string{"1.1.1.1", "1.0.0.1"}}
	if a.V6 != "" {
		node["ipv6"] = a.V6
	}
	if mask := a.options(s); mask != nil {
		// Mihomo v1.19.35 neither sends nor clears the three reserved bytes then, so they are left out.
		node["amnezia-wg-option"] = mask
	} else if slices.ContainsFunc(a.Reserved, func(b int) bool { return b != 0 }) {
		node["reserved"] = a.Reserved
	}
	return node
}

// places lists addresses to try: those that have worked here, the assigned one on every port, then others of the service.
func (a *warpAccount) places(good []string, limit int) (list []netip.AddrPort) {
	add := func(place netip.AddrPort) {
		if place.IsValid() && place.Port() != 0 && !slices.Contains(list, place) && len(list) < limit {
			list = append(list, place)
		}
	}
	for _, text := range good[:min(len(good), 4)] {
		place, _ := netip.ParseAddrPort(text)
		add(place)
	}
	for _, port := range a.Ports[:min(len(a.Ports), len(warpPorts))] {
		for _, server := range a.Servers {
			if ip, err := netip.ParseAddr(server); err == nil && ip.Unmap().Is4() {
				add(netip.AddrPortFrom(ip.Unmap(), uint16(port)))
			}
		}
	}
	ports := slices.Concat(a.Ports, a.Ports, warpMore)
	for turn := 0; len(list) < limit && turn < 20*limit && len(warpNets) > 0; turn++ {
		base := netip.MustParseAddr(warpNets[turn%len(warpNets)]).As4()
		base[3] = byte(dice(1, 254))
		add(netip.AddrPortFrom(netip.AddrFrom4(base), uint16(ports[dice(0, len(ports)-1)])))
	}
	return
}

// tries tells the app how many addresses have been tried.
type tries struct {
	Done  int `json:"done"`
	Total int `json:"total"`
}

// find asks many addresses for a handshake, one after the other, and opens a page through those that have answered.
func (t *warpTask) find(conn io.Writer) warpAnswer {
	a, code := t.Account, "warp_silent"
	rounds := []struct {
		s     shape
		count int
	}{{masking, 24}, {noise, 12}, {undisguised, 6}}
	total, done := 0, 0
	for _, round := range rounds {
		total += round.count
	}
	for _, round := range rounds {
		answered := a.knock(a.places(t.Good, round.count), round.s, func() {
			done++
			_, _ = conn.Write(frame('P', tries{min(done, total), total}))
		})
		done = 0
		for _, before := range rounds {
			if done += before.count; before.s == round.s {
				break
			}
		}
		for _, place := range answered {
			// One after the other: the server answers only the last address of one key.
			if ms := a.opens(place, round.s); ms > 0 {
				return warpAnswer{Node: a.node(place, round.s), Ms: ms}
			}
			code = "warp_cut" // the handshake passes, and pages do not
		}
	}
	return warpAnswer{Code: code}
}

const warpEnough = 3

// knock sends one handshake to each address and returns those with a genuine answer, the first ones first.
func (a *warpAccount) knock(places []netip.AddrPort, s shape, each func()) (list []netip.AddrPort) {
	found, running := make(chan netip.AddrPort, len(places)), 0
	take := func(place netip.AddrPort) {
		if running--; place.IsValid() {
			list = append(list, place)
		}
	}
	for _, place := range places {
		running++
		go func() {
			if !a.shake(place, s) {
				place = netip.AddrPort{}
			}
			found <- place
		}()
		for pause := time.After(warpPause); pause != nil; {
			select {
			case place := <-found:
				take(place)
			case <-pause:
				pause = nil
			}
		}
		if each(); len(list) >= warpEnough {
			return
		}
	}
	for running > 0 && len(list) < warpEnough {
		take(<-found)
	}
	return
}

func (a *warpAccount) shake(place netip.AddrPort, s shape) bool {
	conn, _ := live{wait: warpWait}.open("udp", place.Addr().String(), int(place.Port()))
	if conn == nil {
		return false
	}
	defer conn.Close()
	reserved := make([]byte, 3)
	if s == undisguised {
		for i, b := range a.Reserved {
			reserved[i] = byte(b)
		}
	}
	h := newHandshake(key32(a.Private), key32(a.Peer), reserved)
	if h == nil {
		return false
	}
	for _, packet := range a.before(s) {
		_, _ = conn.Write(packet)
	}
	if _, err := conn.Write(h.packet); err != nil {
		return false
	}
	_ = conn.SetReadDeadline(time.Now().Add(warpWait))
	for buffer := make([]byte, 2048); ; {
		n, err := conn.Read(buffer)
		if err != nil {
			return false
		}
		if h.accepts(buffer[:n]) { // anything forged on the way is no answer
			return true
		}
	}
}

// opens tells whether whole pages come through this address, in milliseconds. Zero and less mean no.
func (a *warpAccount) opens(place netip.AddrPort, s shape) int {
	raw, _ := json.Marshal(a.node(place, s))
	var item map[string]any
	if json.Unmarshal(raw, &item) != nil {
		return 0
	}
	item, err := clean(item, "n0")
	if err != nil {
		return 0
	}
	proxy, err := adapter.ParseProxy(item)
	if err != nil {
		return 0
	}
	defer proxy.Close()
	ms, err := measure(context.Background(), 2*nodeTimeout, woken{proxy}, testURL)
	if err != nil || ms <= 0 || trip(via(proxy), testURL, 2*nodeTimeout, true) == halfway {
		return 0
	}
	return ms
}

// ---- The handshake of WireGuard ----

func blake(parts ...[]byte) []byte {
	sum := blake2s.Sum256(slices.Concat(parts...))
	return sum[:]
}

func mac16(key []byte, parts ...[]byte) []byte {
	h, _ := blake2s.New128(key)
	h.Write(slices.Concat(parts...))
	return h.Sum(nil)
}

func derive(key, value []byte, count int) (list [][]byte) {
	new256 := func() hash.Hash { h, _ := blake2s.New256(nil); return h }
	sum := func(key []byte, parts ...[]byte) []byte {
		mac := hmac.New(new256, key)
		mac.Write(slices.Concat(parts...))
		return mac.Sum(nil)
	}
	secret, block := sum(key, value), []byte{}
	for number := range count {
		block = sum(secret, block, []byte{byte(number + 1)})
		list = append(list, block)
	}
	return
}

// handshake1 is one initiation of Noise_IKpsk2 and the check of its answer. It never carries traffic.
type handshake1 struct {
	static, ephemeral *ecdh.PrivateKey
	index             []byte
	chain, digest     []byte
	packet            []byte
}

func newHandshake(private, peer, reserved []byte) *handshake1 {
	static, err := ecdh.X25519().NewPrivateKey(private)
	remote, bad := ecdh.X25519().NewPublicKey(peer)
	ephemeral, none := ecdh.X25519().GenerateKey(rand.Reader)
	if err != nil || bad != nil || none != nil {
		return nil
	}
	h := &handshake1{static: static, ephemeral: ephemeral, index: random(4)}
	chain := blake([]byte("Noise_IKpsk2_25519_ChaChaPoly_BLAKE2s"))
	digest := blake(blake(chain, []byte("WireGuard v1 zx2c4 Jason@zx2c4.com")), peer)
	public := ephemeral.PublicKey().Bytes()
	chain, digest = derive(chain, public, 1)[0], blake(digest, public)
	shared, err := ephemeral.ECDH(remote)
	if err != nil {
		return nil
	}
	keys := derive(chain, shared, 2)
	sealed := seal1(keys[1], static.PublicKey().Bytes(), digest)
	digest = blake(digest, sealed)
	if shared, err = static.ECDH(remote); err != nil {
		return nil
	}
	keys = derive(keys[0], shared, 2)
	// TAI64N. The low bits are cleared, as other clients do, to hide the exact clock.
	now := time.Now()
	stamp := binary.BigEndian.AppendUint64(nil, 0x400000000000000a+uint64(now.Unix()))
	stamp = binary.BigEndian.AppendUint32(stamp, uint32(now.Nanosecond())&^0xffffff)
	time1 := seal1(keys[1], stamp, digest)
	h.chain, h.digest = keys[0], blake(digest, time1)
	body := slices.Concat([]byte{1, 0, 0, 0}, h.index, public, sealed, time1)
	body = slices.Concat(body, mac16(blake([]byte("mac1----"), peer), body), make([]byte, 16))
	copy(body[1:4], reserved) // the server clears them before it checks
	h.packet = body
	return h
}

func seal1(key, text, extra []byte) []byte {
	aead, _ := chacha20poly1305.New(key)
	return aead.Seal(nil, make([]byte, 12), text, extra)
}

// accepts is true only for an answer that was made with the key of the server for this very initiation.
func (h *handshake1) accepts(data []byte) bool {
	if len(data) != 92 || data[0] != 2 || !bytes.Equal(data[8:12], h.index) {
		return false
	}
	body := slices.Clone(data[:60])
	clear(body[1:4])
	if !hmac.Equal(mac16(blake([]byte("mac1----"), h.static.PublicKey().Bytes()), body), data[60:76]) {
		return false
	}
	remote, err := ecdh.X25519().NewPublicKey(data[12:44])
	if err != nil {
		return false
	}
	chain := derive(h.chain, data[12:44], 1)[0]
	for _, own := range []*ecdh.PrivateKey{h.ephemeral, h.static} {
		shared, err := own.ECDH(remote)
		if err != nil {
			return false
		}
		chain = derive(chain, shared, 1)[0]
	}
	keys := derive(chain, make([]byte, 32), 3)
	aead, _ := chacha20poly1305.New(keys[2])
	_, err = aead.Open(nil, make([]byte, 12), data[44:60], blake(blake(h.digest, data[12:44]), keys[1]))
	return err == nil
}

// ---- Sealed mode helpers (inner WireGuard behind an outer server) ----

// sealedMTU computes a safe inner WireGuard MTU that fits inside the outer server's framing.
func sealedMTU(first map[string]any) int {
	kind, _ := first["type"].(string)
	intVal := func(key string) int {
		switch v := first[key].(type) {
		case int64:
			return int(v)
		case float64:
			return int(v)
		case int:
			return v
		}
		return 0
	}
	switch kind {
	case "hysteria2":
		return 1120
	case "tuic":
		if size := intVal("max-udp-relay-packet-size"); size > 0 && size < 1200 {
			return max(1024, min(1120, size-80))
		}
		return 1120
	case "wireguard":
		outer := intVal("mtu")
		if outer <= 0 {
			outer = 1280
		}
		return max(1024, min(1280, outer-80))
	case "ss":
		if uot, _ := first["udp-over-tcp"].(bool); uot {
			return 1280
		}
		return 1200
	default:
		return 1280
	}
}

// sealedNode builds an undisguised WireGuard node for use inside an outer encrypted server.
// IPv6 is omitted when MTU < 1280 because mipstack requires >= 1280 for IPv6 output.
func (a *warpAccount) sealedNode(place netip.AddrPort, mtu int) map[string]any {
	node := map[string]any{
		"type": "wireguard", "server": place.Addr().String(), "port": place.Port(), "udp": true,
		"ip": a.V4, "private-key": a.Private, "public-key": a.Peer, "mtu": mtu,
		"remote-dns-resolve": true, "dns": []string{"1.1.1.1", "1.0.0.1"},
	}
	if a.V6 != "" && mtu >= 1280 {
		node["ipv6"] = a.V6
	}
	if slices.ContainsFunc(a.Reserved, func(b int) bool { return b != 0 }) {
		node["reserved"] = slices.Clone(a.Reserved)
	}
	return node
}

// sealedPlaces returns candidate IPv4 WARP endpoints: saved good ones, assigned ones, then fallback pool.
func (a *warpAccount) sealedPlaces(good []string, limit int) (list []netip.AddrPort) {
	add := func(place netip.AddrPort) {
		if place.IsValid() && place.Port() != 0 && !slices.Contains(list, place) && len(list) < limit {
			list = append(list, place)
		}
	}
	for _, text := range good[:min(len(good), 4)] {
		place, _ := netip.ParseAddrPort(text)
		add(place)
	}
	ports := a.Ports
	if len(ports) == 0 {
		ports = warpPorts
	}
	for _, port := range ports[:min(len(ports), len(warpPorts))] {
		for _, server := range a.Servers {
			if ip, err := netip.ParseAddr(server); err == nil && ip.Unmap().Is4() {
				add(netip.AddrPortFrom(ip.Unmap(), uint16(port)))
			}
		}
	}
	for turn := 0; len(list) < limit && turn < 20*limit && len(warpNets) > 0; turn++ {
		base := netip.MustParseAddr(warpNets[turn%len(warpNets)]).As4()
		base[3] = byte(dice(1, 254))
		add(netip.AddrPortFrom(netip.AddrFrom4(base), uint16(warpPorts[turn%len(warpPorts)])))
	}
	return
}

// shakeVia verifies that the outer server carries UDP and receives a genuine WireGuard handshake reply from WARP.
func (a *warpAccount) shakeVia(ctx context.Context, first C.Proxy, place netip.AddrPort) bool {
	if first == nil || !first.SupportUDP() {
		return false
	}
	reserved := make([]byte, 3)
	for i, b := range a.Reserved {
		reserved[i] = byte(b)
	}
	h := newHandshake(key32(a.Private), key32(a.Peer), reserved)
	if h == nil {
		return false
	}
	shakeCtx, cancel := context.WithTimeout(ctx, warpWait)
	defer cancel()
	m := &C.Metadata{NetWork: C.UDP, DstIP: place.Addr(), DstPort: place.Port()}
	pc, err := first.ListenPacketContext(shakeCtx, m)
	if err != nil {
		return false
	}
	defer pc.Close()
	if _, err := pc.WriteTo(h.packet, m.UDPAddr()); err != nil {
		return false
	}
	_ = pc.SetReadDeadline(time.Now().Add(warpWait))
	for buffer := make([]byte, 2048); ; {
		n, _, err := pc.ReadFrom(buffer)
		if err != nil {
			return false
		}
		if h.accepts(buffer[:n]) {
			return true
		}
	}
}
