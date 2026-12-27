// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"net"
	"net/netip"

	"github.com/metacubex/wireguard-go/conn"
)

// loopBind carries a WireGuard server without a socket outside loopback.
type loopBind struct{ *net.UDPConn }

func (b *loopBind) Open(uint16) ([]conn.ReceiveFunc, uint16, error) {
	socket, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		return nil, 0, err
	}
	b.UDPConn = socket
	receive := func(packets [][]byte, sizes []int, from []conn.Endpoint) (int, error) {
		n, address, err := socket.ReadFromUDPAddrPort(packets[0])
		sizes[0], from[0] = n, &conn.StdNetEndpoint{AddrPort: address}
		return 1, err
	}
	return []conn.ReceiveFunc{receive}, uint16(socket.LocalAddr().(*net.UDPAddr).Port), nil
}

func (b *loopBind) Close() error {
	if b.UDPConn == nil {
		return nil
	}
	return b.UDPConn.Close()
}

func (b *loopBind) Send(packets [][]byte, to conn.Endpoint) error {
	for _, packet := range packets {
		if _, err := b.WriteToUDPAddrPort(packet, to.(*conn.StdNetEndpoint).AddrPort); err != nil {
			return err
		}
	}
	return nil
}
func (*loopBind) SetMark(uint32) error { return nil }
func (*loopBind) BatchSize() int       { return 1 }
func (*loopBind) ParseEndpoint(text string) (conn.Endpoint, error) {
	address, err := netip.ParseAddrPort(text)
	return &conn.StdNetEndpoint{AddrPort: address}, err
}
