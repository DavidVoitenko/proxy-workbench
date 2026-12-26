// SPDX-License-Identifier: GPL-3.0-only

//go:build !linux

package main

import "net"

func besideSameLink(_ net.Listener, name string, index int, host string) bool {
	if name == "" && index == 0 {
		return true
	}
	card, err := net.InterfaceByName(name)
	if err != nil || card.Index != index {
		return false
	}
	addresses, err := card.Addrs()
	if err != nil {
		return false
	}
	for _, address := range addresses {
		if ip, ok := address.(*net.IPNet); ok && ip.IP.String() == host {
			return true
		}
	}
	return false
}
