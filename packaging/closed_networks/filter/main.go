// The filter of the laboratory: a program between two network namespaces. All packets of the person's machine come to
// it through one TUN device, and it decides which of them go on. It never sees a real network.
package main

import (
	"bufio"
	"crypto/rand"
	"encoding/json"
	"flag"
	"fmt"
	"net"
	"net/netip"
	"os"
	"os/signal"
	"syscall"
	"time"
)

func fail(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, "filter:", err)
		os.Exit(1)
	}
}

// examine is the active probe: it connects like a stranger, sends bytes that mean nothing and waits for a word.
func examine(to netip.AddrPort, answer func(string)) {
	go func() {
		for _, size := range []int{8, 50, 221} {
			connection, err := net.DialTimeout("tcp", to.String(), 5*time.Second)
			if err != nil {
				answer("closed")
				return
			}
			noise := make([]byte, size)
			_, _ = rand.Read(noise)
			_ = connection.SetDeadline(time.Now().Add(4 * time.Second))
			_, _ = connection.Write(noise)
			n, _ := connection.Read(noise)
			connection.Close()
			if n > 0 {
				answer("speaks")
				return
			}
		}
		answer("silent")
	}()
}

func main() {
	file := flag.String("profile", "", "JSON file with the settings")
	device := flag.String("tun", "dpi0", "TUN device that exists already")
	logged := flag.String("log", "", "file for one JSON line per decision")
	where := flag.String("names", "", "JSON file: name -> addresses")
	flag.Parse()
	raw, err := os.ReadFile(*file)
	fail(err)
	settings, err := readProfile(raw)
	fail(err)
	places := map[string][]netip.Addr{}
	if *where != "" {
		raw, err = os.ReadFile(*where)
		fail(err)
		fail(json.Unmarshal(raw, &places))
	}
	tun, err := openTUN(*device)
	fail(err)
	e := newEngine(settings, places)
	e.probe = examine
	e.emit = func(raw []byte) { _, _ = syscall.Write(tun, raw) }
	if *logged != "" {
		out, err := os.Create(*logged)
		fail(err)
		lines := make(chan []byte, 1<<16)
		e.log = func(row map[string]any) {
			line, _ := json.Marshal(row)
			select {
			case lines <- append(line, '\n'):
			default:
			}
		}
		go func() {
			buffer := bufio.NewWriter(out)
			for {
				select {
				case line := <-lines:
					_, _ = buffer.Write(line)
				case <-time.After(200 * time.Millisecond):
					_ = buffer.Flush()
				}
			}
		}()
	}
	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGTERM, syscall.SIGINT)
	go func() { <-quit; time.Sleep(400 * time.Millisecond); os.Exit(0) }()
	fmt.Println("ready")
	buffer := make([]byte, 65536)
	for {
		n, err := syscall.Read(tun, buffer)
		if err == syscall.EINTR || err == syscall.EAGAIN {
			continue
		}
		fail(err)
		for _, packet := range e.Handle(buffer[:n]) {
			_, _ = syscall.Write(tun, packet)
		}
	}
}
