// SPDX-License-Identifier: AGPL-3.0-only
package main

import (
	"bytes"
	"debug/pe"
	"encoding/json"
	"os"
	"testing"
)

func TestWindowsExport(t *testing.T) {
	for _, name := range []string{"login", "ipv6", "public", "unicode"} {
		raw, err := os.ReadFile("testdata/" + name + ".json")
		if err != nil {
			t.Fatal(err)
		}
		receipt := []byte(hash(raw) + "\n")
		if !approved(raw, receipt) {
			t.Fatal(name)
		}
		if approved(raw, bytes.Repeat([]byte("0"), 65)) {
			t.Fatal("unbound receipt")
		}
		for _, edit := range [][2]string{
			{"\n", "\r\n"},
			{"93.184.216.34", "127.0.0.1"},
			{"93.184.216.35", "93.184.216.34"},
			{"93.184.216.35", "169.254.169.254"},
			{"93.184.216.35", "192.0.2.1"},
			{"93.184.216.35", "192.168.10.1"},
			{"skip-cert-verify\":false", "skip-cert-verify\":true"},
			{"MATCH,REJECT", "MATCH,DIRECT"},
			{"NETWORK,UDP,REJECT", "NETWORK,UDP,Personal"},
			{"DST-PORT,53,REJECT", "DST-PORT,53,Personal"},
			{"IP-CIDR6,::/0,REJECT", "IP-CIDR6,::/0,Personal"},
			{"strict-route\":true", "strict-route\":false"},
			{"auto-detect-interface\":true", "auto-detect-interface\":true,\"dns-hijack\":[]"},
			{"allow-lan\":false", "allow-lan\":true,\"allow-lan\":false"},
			{"allow-lan\":false", "allow-lan\":false,\"mixed-port\":8090"},
			{"pwbtun0", "other"},
		} {
			bad := bytes.ReplaceAll(raw, []byte(edit[0]), []byte(edit[1]))
			if bytes.Equal(bad, raw) || approved(bad, []byte(hash(bad)+"\n")) {
				t.Fatal("unsafe profile mutation", edit[0])
			}
		}
	}
}

func TestIPv6ExportRequiresExactDNSRulesAndDigest(t *testing.T) {
	raw, err := os.ReadFile("testdata/ipv6.json")
	if err != nil {
		t.Fatal(err)
	}
	legacy, err := os.ReadFile("testdata/login.json")
	if err != nil {
		t.Fatal(err)
	}
	if approved(raw, []byte(hash(legacy)+"\n")) || approved(legacy, []byte(hash(raw)+"\n")) {
		t.Fatal("receipt from the other mode accepted")
	}
	for _, edit := range [][2]string{
		{`"ipv6":true`, `"ipv6":false`},
		{`"ipv6":true`, `"ipv6":false,"ipv6":true`},
		{`"fake-ip-range6":"fdfe:dcba:9876::1/64",`, ""},
		{"fdfe:dcba:9876::1/64", "fdfe:dcba:9876::1/48"},
		{"2000::/3", "::/0"},
		{"2000::/3,no-resolve", "2000::/3"},
		{"AND,((NETWORK,TCP)", "AND,((NETWORK,UDP)"},
		{"no-resolve)),Personal", "no-resolve)),DIRECT"},
		{`"AND,((NETWORK,TCP),(IP-CIDR6,2000::/3,no-resolve)),Personal",`, ""},
		{"fixture", `escaped\u2028separator`},
	} {
		bad := bytes.Replace(raw, []byte(edit[0]), []byte(edit[1]), 1)
		if bytes.Equal(raw, bad) || approved(bad, []byte(hash(bad)+"\n")) {
			t.Fatal("unsafe IPv6 profile mutation", edit[0])
		}
	}
}

func TestCorePins(t *testing.T) {
	raw, err := os.ReadFile("../../proxy_workbench/vpn-cores.json")
	if err != nil {
		t.Fatal(err)
	}
	var all struct{ Targets, Compatible map[string]pin }
	if err = json.Unmarshal(raw, &all); err != nil {
		t.Fatal(err)
	}
	for _, arch := range []string{"amd64", "arm64"} {
		if cores[arch] != all.Targets["windows-"+arch] || cores[arch].Size == 0 {
			t.Fatal("refresh and retest the Windows core pin", arch)
		}
	}
	if p := cores["amd64-compatible"]; p.Size == 0 || p != all.Compatible["windows-amd64-compatible"] {
		t.Fatal("refresh and retest the Windows baseline core pin")
	}
}

func TestCoreMustMatchNativeHostAndExactPin(t *testing.T) {
	const x64, arm = pe.IMAGE_FILE_MACHINE_AMD64, pe.IMAGE_FILE_MACHINE_ARM64
	standard, baseline, arm64 := cores["amd64"], cores["amd64-compatible"], cores["arm64"]
	for _, p := range []pin{standard, baseline, arm64, {}, {standard.Size, baseline.SHA256},
		{baseline.Size, standard.SHA256}, {baseline.Size + 1, baseline.SHA256}, {arm64.Size, baseline.SHA256}} {
		if approvedCore("amd64", x64, p) != (p == standard || p == baseline) ||
			approvedCore("arm64", arm, p) != (p == arm64) ||
			approvedCore("amd64", arm, p) || approvedCore("arm64", x64, p) ||
			approvedCore("amd64", 0, p) || approvedCore("amd64-compatible", x64, p) {
			t.Fatal("incorrect host or core pin decision", p)
		}
	}
}
func TestHealthAndFailure(t *testing.T) {
	r := readiness{}
	for _, tick := range []struct {
		alive, ready bool
		want         phase
	}{
		{true, true, waiting}, {true, false, waiting}, {true, true, waiting}, {true, true, connected},
		{true, false, rechecking}, {true, true, rechecking}, {true, false, rechecking}, {true, false, rechecking},
		{true, false, rechecking}, {true, false, failed}, {true, true, failed},
	} {
		if r.observe(tick.alive, tick.ready) != tick.want {
			t.Fatal(tick)
		}
	}
	r = readiness{}
	for i := 1; i < 60; i++ {
		if r.observe(true, false) != waiting {
			t.Fatal(i)
		}
	}
	if r.observe(true, false) != failed {
		t.Fatal("startup timeout")
	}
	r = readiness{}
	if r.observe(false, true) != failed {
		t.Fatal("crashed process")
	}
}
