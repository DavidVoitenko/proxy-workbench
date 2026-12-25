// SPDX-License-Identifier: GPL-3.0-only
// The search for proxies against proxies and lists on loopback. TestProxiesOfToday asks the real lists and runs only by hand.

package main

import (
	"bytes"
	"context"
	"crypto/x509"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"os"
	"slices"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/metacubex/mihomo/component/ca"
	"github.com/metacubex/mihomo/transport/socks5"
)

func TestOffersOfLists(t *testing.T) {
	for name, tc := range map[string]struct{ body, kind, want string }{
		"lines":              {"203.0.113.1:80\n203.0.113.2:8080\r\n\n", "http", "http 203.0.113.1:80, http 203.0.113.2:8080"},
		"schemes and notes":  {"# 30 proxies\nsocks5://203.0.113.1:1080   12-23 [x]\nhttps://203.0.113.2:443\nsocks4://203.0.113.3:1080\n", "", "socks5 203.0.113.1:1080, http 203.0.113.2:443"},
		"a hidden part":      {"socks5://95.79.X.98:1080\n1.2.3.X:80\n", "", ""},
		"a country behind":   {"203.0.113.1:999:Argentina\n203.0.113.2:80:Hong Kong\n", "http", "http 203.0.113.1:999, http 203.0.113.2:80"},
		"several in a line":  {"203.0.113.1:80,203.0.113.2:81 203.0.113.3:82", "", " 203.0.113.1:80,  203.0.113.2:81,  203.0.113.3:82"},
		"a page":             {"<!DOCTYPE html>\n<td id='a'>203.0.113.1:8080</td><td>203.0.113.2:3128</td>", "", " 203.0.113.1:8080,  203.0.113.2:3128"},
		"logins":             {"http://a:b@203.0.113.1:80\n203.0.113.2:80:user:pass\n203.0.113.3:80@user:pass\n", "http", ""},
		"near and wrong":     {"127.0.0.1:80\n10.0.0.1:80\n192.168.1.1:80\n300.1.1.1:80\n203.0.113.1:0\n203.0.113.1:70000\n0.0.0.0:80\n1.203.0.113.1:80\n", "http", ""},
		"records":            {`{"data":[{"ip":"203.0.113.1","port":1080,"country_code":"DE","protocols":["SOCKS5"]},{"host":"203.0.113.2","port":"80","country":"Canada","protocol":"HTTP"},{"ip":"203.0.113.3","port":1,"protocol":"socks4"}]}`, "", "socks5 203.0.113.1:1080 DE, http 203.0.113.2:80"},
		"records with lines": {`[{"proxy" : "203.0.113.1:1972", "protocol" : "http", "country" : "LY"},{"proxy":"socks5://203.0.113.2:1"}]`, "", "http 203.0.113.1:1972 LY, socks5 203.0.113.2:1"},
		"kinds as names":     {`{"http":["203.0.113.1:80"],"socks4":["203.0.113.2:80"],"socks5":["203.0.113.3:80"]}`, "http", "http 203.0.113.1:80, socks5 203.0.113.3:80"},
		"nothing":            {"", "http", ""},
		"a cut document":     {`{"data":[{"ip":"203.0.113.1","po`, "", ""},
	} {
		rows := []string{}
		for _, row := range offersIn([]byte(tc.body), tc.kind) {
			rows = append(rows, strings.TrimRight(fmt.Sprint(row.kind, " ", row.at, " ", row.country), " "))
		}
		slices.SortFunc(rows, func(a, b string) int {
			return strings.Compare(a[strings.Index(a, "203."):], b[strings.Index(b, "203."):])
		})
		if got := strings.Join(rows, ", "); got != tc.want {
			t.Errorf("%s: %q instead of %q", name, got, tc.want)
		}
	}
}

func at(text string) netip.AddrPort { return netip.MustParseAddrPort(text) }

func TestWhoIsAskedFirst(t *testing.T) {
	s := newStock("DE", "")
	s.add(0, []offer{{at("203.0.113.1:80"), "http", ""}, {at("203.0.113.1:81"), "http", ""}, {at("203.0.113.2:80"), "http", "FR"}, {at("203.0.113.1:80"), "http", ""}})
	s.add(1, []offer{{at("203.0.113.3:80"), "socks5", ""}, {at("203.0.113.4:80"), "http", "DE"}, {at("203.0.113.2:80"), "http", "FR"}})
	s.add(2, []offer{{at("203.0.113.3:80"), "http", ""}})
	order := []string{}
	for item, _ := s.next(); item != nil; item, _ = s.next() {
		order = append(order, fmt.Sprint(item.at, item.kinds, item.lists))
	}
	// The country, then two lists, then one, the second port of an address, and at last another country in spite of its two lists.
	want := "203.0.113.4:80 [http] 1 203.0.113.3:80 [socks5 http] 2 203.0.113.1:80 [http] 1 203.0.113.1:81 [http] 1 203.0.113.2:80 [http] 2"
	if got := strings.Join(order, " "); got != want {
		t.Fatal(got)
	}
	// An address whose ports are silent does not take the time of the others.
	s = newStock("", "socks5")
	s.add(0, []offer{{at("203.0.113.1:1"), "", ""}, {at("203.0.113.1:2"), "", ""}, {at("203.0.113.1:3"), "", ""}, {at("203.0.113.1:4"), "", ""},
		{at("203.0.113.2:1"), "http", ""}})
	asked := 0
	for item, _ := s.next(); item != nil; item, _ = s.next() {
		s.done(item, false, false)
		asked++
	}
	if all, checked := s.counts(); asked != deadPorts || all != 4 || checked != 4 {
		t.Fatal(asked, all, checked)
	}
}

// crowd stands for the internet: every address leads to one site on loopback, and the port says how a proxy behaves.
type crowd struct {
	site, stranger string
	now, most, all atomic.Int32
	mu             sync.Mutex
	visits         map[string]int
	ways           map[string]string // the connection that the site sees: which proxy it comes from
	delay          time.Duration
	certificate    *x509.Certificate // of the site
}

const (
	nobody    = 80 // and every other port that is not named here
	webProxy  = 101
	once      = 102 // works for one page and not for the second
	declining = 103
	forging   = 104 // answers with a certificate of its own
	picky     = 105 // the same, but only for a site that is not the test page
	sockProxy = 201
)

func (c *crowd) dial(ctx context.Context, host string, port int) (net.Conn, error) {
	c.all.Add(1)
	now := c.now.Add(1)
	for most := c.most.Load(); now > most && !c.most.CompareAndSwap(most, now); most = c.most.Load() {
	}
	gone := sync.OnceFunc(func() { c.now.Add(-1) })
	select {
	case <-time.After(c.delay):
	case <-ctx.Done():
		gone()
		return nil, ctx.Err()
	}
	if port == nobody {
		gone()
		return nil, io.ErrClosedPipe
	}
	near, far := net.Pipe()
	go c.serve(far, host, port)
	return &held{near, gone}, nil
}

func (c *crowd) serve(conn net.Conn, host string, port int) {
	defer conn.Close()
	c.mu.Lock()
	c.visits[host]++
	visit := c.visits[host]
	c.mu.Unlock()
	one := make([]byte, 1)
	if _, err := io.ReadFull(conn, one); err != nil || (one[0] == 5) != (port == sockProxy) {
		return
	}
	if port == sockProxy {
		io.ReadFull(conn, make([]byte, 2))
		conn.Write([]byte{5, 0})
		io.ReadFull(conn, make([]byte, 3))
		if _, err := socks5.ReadAddr0(conn); err != nil {
			return
		}
		conn.Write([]byte{5, 0, 0, 1, 0, 0, 0, 0, 0, 1})
	} else {
		head := one
		for ; !bytes.HasSuffix(head, []byte("\r\n\r\n")); head = append(head, one[0]) {
			if one = make([]byte, 1); !read(conn, one) {
				return
			}
		}
		if port == picky && bytes.HasPrefix(head, []byte("CONNECT other.example.com:")) {
			port = forging
		}
		if port == declining {
			io.WriteString(conn, "HTTP/1.1 403 Forbidden\r\n\r\n")
			return
		}
		io.WriteString(conn, "HTTP/1.1 200 Connection established\r\nVia: x\r\n\r\n")
	}
	target := c.site
	if port == forging {
		target = c.stranger
	}
	if port == once && visit > 1 {
		return
	}
	site, err := net.Dial("tcp", target)
	if err != nil {
		return
	}
	c.mu.Lock()
	c.ways[site.LocalAddr().String()] = host
	c.mu.Unlock()
	go func() { io.Copy(site, conn); site.Close() }()
	io.Copy(conn, site)
}

func read(conn net.Conn, into []byte) bool { _, err := io.ReadFull(conn, into); return err == nil }

// world has a site, lists with these texts and proxies of all kinds.
func world(t *testing.T, lists ...string) (*crowd, *proxyTask) {
	c := &crowd{visits: map[string]int{}, ways: map[string]string{}}
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		c.mu.Lock()
		from := c.ways[r.RemoteAddr]
		c.mu.Unlock()
		var number int
		if fmt.Sscanf(r.URL.Path, "/list/%d", &number); number > 0 {
			io.WriteString(w, lists[number-1])
		} else if r.URL.Path == "/trace" {
			// Addresses that end with an even number stand in one country, the others in another one.
			ip := netip.MustParseAddr(from)
			fmt.Fprintf(w, "ip=%s\nloc=%s\nwarp=off\n", from, []string{"NL", "JP"}[ip.As4()[3]%2])
		} else {
			w.WriteHeader(http.StatusNoContent) // also for /closed
		}
	}))
	server.Config.ErrorLog = log.New(io.Discard, "", 0) // a search that ends leaves greetings behind
	server.StartTLS()
	t.Cleanup(func() { server.CloseClientConnections(); server.Close() })
	roots := x509.NewCertPool()
	roots.AddCert(server.Certificate())
	c.certificate = server.Certificate()
	swap(t, &testRoots, roots)
	swap(t, &testURL, "https://example.com/generate_204")
	swap(t, &traceURL, "https://example.com/trace")
	swap(t, &proxyTrace, "https://example.com/closed") // some networks close one of the two
	swap(t, &proxySites, []string{"example.com", "other.example.com"})
	swap(t, &proxyPause, 20*time.Millisecond)
	swap(t, &proxyTime, time.Second)
	c.site = server.Listener.Addr().String()
	c.stranger, _ = secureServer(t)
	task := &proxyTask{Want: proxyMost, Wait: 60}
	for at := range lists {
		task.Lists = append(task.Lists, proxyList{[]string{fmt.Sprintf("https://%s/list/%d", c.site, at+1)}, "http"})
	}
	if !task.valid() {
		t.Fatal("the task")
	}
	return c, task
}

// told reads what the page would get.
func told(t *testing.T, sent *bytes.Buffer) (found []proxyFound, dead []string, last proxyNews) {
	for sent.Len() > 0 {
		head := sent.Next(5)
		if head[0] != 'P' {
			t.Fatal("another frame", head)
		}
		last = proxyNews{}
		if err := json.Unmarshal(sent.Next(int(binary.BigEndian.Uint32(head[1:]))), &last); err != nil {
			t.Fatal(err)
		}
		found, dead = append(found, last.Found...), append(dead, last.Dead...)
	}
	return
}

func TestOnlyProxiesThatOpenTwoPages(t *testing.T) {
	c, task := world(t, "203.0.113.1:101\n203.0.113.2:102\n203.0.113.3:103\n203.0.113.4:104\n203.0.113.5:80\n203.0.113.8:105\n",
		"socks5://203.0.113.6:201\nhttp://203.0.113.7:201\n203.0.113.1:101\n")
	sent := &bytes.Buffer{}
	end := task.search(context.Background(), openRequest{}, c.dial, sent).(proxyEnd)
	found, dead, last := told(t, sent)
	rows := []string{}
	for _, row := range found {
		if row.Ms < 1 {
			t.Error("without a time", row)
		}
		rows = append(rows, fmt.Sprint(row.Kind, " ", row.Address, " ", row.Country, " ", row.Exit))
	}
	slices.Sort(rows)
	// The last one was named as HTTP, and only the proxy itself knows better.
	if want := "[http 203.0.113.1:101 JP 203.0.113.1 socks5 203.0.113.6:201 NL 203.0.113.6 socks5 203.0.113.7:201 JP 203.0.113.7]"; fmt.Sprint(rows) != want {
		t.Fatal(rows)
	}
	if end != (proxyEnd{2, 3, "all"}) || last.Addresses != 8 || last.Checked != 8 || last.Lists != 2 {
		t.Fatal(end, last)
	}
	// The one with port 105 opens the test pages truly and forges another site.
	if !slices.Contains(dead, "203.0.113.4:104") || !slices.Contains(dead, "203.0.113.8:105") || len(dead) != 5 {
		t.Fatal("not told about the silent ones", dead)
	}
	// "Find more" leaves out all of them.
	before := c.all.Load()
	again := *task
	again.Skip = append(dead, "203.0.113.1:101", "203.0.113.6:201")
	end = again.search(context.Background(), openRequest{}, c.dial, sent).(proxyEnd)
	if found, _, _ = told(t, sent); end.Total != 1 || len(found) != 1 || found[0].Address != "203.0.113.7:201" || int(c.all.Load()-before) > 4+len(proxySites) {
		t.Fatal(end, found, c.all.Load()-before)
	}
	// The same question about one of them, and about one that has died.
	for address, works := range map[string]bool{"http://203.0.113.1:101": true, "socks5://203.0.113.1:101": false, "http://203.0.113.5:80": false} {
		one := &proxyTask{Check: address}
		if !one.valid() {
			t.Fatal(address)
		}
		answer := one.search(context.Background(), openRequest{}, c.dial, sent).(map[string]any)
		if row := answer["proxy"].(*proxyFound); (row != nil) != works || works && row.Country != "JP" {
			t.Fatal(address, row)
		}
	}
	for _, bad := range []string{"http://127.0.0.1:80", "https://203.0.113.1:80", "http://a:b@203.0.113.1:80", "http://example.com:80", "x"} {
		if (&proxyTask{Check: bad}).valid() {
			t.Fatal(bad)
		}
	}
}

func many(port, count int) string {
	text := &strings.Builder{}
	for i := range count {
		fmt.Fprintf(text, "198.51.%d.%d:%d\n", 100+i/250, 1+i%250, port)
	}
	return text.String()
}

// A phone and a router at home get no more connections than this, and thirty proxies are enough.
func TestPaceOfTheSearch(t *testing.T) {
	c, task := world(t, many(nobody, 400), many(webProxy, 200))
	c.delay = 30 * time.Millisecond
	sent := &bytes.Buffer{}
	end := task.search(context.Background(), openRequest{}, c.dial, sent).(proxyEnd)
	found, _, _ := told(t, sent)
	if most := c.most.Load(); most > 40 || most < 20 {
		t.Error("connections at the same time:", most)
	}
	if end.Why != "enough" || end.Total != proxyMost || len(found) != proxyMost {
		t.Error(end, len(found))
	}
	// The look at other sites hears about the end like everybody else, and may close a moment after the answer.
	for end := time.Now().Add(time.Second); c.now.Load() != 0 && time.Now().Before(end); {
		time.Sleep(5 * time.Millisecond)
	}
	if c.now.Load() != 0 {
		t.Error("connections were left open:", c.now.Load())
	}
	// Of the wanted country. The others are told as well, but do not end the search.
	c, task = world(t, many(webProxy, 200))
	task.Country, task.Want = "NL", 5
	sent.Reset()
	end = task.search(context.Background(), openRequest{}, c.dial, sent).(proxyEnd)
	found, _, _ = told(t, sent)
	wanted := 0
	for _, row := range found {
		if row.Country == "NL" {
			wanted++
		}
	}
	if end.Why != "enough" || wanted != 5 || len(found) != end.Total { // by chance the first five may all be from there
		t.Error(end, wanted, len(found))
	}
}

// leftPage is a page that has been left: the first news does not arrive.
type leftPage struct{ news atomic.Int32 }

func (b *leftPage) Write([]byte) (int, error) { b.news.Add(1); return 0, io.ErrClosedPipe }

func TestSearchEndsWithThePage(t *testing.T) {
	c, task := world(t, many(nobody, 2000))
	c.delay = 200 * time.Millisecond
	for name, leave := range map[string]func(context.CancelFunc) io.Writer{
		"cancelled": func(cancel context.CancelFunc) io.Writer {
			time.AfterFunc(500*time.Millisecond, cancel)
			return io.Discard
		},
		"nobody reads": func(context.CancelFunc) io.Writer { return &leftPage{} },
	} {
		ctx, cancel := context.WithCancel(context.Background())
		began := time.Now()
		end := task.search(ctx, openRequest{}, c.dial, leave(cancel)).(proxyEnd)
		cancel()
		if took := time.Since(began); took > 1500*time.Millisecond || end.Why != "time" {
			t.Error(name, took, end)
		}
		asked := c.all.Load()
		time.Sleep(300 * time.Millisecond)
		if c.now.Load() != 0 || c.all.Load() != asked {
			t.Error(name, "goes on:", c.now.Load(), c.all.Load()-asked)
		}
	}
}

func TestSearchWithoutLists(t *testing.T) {
	c, task := world(t, "<html>blocked</html>")
	if end := task.search(context.Background(), openRequest{}, c.dial, io.Discard).(proxyEnd); end.Why != "no_lists" || c.all.Load() != 0 {
		t.Fatal(end)
	}
	if end := (&proxyTask{Only: true, Lists: task.Lists, Want: 1, Wait: 5}).run(context.Background(), openRequest{}, io.Discard); end != (proxyEnd{Why: "no_server"}) {
		t.Fatal("the address of the phone was shown", end)
	}
	for _, bad := range []proxyTask{{}, {Lists: task.Lists, Want: 31, Wait: 60}, {Lists: task.Lists, Want: 1, Wait: 60, Kind: "socks4"}, {Lists: task.Lists, Want: 1, Wait: 60, Country: "NLD"},
		{Lists: []proxyList{{[]string{"http://example.com/"}, ""}}, Want: 1, Wait: 60}} {
		if bad.valid() {
			t.Fatal(bad)
		}
	}
}

// "Always hide my address": the server of the person brings the lists and stands before every proxy. These addresses lead
// nowhere on the network of the phone, so whatever is found has come through it.
func TestSearchBehindTheOwnServer(t *testing.T) {
	c, task := world(t, "203.0.113.1:101\n203.0.113.6:201\n203.0.113.9:80\n")
	task.Lists[0].Addresses, task.Only = []string{"https://example.com/list/1"}, true
	if err := ca.AddCertificate(string(c.certificate.Raw)); err != nil { // the core looks for a live server with its own list
		t.Fatal(err)
	}
	defer ca.ResetCertificate()
	server, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer server.Close()
	var mu sync.Mutex
	asked := map[string]int{}
	carry := func(conn net.Conn) {
		defer conn.Close()
		head, one := "", make([]byte, 1)
		for !strings.HasSuffix(head, "\r\n\r\n") {
			if !read(conn, one) {
				return
			}
			head += string(one)
		}
		host, port, _ := net.SplitHostPort(strings.Fields(head)[1])
		mu.Lock()
		asked[host]++
		mu.Unlock()
		number, _ := strconv.Atoi(port)
		if host != "example.com" && number == nobody {
			return
		}
		io.WriteString(conn, "HTTP/1.1 200 OK\r\n\r\n")
		if host != "example.com" {
			c.serve(conn, host, number)
			return
		}
		if site, err := net.Dial("tcp", c.site); err == nil {
			go func() { io.Copy(site, conn); site.Close() }()
			io.Copy(conn, site)
		}
	}
	go func() {
		for {
			conn, err := server.Accept()
			if err != nil {
				return
			}
			go carry(conn)
		}
	}()
	sent := &bytes.Buffer{}
	own := openRequest{Pick: -1, Nodes: []map[string]any{{"name": "own", "type": "http", "server": "127.0.0.1", "port": float64(server.Addr().(*net.TCPAddr).Port)}}}
	end := task.run(context.Background(), own, sent)
	found, _, _ := told(t, sent)
	mu.Lock()
	defer mu.Unlock()
	if end != (proxyEnd{1, 2, "all"}) || len(found) != 2 || asked["203.0.113.1"] == 0 || asked["203.0.113.6"] == 0 || asked["203.0.113.9"] == 0 {
		t.Fatal(end, found, asked)
	}
}

// The words of the app: ProxyFinder.search() and again() write them, and ProxyFinderTest reads them there.
func TestRequestOfThePage(t *testing.T) {
	for text, want := range map[string]bool{
		`{"Kind":"proxies","Nodes":[],"Resolvers":[],"Proxies":{"Lists":[{"Addresses":["https://example.com/a.txt"],"Kind":"http"}],"Country":"NL","Kind":"socks5","Skip":["203.0.113.9:80"],"Want":30,"Wait":240,"Only":true}}`: true,
		`{"Kind":"proxies","Nodes":[],"Resolvers":[],"Proxies":{"Check":"http://203.0.113.7:3128","Only":false}}`:                                                                                                                true,
		`{"Kind":"proxies","Proxies":{"Check":"","Only":false}}`: false,
	} {
		var r lookRequest
		reader := json.NewDecoder(strings.NewReader(text))
		reader.DisallowUnknownFields()
		if err := reader.Decode(&r); err != nil || r.Proxies.valid() != want {
			t.Error(text, err)
		}
	}
}

// PWB_PROXY_LISTS=<file of release/proxy_lists.py> go test -run TestProxiesOfToday -v: a real search with its numbers.
func TestProxiesOfToday(t *testing.T) {
	raw, err := os.ReadFile(os.Getenv("PWB_PROXY_LISTS"))
	if err != nil {
		t.Skip("only by hand")
	}
	var file struct {
		Lists []struct {
			ID, Kind  string
			Addresses []string
		}
	}
	if err := json.Unmarshal(raw, &file); err != nil {
		t.Fatal(err)
	}
	swap(t, &traceURL, "https://1.1.1.1/cdn-cgi/trace")
	task := &proxyTask{Want: proxyMost, Wait: 80, Country: os.Getenv("PWB_PROXY_COUNTRY")}
	fmt.Sscan(os.Getenv("PWB_PROXY_WANT"), &task.Want)
	for _, list := range file.Lists {
		task.Lists = append(task.Lists, proxyList{list.Addresses, list.Kind})
	}
	if !task.valid() {
		t.Fatal("the task")
	}
	var now, most, all, bytesIn atomic.Int64
	direct := task.way(openRequest{})
	count := func(ctx context.Context, host string, port int) (net.Conn, error) {
		all.Add(1)
		n := now.Add(1)
		for m := most.Load(); n > m && !most.CompareAndSwap(m, n); m = most.Load() {
		}
		gone := sync.OnceFunc(func() { now.Add(-1) })
		conn, err := direct(ctx, host, port)
		if err != nil {
			gone()
			return nil, err
		}
		return &counted{&held{conn, gone}, &bytesIn}, nil
	}
	began, working := time.Now(), []string{}
	news := writer(func(row proxyNews) {
		for _, found := range row.Found {
			working = append(working, found.Kind+"://"+found.Address)
			t.Logf("%5.1f s  %-6s %-22s %2s  %5d ms  exit %s", time.Since(began).Seconds(), found.Kind, found.Address, found.Country, found.Ms, found.Exit)
		}
		if row.Checked%200 < 20 {
			t.Logf("%5.1f s  %d lists, %d of %d", time.Since(began).Seconds(), row.Lists, row.Checked, row.Addresses)
		}
	})
	end := task.search(context.Background(), openRequest{}, count, news)
	took := time.Since(began).Seconds()
	t.Logf("%.1f s: %+v, %d connections, at most %d at the same time, %d kB through proxies", took, end, all.Load(), most.Load(), bytesIn.Load()>>10)
	if os.Getenv("PWB_PROXY_AGAIN") == "" {
		return
	}
	// How many of them still answer some time later.
	time.Sleep(30 * time.Second)
	swap(t, &proxyPause, 0)
	var group sync.WaitGroup
	var alive atomic.Int32
	for _, address := range working {
		group.Go(func() {
			if (&proxyTask{Check: address}).search(context.Background(), openRequest{}, direct, io.Discard).(map[string]any)["proxy"].(*proxyFound) != nil {
				alive.Add(1)
			}
		})
	}
	group.Wait()
	t.Logf("%.0f s after the first one %d of %d work", time.Since(began).Seconds(), alive.Load(), len(working))
}

type counted struct {
	net.Conn
	size *atomic.Int64
}

func (c *counted) Read(b []byte) (int, error) {
	n, err := c.Conn.Read(b)
	c.size.Add(int64(n))
	return n, err
}
func (c *counted) Write(b []byte) (int, error) {
	n, err := c.Conn.Write(b)
	c.size.Add(int64(n))
	return n, err
}

type writer func(proxyNews)

func (w writer) Write(b []byte) (int, error) {
	var row proxyNews
	if json.Unmarshal(b[5:], &row) == nil {
		w(row)
	}
	return len(b), nil
}
