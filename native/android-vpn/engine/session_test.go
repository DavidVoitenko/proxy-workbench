// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bytes"
	"context"
	"crypto/ecdh"
	"crypto/rand"
	"crypto/x509"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"maps"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"net/url"
	"os"
	"os/exec"
	"slices"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	amnezia "github.com/metacubex/amneziawg-go/device_v1"
	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/common/utils"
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

// ---- Selection ----

type slow struct {
	C.Proxy
	delay   int
	running *atomic.Int32
	most    *atomic.Int32
}

func (slow) Type() C.AdapterType { return C.Direct }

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

// Public lists are mostly dead. The few living nodes at their end must not wait for the limit of the others.
func TestDeadNodesDoNotHoldUpTheRest(t *testing.T) {
	running, most := new(atomic.Int32), new(atomic.Int32)
	proxies := map[int]C.Proxy{}
	for at := range 60 {
		proxies[at] = slow{delay: 60_000, running: running, most: most}
	}
	for at := 25; at < 28; at++ {
		proxies[at] = slow{delay: 40 + at, running: running, most: most}
	}
	url := func(int) string { return "" }
	started := time.Now()
	rows := survey(context.Background(), nodeTimeout, proxies, url, keep, func([]tested) {})
	if took := time.Since(started); took > patience+time.Second || len(rows) != 3 || most.Load() > 2*parallel {
		t.Fatal(took, rows, most.Load())
	}
	// The node that sites already know is slower than the others and still gets its time to answer.
	for at := range 10 {
		proxies[at] = slow{delay: 5 + at, running: running, most: most}
	}
	proxies[3] = slow{delay: 700, running: running, most: most}
	started = time.Now()
	rows = survey(context.Background(), nodeTimeout, proxies, url, 20, func([]tested) {}, 3)
	if !slices.ContainsFunc(rows, func(row tested) bool { return row.at == 3 && row.delay > 0 }) || time.Since(started) > 1500*time.Millisecond {
		t.Fatal(time.Since(started), rows)
	}
}

type broken struct{ C.Proxy }

func (broken) Type() C.AdapterType { return C.Direct }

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

func (*stubborn) Type() C.AdapterType { return C.Direct }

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
	account := []any{map[string]any{"username": "bob", "password": "Example-Key1"}}
	add(map[string]any{"type": "socks", "users": account}, map[string]any{"type": "socks5", "username": "bob", "password": "Example-Key1"})
	add(map[string]any{"type": "http", "users": account}, map[string]any{"type": "http", "username": "bob", "password": "Example-Key1"})
	// One long key as the login and nothing behind it.
	add(map[string]any{"type": "http", "users": []any{map[string]any{"username": "long-key", "password": ""}}},
		map[string]any{"type": "http", "username": "long-key", "headers": map[string]any{"Proxy-Authorization": "Basic bG9uZy1rZXk6"}})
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
	slowNow, twinDNS, largeSites, quietSites = nil, nil, nil, nil // the tests of a network set their own
	stunServers = nil                                             // see calls_test.go
	book = bridgeBook{}                                           // and nobody calls a real bridge
	if slices.Contains(os.Args, "--defaults-torrc") {
		imitateTor()
		os.Exit(0)
	}
	traceURL, traceTwin = "", "" // only TestSessionTellsWhatSitesSee and its like ask, and on loopback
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
			// Not a TUN. macOS refuses it and the child ends after the selection. Linux takes any descriptor,
			// so there the session really starts and reports until its first result.
			file, _ := os.Open(os.DevNull)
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
	// A proxy read as the other kind is silent, so the test of both readings finds the right one.
	socks, web := maps.Clone(list[working-3]), maps.Clone(list[working-2])
	socks["type"], web["type"] = "http", "socks5"
	if f, _ = check(openRequest{Nodes: []map[string]any{socks, web}, Pick: -1}); f.result != '!' {
		t.Fatal("a proxy of another kind passed", f)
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
	f, _ = ask(openRequest{Nodes: []map[string]any{list[working], list[working]}, Pick: -1, Everything: true}, true)
	if f.result != '!' || f.reports[len(f.reports)-1].Why != "offline" {
		t.Fatal("dead nodes opened the tunnel", f)
	}
}

// gone is a parent that takes the first message and is not there any more.
type gone struct{ bytes.Buffer }

func (g *gone) Write(p []byte) (int, error) {
	g.Buffer.Write(p)
	return 0, io.ErrClosedPipe
}

// The only node is not asked before the core runs: that request would double the time of every start. The engine
// ends with its first report here, just before it would open the tunnel, so no visitor can come from the session.
func TestOnlyNodeIsNotAskedBeforeTheStart(t *testing.T) {
	origin(t)
	swap(t, &pinnedNames, &ordered{Resolver: fixed{}, gate: new(gate)})
	list, roads := lines(t, 3)
	for at, r := range []openRequest{{Nodes: list[:1], Pick: -1}, {Nodes: list, Pick: 0}, {Nodes: list[:1], Pick: -1, Spare: []int{0}}} {
		parent := &gone{}
		r.serve(parent, 3)
		var first report
		if err := json.Unmarshal(parent.Bytes()[3:], &first); err != nil {
			t.Fatal(err)
		}
		if visits := roads[0].count.Load(); visits != 0 || first.Now != 0 || len(first.Rows) != 0 || first.Real != 0 {
			t.Fatal("asked before the start", at, visits, first)
		}
	}
	// With a choice to make they are asked, so the roads do count.
	(openRequest{Nodes: list, Pick: -1}).serve(&gone{}, 3)
	if roads[0].count.Load() == 0 {
		t.Fatal("nobody was asked")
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

type dialFailProxy struct {
	C.Proxy
}

func (dialFailProxy) Type() C.AdapterType { return C.Direct }

func (dialFailProxy) URLTest(context.Context, string, utils.IntRanges[uint16]) (uint16, error) {
	return 25, nil
}

func (dialFailProxy) DialContext(context.Context, *C.Metadata) (C.Conn, error) {
	return nil, errors.New("carries no data")
}

func TestWholeRejectsServerThatCarriesNoData(t *testing.T) {
	var cut atomic.Bool
	w := whole{Proxy: dialFailProxy{}, cut: &cut}
	delay, err := w.URLTest(context.Background(), "http://127.0.0.1:1/", nil)
	if delay != 0 || err == nil {
		t.Fatalf("expected failure when trip returns 0, got delay=%d err=%v cut=%v", delay, err, cut.Load())
	}
}

func TestOrderGoodSpreadsTenThousandDevices(t *testing.T) {
	rows := make([]tested, 0, 310)
	for i := range 300 {
		rows = append(rows, tested{at: i, delay: 80 + i%41})
	}
	for i := range 10 {
		rows = append(rows, tested{at: 300 + i, delay: 450 + i*50})
	}
	keyOf := func(at int) string { return fmt.Sprintf("node-%d", at) }
	counts := make([]int, 300)
	slow := 0
	const devices = 10_000
	var state uint64 = 20261223
	for range devices {
		state = state*6364136223846793005 + 1442695040888963407
		seed := state>>11 | 1
		ordered := orderGood(rows, seed, keyOf)
		if ordered[0].at >= 300 {
			slow++
		} else {
			counts[ordered[0].at]++
		}
	}
	if slow != 0 {
		t.Fatalf("slow server chosen %d times", slow)
	}
	fair := float64(devices) / 300.0
	maxLoad, minLoad := 0, devices
	for _, c := range counts {
		if c > maxLoad {
			maxLoad = c
		}
		if c < minLoad {
			minLoad = c
		}
	}
	if minLoad == 0 || float64(maxLoad) > 3*fair {
		t.Fatalf("unbalanced spread: min=%d max=%d fair=%.2f", minLoad, maxLoad, fair)
	}
	// Seed 0 keeps exact fastest order.
	exact := orderGood(rows, 0, keyOf)
	if exact[0].delay != 80 {
		t.Fatalf("seed 0 did not pick fastest: %+v", exact[0])
	}
}
