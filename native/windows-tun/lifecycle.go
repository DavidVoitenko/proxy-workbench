// SPDX-License-Identifier: AGPL-3.0-only
package main

import "time"

// These states are also used by the platform-independent lifecycle tests.
// The process handle, never its current image name, determines which child
// can be stopped.
type phase int

const (
	waiting phase = iota
	connected
	rechecking
	failed
)

type readiness struct {
	phase       phase
	consecutive int
	missing     int
	ticks       int
}

// Forget evidence of readiness on a power event. A duplicate wake must
// not grant another startup window to the same job or erase route loss.
func (r *readiness) interrupt() {
	if r.phase == connected {
		r.phase = rechecking
	}
	r.consecutive = 0
}

func (r *readiness) observe(alive, routed bool) phase {
	if !alive || r.phase == failed {
		r.phase = failed
		return r.phase
	}
	if r.phase == connected {
		if routed {
			return connected
		}
		r.interrupt()
	}
	r.ticks++
	if routed {
		r.consecutive++
		r.missing = 0
	} else {
		r.consecutive = 0
		r.missing++
	}
	if r.consecutive >= 2 {
		*r = readiness{phase: connected}
	} else if r.ticks >= 60 || (r.phase == rechecking && r.missing >= 4) {
		r.phase = failed
	}
	return r.phase
}

// Keep the budget across successful reconnects. A momentary healthy
// sample must not buy another four launches in the same window.
type failures struct{ recent []time.Time }

func (f *failures) next(now time.Time) (time.Duration, bool) {
	for len(f.recent) > 0 && now.Sub(f.recent[0]) >= 2*time.Minute {
		f.recent = f.recent[1:]
	}
	if len(f.recent) >= 4 {
		return 0, false
	}
	delay := time.Second << len(f.recent)
	f.recent = append(f.recent, now)
	return delay, true
}

// The default exit path retains the persistent blocks. Even a requested
// stop cannot remove them when child termination or revocation is uncertain.
type activeTunnel struct {
	stopChild func() bool
	revoke    func() error
	luid      uint64
}

func (a *activeTunnel) block() bool {
	if a.revoke == nil {
		return true
	}
	revoke := a.revoke
	a.revoke = nil
	return revoke() == nil
}

func (a *activeTunnel) stop() bool {
	ok := a.block()
	if a.stopChild != nil {
		ok = a.stopChild() && ok
		a.stopChild = nil
	}
	a.luid = 0
	return ok
}

func (a *activeTunnel) finish(explicitStop bool, release func() error) uint32 {
	if !a.stop() {
		return 7
	}
	if explicitStop && release() != nil {
		return 8
	}
	return 0
}
