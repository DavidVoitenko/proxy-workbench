// SPDX-License-Identifier: MIT
package main

// These states are also used by the platform-independent lifecycle tests.
// The process handle, never its current image name, determines which child
// can be stopped. No automatic reconnect or start after a failure.
type phase int

const (
	waiting phase = iota
	connected
	failed
)

type readiness struct {
	phase       phase
	consecutive int
	ticks       int
}

func (r *readiness) observe(alive, routed bool) phase {
	if !alive || r.phase == failed {
		r.phase = failed
		return r.phase
	}
	r.ticks++
	switch r.phase {
	case waiting:
		if routed {
			r.consecutive++
		} else {
			r.consecutive = 0
		}
		if r.consecutive >= 2 {
			r.phase = connected
			r.consecutive = 0
		} else if r.ticks >= 60 {
			r.phase = failed
		}
	case connected:
		if !routed {
			r.consecutive++
		} else {
			r.consecutive = 0
		}
		if r.consecutive >= 4 {
			r.phase = failed
		}
	}
	return r.phase
}
