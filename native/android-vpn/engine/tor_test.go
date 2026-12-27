// SPDX-License-Identifier: GPL-3.0-only
// The way through Tor on loopback: real bridges of obfs4 and WebTunnel, imitated services of the Tor Project, and an
// imitation of the program tor, which is this test itself. Nothing here leaves the computer.

package main

import (
	"bufio"
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"encoding/binary"

	"github.com/metacubex/mihomo/adapter/outbound"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/hub/executor"
	pt "gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/goptlib"
	"gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/lyrebird/transports/obfs4"
	"gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/snowflake/v2/common/amp"
	"gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/webtunnel/common/certiChainHashCalc"
	"golang.org/x/net/proxy"
)

const someone = "2B280B23E1107BB62ABFC40DDCC8824814F80A72"

// ---- The program ----

// imitateTor reads the configuration like tor, speaks its control protocol, goes through the transport to every bridge
// and then carries pages itself. PWB_TEST_TOR names what is wrong with it.
func imitateTor() {
	var data, socks, control, plugin string
	var bridges [][]string
	at := slices.Index(os.Args, "-f")
	file, err := os.ReadFile(os.Args[at+1])
	if err != nil {
		os.Exit(4)
	}
	for line := range strings.Lines(string(file)) {
		words := strings.Fields(strings.ReplaceAll(line, "\"", ""))
		switch words[0] {
		case "DataDirectory":
			data = words[1]
		case "SocksPort":
			socks = strings.TrimPrefix(words[1], "unix:")
		case "ControlSocket":
			control = words[1]
		case "ClientTransportPlugin":
			plugin = words[3]
		case "Bridge":
			bridges = append(bridges, words[1:])
		}
	}
	mode := os.Getenv("PWB_TEST_TOR")
	if info, err := os.Stat(data); err != nil || info.Mode().Perm() != 0o700 || mode == "broken" {
		os.Exit(5)
	}
	door, err := net.Listen("unix", socks)
	if err != nil {
		os.Exit(6)
	}
	desk, err := net.Listen("unix", control)
	if err != nil {
		os.Exit(7)
	}
	conn, err := desk.Accept()
	if err != nil {
		os.Exit(8)
	}
	go func() {
		for listener := pt.NewSocksListener(door); ; {
			conn, err := listener.AcceptSocks()
			if err != nil {
				return
			}
			go func() {
				defer conn.Close()
				_, port, _ := net.SplitHostPort(conn.Req.Target)
				far, err := net.Dial("tcp", "127.0.0.1:"+port) // every name leads to the page of the test
				if err != nil {
					conn.Reject()
					return
				}
				conn.Grant(nil)
				go func() { io.Copy(far, conn); far.Close() }()
				io.Copy(conn, far)
			}()
		}
	}()
	for commands := bufio.NewScanner(conn); commands.Scan(); {
		word, _, _ := strings.Cut(commands.Text(), " ")
		if word != "GETINFO" {
			fmt.Fprint(conn, "250 OK\r\n")
			continue
		}
		fmt.Fprint(conn, "250-status/bootstrap-phase=NOTICE BOOTSTRAP PROGRESS=0 TAG=starting\r\n250 OK\r\n")
		go func() {
			for _, line := range bridges {
				arguments := strings.Join(line[3:], ";")
				way, _ := proxy.SOCKS5("tcp", plugin, &proxy.Auth{User: arguments, Password: "\x00"}, nil)
				far, err := way.Dial("tcp", line[1])
				if err != nil {
					continue
				}
				reply := make([]byte, 5)
				if _, err = far.Write([]byte("hello")); err == nil {
					_, err = io.ReadFull(far, reply)
				}
				if err != nil || string(reply) != "hello" {
					continue
				}
				if mode == "clock" {
					fmt.Fprint(conn, "650 STATUS_CLIENT WARN CLOCK_SKEW SOURCE=CONSENSUS\r\n")
				}
				for _, percent := range []int{10, 50, 100} {
					if mode != "" && percent == 100 {
						break
					}
					fmt.Fprintf(conn, "650 STATUS_CLIENT NOTICE BOOTSTRAP PROGRESS=%d TAG=x\r\n", percent)
				}
				return
			}
		}()
	}
}

// ---- Bridges ----

func mirrored(conn net.Conn) { io.Copy(conn, conn); conn.Close() }

// obfsBridge is a real bridge of obfs4 that returns every byte.
func obfsBridge(t *testing.T) (line string, count *atomic.Int32) {
	factory, err := new(obfs4.Transport).ServerFactory(t.TempDir(), &pt.Args{})
	if err != nil {
		t.Fatal(err)
	}
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { l.Close() })
	count = new(atomic.Int32)
	go func() {
		for {
			raw, err := l.Accept()
			if err != nil {
				return
			}
			go func() {
				if conn, err := factory.WrapConn(raw); err == nil {
					count.Add(1)
					mirrored(conn)
				}
			}()
		}
	}()
	certificate, _ := factory.Args().Get("cert")
	return fmt.Sprintf("obfs4 %s %s cert=%s iat-mode=0", l.Addr(), someone, certificate), count
}

// webBridge is a page that switches over to the bridge for the one who knows its path.
func webBridge(t *testing.T) string {
	server := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/secret" || r.Header.Get("Upgrade") == "" {
			w.WriteHeader(http.StatusNotFound)
			return
		}
		conn, both, err := w.(http.Hijacker).Hijack()
		if err != nil {
			return
		}
		fmt.Fprint(both, "HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n")
		both.Flush()
		mirrored(conn)
	}))
	t.Cleanup(server.Close)
	hash := certiChainHashCalc.GenerateCertChainHash([][]byte{server.Certificate().Raw})
	return fmt.Sprintf("webtunnel [2001:db8::1]:443 %s url=%s/secret cert=%s ver=0.0.3", someone, server.URL, base64.StdEncoding.EncodeToString(hash))
}

func home(ctx context.Context, host string, port int) (net.Conn, error) {
	return new(net.Dialer).DialContext(ctx, "tcp", net.JoinHostPort(host, strconv.Itoa(port)))
}

func says(t *testing.T, conn net.Conn) {
	t.Helper()
	reply := make([]byte, 5)
	conn.Write([]byte("hello"))
	if _, err := io.ReadFull(conn, reply); err != nil || string(reply) != "hello" {
		t.Fatal(err, reply)
	}
}

func TestBridgeLines(t *testing.T) {
	obfs, _ := obfsBridge(t)
	good := []string{obfs, "Bridge " + obfs, webBridge(t),
		"snowflake 192.0.2.3:80 " + someone + " fingerprint=" + someone + " url=https://a.example/ fronts=b.example,c.example ice=stun:stun.example:3478 utls-imitate=hellorandomizedalpn",
		"meek_lite 192.0.2.20:80 url=https://a.example front=b.example"}
	for _, line := range good {
		if _, err := parseBridge(line); err != nil {
			t.Error(err, line)
		}
	}
	for name, line := range map[string]string{
		"empty": "", "no transport": "203.0.113.5:443 " + someone, "a name instead of an address": strings.Replace(obfs, "127.0.0.1", "a.example", 1),
		"another transport": "conjure 192.0.2.3:80 " + someone + " url=https://a.example/", "no key": "obfs4 127.0.0.1:1 " + someone + " iat-mode=0",
		"plain web": strings.Replace(good[2], "https:", "http:", 1), "a call without a meeting point": "snowflake 192.0.2.3:80 " + someone + " fingerprint=" + someone,
		"a proxy": good[3] + " proxy=socks5://127.0.0.1:9", "a queue": good[3] + " sqsqueue=https://a.example", "twice": good[4] + " url=https://c.example",
		"a login": "webtunnel [2001:db8::1]:443 " + someone + " url=https://x:y@a.example/z", "another key": strings.Replace(obfs, someone, "abc", 1),
		"letters": good[4] + " x=ы", "long": good[4] + " x=" + strings.Repeat("y", 5000),
	} {
		if _, err := parseBridge(line); err == nil {
			t.Error("accepted:", name)
		}
	}
	if list := parseBridges(append([]string{"nonsense", good[1]}, good...)); len(list) != 4 {
		t.Error(len(list), "bridges")
	}
	// What the app brings has to be readable, or the first press on a closed network finds nothing.
	var packed bridgeBook
	if err := json.Unmarshal(packedBridges, &packed); err != nil {
		t.Fatal(err)
	}
	kinds := map[string]int{}
	for _, line := range packed.Bridges {
		b, err := parseBridge(line)
		if err != nil {
			t.Error(err, line)
		}
		kinds[b.kind]++
	}
	if kinds[obfs4Name] < 4 || kinds[flake] < 2 || kinds[meek] < 1 || len(packed.Fronts) < 2 || packed.Broker == "" || packed.Cache == "" || len(packed.CacheFronts) == 0 {
		t.Error("the packed bridges are poor", kinds)
	}
	for _, front := range packed.Fronts {
		if _, err := parseBridge(meek + " 0.0.2.0:3 " + front); err != nil {
			t.Error(err, front)
		}
	}
}

const obfs4Name = obfs

func TestBridgesAnswer(t *testing.T) {
	line, _ := obfsBridge(t)
	for _, line := range []string{line, webBridge(t)} {
		b, err := parseBridge(line)
		if err != nil {
			t.Fatal(err)
		}
		conn, err := b.dial(t.Context(), home)
		if err != nil {
			t.Fatal(b.kind, err)
		}
		says(t, conn)
		conn.Close()
	}
	// Somebody else at the address of a bridge is no bridge: the key of obfs4 and the path of WebTunnel decide.
	other, _ := obfsBridge(t)
	wrong := strings.Join(append(strings.Fields(other)[:3], strings.Fields(line)[3:]...), " ")
	silent, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer silent.Close()
	for _, line := range []string{wrong, strings.Replace(webBridge(t), "/secret", "/other", 1), strings.Replace(line, strings.Fields(line)[1], silent.Addr().String(), 1)} {
		b, err := parseBridge(line)
		if err != nil {
			t.Fatal(err)
		}
		ctx, cancel := context.WithTimeout(t.Context(), time.Second)
		if conn, err := b.dial(ctx, home); err == nil {
			conn.Close()
			t.Error("a stranger passed for a bridge", b.kind)
		}
		cancel()
	}
}

func torOf(t *testing.T, task *torTask, country string) (*torWay, *[]int) {
	percents := &[]int{}
	w := &torWay{task: task, country: country, dial: home, tell: func(percent int, _ string) { *percents = append(*percents, percent) }, secret: "x",
		bridges: map[string]bridge{}, ready: map[string]net.Conn{}}
	t.Cleanup(w.drop)
	return w, percents
}

// deaf takes connections and says nothing.
func deaf(t *testing.T, line string) string {
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { l.Close() })
	return strings.Replace(line, strings.Fields(line)[1], l.Addr().String(), 1)
}

func TestSearchFindsBridges(t *testing.T) {
	swap(t, &bridgeTurn, 20*time.Millisecond)
	swap(t, &bridgeRest, 300*time.Millisecond)
	swap(t, &bridgeTime, 2*time.Second)
	swap(t, &volunteers, 500*time.Millisecond)
	first, _ := obfsBridge(t)
	second, visits := obfsBridge(t)
	var calls atomic.Int32
	meeting := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { calls.Add(1); w.WriteHeader(http.StatusNotFound) }))
	defer meeting.Close()
	volunteer := "snowflake 192.0.2.3:80 " + someone + " fingerprint=" + someone + " url=" + meeting.URL + "/"
	task := &torTask{Program: "/x", Folder: t.TempDir(), Own: []string{deaf(t, first)}}
	book = bridgeBook{Bridges: []string{volunteer, deaf(t, first), first, second}}
	defer func() { book = bridgeBook{} }()
	w, _ := torOf(t, task, "XX")
	began := time.Now()
	found := w.search(nil)
	if len(found) != 2 || time.Since(began) > 2*time.Second || calls.Load() != 0 {
		t.Fatal(len(found), time.Since(began), calls.Load())
	}
	// The connection of the search serves the first request of tor. A bridge that has failed there is left out.
	if len(w.ready) != 2 {
		t.Fatal("the connections were thrown away")
	}
	w.drop()
	if left := w.search([]string{found[0].line}); len(left) != 1 || left[0].line == found[0].line {
		t.Fatal(left)
	}
	// What has worked goes before everything that came with the app, a volunteer too.
	w.remember(found[1:])
	if list, lead := w.lines(task.recall(), nil); lead != 2 || list[1].line != found[1].line {
		t.Fatal(lead, list)
	}
	k := task.recall()
	k.Worked = append([]string{volunteer}, k.Worked...)
	if list, lead := w.lines(k, nil); lead != 3 || len(list) != 5 {
		t.Fatal(lead, len(list))
	} else if early, late := queue(list, lead); early[1].kind != flake || len(late) != 0 {
		t.Fatal(early, late)
	}
	if visits.Load() == 0 {
		t.Fatal("the second bridge was not asked")
	}
	// A network that swallows every known bridge: they hold all places, and a volunteer is asked all the same.
	door, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer door.Close()
	came := make(chan time.Time, 9)
	go func() {
		for {
			conn, err := door.Accept()
			if err != nil {
				return
			}
			defer conn.Close()
			came <- time.Now()
		}
	}()
	book.Bridges = []string{strings.Replace(volunteer, meeting.URL, "https://"+door.Addr().String(), 1)}
	for range together + 1 {
		book.Bridges = append(book.Bridges, deaf(t, first))
	}
	crowd, _ := torOf(t, &torTask{Program: "/x", Folder: t.TempDir()}, "XX")
	began = time.Now()
	go crowd.search(nil)
	select {
	case at := <-came:
		if wait := at.Sub(began); wait < volunteers || wait > 1500*time.Millisecond {
			t.Fatal("the volunteer was asked after", wait)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("the volunteer has waited for the dead ones")
	}
	// Nobody answers.
	book.Bridges = nil
	silent, _ := torOf(t, &torTask{Program: "/x", Folder: t.TempDir(), Own: []string{deaf(t, first)}}, "")
	swap(t, &bridgeTime, 300*time.Millisecond)
	if began = time.Now(); len(silent.search(nil)) != 0 || time.Since(began) > 2*time.Second {
		t.Fatal(time.Since(began))
	}
}

// ---- Services behind another name ----

// fronts is a delivery network on loopback: it shows a certificate for the front and reads the real name inside.
func fronts(t *testing.T, serve http.HandlerFunc, two bool) (address string, dial dialing, names *[]string) {
	names = &[]string{}
	var mu sync.Mutex
	server := httptest.NewUnstartedServer(serve)
	server.EnableHTTP2 = two
	server.TLS = &tls.Config{GetConfigForClient: func(hello *tls.ClientHelloInfo) (*tls.Config, error) {
		mu.Lock()
		defer mu.Unlock()
		*names = append(*names, hello.ServerName)
		return nil, nil
	}}
	server.StartTLS()
	t.Cleanup(server.Close)
	if testRoots == nil {
		swap(t, &testRoots, x509.NewCertPool())
	}
	testRoots.AddCert(server.Certificate())
	place := server.Listener.Addr().(*net.TCPAddr)
	return server.URL, func(ctx context.Context, _ string, _ int) (net.Conn, error) {
		return home(ctx, "127.0.0.1", place.Port)
	}, names
}

func TestMaskedRequests(t *testing.T) {
	for turn := range 40 { // every greeting is another one
		two := turn%2 > 0
		_, dial, names := fronts(t, func(w http.ResponseWriter, r *http.Request) {
			body, _ := io.ReadAll(r.Body)
			fmt.Fprint(w, r.Host, " ", r.URL.Path, " ", string(body))
		}, two)
		request, _ := http.NewRequestWithContext(t.Context(), http.MethodPost, "https://hidden.invalid/client", strings.NewReader("offer"))
		response, err := masked(request, "example.com", dial) // a name in the certificate of httptest
		if err != nil {
			t.Fatal(two, err)
		}
		body, _ := io.ReadAll(response.Body)
		response.Body.Close()
		if string(body) != "hidden.invalid /client offer" || slices.Contains(*names, "hidden.invalid") || !slices.Contains(*names, "example.com") {
			t.Fatal(two, string(body), *names)
		}
		if _, err = masked(request, "other.invalid", dial); err == nil {
			t.Fatal("a certificate of another name passed")
		}
	}
}

func TestMeetingPointOfVolunteers(t *testing.T) {
	var direct, cached atomic.Int32
	_, dial, _ := fronts(t, func(w http.ResponseWriter, r *http.Request) {
		if r.Method == http.MethodPost && r.Host == "broker.invalid" {
			if direct.Add(1) == 1 {
				body, _ := io.ReadAll(r.Body)
				fmt.Fprint(w, "answer to ", string(body))
			} else {
				w.WriteHeader(http.StatusForbidden)
			}
			return
		}
		if _, message, found := strings.Cut(r.URL.Path, "/amp/client/"); found && strings.HasSuffix(r.Host, ".cache.invalid") {
			cached.Add(1)
			offer, _ := amp.DecodePath(message)
			armor, _ := amp.NewArmorEncoder(w)
			fmt.Fprint(armor, "page for ", string(offer))
			armor.Close()
			return
		}
		w.WriteHeader(http.StatusNotFound)
	}, true)
	book = bridgeBook{Broker: "https://broker.invalid/", Cache: "https://cache.invalid/", CacheFronts: []string{"example.com"}}
	defer func() { book = bridgeBook{} }()
	b := &broker{url: "https://broker.invalid/", fronts: []string{"example.com"}, dial: dial}
	for want, counts := range map[string][2]int32{"answer to one": {1, 0}} {
		if answer, err := b.Exchange([]byte("one")); err != nil || string(answer) != want || direct.Load() != counts[0] || cached.Load() != counts[1] {
			t.Fatal(err, string(answer), direct.Load(), cached.Load())
		}
	}
	// The usual road is closed now. The cache of pages goes on, and it is the first one from then on.
	for range 2 {
		if answer, err := b.Exchange([]byte("two")); err != nil || string(answer) != "page for two" {
			t.Fatal(err, string(answer))
		}
	}
	if direct.Load() != 2 || cached.Load() != 2 {
		t.Fatal(direct.Load(), cached.Load())
	}
}

// meekServer carries bytes in web requests to another server, as the one of the Tor Project does.
func meekServer(t *testing.T, target string) *httptest.Server {
	var mu sync.Mutex
	sessions := map[string]net.Conn{}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		defer mu.Unlock()
		id := r.Header.Get("X-Session-Id")
		if sessions[id] == nil {
			conn, err := net.Dial("tcp", target)
			if err != nil {
				return
			}
			sessions[id] = conn
		}
		io.Copy(sessions[id], r.Body)
		sessions[id].SetReadDeadline(time.Now().Add(50 * time.Millisecond))
		part := make([]byte, 60_000)
		n, _ := sessions[id].Read(part)
		w.Write(part[:n])
	}))
	t.Cleanup(server.Close)
	return server
}

func TestTorProjectNamesBridges(t *testing.T) {
	line, _ := obfsBridge(t)
	var questions []string
	service := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		questions = append(questions, r.URL.Path+" "+string(body))
		if strings.Contains(string(body), "zz") {
			fmt.Fprint(w, `{"errors":[{"code":406,"detail":"unknown country"}]}`)
			return
		}
		json.NewEncoder(w).Encode(map[string]any{"country": "xx", "settings": []any{
			map[string]any{"bridges": map[string]any{"type": "newer", "source": "bridgedb", "bridge_strings": []string{"newer 192.0.2.1:1 " + someone}}},
			map[string]any{"bridges": map[string]any{"type": "obfs4", "source": "bridgedb", "bridge_strings": []string{line}}}}})
	}))
	defer service.Close()
	if testRoots == nil {
		swap(t, &testRoots, x509.NewCertPool())
	}
	testRoots.AddCert(service.Certificate())
	address, _ := url.Parse(service.URL)
	book = bridgeBook{Service: service.URL + "/moat/"}
	defer func() { book = bridgeBook{} }()
	server := meekServer(t, address.Host)
	carrier := bridge{kind: meek, address: "0.0.2.0:3", args: pt.Args{}}
	carrier.args.Add("url", server.URL)
	lines, err := ask(t.Context(), carrier, "settings", map[string]any{"country": "xx"}, home)
	if err != nil {
		t.Fatal(err)
	}
	if list := parseBridges(lines); len(list) != 1 || list[0].line != line {
		t.Fatal(lines)
	}
	if lines, err = ask(t.Context(), carrier, "settings", map[string]any{"country": "zz"}, home); err != nil || len(lines) != 0 {
		t.Fatal(lines, err)
	}
	if len(questions) != 2 || questions[0] != `/moat/settings {"country":"xx"}` {
		t.Fatal(questions)
	}
}

func TestNamesForLibraries(t *testing.T) {
	before := net.DefaultResolver
	defer func() { net.DefaultResolver = before }()
	ownNames(fixed{"stun.example": "192.0.2.7"})
	if found, err := net.ResolveUDPAddr("udp4", "stun.example:3478"); err != nil || found.String() != "192.0.2.7:3478" {
		t.Fatal(found, err)
	}
	if _, err := net.LookupHost("nobody.example"); err == nil {
		t.Fatal("a name that does not exist was found")
	}
}

// ---- The whole way ----

// shortFolder is a short folder: a socket of the system has room for a hundred letters.
func shortFolder(t *testing.T) string {
	folder, err := os.MkdirTemp("/tmp", "pwt")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { os.RemoveAll(folder) })
	return folder
}

func program(t *testing.T) string {
	path, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	return path
}

// The app asks for a check through a child process, as on the phone.
func TestCheckThroughTor(t *testing.T) {
	page := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.WriteHeader(204) }))
	defer page.Close()
	line, visits := obfsBridge(t)
	run := func(task torTask, mode string) frames {
		l, err := net.ListenUnix("unix", &net.UnixAddr{Name: filepath.Join(shortFolder(t), "s"), Net: "unix"})
		if err != nil {
			t.Fatal(err)
		}
		defer l.Close()
		child := exec.Command(program(t))
		child.Env = append(os.Environ(), "PWB_TEST_ENGINE="+l.Addr().String(), "PWB_TEST_URL="+strings.Replace(page.URL, "127.0.0.1", "page.invalid", 1)+"/", "PWB_TEST_TOR="+mode)
		child.Dir = t.TempDir()
		if err := child.Start(); err != nil {
			t.Fatal(err)
		}
		defer child.Wait()
		defer child.Process.Kill()
		l.SetDeadline(time.Now().Add(20 * time.Second))
		conn, err := l.AcceptUnix()
		if err != nil {
			t.Fatal(err)
		}
		defer conn.Close()
		conn.SetDeadline(time.Now().Add(40 * time.Second))
		body, _ := json.Marshal(openRequest{Nodes: []map[string]any{{"type": kindTor}}, Pick: -1, Tor: &task})
		conn.Write([]byte{4})
		conn.Write(append(binary.BigEndian.AppendUint32(nil, uint32(len(body))), body...))
		return follow(t, conn, func() { conn.Write([]byte{'B'}) })
	}
	folder := shortFolder(t)
	f := run(torTask{Program: program(t), Folder: folder, Own: []string{line}}, "")
	if f.result != '+' || len(f.reports) < 3 {
		t.Fatal(f)
	}
	last, best := f.reports[len(f.reports)-1], 0
	for _, r := range f.reports {
		if r.Tor < best && r.Tor > 0 {
			t.Fatal("the percentage goes back", f.reports)
		}
		best = max(best, r.Tor)
	}
	if last.Now != 0 || len(last.Rows) != 1 || last.Rows[0][1] <= 0 || best != 100 || f.reports[len(f.reports)-2].By != obfs4Name {
		t.Fatal(f.reports)
	}
	if visits.Load() != 1 {
		t.Fatal("the connection of the search was not used by tor", visits.Load())
	}
	if k := (&torTask{Folder: folder}).recall(); len(k.Worked) != 1 || k.Worked[0] != line {
		t.Fatal(k)
	}
	for mode, why := range map[string]string{"broken": torBroken} {
		if f = run(torTask{Program: program(t), Folder: shortFolder(t), Own: []string{line}}, mode); f.result != '!' || f.reports[len(f.reports)-1].Why != why {
			t.Fatal(mode, f)
		}
	}
	if f = run(torTask{Program: "/nowhere/libtor.so", Folder: shortFolder(t), Own: []string{line}}, ""); f.result != '!' || f.reports[len(f.reports)-1].Why != torBroken {
		t.Fatal(f)
	}
}

func TestTorStopsHalfway(t *testing.T) {
	swap(t, &torStall, 400*time.Millisecond)
	swap(t, &bridgeTurn, 10*time.Millisecond)
	swap(t, &bridgeRest, 50*time.Millisecond)
	first, one := obfsBridge(t)
	second, two := obfsBridge(t)
	for mode, want := range map[string]string{"stuck": torStuck, "clock": torClock} {
		t.Setenv("PWB_TEST_TOR", mode)
		task := &torTask{Program: program(t), Folder: shortFolder(t), Own: []string{first}}
		book = bridgeBook{Bridges: []string{second}}
		one.Store(0)
		two.Store(0)
		w, why := task.open("", home, func(int, string) {})
		book = bridgeBook{}
		if w != nil || why != want {
			t.Fatal(mode, why)
		}
		if one.Load() == 0 {
			t.Fatal("not tried")
		}
	}
}

// Other apps see an open port of home, and it is of no use to them.
func TestDoorOfTheTransportIsShut(t *testing.T) {
	line, visits := obfsBridge(t)
	w, _ := torOf(t, &torTask{Folder: t.TempDir()}, "")
	if !w.listen() {
		t.Fatal("no door")
	}
	defer w.close()
	b, _ := parseBridge(line)
	w.bridges[word(line)] = b
	// A stranger guessing a public bridge name must not consume its live connection.
	warm, remote := net.Pipe()
	defer warm.Close()
	defer remote.Close()
	w.ready[b.line] = warm
	for name, auth := range map[string]*proxy.Auth{"nobody": nil, "without the secret": {User: "b=" + word(line), Password: "\x00"}, "a wrong one": {User: "b=" + word(line) + ";s=y", Password: "\x00"},
		"another place": {User: "b=other;s=x", Password: "\x00"}} {
		dialer, _ := proxy.SOCKS5("tcp", w.doors.Addr().String(), auth, nil)
		if conn, err := dialer.Dial("tcp", b.address); err == nil {
			conn.Close()
			t.Error("came in:", name)
		}
	}
	if visits.Load() != 0 {
		t.Fatal("a bridge was called for a stranger")
	}
	w.mu.Lock()
	kept := w.ready[b.line] == warm
	delete(w.ready, b.line)
	w.mu.Unlock()
	if !kept {
		t.Fatal("a rejected client consumed a prepared bridge")
	}
	dialer, _ := proxy.SOCKS5("tcp", w.doors.Addr().String(), &proxy.Auth{User: "b=" + word(line) + ";s=x", Password: "\x00"}, nil)
	conn, err := dialer.Dial("tcp", b.address)
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	says(t, conn)
}

// A session: names and pages of apps go into the socket of tor, and the core has no other way for them.
func TestCoreThroughTor(t *testing.T) {
	page := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { fmt.Fprint(w, "page of ", r.Host) }))
	defer page.Close()
	line, _ := obfsBridge(t)
	task := &torTask{Program: program(t), Folder: shortFolder(t), Own: []string{line}}
	w, why := task.open("", home, func(int, string) {})
	if w == nil {
		t.Fatal(why)
	}
	r := openRequest{Nodes: []map[string]any{{"type": kindTor}}, Pick: 0, Everything: true, Tor: task}
	r.gate = &gateway{passage{outbound.NewDirectWithOption(outbound.DirectOption{Name: gateOut}), w.socket}}
	nodes, proxies, refused := r.prepare(-1)
	if len(nodes) != 1 || len(proxies) != 1 || len(refused) != 0 {
		t.Fatal(nodes, refused)
	}
	if delay, err := proxies[0].URLTest(t.Context(), strings.Replace(page.URL, "127.0.0.1", "page.invalid", 1), nil); err != nil {
		t.Fatal(delay, err)
	}
	cfg, err := r.config(checkOnly, []map[string]any{nodes[0]})
	if err != nil {
		t.Fatal(err)
	}
	t.Chdir(t.TempDir())
	C.SetHomeDir(".")
	defer func() {
		quiet, _ := openRequest{}.config(checkOnly, nil)
		executor.ApplyConfig(quiet, true)
	}()
	cfg.General.MixedPort, cfg.General.BindAddress = freePort(t), "127.0.0.1"
	stub := fixed{}
	swap(t, &testURL, strings.Replace(page.URL, "127.0.0.1", "page.invalid", 1))
	r.begin(cfg, stub, stub)
	client := http.Client{Timeout: 10 * time.Second, Transport: &http.Transport{DisableKeepAlives: true,
		Proxy: http.ProxyURL(&url.URL{Scheme: "http", Host: fmt.Sprintf("127.0.0.1:%d", cfg.General.MixedPort)})}}
	get := func() (string, error) {
		reply, err := client.Get(strings.Replace(page.URL, "127.0.0.1", "page.invalid", 1))
		if err != nil {
			return "", err
		}
		defer reply.Body.Close()
		body, _ := io.ReadAll(reply.Body)
		return string(body), nil
	}
	if body, err := get(); err != nil || !strings.HasPrefix(body, "page of page.invalid") {
		t.Fatal(body, err)
	}
	// A download of the app beside the session uses the same tor.
	task.Own = nil
	beside := openRequest{Nodes: []map[string]any{{"type": kindTor}}, gate: task.running()}
	if beside.gate == nil || trip(beside.liveNode(), strings.Replace(page.URL, "127.0.0.1", "page.invalid", 1), 5*time.Second, false) <= 0 {
		t.Fatal("the running tor was not found")
	}
	// Without tor nothing opens. Traffic must not look for another way.
	w.close()
	if task.running() != nil {
		t.Fatal("a socket without tor passed for a way")
	}
	if body, err := get(); err == nil && strings.HasPrefix(body, "page") {
		t.Fatal("a page came past Tor", body)
	}
	if left, _ := filepath.Glob(filepath.Join(task.Folder, "run-*")); len(left) != 1 {
		t.Fatal(left)
	}
}

// The only test that leaves the computer, and only when somebody asks for it: PWB_REAL_TOR names a program tor, and
// PWB_REAL_BRIDGES one of obfs4, snowflake, cache, meek_lite, webtunnel or settings. It calls public bridges of the Tor Project.
func TestRealNetwork(t *testing.T) {
	path, kind := os.Getenv("PWB_REAL_TOR"), os.Getenv("PWB_REAL_BRIDGES")
	if path == "" {
		t.Skip("not asked for")
	}
	if err := json.Unmarshal(packedBridges, &book); err != nil {
		t.Fatal(err)
	}
	defer func() { book = bridgeBook{} }()
	if kind == "cache" { // the meeting point of the volunteers through a cache of pages only
		kind = flake
		for i, line := range book.Bridges {
			book.Bridges[i] = regexp.MustCompile(`fronts=\S+`).ReplaceAllString(line, "fronts=nobody.invalid")
		}
	}
	if kind == obfs4Name || kind == flake || kind == meek {
		book.Bridges = slices.DeleteFunc(book.Bridges, func(line string) bool { return !strings.HasPrefix(line, kind) })
	} else {
		book.Bridges = nil
	}
	r := openRequest{Nodes: []map[string]any{{"type": kindTor}}, Pick: -1, Country: os.Getenv("PWB_REAL_COUNTRY")}
	names, _ := r.install()
	ownNames(names)
	bypass := via(&open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: []step{{}}})
	if kind == web || kind == "settings" {
		began := time.Now()
		list, err := settings(t.Context(), r.Country, bypass)
		t.Log("the Tor Project has answered after", time.Since(began), err)
		for _, b := range list {
			t.Log(b.kind)
			if kind == "settings" || b.kind == web {
				book.Bridges = append(book.Bridges, b.line)
			}
		}
	}
	folder := os.Getenv("PWB_REAL_FOLDER")
	if folder == "" {
		folder = shortFolder(t)
	}
	r.Tor = &torTask{Program: path, Folder: folder, Own: []string{}}
	for range 2 {
		began := time.Now()
		way, why := r.Tor.open(r.Country, bypass, func(percent int, kind string) { t.Log(time.Since(began).Round(100*time.Millisecond), percent, kind) })
		if way == nil {
			t.Fatal(why, time.Since(began))
		}
		nodeTimeout = torTimeout
		r.gate = &gateway{passage{outbound.NewDirectWithOption(outbound.DirectOption{Name: gateOut}), way.socket}}
		_, proxies, _ := r.prepare(-1)
		delay, err := proxies[0].URLTest(t.Context(), testURL, nil)
		t.Log("ready after", time.Since(began), "a page in", delay, "ms", err)
		began = time.Now()
		t.Log("whole page", trip(via(proxies[0]), "https://check.torproject.org/", nodeTimeout, true), "ms", time.Since(began))
		traceURL = "https://1.1.1.1/cdn-cgi/trace"
		if seen := seen(via(proxies[0])); seen != nil {
			t.Log("sites see the country", seen.Country)
		}
		traceURL = ""
		way.close()
	}
}
