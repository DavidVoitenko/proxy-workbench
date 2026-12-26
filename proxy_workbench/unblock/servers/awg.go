// Userspace AmneziaWG listener. No TUN device, forwarding sysctl or root privileges.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/netip"
	"os"
	"os/signal"
	"sync"
	"syscall"
	"time"

	awg "github.com/metacubex/amneziawg-go/device_v1"
	wg "github.com/metacubex/sing-wireguard"
	"github.com/metacubex/sing/common/buf"
	M "github.com/metacubex/sing/common/metadata"
	N "github.com/metacubex/sing/common/network"
	"github.com/metacubex/wireguard-go/conn"
	"github.com/metacubex/wireguard-go/device"
)

type config struct {
	Deny      []netip.Prefix
	Listeners []string
}

type flow struct{ src, dst netip.AddrPort }
type forward struct {
	deny []netip.Prefix
	tcp  chan struct{}
	mu   sync.Mutex
	udp  map[flow]*net.UDPConn
}

func (f *forward) allowed(dst netip.AddrPort) bool {
	addr := dst.Addr().Unmap()
	if !addr.IsValid() || dst.Port() == 0 {
		return false
	}
	for _, prefix := range f.deny {
		if prefix.Contains(addr) {
			return false
		}
	}
	return true
}

func (f *forward) NewConnection(ctx context.Context, c net.Conn, m M.Metadata) error {
	defer c.Close()
	if !f.allowed(m.Destination.AddrPort()) {
		return net.ErrClosed
	}
	select {
	case f.tcp <- struct{}{}:
		defer func() { <-f.tcp }()
	default:
		return net.ErrClosed
	}
	d := net.Dialer{Timeout: 10 * time.Second}
	out, err := d.DialContext(ctx, "tcp", m.Destination.AddrPort().String())
	if err != nil {
		return err
	}
	defer out.Close()
	// Bound idle sessions even if a peer disappears without a FIN.
	copySide := func(to, from net.Conn) {
		b := make([]byte, 32768)
		for {
			until := time.Now().Add(5 * time.Minute)
			c.SetDeadline(until)
			out.SetDeadline(until)
			n, err := from.Read(b)
			if n > 0 {
				if _, writeErr := to.Write(b[:n]); writeErr != nil {
					break
				}
			}
			if err != nil {
				break
			}
		}
		if w, ok := to.(interface{ CloseWrite() error }); ok {
			w.CloseWrite()
		}
	}
	done := make(chan struct{})
	go func() { defer close(done); copySide(out, c) }()
	copySide(c, out)
	c.Close()
	out.Close()
	<-done
	return nil
}

func (f *forward) NewPacket(_ context.Context, src netip.AddrPort, b *buf.Buffer, m M.Metadata, init func(N.PacketConn) N.PacketWriter) {
	defer b.Release()
	key := flow{src, m.Destination.AddrPort()}
	if !f.allowed(key.dst) {
		return
	}
	f.mu.Lock()
	socket := f.udp[key]
	if socket == nil && len(f.udp) < 512 {
		// A connected socket accepts replies from exactly one destination.
		socket, _ = net.DialUDP("udp", nil, net.UDPAddrFromAddrPort(key.dst))
		if socket != nil {
			f.udp[key] = socket
			go f.replies(key, socket, init(nil))
		}
	}
	f.mu.Unlock()
	if socket != nil {
		socket.SetDeadline(time.Now().Add(time.Minute))
		socket.Write(b.Bytes())
	}
}

func (f *forward) replies(key flow, socket *net.UDPConn, writer N.PacketWriter) {
	defer func() {
		f.mu.Lock()
		delete(f.udp, key)
		f.mu.Unlock()
		socket.Close()
	}()
	b := make([]byte, 65535)
	for {
		n, err := socket.Read(b)
		if err != nil || writer.WritePacket(buf.As(b[:n]), M.SocksaddrFromNetIP(key.dst)) != nil {
			return
		}
	}
}

func listen(settings string, deny []netip.Prefix) (*awg.Device, error) {
	stack, err := wg.NewStackDevice([]netip.Prefix{netip.MustParsePrefix("10.77.0.1/24"), netip.MustParsePrefix("fd77::1/64")}, 1280)
	if err != nil {
		return nil, err
	}
	f := &forward{deny: deny, tcp: make(chan struct{}, 512), udp: make(map[flow]*net.UDPConn)}
	if err = stack.RegisterForward(wg.ForwardOptions{Handler: f}); err != nil {
		stack.Close()
		return nil, err
	}
	dev := awg.NewDevice(stack, conn.NewDefaultBind(), device.NewLogger(device.LogLevelSilent, ""), 0)
	if err = dev.IpcSet(settings); err == nil {
		err = dev.Up()
	}
	if err != nil {
		dev.Close()
		return nil, err
	}
	return dev, nil
}

func run() error {
	invalid := errors.New("invalid settings")
	if len(os.Args) != 2 {
		return invalid
	}
	in, err := os.Open(os.Args[1])
	if err != nil {
		return err
	}
	raw, err := io.ReadAll(io.LimitReader(in, 65537))
	in.Close()
	var cfg config
	if err != nil || len(raw) > 65536 || json.Unmarshal(raw, &cfg) != nil || len(cfg.Deny) == 0 || len(cfg.Listeners) < 1 || len(cfg.Listeners) > 2 {
		return invalid
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	for _, settings := range cfg.Listeners {
		dev, err := listen(settings, cfg.Deny)
		if err != nil {
			return err
		}
		defer dev.Close()
	}
	<-ctx.Done()
	return nil
}

func main() {
	if run() != nil {
		os.Exit(1)
	} // Diagnostics from the device may contain a private key.
}
