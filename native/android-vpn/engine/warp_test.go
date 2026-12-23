// SPDX-License-Identifier: GPL-3.0-only
// The way through WARP on loopback: an imitated service for the registration and a real WireGuard server.

package main

import (
	"bytes"
	"crypto/ecdh"
	"crypto/rand"
	"crypto/x509"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"slices"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	amnezia "github.com/metacubex/amneziawg-go/device_v1"
	wireguard "github.com/metacubex/sing-wireguard"
	"github.com/metacubex/wireguard-go/device"
)

// warpServer is an ordinary WireGuard server with one web page inside. It returns its port, its key and a peer to add.
func warpServer(t *testing.T, web string) (port int, public string, admit func(key string)) {
	theirs, _ := ecdh.X25519().GenerateKey(rand.Reader)
	stack, err := wireguard.NewStackDevice([]netip.Prefix{netip.MustParsePrefix("10.7.0.1/24")}, 1408)
	if err != nil {
		t.Fatal(err)
	}
	if err = stack.RegisterForward(wireguard.ForwardOptions{Handler: inside{web}}); err != nil {
		t.Fatal(err)
	}
	bind := &loopBind{}
	server := amnezia.NewDevice(stack, bind, device.NewLogger(device.LogLevelSilent, ""), 0)
	t.Cleanup(server.Close)
	if err = server.IpcSet(fmt.Sprintf("private_key=%x\n", theirs.Bytes())); err != nil {
		t.Fatal(err)
	}
	if err = server.Up(); err != nil {
		t.Fatal(err)
	}
	return bind.LocalAddr().(*net.UDPAddr).Port, base64.StdEncoding.EncodeToString(theirs.PublicKey().Bytes()), func(key string) {
		raw, _ := base64.StdEncoding.DecodeString(key)
		if err := server.IpcSet(fmt.Sprintf("public_key=%x\nallowed_ip=10.7.0.2/32\n", raw)); err != nil {
			t.Error(err)
		}
	}
}

func TestWarpRegistration(t *testing.T) {
	var requests []string
	var form map[string]any
	broken, status := false, http.StatusOK
	service := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		requests = append(requests, r.Method+" "+r.URL.Path+" "+r.Header.Get("Authorization"))
		if r.TLS.Version != 0x0303 || r.ProtoMajor != 1 || r.Header.Get("CF-Client-Version") == "" {
			t.Error("the service would refuse this", r.TLS.Version, r.Proto)
		}
		if status != http.StatusOK {
			w.WriteHeader(status)
			return
		}
		if r.Method == http.MethodDelete {
			w.WriteHeader(http.StatusNoContent)
			return
		}
		form = nil
		_ = json.Unmarshal(body, &form)
		client := "AQID"
		if broken {
			client = "x"
		}
		fmt.Fprintf(w, `{"id":"dev-1","token":"tok-1","account":{"account_type":"free"},"config":{"client_id":%q,"interface":{"addresses":{"v4":"172.16.0.2","v6":"2606:4700:110::2"}},
			"peers":[{"public_key":%q,"endpoint":{"v4":"192.0.2.9:0","v6":"[2606:4700:d0::a29f:c001]:0","host":"a.example:2408","ports":[2408,500]}}]}}`, client,
			base64.StdEncoding.EncodeToString(make([]byte, 32)))
	}))
	defer service.Close()
	if testRoots == nil {
		swap(t, &testRoots, x509.NewCertPool())
	}
	testRoots.AddCert(service.Certificate())
	swap(t, &warpAPI, service.URL+"/v0")
	swap(t, &pinnedNames, &ordered{Resolver: fixed{}, gate: new(gate)})
	if a := (&warpTask{Action: "register"}).run(openRequest{}, io.Discard); a.Code != "terms_required" || len(requests) != 0 {
		t.Fatal("asked before the person has accepted the terms", a, requests)
	}
	a := (&warpTask{Action: "register", Accepted: true}).run(openRequest{}, io.Discard)
	if a.Code != "" || a.Account == nil || !a.Account.valid() {
		t.Fatal(a)
	}
	private, _ := ecdh.X25519().NewPrivateKey(key32(a.Account.Private))
	if form["key"] != base64.StdEncoding.EncodeToString(private.PublicKey().Bytes()) || form["tos"] == "" || form["serial_number"] != "" || form["install_id"] != "" {
		t.Fatal(form)
	}
	if !slices.Equal(a.Account.Servers, []string{"192.0.2.9", "2606:4700:d0::a29f:c001"}) || !slices.Equal(a.Account.Reserved, []int{1, 2, 3}) || !slices.Equal(a.Account.Ports, []int{2408, 500}) {
		t.Fatal(a.Account)
	}
	// The app returns it as it is.
	raw, _ := json.Marshal(a.Account)
	var again warpAccount
	if json.Unmarshal(raw, &again) != nil || !again.valid() || again.Mask != a.Account.Mask {
		t.Fatal(string(raw))
	}
	requests = nil
	if gone := (&warpTask{Action: "forget", Account: &again}).run(openRequest{}, io.Discard); gone.Code != "" || !slices.Equal(requests, []string{"DELETE /v0/reg/dev-1 Bearer tok-1"}) {
		t.Fatal(gone, requests)
	}
	// Nobody could delete a registration later that the app cannot read.
	broken, requests = true, nil
	if a = (&warpTask{Action: "register", Accepted: true}).run(openRequest{}, io.Discard); a.Code != "warp_answer" || len(requests) != 2 || !strings.HasPrefix(requests[1], "DELETE") {
		t.Fatal(a, requests)
	}
	for code, want := range map[int]string{401: "warp_gone", 429: "warp_busy", 503: "warp_down", 403: "warp_refused"} {
		status = code
		if a = (&warpTask{Action: "register", Accepted: true}).run(openRequest{}, io.Discard); a.Code != want {
			t.Error(code, a)
		}
	}
	status = 404 // it is gone already
	if a = (&warpTask{Action: "forget", Account: &again}).run(openRequest{}, io.Discard); a.Code != "" {
		t.Error(a)
	}
	service.Close()
	if a = (&warpTask{Action: "register", Accepted: true}).run(openRequest{}, io.Discard); a.Code != "warp_unreachable" {
		t.Error(a)
	}
}

func warpPhone(t *testing.T, peer string, port int) *warpAccount {
	ours, _ := ecdh.X25519().GenerateKey(rand.Reader)
	a := &warpAccount{Device: "d", Token: "t", Private: base64.StdEncoding.EncodeToString(ours.Bytes()), Peer: peer, V4: "10.7.0.2", Reserved: []int{0, 0, 0},
		Servers: []string{"127.0.0.1"}, Ports: []int{port}, Mask: newMask()}
	if !a.valid() {
		t.Fatal("not valid")
	}
	return a
}

func (a *warpAccount) public() string {
	private, _ := ecdh.X25519().NewPrivateKey(key32(a.Private))
	return base64.StdEncoding.EncodeToString(private.PublicKey().Bytes())
}

func TestWarpFindsAnAddress(t *testing.T) {
	web := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(204) }))
	defer web.Close()
	swap(t, &testURL, "http://a.example/generate_204")
	swap(t, &warpNets, nil)
	swap(t, &warpPause, 10*time.Millisecond)
	swap(t, &warpWait, 300*time.Millisecond)
	stub := &ordered{Resolver: fixed{"a.example": "192.0.2.7"}, gate: new(gate)}
	swap(t, &pinnedNames, stub)
	port, public, admit := warpServer(t, web.Listener.Addr().String())
	dead, err := net.ListenPacket("udp4", "127.0.0.1:0") // an address that says nothing
	if err != nil {
		t.Fatal(err)
	}
	defer dead.Close()
	silent := dead.LocalAddr().(*net.UDPAddr).Port
	a := warpPhone(t, public, port)
	a.Ports = []int{silent, port}
	admit(a.public())
	var told bytes.Buffer
	found := (&warpTask{Action: "find", Account: a}).run(openRequest{}, &told)
	if found.Code != "" || found.Ms <= 0 || found.Node["port"] != uint16(port) || !strings.HasPrefix(told.String(), "P") {
		t.Fatal(found)
	}
	mask, _ := found.Node["amnezia-wg-option"].(map[string]any)
	if mask["i1"] != "<b 0x"+a.Mask.Hello+">" || mask["jc"] != a.Mask.Jc {
		t.Fatal("the way that was found is not masked", mask)
	}
	// Nobody else has the key of the server, so an echo or another server is no way out.
	for name, account := range map[string]*warpAccount{"unknown phone": warpPhone(t, public, port), "silence": warpPhone(t, public, silent)} {
		if found = (&warpTask{Action: "find", Account: account}).run(openRequest{}, io.Discard); found.Code != "warp_silent" || found.Node != nil {
			t.Error(name, found)
		}
	}
	// The handshake passes and pages do not: such an address must not reach the app.
	web.Close()
	if found = (&warpTask{Action: "find", Account: a}).run(openRequest{}, io.Discard); found.Code != "warp_cut" {
		t.Error(found)
	}
}

func TestWarpAddressesAndMasks(t *testing.T) {
	a := &warpAccount{Servers: []string{"162.159.192.7", "2606:4700:d0::a29f:c001"}, Ports: []int{2408, 500, 1701, 4500}, Reserved: []int{9, 8, 7}, Mask: newMask()}
	list := a.places([]string{"162.159.193.5:878", "nonsense", ""}, 24)
	if len(list) != 24 || list[0].String() != "162.159.193.5:878" || list[1].String() != "162.159.192.7:2408" || list[4].String() != "162.159.192.7:4500" {
		t.Fatal(list)
	}
	ports := map[uint16]bool{}
	for _, place := range list {
		inside := slices.ContainsFunc(warpNets, func(text string) bool { return netip.PrefixFrom(netip.MustParseAddr(text), 24).Contains(place.Addr()) })
		if !inside {
			t.Fatal("an address of somebody else", place)
		}
		ports[place.Port()] = true
	}
	if len(ports) < 6 {
		t.Fatal("too few ports", ports)
	}
	seen := map[string]bool{}
	for range 20 {
		m := newMask()
		seen[fmt.Sprint(m.Jc, m.Jmin, m.Jmax, m.Hello)] = true
		packet, _ := hex.DecodeString(m.Hello)
		if len(packet) != 1200 || packet[0]&0xc0 != 0xc0 || m.Jmax > 1280 {
			t.Fatal("the first packet does not look like HTTP/3", len(packet))
		}
	}
	if len(seen) != 20 {
		t.Fatal("two phones look the same")
	}
	place := netip.MustParseAddrPort("162.159.192.7:2408")
	if node := a.node(place, undisguised); node["amnezia-wg-option"] != nil || node["reserved"] == nil {
		t.Fatal(node)
	}
	if node := a.node(place, noise); node["reserved"] != nil || node["amnezia-wg-option"].(map[string]any)["i1"] != nil {
		t.Fatal(node)
	}
	if len(a.before(masking)) != a.Mask.Jc+1 || len(a.before(noise)) != a.Mask.Jc || len(a.before(undisguised)) != 0 {
		t.Fatal("wrong packets before the handshake")
	}
	// The table of the core takes the whole node.
	a.Private, a.Peer, a.V4 = base64.StdEncoding.EncodeToString(random(32)), base64.StdEncoding.EncodeToString(random(32)), "172.16.0.2"
	raw, _ := json.Marshal(a.node(place, masking))
	if _, err := clean(parsed(t, string(raw)), "n0"); err != nil {
		t.Fatal(err)
	}
}

func TestWarpHandshakeIsChecked(t *testing.T) {
	port, public, admit := warpServer(t, "127.0.0.1:1")
	a := warpPhone(t, public, port)
	admit(a.public())
	place := netip.AddrPortFrom(netip.MustParseAddr("127.0.0.1"), uint16(port))
	for _, s := range []shape{masking, noise, undisguised} {
		if !a.shake(place, s) {
			t.Error("no answer", s)
		}
		time.Sleep(60 * time.Millisecond) // the server ignores one peer that is too quick
	}
	// An answer that somebody on the way has changed or invented.
	var forge atomic.Int32
	liar, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer liar.Close()
	server, err := net.Dial("udp4", place.String())
	if err != nil {
		t.Fatal(err)
	}
	defer server.Close()
	go func() {
		buffer, reply := make([]byte, 2048), make([]byte, 2048)
		for {
			n, from, err := liar.ReadFrom(buffer)
			if err != nil {
				return
			}
			if n != 148 {
				continue
			}
			server.Write(buffer[:n])
			server.SetReadDeadline(time.Now().Add(time.Second))
			if n, err = server.Read(reply); err != nil {
				continue
			}
			if at := forge.Load(); at >= 0 {
				reply[at] ^= 1
			}
			liar.WriteTo(reply[:n], from)
		}
	}()
	swap(t, &warpWait, 300*time.Millisecond)
	through := netip.MustParseAddrPort(liar.LocalAddr().String())
	for _, at := range []int32{0, 8, 20, 50, 60} {
		forge.Store(at)
		if a.shake(through, undisguised) {
			t.Error("a changed answer passed, byte", at)
		}
		time.Sleep(60 * time.Millisecond)
	}
	if forge.Store(-1); !a.shake(through, undisguised) {
		t.Error("the honest answer was refused")
	}
}
