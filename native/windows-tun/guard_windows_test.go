// SPDX-License-Identifier: AGPL-3.0-only
// Inspects the exact production filter objects without opening WFP.
package main

import (
	"net/netip"
	"testing"

	"github.com/tailscale/wf"
)

func TestWFPPlan(t *testing.T) {
	target := netip.MustParseAddrPort("93.184.216.34:8443")
	const image = "test-core.exe"
	static := blocks()
	rules, err := sessionRules(target, image, 66, 77)
	if err != nil || len(static) != 2 || len(rules) != 5 {
		t.Fatal("unexpected WFP plan")
	}
	ids := map[wf.RuleID]bool{}
	for _, r := range append(static, rules...) {
		if ids[r.ID] || r.Provider != providerID || r.Sublayer != sublayerID || r.HardAction || r.BootTime || string(r.ProviderData) != guardTag {
			t.Fatal(r.Name)
		}
		ids[r.ID] = true
	}
	for i, layer := range []wf.LayerID{wf.LayerOutboundTransportV4, wf.LayerOutboundTransportV6} {
		r := static[i]
		if !r.Persistent || r.Layer != layer || r.Action != wf.ActionBlock || len(r.Conditions) != 1 ||
			r.Conditions[0].Op != wf.MatchTypeFlagsNoneSet || r.Conditions[0].Value != wf.ConditionFlagIsLoopback || r.Conditions[0].Field != wf.FieldFlags {
			t.Fatal("unexpected block")
		}
		tun := rules[i+3]
		if tun.Layer != layer || tun.Action != wf.ActionPermit || tun.Weight <= r.Weight || len(tun.Conditions) != 1 ||
			tun.Conditions[0].Field != wf.FieldIPLocalInterface || tun.Conditions[0].Value != uint64(66) {
			t.Fatal("unbound interface")
		}
	}
	for _, r := range rules {
		if r.Persistent {
			t.Fatal("persistent exception")
		}
		for _, m := range r.Conditions {
			if m.Op != wf.MatchTypeEqual {
				t.Fatal("broad condition")
			}
		}
	}
	for _, r := range rules[:3] {
		c := r.Conditions
		if len(c) < 3 || c[0].Field != wf.FieldIPProtocol || c[0].Value != wf.IPProtoTCP ||
			c[1].Field != wf.FieldIPRemoteAddress || c[1].Value != target.Addr() ||
			c[2].Field != wf.FieldIPRemotePort || c[2].Value != target.Port() {
			t.Fatal("unbound endpoint")
		}
	}
	deny, app, transport := rules[0], rules[1], rules[2]
	if deny.Layer != wf.LayerALEAuthConnectV4 || deny.Action != wf.ActionBlock || len(deny.Conditions) != 3 ||
		app.Layer != deny.Layer || app.Action != wf.ActionPermit || app.Weight <= deny.Weight || len(app.Conditions) != 4 ||
		app.Conditions[3].Field != wf.FieldALEAppID || app.Conditions[3].Value != image ||
		transport.Layer != wf.LayerOutboundTransportV4 || transport.Action != wf.ActionPermit || transport.Weight <= static[0].Weight ||
		len(transport.Conditions) != 4 || transport.Conditions[3].Field != wf.FieldIPLocalInterface || transport.Conditions[3].Value != uint64(77) {
		t.Fatal("wrong endpoint priorities")
	}
	for _, external := range []uint64{0, 66} {
		if _, err = sessionRules(target, image, 66, external); err == nil {
			t.Fatal("invalid external interface")
		}
	}
	if _, err = sessionRules(target, image, 0, 77); err == nil {
		t.Fatal("zero LUID")
	}
	if _, err = sessionRules(target, "", 66, 77); err == nil {
		t.Fatal("no application")
	}
	if _, err = sessionRules(netip.MustParseAddrPort("127.0.0.1:443"), image, 66, 77); err == nil {
		t.Fatal("local endpoint")
	}
}

// Uses the current test account only. No SCM, WFP or profile access.
func TestLocalReceiptRoundTrip(t *testing.T) {
	start := guardStart{identity: installationID("service", "core", "profile")}
	data, err := start.registration(nil, guardDPAPI)
	if err != nil {
		t.Fatal("DPAPI seal failed")
	}
	start.resume = true
	if _, err = start.registration(data, guardDPAPI); err != nil {
		t.Fatal("DPAPI unseal failed")
	}
	data[len(data)-1] ^= 1
	if _, err = start.registration(data, guardDPAPI); err == nil {
		t.Fatal("damaged receipt accepted")
	}
}
