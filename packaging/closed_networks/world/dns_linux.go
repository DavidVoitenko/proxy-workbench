package main

import (
	"net"
	"syscall"
	"unsafe"
)

// datagrams answers from the very address that was asked: this machine has all of them.
func (w *world) datagrams(socket *net.UDPConn) {
	raw, _ := socket.SyscallConn()
	_ = raw.Control(func(fd uintptr) { _ = syscall.SetsockoptInt(int(fd), syscall.IPPROTO_IP, syscall.IP_PKTINFO, 1) })
	buffer, side := make([]byte, 4096), make([]byte, 256)
	for {
		n, extra, _, from, err := socket.ReadMsgUDP(buffer, side)
		if err != nil {
			return
		}
		reply := w.answer(buffer[:n])
		if reply == nil {
			continue
		}
		var back []byte
		if messages, err := syscall.ParseSocketControlMessage(side[:extra]); err == nil {
			for _, message := range messages {
				if message.Header.Level != syscall.IPPROTO_IP || message.Header.Type != syscall.IP_PKTINFO {
					continue
				}
				asked := (*syscall.Inet4Pktinfo)(unsafe.Pointer(&message.Data[0]))
				back = make([]byte, syscall.CmsgSpace(syscall.SizeofInet4Pktinfo))
				head := (*syscall.Cmsghdr)(unsafe.Pointer(&back[0]))
				head.Level, head.Type = syscall.IPPROTO_IP, syscall.IP_PKTINFO
				head.SetLen(syscall.CmsgLen(syscall.SizeofInet4Pktinfo))
				(*syscall.Inet4Pktinfo)(unsafe.Pointer(&back[syscall.CmsgLen(0)])).Spec_dst = asked.Addr
			}
		}
		_, _, _ = socket.WriteMsgUDP(reply, back, from)
	}
}
