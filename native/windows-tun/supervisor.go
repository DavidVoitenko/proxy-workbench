// SPDX-License-Identifier: AGPL-3.0-only
package main

import "time"

// SCM forwards these PBT_APM* event types. ResumeAutomatic can be followed
// by ResumeSuspend, and suspend notification can be missing.
const (
	pbtSuspend         = 0x04
	pbtResumeCritical  = 0x06
	pbtResumeSuspend   = 0x07
	pbtResumeAutomatic = 0x12
)

type routePath struct {
	tunnel   uint64 // zero unless both route families select pwbtun0
	external uplink
}

type supervisor struct {
	activeTunnel
	sleeping bool
	running  func() bool
	state    readiness
	previous routePath
	bound    uplink
	attempts failures
	next     time.Time
}

func (s *supervisor) power(event uint32) bool {
	switch event {
	case pbtSuspend:
		s.sleeping = true
	case pbtResumeAutomatic, pbtResumeCritical, pbtResumeSuspend:
		s.sleeping = false
	default:
		return true
	}
	// Keep the job and the identities it was bound to. Recheck before
	// restoring permits, even on a resume with no preceding suspend.
	s.state.interrupt()
	s.previous = routePath{}
	return s.block()
}

func (s *supervisor) retry(reason uint32) uint32 {
	if !s.stop() {
		return 7
	}
	s.running = nil
	s.bound = uplink{}
	s.state = readiness{}
	s.previous = routePath{}
	now := time.Now()
	delay, ok := s.attempts.next(now)
	if !ok {
		return reason
	}
	s.next = now.Add(delay)
	return 0
}

func (s *supervisor) recheck(want routePath, sample func() routePath) uint32 {
	got := sample()
	if !s.running() || got.tunnel != want.tunnel {
		return 6
	}
	if got.external != want.external {
		return 10
	}
	return 0
}

// Called by the service's single control loop. Never reconnect in a
// background goroutine that could outlive a Stop or replace an active job.
func (s *supervisor) check(sample func() routePath, allow func(routePath) (func() error, error)) uint32 {
	if s.sleeping {
		return 0
	}
	if s.running == nil {
		return s.retry(5)
	}
	if !s.running() {
		return s.retry(6)
	}
	path := sample()
	if !s.running() {
		return s.retry(6)
	}
	if s.luid != 0 && path.tunnel != 0 && s.luid != path.tunnel {
		return s.retry(6)
	}
	if s.bound.luid != 0 && path.external.luid != 0 && s.bound != path.external {
		return s.retry(10)
	}
	valid := path.tunnel != 0 && path.external.luid != 0 && path.external.luid != path.tunnel
	if !valid && !s.block() {
		return 7
	}
	// A temporary loss revokes immediately. Keep the four-sample grace
	// for restarting the job, but require two new matches to reopen.
	previous := s.previous
	if previous != path {
		s.state.consecutive = 0
	}
	s.previous = path
	switch s.state.observe(true, valid) {
	case failed:
		// The deadline can land on the first good sample after a TUN
		// failure. Preserve that diagnosis until two samples agree.
		if path.tunnel == 0 || (valid && previous.tunnel != path.tunnel) {
			return s.retry(6)
		}
		return s.retry(10)
	case connected:
		if s.revoke != nil {
			return 0
		}
		if reason := s.recheck(path, sample); reason != 0 {
			return s.retry(reason)
		}
		revoke, err := allow(path)
		if err != nil || revoke == nil {
			return 8
		}
		s.revoke, s.luid, s.bound = revoke, path.tunnel, path.external
		if reason := s.recheck(path, sample); reason != 0 {
			return s.retry(reason)
		}
	}
	return 0
}
