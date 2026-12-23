// SPDX-License-Identifier: AGPL-3.0-only
package main

import (
	"fmt"
	"os"

	"golang.org/x/sys/windows"
	"golang.org/x/sys/windows/svc"
	"golang.org/x/sys/windows/svc/mgr"
)

// The named kernel object only serializes local operations. Existence
// conveys no authority. A pre-existing object always prevents a change.
func exclusive() (windows.Handle, error) {
	name, _ := windows.UTF16PtrFromString("Global\\ProxyWorkbenchTunnel-WFP-v1")
	h, err := windows.CreateMutex(nil, false, name)
	if err != nil && h != 0 {
		windows.CloseHandle(h)
	}
	return h, err
}

func serviceStopped() bool {
	manager, err := windows.OpenSCManager(nil, nil, windows.SC_MANAGER_CONNECT)
	if err != nil {
		return false
	}
	defer windows.CloseServiceHandle(manager)
	name, _ := windows.UTF16PtrFromString(serviceName)
	h, err := windows.OpenService(manager, name, windows.SERVICE_QUERY_STATUS)
	if err == windows.ERROR_SERVICE_DOES_NOT_EXIST {
		return true
	}
	if err != nil {
		return false
	}
	defer windows.CloseServiceHandle(h)
	status, err := (&mgr.Service{Handle: h}).Query()
	return err == nil && status.State == svc.Stopped && status.ProcessId == 0
}

// No dependency on an intact installation, a working core or a network.
// Do not let a remote session lift the block after a failed connection.
func recovery(args []string) int {
	release := len(args) == 2 && args[0] == "--release-guard" && args[1] == "--allow-direct"
	if !release && !(len(args) == 1 && args[0] == "--guard-status") {
		return 2
	}
	var id uint32
	if !windows.GetCurrentProcessToken().IsElevated() || windows.ProcessIdToSessionId(uint32(os.Getpid()), &id) != nil ||
		id == 0 || id == 0xffffffff || id != windows.WTSGetActiveConsoleSessionId() {
		return 2
	}
	if release {
		h, err := exclusive()
		if err != nil {
			return 3
		}
		defer windows.CloseHandle(h)
		if !serviceStopped() {
			return 3
		}
		if releaseGuard() != nil {
			return 4
		}
	}
	s, err := openEngine(false)
	if err != nil {
		return 4
	}
	defer s.Close()
	data, err := owned(s)
	found := data != nil
	if err != nil || (found && release) {
		return 4
	}
	if found {
		fmt.Println("guard_registration=present")
	} else {
		fmt.Println("guard_registration=absent")
	}
	return 0
}
