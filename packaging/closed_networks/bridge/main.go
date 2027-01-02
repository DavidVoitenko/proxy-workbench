//go:build linux

// The place of Android between the phone's Java and its core: Java has no local sockets with descriptors outside of
// Android. This program opens the same abstract socket that the app would, starts the real core, hands it the TUN
// device where the app would, and copies everything else unchanged between the core and the pipes of Java.
package main

import (
	"io"
	"net"
	"os"
	"os/exec"
	"strconv"
	"sync"
	"syscall"
	"time"
	"unsafe"
)

func tun(name string) int {
	fd, err := syscall.Open("/dev/net/tun", syscall.O_RDWR, 0)
	if err != nil {
		os.Exit(3)
	}
	var request [40]byte
	copy(request[:15], name)
	*(*uint16)(unsafe.Pointer(&request[16])) = 0x0001 | 0x1000 // IFF_TUN | IFF_NO_PI
	for try := 0; ; try++ { // The core before this one may still be closing it.
		if _, _, code := syscall.Syscall(syscall.SYS_IOCTL, uintptr(fd), 0x400454ca, uintptr(unsafe.Pointer(&request[0]))); code == 0 {
			return fd
		}
		if try == 50 {
			os.Exit(4)
		}
		time.Sleep(20 * time.Millisecond)
	}
}

func main() {
	core, device := os.Args[1], os.Args[2]
	name := "lab-" + strconv.Itoa(os.Getpid())
	server, err := net.ListenUnix("unix", &net.UnixAddr{Name: "@" + name, Net: "unix"})
	if err != nil {
		os.Exit(2)
	}
	child := exec.Command(core, name)
	child.Stderr = os.Stderr
	child.SysProcAttr = &syscall.SysProcAttr{Pdeathsig: syscall.SIGKILL}
	if child.Start() != nil {
		os.Exit(2)
	}
	_ = server.SetDeadline(time.Now().Add(8 * time.Second))
	link, err := server.AcceptUnix()
	if err != nil {
		os.Exit(2)
	}
	var out sync.Mutex
	go func() { // from Java to the core
		first := make([]byte, 1)
		if _, err := io.ReadFull(os.Stdin, first); err != nil {
			os.Exit(0)
		}
		if first[0] == 1 || first[0] == 3 {
			fd := tun(device)
			_, _, err = link.WriteMsgUnix(first, syscall.UnixRights(fd), nil)
			_ = syscall.Close(fd)
		} else {
			_, err = link.Write(first)
		}
		if err == nil {
			_, _ = io.Copy(link, os.Stdin)
		}
		_ = child.Process.Kill()
		os.Exit(0)
	}()
	buffer, side := make([]byte, 65536), make([]byte, 1024)
	for { // from the core to Java
		n, extra, _, _, err := link.ReadMsgUnix(buffer, side)
		if extra > 0 { // A socket that Android would bind to its network. Here there is one network.
			if messages, err := syscall.ParseSocketControlMessage(side[:extra]); err == nil {
				for _, message := range messages {
					if files, err := syscall.ParseUnixRights(&message); err == nil {
						for _, fd := range files {
							_ = syscall.Close(fd)
						}
					}
				}
			}
		}
		if n > 0 {
			out.Lock()
			_, _ = os.Stdout.Write(buffer[:n])
			out.Unlock()
		}
		if err != nil || n == 0 {
			break
		}
	}
	_ = child.Process.Kill()
	_ = child.Wait()
	if status, ok := child.ProcessState.Sys().(syscall.WaitStatus); ok && status.Exited() {
		os.Exit(status.ExitStatus())
	}
}
