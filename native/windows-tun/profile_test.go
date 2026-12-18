// SPDX-License-Identifier: MIT
package main

import (
	"bytes"
	"encoding/json"
	"os"
	"testing"
)

func TestWindowsExport(t *testing.T) {
	for _, name := range []string{"login", "public", "unicode"} {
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

func TestCorePins(t *testing.T) {
	raw, err := os.ReadFile("../../proxy_workbench/vpn-cores.json")
	if err != nil {
		t.Fatal(err)
	}
	var all struct{ Targets map[string]pin }
	if err = json.Unmarshal(raw, &all); err != nil {
		t.Fatal(err)
	}
	for _, arch := range []string{"amd64", "arm64"} {
		if cores[arch] != all.Targets["windows-"+arch] || cores[arch].Size == 0 {
			t.Fatal("refresh and retest the Windows core pin", arch)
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
