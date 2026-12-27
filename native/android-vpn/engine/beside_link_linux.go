// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"net"
	"runtime"

	"golang.org/x/sys/unix"
)

// Android restricts netlink. Query the listener directly without opening another socket.
func besideSameLink(ln net.Listener, name string, index int, host string) bool {
	if index <= 0 || name == "" {
		return runtime.GOOS != "android" && index == 0 && name == ""
	}
	tcp, ok := ln.(*net.TCPListener)
	if !ok {
		return false
	}
	raw, err := tcp.SyscallConn()
	if err != nil {
		return false
	}
	req, err := unix.NewIfreq(name)
	if err != nil {
		return false
	}
	match := false
	err = raw.Control(func(fd uintptr) {
		if unix.IoctlIfreq(int(fd), unix.SIOCGIFINDEX, req) != nil || int(req.Uint32()) != index ||
			unix.IoctlIfreq(int(fd), unix.SIOCGIFADDR, req) != nil {
			return
		}
		addr, err := req.Inet4Addr()
		match = err == nil && net.IP(addr).String() == host
	})
	return err == nil && match
}
