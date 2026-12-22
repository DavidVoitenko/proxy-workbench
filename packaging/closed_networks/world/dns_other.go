//go:build !linux

package main

import "net"

func (w *world) datagrams(*net.UDPConn) {}
