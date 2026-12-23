// SPDX-License-Identifier: AGPL-3.0-only
package main

import (
	"errors"
	"net/netip"
	"testing"
	"time"
)

func TestUplinkMustCarryApprovedExit(t *testing.T) {
	exit := netip.MustParseAddr("93.184.216.34")
	a := netip.MustParseAddr("192.168.10.1")
	b := netip.MustParseAddr("192.168.11.1")
	defaultPrefix := netip.MustParsePrefix("0.0.0.0/0")
	wifi := externalRoute{1, defaultPrefix, a, 20}
	ethernet := externalRoute{2, defaultPrefix, b, 10}
	endpoint := externalRoute{1, netip.PrefixFrom(exit, 32), b, 50}
	tun := externalRoute{3, netip.MustParsePrefix("0.0.0.0/1"), a, 1}
	for _, tc := range []struct {
		name   string
		routes []externalRoute
		want   uplink
	}{
		{"prefer lower metric", []externalRoute{wifi, tun, ethernet}, uplink{2, b, b}},
		{"tunnel only", []externalRoute{tun}, uplink{}},
		{"no default", []externalRoute{endpoint}, uplink{}},
		{"host route on different link", []externalRoute{ethernet, endpoint, wifi}, uplink{}},
		{"unrelated host", []externalRoute{ethernet, {1, netip.PrefixFrom(exit.Next(), 32), a, 1}}, uplink{2, b, b}},
		{"same interface alternate gateway", []externalRoute{wifi, endpoint}, uplink{1, a, b}},
		{"ambiguous default", []externalRoute{wifi, {2, defaultPrefix, b, 20}}, uplink{}},
		{"ambiguous endpoint", []externalRoute{wifi, endpoint, {1, endpoint.prefix, a, 50}}, uplink{}},
	} {
		if got := selectUplink(exit, 3, tc.routes); got != tc.want {
			t.Errorf("%s: %v", tc.name, got)
		}
	}
}

// Exercise the same power, sampling, retry and stop handlers as Execute
// using only in-memory substitutes for the process, route table and WFP.
type fixture struct {
	supervisor
	path  routePath
	trace string
}

func (f *fixture) launch() {
	f.running = func() bool { return true }
	f.stopChild = func() bool { f.trace += "stop "; return true }
}

func (f *fixture) allow(path routePath) (func() error, error) {
	f.trace += "permit "
	return func() error { f.trace += "block "; return nil }, nil
}

func (f *fixture) tick(t *testing.T) {
	t.Helper()
	if code := f.check(func() routePath { return f.path }, f.allow); code != 0 {
		t.Fatal(code)
	}
}

func connectedFixture(t *testing.T) *fixture {
	t.Helper()
	f := &fixture{path: routePath{5, uplink{luid: 8}}}
	f.launch()
	f.tick(t)
	f.tick(t)
	if f.trace != "permit " {
		t.Fatal(f.trace)
	}
	return f
}

func TestPowerAndRecovery(t *testing.T) {
	for _, event := range []uint32{pbtResumeCritical, pbtResumeAutomatic, pbtResumeSuspend} {
		f := connectedFixture(t)
		if !f.power(0xa) || f.revoke == nil || !f.power(pbtSuspend) || !f.power(pbtSuspend) {
			t.Fatal("power handling")
		}
		f.tick(t)
		f.tick(t)
		if !f.sleeping || f.trace != "permit block " || !f.power(event) {
			t.Fatal(f.trace)
		}
		f.tick(t)
		if f.revoke != nil {
			t.Fatal("stale readiness")
		}
		f.tick(t)
		if f.trace != "permit block permit " || len(f.attempts.recent) != 0 {
			t.Fatal(f.trace)
		}
		if !f.power(event) || f.revoke != nil {
			t.Fatal("unannounced resume")
		}
		f.path.tunnel = 0
		f.tick(t)
		f.tick(t)
		f.path.tunnel = 5
		f.tick(t)
		if f.revoke != nil {
			t.Fatal("missing TUN route")
		}
		f.tick(t)
		if f.trace != "permit block permit block permit " {
			t.Fatal(f.trace)
		}
	}
}

func TestSwitchesShareCrashBudget(t *testing.T) {
	f := connectedFixture(t)
	for i := 1; i <= 5; i++ {
		f.path.external.luid++
		code := f.check(func() routePath { return f.path }, f.allow)
		if f.trace != "permit block stop " || f.running != nil {
			t.Fatal(i, f.trace)
		}
		if i == 5 {
			if code != 10 {
				t.Fatal("limit", code)
			}
			break
		}
		next := f.next
		if code != 0 || next.Sub(f.attempts.recent[i-1]) != time.Second<<(i-1) || !f.power(pbtResumeAutomatic) || f.next != next {
			t.Fatal("retry delay", i)
		}
		f.trace = ""
		f.launch()
		f.tick(t)
		f.tick(t)
	}
}

func TestRecheckAcrossGrant(t *testing.T) {
	for _, changeAt := range []int{2, 3} {
		f := &fixture{path: routePath{5, uplink{luid: 8}}}
		f.launch()
		f.tick(t)
		n := 0
		code := f.check(func() routePath {
			n++
			if n == changeAt {
				f.path.external.gateway = netip.MustParseAddr("192.168.1.1")
			}
			return f.path
		}, f.allow)
		want := "stop "
		if changeAt == 3 {
			want = "permit block stop "
		}
		if code != 0 || f.trace != want || f.revoke != nil || len(f.attempts.recent) != 1 {
			t.Fatal(code, f.trace)
		}
	}
}

func TestLostUplinkAndStop(t *testing.T) {
	f := connectedFixture(t)
	f.path.external = uplink{}
	f.tick(t)
	if f.revoke != nil || f.running == nil {
		t.Fatal("loss window")
	}
	f.path.external = uplink{luid: 8}
	f.tick(t)
	if f.revoke != nil {
		t.Fatal("one sample")
	}
	f.tick(t)
	if f.revoke == nil {
		t.Fatal("failed to restore")
	}
	if !f.power(pbtSuspend) {
		t.Fatal("suspend")
	}
	code := f.finish(true, func() error { f.trace += "release "; return nil })
	if code != 0 || f.trace != "permit block permit block stop release " {
		t.Fatal(code, f.trace)
	}

	f = connectedFixture(t)
	f.revoke = func() error { return errors.New("unconfirmed") }
	f.path = routePath{}
	if code := f.check(func() routePath { return f.path }, f.allow); code != 7 || len(f.attempts.recent) > 0 {
		t.Fatal("unsafe retry", code)
	}
}

func TestCoreExitWhileCheckingRoutes(t *testing.T) {
	f := &fixture{path: routePath{5, uplink{luid: 8}}}
	f.launch()
	f.tick(t)
	calls := 0
	code := f.check(func() routePath {
		calls++
		if calls == 3 {
			f.running = func() bool { return false }
		}
		return f.path
	}, f.allow)
	if code != 0 || f.trace != "permit block stop " || f.running != nil || len(f.attempts.recent) != 1 {
		t.Fatal(code, f.trace)
	}
}
