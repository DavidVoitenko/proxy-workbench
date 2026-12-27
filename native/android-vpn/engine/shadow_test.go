// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"slices"
	"strconv"
	"strings"
	"testing"
)

func TestShadowTLSImport(t *testing.T) {
	const base = `"server":"a.example","port":443,"client-fingerprint":"firefox",`
	const vless = base + `"type":"vless","uuid":"u","tls":true,`
	const shadow = `"shadow-tls-opts":{"password":"p","version":3}`
	var nodes []map[string]any
	for at, fields := range []string{
		vless + `"servername":"b.example",` + shadow,
		base + `"type":"vmess","uuid":"u","tls":true,"cipher":"auto","servername":"b.example",` + shadow,
		base + `"type":"anytls","password":"u","disable-reuse":true,"sni":"b.example",` + shadow,
		base + `"type":"trojan","password":"u","sni":"b.example","shadow-tls-opts":{"password":"p"}`,
	} {
		node, err := clean(parsed(t, "{"+fields+"}"), "n"+strconv.Itoa(at))
		if err != nil {
			t.Fatalf("valid node %d refused", at)
		}
		want := int64(3)
		if at == 3 {
			want = 2
		}
		if node["shadow-tls-opts"].(map[string]any)["version"] != want || at == 2 && node["disable-reuse"] != true ||
			at == 1 && node["alterId"] != int64(0) {
			t.Fatalf("options lost on node %d", at)
		}
		nodes = append(nodes, node)
	}
	cfg, err := (openRequest{}).config(checkOnly, nodes)
	if err != nil {
		t.Fatal(err)
	}
	for i := range nodes {
		cfg.Proxies["n"+strconv.Itoa(i)].Close()
	}
	browser, err := clean(parsed(t, "{"+vless+`"fingerprint":"chrome",`+shadow+"}"), "n0")
	if err != nil || browser["fingerprint"] != nil || browser["client-fingerprint"] != "firefox" || !nodeUnverified(browser) {
		t.Fatal("a browser name became a certificate pin")
	}
	for _, field := range []string{
		`"shadow-tls-opts":"wrong"`, `"shadow-tls-opts":{}`, `"shadow-tls-opts":{"version":3}`,
		`"shadow-tls-opts":{"password":{}}`, `"shadow-tls-opts":{"password":"a\rb"}`,
		`"shadow-tls-opts":{"password":"p","version":9}`, `"shadow-tls-opts":{"password":"p","version":[]}`,
		`"reality-opts":{"public-key":"abc"},` + shadow, `"fingerprint":"bad",` + shadow,
		`"ech-opts":{"enable":true,"config":"??"},` + shadow, `"skip-cert-verify":[],` + shadow,
		`"network":"xhttp","alpn":["h3"],` + shadow,
		`"network":"xhttp","xhttp-opts":{"download-settings":{"server":"d.example"}},` + shadow,
		`"xhttp-opts":{"download-settings":{` + shadow + `}}`,
	} {
		if _, err := clean(parsed(t, "{"+vless+field+"}"), "n0"); err == nil {
			t.Error("unsafe ShadowTLS settings accepted")
		}
	}
	r := openRequest{Nodes: []map[string]any{
		parsed(t, "{"+base+`"type":"vless","uuid":"u",`+shadow+"}"),
		parsed(t, "{"+base+`"type":"vmess","uuid":"u","tls":true,"network":"mkcp",`+shadow+"}"),
		parsed(t, "{"+base+`"type":"anytls","password":"u","disable-reuse":"bad"}`),
		parsed(t, "{"+vless+shadow+"}"),
	}}
	accepted, proxies, refused := r.prepare(-1)
	for _, proxy := range proxies {
		proxy.Close()
	}
	if len(accepted) != 1 || accepted[3] == nil || !slices.Equal(refused, [][2]int{{0, -1}, {1, -1}, {2, -1}}) {
		t.Fatal("broken nodes must not affect the rest of the list")
	}
	r.CheckedOnly = true
	accepted, proxies, refused = r.prepare(3)
	for _, proxy := range proxies {
		proxy.Close()
	}
	if len(accepted) != 0 || !slices.Equal(refused, [][2]int{{3, -1}}) {
		t.Fatal("checked-only accepted a cover certificate")
	}
}

func TestShadowTLSTrust(t *testing.T) {
	for _, tc := range []struct {
		fields      string
		own, public bool
	}{
		{`"type":"trojan"`, false, false},
		{`"type":"anytls"`, false, false},
		{`"type":"vless","tls":true`, false, false},
		{`"type":"vless","tls":true,"encryption":"mlkem768x25519plus.native.1rtt.AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8"`, true, true},
		{`"type":"vmess","tls":true,"cipher":"auto"`, true, false},
		{`"type":"vmess","tls":true,"cipher":"zero"`, false, false},
	} {
		item := parsed(t, "{"+tc.fields+`,"shadow-tls-opts":{"password":"p"},"sni":"cover.example","servername":"cover.example"}`)
		item["fingerprint"] = strings.Repeat("ab", 32)
		if sealed(item, true) != tc.own || sealed(item, false) != tc.public || nodeUnverified(item) == tc.own ||
			(openRequest{Strangers: []int{0}}).unverified(0, item) == tc.public {
			t.Error("wrong trust decision for", tc.fields)
		}
		pair := map[string]any{"type": "wireguard", before: item}
		if (openRequest{Double: &quest{Sealed: true, Open: []int{0}}}).unverified(0, pair) == tc.public {
			t.Error("WARP hid the identity of the first server")
		}
		if len(marksOf(item, "")) != 0 {
			t.Error("borrowed name attributed to the server")
		}
	}
}
