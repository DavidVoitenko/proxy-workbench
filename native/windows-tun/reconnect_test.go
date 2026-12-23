// SPDX-License-Identifier: AGPL-3.0-only
package main

import "testing"

func TestBoundTunnelKeepsShortLossWindow(t *testing.T) {
	for _, mode := range []string{"wake", "single good sample", "suspend during recovery"} {
		t.Run(mode, func(t *testing.T) {
			f := connectedFixture(t)
			good := f.path
			f.path = routePath{}
			switch mode {
			case "wake":
				f.power(pbtResumeAutomatic)
			case "single good sample":
				f.tick(t)
				f.path = good
				f.tick(t)
				f.path = routePath{}
			}
			for i := 0; i < 3; i++ {
				f.tick(t)
				if f.trace != "permit block " || f.running == nil {
					t.Fatal("expected blocked grace period", i, f.trace)
				}
			}
			if mode == "suspend during recovery" {
				f.power(pbtSuspend)
				for i := 0; i < 70; i++ {
					f.tick(t)
				}
				if f.running == nil || f.trace != "permit block " {
					t.Fatal("recovery advanced while asleep", f.trace)
				}
				f.power(pbtResumeAutomatic)
				f.power(pbtResumeSuspend)
			}
			f.tick(t)
			if f.trace != "permit block stop " || f.running != nil || len(f.attempts.recent) != 1 {
				t.Fatal("four missing samples must restart even with a live core", f.trace)
			}
		})
	}
}

func TestWakeCannotExtendUnstableRouteDeadline(t *testing.T) {
	f := connectedFixture(t)
	good := f.path
	for i := 0; i < 60; i++ {
		f.path = good
		if i%2 == 0 {
			f.path = routePath{}
		}
		if i == 30 {
			f.power(pbtSuspend)
			f.power(pbtResumeAutomatic)
		}
		f.tick(t)
		if f.revoke != nil || (i < 59 && f.running == nil) {
			t.Fatal("isolated healthy samples cannot prove recovery", i, f.trace)
		}
	}
	if f.trace != "permit block stop " || f.running != nil {
		t.Fatal("unstable route did not time out", f.trace)
	}
}

func TestExitDuringHealthySampleClosesPermits(t *testing.T) {
	f := connectedFixture(t)
	f.tick(t)
	code := f.check(func() routePath {
		f.running = func() bool { return false }
		return f.path
	}, f.allow)
	if code != 0 || f.running != nil || f.trace != "permit block stop " {
		t.Fatal(code, f.trace)
	}
}

func TestFailedCleanupOrGrantStopsRecovery(t *testing.T) {
	f := connectedFixture(t)
	f.running = func() bool { return false }
	f.stopChild = func() bool { f.trace += "stop "; return false }
	if code := f.check(func() routePath { return f.path }, f.allow); code != 7 ||
		f.trace != "permit block stop " || len(f.attempts.recent) != 0 {
		t.Fatal("restart after unconfirmed termination", code, f.trace)
	}

	f = connectedFixture(t)
	f.power(pbtResumeAutomatic)
	f.tick(t)
	deny := func(routePath) (func() error, error) { return nil, refused }
	if code := f.check(func() routePath { return f.path }, deny); code != 8 ||
		f.revoke != nil || len(f.attempts.recent) != 0 || !f.stop() || f.trace != "permit block stop " {
		t.Fatal("failed to close on unavailable WFP", code, f.trace)
	}
}

// Stand in for the adapter list, ConvertInterfaceIndexToLuid, both
// GetBestInterfaceEx results and the external IPv4 routing table.
func testProbe(v4, v6 *uint32, luid *uint64) routeProbe {
	return routeProbe{
		link: func() (int, bool, error) { return 7, true, nil },
		luid: func(index int) uint64 {
			if index != 7 {
				return 0
			}
			return *luid
		},
		best:     func() (uint32, uint32) { return *v4, *v6 },
		external: func(uint64) uplink { return uplink{luid: 8} },
	}
}

func TestBoundClientStaysBlockedUntilBothRoutesReturn(t *testing.T) {
	for _, missing := range [][2]uint32{{0, 7}, {7, 0}, {0, 0}, {9, 9}} {
		f := connectedFixture(t)
		v4, v6, luid := missing[0], missing[1], uint64(5)
		probe := testProbe(&v4, &v6, &luid)
		check := func(want string) {
			t.Helper()
			if code := f.check(probe.sample, f.allow); code != 0 || f.trace != want {
				t.Fatal(missing, code, f.trace)
			}
		}
		for i := 0; i < 3; i++ {
			check("permit block ")
		}
		check("permit block stop ")
		if f.running != nil || len(f.attempts.recent) != 1 {
			t.Fatal("restart not scheduled")
		}
		// The new job sees just one family, then one healthy sample.
		// Neither that sample nor a sleeping job can authorize traffic.
		f.launch()
		luid, v4, v6 = 6, 7, 0
		check("permit block stop ")
		v6 = 7
		check("permit block stop ")
		f.power(pbtSuspend)
		check("permit block stop ")
		f.power(pbtResumeCritical)
		check("permit block stop ")
		check("permit block stop permit ")
		if f.luid != 6 || f.revoke == nil || len(f.attempts.recent) != 1 {
			t.Fatal("new job did not requalify")
		}
	}
}

func TestAdapterChangeDuringRouteReadRevokesSession(t *testing.T) {
	for _, change := range []string{"index reuse", "adapter gone", "link query failed", "missing LUID", "unknown link"} {
		t.Run(change, func(t *testing.T) {
			f := connectedFixture(t)
			v4, v6, luid := uint32(7), uint32(7), uint64(5)
			probe := testProbe(&v4, &v6, &luid)
			if change == "missing LUID" {
				luid = 0
			}
			read := false
			probe.external = func(uint64) uplink {
				read = true
				if change == "index reuse" {
					luid++
				}
				return f.path.external
			}
			probe.link = func() (int, bool, error) {
				if change == "unknown link" || (read && change == "link query failed") {
					return 0, false, refused
				}
				return 7, !read || change != "adapter gone", nil
			}
			if code := f.check(probe.sample, f.allow); code != 0 || f.revoke != nil || f.trace != "permit block " {
				t.Fatal("inconsistent sample", code, f.trace)
			}
			if change == "index reuse" {
				f.path.tunnel = luid
				f.tick(t)
				if f.trace != "permit block stop " {
					t.Fatal("adopted a replacement adapter", f.trace)
				}
			}
		})
	}
}

func TestFailedReconnectCannotReleasePersistentBlocks(t *testing.T) {
	for _, reason := range []uint32{5, 6, 10} {
		f := connectedFixture(t)
		f.path = routePath{}
		for i := 0; i < 4; i++ {
			f.tick(t)
		}
		for retry := 1; retry <= 4; retry++ {
			if reason != 5 {
				f.launch()
				if reason == 10 {
					f.path.tunnel = 5
				}
				for i := 0; i < 59; i++ {
					f.tick(t)
				}
				if retry == 4 {
					// A single recovered sample on the last tick must not
					// change the error diagnosis or extend the deadline.
					f.path = routePath{5, uplink{luid: 8}}
				}
			}
			code := f.check(func() routePath { return f.path }, f.allow)
			if f.running != nil || f.revoke != nil || (retry < 4 && code != 0) || (retry == 4 && code != reason) {
				t.Fatal("failure budget", reason, retry, code, f.trace)
			}
		}
		if code := f.finish(false, func() error { t.Fatal("released after service error"); return nil }); code != 0 {
			t.Fatal("failed cleanup", code)
		}
	}
}
