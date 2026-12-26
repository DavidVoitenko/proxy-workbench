// SPDX-License-Identifier: GPL-3.0-only

// Compiled with the Android engine's tests to reuse their loopback-only UDP bind.
package main

import (
	"context"
	"crypto/ecdh"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"net/netip"
	"os"
	"testing"
	"time"

	amnezia "github.com/metacubex/amneziawg-go/device_v1"
	wireguard "github.com/metacubex/sing-wireguard"
	"github.com/metacubex/wireguard-go/device"
)

func TestModernPeer(t *testing.T) {
	stack, err := wireguard.NewStackDevice([]netip.Prefix{netip.MustParsePrefix("10.7.0.1/24")}, 1408)
	if err != nil {
		t.Fatal(err)
	}
	bind := &loopBind{}
	peer := amnezia.NewDevice(stack, bind, device.NewLogger(device.LogLevelSilent, ""), 1)
	defer peer.Close()
	mask := "s1=25\ns2=30\nh1=100\nh2=300\nh3=500\nh4=700\n"
	if os.Getenv("PWB_TEST_AWG") == "2" {
		mask = "s1=25\ns2=30\ns3=15\ns4=8\nh1=100-200\nh2=300-400\nh3=500-600\nh4=700-800\n"
	}
	client, err := ecdh.X25519().GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	server, err := ecdh.X25519().GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	configuration := fmt.Sprintf("private_key=%x\n%spublic_key=%x\nallowed_ip=10.7.0.2/32\n",
		server.Bytes(), mask, client.PublicKey().Bytes())
	if peer.IpcSet(configuration) != nil || peer.Up() != nil {
		t.Fatal("could not start test peer")
	}
	listener, err := stack.ListenTCP(context.Background(), "tcp4", netip.MustParseAddrPort("10.7.0.1:8080"))
	if err != nil {
		t.Fatal(err)
	}
	defer listener.Close()
	web := http.Server{ReadTimeout: 5 * time.Second, WriteTimeout: 5 * time.Second, Handler: http.HandlerFunc(
		func(w http.ResponseWriter, _ *http.Request) { fmt.Fprint(w, "inside") })}
	defer web.Close()
	go web.Serve(listener)
	// The parent reads the ephemeral test pair from a private pipe.
	encode := base64.StdEncoding.EncodeToString
	if err := json.NewEncoder(os.Stdout).Encode([]any{bind.LocalAddr().(*net.UDPAddr).Port,
		encode(client.Bytes()), encode(server.PublicKey().Bytes())}); err != nil {
		t.Fatal(err)
	}
	os.Stdin.Read(make([]byte, 1))
}
