// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"maps"
	"net"
	"net/netip"
	"os"
	"os/exec"
	"slices"
	"strings"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/component/resolver"
	"github.com/metacubex/mihomo/component/sniffer"
	C "github.com/metacubex/mihomo/constant"
)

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
	const model = "../../../proxy_workbench/unblock/nodes/model.py"
	if _, err := os.Stat(model); err != nil {
		t.Skip("standalone source tree")
	}
	output, err := exec.Command("python3", "-I", "-c", `import importlib.util, json, sys
spec = importlib.util.spec_from_file_location('model', sys.argv[1])
model = importlib.util.module_from_spec(spec)
sys.modules['model'] = model
spec.loader.exec_module(model)
print(json.dumps({kind: sorted(names) for kind, names in model.IMPORT_FIELDS.items()}))`, model).Output()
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

type udpPacket struct {
	C.UDPPacket
	data []byte
}

func (p udpPacket) Data() []byte        { return p.data }
func (p udpPacket) LocalAddr() net.Addr { return &net.UDPAddr{} }

type udpSender struct{ C.PacketSender }

func (udpSender) Send(C.PacketAdapter)      {}
func (udpSender) Close()                    {}
func (udpSender) DoSniff(*C.Metadata) error { return nil }

// A browser with its own encrypted DNS connects to an address. Its first packet still names the site.
func TestBlockedSiteOverQUIC(t *testing.T) {
	for _, closed := range []bool{false, true} {
		cfg, err := openRequest{Nodes: []map[string]any{{}}, BlockQUIC: closed}.config(checkOnly, []map[string]any{example(t, "vless")})
		if err != nil {
			t.Fatal(err)
		}
		names, err := sniffer.NewDispatcher(cfg.Sniffer)
		if err != nil {
			t.Fatal(err)
		}
		packet, _, _ := initial("www.youtube.com")
		m := &C.Metadata{NetWork: C.UDP, DstIP: netip.MustParseAddr("203.0.113.9"), DstPort: 443}
		datagram := C.NewPacketAdapter(udpPacket{data: packet}, m)
		sender := names.UDPSniff(datagram, udpSender{})
		sender.Send(datagram)
		sender.DoSniff(m)
		at := slices.IndexFunc(cfg.Rules, func(rule C.Rule) bool { matched, _ := rule.Match(m, C.RuleMatchHelper{}); return matched })
		if want := map[bool]string{false: autoGroup, true: "REJECT"}[closed]; cfg.Rules[at].Adapter() != want {
			t.Fatal("a blocked site leaves directly over QUIC", closed, cfg.Rules[at].Adapter(), m.SniffHost)
		}
	}
}

// OpenNodesTest.java produces this text, so both sides of the socket are checked together.
const phoneRequest = `{"Nodes":[{"name":"\ud83c\uddf3\ud83c\uddf1 \u0414\u043e\u043c","type":"vless","server":"203.0.113.7","port":443,"uuid":"b831381d-6324-4d53-ad4f-8cda48b30811","flow":"xtls-rprx-vision","servername":"www.example.com","tls":true,"reality-opts":{"public-key":"Z84J2IelR9ch3k8VtlVhhs5ycBUlXA7wHBWcBrjqnAw","short-id":"6ba85179e30d4fc2","spider-x":"/"},"client-fingerprint":"firefox","network":"tcp","udp":true},{"name":"vmess v.example","type":"vmess","server":"v.example","port":443,"uuid":"b831381d-6324-4d53-ad4f-8cda48b30811","servername":"s.example","tls":true,"client-fingerprint":"chrome","network":"ws","ws-opts":{"path":"/x","headers":{"Host":"s.example"}},"udp":true,"packet-encoding":"xudp","alterId":0,"cipher":"auto"},{"name":"trojan t.example","type":"trojan","server":"t.example","port":443,"password":"Example-Key1","client-fingerprint":"chrome","network":"grpc","grpc-opts":{"grpc-service-name":"svc"},"udp":true},{"name":"ss s.example","type":"ss","server":"s.example","port":8388,"cipher":"aes-256-gcm","password":"pa:ss","udp":true},{"name":"hysteria2 h.example","type":"hysteria2","server":"h.example","port":443,"ports":"443,5000-6000","password":"letmein","skip-cert-verify":true,"obfs":"salamander","obfs-password":"g"},{"name":"tuic t.example","type":"tuic","server":"t.example","port":443,"uuid":"b831381d-6324-4d53-ad4f-8cda48b30811","password":"pass","alpn":["h3"],"congestion-controller":"bbr"},{"name":"anytls a.example","type":"anytls","server":"a.example","port":8443,"password":"pw","sni":"x.example","client-fingerprint":"chrome","udp":true},{"name":"wireguard 2001:db8::5","type":"wireguard","udp":true,"server":"2001:db8::5","port":51820,"private-key":"eCtXsJZ27+4PbhDkHnB923tkUn2Gj59wZw5wFA75MnU=","public-key":"Cr8hWlKvtDt7nrvf+f0brNQQzabAqrjfBvas9pmowjo=","allowed-ips":["0.0.0.0/0","::/0"],"persistent-keepalive":25,"ip":"10.8.1.2","ipv6":"fd00::2","dns":["1.1.1.1"],"remote-dns-resolve":true,"amnezia-wg-option":{"i1":"<b 0xc0ff>","h1":"1","h2":"2-9","h3":"3","jmax":70,"h4":"4","jmin":40,"jc":4,"s1":86,"s2":574}},{"name":"socks5 p.example","type":"socks5","server":"p.example","port":1080,"username":"bob","password":"word"},{"name":"http p.example","type":"http","server":"p.example","port":8080,"username":"bob","password":"word"},{"name":"openvpn o.example","type":"openvpn","server":"o.example","port":1194,"proto":"udp","ca":"-----BEGIN CERTIFICATE-----\nMIIBQTCB56ADAgECAhQpsMKVuBdracj4veFYQT2kuy49JDAKBggqhkjOPQQDAjAV\nMRMwEQYDVQQDDApFeGFtcGxlIENBMCAXDTI1MTEyODAzNTIyMVoYDzIwOTgwMzEw\nMDM1MjIxWjAVMRMwEQYDVQQDDApFeGFtcGxlIENBMFkwEwYHKoZIzj0CAQYIKoZI\nzj0DAQcDQgAEo+kWX3CRG3cv1nzcH8MNqA3hjdauIcYvOG7tGC4XxHOmF99kdd8f\n2qoFPHmoRzqfdzgWgH7bzQ7p1gl7TFw7a6MTMBEwDwYDVR0TAQH/BAUwAwEB/zAK\nBggqhkjOPQQDAgNJADBGAiEAyzeM9lStuu8INpw507tqoBC6aVYP6RyyrHgcUvD8\nD/MCIQD4wRb6RKakRVZ6jeCVaq8oRforAmkabUX4JToVi/0N4Q==\n-----END CERTIFICATE-----","username":"bob","password":"word","udp":true},{"name":"trusttunnel u.example","type":"trusttunnel","server":"u.example","port":443,"username":"bob","password":"word","sni":"s.example","health-check":true,"udp":true},{"name":"shadowquic q.example","type":"shadowquic","server":"q.example","port":443,"username":"bob","password":"word","sni":"s.example","quic-versions":["v1"]},{"name":"sudoku d.example","type":"sudoku","server":"d.example","port":443,"key":"b831381d-6324-4d53-ad4f-8cda48b30811","padding-rate":"0.05","table-type":"prefer_ascii","enable-pure-downlink":false,"httpmask":{"disable":true},"udp":true}],"Pick":7,"Everything":false,"BlockQUIC":true,"Domains":["mine.example"],"Resolvers":["192.168.1.1","2001:db8::53"],"Country":"","CellularOnly":false}`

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
		if tcp := raw["type"] == "socks5" || raw["type"] == "http"; proxy.SupportUDP() == tcp {
			t.Error("wrong UDP for ", raw["type"])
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

// An OpenVPN server proves itself by the authority that signed its certificate. One that signs for everybody proves nothing.
func TestOpenVPNAuthority(t *testing.T) {
	var r openRequest
	if err := json.Unmarshal([]byte(phoneRequest), &r); err != nil {
		t.Fatal(err)
	}
	at := slices.IndexFunc(r.Nodes, func(raw map[string]any) bool { return raw["type"] == "openvpn" })
	node, err := clean(r.Nodes[at], "n0")
	if err != nil || nodeUnverified(node) {
		t.Fatal("an authority of its own is refused", err)
	}
	node["ca"] = string(pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: []byte("x Let's Encrypt x")}))
	if !nodeUnverified(node) {
		t.Fatal("anybody gets a certificate of this authority")
	}
	for key, value := range map[string]any{"dialer-proxy": "DIRECT", "handshake-timeout": 1e9, "smux": map[string]any{"enabled": true}} {
		bad := maps.Clone(r.Nodes[at])
		bad[key] = value
		if _, err := clean(bad, "n0"); err == nil {
			t.Error("accepted ", key)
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
	for _, o := range []C.ProxyAdapter{newOpen(serverless, nil), newOpen(detect, node), relay{node, new(atomic.Int32)}} {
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

func TestPlaceholderBlockNegativeUnixTime(t *testing.T) {
	prefix := netip.MustParsePrefix(placeholderBlock(time.Unix(-10, 0)))
	if !prefix.IsValid() || !placeholders.Overlaps(prefix) || prefix.Bits() != 20 {
		t.Fatalf("placeholderBlock outside 198.18.0.0/15 for negative unix time: %s", prefix)
	}
}

func TestCleanNodeNestedKeyBypass(t *testing.T) {
	good := `"type":"vless","server":"a.example","port":443,"uuid":"b831381d-6324-4d53-ad4f-8cda48b30811"`
	// Case/underscore variants in nested maps bypass Mihomo's EqualFold + '_'->'-' decoder.
	for name, text := range map[string]string{
		"upper certificate":      `{` + good + `,"xhttp-opts":{"download-settings":{"Certificate":"/etc/hosts"}}}`,
		"underscore private_key": `{` + good + `,"xhttp-opts":{"download-settings":{"private_key":"/dev/zero"}}}`,
		"upper download":         `{` + good + `,"xhttp-opts":{"Download-Settings":{"Server":"192.168.1.1","Port":80,"TLS":false}}}`,
		"underscore download":    `{` + good + `,"xhttp-opts":{"download_settings":{"server":"127.0.0.1"}}}`,
		"upper jc limit":         `{"type":"wireguard","server":"a.example","port":1,"amnezia-wg-option":{"JC":2000000000}}`,
		"underscore write buf":   `{` + good + `,"xhttp-opts":{"Write_Buffer":2147483647}}`,
		"underscore early data":  `{` + good + `,"ws-opts":{"Max_Early_Data":999999999}}`,
		"underscore padding":     `{` + good + `,"xhttp-opts":{"X_Padding_Bytes":"1-999999999"}}`,
	} {
		if _, err := clean(parsed(t, text), "n1"); err == nil {
			t.Errorf("%s accepted", name)
		}
	}
	// Legitimate mixed-case HTTP header names remain accepted.
	if _, err := clean(parsed(t, `{`+good+`,"ws-opts":{"headers":{"Host":"cdn.example"}}}`), "n1"); err != nil {
		t.Fatalf("ws-opts Host header rejected: %v", err)
	}
	if _, err := clean(parsed(t, `{"type":"http","server":"a.example","port":8080,"headers":{"Proxy-Authorization":"Basic dTpw"}}`), "n1"); err != nil {
		t.Fatalf("http Proxy-Authorization header rejected: %v", err)
	}
}
