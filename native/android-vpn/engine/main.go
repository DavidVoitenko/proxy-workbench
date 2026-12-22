// SPDX-License-Identifier: GPL-3.0-only
// This process has no listening socket. One app-owned connection supplies
// the VPN fd, the selected node and the lifetime of the parent service.
package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/binary"
	"encoding/json"
	"errors"
	"io"
	"math"
	"net"
	"net/netip"
	"net/url"
	"os"
	"slices"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/common/utils"
	"github.com/metacubex/mihomo/component/dialer"
	"github.com/metacubex/mihomo/component/resolver"
	"github.com/metacubex/mihomo/config"
	C "github.com/metacubex/mihomo/constant"
	mdns "github.com/metacubex/mihomo/dns"
	"github.com/metacubex/mihomo/hub/executor"
	"github.com/metacubex/mihomo/listener"
	"github.com/metacubex/mihomo/log"
	"github.com/metacubex/mihomo/tunnel"
	"github.com/miekg/dns"
)

type node struct {
	Server, Password, SNI, DNS string
	Port                       int
	CellularOnly               bool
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
// without the TUN, 3 and 4 do the same for the open mode.
func receive(conn *net.UnixConn) (fd int, open bool, err error) {
	var b [1]byte
	ancillary := make([]byte, syscall.CmsgSpace(4))
	n, k, flags, _, err := conn.ReadMsgUnix(b[:], ancillary)
	invalid := errors.New("invalid VPN handoff")
	if err != nil || n != 1 || b[0] < 1 || b[0] > 4 || flags&syscall.MSG_CTRUNC != 0 {
		return -1, false, invalid
	}
	open = b[0] > 2
	if b[0]%2 == 0 {
		if k != 0 {
			return -1, false, invalid
		}
		return checkOnly, open, nil
	}
	control, err := syscall.ParseSocketControlMessage(ancillary[:k])
	if err != nil || len(control) != 1 {
		return -1, false, invalid
	}
	files, err := syscall.ParseUnixRights(&control[0])
	if err != nil || len(files) != 1 || files[0] < 3 {
		return -1, false, invalid
	}
	return files[0], open, nil
}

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
		case <-time.After(5 * time.Second):
			conn.Close()
		}
		return errors.New("cellular bind unavailable")
	}
}

func watchParent(conn *net.UnixConn, bound chan<- struct{}) {
	if bound != nil {
		defer close(bound)
	}
	var b [1]byte
	for {
		if _, err := io.ReadFull(conn, b[:]); err != nil || bound == nil || b[0] != 'B' {
			return
		}
		select {
		case bound <- struct{}{}:
		default:
			return
		}
	}
}

// Close the process and every copy of the fd even if the parent is killed
// during initialization or a network operation.
func guard(conn *net.UnixConn, bind bool) {
	var bound chan struct{}
	if bind {
		bound = make(chan struct{}, 1)
		dialer.DefaultSocketHook = cellularHook(conn, bound)
	}
	go func() {
		watchParent(conn, bound)
		os.Exit(0)
	}()
}

func run(conn *net.UnixConn) {
	conn.SetDeadline(time.Now().Add(10 * time.Second))
	fd, open, err := receive(conn)
	if err != nil {
		return
	}
	if open {
		runOpen(conn, fd)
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
	guard(conn, n.CellularOnly || fd == checkOnly)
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
		time.Sleep(15 * time.Minute)
	}
}

// ---- Open mode: a list of the user's nodes, or no server at all ----

const (
	maxRequest  = 4 << 20
	maxNodes    = 512
	parallel    = 16              // simultaneous node tests
	keep        = 6               // tested nodes left in the automatic group
	nodeTimeout = 5 * time.Second // one test of one node
	grace       = 2500 * time.Millisecond

	autoGroup  = "Auto" // the url-test group over the kept nodes
	openDirect = "Open" // the direct outbound that hides or reroutes the server name

	commonFields    = "type server port udp ip-version tfo mptcp smux"
	tlsFields       = " tls sni servername alpn skip-cert-verify fingerprint client-fingerprint reality-opts ech-opts"
	transportFields = " network ws-opts grpc-opts h2-opts http-opts xhttp-opts"
)

// Accepted fields of each outbound in Mihomo's own spelling, the same table as
// proxy_workbench/unblock/model.py. Nothing outside it reaches the core.
var fields = map[string]string{
	"vless": commonFields + tlsFields + transportFields + " uuid flow packet-encoding encryption",
	"vmess": commonFields + tlsFields + transportFields +
		" uuid alterId cipher packet-encoding global-padding authenticated-length",
	"trojan": commonFields + tlsFields + transportFields + " password ss-opts",
	"ss": commonFields + " cipher password plugin plugin-opts client-fingerprint udp-over-tcp" +
		" udp-over-tcp-version",
	"hysteria2": commonFields + " password ports hop-interval up down obfs obfs-password sni skip-cert-verify" +
		" fingerprint alpn ech-opts",
	"tuic": commonFields + " uuid password token ip heartbeat-interval alpn disable-sni reduce-rtt" +
		" request-timeout udp-relay-mode congestion-controller max-udp-relay-packet-size fast-open" +
		" skip-cert-verify max-open-streams sni ech-opts",
	"wireguard": commonFields + " ip ipv6 private-key public-key pre-shared-key reserved mtu persistent-keepalive" +
		" allowed-ips remote-dns-resolve dns amnezia-wg-option",
	"anytls": commonFields + " password client-fingerprint sni alpn skip-cert-verify ech-opts" +
		" idle-session-check-interval idle-session-timeout min-idle-session",
}

var errNode = errors.New("invalid node")

// unreadable finds what the YAML reader of Mihomo refuses. One such character
// would break the profile of every node.
func unreadable(r rune) bool {
	return r < 32 && !strings.ContainsRune("\n\r\t", r) || r > 126 && r < 160 && r != 0x85 ||
		r == 0xfeff || r == 0xfffe || r == 0xffff
}

// Bounded JSON data. Mihomo reads a certificate or a key from a path as well,
// so those names are refused inside every nested block.
func plain(value any, depth int) (any, error) {
	if depth > 4 {
		return nil, errNode
	}
	switch v := value.(type) {
	case nil, bool:
		return v, nil
	case float64:
		if v != math.Trunc(v) || math.Abs(v) > 1<<53 {
			return nil, errNode
		}
		return int64(v), nil
	case string:
		if len(v) > 8192 || strings.ContainsFunc(v, unreadable) {
			return nil, errNode
		}
		return v, nil
	case []any:
		if len(v) > 64 {
			return nil, errNode
		}
		list := make([]any, len(v))
		for i, item := range v {
			var err error
			if list[i], err = plain(item, depth+1); err != nil {
				return nil, err
			}
		}
		return list, nil
	case map[string]any:
		if len(v) > 64 {
			return nil, errNode
		}
		block := make(map[string]any, len(v))
		for key, item := range v {
			if key == "certificate" || key == "private-key" || strings.ContainsFunc(key, unreadable) {
				return nil, errNode
			}
			var err error
			if block[key], err = plain(item, depth+1); err != nil {
				return nil, err
			}
		}
		return block, nil
	}
	return nil, errNode
}

func clean(raw map[string]any, name string) (map[string]any, error) {
	kind, _ := raw["type"].(string)
	allowed, known := fields[kind]
	if !known {
		return nil, errNode
	}
	// Mihomo leaves UDP off unless asked. Without it calls and games would silently fail.
	result := map[string]any{"udp": true}
	for key, value := range raw {
		if key == "name" || value == nil {
			continue
		}
		if !slices.Contains(strings.Fields(allowed), key) {
			return nil, errNode
		}
		checked, err := plain(value, 0)
		if err != nil {
			return nil, err
		}
		result[key] = checked
	}
	server, _ := result["server"].(string)
	port, _ := result["port"].(int64)
	if server == "" || len(server) > 253 || strings.ContainsAny(server, " \t\r\n/@") || port < 1 || port > 65535 {
		return nil, errNode
	}
	result["name"] = name
	return result, nil
}

type openRequest struct {
	Nodes        []map[string]any // in the order the phone displays them
	Pick         int              // the only node to use, -1 chooses the fastest
	Everything   bool             // false sends only blocked sites through the nodes
	BlockQUIC    bool
	Domains      []string // more sites for the nodes
	Resolvers    []string // DNS of the physical network, asked only when DoH is unreachable
	CellularOnly bool
}

// report holds list positions and times. Names and addresses stay in the parent.
type report struct {
	Now  int      `json:"now"`  // -1 without a node
	Rows [][2]int `json:"rows"` // position, milliseconds; 0 did not answer, -1 was refused
}

func (r report) send(conn io.Writer) error {
	body, err := json.Marshal(r)
	if err != nil || len(body) > math.MaxUint16 {
		return errors.Join(err, errNode)
	}
	frame := binary.BigEndian.AppendUint16([]byte{'S'}, uint16(len(body)))
	_, err = conn.Write(append(frame, body...))
	return err
}

// Variables only for the loopback tests.
var (
	testURL   = "https://www.gstatic.com/generate_204"
	secureDNS = []string{"https://1.1.1.1/dns-query", "https://8.8.8.8/dns-query", "https://9.9.9.9/dns-query"}
	// Rarely blocked, any answer is enough to start without a node.
	usualURLs = []string{testURL, "https://cp.cloudflare.com/generate_204", "https://www.apple.com/library/test/success.html"}
	siteURLs  = []string{"https://www.youtube.com/", "https://discord.com/", "https://www.instagram.com/"}
	// The kernel joins writes that follow each other too closely.
	segmentTime = 5 * time.Millisecond
	answerTime  = 4 * time.Second // no reply to the first flight
)

// Services that states block most often or that refuse whole countries. Other
// sites are found while browsing, so this list only removes the first delay.
const listed = `youtube.com youtu.be ytimg.com ggpht.com googlevideo.com youtube-nocookie.com
youtubei.googleapis.com youtube.googleapis.com instagram.com cdninstagram.com facebook.com facebook.net
fbcdn.net fb.com messenger.com threads.net threads.com whatsapp.com whatsapp.net x.com twitter.com t.co
twimg.com discord.com discord.gg discordapp.com discordapp.net discord.media telegram.org telegram.me t.me
telegra.ph telesco.pe signal.org whispersystems.org viber.com snapchat.com linkedin.com licdn.com
soundcloud.com sndcdn.com medium.com patreon.com quora.com roblox.com rbxcdn.com bbc.com bbc.co.uk
bbci.co.uk dw.com svoboda.org rferl.org currenttime.tv voanews.com meduza.io theins.ru novayagazeta.eu
torproject.org proton.me protonvpn.com openai.com chatgpt.com oaistatic.com oaiusercontent.com sora.com
anthropic.com claude.ai claude.com gemini.google.com aistudio.google.com notebooklm.google.com spotify.com
scdn.co notion.so notion.com canva.com grammarly.com`

// https://core.telegram.org/resources/cidr.txt
const telegram = `91.108.56.0/22 91.108.4.0/22 91.108.8.0/22 91.108.16.0/22 91.108.12.0/22 149.154.160.0/20
91.105.192.0/23 91.108.20.0/22 185.76.151.0/24 2001:b28:f23d::/48 2001:b28:f23f::/48 2001:67c:4e8::/48
2001:b28:f23c::/48 2a0a:f280::/32`

const private = `10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12 192.168.0.0/16 224.0.0.0/4
255.255.255.255/32 fc00::/7 fe80::/10 ff00::/8`

func (r openRequest) rules() (rules []string) {
	for _, prefix := range strings.Fields(private) {
		rules = append(rules, "IP-CIDR,"+prefix+",DIRECT,no-resolve")
	}
	// Only a placeholder of an earlier process keeps its address until here.
	rules = append(rules, "AND,((NETWORK,UDP),(IP-CIDR,"+placeholders.String()+",no-resolve)),REJECT")
	// A browser that cannot use QUIC repeats the request over TCP, where the
	// server name can be hidden and a blocked connection can be noticed.
	if r.BlockQUIC {
		rules = append(rules, "AND,((NETWORK,UDP),(DST-PORT,443)),REJECT")
	}
	if len(r.Nodes) > 0 && r.Everything {
		// The last line stops UDP that a TCP-only node cannot carry. Mihomo would send it directly.
		return append(rules, "MATCH,"+autoGroup, "MATCH,REJECT")
	}
	if len(r.Nodes) > 0 {
		for _, domain := range append(strings.Fields(listed), r.Domains...) {
			rules = append(rules, "DOMAIN-SUFFIX,"+domain+","+autoGroup, "DOMAIN-SUFFIX,"+domain+",REJECT")
		}
		for _, prefix := range strings.Fields(telegram) {
			rules = append(rules, "IP-CIDR,"+prefix+","+autoGroup+",no-resolve", "IP-CIDR,"+prefix+",REJECT,no-resolve")
		}
	}
	return append(rules, "MATCH,"+openDirect)
}

// Names of the home network. Only its own resolver knows them.
var homeZones = []string{"+.lan", "+.local", "+.home.arpa"}

func atHome(host string) bool {
	host = "." + strings.ToLower(strings.TrimSuffix(host, "."))
	return slices.ContainsFunc(homeZones, func(zone string) bool { return strings.HasSuffix(host, zone[1:]) })
}

func (r openRequest) local() (servers []string) {
	for _, text := range r.Resolvers {
		if ip, err := netip.ParseAddr(text); err == nil && ip.Zone() == "" && !ip.IsUnspecified() && len(servers) < 4 {
			servers = append(servers, net.JoinHostPort(ip.String(), "53"))
		}
	}
	return
}

func position(name string) int {
	number, err := strconv.Atoi(strings.TrimPrefix(name, "n"))
	if err != nil {
		return -1
	}
	return number
}

// config builds the whole profile. The nodes are already cleaned and tested.
func (r openRequest) config(fd int, nodes []map[string]any) (*config.Config, error) {
	if fd != checkOnly && fd < 3 {
		return nil, errors.New("invalid descriptor")
	}
	proxies := []any{map[string]any{"name": openDirect, "type": "direct"}}
	groups := []any{}
	names := []string{}
	through := ""
	for _, item := range nodes {
		proxies = append(proxies, item)
		names = append(names, item["name"].(string))
	}
	if len(nodes) > 0 {
		groups = append(groups, map[string]any{"name": autoGroup, "type": "url-test", "proxies": names, "url": testURL,
			"interval": 300, "tolerance": 80, "lazy": true, "timeout": int(nodeTimeout / time.Millisecond),
			"max-failed-times": 2})
		if r.Everything {
			through = "#" + autoGroup
		}
	}
	policy := map[string]any{}
	if local := r.local(); len(local) > 0 {
		for _, zone := range homeZones {
			policy[zone] = local
		}
	}
	nameservers := make([]string, len(secureDNS))
	for i, server := range secureDNS {
		nameservers[i] = server + through
	}
	profile := map[string]any{
		"mode": "rule", "log-level": "silent", "ipv6": true, "find-process-mode": "off",
		"profile": map[string]any{"store-selected": false, "store-fake-ip": false},
		// Names resolve to placeholders, so a domain never leaves the phone in the clear
		// and a node receives the name instead of an address chosen by the local network.
		"dns": map[string]any{"enable": true, "ipv6": true, "use-hosts": false, "use-system-hosts": false,
			"enhanced-mode": "fake-ip", "fake-ip-range": placeholderBlock(time.Now()),
			"fake-ip-filter": homeZones, "nameserver-policy": policy,
			"default-nameserver": secureDNS, "nameserver": nameservers,
			"proxy-server-nameserver": secureDNS, "direct-nameserver": secureDNS},
		// An app with its own DNS, or one that cached a placeholder before a restart.
		"sniffer": map[string]any{"enable": true, "parse-pure-ip": true, "override-destination": false,
			"sniff": map[string]any{"TLS": map[string]any{"ports": []string{"443", "8443"}},
				"HTTP": map[string]any{"ports": []string{"80", "8080"}}}},
		"proxies": proxies, "proxy-groups": groups, "rules": r.rules(),
	}
	if fd != checkOnly {
		profile["tun"] = map[string]any{"enable": true, "file-descriptor": fd, "mtu": 1280,
			"stack": "gvisor", "auto-route": false, "auto-detect-interface": false,
			"dns-hijack": []string{"any:53"}, "dns-mode": "disabled", "disable-icmp-forwarding": true}
	}
	encoded, err := json.Marshal(profile)
	if err != nil {
		return nil, err
	}
	cfg, err := executor.ParseWithBytes(encoded)
	if err != nil {
		return nil, err
	}
	direct := &open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: serverless}
	if group := cfg.Proxies[autoGroup]; group != nil {
		via := relay{group.Adapter()}
		cfg.Proxies[autoGroup] = adapter.NewProxy(via)
		direct.node, direct.steps = via, detect
	}
	cfg.Proxies[openDirect] = adapter.NewProxy(direct)
	return cfg, nil
}

var placeholders = netip.MustParsePrefix("198.18.0.0/15")

// placeholderBlock gives consecutive processes different addresses. Browsers keep
// an address for a minute, and after a change of the network the same one would
// belong to another site. All 32 blocks take 64 seconds to repeat.
func placeholderBlock(now time.Time) string {
	number := byte(now.Unix() / 2 % 32)
	return netip.PrefixFrom(netip.AddrFrom4([4]byte{198, 18 + number/16, number % 16 * 16, 1}), 20).String()
}

// named restores the site of a connection to a placeholder that this process
// never issued. Without a name in the first bytes there is no destination.
func named(m *C.Metadata) (*C.Metadata, error) {
	if m.Host != "" || !placeholders.Contains(m.DstIP.Unmap()) {
		return m, nil
	}
	if m.SniffHost == "" {
		return nil, resolver.ErrIPNotFound
	}
	fixed := *m
	fixed.Host, fixed.DstIP = m.SniffHost, netip.Addr{}
	return &fixed, nil
}

// relay is the automatic group.
type relay struct{ C.ProxyAdapter }

func (r relay) DialContext(ctx context.Context, m *C.Metadata) (C.Conn, error) {
	target, err := named(m)
	if err != nil {
		return nil, err
	}
	return r.ProxyAdapter.DialContext(ctx, target)
}

func (r relay) current() int {
	if group, ok := r.ProxyAdapter.(interface{ Now() string }); ok {
		return position(group.Now())
	}
	return -1
}

// step is one way to send the first bytes of a connection.
type step struct {
	relay bool                  // through a node instead of directly
	cut   func([]byte) [][]byte // nil sends the bytes unchanged
	lose  bool                  // the first piece expires on the way and arrives after the rest
}

var (
	// Without a server. Some old servers refuse a divided record, so the plain form is tried last.
	serverless = []step{{cut: cutRecords}, {cut: cutSegments}, {cut: cutRecords, lose: true}, {}}
	// With nodes. A site that answers directly stays direct.
	detect = []step{{}, {relay: true}}
)

// open is the direct outbound. It repeats a refused first flight in the next
// form and remembers what worked, so the app sees one ordinary connection.
type open struct {
	*outbound.Direct
	node  C.ProxyAdapter
	steps []step
	mu    sync.Mutex
	known map[string]lesson
}

type lesson struct {
	at    int
	until time.Time
}

const (
	lessonTime = time.Hour
	maxLessons = 512
	dialTime   = 2500 * time.Millisecond // a direct attempt while a node is available
	maxFlight  = 32 << 10
	maxRecord  = 1 << 14 // TLS limits the content of one record
)

// site joins the many host names of one service. "co.uk" and similar keep three labels.
func site(host string) string {
	labels := strings.Split(strings.ToLower(strings.TrimSuffix(host, ".")), ".")
	if _, err := netip.ParseAddr(host); err == nil || len(labels) < 3 {
		return host
	}
	count := 2
	if len(labels[len(labels)-2]) <= 3 {
		count = 3
	}
	return strings.Join(labels[len(labels)-count:], ".")
}

func (o *open) recall(key string) int {
	o.mu.Lock()
	defer o.mu.Unlock()
	if l, ok := o.known[key]; ok && time.Now().Before(l.until) {
		return l.at
	}
	return 0
}

func (o *open) learn(key string, at int) {
	o.mu.Lock()
	defer o.mu.Unlock()
	if at == 0 {
		delete(o.known, key)
		return
	}
	if o.known == nil || len(o.known) >= maxLessons {
		o.known = map[string]lesson{}
	}
	o.known[key] = lesson{at, time.Now().Add(lessonTime)}
}

func (o *open) DialContext(ctx context.Context, m *C.Metadata) (C.Conn, error) {
	known, err := named(m)
	if err != nil {
		return nil, err
	}
	target := *known
	key := site(target.RuleHost())
	if key == "" {
		key = target.DstIP.String()
	}
	dial := func(ctx context.Context, at int) (net.Conn, int, error) {
		var failed error
		for ; at < len(o.steps); at++ {
			if o.steps[at].relay {
				copied := target
				conn, err := o.node.DialContext(ctx, &copied)
				return conn, at, err
			}
			if failed != nil {
				continue // the form of the first bytes cannot help an unreachable address
			}
			attempt, cancel := ctx, context.CancelFunc(func() {})
			if o.node != nil {
				attempt, cancel = context.WithTimeout(ctx, dialTime)
			}
			conn, err := dialer.DialContext(attempt, "tcp", target.RemoteAddress(),
				dialer.WithResolver(resolver.DirectHostResolver))
			cancel()
			if err == nil {
				return conn, at, nil
			}
			failed = err
		}
		return nil, at, failed
	}
	conn, at, err := dial(ctx, o.recall(key))
	if err != nil {
		o.learn(key, 0)
		return nil, err
	}
	f := &flow{conn: conn, at: at, steps: o.steps, dial: dial, learn: func(at int) { o.learn(key, at) }}
	f.ctx, f.cancel = context.WithCancel(context.Background())
	return outbound.NewConn(f, o), nil
}

// flow holds the first flight until it can be sent in the form of the current
// step. Until the first reply it may replace the connection below the app.
type flow struct {
	ctx    context.Context
	cancel context.CancelFunc
	dial   func(ctx context.Context, at int) (net.Conn, int, error)
	learn  func(at int)
	steps  []step

	mu     sync.Mutex // serializes the first flight and its repeats
	at     int
	state  int
	flight []byte
	repeat bool
	timer  *time.Timer

	hold     sync.Mutex // guards the two fields below, never held during I/O
	conn     net.Conn
	deadline time.Time // set by the relay, not by a waiting step
}

const (
	collecting = iota // nothing sent yet
	waiting           // the first flight is out, no reply yet
	relaying
)

func (f *flow) current() net.Conn {
	f.hold.Lock()
	defer f.hold.Unlock()
	return f.conn
}

func (f *flow) Write(b []byte) (int, error) {
	f.mu.Lock()
	switch f.state {
	case collecting:
		defer f.mu.Unlock()
		f.flight = append(f.flight, b...)
		if inspect(f.flight) == partial && len(f.flight) < maxFlight {
			if f.timer == nil {
				// Never keep a protocol that only resembles TLS.
				f.timer = time.AfterFunc(300*time.Millisecond, func() {
					f.mu.Lock()
					defer f.mu.Unlock()
					if f.state == collecting {
						f.send()
					}
				})
			}
			return len(b), nil
		}
		return len(b), f.send()
	case waiting:
		if f.repeat && len(f.flight)+len(b) <= maxFlight {
			defer f.mu.Unlock()
			f.flight = append(f.flight, b...)
			if _, err := f.current().Write(b); err != nil && f.at+1 >= len(f.steps) {
				return 0, err
			}
			return len(b), nil // the reader notices a failure and repeats the flight
		}
		f.repeat = false
	}
	f.mu.Unlock()
	return f.current().Write(b)
}

// send writes the flight in the current form. Call with mu held.
func (f *flow) send() error {
	if f.timer != nil {
		f.timer.Stop()
	}
	conn, now := f.current(), f.steps[f.at]
	kind := inspect(f.flight)
	f.state = waiting
	f.repeat = (kind == hello || kind == reading) && len(f.flight) <= maxFlight
	pieces := [][]byte{f.flight}
	if now.cut != nil && kind != other && kind != partial {
		pieces = now.cut(f.flight)
	}
	for i, piece := range pieces {
		restore := func() {}
		if i > 0 {
			time.Sleep(segmentTime)
		} else if now.lose && len(pieces) > 1 {
			restore = expire(conn)
		}
		_, err := conn.Write(piece)
		restore()
		if err != nil {
			if f.repeat && f.at+1 < len(f.steps) {
				return nil
			}
			return err
		}
	}
	f.limit()
	return nil
}

// limit applies the relay's deadline, or the shorter wait of a step that has a successor.
func (f *flow) limit() {
	f.hold.Lock()
	defer f.hold.Unlock()
	until := f.deadline
	if f.state == waiting && f.repeat && f.at+1 < len(f.steps) {
		if answer := time.Now().Add(answerTime); until.IsZero() || answer.Before(until) {
			until = answer
		}
	}
	f.conn.SetReadDeadline(until)
}

func (f *flow) Read(b []byte) (int, error) {
	for {
		conn := f.current()
		n, err := conn.Read(b)
		f.mu.Lock()
		if f.state == relaying {
			f.mu.Unlock()
			return n, err
		}
		if n > 0 && !(b[0] == 0x15 && f.steps[f.at].cut != nil && f.again(conn)) {
			if f.state == collecting && len(f.flight) > 0 {
				f.send() // the server spoke first, the held bytes are not a hello
			}
			f.learn(f.at)
			f.state, f.flight = relaying, nil
			f.limit()
			f.mu.Unlock()
			return n, err
		}
		if n > 0 || err == nil || f.again(conn) {
			f.mu.Unlock()
			continue
		}
		if f.ctx.Err() == nil {
			f.learn(0) // an app that gave up continues with this form next time
		}
		f.mu.Unlock()
		return 0, err
	}
}

// again opens the next connection and repeats the flight there. Call with mu held.
func (f *flow) again(failed net.Conn) bool {
	f.hold.Lock()
	late := !f.deadline.IsZero() && !time.Now().Before(f.deadline)
	f.hold.Unlock()
	if late || f.state != waiting || !f.repeat || f.at+1 >= len(f.steps) || f.ctx.Err() != nil {
		return false
	}
	failed.Close()
	ctx, cancel := context.WithTimeout(f.ctx, 2*nodeTimeout)
	defer cancel()
	next, at, err := f.dial(ctx, f.at+1)
	if err != nil {
		return false
	}
	f.hold.Lock()
	f.conn, f.at = next, at
	f.hold.Unlock()
	f.learn(at) // other connections to this site do not wait for the refused form as well
	if f.ctx.Err() != nil {
		next.Close()
		return false
	}
	return f.send() == nil
}

func (f *flow) Close() error {
	f.cancel()
	return f.current().Close()
}

// CloseWrite keeps a half-closed request alive when the connection below allows it.
func (f *flow) CloseWrite() error {
	f.mu.Lock()
	if f.state == collecting && len(f.flight) > 0 {
		f.send()
	}
	f.repeat = false
	f.mu.Unlock()
	for below := any(f.current()); below != nil; {
		if half, ok := below.(interface{ CloseWrite() error }); ok {
			return half.CloseWrite()
		}
		wrapped, ok := below.(interface{ Upstream() any })
		if !ok {
			break
		}
		below = wrapped.Upstream()
	}
	return f.Close()
}

func (f *flow) LocalAddr() net.Addr                { return f.current().LocalAddr() }
func (f *flow) RemoteAddr() net.Addr               { return f.current().RemoteAddr() }
func (f *flow) SetWriteDeadline(t time.Time) error { return f.current().SetWriteDeadline(t) }

func (f *flow) SetReadDeadline(t time.Time) error {
	f.hold.Lock()
	defer f.hold.Unlock()
	f.deadline = t
	return f.conn.SetReadDeadline(t)
}

func (f *flow) SetDeadline(t time.Time) error {
	return errors.Join(f.SetReadDeadline(t), f.SetWriteDeadline(t))
}

// expire sends the following write with a lifetime of one hop. The kernel
// repeats the lost piece with the ordinary value after the rest has arrived.
func expire(conn net.Conn) (restore func()) {
	tcp, ok := conn.(*net.TCPConn)
	if !ok {
		return func() {}
	}
	raw, err := tcp.SyscallConn()
	if err != nil {
		return func() {}
	}
	level, option := syscall.IPPROTO_IP, syscall.IP_TTL
	if remote, ok := tcp.RemoteAddr().(*net.TCPAddr); ok && remote.IP.To4() == nil {
		level, option = syscall.IPPROTO_IPV6, syscall.IPV6_UNICAST_HOPS
	}
	usual := 0
	raw.Control(func(fd uintptr) {
		if usual, err = syscall.GetsockoptInt(int(fd), level, option); err == nil {
			err = syscall.SetsockoptInt(int(fd), level, option, 1)
		}
	})
	if err != nil {
		return func() {}
	}
	return func() {
		raw.Control(func(fd uintptr) { syscall.SetsockoptInt(int(fd), level, option, usual) })
	}
}

// Kinds of a first flight.
const (
	other   = iota
	partial // the beginning of a ClientHello
	hello   // a complete ClientHello, safe to repeat
	reading // an HTTP request without side effects
	sending // any other HTTP request, never repeated
)

func inspect(b []byte) int {
	if len(b) == 0 {
		return partial
	}
	if b[0] == 0x16 {
		if len(b) < 3 {
			return partial
		}
		if b[1] != 3 {
			return other
		}
		message, _, more := handshake(b)
		switch {
		case message == nil:
			return other
		case more:
			return partial
		}
		return hello
	}
	for _, method := range []string{"GET ", "HEAD "} {
		if bytes.HasPrefix(b, []byte(method)) {
			return reading
		}
	}
	for _, method := range []string{"POST ", "PUT ", "DELETE ", "PATCH ", "OPTIONS "} {
		if bytes.HasPrefix(b, []byte(method)) {
			return sending
		}
	}
	return other
}

// handshake joins the ClientHello from its records, which end at the returned
// place. Early data may follow them. more reports an unfinished message, and a
// nil message means other content.
func handshake(b []byte) (message []byte, end int, more bool) {
	message = []byte{}
	for {
		rest := b[end:]
		if len(rest) > 0 && rest[0] != 0x16 {
			return nil, 0, false
		}
		if len(rest) < 5 {
			return message, end, true
		}
		size := int(rest[3])<<8 | int(rest[4])
		if size == 0 || size > maxRecord {
			return nil, 0, false
		}
		whole := len(rest) >= 5+size
		message = append(message, rest[5:min(len(rest), 5+size)]...)
		if len(message) > 0 && message[0] != 1 || len(message) > 1 && message[1] != 0 {
			return nil, 0, false
		}
		if !whole {
			return message, end, true
		}
		end += 5 + size
		if len(message) >= 4 {
			switch want := 4 + (int(message[2])<<8 | int(message[3])); {
			case len(message) > want:
				return nil, 0, false
			case len(message) == want:
				return message, end, false
			}
		}
	}
}

// serverName returns the place of the name inside the joined ClientHello.
func serverName(message []byte) (start, size int) {
	skip := func(at, width int) int {
		if at < 0 || at+width > len(message) {
			return -1
		}
		length := 0
		for _, b := range message[at : at+width] {
			length = length<<8 | int(b)
		}
		if at+width+length > len(message) {
			return -1
		}
		return at + width + length
	}
	at := skip(skip(skip(4+2+32, 1), 2), 1) // session, ciphers, compression
	if at < 0 || at+2 > len(message) {
		return 0, 0
	}
	for at += 2; at+4 <= len(message); {
		kind, end := int(message[at])<<8|int(message[at+1]), skip(at+2, 2)
		if end < 0 {
			return 0, 0
		}
		if kind == 0 && end-at > 9 && message[at+6] == 0 {
			if size = int(message[at+7])<<8 | int(message[at+8]); at+9+size <= end {
				return at + 9, size
			}
		}
		at = end
	}
	return 0, 0
}

// middle is a place inside the registered part of a name, "you" of "www.youtube.com".
func middle(name string) int {
	short := site(name)
	dot := strings.IndexByte(short, '.')
	if dot < 0 {
		dot = len(short)
	}
	return len(name) - len(short) + max(1, dot/2)
}

// cutRecords divides the hello into two TLS records and sends each in its own segment.
func cutRecords(b []byte) [][]byte {
	message, end, more := handshake(b)
	if message == nil || more {
		return cutSegments(b)
	}
	at := len(message) / 2
	if start, size := serverName(message); size > 0 {
		at = start + middle(string(message[start:start+size]))
	}
	var pieces [][]byte
	for _, part := range [][]byte{message[:at], message[at:]} {
		for len(part) > 0 {
			size := min(len(part), maxRecord)
			head := []byte{b[0], b[1], b[2], byte(size >> 8), byte(size)}
			pieces = append(pieces, append(head, part[:size]...))
			part = part[size:]
		}
	}
	last := len(pieces) - 1
	pieces[last] = append(pieces[last], b[end:]...)
	return pieces
}

// cutSegments leaves the bytes unchanged and divides only the TCP segments:
// after the first byte and inside the name of the site.
func cutSegments(b []byte) [][]byte {
	at := len(b) / 2
	if message, _, more := handshake(b); message != nil && !more {
		if start, size := serverName(message); size > 0 {
			name := message[start : start+size]
			if place := bytes.Index(b, name); place > 0 {
				at = place + middle(string(name))
			}
		}
	} else if place := bytes.Index(bytes.ToLower(b), []byte("\r\nhost:")); place >= 0 {
		name := b[place+7:]
		if end := bytes.IndexByte(name, '\r'); end >= 0 {
			name = name[:end]
		}
		blank := len(name) - len(bytes.TrimLeft(name, " "))
		at = place + 7 + blank + middle(string(name[blank:]))
	}
	pieces := [][]byte{}
	for _, piece := range [][]byte{b[:min(1, len(b))], b[min(1, len(b)):max(at, 1)], b[max(at, 1):]} {
		if len(piece) > 0 {
			pieces = append(pieces, piece)
		}
	}
	return pieces
}

// gate remembers that the encrypted servers do not answer. All resolvers of a session share it.
type gate struct {
	down  atomic.Bool
	again atomic.Int64 // the next look at them
}

const (
	secureTime = 3 * time.Second
	secureRest = time.Minute
)

// ordered asks the second resolver only after the encrypted servers failed to
// answer. An empty encrypted answer is final.
type ordered struct {
	resolver.Resolver
	second resolver.Resolver
	home   resolver.Resolver // the only one that knows the devices of the home network
	*gate
}

type question = func(context.Context, resolver.Resolver) ([]netip.Addr, error)

func answered(err error) bool {
	return err == nil || errors.Is(err, resolver.ErrIPNotFound) || errors.Is(err, resolver.ErrIPVersion)
}

func (o *ordered) lookup(ctx context.Context, host string, ask question) ([]netip.Addr, error) {
	if o.home != nil && atHome(host) {
		return ask(ctx, o.home)
	}
	if o.second == nil {
		return ask(ctx, o.Resolver)
	}
	if !o.down.Load() {
		// A silent network must leave time for the second resolver and the connection.
		wait := secureTime
		if end, ok := ctx.Deadline(); ok {
			wait = min(wait, time.Until(end)/2)
		}
		attempt, cancel := context.WithTimeout(ctx, wait)
		ips, err := ask(attempt, o.Resolver)
		cancel()
		if answered(err) || ctx.Err() != nil {
			return ips, err
		}
		o.again.Store(time.Now().Add(secureRest).UnixNano())
		o.down.Store(true)
	} else if now, next := time.Now(), o.again.Load(); now.UnixNano() > next && o.again.CompareAndSwap(next, now.Add(secureRest).UnixNano()) {
		go func() { // nobody waits for this look
			attempt, cancel := context.WithTimeout(context.Background(), secureTime)
			defer cancel()
			if _, err := ask(attempt, o.Resolver); answered(err) {
				o.down.Store(false)
			}
		}()
	}
	return ask(ctx, o.second)
}

func (o *ordered) LookupIPv4(ctx context.Context, host string) ([]netip.Addr, error) {
	return o.lookup(ctx, host, func(ctx context.Context, r resolver.Resolver) ([]netip.Addr, error) { return r.LookupIPv4(ctx, host) })
}

func (o *ordered) LookupIPv6(ctx context.Context, host string) ([]netip.Addr, error) {
	return o.lookup(ctx, host, func(ctx context.Context, r resolver.Resolver) ([]netip.Addr, error) { return r.LookupIPv6(ctx, host) })
}

// Mihomo's own combined lookup reports every failure as a missing name.
func (o *ordered) LookupIP(ctx context.Context, host string) ([]netip.Addr, error) {
	other := make(chan []netip.Addr, 1)
	go func() {
		ips, _ := o.LookupIPv6(ctx, host)
		other <- ips
	}()
	ips, err := o.LookupIPv4(ctx, host)
	wait := 100 * time.Millisecond
	if err != nil {
		wait = 3 * time.Second
	}
	select {
	case more := <-other:
		ips = append(ips, more...)
	case <-time.After(wait):
	}
	if len(ips) > 0 {
		return ips, nil
	}
	return nil, err
}

// resolvers differ in the fallback. The servers of the nodes can use only the
// network's own DNS. Sites use the same encrypted servers through a node.
func (r openRequest) resolvers() (names, sites *ordered) {
	client := func(list []string, kind, through string) resolver.Resolver {
		servers := make([]mdns.NameServer, len(list))
		for i, address := range list {
			servers[i] = mdns.NameServer{Net: kind, Addr: address, ProxyName: through}
		}
		return mdns.NewResolver(mdns.Config{Main: servers, IPv6: true}).Resolver
	}
	names = &ordered{Resolver: client(secureDNS, "https", ""), gate: new(gate)}
	if local := r.local(); len(local) > 0 {
		names.home = client(local, "", "")
		names.second = names.home
	}
	if len(r.Nodes) == 0 {
		return names, names
	}
	sites = &ordered{Resolver: names.Resolver, home: names.home, second: client(secureDNS, "https", autoGroup), gate: names.gate}
	return
}

type tested struct {
	at    int
	delay int
}

// survey measures the outbounds in parallel. It stops after the wanted number of
// answers or shortly after the first one, so a long list does not delay a
// connection. Zero waits for every result.
func survey(ctx context.Context, limit time.Duration, proxies map[int]C.Proxy, urls func(int) string, want int, progress func([]tested)) []tested {
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	queue := make([]int, 0, len(proxies))
	for at := range proxies {
		queue = append(queue, at)
	}
	sort.Ints(queue)
	jobs, results := make(chan int), make(chan tested, len(queue))
	for range min(parallel, len(queue)) {
		go func() {
			for at := range jobs {
				attempt, stop := context.WithTimeout(ctx, limit)
				delay, err := proxies[at].URLTest(attempt, urls(at), nil)
				stop()
				if err != nil {
					delay = 0
				}
				results <- tested{at, int(delay)}
			}
		}()
	}
	go func() {
		defer close(jobs)
		for _, at := range queue {
			select {
			case jobs <- at:
			case <-ctx.Done():
				return
			}
		}
	}()
	var rows []tested
	var enough <-chan time.Time
	tick := time.NewTicker(500 * time.Millisecond)
	defer tick.Stop()
	alive, shown := 0, 0
	for len(rows) < len(queue) {
		select {
		case row := <-results:
			rows = append(rows, row)
			if row.delay > 0 {
				if alive++; alive == want {
					return rows
				}
				if alive == 1 && want > 0 {
					enough = time.After(grace)
				}
			}
		case <-enough:
			return rows
		case <-tick.C:
			if len(rows) > shown {
				shown = len(rows)
				progress(rows)
			}
		case <-ctx.Done():
			return rows
		}
	}
	return rows
}

// patient lets every form of the first bytes have its turn. One test of Mihomo
// ends with its own handshake limit, the next one continues with the form that is due.
type patient struct{ C.Proxy }

func (p patient) URLTest(ctx context.Context, address string, expected utils.IntRanges[uint16]) (delay uint16, err error) {
	for range 2 {
		if delay, err = p.Proxy.URLTest(ctx, address, expected); err == nil {
			return
		}
	}
	return
}

// woken starts a WireGuard node before its test. The device drops every packet until it
// runs. A TCP packet is repeated, a DNS question inside the tunnel is not.
type woken struct{ C.Proxy }

func (w woken) URLTest(ctx context.Context, address string, expected utils.IntRanges[uint16]) (uint16, error) {
	wake(ctx, w.Proxy)
	return w.Proxy.URLTest(ctx, address, expected)
}

func wake(ctx context.Context, node C.Proxy) {
	ctx, cancel := context.WithTimeout(ctx, 300*time.Millisecond)
	defer cancel()
	conn, err := node.DialContext(ctx, &C.Metadata{NetWork: C.TCP, DstIP: netip.AddrFrom4([4]byte{1, 1, 1, 1}), DstPort: 443})
	if err == nil {
		conn.Close()
	}
}

func runOpen(conn *net.UnixConn, fd int) {
	var size [4]byte
	if _, err := io.ReadFull(conn, size[:]); err != nil || binary.BigEndian.Uint32(size[:]) > maxRequest {
		return
	}
	body := make([]byte, binary.BigEndian.Uint32(size[:]))
	if _, err := io.ReadFull(conn, body); err != nil {
		return
	}
	var r openRequest
	if json.Unmarshal(body, &r) != nil || len(r.Nodes) > maxNodes || len(r.Domains) > 256 ||
		r.Pick >= len(r.Nodes) || !validDomains(r.Domains) {
		return
	}
	conn.SetDeadline(time.Time{})
	guard(conn, r.CellularOnly || fd == checkOnly)
	r.serve(conn, fd)
}

func validDomains(domains []string) bool {
	return !slices.ContainsFunc(domains, func(name string) bool {
		return name == "" || len(name) > 253 || strings.Trim(name, "abcdefghijklmnopqrstuvwxyz0123456789-.") != "" ||
			strings.HasPrefix(name, ".")
	})
}

// serve answers a check with a report and one result. A session continues
// until no kept node answers, then the parent starts a new selection.
func (r openRequest) serve(conn io.Writer, fd int) {
	names, sites := r.resolvers()
	resolver.DisableIPv6 = false
	resolver.DefaultResolver, resolver.ProxyServerHostResolver, resolver.DirectHostResolver = names, names, names

	nodes := map[int]map[string]any{}
	proxies := map[int]C.Proxy{}
	refused := [][2]int{}
	for at, raw := range r.Nodes {
		if r.Pick >= 0 && fd != checkOnly && at != r.Pick {
			continue
		}
		item, err := clean(raw, "n"+strconv.Itoa(at))
		if err == nil {
			proxies[at], err = adapter.ParseProxy(item)
		}
		if err == nil && proxies[at].Type() == C.WireGuard {
			proxies[at] = woken{proxies[at]}
		}
		if err != nil {
			delete(proxies, at)
			refused = append(refused, [2]int{at, -1})
			continue
		}
		nodes[at] = item
	}
	view := func(now int, rows []tested) report {
		view := report{Now: now, Rows: slices.Clone(refused)}
		for _, row := range rows {
			view.Rows = append(view.Rows, [2]int{row.at, row.delay})
		}
		return view
	}
	if len(r.Nodes) > 0 && fd != checkOnly {
		// Learn about the encrypted servers now, or the first site would wait for them.
		go func() {
			ctx, cancel := context.WithTimeout(context.Background(), 2*secureTime)
			defer cancel()
			if address, err := url.Parse(testURL); err == nil {
				_, _ = names.LookupIPv4(ctx, address.Hostname())
			}
		}()
	}
	urls := func(int) string { return testURL }
	want, limit := keep, nodeTimeout
	if len(r.Nodes) == 0 {
		cfg, err := r.config(checkOnly, nil)
		if err != nil {
			return
		}
		// One answer proves that names resolve and connections work. A check looks at blocked sites.
		want = 1
		addresses, direct := usualURLs, cfg.Proxies[openDirect]
		if fd == checkOnly {
			addresses, direct = siteURLs, patient{direct}
			limit = time.Duration(len(serverless)+1) * answerTime
		}
		urls = func(at int) string { return addresses[at] }
		for at := range addresses {
			proxies[at] = direct
		}
	}
	if fd == checkOnly {
		want = 0
	}
	rows := survey(context.Background(), limit, proxies, urls, want, func(rows []tested) { view(-1, rows).send(conn) })
	if len(r.Nodes) > 0 {
		for _, proxy := range proxies {
			proxy.Close()
		}
	}
	best := slices.DeleteFunc(slices.Clone(rows), func(row tested) bool { return row.delay == 0 })
	slices.SortStableFunc(best, func(a, b tested) int { return a.delay - b.delay })
	first := -1
	if len(best) > 0 && len(r.Nodes) > 0 {
		first = best[0].at
	}
	if view(first, rows).send(conn) != nil {
		return
	}
	// Without a server nothing leaves in another way than before, so a network that
	// opens only listed sites keeps those sites.
	if len(best) == 0 && (len(r.Nodes) > 0 || fd == checkOnly) {
		_, _ = conn.Write([]byte{'!'})
		return
	}
	if fd == checkOnly {
		_, _ = conn.Write([]byte{'+'})
		return
	}
	var members []map[string]any
	if len(r.Nodes) > 0 {
		for _, row := range best[:min(keep, len(best))] {
			members = append(members, nodes[row.at])
		}
	}
	cfg, err := r.config(fd, members)
	if err != nil {
		return
	}
	if !r.begin(cfg, names, sites) {
		return
	}
	r.watch(conn, cfg, rows, view)
}

// begin replaces the core's resolvers before the first test or packet can use them.
func (r openRequest) begin(cfg *config.Config, names, sites resolver.Resolver) bool {
	tun, providers := cfg.General.Tun, cfg.Providers
	cfg.General.Tun.Enable, cfg.Providers = false, nil
	executor.ApplyConfig(cfg, true)
	resolver.ProxyServerHostResolver, resolver.DirectHostResolver = names, sites
	if !r.Everything {
		// WireGuard resolves the names of sites itself and has no other way when the encrypted
		// servers are blocked. In the full mode the profile already asks them through the node.
		resolver.DefaultResolver = sites
	}
	var starting sync.WaitGroup
	for _, node := range cfg.Proxies {
		if node.Type() == C.WireGuard {
			starting.Go(func() { wake(context.Background(), node) })
		}
	}
	starting.Wait()
	for _, provider := range providers {
		_ = provider.Initial()
	}
	if tun.Enable {
		listener.ReCreateTun(tun, tunnel.Tunnel)
	}
	return listener.GetTunConf().Enable
}

func (r openRequest) watch(conn io.Writer, cfg *config.Config, rows []tested, view func(int, []tested) report) {
	group, _ := cfg.Proxies[autoGroup].(*adapter.Proxy)
	members := map[int]C.Proxy{}
	for name, proxy := range cfg.Proxies {
		if at := position(name); at >= 0 {
			members[at] = proxy
		}
	}
	shown, sent := -1, time.Time{}
	for {
		if group != nil {
			now := group.ProxyAdapter.(relay).current()
			if !slices.ContainsFunc(maps(members), func(p C.Proxy) bool { return p.AliveForTestUrl(testURL) }) {
				fresh := survey(context.Background(), nodeTimeout, members, func(int) string { return testURL }, 0, func([]tested) {})
				if !slices.ContainsFunc(fresh, func(row tested) bool { return row.delay > 0 }) {
					_, _ = conn.Write([]byte{'!'})
					return
				}
				rows = fresh
			}
			if now != shown {
				if view(now, rows).send(conn) != nil {
					return
				}
				shown = now
			}
		}
		if time.Since(sent) > 10*time.Minute {
			if _, err := conn.Write([]byte{'+'}); err != nil {
				return
			}
			sent = time.Now()
		}
		time.Sleep(20 * time.Second)
	}
}

func maps(m map[int]C.Proxy) (values []C.Proxy) {
	for _, value := range m {
		values = append(values, value)
	}
	return
}

func main() {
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
