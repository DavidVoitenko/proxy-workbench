// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bytes"
	"context"
	"encoding/binary"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"math"
	"net"
	"net/netip"
	"slices"
	"strconv"
	"strings"
	"sync/atomic"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/component/resolver"
	"github.com/metacubex/mihomo/config"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/hub/executor"
)

// ---- Open mode: a list of the user's nodes, or no server at all ----

const (
	maxRequest = 4 << 20
	maxNodes   = 512
	parallel   = 16                      // node tests that start together
	keep       = 6                       // nodes left in the automatic group
	grace      = 2500 * time.Millisecond // for other nodes after the first answer, at most
	patience   = 1500 * time.Millisecond // a test silent for so long no longer holds up the next one

	autoGroup  = "Auto" // the url-test group over the kept nodes
	openDirect = "Open" // the direct outbound that hides or reroutes the server name

	dialedFields    = "type server port udp ip-version tfo mptcp"
	commonFields    = dialedFields + " smux"
	tlsFields       = " tls sni servername alpn skip-cert-verify fingerprint name-cert-verify client-fingerprint reality-opts ech-opts shadow-tls-opts"
	transportFields = " network ws-opts grpc-opts h2-opts http-opts xhttp-opts"
)

// Accepted fields of each outbound in Mihomo's own spelling, the same table as
// proxy_workbench/unblock/nodes/model.py. Nothing outside it reaches the core.
var fields = map[string]string{
	"vless": commonFields + tlsFields + transportFields + " uuid flow packet-encoding encryption",
	"vmess": commonFields + tlsFields + transportFields +
		" uuid alterId cipher packet-encoding mkcp-opts global-padding authenticated-length",
	"trojan": commonFields + tlsFields + transportFields + " password ss-opts",
	"ss": commonFields + " cipher password plugin plugin-opts client-fingerprint udp-over-tcp" +
		" udp-over-tcp-version",
	"hysteria2": commonFields + " password ports hop-interval up down obfs obfs-password obfs-min-packet-size" +
		" obfs-max-packet-size realm-opts sni skip-cert-verify fingerprint name-cert-verify alpn ech-opts",
	"tuic": commonFields + " uuid password token ip heartbeat-interval alpn disable-sni reduce-rtt" +
		" request-timeout udp-relay-mode congestion-controller max-udp-relay-packet-size fast-open" +
		" max-open-streams udp-over-stream udp-over-stream-version sni skip-cert-verify fingerprint" +
		" name-cert-verify ech-opts",
	"wireguard": commonFields + " ip ipv6 private-key public-key pre-shared-key reserved mtu persistent-keepalive" +
		" allowed-ips remote-dns-resolve dns amnezia-wg-option",
	"anytls": commonFields + " password client-fingerprint sni alpn skip-cert-verify fingerprint name-cert-verify ech-opts" +
		" idle-session-check-interval idle-session-timeout min-idle-session shadow-tls-opts disable-reuse",
	"openvpn": dialedFields + " proto dev cipher data-ciphers data-ciphers-fallback auth comp-lzo ca cert key tls-auth" +
		" key-direction tls-crypt tls-crypt-v2 username password peer-info ping ping-restart tran-window" +
		" handshake-timeout mtu remote-dns-resolve dns",
	"trusttunnel": dialedFields + " username password alpn sni skip-cert-verify fingerprint name-cert-verify ech-opts" +
		" client-fingerprint health-check quic congestion-controller cwnd bbr-profile max-connections min-streams max-streams",
	"shadowquic": dialedFields + " username password sni alpn quic-versions udp-over-stream zero-rtt" +
		" keep-alive-interval congestion-controller up down cwnd bbr-profile max-datagram-frame-size max-open-streams" +
		" recv-window-conn recv-window disable-mtu-discovery",
	"sudoku": dialedFields + " key aead-method padding-rate table-type enable-pure-downlink custom-table custom-tables" +
		" multiplex httpmask server-key udp-mode conns",
	"socks5": commonFields + " username password tls skip-cert-verify fingerprint name-cert-verify",
	"http":   commonFields + " username password tls headers sni skip-cert-verify fingerprint name-cert-verify",
}

var errNode = errors.New("invalid node")

// unreadable finds what the YAML reader of Mihomo refuses. One such character
// would break the profile of every node.
func unreadable(r rune) bool {
	return r < 32 && !strings.ContainsRune("\n\r\t", r) || r > 126 && r < 160 && r != 0x85 ||
		r == 0xfeff || r == 0xfffe || r == 0xffff
}

// Numbers that decide how much the core sends or reserves. One hostile entry of a
// list would otherwise stop the process, and with it every other node.
var limits = map[string]uint64{"jc": 128, "jmin": 65535, "jmax": 65535, "s1": 65535, "s2": 65535, "s3": 65535, "s4": 65535,
	"mtu": 65535, "write-buffer": 1 << 28, "read-buffer": 1 << 28, "x-padding-bytes": 99999, "uplink-chunk-size": 1 << 26,
	"sc-max-each-post-bytes": 1 << 26, "session-length": 999, "max-early-data": 1 << 20, "max-receive-buffer-per-stream": 1 << 26,
	"conns": 64, "max-connections": 64, "max-datagram-frame-size": 65535, "recv-window": 1 << 28, "recv-window-conn": 1 << 28,
	"handshake-timeout": 300, "ping": 86400, "ping-restart": 86400, "keep-alive-interval": 86400000, "cwnd": 1 << 16}

func within(key string, value any) bool {
	limit, known := limits[key]
	if !known {
		return true
	}
	if number, ok := value.(float64); ok {
		return number >= 0 && number <= float64(limit)
	}
	for _, number := range strings.FieldsFunc(fmt.Sprint(value), func(r rune) bool { return r < '0' || r > '9' }) {
		if n, err := strconv.ParseUint(number, 10, 64); err != nil || n > limit {
			return false
		}
	}
	return true
}

// Bounded JSON data. Mihomo reads a certificate or a key from a path as well,
// and decodes nested keys case-insensitively with '_' replaced by '-', so
// non-canonical keys are refused outside HTTP header maps.
func plain(value any, depth int, freeKeys bool) (any, error) {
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
			if list[i], err = plain(item, depth+1, freeKeys); err != nil {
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
			if strings.ContainsFunc(key, unreadable) {
				return nil, errNode
			}
			if !freeKeys {
				norm := strings.ToLower(strings.ReplaceAll(key, "_", "-"))
				if key != norm || norm == "certificate" || norm == "private-key" || norm == "shadow-tls-opts" || !within(norm, item) {
					return nil, errNode
				}
			}
			var err error
			if block[key], err = plain(item, depth+1, key == "headers"); err != nil {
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
	if kind == "socks5" || kind == "http" {
		// Sellers' proxies carry TCP. An app that is refused at once takes it, and one that waits does not.
		result["udp"] = false
	}
	for key, value := range raw {
		if key == "name" || value == nil {
			continue
		}
		if !slices.Contains(strings.Fields(allowed), key) || !within(key, value) {
			return nil, errNode
		}
		checked, err := plain(value, 0, key == "headers")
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
	if !validShadow(result) {
		return nil, errNode
	}
	result["name"] = name
	return result, nil
}

type openRequest struct {
	Nodes        []map[string]any // in the order the phone displays them
	Pick         int              // the only node to use, -1 chooses the fastest
	Prefer       int              // the node that worked last, counted from one
	Spare        []int            // nodes of strangers, used only when no other one answers
	Everything   bool             // false sends only blocked sites through the nodes
	BlockQUIC    bool
	Domains      []string // more sites for the nodes
	Direct       []string // sites that never use a node and see the address of the phone, see sites.go
	Spared       []string // banks, payments and accounts of sellers: the same, but only while the node belongs to a stranger
	BlockAds     bool     // refuse the names of ads.go
	Resolvers    []string // DNS of the physical network, asked only when DoH is unreachable
	SilentDNS    bool     // DoH did not answer in this very network a moment ago, so nobody waits for it now
	Country      string   // two letters of the mobile network, or empty. Only for the reason of a failure
	CellularOnly bool
	Slow         bool     // a check in this network a moment ago needed the patient pace
	Light        bool     // reduce concurrent probes on weak phones or metered mobile data
	Whole        bool     // of a check: a server that answers also has to carry more than the first kilobytes
	Proof        bool     // of a check: a server also has to open some of the sites that are often blocked
	Services     []need   // AI services that have to work through the node
	Trace        string   // the page that names the country of an exit, for their published lists
	Places       bool     // of a check: which country sites see behind every server that answers
	Calls        bool     // of a check: UDP answer time through every server that answers, see calls.go
	Task         string   // "", "video", "calls" or "games", see task.go
	TaskMetered  bool     // on a metered network automatic video downloads are skipped
	Seed         uint64   // per-device random seed for spreading among servers of similar speed (local IPC only)
	Tor          *torTask // the only node is the Tor network, see tor.go
	Form         int      // place in serverless of the first bytes that opened sites in this network the last time
	gate         *gateway // into tor, once it runs
	Double       *quest   // two servers in a row, see double.go. Of a session: nothing but pairs may carry it
	Sealed       bool     // phone -> server -> Cloudflare WARP -> site
	// About servers of other people, see guard.go.
	Strangers   []int    // their positions
	Hide        bool     // of a session: nothing of an app passes before sites are known to see another address, see hide.go
	CheckedOnly bool     // refuse servers whose identity is not checked
	Sure        []int    // servers of the person that may be used in this network although nobody can compare the addresses
	Aliases     [][]int  // groups of strangers at the same address
	Bad         []int    // those that have shown false certificates. Nothing goes through them any more
	Proven      []int    // watched sites whose certificate this phone has recognised lately
	Plain       bool     // the person has opened connections without encryption until the end of the session
	Notice      []string // title and text of the page in place of one without encryption
}

// report holds list positions and times. Names and addresses stay in the parent.
type report struct {
	Now    int      `json:"now"`              // -1 without a node
	Rows   [][2]int `json:"rows"`             // position, milliseconds; 0 did not answer, -1 was refused
	Denied []int    `json:"denied,omitempty"` // positions whose server answered and refused
	Cuts   []int    `json:"cuts,omitempty"`   // of a check: positions that answer and then stop after the first kilobytes
	// Of a check with Places: two letters for every position whose country sites have seen.
	Places map[int]string `json:"places,omitempty"`
	Udp    [][2]int       `json:"udp,omitempty"`   // of a check with Calls or Task: position, ms (-1 when no datagram came back)
	Slow   bool           `json:"slow,omitempty"`  // of a check: this line needs more time, and the search has to give it
	Forms  [][2]int       `json:"forms,omitempty"` // of an opened test site: 0 needs no bypass, else 1 to 3
	Pairs  []couple       `json:"pairs,omitempty"` // of a check with Double: up to three that have opened a page, the best first

	Kbps       [][2]int `json:"kbps,omitempty"`        // of a check with Task=video: position, kbps
	Spread     [][2]int `json:"spread,omitempty"`      // of a check with Task=calls/games: position, ms spread (max-min)
	Loss       [][2]int `json:"loss,omitempty"`        // of a check with Calls or Task=calls/games: position, loss percent (0..100)
	TaskMissed bool     `json:"task_missed,omitempty"` // true when no server fit the requested task and fallback was used
	// Of a session. A started service proves nothing, so Real comes from a request that went
	// the whole way through the rules, the names and the outbound of this core.
	Real  int      `json:"real,omitempty"`  // milliseconds, 0 while nothing has answered
	Cut   bool     `json:"cut,omitempty"`   // connections stop after the first kilobytes
	Sites [][2]int `json:"sites,omitempty"` // test sites without a node: milliseconds, 0 silent, -2 stopped halfway
	Why   string   `json:"why,omitempty"`   // offline, allowed_only, keys, blocked or unclear
	Exit  *exit    `json:"exit,omitempty"`  // what sites see through the node in use
	Calls int      `json:"calls,omitempty"` // whether datagrams come back through it: milliseconds, -1 when none does
	// With openRequest.Hide: the way of the apps is still closed, because the address of `Now` is being compared.
	Proving bool  `json:"proving,omitempty"`
	Doubt   []int `json:"doubt,omitempty"` // and nodes that were given up because nobody could compare it
	// Of a session through a stranger: a look at the certificates, once, and how many connections without encryption
	// have been stopped here and sent to the encrypted page so far, and how many of the stopped ones were pages in a browser.
	Proof *attested `json:"proof,omitempty"`
	Plain *[3]int32 `json:"plain,omitempty"`
	// The parent returns it as SilentDNS with the next request in the same network.
	Silent bool   `json:"silent,omitempty"`
	Tor    int    `json:"tor,omitempty"`  // per cent of the start of the way through Tor
	By     string `json:"by,omitempty"`   // the kind of the bridge that has answered
	Form   int    `json:"form,omitempty"` // of a session without a server: what opens sites in this network
	// Of a check with AI services: the nodes through which all of them work, and how many have been asked.
	Passed []int `json:"passed,omitempty"`
	Asked  int   `json:"asked,omitempty"`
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
	traceURL  = "https://1.1.1.1/cdn-cgi/trace"      // the same service as on the desktop. secureDNS asks this host anyway
	traceTwin = "https://www.iana.org/cdn-cgi/trace" // the same page, where networks close the first one. The desktop asks both as well
	secureDNS = []string{"https://1.1.1.1/dns-query", "https://8.8.8.8/dns-query", "https://9.9.9.9/dns-query"}
	twinDNS   = []string{"https://1.0.0.1/dns-query", "https://8.8.4.4/dns-query", "https://149.112.112.112/dns-query",
		"https://94.140.14.140/dns-query", "https://94.140.14.141/dns-query"}
	siteURLs = []string{"https://www.youtube.com/", "https://discord.com/", "https://www.instagram.com/"}
	// The kernel joins writes that follow each other too closely.
	segmentTime = 5 * time.Millisecond
	answerTime  = 4 * time.Second // no reply to the first flight
	nodeTimeout = 5 * time.Second // one test of one node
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
anthropic.com claude.ai claude.com gemini.google.com aistudio.google.com notebooklm.google.com grok.com x.ai
perplexity.ai deepseek.com midjourney.com mistral.ai copilot.microsoft.com copilot.com spotify.com
scdn.co notion.so notion.com canva.com grammarly.com`

// https://core.telegram.org/resources/cidr.txt
const telegram = `91.108.56.0/22 91.108.4.0/22 91.108.8.0/22 91.108.16.0/22 91.108.12.0/22 149.154.160.0/20
91.105.192.0/23 91.108.20.0/22 185.76.151.0/24 2001:b28:f23d::/48 2001:b28:f23f::/48 2001:67c:4e8::/48
2001:b28:f23c::/48 2a0a:f280::/32`

// The same list as in TunnelRoutes.java, which keeps these addresses out of the TUN.
const private = `10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12 192.168.0.0/16 224.0.0.0/4
255.255.255.255/32 fc00::/7 fe80::/10 ff00::/8`

func (r openRequest) rules() (rules []string) {
	for _, prefix := range strings.Fields(private) {
		// The core sends every datagram of one local socket the way of the first. After one to a near
		// address the next ones would go past the VPN to anybody, and a web page can arrange that order
		// (WebRTC). Android keeps near devices out of the TUN, so this meets only packets under lockdown.
		if len(r.Nodes) > 0 && r.Everything {
			rules = append(rules, "AND,((NETWORK,UDP),(IP-CIDR,"+prefix+",no-resolve)),REJECT")
		}
		rules = append(rules, "IP-CIDR,"+prefix+",DIRECT,no-resolve")
	}
	// Only a placeholder of an earlier process keeps its address until here.
	rules = append(rules, "AND,((NETWORK,UDP),(IP-CIDR,"+placeholders.String()+",no-resolve)),REJECT")
	// A browser that cannot use QUIC repeats the request over TCP, where the
	// server name can be hidden and a blocked connection can be noticed.
	if r.BlockQUIC {
		rules = append(rules, "AND,((NETWORK,UDP),(DST-PORT,443)),REJECT")
	}
	rules = append(rules, r.chosen()...)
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

// Android may offer the very resolvers that the pair uses. A timeout of Quad9 must not join both ends again.
var exitResolvers = ranges("1.1.1.0/24 1.0.0.0/24 2606:4700:4700::/48 8.8.8.8/32 8.8.4.4/32 2001:4860:4860::/48")[0]

func (r openRequest) local() (servers []string) {
	// A separate network check uses stayApart even when it has no nodes of its own.
	apart := r.Double != nil || slices.Equal(secureDNS, pairNear)
	for _, text := range r.Resolvers {
		if ip, err := netip.ParseAddr(text); err == nil && ip.Zone() == "" && !ip.IsUnspecified() && len(servers) < 4 {
			if apart && slices.ContainsFunc(exitResolvers, func(p netip.Prefix) bool { return p.Contains(ip.Unmap()) }) {
				continue
			}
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
	r = r.strict()
	if r.Double != nil && (len(nodes) == 0 || !r.Everything) {
		return nil, errNode
	}
	if fd != checkOnly && fd < 3 {
		return nil, errors.New("invalid descriptor")
	}
	proxies := []any{map[string]any{"name": openDirect, "type": "direct"}}
	groups := []any{}
	names := []string{}
	through := ""
	for _, item := range nodes {
		proxies = append(proxies, outbounds(item)...)
		names = append(names, item["name"].(string))
	}
	if r.gate != nil {
		proxies = append(proxies, map[string]any{"name": gateOut, "type": "reject"}) // its place is taken below
	}
	if len(nodes) > 0 {
		if r.isSealed() {
			// The ways share one key. A check of the core would greet Cloudflare through all of them at once, see oneByOne.
			groups = append(groups, map[string]any{"name": autoGroup, "type": "select", "proxies": names})
		} else {
			groups = append(groups, map[string]any{"name": autoGroup, "type": "url-test", "proxies": names, "url": testURL,
				// pilot makes its own requests, and these run only after refused connections.
				"interval": 3600, "tolerance": 80, "lazy": true, "timeout": int(nodeTimeout / time.Millisecond),
				"max-failed-times": 2})
		}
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
	secure := []string{"443", "8443"}
	sniffers := map[string]any{"TLS": map[string]any{"ports": secure}, "HTTP": map[string]any{"ports": []string{"80", "8080"}}}
	if !r.BlockQUIC {
		// A browser with its own encrypted DNS sends QUIC to an address. Without the name in it a
		// blocked site would miss its rule and see the person's own address.
		sniffers["QUIC"] = map[string]any{"ports": secure}
	}
	near, _, far := r.services()
	nameservers := make([]string, len(far))
	for i, server := range far {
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
			"default-nameserver": near, "nameserver": nameservers,
			"proxy-server-nameserver": near, "direct-nameserver": near},
		// An app with its own DNS, or one that cached a placeholder before a restart.
		"sniffer": map[string]any{"enable": true, "parse-pure-ip": true, "override-destination": false, "sniff": sniffers},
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
	if r.gate != nil {
		cfg.Proxies[gateOut] = adapter.NewProxy(r.gate.passage)
	}
	direct := &open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: serverless}
	if r.Form > 0 && r.Form < len(serverless) && serverless[r.Form].cut != nil {
		direct.best = r.Form
	}
	ward.Store(r.sentry())
	if veiled.Store(nil); r.Hide || r.isSealed() {
		veiled.Store(&veil{good: map[int]bool{}})
	}
	if group := cfg.Proxies[autoGroup]; group != nil {
		via := relay{group.Adapter(), new(atomic.Int32)}
		cfg.Proxies[autoGroup] = adapter.NewProxy(via)
		direct.node, direct.steps = via, detect
		if len(r.Spared) > 0 {
			cfg.Rules = slices.Insert(cfg.Rules, 0, C.Rule(sparing{via}))
		}
	}
	cfg.Rules = r.blocking(cfg.Rules)
	cfg.Proxies[openDirect] = adapter.NewProxy(direct)
	cfg.Proxies["DIRECT"] = adapter.NewProxy(past{outbound.NewDirect()})
	return cfg, nil
}

var placeholders = netip.MustParsePrefix("198.18.0.0/15")

// placeholderBlock gives consecutive processes different addresses. Browsers keep
// an address for a minute, and after a change of the network the same one would
// belong to another site. All 32 blocks take 64 seconds to repeat.
func placeholderBlock(now time.Time) string {
	number := byte(((now.Unix()/2)%32 + 32) % 32)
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

// relay is the automatic group. It counts the connections that failed since one succeeded: a server
// that refuses leaves no bytes, so nothing else tells about it while no other node can take over.
type relay struct {
	C.ProxyAdapter
	failed *atomic.Int32
}

// hanging counts the connections of apps that wait longer than greets for a greeting of the server, since one was greeted.
// The second one wakes the pilot through hung.
var (
	hanging atomic.Int32
	hung    = make(chan struct{}, 1)
	stirred = make(chan struct{}, 1) // an app has opened a connection
	greets  = 1800 * time.Millisecond
)

func (r relay) DialContext(ctx context.Context, m *C.Metadata) (C.Conn, error) {
	target, err := named(m)
	if err != nil {
		return nil, err
	}
	// A server that has fallen silent leaves new connections without an answer to their greeting. No byte is counted then.
	late := time.AfterFunc(greets, func() {
		if hanging.Add(1) >= 2 {
			select {
			case hung <- struct{}{}:
			default:
			}
		}
	})
	conn, err := r.follow(ctx, target)
	if late.Stop(); err == nil {
		hanging.Store(0)
		select {
		case stirred <- struct{}{}:
		default:
		}
	}
	if errors.Is(err, errVeiled) { // a refusal of ours says nothing about the node
		return nil, err
	}
	if err == nil {
		r.failed.Store(0)
	} else if !errors.Is(err, context.Canceled) { // an app that gave up says nothing about the node
		// The second one in a row. Nothing else tells the pilot, because no byte moves, and somebody looks at the screen.
		if r.failed.Add(1) == 2 && !asleep.Load() {
			select {
			case stirred <- struct{}{}:
			default:
			}
		}
	}
	return conn, err
}

// follow opens a connection, and when the pilot changes the server in the meantime it begins again there. The app that has
// asked for the connection only waits a little longer.
func (r relay) follow(ctx context.Context, target *C.Metadata) (conn C.Conn, err error) {
	for range 3 {
		turn := changed.Load()
		attempt, cancel := context.WithCancel(ctx)
		stop := func() bool { return false }
		if turn != nil {
			stop = context.AfterFunc(turn.Context, cancel)
		}
		v := veiled.Load()
		if !v.passes(r.current(), target) { // asked again for every server, so that no change of it opens a gap
			stop()
			cancel()
			return nil, errVeiled
		}
		conn, err = ward.Load().dial(attempt, r, target)
		if err == nil && v != nil && !v.through(conn.Chains(), target) {
			conn.Close()
			conn, err = nil, errVeiled
		}
		stop()
		cancel()
		if err == nil || ctx.Err() != nil || turn == nil || turn.Err() == nil {
			break
		}
	}
	return
}

// turn lasts as long as one server is in use.
type turn struct {
	context.Context
	end context.CancelFunc
}

var changed atomic.Pointer[turn]

// another tells the connections that are still being opened that another server is in use now.
func another() {
	ctx, end := context.WithCancel(context.Background())
	if old := changed.Swap(&turn{ctx, end}); old != nil {
		old.end()
	}
}

func (r relay) ListenPacketContext(ctx context.Context, m *C.Metadata) (C.PacketConn, error) {
	v := veiled.Load()
	if !v.passes(r.current(), m) {
		return nil, errVeiled
	}
	conn, err := ward.Load().listen(ctx, r, m)
	if err == nil && v != nil && !v.through(conn.Chains(), m) {
		conn.Close()
		return nil, errVeiled
	}
	return conn, err
}

func (r relay) current() int {
	if group, ok := r.ProxyAdapter.(interface{ Now() string }); ok {
		return position(group.Now())
	}
	return -1
}

// framed reads one JSON request after its length.
func framed(conn io.Reader, request any) bool {
	var size [4]byte
	if _, err := io.ReadFull(conn, size[:]); err != nil || binary.BigEndian.Uint32(size[:]) > maxRequest {
		return false
	}
	body := make([]byte, binary.BigEndian.Uint32(size[:]))
	_, err := io.ReadFull(conn, body)
	return err == nil && json.Unmarshal(body, request) == nil
}

func (r openRequest) valid() bool {
	return (r.Tor == nil || len(r.Nodes) == 1 && r.Tor.valid()) && len(r.Nodes) <= maxNodes && len(r.Domains) <= 256 && r.Pick < len(r.Nodes) &&
		len(r.Country) <= 2 && validDomains(r.Domains) && len(r.Direct) <= 256 && validDomains(r.Direct) &&
		len(r.Spared) <= 1024 && validDomains(r.Spared) &&
		(len(r.Notice) == 0 || len(r.Notice) == 2 && len(r.Notice[0])+len(r.Notice[1]) <= 2000) && validNeeds(r.Services, r.Trace) && validTask(r.Task)
}

func runOpen(conn *net.UnixConn, fd int) {
	var r openRequest
	if !framed(conn, &r) || !r.valid() {
		return
	}
	conn.SetDeadline(time.Time{})
	plainOpen.Store(r.Plain)
	guard(conn, r.CellularOnly || fd == checkOnly, nil)
	r.settle()
	if fd != checkOnly {
		r = r.paired()
	}
	r.serve(conn, fd)
}

// settle gives every test of this process more time. The server that a patient check has found would look dead otherwise.
func (r openRequest) settle() {
	if r.Slow {
		nodeTimeout = patient().limit
	}
	if r.Double != nil || r.Sealed {
		pairTime = max(pairTime, nodeTimeout)
		stayApart()
	}
}

func (r openRequest) isSealed() bool {
	return r.Sealed || r.Double != nil && r.Double.Sealed
}

// nodeUnverified reports true when someone on the path could present another certificate or weaken encryption.
func nodeUnverified(item map[string]any) bool {
	if front, ok := item[before].(map[string]any); ok {
		item = front
	}
	if item["shadow-tls-opts"] != nil {
		return !shadowProtected(item, true)
	}
	kind, _ := item["type"].(string)
	if kind == "wireguard" || kind == "tor" || kind == "shadowquic" {
		return false
	}
	if kind == "openvpn" {
		return anybody(item)
	}
	if kind == "sudoku" {
		return item["aead-method"] == "none"
	}
	if ro, ok := item["reality-opts"].(map[string]any); ok {
		if pub, _ := ro["public-key"].(string); pub != "" {
			if tlsOn, _ := item["tls"].(bool); tlsOn {
				return false
			}
		}
	}
	cipher := ""
	if c, ok := item["cipher"].(string); ok {
		cipher = strings.ToLower(c)
	}
	switch kind {
	case "ss":
		return !slices.Contains([]string{
			"aes-128-gcm", "aes-192-gcm", "aes-256-gcm",
			"chacha20-ietf-poly1305", "xchacha20-ietf-poly1305",
			"2022-blake3-aes-128-gcm", "2022-blake3-aes-256-gcm", "2022-blake3-chacha20-poly1305",
		}, cipher)
	case "vless":
		if tlsOn, _ := item["tls"].(bool); !tlsOn {
			enc, _ := item["encryption"].(string)
			return enc == "" || strings.EqualFold(enc, "none")
		}
	case "vmess":
		if tlsOn, _ := item["tls"].(bool); !tlsOn {
			var aid int64
			switch v := item["alterId"].(type) {
			case int64:
				aid = v
			case float64:
				aid = int64(v)
			case int:
				aid = int64(v)
			}
			return aid != 0 || !slices.Contains([]string{"auto", "aes-128-gcm", "chacha20-poly1305"}, cipher)
		}
	case "socks5", "http":
		if tlsOn, _ := item["tls"].(bool); !tlsOn {
			return true
		}
	}
	skip, _ := item["skip-cert-verify"].(bool)
	fp, hasFP := item["fingerprint"].(string)
	return skip && (!hasFP || fp == "")
}

// authorities give a certificate to everybody, the same list as in nodes/openvpn.py. The core checks who signed the
// certificate of an OpenVPN server and not the name in it, so behind such a file anybody could stand.
var authorities = []string{"Internet Security Research Group", "Let's Encrypt", "Digital Signature Trust", "DigiCert", "GlobalSign",
	"Sectigo", "COMODO", "The USERTRUST Network", "AddTrust", "Google Trust Services", "Amazon", "GoDaddy", "Starfield", "Entrust",
	"Baltimore", "Buypass", "ZeroSSL", "SSL Corporation", "Actalis", "Certum", "QuoVadis", "IdenTrust", "VeriSign", "thawte", "GeoTrust",
	"Microsoft Corporation", "T-Systems", "SwissSign", "WISeKey", "TWCA", "GEANT"}

func anybody(item map[string]any) bool {
	text, _ := item["ca"].(string)
	for rest := []byte(text); ; {
		var block *pem.Block
		if block, rest = pem.Decode(rest); block == nil {
			return false
		}
		if slices.ContainsFunc(authorities, func(name string) bool { return bytes.Contains(block.Bytes, []byte(name)) }) {
			return true
		}
	}
}

func validDomains(domains []string) bool {
	return !slices.ContainsFunc(domains, func(name string) bool {
		return name == "" || len(name) > 253 || strings.Trim(name, "abcdefghijklmnopqrstuvwxyz0123456789-.") != "" ||
			strings.HasPrefix(name, ".")
	})
}
