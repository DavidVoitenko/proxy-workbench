// SPDX-License-Identifier: GPL-3.0-only
// Several lists in one process. Their addresses race, so a closed host costs two seconds and not the whole search,
// and the form of the first bytes that a filter lets through is learned once for all of them. A list that is on its way
// has the line for itself.

package main

import (
	"context"
	"encoding/binary"
	"io"
	"net/http"
	"net/url"
	"slices"
	"sync"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	C "github.com/metacubex/mihomo/constant"
)

// validator carries cached HTTP validators for one public list URL.
type validator struct {
	ETag     string `json:"etag,omitempty"`
	Modified string `json:"modified,omitempty"`
}

// gatherTask loads the lists in this order, some of them beside each other. The app stops when it has enough.
type gatherTask struct {
	Lists      [][]string           // the https addresses of every list
	Limit      int64                // of one list. The rest of a longer one is left out
	Wait       int                  // seconds for everything
	Only       bool                 // through the nodes and no other way: a session is on, and the hosts of the lists need not see this phone
	Validators map[string]validator `json:"Validators,omitempty"`
}

const (
	listsTogether = 3
	maxLists      = 64
	block         = 256 << 10
	trickle       = 4 << 10 // of a list between two looks. With less the next address begins as well
)

// Variables only for the loopback tests.
var (
	nextMirror  = 2 * time.Second // of silence, before the next address begins beside the first
	nodeTurn    = 5 * time.Second // and before a server helps
	silence     = 6 * time.Second // in the middle of a list
	backoffBase = 30 * time.Second
	backoffMax  = 5 * time.Minute
)

func (t *gatherTask) valid() bool {
	if len(t.Lists) < 1 || len(t.Lists) > maxLists || t.Limit < 1 || t.Limit > 8<<20 || t.Wait < 1 || t.Wait > 300 {
		return false
	}
	return !slices.ContainsFunc(t.Lists, func(list []string) bool {
		return len(list) < 1 || len(list) > 16 || slices.ContainsFunc(list, func(text string) bool {
			address, err := url.Parse(text)
			return err != nil || address.Scheme != "https" || address.Hostname() == "" || address.User != nil
		})
	})
}

// arrived tells about one list. Its bytes follow in frames of the kind F unless NotModified is true.
type arrived struct {
	From int `json:"from"` // original address index, before sorting
	At          int    `json:"at"`
	Size        int    `json:"size"`
	Whole       bool   `json:"whole"` // enough bytes to end the race
	ETag        string `json:"etag,omitempty"`
	Modified    string `json:"modified,omitempty"`
	NotModified bool   `json:"not_modified,omitempty"`
}

// loaded grows while a list comes, so what is there at the end of the time is not lost.
type loaded struct {
	from int
	mu          sync.Mutex
	body        []byte
	whole       bool
	etag        string
	modified    string
	notModified bool
	path        string // of our own list at a mirror, which has to prove itself
}

func (l *loaded) size() int {
	l.mu.Lock()
	defer l.mu.Unlock()
	return len(l.body)
}

func (l *loaded) snapshot() (body []byte, whole bool, etag string, modified string, notModified bool) {
	l.mu.Lock()
	defer l.mu.Unlock()
	if l.path != "" {
		sure, ours := proved(l.path, l.body)
		if !ours {
			return nil, false, "", "", false
		}
		if !signedWhole(l.body, sure) {
			return slices.Clone(sure), false, "", "", false
		}
		return slices.Clone(sure), l.whole, "", "", false
	}
	return slices.Clone(l.body), l.whole, l.etag, l.modified, l.notModified
}

func (l *loaded) copy() ([]byte, bool) {
	body, whole, _, _, _ := l.snapshot()
	return body, whole
}

func (t *gatherTask) run(r openRequest, conn io.Writer) map[string]int {
	r.install()
	ctx, cancel := context.WithTimeout(context.Background(), time.Duration(t.Wait)*time.Second)
	defer cancel()
	bypass := &open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: append([]step{{}}, serverless[:3]...)}
	hosts := newHosts()
	node := sync.OnceValue(func() dialing { return r.liveNode() })
	var out sync.Mutex
	var group sync.WaitGroup
	places, count := make(chan struct{}, listsTogether), 0
	for at, addresses := range t.Lists {
		places <- struct{}{}
		if ctx.Err() != nil {
			break
		}
		group.Go(func() {
			defer func() { <-places }()
			direct := func() dialing { return via(bypass) }
			if t.Only {
				direct = node
			}
			body, info := t.raceMeta(ctx, hosts, addresses, direct, node, len(r.Nodes) > 0 && !t.Only)
			if !info.Whole {
				info.ETag, info.Modified = "", "" // a cut list must be requested again
			}
			if len(body) == 0 && !info.NotModified {
				return
			}
			info.At, info.Size = at, len(body)
			out.Lock()
			defer out.Unlock()
			count++
			if _, err := conn.Write(frame('L', info)); err != nil {
				return
			}
			for part := range slices.Chunk(body, block) {
				if _, err := conn.Write(append(binary.BigEndian.AppendUint32([]byte{'F'}, uint32(len(part))), part...)); err != nil {
					return
				}
			}
		})
	}
	group.Wait()
	return map[string]int{"lists": count}
}

// hosts remembers which ones have failed or asked to slow down, so the next list does not hammer them.
type hosts struct {
	mu      sync.Mutex
	failed  map[string]int
	backoff map[string]time.Time
	strikes map[string]int
}

func newHosts() *hosts {
	return &hosts{failed: map[string]int{}, backoff: map[string]time.Time{}, strikes: map[string]int{}}
}

func hostOf(address string) string {
	if u, err := url.Parse(address); err == nil {
		return u.Hostname()
	}
	return ""
}

func throttleKey(address string) string {
	if u, err := url.Parse(address); err == nil {
		if port := u.Port(); port != "" && port != "443" {
			return u.Host
		}
		return u.Hostname()
	}
	return ""
}

func (h *hosts) sorted(addresses []string) []string {
	h.mu.Lock()
	defer h.mu.Unlock()
	list := slices.Clone(addresses)
	now := time.Now()
	slices.SortStableFunc(list, func(a, b string) int {
		ca, cb := now.Before(h.backoff[throttleKey(a)]), now.Before(h.backoff[throttleKey(b)])
		if ca != cb {
			if ca {
				return 1
			}
			return -1
		}
		return h.failed[hostOf(a)] - h.failed[hostOf(b)]
	})
	return list
}

func (h *hosts) note(address string, good bool) {
	h.mu.Lock()
	defer h.mu.Unlock()
	name, tkey := hostOf(address), throttleKey(address)
	if good {
		h.failed[name] = -1
		delete(h.backoff, tkey)
		delete(h.strikes, tkey)
	} else {
		h.failed[name]++
	}
}

func (h *hosts) throttle(address string, waitSec *int) {
	h.mu.Lock()
	defer h.mu.Unlock()
	name, tkey := hostOf(address), throttleKey(address)
	h.strikes[tkey]++
	delay := min(backoffMax, backoffBase<<min(h.strikes[tkey]-1, 4))
	if waitSec != nil && *waitSec > 0 {
		delay = min(backoffMax, max(delay, time.Duration(*waitSec)*time.Second))
	}
	h.backoff[tkey] = time.Now().Add(delay)
	h.failed[name] += 10
}

func (h *hosts) cooling(address string) bool {
	h.mu.Lock()
	defer h.mu.Unlock()
	return time.Now().Before(h.backoff[throttleKey(address)])
}

// race returns the first whole copy of a list, or the longest piece when there is none.
func (t *gatherTask) race(ctx context.Context, hosts *hosts, addresses []string, direct, node func() dialing, nodes bool) ([]byte, bool) {
	body, info := t.raceMeta(ctx, hosts, addresses, direct, node, nodes)
	return body, info.Whole
}

func (t *gatherTask) raceMeta(ctx context.Context, hosts *hosts, addresses []string, direct, node func() dialing, nodes bool) ([]byte, arrived) {
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	original := addresses
	addresses = hosts.sorted(addresses)
	var ready []string
	for _, address := range addresses {
		if !hosts.cooling(address) {
			ready = append(ready, address)
		}
	}
	if len(ready) == 0 {
		return nil, arrived{}
	}
	addresses = ready
	copies, ended := []*loaded{}, make(chan *loaded, 2*len(addresses))
	begin := func(address string, dial func() dialing, own bool) {
		copied := &loaded{path: signedPath(address), from: slices.Index(original, address)}
		copies = append(copies, copied)
		go func() {
			if way := dial(); way != nil {
				t.load(ctx, hosts, way, address, copied)
			}
			_, whole, _, _, notMod := copied.snapshot()
			if own && !hosts.cooling(address) && (whole || notMod || ctx.Err() == nil) {
				hosts.note(address, whole || notMod)
			}
			ended <- copied
		}()
	}
	longest := func() (best []byte, info arrived) {
		for _, item := range copies {
			body, all, e, m, nm := item.snapshot()
			if all || nm || len(body) > len(best) {
				best, info = body, arrived{From: item.from, Whole: all, ETag: e, Modified: m, NotModified: nm}
				if all || nm {
					break
				}
			}
		}
		return
	}
	// comes tells whether the copies have grown since the last question of the same timer.
	comes := func(before *int) bool {
		total := 0
		for _, item := range copies {
			total += item.size()
		}
		grown := total - *before
		*before = total
		return grown >= trickle
	}
	running, next, helped := 0, 0, !nodes
	atTurn, atHelp := 0, 0
	turn, help := time.NewTimer(0), time.NewTimer(nodeTurn)
	defer turn.Stop()
	defer help.Stop()
	for {
		select {
		case <-turn.C:
			if comes(&atTurn) {
				turn.Reset(nextMirror)
			} else if next < len(addresses) {
				address := addresses[next]
				next++
				if hosts.cooling(address) {
					turn.Reset(0)
					continue
				}
				begin(address, direct, true)
				running++
				turn.Reset(nextMirror)
			} else if running == 0 && helped {
				return longest()
			}
		case <-help.C:
			if comes(&atHelp) {
				help.Reset(nextMirror)
			} else if !helped {
				helped = true
				if !hosts.cooling(addresses[0]) {
					begin(addresses[0], node, false)
					running++
				} else if running == 0 && next >= len(addresses) {
					return longest()
				}
			}
		case item := <-ended:
			running--
			if _, whole, _, _, notMod := item.snapshot(); whole || notMod {
				return longest()
			}
			// What the failed one has brought is no reason to wait.
			if next < len(addresses) {
				comes(&atTurn)
				turn.Reset(0)
			} else if !helped {
				comes(&atHelp)
				help.Reset(time.Duration(min(running, 1)) * nextMirror)
			} else if running == 0 {
				return longest()
			}
		case <-ctx.Done():
			return longest()
		}
	}
}

// load reads one copy. A silence in the middle ends it, and what has come stays.
func (t *gatherTask) load(ctx context.Context, hosts *hosts, dial dialing, address string, into *loaded) {
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, address, nil)
	if err != nil {
		return
	}
	request.Header.Set("User-Agent", "WorkbenchVPN")
	// A 304 from a mirror proves neither the signature nor the age of a list.
	if v, ok := t.Validators[address]; ok && into.path == "" {
		if v.ETag != "" {
			request.Header.Set("If-None-Match", v.ETag)
		}
		if v.Modified != "" {
			request.Header.Set("If-Modified-Since", v.Modified)
		}
	}
	client := (&fetchTask{URL: address, Limit: t.Limit, Follow: true}).client(dial)
	// The hosts pack a list to an eighth. That saves mobile data, and more comes before a network stops the connection.
	client.Transport.(*http.Transport).DisableCompression = false
	response, err := client.Do(request)
	if err != nil {
		return
	}
	defer response.Body.Close()
	if response.StatusCode == http.StatusNotModified {
		sent := response.Request.Header
		if into.path != "" || (sent.Get("If-None-Match") == "" && sent.Get("If-Modified-Since") == "") {
			return
		}
		if hosts != nil {
			hosts.note(address, true)
		}
		into.mu.Lock()
		into.whole = true
		into.notModified = true
		into.mu.Unlock()
		return
	}
	if response.StatusCode == http.StatusTooManyRequests || response.StatusCode >= 500 {
		if hosts != nil {
			hosts.throttle(address, retryAfter(response.Header.Get("Retry-After")))
		}
		return
	}
	if response.StatusCode != http.StatusOK {
		return
	}
	if hosts != nil {
		hosts.note(address, true)
	}
	into.mu.Lock()
	if response.Request.URL.String() == address && into.path == "" {
		if tag := response.Header.Get("ETag"); len(tag) <= 256 {
			into.etag = tag
		}
		if date := response.Header.Get("Last-Modified"); len(date) <= 64 {
			into.modified = date
		}
	}
	into.mu.Unlock()
	part := make([]byte, 16<<10)
	for {
		stall := time.AfterFunc(silence, cancel)
		n, err := response.Body.Read(part)
		stall.Stop()
		into.mu.Lock()
		into.body = append(into.body, part[:min(int64(n), t.Limit-int64(len(into.body)))]...)
		full := int64(len(into.body)) == t.Limit
		into.whole = err == io.EOF || full && err == nil
		// The requested prefix is enough, but only a full file may be reused on a 304.
		if full && response.ContentLength != t.Limit {
			into.etag, into.modified = "", ""
		}
		into.mu.Unlock()
		if err != nil || full {
			return
		}
	}
}

// liveNode finds the fastest server of the request that answers. Nil when none does.
func (r openRequest) liveNode() dialing {
	ways, _ := r.liveNodes(1)
	if len(ways) == 0 {
		return nil
	}
	return ways[0]
}

// liveNodes returns up to limit working servers from r.Nodes, preferring verified servers within a 300 ms margin.
func (r openRequest) liveNodes(limit int) ([]dialing, func()) {
	nodes, proxies, _ := r.prepare(-1)
	if len(proxies) == 0 {
		return nil, func() {}
	}
	rows := survey(context.Background(), nodeTimeout, proxies, func(int) string { return testURL }, max(1, limit), func([]tested) {})
	good := slices.DeleteFunc(slices.Clone(rows), func(row tested) bool { return row.delay <= 0 })
	slices.SortStableFunc(good, func(a, b tested) int {
		ua, ub := r.unverified(a.at, nodes[a.at]), r.unverified(b.at, nodes[b.at])
		da, db := a.delay, b.delay
		if ua {
			da += 300
		}
		if ub {
			db += 300
		}
		if da != db {
			return da - db
		}
		if ua != ub {
			if ua {
				return 1
			}
			return -1
		}
		return a.delay - b.delay
	})
	selected := map[int]bool{}
	ways := make([]dialing, 0, min(limit, len(good)))
	for _, row := range good[:min(limit, len(good))] {
		selected[row.at] = true
		ways = append(ways, via(C.ProxyAdapter(proxies[row.at])))
	}
	for at, proxy := range proxies {
		if !selected[at] {
			proxy.Close()
		}
	}
	return ways, func() {
		for at := range selected {
			if proxy := proxies[at]; proxy != nil {
				proxy.Close()
			}
		}
	}
}
