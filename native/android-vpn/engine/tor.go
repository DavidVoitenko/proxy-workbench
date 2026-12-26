// SPDX-License-Identifier: GPL-3.0-only
// The way through the Tor network. The program tor of the Tor Project runs as a child of this process, and this process
// is its transport: it finds bridges that answer first, and only then tor begins. Apps see one more server, which is
// reached through a socket in the private folder of the app, so no other app can use or notice it.

package main

import (
	"bufio"
	"context"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/netip"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	C "github.com/metacubex/mihomo/constant"
	"github.com/wlynxg/anet"
	pt "gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/goptlib"
)

// torTask is what the app says about this way. The app has asked the person before.
type torTask struct {
	Program string   // tor, from the package of the app. Nothing else may be started on Android
	Folder  string   // private, kept between two runs: the directory of the network is slow to load
	Own     []string // bridges of the person. They go first
	Ask     bool     // the Tor Project may be asked for bridges that pass in this country
	Android int      // the API level of the phone. Since 30 an app must read the network interfaces in another way
}

const (
	kindTor = "tor"
	gateOut = "Gate" // the outbound that leads into the socket of tor

	together  = 6 // bridges that are tried beside each other
	plenty    = 3 // that answer
	memoryOld = 24 * time.Hour
)

// Variables only for the tests.
var (
	bridgeTurn = 700 * time.Millisecond // before the next bridge is tried beside the others
	volunteers = 5 * time.Second        // of silence, before a volunteer is asked although other bridges are here
	bridgeTime = 40 * time.Second       // of one bridge. A volunteer is not always there at once
	bridgeRest = 1500 * time.Millisecond
	searchTime = 100 * time.Second // for the first bridge that answers
	torStart   = 20 * time.Second  // until the program listens
	torStall   = 50 * time.Second  // without any progress of the program
	torTimeout = 25 * time.Second  // of one page. The way has seven stations
	torRounds  = 3
)

// Why this way did not open, for the page of the app.
const (
	torNoBridge = "tor_bridges" // no bridge answers here
	torBroken   = "tor_program" // the program did not start
	torStuck    = "tor_stuck"   // a bridge answers, and the network behind it does not
	torClock    = "clock"       // the clock of the phone is wrong, and tor checks dates
)

// remembered is what this app keeps about bridges between two runs. No list of anybody: it stays in the private folder.
type remembered struct {
	Asked   int64    `json:"asked"` // Unix time of the last answer of the Tor Project
	Country string   `json:"country"`
	Given   []string `json:"given"`  // by it
	Worked  []string `json:"worked"` // the last one first
}

func (t *torTask) memory() string { return filepath.Join(t.Folder, "bridges.json") }

func (t *torTask) recall() (k remembered) {
	raw, err := os.ReadFile(t.memory())
	if err == nil {
		_ = json.Unmarshal(raw, &k)
	}
	return
}

func (t *torTask) keep(k remembered) {
	raw, _ := json.Marshal(k)
	if os.WriteFile(t.memory()+".new", raw, 0o600) == nil {
		_ = os.Rename(t.memory()+".new", t.memory())
	}
}

// torWay is the running way. Its bridges are dialled again whenever tor asks for them.
type torWay struct {
	task    *torTask
	country string
	dial    dialing
	tell    func(percent int, kind string)
	secret  string
	socket  string // of tor

	mu      sync.Mutex
	bridges map[string]bridge   // by the word in the line that tor has got
	ready   map[string]net.Conn // open since the search, for the first request of tor
	control net.Conn
	child   *exec.Cmd
	ended   chan struct{} // of the child
	doors   net.Listener
}

// passage is an outbound that leads into the socket of tor, whatever the address is.
type passage struct {
	*outbound.Direct
	path string
}

func (g passage) enter(ctx context.Context) (net.Conn, error) {
	return new(net.Dialer).DialContext(ctx, "unix", g.path)
}

func (g passage) DialContext(ctx context.Context, _ *C.Metadata) (C.Conn, error) {
	conn, err := g.enter(ctx)
	if err != nil {
		return nil, err
	}
	return outbound.NewConn(conn, g), nil
}

// gateway is the same for a test without a running core.
type gateway struct{ passage }

func (g gateway) DialContext(ctx context.Context, _, _ string) (net.Conn, error) { return g.enter(ctx) }

func (g gateway) ListenPacket(context.Context, string, string, netip.AddrPort) (net.PacketConn, error) {
	return nil, errors.ErrUnsupported
}

// torNode is the server that the core sees: a proxy that resolves names itself and carries no datagrams.
func torNode(name string) map[string]any {
	return map[string]any{"name": name, "type": "socks5", "server": "127.0.0.1", "port": int64(1), "udp": false, "dialer-proxy": gateOut}
}

func (t *torTask) valid() bool {
	return filepath.IsAbs(t.Program) && filepath.IsAbs(t.Folder) && len(t.Own) <= maxLines &&
		!strings.ContainsAny(t.Program+t.Folder, "\"\\\n\r")
}

// open finds a bridge and starts tor. It returns an empty word when the network of Tor is ready.
func (t *torTask) open(country string, dial dialing, tell func(int, string)) (*torWay, string) {
	if !t.valid() || os.MkdirAll(filepath.Join(t.Folder, "data"), 0o700) != nil {
		return nil, torBroken
	}
	log.SetOutput(io.Discard) // the libraries write down whom they call
	pt.Stdout = io.Discard
	word := make([]byte, 16)
	if _, err := rand.Read(word); err != nil {
		return nil, torBroken
	}
	w := &torWay{task: t, country: country, dial: dial, tell: tell, secret: hex.EncodeToString(word), bridges: map[string]bridge{}, ready: map[string]net.Conn{}}
	if !w.listen() {
		return nil, torBroken
	}
	var bad []string
	why := torNoBridge
	for range torRounds {
		found := w.search(bad)
		if len(found) == 0 {
			break
		}
		if why = w.run(found); why == "" {
			w.remember(found)
			return w, ""
		}
		if why == torBroken || why == torClock {
			break
		}
		for _, b := range found {
			bad = append(bad, b.line)
		}
	}
	w.close()
	return nil, why
}

func (w *torWay) close() {
	w.stop()
	if w.doors != nil {
		w.doors.Close()
	}
	w.drop()
}

// drop closes the connections of a search that nobody has taken.
func (w *torWay) drop() {
	w.mu.Lock()
	defer w.mu.Unlock()
	for key, conn := range w.ready {
		conn.Close()
		delete(w.ready, key)
	}
}

// ---- Bridges that answer ----

// lines are the bridges to try, the most likely first. The first `lead` ones are the person's own or have worked here.
func (w *torWay) lines(k remembered, bad []string) (list []bridge, lead int) {
	country := k.Country == w.country
	add := func(lines []string) {
		for _, b := range parseBridges(lines) {
			if !slices.Contains(bad, b.line) && !slices.ContainsFunc(list, func(o bridge) bool { return o.line == b.line }) {
				list = append(list, b)
			}
		}
	}
	add(w.task.Own)
	add(k.Worked)
	lead = len(list)
	if country {
		add(k.Given)
	}
	add(book.Bridges)
	return
}

// queue divides bridges into those that begin at once and the ones that wait: a volunteer is not called while others may
// answer, and meek is slow.
func queue(list []bridge, lead int) (first, later []bridge) {
	for at, b := range list {
		if at >= lead && (b.kind == flake || b.kind == meek) {
			later = append(later, b)
		} else {
			first = append(first, b)
		}
	}
	return
}

type answeredBridge struct {
	b    bridge
	conn net.Conn
}

// search tries bridges beside each other until some have answered. The bridge that worked last time gets a small start.
func (w *torWay) search(bad []string) (found []bridge) {
	ctx, cancel := context.WithTimeout(context.Background(), searchTime)
	defer cancel()
	k := w.task.recall()
	first, later := queue(w.lines(k, bad))
	asked := make(chan []bridge, 1)
	asking := w.task.Ask && (k.Country != w.country || time.Since(time.Unix(k.Asked, 0)).Abs() > memoryOld)
	if asking {
		go func() {
			list, err := settings(ctx, w.country, w.dial)
			if err != nil && ctx.Err() == nil {
				list, _ = settings(ctx, w.country, w.dial)
			}
			asked <- list
		}()
	}
	results, places := make(chan answeredBridge), 0
	tried := map[string]bool{}
	start := func(b bridge) {
		if tried[b.line] || slices.Contains(bad, b.line) {
			return
		}
		tried[b.line] = true
		places++
		go func() {
			limit, stop := context.WithTimeout(ctx, bridgeTime)
			defer stop()
			conn, err := b.dial(limit, w.dial)
			if err != nil {
				conn = nil
			}
			select {
			case results <- answeredBridge{b, conn}:
			case <-ctx.Done():
				if conn != nil {
					conn.Close()
				}
			}
		}()
	}
	began := time.Now()
	turn, beat, next := time.NewTimer(0), time.NewTicker(time.Second), began
	defer turn.Stop()
	defer beat.Stop()
	var rest <-chan time.Time
	for {
		select {
		case <-turn.C:
			switch {
			// Bridges that swallow everything keep their places for bridgeTime each, so a volunteer needs none of them.
			case len(later) > 0 && (places == 0 && len(first) == 0 || len(found) == 0 && time.Since(began) >= volunteers && time.Now().After(next)):
				start(later[0])
				later, next = later[1:], time.Now().Add(3*volunteers)
			case places >= together:
			case len(first) > 0:
				start(first[0])
				first = first[1:]
			case places == 0 && !asking:
				return // everything has failed
			}
			turn.Reset(bridgeTurn)
		case list := <-asked:
			asking = false
			if len(list) > 0 {
				lines := make([]string, len(list))
				for i, b := range list {
					lines[i] = b.line
				}
				k = w.task.recall()
				k.Asked, k.Country, k.Given = time.Now().Unix(), w.country, lines
				w.task.keep(k)
				fresh, calls := queue(list, 0)
				first, later = append(fresh, first...), append(calls, later...)
			}
		case r := <-results:
			places--
			if r.conn == nil {
				break
			}
			w.mu.Lock()
			w.ready[r.b.line] = r.conn
			w.mu.Unlock()
			if found = append(found, r.b); len(found) == plenty {
				return
			}
			if rest == nil {
				rest = time.After(bridgeRest)
			}
		case <-rest:
			return
		case <-beat.C:
			w.tell(min(9, 1+int(time.Since(began)/(4*time.Second))), "")
		case <-ctx.Done():
			return
		}
	}
}

func (w *torWay) remember(found []bridge) {
	k := w.task.recall()
	for _, b := range slices.Backward(found) {
		k.Worked = append([]string{b.line}, slices.DeleteFunc(k.Worked, func(line string) bool { return line == b.line })...)
	}
	k.Worked = k.Worked[:min(len(k.Worked), 8)]
	w.task.keep(k)
}

// ---- The transport that tor sees ----

// listen opens the door for tor. The port belongs to loopback, and only a caller with the secret of this run comes in.
func (w *torWay) listen() bool {
	door, err := pt.ListenSocks("tcp4", "127.0.0.1:0")
	if err != nil {
		return false
	}
	w.doors = door
	go func() {
		for {
			conn, err := door.AcceptSocks()
			if err != nil {
				return
			}
			go w.serve(conn)
		}
	}()
	return true
}

func (w *torWay) serve(conn *pt.SocksConn) {
	defer conn.Close()
	word, _ := conn.Req.Args.Get("s")
	if w.secret == "" || subtle.ConstantTimeCompare([]byte(word), []byte(w.secret)) != 1 {
		return // no bridge lookup, reply or transfer for other apps on this phone
	}
	name, _ := conn.Req.Args.Get("b")
	w.mu.Lock()
	b, here := w.bridges[name]
	if !here {
		w.mu.Unlock()
		_ = conn.Reject()
		return
	}
	far := w.ready[b.line]
	delete(w.ready, b.line)
	w.mu.Unlock()
	if far == nil {
		ctx, cancel := context.WithTimeout(context.Background(), bridgeTime)
		var err error
		far, err = b.dial(ctx, w.dial)
		cancel()
		if err != nil {
			_ = conn.Reject()
			return
		}
	}
	defer far.Close()
	if conn.Grant(nil) != nil {
		return
	}
	over := make(chan struct{}, 2)
	for _, pair := range [][2]net.Conn{{conn, far}, {far, conn}} {
		go func() {
			_, _ = io.Copy(pair[0], pair[1])
			over <- struct{}{}
		}()
	}
	<-over
}

// ---- The program ----

func word(line string) string {
	sum := sha256.Sum256([]byte(line))
	return hex.EncodeToString(sum[:8])
}

// torrc is the whole configuration. Nothing of the system applies.
func (w *torWay) torrc(found []bridge, folder string) string {
	lines := []string{
		"DataDirectory \"" + filepath.Join(w.task.Folder, "data") + "\"",
		"SocksPort \"unix:" + filepath.Join(folder, "s") + "\"",
		"ControlSocket \"" + filepath.Join(folder, "c") + "\"",
		"ClientOnly 1", "AvoidDiskWrites 1", "SafeLogging 1", "Log err stderr", "DormantCanceledByStartup 1",
		"ReducedConnectionPadding 1", "__OwningControllerProcess " + strconv.Itoa(os.Getpid()),
		"UseBridges 1", "ClientTransportPlugin way socks5 " + w.doors.Addr().String(),
	}
	for _, b := range found {
		lines = append(lines, strings.TrimSpace(fmt.Sprintf("Bridge way %s %s", b.address, b.fingerprint))+" b="+word(b.line)+" s="+w.secret)
	}
	return strings.Join(lines, "\n") + "\n"
}

var bootstrap = regexp.MustCompile(`BOOTSTRAP PROGRESS=(\d+)`)

// run starts tor with these bridges and waits until its network is ready.
func (w *torWay) run(found []bridge) string {
	defer w.drop()
	w.mu.Lock()
	clear(w.bridges)
	for _, b := range found {
		w.bridges[word(b.line)] = b
	}
	w.mu.Unlock()
	old, _ := filepath.Glob(filepath.Join(w.task.Folder, "run-*"))
	for _, folder := range old {
		_ = os.RemoveAll(folder)
	}
	folder, err := os.MkdirTemp(w.task.Folder, "run-")
	if err != nil {
		return torBroken
	}
	settings, none := filepath.Join(folder, "torrc"), filepath.Join(folder, "none")
	if os.WriteFile(settings, []byte(w.torrc(found, folder)), 0o600) != nil || os.WriteFile(none, nil, 0o600) != nil {
		return torBroken
	}
	// exec.Command would ask the kernel whether the file may be run, with a call that ends a process on older Androids.
	child := &exec.Cmd{Path: w.task.Program, Args: []string{w.task.Program, "--defaults-torrc", none, "-f", settings},
		Dir: folder, Env: append(os.Environ(), "HOME="+folder), SysProcAttr: &syscall.SysProcAttr{Setpgid: true}}
	if child.Start() != nil {
		return torBroken
	}
	ended := make(chan struct{})
	go func() { _ = child.Wait(); close(ended) }()
	w.child, w.ended = child, ended
	control := w.connect(filepath.Join(folder, "c"), ended)
	if control == nil {
		w.stop()
		return torBroken
	}
	w.control = control
	why := w.follow(control, ended, found[0].kind)
	if why != "" {
		w.stop()
		return why
	}
	w.socket = filepath.Join(folder, "s")
	return ""
}

// stop ends the program. It also ends by itself together with this process, because it belongs to the control connection.
func (w *torWay) stop() {
	if w.control != nil {
		w.control.Close()
	}
	if w.child != nil {
		select {
		case <-w.ended:
		case <-time.After(2 * time.Second):
			_ = w.child.Process.Kill()
			<-w.ended
		}
	}
	w.control, w.child = nil, nil
}

func (w *torWay) connect(path string, ended <-chan struct{}) net.Conn {
	for until := time.Now().Add(torStart); time.Now().Before(until); {
		if conn, err := net.Dial("unix", path); err == nil {
			return conn
		}
		select {
		case <-ended:
			return nil
		case <-time.After(50 * time.Millisecond):
		}
	}
	return nil
}

// follow takes the program over and reads how far it is. An empty word means that pages can be asked for.
func (w *torWay) follow(control net.Conn, ended <-chan struct{}, kind string) string {
	if _, err := io.WriteString(control, "AUTHENTICATE\r\nTAKEOWNERSHIP\r\nSETEVENTS STATUS_CLIENT\r\nGETINFO status/bootstrap-phase\r\n"); err != nil {
		return torBroken
	}
	lines := make(chan string)
	go func() {
		defer close(lines)
		for text := bufio.NewScanner(control); text.Scan(); {
			lines <- text.Text()
		}
	}()
	// Whatever tor says later has to be read, or it would wait for this process.
	defer func() {
		go func() {
			for range lines {
			}
		}()
	}()
	best, stall, beat := -1, time.NewTimer(torStall), time.NewTicker(5*time.Second)
	defer stall.Stop()
	defer beat.Stop()
	clock := false
	for {
		select {
		case line, more := <-lines:
			if !more || strings.HasPrefix(line, "5") { // refused
				return torBroken
			}
			clock = clock || strings.Contains(line, "CLOCK_SKEW")
			found := bootstrap.FindStringSubmatch(line)
			if found == nil {
				break
			}
			if percent, _ := strconv.Atoi(found[1]); percent > best {
				best = percent
				stall.Reset(torStall)
				w.tell(10+best*9/10, kind)
			}
			if best >= 100 {
				return ""
			}
		case <-beat.C:
			w.tell(10+max(0, best)*9/10, kind) // the app ends a core that is silent
		case <-stall.C:
			return sure(clock, torClock, torStuck)
		case <-ended:
			return torBroken
		}
	}
}

// enter opens the way for a request. Its progress goes to the app, which ends a core that is silent.
func (r openRequest) enter(conn io.Writer, names *ordered) (*torWay, string) {
	ownNames(names)
	if r.Tor.Android >= 30 { // without cgo the library cannot find that out, and a call to a volunteer would find no interface
		anet.SetAndroidVersion(11)
	}
	bypass := &open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: append([]step{{}}, serverless[:3]...)}
	way, why := r.Tor.open(r.Country, via(bypass), func(percent int, kind string) { report{Now: -1, Tor: percent, By: kind}.send(conn) })
	if why == torNoBridge {
		why = r.why(names, why) // perhaps nothing at all passes here
	}
	if way != nil {
		nodeTimeout = max(nodeTimeout, torTimeout)
	}
	return way, why
}

// running finds the tor of the session, for a download that should not show this phone. Nil when there is none.
func (t *torTask) running() *gateway {
	if !t.valid() {
		return nil
	}
	places, _ := filepath.Glob(filepath.Join(t.Folder, "run-*", "s"))
	for _, path := range places {
		way := &gateway{passage{outbound.NewDirectWithOption(outbound.DirectOption{Name: gateOut}), path}}
		ctx, cancel := context.WithTimeout(context.Background(), time.Second)
		conn, err := way.enter(ctx)
		cancel()
		if err == nil {
			conn.Close()
			return way
		}
	}
	return nil
}
