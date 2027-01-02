// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"crypto/x509"
	"encoding/binary"
	"encoding/pem"
	"fmt"
	"net"
	"net/http"
	"net/http/httptest"
	"net/url"
	"testing"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/listener"
)

// stunServer tells everybody where he comes from.
func stunServer(t *testing.T) string {
	conn, err := net.ListenPacket("udp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { conn.Close() })
	go func() {
		data := make([]byte, 1500)
		for {
			size, peer, err := conn.ReadFrom(data)
			if err != nil {
				return
			}
			if size < 20 || binary.BigEndian.Uint16(data) != 1 {
				continue
			}
			from := peer.(*net.UDPAddr)
			reply := append([]byte{1, 1, 0, 12}, data[4:20]...)
			reply = append(reply, 0, 0x20, 0, 8, 0, 1)
			reply = binary.BigEndian.AppendUint16(reply, uint16(from.Port)^0x2112)
			for at, part := range from.IP.To4() {
				reply = append(reply, part^data[4+at])
			}
			conn.WriteTo(reply, peer)
		}
	}()
	return conn.LocalAddr().String()
}

// The phone as a guest of a home without an open port: the meeting point, the home and the phone are the same pinned core.
// The entry is what OpenLinks.java makes of the code of such a home, see the row in OpenNodesTest.java.
func TestHomeWithoutAnOpenPort(t *testing.T) {
	origin := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(204) }))
	defer origin.Close()
	address := origin.Listener.Addr().String()
	pastCensor.Store(&address)
	pair := httptest.NewUnstartedServer(nil)
	pair.StartTLS()
	pair.Close()
	key, _ := x509.MarshalPKCS8PrivateKey(pair.TLS.Certificates[0].PrivateKey)
	certificate := string(pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: pair.Certificate().Raw}))
	private := string(pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: key}))
	open := func(in map[string]any) int {
		port := freePort(t)
		in["name"], in["listen"], in["port"] = fmt.Sprint(in["type"]), "127.0.0.1", fmt.Sprint(port)
		inbound, err := listener.ParseListener(in)
		if err != nil {
			t.Fatal(in["type"], err)
		}
		if err = inbound.Listen(farSide{}); err != nil {
			t.Fatal(in["type"], err)
		}
		t.Cleanup(func() { inbound.Close() })
		return port
	}
	meet := open(map[string]any{"type": "hysteria2-realm", "token": "public", "certificate": certificate, "private-key": private})
	stun := []any{stunServer(t), stunServer(t)}
	realm := func(name string) map[string]any {
		return map[string]any{"enable": true, "server-url": fmt.Sprintf("https://127.0.0.1:%d", meet), "token": "public", "realm-id": name,
			"stun-servers": stun, "skip-cert-verify": true} // the certificate of this meeting point is only for the test
	}
	home := realm("h0123456789abcdef0123456789abcdef")
	home["proxy"] = "DIRECT"
	open(map[string]any{"type": "hysteria2", "users": map[string]string{"g1": "guest-password"}, "certificate": certificate, "private-key": private,
		"obfs": "salamander", "obfs-password": "other-password", "alpn": []string{"h3"}, "realm-opts": home})
	visit := func(name, password string, limit time.Duration) error {
		node, err := clean(map[string]any{"type": "hysteria2", "server": "127.0.0.1", "port": float64(meet), "udp": true, "password": password,
			"obfs": "salamander", "obfs-password": "other-password", "sni": "example.com", "alpn": []any{"h3"}, "skip-cert-verify": true,
			"realm-opts": realm(name)}, "n0")
		if err != nil {
			t.Fatal(err)
		}
		proxy, err := adapter.ParseProxy(node)
		if err != nil {
			t.Fatal(err)
		}
		defer proxy.Close()
		ctx, cancel := context.WithTimeout(context.Background(), limit)
		defer cancel()
		target := url.URL{Scheme: "http", Host: address, Path: "/generate_204"}
		_, err = proxy.URLTest(ctx, target.String(), nil)
		return err
	}
	var err error
	for end := time.Now().Add(25 * time.Second); time.Now().Before(end); { // the home may still be on its way to the meeting point
		if err = visit("h0123456789abcdef0123456789abcdef", "guest-password", 8*time.Second); err == nil {
			break
		}
		time.Sleep(300 * time.Millisecond)
	}
	if err != nil {
		t.Fatal("the phone did not reach the home:", err)
	}
	if visit("h0123456789abcdef0123456789abcdef", "a-removed-device", 4*time.Second) == nil {
		t.Fatal("a wrong key got in")
	}
	if visit("hffffffffffffffffffffffffffffffff", "guest-password", 4*time.Second) == nil {
		t.Fatal("a home that is not there answered")
	}
}
