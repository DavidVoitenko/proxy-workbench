// SPDX-License-Identifier: GPL-3.0-only
package main

import (
	"context"
	"crypto/sha256"
	"crypto/tls"
	"encoding/hex"
	"io"
	"net"
	"net/http/httptest"
	"net/netip"
	"os"
	"syscall"
	"testing"
	"time"

	"github.com/metacubex/mihomo/component/ca"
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

func TestHandoff(t *testing.T) {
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
	defer client.Close()
	conn, err := server.AcceptUnix()
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	reader, writer, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	defer reader.Close()
	defer writer.Close()
	if _, _, err = conn.WriteMsgUnix([]byte{1}, syscall.UnixRights(int(reader.Fd())), nil); err != nil {
		t.Fatal(err)
	}
	fd, err := receive(client)
	if err != nil {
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
		c, err := n.config(42)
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
