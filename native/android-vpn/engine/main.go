// SPDX-License-Identifier: GPL-3.0-only
// This process has no listening socket. One app-owned connection supplies
// the VPN fd, the selected node and the lifetime of the parent service.
package main

import (
	"context"
	"crypto/rand"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/netip"
	"os"
	"runtime/debug"
	"sync"
	"sync/atomic"
	"syscall"
	"time"

	"github.com/metacubex/mihomo/component/dialer"
	"github.com/metacubex/mihomo/component/keepalive"
	"github.com/metacubex/mihomo/config"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/hub/executor"
	"github.com/metacubex/mihomo/listener"
	"github.com/metacubex/mihomo/log"
	"github.com/miekg/dns"
)

type node struct {
	Server, Password, SNI, DNS string
	Port                       int
	CellularOnly               bool
}

// lean says how much the Go heap may grow. A limit below what is alive would only keep a weak processor busy, so
// phones with more memory get more room. The size stands in the first line of /proc/meminfo.
func lean(meminfo string) (percent int, limit int64) {
	var kb int64
	if _, err := fmt.Sscanf(meminfo, "MemTotal: %d kB", &kb); err != nil || kb <= 0 || kb > 3<<20 {
		return 75, 160 << 20
	}
	if kb <= 2<<20 {
		return 40, 48 << 20
	}
	return 50, 72 << 20
}

var lastTrimNs atomic.Int64

// trimMemory releases idle Go heap pages back to the OS, rate-limited to once per 30 seconds.
func trimMemory() {
	now := time.Now().UnixNano()
	prev := lastTrimNs.Load()
	if prev > 0 && now-prev < int64(30*time.Second) {
		return
	}
	if lastTrimNs.CompareAndSwap(prev, now) {
		go debug.FreeOSMemory()
	}
}

// Bound Go heap growth unless the caller explicitly configured env vars.
func configureRuntime() {
	info, _ := os.ReadFile("/proc/meminfo")
	percent, limit := lean(string(info))
	if os.Getenv("GOGC") == "" {
		debug.SetGCPercent(percent)
	}
	if os.Getenv("GOMEMLIMIT") == "" {
		debug.SetMemoryLimit(limit)
	}
	keepalive.SetDisableKeepAlive(true)
}

// A check-only request carries no descriptor and never applies a configuration.
const checkOnly = -1

func (n node) config(fd int) (*config.Config, error) {
	if fd != checkOnly && fd < 3 {
		return nil, errors.New("invalid descriptor")
	}
	// Only the app's fixed schema reaches the core. Never parse an
	// imported file as a Mihomo profile or allow direct fallback.
	profile := map[string]any{
		"mode": "rule", "log-level": "silent", "ipv6": true, "find-process-mode": "off",
		"profile": map[string]any{"store-selected": false, "store-fake-ip": false},
		"dns":     map[string]any{"enable": false},
		"proxies": []any{map[string]any{"name": "Owned", "type": "trojan", "network": "tcp",
			"server": n.Server, "port": n.Port, "sni": n.SNI, "password": n.Password,
			"udp": true, "skip-cert-verify": false}},
		"rules": []string{"MATCH,Owned"},
	}
	if fd != checkOnly {
		profile["tun"] = map[string]any{"enable": true, "file-descriptor": fd, "mtu": 1280,
			"stack": "gvisor", "auto-route": false, "auto-detect-interface": false,
			"dns-hijack": []string{}, "dns-mode": "disabled", "disable-icmp-forwarding": true}
	}
	cfg, err := json.Marshal(profile)
	if err != nil {
		return nil, err
	}
	return executor.ParseWithBytes(cfg)
}

// A completed TLS handshake alone does not establish that the credential
// works. Require a matching DNS response through the actual selected proxy.
func check(ctx context.Context, p C.Proxy, resolver netip.Addr) bool {
	conn, err := p.DialContext(ctx, &C.Metadata{NetWork: C.TCP, DstIP: resolver, DstPort: 53})
	if err != nil {
		return false
	}
	defer conn.Close()
	deadline, ok := ctx.Deadline()
	if !ok || conn.SetDeadline(deadline) != nil {
		return false
	}
	q := new(dns.Msg).SetQuestion(".", dns.TypeNS)
	var id [2]byte
	if _, err = rand.Read(id[:]); err != nil {
		return false
	}
	q.Id = binary.BigEndian.Uint16(id[:])
	stream := &dns.Conn{Conn: conn}
	if stream.WriteMsg(q) != nil {
		return false
	}
	a, err := stream.ReadMsg()
	return err == nil && a.Response && a.Id == q.Id && !a.Truncated && a.Rcode == dns.RcodeSuccess &&
		len(a.Question) == 1 && a.Question[0] == q.Question[0] && len(a.Answer) > 0
}

// The first byte names the request. 1 and 2 carry one owned server with and
// without the TUN, 3 and 4 do the same for the open mode. 5 asks a question about
// the network, see look.go.
func receive(conn *net.UnixConn) (fd int, kind byte, err error) {
	var b [1]byte
	ancillary := make([]byte, syscall.CmsgSpace(4))
	n, k, flags, _, err := conn.ReadMsgUnix(b[:], ancillary)
	invalid := errors.New("invalid VPN handoff")
	if err != nil || n != 1 || b[0] < 1 || b[0] > 5 || flags&syscall.MSG_CTRUNC != 0 {
		return -1, 0, invalid
	}
	if b[0]%2 == 0 || b[0] == 5 {
		if k != 0 {
			return -1, 0, invalid
		}
		return checkOnly, b[0], nil
	}
	control, err := syscall.ParseSocketControlMessage(ancillary[:k])
	if err != nil || len(control) != 1 {
		return -1, 0, invalid
	}
	files, err := syscall.ParseUnixRights(&control[0])
	if err != nil || len(files) != 1 || files[0] < 3 {
		return -1, 0, invalid
	}
	return files[0], b[0], nil
}

// bindTime is for the app to take one socket. While it reads a list of servers it takes none.
var bindTime = 5 * time.Second

// Serialize descriptor handoffs so a bind acknowledgment always belongs
// to this socket. Abort the channel on timeout to discard any late reply.
func cellularHook(conn *net.UnixConn, bound <-chan struct{}) dialer.SocketControl {
	var mu sync.Mutex
	return func(_, _ string, raw syscall.RawConn) error {
		mu.Lock()
		defer mu.Unlock()
		var sent error
		err := raw.Control(func(fd uintptr) {
			_, _, sent = conn.WriteMsgUnix([]byte{'B'}, syscall.UnixRights(int(fd)), nil)
		})
		if err != nil {
			return err
		}
		if sent != nil {
			return sent
		}
		select {
		case _, ok := <-bound:
			if ok {
				return nil
			}
		case <-time.After(bindTime):
			conn.Close()
		}
		return errors.New("cellular bind unavailable")
	}
}

// watchParent returns when the parent is gone. Until then it takes approvals of sockets,
// answers for the desk, requests to look at the connection now and questions of the page that checks it.
func watchParent(conn *net.UnixConn, bound chan<- struct{}, questions *desk) {
	if bound != nil {
		defer close(bound)
	}
	var b [1]byte
	for {
		if _, err := io.ReadFull(conn, b[:]); err != nil {
			return
		}
		switch {
		case b[0] == 'C':
			select {
			case nudge <- struct{}{}:
			default: // one look is already due
			}
		case b[0] == 'z':
			setScreen(false)
		case b[0] == 'Z':
			setScreen(true)
		case b[0] == 'M':
			trimMemory()
		case b[0] == 'Q':
			var e examination
			if !framed(conn, &e) {
				return
			}
			select {
			case examinations <- e:
			default: // the person presses faster than anything can be measured
			}
		case b[0] == 'L':
			var cmd besideCommand
			if !framed(conn, &cmd) {
				return
			}
			if h := activeBeside.Load(); h != nil {
				h.handle(cmd)
			}
		case b[0] == 'P': // the person opens connections without encryption
			plainOpen.Store(true)
		case b[0] == 'p': // and closes them again
			ward.Load().shut()
		case b[0] == 'D' && questions != nil:
			if !questions.answer(conn) {
				return
			}
		case b[0] == 'B' && bound != nil:
			select {
			case bound <- struct{}{}:
			default:
				return
			}
		default:
			return
		}
	}
}

// Close the process and every copy of the fd even if the parent is killed
// during initialization or a network operation.
func guard(conn *net.UnixConn, bind bool, questions *desk) {
	var bound chan struct{}
	if bind {
		bound = make(chan struct{}, 1)
		dialer.DefaultSocketHook = cellularHook(conn, bound)
	}
	go func() {
		watchParent(conn, bound, questions)
		if h := activeBeside.Load(); h != nil {
			h.stop("ended")
		}
		os.Exit(0)
	}()
}

func run(conn *net.UnixConn) {
	conn.SetDeadline(time.Now().Add(10 * time.Second))
	fd, kind, err := receive(conn)
	if err != nil {
		return
	}
	switch kind {
	case 3, 4:
		runOpen(conn, fd)
		return
	case 5:
		runLook(conn)
		return
	}
	var n node
	if json.NewDecoder(io.LimitReader(conn, 2048)).Decode(&n) != nil {
		return
	}
	resolver, err := netip.ParseAddr(n.DNS)
	if err != nil || !resolver.Is4() {
		return
	}
	conn.SetDeadline(time.Time{})
	guard(conn, n.CellularOnly || fd == checkOnly, nil)
	cfg, err := n.config(fd)
	if err != nil {
		return
	}
	ready := false
	for {
		ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
		ok := check(ctx, cfg.Proxies["Owned"], resolver)
		cancel()
		if !ok {
			// A refused or unreachable node cannot read the device tunnel.
			_, _ = conn.Write([]byte{'!'})
			return
		}
		if fd == checkOnly {
			_, _ = conn.Write([]byte{'+'})
			return
		}
		if !ready {
			executor.ApplyConfig(cfg, true)
			if !listener.GetTunConf().Enable {
				return
			}
			ready = true
		}
		if _, err = conn.Write([]byte{'+'}); err != nil {
			return
		}
		waitForPrivateCheck(nudge)
	}
}

func waitForPrivateCheck(check <-chan struct{}) {
	timer := time.NewTimer(15 * time.Minute)
	defer timer.Stop()
	select {
	case <-timer.C:
	case <-check:
	}
}

func main() {
	configureRuntime()
	if len(os.Args) != 2 {
		return
	}
	log.SetLevel(log.SILENT)
	dir, err := os.Getwd()
	if err != nil {
		return
	}
	C.SetHomeDir(dir)
	conn, err := net.DialUnix("unix", nil, &net.UnixAddr{Name: "@" + os.Args[1], Net: "unix"})
	if err != nil {
		return
	}
	defer conn.Close()
	run(conn)
}
