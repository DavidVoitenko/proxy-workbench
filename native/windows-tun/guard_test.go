// SPDX-License-Identifier: AGPL-3.0-only
package main

import (
	"errors"
	"os"
	"testing"
	"time"
)

func TestConsentBindsToOneWindowsExport(t *testing.T) {
	var previous string
	for _, name := range []string{"login", "ipv6", "public", "unicode"} {
		raw, err := os.ReadFile("testdata/" + name + ".json")
		if err != nil {
			t.Fatal(err)
		}
		receipt := hash(raw) + "\n"
		correct := consentPrefix + receipt
		endpoint, ok := guardEndpoint(raw, []byte(receipt), []byte(correct), cores["amd64"])
		if !ok || endpoint.String() != "93.184.216.34:8443" {
			t.Fatal(name, endpoint, ok)
		}
		for _, invalid := range []string{"", receipt, previous, correct + "\n", correct[:len(correct)-1], correct + "x"} {
			if _, ok = guardEndpoint(raw, []byte(receipt), []byte(invalid), cores["amd64"]); ok {
				t.Fatal("unapproved activation", name)
			}
		}
		previous = correct
	}
}

func TestGuardRequiresExactCoreApproval(t *testing.T) {
	for _, name := range []string{"login", "ipv6"} {
		raw, err := os.ReadFile("testdata/" + name + ".json")
		if err != nil {
			t.Fatal(err)
		}
		regular := hash(raw) + "\n"
		baseline := regular + "pwb-core-v1 windows-amd64-compatible 61241856 " + cores["amd64-compatible"].SHA256 + "\n"
		for arch, core := range cores {
			want := regular
			if arch == "amd64-compatible" {
				want = baseline
			}
			for _, receipt := range []string{regular, baseline, baseline + "\n", baseline[:len(baseline)-1],
				regular + "pwb-core-v1 windows-amd64-compatible 61185024 " + cores["amd64-compatible"].SHA256 + "\n",
				regular + "pwb-core-v1 windows-amd64-compatible 61241856 " + cores["amd64"].SHA256 + "\n",
				regular + "pwb-core-v1 linux-amd64-compatible 61241856 " + cores["amd64-compatible"].SHA256 + "\n"} {
				for _, consent := range []string{regular, baseline, receipt} {
					_, ok := guardEndpoint(raw, []byte(receipt), []byte(consentPrefix+consent), core)
					if ok != (receipt == want && consent == want) {
						t.Fatal("wrong receipt or guard accepted", name, arch)
					}
				}
			}
		}
	}
}

func TestRollingFailureBudget(t *testing.T) {
	now := time.Unix(1000, 0)
	var budget failures
	for i, second := range []int{0, 2, 6, 9} {
		delay, ok := budget.next(now.Add(time.Duration(second) * time.Second))
		if !ok || delay != time.Second<<i {
			t.Fatal(i, delay, ok)
		}
	}
	if _, ok := budget.next(now.Add(120*time.Second - time.Nanosecond)); ok {
		t.Fatal("fifth failure allowed")
	}
	if d, ok := budget.next(now.Add(120 * time.Second)); !ok || d != 8*time.Second {
		t.Fatal("window did not slide")
	}
	if d, ok := budget.next(now.Add(240 * time.Second)); !ok || d != time.Second {
		t.Fatal("budget did not reset")
	}
}

func TestGuardSurvivesAllButCleanExplicitStop(t *testing.T) {
	for _, tc := range []struct {
		explicit, childOK, revoked, canRelease bool
		code                                   uint32
		sequence                               string
	}{
		{true, true, true, true, 0, "vcr"},
		{false, true, true, true, 0, "vc"},
		{true, false, true, true, 7, "vc"},
		{true, true, false, true, 7, "vc"},
		{false, false, false, true, 7, "vc"},
		{true, true, true, false, 8, "vcr"},
	} {
		sequence := ""
		fault := errors.New("fake engine failure")
		a := activeTunnel{luid: 40,
			revoke: func() error {
				sequence += "v"
				if !tc.revoked {
					return fault
				}
				return nil
			},
			stopChild: func() bool { sequence += "c"; return tc.childOK },
		}
		code := a.finish(tc.explicit, func() error {
			sequence += "r"
			if !tc.canRelease {
				return fault
			}
			return nil
		})
		if !a.stop() || code != tc.code || sequence != tc.sequence || a.luid != 0 {
			t.Fatal(tc, code, sequence)
		}
	}
}
