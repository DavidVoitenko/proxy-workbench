// SPDX-License-Identifier: AGPL-3.0-only
// Strict validator for the default-route Windows export. Only the exact
// reviewed bytes will be passed to the administrator-installed executable.
package main

import (
	"bytes"
	"crypto/sha256"
	"debug/pe"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/netip"
	"strings"
	"unicode/utf8"
)

const serviceName = "ProxyWorkbenchTunnel"
const adapter = "pwbtun0"
const profileLimit = 65536

func hash(raw []byte) string {
	h := sha256.Sum256(raw)
	return hex.EncodeToString(h[:])
}

func public(v string) bool {
	a, e := netip.ParseAddr(v)
	if e != nil || !a.Is4() || !a.IsGlobalUnicast() || a.IsPrivate() || a.String() != v || v == "168.63.129.16" {
		return false
	}
	for _, network := range []string{"0.0.0.0/8", "100.64.0.0/10", "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24",
		"198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "240.0.0.0/4"} {
		if netip.MustParsePrefix(network).Contains(a) {
			return false
		}
	}
	return true
}

func credential(s string) bool {
	if len(s) == 0 || len(s) > 1024 {
		return false
	}
	for _, ch := range s {
		if ch < 32 || ch == 127 || ch == '\u2028' || ch == '\u2029' {
			return false
		}
	}
	return true
}

// Match vpn_core._encode and the stable ID in vpn_exits.Exit. Don't
// interpret YAML, untrusted rules, executable paths, includes or templates.
func canonical(v any) []byte {
	var b bytes.Buffer
	enc := json.NewEncoder(&b)
	enc.SetEscapeHTML(false)
	if enc.Encode(v) != nil {
		return nil
	}
	return b.Bytes()
}

type fields struct {
	Proxies []struct {
		Server   string
		Port     int
		Username *string
		Password *string
	}
	DNS struct {
		Nameserver []string
		IPv6       bool
	}
}

func approved(raw, receipt []byte) bool {
	if len(raw) == 0 || len(raw) > profileLimit || !utf8.Valid(raw) || string(receipt) != hash(raw)+"\n" {
		return false
	}
	var input fields
	if json.Unmarshal(raw, &input) != nil || len(input.Proxies) != 1 || len(input.DNS.Nameserver) != 1 {
		return false
	}
	p := input.Proxies[0]
	if !public(p.Server) || p.Port < 1 || p.Port > 65535 || (p.Username == nil) != (p.Password == nil) {
		return false
	}
	resolver := strings.TrimSuffix(strings.TrimPrefix(input.DNS.Nameserver[0], "https://"), "/dns-query#Personal")
	if !public(resolver) || resolver == p.Server {
		return false
	}
	identity := canonical([]any{"https", p.Server, p.Port, p.Username, "tcp"})
	name := "exit-" + hash(append([]byte("pwb-exit-v1\x00"), bytes.TrimSuffix(identity, []byte("\n"))...))
	proxy := map[string]any{"name": name, "port": p.Port, "server": p.Server, "skip-cert-verify": false, "tls": true, "type": "http"}
	if p.Username != nil {
		if !credential(*p.Username) || strings.Contains(*p.Username, ":") || !credential(*p.Password) {
			return false
		}
		proxy["username"] = *p.Username
		proxy["password"] = *p.Password
	}
	doh := []string{"https://" + resolver + "/dns-query#Personal"}
	// The receipt binds the entire file. DNS IPv6 only selects which
	// canonical export to reconstruct for the final byte comparison.
	dns := map[string]any{"enable": true, "ipv6": false, "prefer-h3": false, "use-hosts": false,
		"use-system-hosts": false, "enhanced-mode": "fake-ip", "fake-ip-range": "198.19.0.1/16",
		"fake-ip-filter": []string{}, "fallback": []string{}, "nameserver": doh,
		"default-nameserver": doh, "direct-nameserver": doh, "proxy-server-nameserver": doh}
	rules := []string{"NETWORK,UDP,REJECT", "IP-CIDR6,::/0,REJECT,no-resolve", "DST-PORT,53,REJECT", "NETWORK,TCP,Personal", "MATCH,REJECT"}
	if input.DNS.IPv6 {
		dns["ipv6"] = true
		dns["fake-ip-range6"] = "fdfe:dcba:9876::1/64"
		rules = []string{
			"NETWORK,UDP,REJECT", "DST-PORT,53,REJECT",
			"AND,((NETWORK,TCP),(IP-CIDR6,2000::/3,no-resolve)),Personal",
			"IP-CIDR6,::/0,REJECT,no-resolve", "NETWORK,TCP,Personal", "MATCH,REJECT",
		}
	}
	expected := map[string]any{
		"allow-lan": false, "bind-address": "127.0.0.1", "geo-auto-update": false, "ipv6": true,
		"log-level": "silent", "mode": "rule", "profile": map[string]bool{"store-selected": false},
		"proxies":      []any{proxy},
		"proxy-groups": []any{map[string]any{"name": "Personal", "type": "select", "proxies": []string{name}}},
		"rules":        rules,
		"dns":          dns,
		"tun": map[string]any{"enable": true, "device": adapter, "stack": "gvisor", "strict-route": true,
			"auto-route": true, "auto-detect-interface": true, "auto-redirect": false, "dns-mode": "hijack",
			"inet6-address": []string{"fd00:7777::1/126"}, "dns-hijack": []string{"any:53", "tcp://any:53"}},
	}
	return bytes.Equal(raw, canonical(expected))
}

type pin struct {
	Size   int64
	SHA256 string
}

var cores = map[string]pin{
	"amd64":            {67503104, "f57bb7a7989c0a47aa48d397d0a7bd389e04780a1d2021afb34ad84da851d9aa"},
	"amd64-compatible": {67561984, "b52a72e207ada0074425e75e7bdf8c0cfdf30d5db507a6d9bc52acd7efa1a74b"},
	"arm64":            {61705216, "f1ba16dab497f398c0117555eaffce0f63aee952353fa731ebee71c7f82572fd"},
}

// Never infer a native host from the executable's architecture under emulation.
func approvedCore(arch string, native uint16, observed pin) bool {
	switch {
	case arch == "amd64" && native == pe.IMAGE_FILE_MACHINE_AMD64:
		return observed == cores["amd64"] || observed == cores["amd64-compatible"]
	case arch == "arm64" && native == pe.IMAGE_FILE_MACHINE_ARM64:
		return observed == cores["arm64"]
	default:
		return false
	}
}

const consentPrefix = "pwb-wfp-v1 "
const approvalLimit = 256

// The separate, versioned consent binds persistent filtering to these exact
// bytes. Installing a new binary over a pre-guard profile never opts it in.
func guardEndpoint(raw, receipt, consent []byte, core pin) (netip.AddrPort, bool) {
	if string(consent) != consentPrefix+string(receipt) {
		return netip.AddrPort{}, false
	}
	// Match vpn_windows_service.approval_bytes. The original one-line receipt
	// authorizes only the standard build, including on an initial activation.
	if core == cores["amd64-compatible"] {
		suffix := []byte(fmt.Sprintf("pwb-core-v1 windows-amd64-compatible %d %s\n", core.Size, core.SHA256))
		if !bytes.HasSuffix(receipt, suffix) {
			return netip.AddrPort{}, false
		}
		receipt = bytes.TrimSuffix(receipt, suffix)
	}
	var p fields
	if !approved(raw, receipt) || json.Unmarshal(raw, &p) != nil {
		return netip.AddrPort{}, false
	}
	target := p.Proxies[0]
	addr, err := netip.ParseAddr(target.Server)
	if err != nil {
		return netip.AddrPort{}, false
	}
	return netip.AddrPortFrom(addr, uint16(target.Port)), true
}
