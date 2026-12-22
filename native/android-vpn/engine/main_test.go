// SPDX-License-Identifier: GPL-3.0-only
package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/ecdh"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/base64"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"math/big"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"net/url"
	"os"
	"os/exec"
	"slices"
	"strings"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	amnezia "github.com/metacubex/amneziawg-go/device_v1"
	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/common/utils"
	"github.com/metacubex/mihomo/component/ca"
	"github.com/metacubex/mihomo/component/dialer"
	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/hub/executor"
	"github.com/metacubex/mihomo/listener"
	wireguard "github.com/metacubex/sing-wireguard"
	"github.com/metacubex/sing/common/buf"
	M "github.com/metacubex/sing/common/metadata"
	N "github.com/metacubex/sing/common/network"
	"github.com/metacubex/wireguard-go/conn"
	"github.com/metacubex/wireguard-go/device"
	"github.com/miekg/dns"
)

func TestStrictRoute(t *testing.T) {
	n := node{Server: "127.0.0.1", Port: 443, SNI: "localhost", Password: "Example-Key1"}
	if _, err := n.config(0); err == nil {
		t.Fatal("empty descriptor accepted")
	}
	c, err := n.config(42)
	if err != nil {
		t.Fatal(err)
	}
	g := c.General
	tun := g.Tun
	if !tun.Enable || tun.AutoRoute || tun.AutoDetectInterface || tun.FileDescriptor != 42 || len(tun.DNSHijack) != 0 ||
		g.Port != 0 || g.SocksPort != 0 || g.MixedPort != 0 || c.DNS.Enable || len(c.Listeners) != 0 ||
		len(c.Rules) != 1 || c.Rules[0].Adapter() != "Owned" || !c.Proxies["Owned"].SupportUDP() {
		t.Fatal("unexpected listener, DNS or routing policy")
	}
}

func controlPair(t *testing.T) (*net.UnixConn, *net.UnixConn) {
	t.Chdir(t.TempDir())
	path := "fd"
	address := &net.UnixAddr{Name: path, Net: "unix"}
	server, err := net.ListenUnix("unix", address)
	if err != nil {
		t.Fatal(err)
	}
	defer server.Close()
	client, err := net.DialUnix("unix", nil, address)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { client.Close() })
	conn, err := server.AcceptUnix()
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { conn.Close() })
	return conn, client
}

func TestCheckOnly(t *testing.T) {
	parent, child := controlPair(t)
	if _, err := parent.Write([]byte{2}); err != nil {
		t.Fatal(err)
	}
	fd, kind, err := receive(child)
	if err != nil || kind != 2 || fd != checkOnly {
		t.Fatal("check-only handoff failed")
	}
	n := node{Server: "127.0.0.1", Port: 443, SNI: "localhost", Password: "Example-Key1"}
	cfg, err := n.config(fd)
	if err != nil {
		t.Fatal(err)
	}
	g := cfg.General
	if g.Tun.Enable || g.Port != 0 || g.SocksPort != 0 || g.MixedPort != 0 ||
		cfg.DNS.Enable || len(cfg.Listeners) != 0 || cfg.Proxies["Owned"] == nil {
		t.Fatal("unexpected preflight configuration")
	}
}

func TestHandoff(t *testing.T) {
	conn, client := controlPair(t)
	reader, writer, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	defer reader.Close()
	defer writer.Close()
	if _, _, err = conn.WriteMsgUnix([]byte{1}, syscall.UnixRights(int(reader.Fd())), nil); err != nil {
		t.Fatal(err)
	}
	fd, kind, err := receive(client)
	if err != nil || kind != 1 {
		t.Fatal(err)
	}
	copy := os.NewFile(uintptr(fd), "received")
	defer copy.Close()
	if _, err = writer.Write([]byte("vpn")); err != nil {
		t.Fatal(err)
	}
	var result [3]byte
	if _, err := io.ReadFull(copy, result[:]); err != nil || string(result[:]) != "vpn" {
		t.Fatal("unusable descriptor")
	}
}

// Exercise the real Mihomo dial path with an Android stand-in on loopback.
// Only Android can test the actual Network.bindSocket call.
func TestCellularApproval(t *testing.T) {
	parent, child := controlPair(t)
	parent.SetDeadline(time.Now().Add(5 * time.Second))
	bound := make(chan struct{}, 1)
	go watchParent(child, bound, nil)
	previous := dialer.DefaultSocketHook
	defer func() { dialer.DefaultSocketHook = previous }()
	dialer.DefaultSocketHook = cellularHook(child, bound)
	server, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer server.Close()
	for _, approve := range []bool{true, true, false} {
		result := make(chan error, 1)
		go func() {
			ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
			defer cancel()
			c, err := dialer.DialContext(ctx, "tcp4", server.Addr().String())
			if c != nil {
				c.Close()
			}
			result <- err
		}()
		var tag [1]byte
		rights := make([]byte, syscall.CmsgSpace(4))
		n, k, flags, _, err := parent.ReadMsgUnix(tag[:], rights)
		if err != nil || n != 1 || tag[0] != 'B' || flags&syscall.MSG_CTRUNC != 0 {
			t.Fatalf("expected bind request, got %q %v", tag, err)
		}
		control, err := syscall.ParseSocketControlMessage(rights[:k])
		if err != nil || len(control) != 1 {
			t.Fatal("missing socket control message")
		}
		fds, err := syscall.ParseUnixRights(&control[0])
		if err != nil || len(fds) != 1 {
			t.Fatal("missing socket")
		}
		_, err = syscall.Getpeername(fds[0])
		syscall.Close(fds[0])
		if err != syscall.ENOTCONN {
			t.Fatal("expected an unconnected socket")
		}
		if approve {
			if _, err := parent.Write([]byte{'B'}); err != nil {
				t.Fatal(err)
			}
		} else {
			parent.Close()
		}
		if err := <-result; (err == nil) != approve {
			t.Fatalf("approval=%v dial=%v", approve, err)
		}
	}
}

// The app may ask at any time, and more than one question is not kept.
func TestNudge(t *testing.T) {
	parent, child := controlPair(t)
	ended := make(chan struct{})
	go func() {
		watchParent(child, nil, nil)
		close(ended)
	}()
	parent.Write([]byte("CCC"))
	select {
	case <-nudge:
	case <-time.After(5 * time.Second):
		t.Fatal("the request was lost")
	}
	parent.Write([]byte{'D'}) // answers belong to a question about the network
	select {
	case <-ended:
	case <-time.After(5 * time.Second):
		t.Fatal("an unknown message was accepted")
	}
	select {
	case <-nudge:
	default:
	}
}

// Only literal addresses of the app are used, whatever it sends.
func TestDesk(t *testing.T) {
	near, far := net.Pipe()
	d := &desk{conn: near, waiting: map[int]chan answers{}}
	reply := func(text string) answers {
		found := make(chan answers)
		go func() { found <- d.ask(t.Context(), "example.org") }()
		var size [5]byte
		io.ReadFull(far, size[:])
		body := make([]byte, binary.BigEndian.Uint32(size[1:]))
		io.ReadFull(far, body)
		var question struct{ ID int }
		json.Unmarshal(body, &question)
		if !d.answer(bytes.NewReader(frame('D', map[string]any{"id": question.ID, "outcome": "ok", "addresses": strings.Fields(text)})[1:])) {
			t.Fatal("refused")
		}
		return <-found
	}
	if got := reply("1.1.1.1 evil.example 1.1.1.1 ::1"); fmt.Sprint(got) != "{ok [1.1.1.1 ::1]}" {
		t.Fatal(got)
	}
	if got := reply("evil.example"); got.Outcome != "no_data" || len(got.Addresses) != 0 {
		t.Fatal(got)
	}
	ctx, cancel := context.WithTimeout(t.Context(), 20*time.Millisecond)
	defer cancel()
	go io.Copy(io.Discard, far)
	if got := d.ask(ctx, "example.org"); got.Outcome != "timeout" || len(d.waiting) != 0 {
		t.Fatal(got)
	}
	if d.answer(strings.NewReader("\x00\x00\x00\x02{]")) {
		t.Fatal("broken answer accepted")
	}
}

// Parse the actual TLS-protected Trojan wire header, then answer only the
// expected TCP DNS request on this same connection. No packets leave loopback.
func serve(conn net.Conn) {
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(5 * time.Second))
	var header [68]byte
	password := sha256.Sum224([]byte("Example-Key1"))
	want := hex.EncodeToString(password[:]) + "\r\n\x01\x01\x7f\x00\x00\x01\x00\x35\r\n"
	if _, err := io.ReadFull(conn, header[:]); err != nil || string(header[:]) != want {
		return
	}
	stream := &dns.Conn{Conn: conn}
	q, err := stream.ReadMsg()
	if err != nil || len(q.Question) != 1 || q.Question[0].Name != "." || q.Question[0].Qtype != dns.TypeNS {
		return
	}
	a := new(dns.Msg).SetReply(q)
	record, _ := dns.NewRR(". 60 IN NS ns.example.")
	a.Answer = []dns.RR{record}
	stream.WriteMsg(a)
}

func TestEncryptedCheck(t *testing.T) {
	cert := httptest.NewTLSServer(nil)
	defer cert.Close()
	if err := ca.AddCertificate(string(cert.Certificate().Raw)); err != nil {
		t.Fatal(err)
	}
	defer ca.ResetCertificate()
	server, err := tls.Listen("tcp4", "127.0.0.1:0", cert.TLS.Clone())
	if err != nil {
		t.Fatal(err)
	}
	defer server.Close()
	go func() {
		for {
			c, err := server.Accept()
			if err != nil {
				return
			}
			go serve(c)
		}
	}()
	for _, tc := range []struct {
		sni, password string
		ok            bool
	}{
		{"example.com", "Example-Key1", true},
		{"wrong.example", "Example-Key1", false},
		{"example.com", "Invalid-Key1", false},
		{"example.com", "Example-Key1", true},
	} {
		n := node{Server: "127.0.0.1", Port: server.Addr().(*net.TCPAddr).Port, SNI: tc.sni, Password: tc.password}
		for _, fd := range []int{42, checkOnly} {
			c, err := n.config(fd)
			if err != nil {
				t.Fatal(err)
			}
			ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
			ok := check(ctx, c.Proxies["Owned"], netip.MustParseAddr("127.0.0.1"))
			cancel()
			if ok != tc.ok {
				t.Fatal("incorrect TLS or credential result")
			}
		}
	}
}

// ---- Open mode ----

const domain = "www.blocked.example"

func swap[T any](t *testing.T, target *T, value T) {
	previous := *target
	*target = value
	t.Cleanup(func() { *target = previous })
}

func TestOpenHandoffByte(t *testing.T) {
	parent, child := controlPair(t)
	for _, tag := range []byte{4, 5} {
		parent.Write([]byte{tag})
		if fd, kind, err := receive(child); err != nil || kind != tag || fd != checkOnly {
			t.Fatal("a request without a tunnel was refused", tag)
		}
	}
	for _, tag := range []byte{0, 6} {
		parent.Write([]byte{tag})
		if _, _, err := receive(child); err == nil {
			t.Fatal("unknown request accepted")
		}
	}
	file, err := os.Open(os.DevNull)
	if err != nil {
		t.Fatal(err)
	}
	defer file.Close()
	for _, tag := range []byte{4, 5} {
		parent.WriteMsgUnix([]byte{tag}, syscall.UnixRights(int(file.Fd())), nil)
		if _, _, err := receive(child); err == nil {
			t.Fatal("a check accepted a descriptor", tag)
		}
	}
	parent.WriteMsgUnix([]byte{3}, syscall.UnixRights(int(file.Fd())), nil)
	fd, kind, err := receive(child)
	if err != nil || kind != 3 || fd < 3 {
		t.Fatal("open tunnel refused")
	}
	syscall.Close(fd)
}

// The phone and the desktop must accept the same nodes.
func TestFieldsMatchDesktop(t *testing.T) {
	const model = "../../../proxy_workbench/unblock/model.py"
	if _, err := os.Stat(model); err != nil {
		t.Skip("standalone source tree")
	}
	output, err := exec.Command("python3", "-I", "-c", `import importlib.util, json, sys
spec = importlib.util.spec_from_file_location('model', sys.argv[1])
model = importlib.util.module_from_spec(spec)
sys.modules['model'] = model
spec.loader.exec_module(model)
print(json.dumps({kind: sorted(names) for kind, names in model.FIELDS.items()}))`, model).Output()
	if err != nil {
		t.Skip("python3 is not available")
	}
	var desktop map[string][]string
	if json.Unmarshal(output, &desktop) != nil {
		t.Fatal("unreadable model")
	}
	for kind, text := range fields {
		names := strings.Fields(text)
		slices.Sort(names)
		if !slices.Equal(names, desktop[kind]) {
			t.Errorf("%s differs: phone %v desktop %v", kind, names, desktop[kind])
		}
	}
}

func parsed(t *testing.T, text string) (node map[string]any) {
	if err := json.Unmarshal([]byte(text), &node); err != nil {
		t.Fatal(err)
	}
	return
}

func TestCleanNode(t *testing.T) {
	good := `"type":"vless","server":"a.example","port":443,"uuid":"b831381d-6324-4d53-ad4f-8cda48b30811"`
	node, err := clean(parsed(t, `{"name":"DIRECT",`+good+`,"tls":true,"smux":null,"reality-opts":{"short-id":"ab"}}`), "n7")
	if err != nil || node["name"] != "n7" || node["udp"] != true || node["port"] != int64(443) || len(node) != 8 {
		t.Fatal("valid node changed", err, node)
	}
	if node, _ = clean(parsed(t, `{`+good+`,"udp":false}`), "n1"); node["udp"] != false {
		t.Fatal("explicit choice replaced")
	}
	for name, text := range map[string]string{
		"dialer":      `{` + good + `,"dialer-proxy":"DIRECT"}`,
		"interface":   `{` + good + `,"interface-name":"wlan0"}`,
		"key file":    `{` + good + `,"private-key":"/data/key"}`,
		"nested file": `{` + good + `,"xhttp-opts":{"download-settings":{"certificate":"/data/key"}}}`,
		"depth":       `{` + good + `,"ws-opts":{"a":{"b":{"c":{"d":{"e":1}}}}}}`,
		"fraction":    `{` + good + `,"smux":{"max-streams":1.5}}`,
		"control":     `{` + good + `,"flow":"a\u0000b"}`,
		"yaml value":  `{` + good + `,"ws-opts":{"path":"/\u0080"}}`,
		"yaml key":    `{` + good + `,"ws-opts":{"headers":{"X\ufeff":"a"}}}`,
		"port":        `{"type":"ss","server":"a.example","port":70000}`,
		"text port":   `{"type":"ss","server":"a.example","port":"443"}`,
		"server":      `{"type":"ss","server":"a.example/x","port":443}`,
		"no server":   `{"type":"ss","port":443}`,
		"flood":       `{"type":"wireguard","server":"a.example","port":1,"amnezia-wg-option":{"jc":2000000000}}`,
		"negative":    `{"type":"wireguard","server":"a.example","port":1,"amnezia-wg-option":{"jc":-1}}`,
		"wide flood":  `{` + good + `,"xhttp-opts":{"x-padding-bytes":"1-999999999"}}`,
		"buffer":      `{` + good + `,"xhttp-opts":{"download-settings":{"max-receive-buffer-per-stream":4000000000}}}`,
		"ssh file":    `{"type":"ssh","server":"a.example","port":22,"private-key":"/data/key"}`,
		"direct":      `{"type":"direct","server":"a.example","port":22}`,
		"no type":     `{"server":"a.example","port":22}`,
	} {
		if _, err := clean(parsed(t, text), "n1"); err == nil {
			t.Errorf("%s accepted", name)
		}
	}
}

// One node with an unreadable character must not break the profile of all others.
func TestEveryAcceptedCharacterIsReadable(t *testing.T) {
	good := example(t, "vless")
	refused := 0
	for first := rune(0); first < 0x11000; first += 0x400 {
		var text strings.Builder
		for r := first; r < first+0x400; r++ {
			if r >= 0xd800 && r < 0xe000 {
				continue
			}
			node := parsed(t, `{"type":"ss","server":"a.example","port":1}`)
			if node["password"] = string(r); r == 0 || r > 0xffff && r%0x100 != 0 {
				continue
			}
			if _, err := clean(node, "n1"); err != nil {
				refused++
				continue
			}
			text.WriteRune(r)
		}
		good["network"], good["ws-opts"] = "ws", map[string]any{"path": "/" + text.String()}
		if _, err := (openRequest{}).config(checkOnly, []map[string]any{good}); err != nil {
			t.Fatalf("characters from %#x: %v", first, err)
		}
	}
	if refused != 28+32+3 { // C0 without \0 \t \n \r, DEL and C1 without NEL, the marks
		t.Fatal("refused characters: ", refused)
	}
}

func example(t *testing.T, kind string) map[string]any {
	node, err := clean(parsed(t, map[string]string{
		"vless": `{"type":"vless","server":"127.0.0.1","port":1,"uuid":"b831381d-6324-4d53-ad4f-8cda48b30811","tls":true}`,
		"wireguard": `{"type":"wireguard","server":"127.0.0.1","port":1,"ip":"10.7.0.2/32",
			"private-key":"eCtXsJZ27+4PbhDkHnB923tkUn2Gj59wZw5wFA75MnU=",
			"public-key":"Cr8hWlKvtDt7nrvf+f0brNQQzabAqrjfBvas9pmowjo=","mtu":1280,
			"amnezia-wg-option":{"jc":4,"jmin":40,"jmax":70,"s1":86,"s2":574,"h1":"1","h2":"2","h3":"3","h4":"4"}}`,
	}[kind]), "n3")
	if err != nil {
		t.Fatal(err)
	}
	return node
}

func TestOpenPolicy(t *testing.T) {
	rules := func(r openRequest, nodes ...map[string]any) []string {
		cfg, err := r.config(42, nodes)
		if err != nil {
			t.Fatal(err)
		}
		g := cfg.General
		if g.Port != 0 || g.SocksPort != 0 || g.MixedPort != 0 || len(cfg.Listeners) != 0 || cfg.DNS.Listen != "" ||
			!g.Tun.Enable || g.Tun.FileDescriptor != 42 || g.Tun.AutoRoute || len(g.Tun.DNSHijack) != 1 ||
			cfg.Controller.ExternalController != "" || cfg.Profile.StoreFakeIP {
			t.Fatal("unexpected listener or TUN settings")
		}
		if len(cfg.DNS.NameServer) != len(secureDNS) || cfg.DNS.NameServer[0].Net != "https" ||
			(cfg.DNS.NameServer[0].ProxyName == autoGroup) != (r.Everything && len(nodes) > 0) ||
			cfg.DNS.ProxyServerNameserver[0].ProxyName != "" {
			t.Fatal("unexpected DNS route")
		}
		lines := []string{}
		for _, rule := range cfg.Rules {
			lines = append(lines, rule.RuleType().String()+" "+rule.Payload()+" "+rule.Adapter())
		}
		return lines
	}
	nodes := []map[string]any{{}}
	has := func(lines []string, text string) bool { return slices.Contains(lines, text) }

	all := rules(openRequest{Nodes: nodes, Everything: true, BlockQUIC: true}, example(t, "vless"))
	if !slices.Equal(all[len(all)-2:], []string{"Match  Auto", "Match  REJECT"}) || !has(all, "IPCIDR 192.168.0.0/16 DIRECT") {
		t.Fatal("traffic can leave the tunnel", all)
	}
	quic := func(line string) bool { return strings.HasPrefix(line, "AND") && strings.Contains(line, "443") }
	stale := func(line string) bool {
		return strings.HasPrefix(line, "AND") && strings.Contains(line, "198.18.0.0/15")
	}
	if at := slices.IndexFunc(all, quic); at < 0 || at > len(all)-3 {
		t.Fatal("QUIC stays open", all)
	}
	if at := slices.IndexFunc(all, stale); at < 0 || at > len(all)-3 {
		t.Fatal("packets to a stale placeholder leave the phone", all)
	}
	for _, line := range all {
		if strings.HasSuffix(line, " "+openDirect) {
			t.Fatal("direct route in the full mode")
		}
	}

	blocked := rules(openRequest{Nodes: nodes, Domains: []string{"mine.example"}}, example(t, "wireguard"))
	if !has(blocked, "DomainSuffix youtube.com Auto") || !has(blocked, "DomainSuffix mine.example Auto") ||
		!has(blocked, "DomainSuffix mine.example REJECT") || !has(blocked, "IPCIDR 149.154.160.0/20 Auto") ||
		blocked[len(blocked)-1] != "Match  Open" || slices.ContainsFunc(blocked, quic) {
		t.Fatal("wrong routes for blocked sites", blocked)
	}

	alone := rules(openRequest{BlockQUIC: true})
	if alone[len(alone)-1] != "Match  Open" || slices.ContainsFunc(alone, func(l string) bool { return strings.HasSuffix(l, autoGroup) }) {
		t.Fatal("wrong routes without a node", alone)
	}
	home, err := openRequest{Resolvers: []string{"192.168.1.1", "fe80::1%wlan0", "x", "0.0.0.0"}}.config(checkOnly, nil)
	if err != nil || len(home.DNS.NameServerPolicy) != 3 || home.General.Tun.Enable ||
		len(home.DNS.NameServerPolicy[0].NameServers) != 1 || home.DNS.NameServerPolicy[0].NameServers[0].Addr != "192.168.1.1:53" {
		t.Fatal("home names have no resolver", err)
	}
	if _, err := (openRequest{}).config(0, nil); err == nil {
		t.Fatal("empty descriptor accepted")
	}
}

// OpenNodesTest.java produces this text, so both sides of the socket are checked together.
const phoneRequest = `{"Nodes":[{"name":"\ud83c\uddf3\ud83c\uddf1 \u0414\u043e\u043c","type":"vless","server":"203.0.113.7","port":443,"uuid":"b831381d-6324-4d53-ad4f-8cda48b30811","flow":"xtls-rprx-vision","servername":"www.example.com","tls":true,"reality-opts":{"public-key":"Z84J2IelR9ch3k8VtlVhhs5ycBUlXA7wHBWcBrjqnAw","short-id":"6ba85179e30d4fc2","spider-x":"/"},"client-fingerprint":"firefox","network":"tcp","udp":true},{"name":"vmess v.example","type":"vmess","server":"v.example","port":443,"uuid":"b831381d-6324-4d53-ad4f-8cda48b30811","servername":"s.example","tls":true,"client-fingerprint":"chrome","network":"ws","ws-opts":{"path":"/x","headers":{"Host":"s.example"}},"udp":true,"packet-encoding":"xudp","alterId":0,"cipher":"auto"},{"name":"trojan t.example","type":"trojan","server":"t.example","port":443,"password":"Example-Key1","client-fingerprint":"chrome","network":"grpc","grpc-opts":{"grpc-service-name":"svc"},"udp":true},{"name":"ss s.example","type":"ss","server":"s.example","port":8388,"cipher":"aes-256-gcm","password":"pa:ss","udp":true},{"name":"hysteria2 h.example","type":"hysteria2","server":"h.example","port":443,"ports":"443,5000-6000","password":"letmein","skip-cert-verify":true,"obfs":"salamander","obfs-password":"g"},{"name":"tuic t.example","type":"tuic","server":"t.example","port":443,"uuid":"b831381d-6324-4d53-ad4f-8cda48b30811","password":"pass","alpn":["h3"],"congestion-controller":"bbr"},{"name":"anytls a.example","type":"anytls","server":"a.example","port":8443,"password":"pw","sni":"x.example","client-fingerprint":"chrome","udp":true},{"name":"wireguard 2001:db8::5","type":"wireguard","udp":true,"server":"2001:db8::5","port":51820,"private-key":"eCtXsJZ27+4PbhDkHnB923tkUn2Gj59wZw5wFA75MnU=","public-key":"Cr8hWlKvtDt7nrvf+f0brNQQzabAqrjfBvas9pmowjo=","allowed-ips":["0.0.0.0/0","::/0"],"persistent-keepalive":25,"ip":"10.8.1.2","ipv6":"fd00::2","dns":["1.1.1.1"],"remote-dns-resolve":true,"amnezia-wg-option":{"i1":"<b 0xc0ff>","h1":"1","h2":"2-9","h3":"3","jmax":70,"h4":"4","jmin":40,"jc":4,"s1":86,"s2":574}}],"Pick":7,"Everything":false,"BlockQUIC":true,"Domains":["mine.example"],"Resolvers":["192.168.1.1","2001:db8::53"],"Country":"","CellularOnly":false}`

func TestPhoneRequest(t *testing.T) {
	var r openRequest
	if err := json.Unmarshal([]byte(phoneRequest), &r); err != nil {
		t.Fatal(err)
	}
	if len(r.Nodes) != len(fields) || r.Pick != 7 || r.Everything || !r.BlockQUIC || r.CellularOnly ||
		!slices.Equal(r.Domains, []string{"mine.example"}) || !validDomains(r.Domains) || len(r.local()) != 2 {
		t.Fatal("request changed on the way", r)
	}
	kinds := map[string]bool{}
	members := []map[string]any{}
	for at, raw := range r.Nodes {
		node, err := clean(raw, fmt.Sprint("n", at))
		if err != nil {
			t.Fatal(raw["type"], err)
		}
		proxy, err := adapter.ParseProxy(node)
		if err != nil {
			t.Fatal(raw["type"], err)
		}
		if !proxy.SupportUDP() {
			t.Error("no UDP for ", raw["type"])
		}
		proxy.Close()
		kinds[raw["type"].(string)] = true
		members = append(members, node)
	}
	if len(kinds) != len(fields) {
		t.Fatal("a protocol is missing", kinds)
	}
	if cfg, err := r.config(checkOnly, members); err != nil || cfg.Proxies[autoGroup] == nil || cfg.Proxies["n7"] == nil {
		t.Fatal(err)
	}
	for _, name := range []string{"", ".a", "a b", "A.example", "a,b", "a/b"} {
		if validDomains([]string{name}) {
			t.Error("accepted site ", name)
		}
	}
}

func TestPlaceholderAfterRestart(t *testing.T) {
	old := &C.Metadata{NetWork: C.TCP, DstIP: netip.MustParseAddr("198.19.3.4"), DstPort: 443, SniffHost: domain}
	if fixed, err := named(old); err != nil || fixed.Host != domain || fixed.DstIP.IsValid() || fixed.DstPort != 443 || old.Host != "" {
		t.Fatal("a cached placeholder has no destination", fixed)
	}
	for _, m := range []*C.Metadata{{DstIP: netip.MustParseAddr("203.0.113.1"), SniffHost: domain},
		{Host: "a.example", SniffHost: domain}, {Host: "a.example", DstIP: netip.MustParseAddr("198.18.3.4")}} {
		if same, err := named(m); err != nil || same != m {
			t.Fatal("an ordinary destination was replaced", m)
		}
	}
	old.SniffHost = ""
	node := &nodeStub{Direct: outbound.NewDirect()}
	for _, o := range []C.ProxyAdapter{newOpen(serverless, nil), newOpen(detect, node), relay{node}} {
		if _, err := o.DialContext(context.Background(), old); !errors.Is(err, resolver.ErrIPNotFound) || node.count.Load() != 0 {
			t.Fatal("a placeholder without a name was dialed", err)
		}
	}
	// A browser keeps an address for a minute. The next process must not give it to another site.
	start, seen := time.Unix(1_800_000_000, 0), map[string]bool{}
	for second := 0; second < 64; second += 2 {
		block := netip.MustParsePrefix(placeholderBlock(start.Add(time.Duration(second) * time.Second)))
		if seen[block.Masked().String()] || block.Bits() != 20 || !placeholders.Overlaps(block) ||
			block.Addr() != block.Masked().Addr().Next() {
			t.Fatal("wrong or repeated block", block)
		}
		seen[block.Masked().String()] = true
	}
	cfg, err := openRequest{}.config(checkOnly, nil)
	if err != nil || !placeholders.Overlaps(cfg.DNS.FakeIPRange) || cfg.DNS.FakeIPRange.Bits() != 20 {
		t.Fatal("the core uses other placeholders", err)
	}
}

// ---- First bytes ----

func clientHello(t *testing.T, name string, change func(*tls.Config)) []byte {
	client, server := net.Pipe()
	defer server.Close()
	settings := &tls.Config{ServerName: name, InsecureSkipVerify: true}
	if change != nil {
		change(settings)
	}
	go func() {
		tls.Client(client, settings).Handshake()
		client.Close()
	}()
	buffer := make([]byte, 1<<16)
	n, err := server.Read(buffer)
	if err != nil {
		t.Fatal(err)
	}
	return buffer[:n]
}

// message is an independent record parser for the checks below.
func message(t *testing.T, stream []byte) (joined []byte, records int) {
	for len(stream) > 0 && stream[0] == 0x16 {
		size := int(binary.BigEndian.Uint16(stream[3:]))
		if stream[1] != 3 || size == 0 || size > 1<<14 {
			t.Fatal("invalid record")
		}
		joined = append(joined, stream[5:5+size]...)
		stream = stream[5+size:]
		records++
	}
	return
}

func TestDividedHello(t *testing.T) {
	for _, name := range []string{"youtube.com", "www.youtube.com", "rr4---sn-ab5sznez.googlevideo.com", "news.bbc.co.uk",
		"a.io", "localhost", strings.Repeat("a.", 60) + "longlabel.example"} {
		for _, curves := range [][]tls.CurveID{nil, {tls.X25519}} {
			b := clientHello(t, name, func(c *tls.Config) { c.CurvePreferences = curves })
			original, count := message(t, b)
			if count != 1 || inspect(b) != hello {
				t.Fatal("unexpected test input")
			}
			for size := range b {
				if inspect(b[:size]) != partial {
					t.Fatalf("%s: %d bytes of the hello are not awaited", name, size)
				}
			}
			start, size := serverName(original)
			if string(original[start:start+size]) != name {
				t.Fatal("wrong place of the name")
			}
			registered := site(name)
			main, _, _ := strings.Cut(registered, ".")
			divided := cutRecords(b)
			result, records := message(t, bytes.Join(divided, nil))
			if len(divided) != 2 || records != 2 || !bytes.Equal(result, original) {
				t.Fatal("records change the handshake")
			}
			segments := cutSegments(b)
			if len(segments) != 3 || len(segments[0]) != 1 || !bytes.Equal(bytes.Join(segments, nil), b) {
				t.Fatal("segments change the bytes")
			}
			for _, piece := range append(divided, segments...) {
				if len(main) > 1 && bytes.Contains(piece, []byte(main)) {
					t.Fatalf("%s is readable in one piece", main)
				}
			}
		}
	}
	// A hello can already use several records and carry early data after them.
	b := clientHello(t, domain, nil)
	early := append(slices.Clone(b), 0x17, 3, 3, 0, 2, 9, 9)
	if inspect(early) != hello || !bytes.HasSuffix(bytes.Join(cutRecords(early), nil), []byte{0x17, 3, 3, 0, 2, 9, 9}) {
		t.Fatal("early data lost")
	}
	twice := bytes.Join(cutRecords(b), nil)
	first, _ := message(t, b)
	if again, _ := message(t, bytes.Join(cutRecords(twice), nil)); inspect(twice) != hello || !bytes.Equal(again, first) {
		t.Fatal("divided hello is not accepted")
	}
	bare := clientHello(t, "", nil)
	if whole, _ := message(t, bytes.Join(cutRecords(bare), nil)); !bytes.Equal(whole, bare[5:]) {
		t.Fatal("hello without a name changed")
	}
	for text, want := range map[string]int{"GET / HTTP/1.1\r\nHost: a.example\r\n\r\n": reading, "POST / HTTP/1.1\r\n": sending,
		"SSH-2.0-x": other, "\x16\x02\x00\x00\x01\x01": other, "\x16\x03\x01\x00\x00": other, "\x16\x03\x01\x00\x01\x02": other,
		"\x16\x03\x01\xff\xff\x01": other, "": partial, "\x16\x03": partial} {
		if inspect([]byte(text)) != want {
			t.Errorf("%q: %d instead of %d", text, inspect([]byte(text)), want)
		}
	}
	web := []byte("GET / HTTP/1.1\r\nHost: www.blocked.example\r\n\r\n")
	if pieces := cutSegments(web); !bytes.Equal(bytes.Join(pieces, nil), web) || len(pieces) != 3 ||
		!bytes.HasSuffix(pieces[1], []byte("Host: www.blo")) {
		t.Fatalf("%q", pieces)
	}
}

func TestSite(t *testing.T) {
	for host, want := range map[string]string{"rr1.googlevideo.com": "googlevideo.com", "news.bbc.co.uk": "bbc.co.uk",
		"WWW.Example.COM.": "example.com", "example.com": "example.com", "1.2.3.4": "1.2.3.4", "2001:db8::1": "2001:db8::1", "": ""} {
		if site(host) != want {
			t.Errorf("%s: %s", host, site(host))
		}
	}
}

// ---- A local network that blocks by name ----

type fixed map[string]string

func (f fixed) LookupIPv4(_ context.Context, host string) ([]netip.Addr, error) {
	if address, ok := f[host]; ok {
		host = address
	}
	if ip, err := netip.ParseAddr(host); err == nil {
		return []netip.Addr{ip}, nil
	}
	return nil, resolver.ErrIPNotFound
}
func (f fixed) LookupIP(ctx context.Context, host string) ([]netip.Addr, error) {
	return f.LookupIPv4(ctx, host)
}
func (f fixed) LookupIPv6(context.Context, string) ([]netip.Addr, error) {
	return nil, resolver.ErrIPNotFound
}
func (fixed) ResolveECH(context.Context, string) ([]byte, error) { return nil, resolver.ErrIPNotFound }
func (fixed) ExchangeContext(context.Context, *dns.Msg) (*dns.Msg, error) {
	return nil, resolver.ErrIPNotFound
}
func (fixed) Invalid() bool    { return true }
func (fixed) ClearCache()      {}
func (fixed) ResetConnection() {}

// censor passes connections to a server unless blocked says otherwise for the
// first received segments. It counts the connections.
type censor struct {
	net.Listener
	count   atomic.Int32
	blocked func(segments [][]byte) bool
	silent  bool
}

func newCensor(t *testing.T, server string, silent bool, blocked func([][]byte) bool) *censor {
	swap(t, &segmentTime, 30*time.Millisecond) // a busy machine still reads the pieces separately
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	c := &censor{Listener: l, blocked: blocked, silent: silent}
	t.Cleanup(func() { l.Close() })
	go func() {
		for {
			conn, err := l.Accept()
			if err != nil {
				return
			}
			c.count.Add(1)
			go c.handle(conn.(*net.TCPConn), server)
		}
	}()
	return c
}

func (c *censor) port() uint16 { return uint16(c.Addr().(*net.TCPAddr).Port) }

func (c *censor) handle(conn *net.TCPConn, server string) {
	defer conn.Close()
	var segments [][]byte
	// Collect what arrives until the line is quiet, as separate segments.
	for {
		buffer := make([]byte, 1<<16)
		conn.SetReadDeadline(time.Now().Add(120 * time.Millisecond))
		if len(segments) == 0 {
			conn.SetReadDeadline(time.Now().Add(5 * time.Second))
		}
		n, err := conn.Read(buffer)
		if n == 0 || err != nil {
			break
		}
		segments = append(segments, buffer[:n])
	}
	if len(segments) == 0 {
		return
	}
	if c.blocked(segments) {
		if c.silent {
			conn.SetReadDeadline(time.Now().Add(3 * time.Second))
			conn.Read(make([]byte, 1))
			return
		}
		conn.SetLinger(0) // a forged reset
		return
	}
	next, err := net.Dial("tcp4", server)
	if err != nil {
		return
	}
	defer next.Close()
	next.Write(bytes.Join(segments, nil))
	conn.SetReadDeadline(time.Time{})
	go func() {
		io.Copy(next, conn)
		next.(*net.TCPConn).CloseWrite()
	}()
	io.Copy(conn, next)
}

func inOneSegment(segments [][]byte) bool {
	return slices.ContainsFunc(segments, func(b []byte) bool { return bytes.Contains(b, []byte("blocked")) })
}

func inOneRecord(segments [][]byte) bool {
	stream := bytes.Join(segments, nil)
	for len(stream) > 5 && stream[0] == 0x16 {
		size := min(len(stream), 5+int(binary.BigEndian.Uint16(stream[3:])))
		if bytes.Contains(stream[:size], []byte("blocked")) {
			return true
		}
		stream = stream[size:]
	}
	return bytes.Contains(stream, []byte("Host: www.blocked"))
}

func refusesDividedRecord(segments [][]byte) bool {
	_, _, more := handshake(bytes.Join(segments, nil))
	stream := bytes.Join(segments, nil)
	return more || 5+int(binary.BigEndian.Uint16(stream[3:])) < len(stream)
}

func secureServer(t *testing.T) (string, *tls.Config) {
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		fmt.Fprintf(w, "%s %s %d", r.Method, r.Host, len(body))
	}))
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	template := &x509.Certificate{SerialNumber: big.NewInt(1), NotAfter: time.Now().Add(time.Hour), DNSNames: []string{domain},
		IsCA: true, BasicConstraintsValid: true}
	der, err := x509.CreateCertificate(rand.Reader, template, template, key.Public(), key)
	if err != nil {
		t.Fatal(err)
	}
	server.TLS = &tls.Config{Certificates: []tls.Certificate{{Certificate: [][]byte{der}, PrivateKey: key}}}
	server.StartTLS()
	t.Cleanup(func() {
		server.CloseClientConnections() // or a failed request holds the whole run
		server.Close()
	})
	certificate, _ := x509.ParseCertificate(der)
	roots := x509.NewCertPool()
	roots.AddCert(certificate)
	return server.Listener.Addr().String(), &tls.Config{ServerName: domain, RootCAs: roots}
}

func newOpen(steps []step, node C.ProxyAdapter) *open {
	return &open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: steps, node: node}
}

// fetch makes one verified HTTPS request and returns the server's reply.
func fetch(o C.ProxyAdapter, port uint16, settings *tls.Config, payload int) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	conn, err := o.DialContext(ctx, &C.Metadata{NetWork: C.TCP, Host: domain, DstPort: port})
	if err != nil {
		return "", err
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(10 * time.Second))
	secure := net.Conn(conn)
	if settings != nil {
		secure = tls.Client(conn, settings)
	}
	request, _ := http.NewRequest("POST", "https://"+domain+"/", bytes.NewReader(make([]byte, payload)))
	if payload == 0 {
		request, _ = http.NewRequest("GET", "https://"+domain+"/", nil)
	}
	if err := request.Write(secure); err != nil {
		return "", err
	}
	reply, err := http.ReadResponse(bufio.NewReader(secure), request)
	if err != nil {
		return "", err
	}
	body, err := io.ReadAll(reply.Body)
	return string(body), err
}

func TestWithoutServer(t *testing.T) {
	swap[resolver.Resolver](t, &resolver.DirectHostResolver, fixed{domain: "127.0.0.1"})
	server, settings := secureServer(t)
	for name, tc := range map[string]struct {
		blocked func([][]byte) bool
		at      int
	}{
		"open network":         {func([][]byte) bool { return false }, 0},
		"looks at one segment": {inOneSegment, 0},
		"looks at one record":  {inOneRecord, 0},
		"old server":           {func(s [][]byte) bool { return refusesDividedRecord(s) || inOneSegment(s) }, 1},
		"strict old server":    {func(s [][]byte) bool { return refusesDividedRecord(s) || len(s) > 1 }, 3},
	} {
		t.Run(name, func(t *testing.T) {
			network := newCensor(t, server, false, tc.blocked)
			o := newOpen(serverless, nil)
			for range 2 {
				if reply, err := fetch(o, network.port(), settings, 100_000); err != nil || reply != "POST "+domain+" 100000" {
					t.Fatal(reply, err)
				}
			}
			if o.recall("blocked.example") != tc.at || int(network.count.Load()) != tc.at+2 {
				t.Fatalf("step %d after %d connections", o.recall("blocked.example"), network.count.Load())
			}
		})
	}
	network := newCensor(t, server, false, inOneRecord)
	if _, err := fetch(newOpen([]step{{}}, nil), network.port(), settings, 0); err == nil {
		t.Fatal("the test network blocks nothing")
	}
	// Plain HTTP: the host name is divided as well, a request with side effects is sent once.
	web := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { io.WriteString(w, "web") }))
	defer web.Close()
	network = newCensor(t, web.Listener.Addr().String(), false, inOneSegment)
	if reply, err := fetch(newOpen(serverless, nil), network.port(), nil, 0); err != nil || reply != "web" {
		t.Fatal(reply, err)
	}
	network = newCensor(t, web.Listener.Addr().String(), false, func([][]byte) bool { return true })
	if _, err := fetch(newOpen(serverless, nil), network.port(), nil, 5); err == nil || network.count.Load() != 1 {
		t.Fatal("a request with a body was repeated", network.count.Load())
	}
	network = newCensor(t, web.Listener.Addr().String(), false, func([][]byte) bool { return true })
	if _, err := fetch(newOpen(serverless, nil), network.port(), settings, 0); err == nil || int(network.count.Load()) != len(serverless) {
		t.Fatal("every form should be tried once", network.count.Load())
	}
}

// A network that drops every divided form without a reply.
func TestSilentNetworkIsRemembered(t *testing.T) {
	swap[resolver.Resolver](t, &resolver.DirectHostResolver, fixed{domain: "127.0.0.1"})
	swap(t, &answerTime, 500*time.Millisecond)
	server, settings := secureServer(t)
	network := newCensor(t, server, true, func(s [][]byte) bool { return refusesDividedRecord(s) || len(s) > 1 })
	o := newOpen(serverless, nil)
	conn, err := o.DialContext(context.Background(), &C.Metadata{NetWork: C.TCP, Host: domain, DstPort: network.port()})
	if err != nil {
		t.Fatal(err)
	}
	ended := make(chan struct{})
	go func() {
		io.Copy(io.Discard, conn)
		close(ended)
	}()
	conn.Write(clientHello(t, domain, nil))
	for end := time.Now().Add(4 * time.Second); o.recall("blocked.example") != 2; time.Sleep(2 * time.Millisecond) {
		if time.Now().After(end) {
			t.Fatal("other connections would wait for the refused forms as well")
		}
	}
	conn.Close() // the app gives up before the reply
	<-ended
	before := network.count.Load()
	if reply, err := fetch(o, network.port(), settings, 10); err != nil || reply != "POST "+domain+" 10" ||
		network.count.Load() != before+2 || o.recall("blocked.example") != 3 {
		t.Fatal("the next connection started again", reply, err, network.count.Load()-before)
	}
}

func TestLateSegmentKeepsLifetime(t *testing.T) {
	for _, address := range []string{"127.0.0.1:0", "[::1]:0"} {
		l, err := net.Listen("tcp", address)
		if err != nil {
			t.Skip("no loopback ", address)
		}
		defer l.Close()
		conn, err := net.Dial("tcp", l.Addr().String())
		if err != nil {
			t.Fatal(err)
		}
		defer conn.Close()
		level, option := syscall.IPPROTO_IP, syscall.IP_TTL
		if address[0] == '[' {
			level, option = syscall.IPPROTO_IPV6, syscall.IPV6_UNICAST_HOPS
		}
		lifetime := func() (value int) {
			raw, _ := conn.(*net.TCPConn).SyscallConn()
			raw.Control(func(fd uintptr) { value, _ = syscall.GetsockoptInt(int(fd), level, option) })
			return
		}
		usual := lifetime()
		restore := expire(conn)
		if usual == 1 || lifetime() != 1 { // macOS reports the IPv6 default as -1
			t.Fatal("lifetime not shortened", usual)
		}
		if restore(); lifetime() != usual {
			t.Fatal("lifetime not restored")
		}
	}
	client, server := net.Pipe()
	defer client.Close()
	defer server.Close()
	expire(client)()
}

// node is a stand-in for the automatic group. It reaches the server past the censor.
type nodeStub struct {
	*outbound.Direct
	server string
	count  atomic.Int32
	last   C.Metadata
}

func (n *nodeStub) DialContext(ctx context.Context, m *C.Metadata) (C.Conn, error) {
	n.count.Add(1)
	n.last = *m
	conn, err := dialer.DialContext(ctx, "tcp4", n.server)
	if err != nil {
		return nil, err
	}
	return outbound.NewConn(conn, n), nil
}

func TestBlockedSiteMovesToNode(t *testing.T) {
	swap[resolver.Resolver](t, &resolver.DirectHostResolver, fixed{domain: "127.0.0.1"})
	server, settings := secureServer(t)
	node := &nodeStub{Direct: outbound.NewDirect(), server: server}
	free := newCensor(t, server, false, func([][]byte) bool { return false })
	o := newOpen(detect, node)
	if reply, err := fetch(o, free.port(), settings, 10); err != nil || reply != "POST "+domain+" 10" || node.count.Load() != 0 {
		t.Fatal("an open site left the direct route", err)
	}
	network := newCensor(t, server, false, inOneRecord)
	for range 2 {
		if reply, err := fetch(o, network.port(), settings, 100_000); err != nil || reply != "POST "+domain+" 100000" {
			t.Fatal(reply, err)
		}
	}
	if network.count.Load() != 1 || node.count.Load() != 2 || node.last.Host != domain || node.last.DstPort != network.port() {
		t.Fatal("the node was not remembered or received another target")
	}
	// An address that cannot be reached at all.
	closed, _ := net.Listen("tcp4", "127.0.0.1:0")
	port := uint16(closed.Addr().(*net.TCPAddr).Port)
	closed.Close()
	o = newOpen(detect, node)
	if reply, err := fetch(o, port, settings, 0); err != nil || reply != "GET "+domain+" 0" || o.recall("blocked.example") != 1 {
		t.Fatal("unreachable address did not use the node", err)
	}
	node.server = network.Addr().String()
	closed, _ = net.Listen("tcp4", "127.0.0.1:0")
	closed.Close()
	node.server = closed.Addr().String()
	if _, err := fetch(o, port, settings, 0); err == nil || o.recall("blocked.example") != 0 {
		t.Fatal("a dead node is still remembered")
	}
}

func TestSilentNetworkAndClose(t *testing.T) {
	swap[resolver.Resolver](t, &resolver.DirectHostResolver, fixed{domain: "127.0.0.1"})
	server, settings := secureServer(t)
	network := newCensor(t, server, true, func([][]byte) bool { return true })
	conn, err := newOpen(serverless, nil).DialContext(context.Background(), &C.Metadata{NetWork: C.TCP, Host: domain, DstPort: network.port()})
	if err != nil {
		t.Fatal(err)
	}
	done := make(chan error, 1)
	go func() { done <- tls.Client(conn, settings).Handshake() }()
	select {
	case <-done:
		t.Fatal("no wait for a reply")
	case <-time.After(150 * time.Millisecond):
	}
	started := time.Now()
	conn.Close()
	select {
	case err := <-done:
		if err == nil || time.Since(started) > time.Second || network.count.Load() != 1 {
			t.Fatal("a closed connection was repeated")
		}
	case <-time.After(2 * time.Second):
		t.Fatal("close does not stop the wait")
	}
	// The reader's own deadline wins over the wait for a reply.
	conn, err = newOpen(serverless, nil).DialContext(context.Background(), &C.Metadata{NetWork: C.TCP, Host: domain, DstPort: network.port()})
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	conn.SetReadDeadline(time.Now().Add(100 * time.Millisecond))
	conn.Write(clientHello(t, domain, nil))
	if _, err = conn.Read(make([]byte, 1)); !errors.Is(err, os.ErrDeadlineExceeded) {
		t.Fatal(err)
	}
}

func TestOtherProtocols(t *testing.T) {
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer l.Close()
	go func() {
		for {
			conn, err := l.Accept()
			if err != nil {
				return
			}
			go func() {
				defer conn.Close()
				io.WriteString(conn, "220 ready\n") // the server speaks first
				all, _ := io.ReadAll(conn)
				fmt.Fprintf(conn, "%d", len(all))
			}()
		}
	}()
	for _, text := range []string{"HELO x\n", "\x16\x03\x01", string(clientHello(t, domain, nil)[:200])} {
		conn, err := newOpen(serverless, nil).DialContext(context.Background(), &C.Metadata{NetWork: C.TCP,
			DstIP: netip.MustParseAddr("127.0.0.1"), DstPort: uint16(l.Addr().(*net.TCPAddr).Port)})
		if err != nil {
			t.Fatal(err)
		}
		conn.SetDeadline(time.Now().Add(5 * time.Second))
		io.WriteString(conn, text)
		reader := bufio.NewReader(conn)
		if line, err := reader.ReadString('\n'); err != nil || line != "220 ready\n" {
			t.Fatal(line, err)
		}
		io.WriteString(conn, "more")
		var half func(any) interface{ CloseWrite() error }
		half = func(c any) interface{ CloseWrite() error } {
			if w, ok := c.(interface{ CloseWrite() error }); ok {
				return w
			}
			return half(c.(interface{ Upstream() any }).Upstream())
		}
		if err := half(conn).CloseWrite(); err != nil {
			t.Fatal(err)
		}
		if count, err := io.ReadAll(reader); err != nil || string(count) != fmt.Sprint(len(text)+4) {
			t.Fatalf("%q %v instead of %d", count, err, len(text)+4)
		}
		conn.Close()
	}
}

// Bytes that only resemble a hello must not be held forever when the server waits for them.
func TestUnfinishedHello(t *testing.T) {
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer l.Close()
	go func() {
		conn, err := l.Accept()
		if err != nil {
			return
		}
		defer conn.Close()
		io.CopyN(conn, conn, 6)
	}()
	conn, err := newOpen(serverless, nil).DialContext(context.Background(), &C.Metadata{NetWork: C.TCP,
		DstIP: netip.MustParseAddr("127.0.0.1"), DstPort: uint16(l.Addr().(*net.TCPAddr).Port)})
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(3 * time.Second))
	io.WriteString(conn, "\x16\x03\x01")
	reply := make([]byte, 6)
	if _, err := io.ReadFull(conn, reply[:3]); err != nil {
		t.Fatal("held bytes were never sent: ", err)
	}
	io.WriteString(conn, "abc")
	if _, err := io.ReadFull(conn, reply[3:]); err != nil || string(reply) != "\x16\x03\x01abc" {
		t.Fatalf("%q %v", reply, err)
	}
}

// ---- DNS ----

type failing struct {
	fixed
	count atomic.Int32
}

func (f *failing) LookupIPv4(ctx context.Context, _ string) ([]netip.Addr, error) {
	f.count.Add(1)
	return nil, errors.New("blocked")
}
func (f *failing) LookupIPv6(ctx context.Context, h string) ([]netip.Addr, error) {
	return f.LookupIPv4(ctx, h)
}

// quiet never answers.
type quiet struct{ failing }

func (q *quiet) LookupIPv4(ctx context.Context, _ string) ([]netip.Addr, error) {
	q.count.Add(1)
	<-ctx.Done()
	return nil, ctx.Err()
}

func TestOrderedDNS(t *testing.T) {
	first, second := fixed{"a.example": "192.0.2.1"}, fixed{"a.example": "192.0.2.2", "b.example": "192.0.2.3"}
	o := &ordered{Resolver: first, second: second, gate: new(gate)}
	if ips, err := o.LookupIP(context.Background(), "a.example"); err != nil || len(ips) != 1 || ips[0].String() != "192.0.2.1" {
		t.Fatal("encrypted answer replaced", ips, err)
	}
	if _, err := o.LookupIP(context.Background(), "b.example"); !errors.Is(err, resolver.ErrIPNotFound) {
		t.Fatal("a missing name was asked again in the clear")
	}
	dead := &failing{}
	o = &ordered{Resolver: dead, second: second, gate: new(gate)}
	for range 3 {
		if ips, err := o.LookupIPv4(context.Background(), "b.example"); err != nil || ips[0].String() != "192.0.2.3" {
			t.Fatal("no fallback", err)
		}
	}
	if dead.count.Load() != 1 {
		t.Fatal("every lookup waits for a dead server")
	}
	alone := &ordered{Resolver: dead, gate: new(gate)}
	if _, err := alone.LookupIPv4(context.Background(), "b.example"); err == nil || alone.down.Load() {
		t.Fatal("fallback without a server")
	}
	// Another resolver of the session knows it too. After a minute one lookup looks again without waiting.
	shared := &ordered{Resolver: first, second: second, gate: o.gate}
	if ips, err := shared.LookupIPv4(context.Background(), "a.example"); err != nil || ips[0].String() != "192.0.2.2" {
		t.Fatal("the state is not shared", ips, err)
	}
	shared.again.Store(time.Now().Add(-time.Second).UnixNano())
	if ips, err := shared.LookupIPv4(context.Background(), "a.example"); err != nil || ips[0].String() != "192.0.2.2" {
		t.Fatal("a lookup waits for the new look", ips, err)
	}
	for end := time.Now().Add(3 * time.Second); shared.down.Load(); time.Sleep(time.Millisecond) {
		if time.Now().After(end) {
			t.Fatal("the encrypted servers are never used again")
		}
	}
	if ips, _ := shared.LookupIPv4(context.Background(), "a.example"); ips[0].String() != "192.0.2.1" {
		t.Fatal("still in the clear", ips)
	}
	// A network that drops the encrypted requests leaves time for the second resolver.
	silent := &quiet{}
	o = &ordered{Resolver: silent, second: second, gate: new(gate)}
	ctx, cancel := context.WithTimeout(context.Background(), 400*time.Millisecond)
	defer cancel()
	if ips, err := o.LookupIPv4(ctx, "b.example"); err != nil || ips[0].String() != "192.0.2.3" || !o.down.Load() {
		t.Fatal("the silent servers used all the time", err)
	}
	// An app that gives up says nothing about the servers.
	o = &ordered{Resolver: silent, second: second, gate: new(gate)}
	ctx, cancel = context.WithCancel(context.Background())
	time.AfterFunc(20*time.Millisecond, cancel)
	if _, err := o.LookupIPv4(ctx, "b.example"); err == nil || o.down.Load() {
		t.Fatal("a cancelled lookup closed the encrypted servers", err)
	}
}

// Only the home network's own DNS knows its devices, and no other server should learn their names.
func TestHomeDevices(t *testing.T) {
	for host, want := range map[string]bool{"router.lan": true, "NAS.Local.": true, "lan": true, "a.b.home.arpa": true,
		"wlan": false, "lan.example": false, "home.arpa.example": false, "": false} {
		if atHome(host) != want {
			t.Errorf("%q: %v", host, !want)
		}
	}
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer l.Close()
	outside := &failing{}
	o := &ordered{Resolver: outside, second: outside, home: fixed{"router.lan": "127.0.0.1"}, gate: new(gate)}
	swap[resolver.Resolver](t, &resolver.DirectHostResolver, o)
	cfg, err := openRequest{Everything: true}.config(checkOnly, []map[string]any{example(t, "vless")})
	if err != nil {
		t.Fatal(err)
	}
	// The core keeps the name next to the address that the app asked for.
	conn, err := cfg.Proxies["DIRECT"].DialContext(context.Background(), &C.Metadata{NetWork: C.TCP, Host: "router.lan",
		DNSMode: C.DNSMapping, DstIP: netip.MustParseAddr("127.0.0.1"), DstPort: uint16(l.Addr().(*net.TCPAddr).Port)})
	if err != nil || outside.count.Load() != 0 {
		t.Fatal("a home device is not reachable by name", err, outside.count.Load())
	}
	conn.Close()
	names, sites := openRequest{Nodes: []map[string]any{{}}, Resolvers: []string{"192.0.2.53"}}.resolvers()
	if names.home == nil || sites.home == nil || names.second == nil || sites.second == nil {
		t.Fatal("home names have no resolver")
	}
	// Otherwise sites are asked in the clear, or the first of them waits for servers known to be silent.
	if sites.second == sites.home || sites.gate != names.gate {
		t.Fatal("wrong fallback for sites")
	}
}

func dnsServer(t *testing.T) *httptest.Server {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		if encoded := r.URL.Query().Get("dns"); encoded != "" {
			body, _ = base64.RawURLEncoding.DecodeString(encoded)
		}
		q := new(dns.Msg)
		if q.Unpack(body) != nil {
			return
		}
		a := new(dns.Msg).SetReply(q)
		if q.Question[0].Qtype == dns.TypeA {
			record, _ := dns.NewRR(q.Question[0].Name + " 60 IN A 192.0.2.7")
			a.Answer = []dns.RR{record}
		}
		packed, _ := a.Pack()
		w.Header().Set("Content-Type", "application/dns-message")
		w.Write(packed)
	}))
	t.Cleanup(server.Close)
	return server
}

// Where the encrypted servers are blocked, sites resolve through the node and never in the clear.
func TestDNSThroughNode(t *testing.T) {
	address := dnsServer(t).Listener.Addr().String()
	pastCensor.Store(&address)
	raw, _ := json.Marshal(nodes(t)[0])
	node, err := clean(parsed(t, string(raw)), "n0")
	if err != nil {
		t.Fatal(err)
	}
	swap(t, &secureDNS, []string{fmt.Sprintf("http://%s:%d/dns-query", farDNS, freePort(t))})
	t.Chdir(t.TempDir())
	C.SetHomeDir(".")
	r := openRequest{Nodes: []map[string]any{node}, Resolvers: []string{"127.0.0.1"}}
	cfg, err := r.config(checkOnly, r.Nodes)
	if err != nil {
		t.Fatal(err)
	}
	_, sites := r.resolvers()
	r.begin(cfg, fixed{}, sites)
	if ips, err := resolver.DirectHostResolver.LookupIPv4(context.Background(), "a.example"); err != nil || ips[0].String() != "192.0.2.7" {
		t.Fatal("the node was not asked", ips, err)
	}
}

// WireGuard asks the default resolver about every site. Without a fallback there it would
// look dead wherever the encrypted servers are blocked. The full mode asks only through the node.
func TestWireGuardFindsSites(t *testing.T) {
	origin := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(204) }))
	defer origin.Close()
	swap(t, &testURL, origin.URL+"/generate_204")
	t.Chdir(t.TempDir())
	C.SetHomeDir(".")
	defer func() {
		quiet, _ := openRequest{}.config(checkOnly, nil)
		executor.ApplyConfig(quiet, true)
	}()
	for _, everything := range []bool{false, true} {
		r := openRequest{Nodes: []map[string]any{{}}, Everything: everything}
		cfg, err := r.config(checkOnly, []map[string]any{example(t, "vless")})
		if err != nil {
			t.Fatal(err)
		}
		cfg.Providers = nil
		sites := &fixed{"a.example": "192.0.2.1"}
		r.begin(cfg, fixed{}, sites)
		if (resolver.DefaultResolver == resolver.Resolver(sites)) == everything {
			t.Fatal("wrong resolver for the names of sites, full mode ", everything)
		}
	}
}

// The real client asks the pinned HTTPS server first and the network's resolver after a failure.
func TestSecureDNSClient(t *testing.T) {
	server := dnsServer(t)
	swap(t, &secureDNS, []string{server.URL + "/dns-query"})
	names, _ := openRequest{}.resolvers()
	ips, err := names.LookupIPv4(context.Background(), "a.example")
	if err != nil || len(ips) != 1 || ips[0].String() != "192.0.2.7" {
		t.Fatal(ips, err)
	}
	if names, sites := (openRequest{Resolvers: []string{"192.0.2.53", "bad"}}).resolvers(); names.second == nil || sites != names {
		t.Fatal("the network's resolver is not available")
	}
}

// ---- Selection ----

type slow struct {
	C.Proxy
	delay   int
	running *atomic.Int32
	most    *atomic.Int32
}

func (s slow) URLTest(ctx context.Context, _ string, _ utils.IntRanges[uint16]) (uint16, error) {
	if now := s.running.Add(1); now > s.most.Load() {
		s.most.Store(now)
	}
	defer s.running.Add(-1)
	if s.delay == 0 {
		return 0, errors.New("no answer")
	}
	select {
	case <-time.After(time.Duration(s.delay) * time.Millisecond):
		return uint16(s.delay), nil
	case <-ctx.Done():
		return 0, ctx.Err()
	}
}

func TestSurvey(t *testing.T) {
	list := func(delays ...int) (map[int]C.Proxy, *atomic.Int32) {
		running, most := new(atomic.Int32), new(atomic.Int32)
		proxies := map[int]C.Proxy{}
		for at, delay := range delays {
			proxies[at] = slow{delay: delay, running: running, most: most}
		}
		return proxies, most
	}
	url := func(int) string { return "" }
	ignore := func([]tested) {}
	many := make([]int, 60)
	for i := range many {
		many[i] = 3 + i%2
	}
	proxies, most := list(many...)
	if rows := survey(context.Background(), time.Second, proxies, url, 0, ignore); len(rows) != 60 || most.Load() > parallel || most.Load() < 2 {
		t.Fatal("not every node was tested, or too many at once", len(rows), most.Load())
	}
	proxies, _ = list(0, 20, 0, 5000, 30, 5000)
	started := time.Now()
	if rows := survey(context.Background(), time.Second, proxies, url, 2, ignore); time.Since(started) > time.Second || len(rows) < 4 {
		t.Fatal("enough answers did not stop the test", rows)
	}
	if rows := survey(context.Background(), time.Second, nil, url, 0, ignore); len(rows) != 0 {
		t.Fatal("empty list")
	}
}

type broken struct{ C.Proxy }

func (broken) URLTest(context.Context, string, utils.IntRanges[uint16]) (uint16, error) {
	panic("the core")
}

func TestOneNodeCannotStopTheTest(t *testing.T) {
	rows := survey(context.Background(), time.Second, map[int]C.Proxy{0: broken{}, 1: &stubborn{}}, func(int) string { return "" }, 0, func([]tested) {})
	if len(rows) != 2 || rows[0].delay+rows[1].delay != 7 {
		t.Fatal(rows)
	}
}

type ordering struct {
	C.Proxy
	calls []string
}

func (o *ordering) DialContext(_ context.Context, m *C.Metadata) (C.Conn, error) {
	o.calls = append(o.calls, m.NetWork.String()+" "+m.RemoteAddress())
	return nil, errors.New("no answer")
}
func (o *ordering) URLTest(context.Context, string, utils.IntRanges[uint16]) (uint16, error) {
	o.calls = append(o.calls, "test")
	return 7, nil
}

// The real race needs luck, TestWireGuardServer shows it only sometimes.
func TestWireGuardIsWokenByTCP(t *testing.T) {
	node := &ordering{}
	delay, err := woken{node}.URLTest(context.Background(), "http://a.example/", nil)
	if err != nil || delay != 7 || !slices.Equal(node.calls, []string{"tcp 1.1.1.1:443", "test"}) {
		t.Fatal(node.calls, err)
	}
}

type stubborn struct {
	C.Proxy
	failures int
	times    int
}

func (s *stubborn) URLTest(context.Context, string, utils.IntRanges[uint16]) (uint16, error) {
	if s.times++; s.times <= s.failures {
		return 0, errors.New("handshake limit")
	}
	return 7, nil
}

// The key of a minute ago is asked first, so a long list does not hide it.
func TestPreferredNodeIsTestedFirst(t *testing.T) {
	proxies := map[int]C.Proxy{}
	for at := range 60 {
		proxies[at] = slow{delay: 400, running: new(atomic.Int32), most: new(atomic.Int32)}
	}
	proxies[57] = slow{delay: 5, running: new(atomic.Int32), most: new(atomic.Int32)}
	rows := survey(context.Background(), time.Second, proxies, func(int) string { return "" }, keep, func([]tested) {}, 57)
	if len(rows) == 0 || rows[0].at != 57 || len(rows) > 2*parallel {
		t.Fatal(rows)
	}
}

// farSide is the server of a node. It reaches the blocked site past the local network.
type farSide struct{ C.Tunnel }

var (
	pastCensor atomic.Pointer[string]
	farDNS     = netip.MustParseAddr("127.0.0.2") // nothing listens there on this side
)

func (farSide) HandleTCPConn(conn net.Conn, m *C.Metadata) {
	defer conn.Close()
	address := m.RemoteAddress()
	if m.Host == domain || m.DstIP == farDNS {
		address = *pastCensor.Load()
	}
	next, err := net.Dial("tcp", address)
	if err != nil {
		return
	}
	defer next.Close()
	go io.Copy(next, conn)
	io.Copy(conn, next)
}
func (farSide) HandleUDPPacket(packet C.UDPPacket, _ *C.Metadata) { packet.Drop() }
func (farSide) NatTable() C.NatTable                              { return nil }

func freePort(t *testing.T) int {
	for {
		l, err := net.Listen("tcp4", "127.0.0.1:0")
		if err != nil {
			t.Fatal(err)
		}
		port := l.Addr().(*net.TCPAddr).Port
		packet, err := net.ListenPacket("udp4", l.Addr().String())
		l.Close()
		if err == nil {
			packet.Close()
			return port
		}
	}
}

const testUUID = "b831381d-6324-4d53-ad4f-8cda48b30811"

// nodes starts one real Mihomo server per protocol and returns the matching client entries.
func nodes(t *testing.T) []map[string]any {
	secure, _ := secureServer(t)
	pair := httptest.NewUnstartedServer(nil)
	pair.StartTLS()
	pair.Close()
	key, _ := x509.MarshalPKCS8PrivateKey(pair.TLS.Certificates[0].PrivateKey)
	certificate := string(pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: pair.Certificate().Raw}))
	private := string(pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: key}))
	reality, _ := ecdh.X25519().GenerateKey(rand.Reader)
	encode := base64.RawURLEncoding.EncodeToString
	login := map[string]string{testUUID: "Example-Key1"}
	result := []map[string]any{}
	add := func(in, out map[string]any) {
		port := freePort(t)
		in["name"], in["listen"], in["port"] = fmt.Sprint(in["type"], len(result)), "127.0.0.1", fmt.Sprint(port)
		inbound, err := listener.ParseListener(in)
		if err != nil {
			t.Fatal(in["type"], err)
		}
		if err = inbound.Listen(farSide{}); err != nil {
			t.Fatal(in["type"], err)
		}
		t.Cleanup(func() { inbound.Close() })
		out["server"], out["port"] = "127.0.0.1", port
		result = append(result, out)
	}
	add(map[string]any{"type": "vless", "users": []any{map[string]any{"uuid": testUUID, "flow": "xtls-rprx-vision"}},
		"reality-config": map[string]any{"dest": secure, "private-key": encode(reality.Bytes()), "short-id": []string{"10f897e26c4b9478"},
			"server-names": []string{domain}}},
		map[string]any{"type": "vless", "uuid": testUUID, "flow": "xtls-rprx-vision", "tls": true, "servername": domain,
			"client-fingerprint": "chrome", "reality-opts": map[string]any{"public-key": encode(reality.PublicKey().Bytes()), "short-id": "10f897e26c4b9478"}})
	add(map[string]any{"type": "vmess", "users": []any{map[string]any{"uuid": testUUID}}, "ws-path": "/x"},
		map[string]any{"type": "vmess", "uuid": testUUID, "alterId": 0, "cipher": "auto", "network": "ws", "ws-opts": map[string]any{"path": "/x"}})
	add(map[string]any{"type": "trojan", "users": []any{map[string]any{"password": "Example-Key1"}}, "certificate": certificate, "private-key": private},
		map[string]any{"type": "trojan", "password": "Example-Key1", "sni": "example.com", "skip-cert-verify": true})
	add(map[string]any{"type": "shadowsocks", "cipher": "2022-blake3-aes-128-gcm", "password": "AAAAAAAAAAAAAAAAAAAAAA=="},
		map[string]any{"type": "ss", "cipher": "2022-blake3-aes-128-gcm", "password": "AAAAAAAAAAAAAAAAAAAAAA=="})
	add(map[string]any{"type": "hysteria2", "users": login, "certificate": certificate, "private-key": private, "obfs": "salamander", "obfs-password": "x1y2"},
		map[string]any{"type": "hysteria2", "password": "Example-Key1", "sni": "example.com", "skip-cert-verify": true, "obfs": "salamander", "obfs-password": "x1y2"})
	add(map[string]any{"type": "tuic", "users": login, "certificate": certificate, "private-key": private, "alpn": []string{"h3"}},
		map[string]any{"type": "tuic", "uuid": testUUID, "password": "Example-Key1", "sni": "example.com", "skip-cert-verify": true, "alpn": []string{"h3"}})
	add(map[string]any{"type": "anytls", "users": login, "certificate": certificate, "private-key": private},
		map[string]any{"type": "anytls", "password": "Example-Key1", "sni": "example.com", "skip-cert-verify": true})
	return result
}

// loopBind carries a WireGuard server without a socket outside loopback.
type loopBind struct{ *net.UDPConn }

func (b *loopBind) Open(uint16) ([]conn.ReceiveFunc, uint16, error) {
	socket, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		return nil, 0, err
	}
	b.UDPConn = socket
	receive := func(packets [][]byte, sizes []int, from []conn.Endpoint) (int, error) {
		n, address, err := socket.ReadFromUDPAddrPort(packets[0])
		sizes[0], from[0] = n, &conn.StdNetEndpoint{AddrPort: address}
		return 1, err
	}
	return []conn.ReceiveFunc{receive}, uint16(socket.LocalAddr().(*net.UDPAddr).Port), nil
}

func (b *loopBind) Close() error {
	if b.UDPConn == nil {
		return nil
	}
	return b.UDPConn.Close()
}

func (b *loopBind) Send(packets [][]byte, to conn.Endpoint) error {
	for _, packet := range packets {
		if _, err := b.WriteToUDPAddrPort(packet, to.(*conn.StdNetEndpoint).AddrPort); err != nil {
			return err
		}
	}
	return nil
}
func (*loopBind) SetMark(uint32) error { return nil }
func (*loopBind) BatchSize() int       { return 1 }
func (*loopBind) ParseEndpoint(text string) (conn.Endpoint, error) {
	address, err := netip.ParseAddrPort(text)
	return &conn.StdNetEndpoint{AddrPort: address}, err
}

// inside is what the server of the tunnel offers: one web server for every address, and DNS.
type inside struct{ web string }

func (i inside) NewConnection(_ context.Context, c net.Conn, m M.Metadata) error {
	defer c.Close()
	next, err := net.Dial("tcp4", i.web)
	if err != nil || m.Destination.Addr.String() != "192.0.2.7" {
		return err
	}
	defer next.Close()
	go io.Copy(next, c)
	io.Copy(c, next)
	return nil
}

func (i inside) NewPacket(_ context.Context, _ netip.AddrPort, packet *buf.Buffer, m M.Metadata, init func(N.PacketConn) N.PacketWriter) {
	defer packet.Release()
	q := new(dns.Msg)
	if m.Destination.Port != 53 || q.Unpack(packet.Bytes()) != nil {
		return
	}
	a := new(dns.Msg).SetReply(q)
	if q.Question[0].Qtype == dns.TypeA {
		record, _ := dns.NewRR(q.Question[0].Name + " 60 IN A 192.0.2.7")
		a.Answer = []dns.RR{record}
	}
	packed, _ := a.Pack()
	init(nil).WritePacket(buf.As(packed), m.Destination)
}

// A real server for WireGuard and both generations of AmneziaWG.
func TestWireGuardServer(t *testing.T) {
	origin := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(204) }))
	defer origin.Close()
	const old = `{"jc":4,"jmin":40,"jmax":70,"s1":86,"s2":57,"h1":"1234567","h2":"2345678","h3":"3456789","h4":"4567890"}`
	// The pinned AmneziaWG drops a data packet as long as a handshake one: 32+s4+16n against 148+s1, 92+s2, 64+s3.
	// These numbers never meet.
	const recent = `{"jc":3,"jmin":10,"jmax":50,"s1":25,"s2":30,"s3":15,"s4":8,"h1":"100-200","h2":"300-400","h3":"500-600","h4":"700-800",
		"i1":"<b 0xc0ff><r 16>"}`
	for name, tc := range map[string]struct {
		server, client string
		works          bool
	}{
		"WireGuard":      {"{}", "", true},
		"AmneziaWG":      {old, old, true},
		"AmneziaWG 2":    {recent, recent, true},
		"other settings": {old, recent, false},
		"hidden server":  {old, "", false},
	} {
		t.Run(name, func(t *testing.T) {
			ours, _ := ecdh.X25519().GenerateKey(rand.Reader)
			theirs, _ := ecdh.X25519().GenerateKey(rand.Reader)
			stack, err := wireguard.NewStackDevice([]netip.Prefix{netip.MustParsePrefix("10.7.0.1/24")}, 1408)
			if err != nil {
				t.Fatal(err)
			}
			if err = stack.RegisterForward(wireguard.ForwardOptions{Handler: inside{origin.Listener.Addr().String()}}); err != nil {
				t.Fatal(err)
			}
			bind := &loopBind{}
			server := amnezia.NewDevice(stack, bind, device.NewLogger(device.LogLevelSilent, ""), 0)
			defer server.Close()
			settings := fmt.Sprintf("private_key=%x\n", theirs.Bytes())
			for key, value := range parsed(t, tc.server) {
				if key != "i1" { // only the client sends it
					settings += fmt.Sprintf("%s=%v\n", key, value)
				}
			}
			settings += fmt.Sprintf("public_key=%x\nallowed_ip=10.7.0.2/32\n", ours.PublicKey().Bytes())
			if err = server.IpcSet(settings); err != nil {
				t.Fatal(err)
			}
			if err = server.Up(); err != nil {
				t.Fatal(err)
			}
			encode := base64.StdEncoding.EncodeToString
			raw := parsed(t, `{"type":"wireguard","server":"127.0.0.1","ip":"10.7.0.2","dns":["10.7.0.1"],"remote-dns-resolve":true}`)
			raw["port"], raw["private-key"], raw["public-key"] = float64(bind.LocalAddr().(*net.UDPAddr).Port), encode(ours.Bytes()), encode(theirs.PublicKey().Bytes())
			if tc.client != "" {
				raw["amnezia-wg-option"] = parsed(t, tc.client)
			}
			node, err := clean(raw, "n0")
			if err != nil {
				t.Fatal(err)
			}
			proxy, err := adapter.ParseProxy(node)
			if err != nil {
				t.Fatal(err)
			}
			defer proxy.Close()
			limit := 5 * time.Second
			if !tc.works {
				limit = 500 * time.Millisecond
			}
			ctx, cancel := context.WithTimeout(context.Background(), limit)
			defer cancel()
			if _, err = (woken{proxy}).URLTest(ctx, "http://a.example/generate_204", nil); (err == nil) != tc.works {
				t.Fatal("wrong result", err)
			}
		})
	}
}

type frames struct {
	reports []report
	result  byte
}

// follow reads the replies of a session in the way the app does.
func follow(t *testing.T, conn io.Reader, bind func()) (f frames) {
	for {
		var tag [1]byte
		if _, err := io.ReadFull(conn, tag[:]); err != nil {
			return
		}
		switch tag[0] {
		case 'S':
			var size [2]byte
			io.ReadFull(conn, size[:])
			body := make([]byte, binary.BigEndian.Uint16(size[:]))
			io.ReadFull(conn, body)
			var r report
			if json.Unmarshal(body, &r) != nil {
				t.Fatalf("invalid report %q", body)
			}
			f.reports = append(f.reports, r)
		case 'B':
			bind()
		default:
			f.result = tag[0]
			return
		}
	}
}

// A child process runs the actual handoff: framed request, socket approval,
// reports and result. The parent below is the stand-in for Android.
func TestMain(m *testing.M) {
	if path := os.Getenv("PWB_TEST_ENGINE"); path != "" {
		testURL, siteURLs = os.Getenv("PWB_TEST_URL"), []string{os.Getenv("PWB_TEST_URL"), "http://127.0.0.1:1/"}
		nowhereElse()
		if raw, err := os.ReadFile(os.Getenv("PWB_TEST_ROOT")); err == nil {
			certificate, _ := x509.ParseCertificate(raw)
			testRoots = x509.NewCertPool()
			testRoots.AddCert(certificate)
		}
		conn, err := net.DialUnix("unix", nil, &net.UnixAddr{Name: path, Net: "unix"})
		if err != nil {
			os.Exit(3)
		}
		run(conn)
		os.Exit(0)
	}
	os.Exit(m.Run())
}

// nowhereElse keeps the search for a reason on loopback, where nothing listens on port 443.
func nowhereElse() {
	approvedSites, controlSites = map[string][]string{"RU": {"127.0.0.1"}}, []string{"127.0.0.1"}
}

func TestOpenCheckProcess(t *testing.T) {
	origin := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(204) }))
	defer origin.Close()
	list := nodes(t)
	working := len(list)
	list = append(list, map[string]any{"type": "trojan", "server": "127.0.0.1", "port": freePort(t), "password": "x"},
		map[string]any{"type": "vless", "server": "127.0.0.1", "port": 1, "uuid": testUUID, "dialer-proxy": "DIRECT"},
		map[string]any{"type": "vless", "server": "127.0.0.1", "port": 1, "uuid": testUUID, "reality-opts": map[string]any{"public-key": "bad"}, "tls": true})
	ask := func(r openRequest, tunnel bool) (frames, int) {
		t.Chdir(t.TempDir())
		l, err := net.ListenUnix("unix", &net.UnixAddr{Name: "s", Net: "unix"})
		if err != nil {
			t.Fatal(err)
		}
		defer l.Close()
		child := exec.Command(os.Args[0])
		child.Env = append(os.Environ(), "PWB_TEST_ENGINE=s", "PWB_TEST_URL="+origin.URL+"/generate_204")
		if err := child.Start(); err != nil {
			t.Fatal(err)
		}
		defer child.Wait()
		defer child.Process.Kill()
		l.SetDeadline(time.Now().Add(10 * time.Second))
		conn, err := l.AcceptUnix()
		if err != nil {
			t.Fatal(err)
		}
		defer conn.Close()
		conn.SetDeadline(time.Now().Add(15 * time.Second))
		body, _ := json.Marshal(r)
		if tunnel {
			file, _ := os.Open(os.DevNull) // no TUN, so the child ends after the selection
			defer file.Close()
			conn.WriteMsgUnix([]byte{3}, syscall.UnixRights(int(file.Fd())), nil)
		} else {
			conn.Write([]byte{4})
		}
		conn.Write(append(binary.BigEndian.AppendUint32(nil, uint32(len(body))), body...))
		binds := 0
		return follow(t, conn, func() {
			binds++
			conn.Write([]byte{'B'})
		}), binds
	}
	check := func(r openRequest) (frames, int) { return ask(r, false) }
	f, binds := check(openRequest{Nodes: list, Pick: -1})
	if f.result != '+' || binds < working || len(f.reports) == 0 {
		t.Fatal("check failed", f, binds)
	}
	last := f.reports[len(f.reports)-1]
	if len(last.Rows) != len(list) || last.Now < 0 || last.Now >= working {
		t.Fatal("incomplete report", last)
	}
	for _, row := range last.Rows {
		if want := map[bool]string{true: "alive", false: "dead"}[row[0] < working]; (row[1] > 0) != (want == "alive") {
			t.Errorf("node %d (%v) should be %s, got %d", row[0], list[row[0]]["type"], want, row[1])
		}
		if row[0] > working && row[1] != -1 {
			t.Error("a refused node was tested", row)
		}
	}
	if f, _ = check(openRequest{Nodes: list[working:], Pick: -1}); f.result != '!' {
		t.Fatal("dead nodes passed", f)
	}
	// The key of a minute ago stays, even when another one is faster now.
	for prefer := 1; prefer <= 3; prefer++ {
		f, _ = ask(openRequest{Nodes: list[:3], Pick: -1, Prefer: prefer}, true)
		if last = f.reports[len(f.reports)-1]; last.Now != prefer-1 {
			t.Fatal("the address changed without a reason", prefer, last)
		}
	}
	// A node of a stranger is asked only when no own one answers, however fast it is.
	mixed := []map[string]any{list[0], list[2], list[working]}
	for _, tc := range []struct {
		spare []int
		first int
		rows  string
	}{{[]int{1, 2}, 0, "0"}, {[]int{0}, 1, "12"}, {[]int{0, 1}, 0, "012"}} {
		f, _ = ask(openRequest{Nodes: mixed, Pick: -1, Spare: tc.spare}, true)
		tested := ""
		last = f.reports[len(f.reports)-1]
		for at := range 3 {
			if slices.ContainsFunc(last.Rows, func(row [2]int) bool { return row[0] == at }) {
				tested += fmt.Sprint(at)
			}
		}
		if slices.Contains(tc.spare, 0) && slices.Contains(tc.spare, 1) {
			if last.Now == 2 || last.Now < 0 || tested != tc.rows {
				t.Fatal("the reserve was not used", tc, last)
			}
		} else if last.Now != tc.first || tested != tc.rows {
			t.Fatal("a stranger came first", tc, last)
		}
	}
	// Without nodes the check looks at sites through the direct outbound. The first one needs no bypass.
	f, _ = check(openRequest{Pick: -1})
	last = f.reports[len(f.reports)-1]
	if f.result != '+' || last.Now != -1 || len(last.Rows) != 2 || last.Rows[0][1] < 1 || last.Rows[1][1] != 0 ||
		fmt.Sprint(last.Forms) != "[[0 0]]" {
		t.Fatal("sites were not checked", f)
	}
	// When everything must use the nodes, dead ones keep the traffic closed and the reason is known.
	f, _ = ask(openRequest{Nodes: list[working : working+1], Pick: -1, Everything: true}, true)
	if f.result != '!' || f.reports[len(f.reports)-1].Why != "offline" {
		t.Fatal("dead nodes opened the tunnel", f)
	}
}

// A loopback proxy port replaces the TUN. Everything behind it is the shipped
// path, so a relay that bypasses the divided hello or the rules fails here.
func TestWholeCore(t *testing.T) {
	origin := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(204) }))
	defer origin.Close()
	swap(t, &testURL, origin.URL+"/generate_204")
	secure, settings := secureServer(t)
	pastCensor.Store(&secure)
	raw, _ := json.Marshal(nodes(t)[0])
	node, err := clean(parsed(t, string(raw)), "n0")
	if err != nil {
		t.Fatal(err)
	}
	t.Chdir(t.TempDir())
	C.SetHomeDir(".")
	request := openRequest{}
	defer func() {
		quiet, _ := openRequest{}.config(checkOnly, nil)
		executor.ApplyConfig(quiet, true)
	}()
	for _, tc := range []struct {
		name          string
		nodes         []map[string]any
		everything    bool
		first, second int32 // connections seen by the local network
	}{
		{"without a node", nil, false, 1, 1},
		{"blocked sites", []map[string]any{node}, false, 1, 0},
		{"everything", []map[string]any{node}, true, 0, 0},
	} {
		network := newCensor(t, secure, false, inOneRecord)
		request.Nodes, request.Everything = tc.nodes, tc.everything
		cfg, err := request.config(checkOnly, tc.nodes)
		if err != nil {
			t.Fatal(err)
		}
		cfg.General.MixedPort, cfg.General.BindAddress = freePort(t), "127.0.0.1"
		resolver.DefaultHostMapper = nil // the app starts a new process instead, so no placeholder is taken over
		stub := fixed{domain: "127.0.0.1"}
		if request.begin(cfg, stub, stub) {
			t.Fatal("a TUN without a descriptor")
		}
		proxy := &url.URL{Scheme: "http", Host: fmt.Sprintf("127.0.0.1:%d", cfg.General.MixedPort)}
		client := http.Client{Timeout: 10 * time.Second, Transport: &http.Transport{Proxy: http.ProxyURL(proxy),
			TLSClientConfig: settings, DisableKeepAlives: true}}
		// An app receives a placeholder for the name and connects to that address.
		ask := func(kind uint16) *dns.Msg {
			answer, err := resolver.DefaultService.ServeMsg(context.Background(), new(dns.Msg).SetQuestion(domain+".", kind))
			if err != nil {
				t.Fatal(err)
			}
			return answer
		}
		if len(ask(dns.TypeAAAA).Answer) != 0 || len(ask(dns.TypeHTTPS).Answer) != 0 {
			t.Fatal("an address outside the placeholders")
		}
		placeholder, _ := netip.AddrFromSlice(ask(dns.TypeA).Answer[0].(*dns.A).A.To4())
		if !placeholders.Contains(placeholder) {
			t.Fatal("the real address reached the app", placeholder)
		}
		target := fmt.Sprintf("%s:%d", domain, network.port())
		for at, want := range []int32{tc.first, tc.second} {
			before := network.count.Load()
			address := []string{target, fmt.Sprintf("%s:%d", placeholder, network.port())}[at]
			sent, _ := http.NewRequest("POST", "https://"+address+"/", bytes.NewReader(make([]byte, 200_000)))
			sent.Host = target
			reply, err := client.Do(sent)
			if err != nil {
				t.Fatal(tc.name, err)
			}
			body, _ := io.ReadAll(reply.Body)
			reply.Body.Close()
			if string(body) != "POST "+target+" 200000" || network.count.Load()-before != want {
				t.Fatalf("%s: %q after %d local connections", tc.name, body, network.count.Load()-before)
			}
		}
	}
	// Visited names must not outlive the process.
	if files, err := os.ReadDir("."); err != nil || len(files) != 0 {
		t.Fatal("the core left files", files, err)
	}
}
