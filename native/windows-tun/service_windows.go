// SPDX-License-Identifier: MIT
// The service has no install, elevation, IPC or arbitrary executable mode.
package main

import (
	"net"
	"os"
	"strings"
	"time"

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

func routes() bool {
	index, up, err := link()
	if err != nil || !up {
		return false
	}
	v4 := windows.SockaddrInet4{Addr: [4]byte{192, 0, 2, 1}}
	v6 := windows.SockaddrInet6{Addr: [16]byte{0x20, 0x01, 0x0d, 0xb8, 15: 1}}
	var first, second uint32
	return windows.GetBestInterfaceEx(&v4, &first) == nil && windows.GetBestInterfaceEx(&v6, &second) == nil && first == uint32(index) && second == uint32(index)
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
	core, err := launch(lockedFiles.root, dir, false)
	if err != nil {
		return true, 5
	}
	defer func() {
		if !core.close() {
			specific = true
			code = 7
		}
	}()
	state := readiness{}
	clock := time.NewTicker(250 * time.Millisecond)
	defer clock.Stop()
	for {
		select {
		case cmd, ok := <-commands:
			if !ok || cmd.Cmd == svc.Stop || cmd.Cmd == svc.Shutdown {
				states <- svc.Status{State: svc.StopPending, WaitHint: 10000}
				return false, 0
			}
			if cmd.Cmd == svc.Interrogate {
				states <- status
			}
		case <-clock.C:
			switch state.observe(core.running(), routes()) {
			case failed:
				return true, 6
			case connected:
				if status.State != svc.Running {
					status = svc.Status{State: svc.Running, Accepts: svc.AcceptStop | svc.AcceptShutdown}
					states <- status
					clock.Reset(time.Second)
				}
			case waiting:
				if state.ticks%12 == 0 {
					status.CheckPoint++
					states <- status
				}
			}
		}
	}
}

func main() {
	if len(os.Args) != 1 {
		os.Exit(2)
	}
	if ok, err := svc.IsWindowsService(); err != nil || !ok {
		os.Exit(2)
	}
	if svc.Run(serviceName, service{}) != nil {
		os.Exit(1)
	}
}
