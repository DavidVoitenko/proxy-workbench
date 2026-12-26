// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bytes"
	"context"
	"crypto/sha256"
	"crypto/tls"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http/httptest"
	"net/netip"
	"os"
	"strings"
	"syscall"
	"testing"
	"time"

	"github.com/metacubex/mihomo/component/ca"
	"github.com/metacubex/mihomo/component/dialer"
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

func TestPrivateWakeCheck(t *testing.T) {
	parent, child := controlPair(t)
	swap(t, &nudge, make(chan struct{}, 1))
	if _, err := parent.Write([]byte("CC")); err != nil {
		t.Fatal(err)
	}
	parent.CloseWrite()
	watchParent(child, nil, nil)
	if len(nudge) != 1 {
		t.Fatal("wake checks did not coalesce")
	}
	waitForPrivateCheck(nudge)
	if len(nudge) != 0 {
		t.Fatal("the private session ignored the wake check")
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

func TestEmptyNamesAnswersWithoutNetwork(t *testing.T) {
	names, _ := (openRequest{}).install()
	got := addresses(names, nil)
	if len(got) != 0 {
		t.Fatalf("expected empty map, got %v", got)
	}
}
