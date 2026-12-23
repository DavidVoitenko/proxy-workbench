// SPDX-License-Identifier: GPL-3.0-only
// How fast the present connection is. A few public test files go the way of every app, and only
// bytes that have arrived are counted.

package main

import (
	"bytes"
	"context"
	"crypto/tls"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"net"
	"net/http"
	"slices"
	"strconv"
	"sync"
	"sync/atomic"
	"time"
)

// examination is one question of the page "check the connection". The answers have its number, so a late one
// of an earlier press is not mistaken for a new one.
type examination struct {
	ID   int
	Kind string // speed, clean, leaks or stop
}

var examinations = make(chan examination, 4)

// tell sends one answer to the parent. An answer that would not fit is not sent.
func (e examination) tell(conn io.Writer, answer map[string]any) bool {
	answer["id"], answer["kind"] = e.ID, e.Kind
	body, err := json.Marshal(answer)
	if err != nil || len(body) > math.MaxUint16 {
		return false
	}
	_, err = conn.Write(append(binary.BigEndian.AppendUint16([]byte{'Q'}, uint16(len(body))), body...))
	return err == nil
}

// examine answers the questions of the parent while a session runs. A new one ends the one before.
func (r openRequest) examine(ctx context.Context, conn io.Writer) {
	stop := func() {}
	defer func() { stop() }()
	server := ""
	if len(r.Nodes) > 0 {
		server = autoGroup // also while only some sites use it: the question is about the server
	}
	for {
		select {
		case <-ctx.Done():
			return
		case e := <-examinations:
			stop()
			mine, end := context.WithCancel(ctx)
			stop = end
			switch e.Kind {
			case "speed":
				go newSpeedometer(throughCore(server)).run(mine, func(answer map[string]any) { e.tell(conn, answer) })
			case "clean":
				go func() { e.tell(conn, reputationFor(mine, throughCore(server), r.isSealed())) }()
			case "leaks":
				go func() { e.tell(conn, r.leaks(mine)) }()
			case "loss":
				go func() { e.tell(conn, r.examineLoss(mine)) }()
			}
		}
	}
}

// speedSource has files that anybody may use to measure a line. Without `up` the way out is not measured.
type speedSource struct {
	Name, Down, Up string
	Range          bool // the size is asked for with a header, not in the address
}

// Variables only for the loopback tests.
var (
	speedSources = []speedSource{
		{Name: "speed.cloudflare.com", Down: "https://speed.cloudflare.com/__down?bytes=%d", Up: "https://speed.cloudflare.com/__up"},
		// Not the files of Hetzner: its hosts closed every request that came through a public server.
		{Name: "cachefly.cachefly.net", Down: "https://cachefly.cachefly.net/50mb.test", Range: true},
	}
	speedTime = 10 * time.Second // of everything together
)

const (
	speedLanes   = 4
	speedDown    = 18_000_000 // bytes, at most
	speedUp      = 6_000_000
	speedAnswer  = 4 * time.Second // a source that says nothing for so long is closed
	speedRise    = time.Second     // a line needs that long to get to its speed
	speedTick    = 200 * time.Millisecond
	speedEnough  = 64 << 10 // less than this says nothing about a line
	speedDelays  = 5
	speedPortion = 64 << 10
)

type speedometer struct {
	client *http.Client
	since  time.Time
	total  atomic.Int64 // everything that was asked for, also what came too late
}

func newSpeedometer(dial dialing) *speedometer {
	return &speedometer{client: siteClient(dial, speedAnswer), since: time.Now()}
}

// siteClient opens https sites through one way. It keeps its connections, so a second question shows the plain delay.
func siteClient(dial dialing, wait time.Duration) *http.Client {
	return &http.Client{Transport: &http.Transport{
		TLSClientConfig:     &tls.Config{RootCAs: live{roots: testRoots}.pool(false)},
		TLSHandshakeTimeout: wait, ResponseHeaderTimeout: wait, DisableCompression: true, MaxIdleConnsPerHost: speedLanes,
		DialContext: func(ctx context.Context, _, address string) (net.Conn, error) {
			host, port, err := net.SplitHostPort(address)
			if err != nil {
				return nil, err
			}
			number, err := strconv.Atoi(port)
			if err != nil {
				return nil, err
			}
			ctx, cancel := context.WithTimeout(ctx, wait)
			defer cancel()
			return dial(ctx, host, number)
		}},
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
}

func (s *speedometer) ask(ctx context.Context, source speedSource, size int64) (*http.Response, error) {
	address := source.Down
	if !source.Range {
		address = fmt.Sprintf(source.Down, size)
	}
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, address, nil)
	if err != nil {
		return nil, err
	}
	request.Header.Set("User-Agent", "WorkbenchVPN")
	if source.Range {
		request.Header.Set("Range", fmt.Sprintf("bytes=0-%d", max(size, 1)-1))
	}
	reply, err := s.client.Do(request)
	if err == nil && reply.StatusCode != http.StatusOK && reply.StatusCode != http.StatusPartialContent {
		reply.Body.Close()
		return nil, errNode
	}
	return reply, err
}

// delay is the middle one of some short questions on a connection that is open already. Zero without an answer.
func (s *speedometer) delay(ctx context.Context, source speedSource) int {
	var times []int
	for at := 0; at <= speedDelays; at++ {
		began := time.Now()
		reply, err := s.ask(ctx, source, 1)
		if err != nil {
			break
		}
		// A server that ignores the wanted size would send its whole file.
		_, _ = io.CopyN(io.Discard, reply.Body, 1)
		took := int(time.Since(began) / time.Millisecond)
		reply.Body.Close()
		if s.total.Add(1); at > 0 { // the first one opens the connection
			times = append(times, max(1, took))
		}
		if at > 1 && time.Since(s.since) > speedAnswer {
			break
		}
	}
	if len(times) == 0 {
		return 0
	}
	slices.Sort(times)
	return times[len(times)/2]
}

// lane counts bytes that have arrived and keeps some moments of the past.
type lane struct {
	count atomic.Int64
	began atomic.Int64 // the clock of the first byte
	torn  atomic.Bool  // a connection has ended in the middle of its piece
	marks []mark
}

type mark struct {
	at    time.Time
	bytes int64
}

func (l *lane) begin() { l.began.CompareAndSwap(0, time.Now().UnixNano()) }

func (l *lane) add(bytes int) {
	if bytes > 0 {
		l.begin()
		l.count.Add(int64(bytes))
	}
}

// note keeps this moment. The first one is that of the first byte.
func (l *lane) note(at time.Time) {
	if len(l.marks) == 0 {
		l.marks = []mark{{time.Unix(0, l.began.Load()), 0}}
	}
	l.marks = append(l.marks, mark{at, l.count.Load()})
}

// kilobits per second, a whole number.
func kilobits(bytes int64, took time.Duration) int {
	if took <= 0 || bytes <= 0 {
		return 0
	}
	return int(float64(bytes) * 8 / 1000 / took.Seconds())
}

// now is the speed of the last second.
func (l *lane) now(at time.Time) int {
	l.note(at)
	from := l.marks[max(0, len(l.marks)-1-int(time.Second/speedTick))]
	return kilobits(l.count.Load()-from.bytes, at.Sub(from.at))
}

// whole is the speed of all the time, without its slow beginning when enough of it is left.
func (l *lane) whole(end time.Time) int {
	if l.count.Load() < speedEnough {
		return 0
	}
	l.note(end)
	from := l.marks[0]
	if l.torn.Load() && end.Sub(from.at) < speedRise {
		return 0 // some bytes in a burst before a line breaks are no speed: a filter cuts so, and "enough for 4K" would be a lie
	}
	if end.Sub(from.at) > 2*speedRise {
		for _, next := range l.marks {
			if from = next; next.at.Sub(l.marks[0].at) >= speedRise {
				break
			}
		}
	}
	return kilobits(l.count.Load()-from.bytes, end.Sub(from.at))
}

// measure runs some equal pieces of work beside each other and tells the speed while they run.
func (s *speedometer) measure(ctx context.Context, limit time.Duration, work func(context.Context, *lane) bool, show func(int)) int {
	ctx, cancel := context.WithTimeout(ctx, limit)
	defer cancel()
	count, done := &lane{}, make(chan struct{})
	var group sync.WaitGroup
	for range speedLanes {
		group.Go(func() {
			if !work(ctx, count) {
				count.torn.Store(true)
			}
		})
	}
	go func() { group.Wait(); close(done) }()
	tick := time.NewTicker(speedTick)
	defer tick.Stop()
	for {
		select {
		case at := <-tick.C:
			if count.count.Load() == 0 {
				continue // the time of a greeting is no speed
			}
			show(count.now(at))
		case <-done:
			return count.whole(time.Now())
		}
	}
}

func (s *speedometer) down(source speedSource) func(context.Context, *lane) bool {
	return func(ctx context.Context, count *lane) bool {
		reply, err := s.ask(ctx, source, speedDown/speedLanes)
		if err != nil {
			return true // some hosts take only two connections of one address, and what the others bring is whole
		}
		defer reply.Body.Close()
		body, block := io.LimitReader(reply.Body, speedDown/speedLanes), make([]byte, 32<<10)
		for got := 0; ; {
			n, err := body.Read(block)
			count.add(n)
			got += n
			if s.total.Add(int64(n)); err != nil {
				return got == speedDown/speedLanes
			}
		}
	}
}

// up counts a portion only after the server has confirmed it. What waits in this phone is not sent yet.
func (s *speedometer) up(source speedSource) func(context.Context, *lane) bool {
	block := make([]byte, speedUp/speedLanes)
	return func(ctx context.Context, count *lane) bool {
		for left, size := len(block), speedPortion; left > 0; size *= 2 {
			size = min(size, left)
			began := time.Now()
			request, err := http.NewRequestWithContext(ctx, http.MethodPost, source.Up, bytes.NewReader(block[:size]))
			if err != nil {
				return false
			}
			request.Header.Set("User-Agent", "WorkbenchVPN")
			request.Header.Set("Content-Type", "application/octet-stream")
			left -= size
			count.begin()
			s.total.Add(int64(size))
			reply, err := s.client.Do(request)
			if err != nil {
				return false
			}
			_, _ = io.CopyN(io.Discard, reply.Body, 4<<10)
			if reply.Body.Close(); reply.StatusCode != http.StatusOK {
				return false
			}
			count.add(size)
			switch took := time.Since(began); { // a portion that is confirmed too late shows nothing
			case took > time.Second:
				size = max(size/4, 8<<10)
			case took > 400*time.Millisecond:
				size /= 2
			}
		}
		return true
	}
}

// run tells every step. The last answer has "done" and no speed that nobody has measured.
func (s *speedometer) run(ctx context.Context, tell func(map[string]any)) {
	ctx, cancel := context.WithDeadline(ctx, s.since.Add(speedTime))
	defer cancel()
	defer s.client.CloseIdleConnections()
	result := map[string]any{"step": "done"}
	for _, source := range speedSources {
		if ctx.Err() != nil {
			break
		}
		delay := s.delay(ctx, source)
		if delay == 0 {
			continue
		}
		tell(map[string]any{"step": "delay", "delay": delay})
		left := time.Until(s.since.Add(speedTime))
		if source.Up != "" {
			left = left * 3 / 5
		}
		down := s.measure(ctx, left, s.down(source), func(now int) { tell(map[string]any{"step": "down", "now": now, "delay": delay}) })
		if down == 0 {
			continue // it answers and gives no file, as after too many questions
		}
		result["source"], result["delay"], result["down"] = source.Name, delay, down
		if source.Up != "" {
			up := s.measure(ctx, time.Until(s.since.Add(speedTime)), s.up(source),
				func(now int) { tell(map[string]any{"step": "up", "now": now, "delay": delay, "down": down}) })
			if up > 0 {
				result["up"] = up
			}
		}
		break
	}
	result["bytes"] = s.total.Load()
	tell(result)
}
