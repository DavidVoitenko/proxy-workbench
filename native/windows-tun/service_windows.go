// SPDX-License-Identifier: MIT
// The service has no install, elevation, IPC or arbitrary executable mode.
package main

import (
	"net"
	"os"
	"path/filepath"
	"strings"
	"time"
	"unsafe"

	"github.com/tailscale/wf"
	"golang.org/x/sys/windows"
	"golang.org/x/sys/windows/svc"
)

type service struct{}

func link() (int, bool, error) {
	list, err := net.Interfaces()
	if err != nil {
		return 0, false, err
	}
	found := 0
	up := false
	for _, iface := range list {
		if strings.EqualFold(iface.Name, adapter) {
			if found != 0 || iface.Index <= 0 {
				return 0, false, refused
			}
			found = iface.Index
			up = iface.Flags&net.FlagUp != 0
		}
	}
	return found, up, nil
}

var toLUID = windows.NewLazySystemDLL("iphlpapi.dll").NewProc("ConvertInterfaceIndexToLuid")

func routeLUID() uint64 {
	index, up, err := link()
	if err != nil || !up {
		return 0
	}
	v4 := windows.SockaddrInet4{Addr: [4]byte{192, 0, 2, 1}}
	v6 := windows.SockaddrInet6{Addr: [16]byte{0x20, 0x01, 0x0d, 0xb8, 15: 1}}
	var first, second uint32
	if windows.GetBestInterfaceEx(&v4, &first) != nil || windows.GetBestInterfaceEx(&v6, &second) != nil || first != uint32(index) || second != first {
		return 0
	}
	var luid uint64
	result, _, _ := toLUID.Call(uintptr(index), uintptr(unsafe.Pointer(&luid)))
	if result != 0 {
		return 0
	}
	return luid
}

func (service) Execute(args []string, commands <-chan svc.ChangeRequest, states chan<- svc.Status) (specific bool, code uint32) {
	status := svc.Status{State: svc.StartPending, WaitHint: 30000, CheckPoint: 1}
	states <- status
	reason, err := svc.DynamicStartReason()
	if err != nil || reason != svc.StartReasonDemand || len(args) != 1 || !strings.EqualFold(args[0], serviceName) {
		return true, 1
	}
	account, err := windows.GetCurrentProcessToken().GetTokenUser()
	if err != nil || !account.User.Sid.IsWellKnown(windows.WinLocalSystemSid) {
		return true, 1
	}
	h, err := exclusive()
	if err != nil {
		return true, 9
	}
	defer windows.CloseHandle(h)
	lockedFiles := &locked{}
	defer lockedFiles.close()
	if lockedFiles.verify() != nil {
		return true, 2
	}
	if idx, _, err := link(); err != nil || idx != 0 {
		return true, 3
	}
	dir, err := runtimeDir(lockedFiles.root)
	if err != nil {
		return true, 2
	}
	defer os.RemoveAll(dir)
	probe, err := launch(lockedFiles.root, dir, true)
	if err != nil {
		return true, 4
	}
	checked := probe.checked()
	if !probe.close() || !checked {
		return true, 4
	}
	status.CheckPoint++
	states <- status
	app, err := wf.AppID(filepath.Join(lockedFiles.root, "mihomo.exe"))
	if err != nil || app == "" || toLUID.Find() != nil || setGuard(true) != nil {
		return true, 8
	}
	var attempts failures
	var active activeTunnel
	var core *child
	var state readiness
	var next time.Time
	defer func() {
		if !active.stop() {
			specific = true
			code = 7
		}
	}()
	clock := time.NewTicker(250 * time.Millisecond)
	defer clock.Stop()
	for {
		select {
		case cmd, ok := <-commands:
			if !ok || cmd.Cmd == svc.Stop || cmd.Cmd == svc.Shutdown {
				states <- svc.Status{State: svc.StopPending, WaitHint: 15000}
				code = active.finish(ok && cmd.Cmd == svc.Stop, releaseGuard)
				return code != 0, code
			}
			if cmd.Cmd == svc.Interrogate {
				states <- status
			}
		case now := <-clock.C:
			if status.State == svc.StartPending && (core == nil || state.ticks%12 == 0) {
				status.CheckPoint++
				states <- status
			}
			if core == nil {
				if now.Before(next) {
					continue
				}
				// An adapter remaining after a previous job is never adopted.
				if idx, _, e := link(); e == nil && idx == 0 {
					core, err = launch(lockedFiles.root, dir, false)
					if err == nil {
						active.stopChild = core.close
					}
				}
				state = readiness{}
			}
			alive := core != nil && core.running()
			var luid uint64
			if alive {
				luid = routeLUID()
			}
			if active.luid != 0 && luid != 0 && luid != active.luid {
				alive = false
			}
			switch state.observe(alive, luid != 0) {
			case failed:
				missing := core == nil
				if !active.stop() {
					return true, 7
				}
				core = nil
				delay, retry := attempts.next(time.Now())
				if !retry {
					if missing {
						return true, 5
					}
					return true, 6
				}
				next = time.Now().Add(delay)
				clock.Reset(250 * time.Millisecond)
			case connected:
				if active.revoke == nil {
					if luid == 0 || routeLUID() != luid || !core.running() {
						return true, 6
					}
					active.revoke, err = allowTunnel(lockedFiles.endpoint, app, luid)
					if err != nil {
						return true, 8
					}
					active.luid = luid
					if routeLUID() != luid || !core.running() {
						return true, 6
					}
					if status.State != svc.Running {
						status = svc.Status{State: svc.Running, Accepts: svc.AcceptStop | svc.AcceptShutdown}
						states <- status
					}
					clock.Reset(time.Second)
				}
			}
		}
	}
}

func main() {
	if len(os.Args) > 1 {
		os.Exit(recovery(os.Args[1:]))
	}
	if ok, err := svc.IsWindowsService(); err != nil || !ok {
		os.Exit(2)
	}
	if svc.Run(serviceName, service{}) != nil {
		os.Exit(1)
	}
}
