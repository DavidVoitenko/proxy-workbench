// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bytes"
	"context"
	"errors"
	"net"
	"net/netip"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/component/dialer"
	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
)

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
	best  int // the form that has opened a site after others had failed. New sites begin with it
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

// turns lists the forms in the order to try them: from the one that is known for this site, or all of them with
// the one that this network lets through in front. The same filter stands before every site.
func (o *open) turns(key string) []int {
	o.mu.Lock()
	defer o.mu.Unlock()
	l, known := o.known[key]
	known = known && time.Now().Before(l.until)
	order := make([]int, 0, len(o.steps))
	if !known && o.best > 0 {
		order = append(order, o.best)
	}
	for at := range o.steps {
		if known && at >= l.at || !known && (o.best == 0 || at != o.best) {
			order = append(order, at)
		}
	}
	return order
}

// proven is called when a site has answered.
func (o *open) proven(key string, at int) {
	o.learn(key, at)
	o.mu.Lock()
	defer o.mu.Unlock()
	if o.node == nil && at > 0 && o.steps[at].cut != nil {
		o.best = at
	} else if at == 0 && o.best > 0 {
		o.known[key] = lesson{0, time.Now().Add(lessonTime)}
	}
}

// first is the form that new sites begin with. Zero is the usual one.
func (o *open) first() int {
	o.mu.Lock()
	defer o.mu.Unlock()
	return o.best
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
	beside := fromBeside(&target)
	if beside && target.DstIP.IsValid() && isBlockedTargetIP(target.DstIP) {
		return nil, errBesideTarget
	}
	key := site(target.RuleHost())
	if key == "" {
		key = target.DstIP.String()
	}
	order := o.turns(key)
	steps := make([]step, len(order))
	for i, at := range order {
		steps[i] = o.steps[at]
	}
	dial := func(ctx context.Context, at int) (net.Conn, int, error) {
		var failed error
		for ; at < len(steps); at++ {
			if steps[at].relay {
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
			nameResolver := resolver.DirectHostResolver
			if beside && nameResolver != nil {
				nameResolver = &afar{Resolver: nameResolver}
			}
			conn, err := dialer.DialContext(attempt, "tcp", target.RemoteAddress(),
				dialer.WithResolver(nameResolver))
			cancel()
			if err == nil {
				return conn, at, nil
			}
			failed = err
		}
		return nil, at, failed
	}
	conn, at, err := dial(ctx, 0)
	if err != nil {
		o.learn(key, 0)
		return nil, err
	}
	f := &flow{conn: conn, at: at, steps: steps, dial: dial, learn: func(at int) { o.learn(key, order[at]) },
		proven: func(at int) { o.proven(key, order[at]) }, forget: func() { o.learn(key, 0) }}
	f.ctx, f.cancel = context.WithCancel(context.Background())
	return outbound.NewConn(f, o), nil
}

// flow holds the first flight until it can be sent in the form of the current
// step. Until the first reply it may replace the connection below the app.
type flow struct {
	ctx    context.Context
	cancel context.CancelFunc
	dial   func(ctx context.Context, at int) (net.Conn, int, error)
	learn  func(at int) // the form that is being tried
	proven func(at int) // and the one that has brought an answer
	forget func()
	steps  []step

	mu     sync.Mutex // serializes the first flight and its repeats
	at     int
	state  int
	flight []byte
	repeat bool
	timer  *time.Timer

	hold     sync.Mutex // guards the two fields below, never held during I/O
	conn     net.Conn
	deadline time.Time   // set by the relay, not by a waiting step
	relaying atomic.Bool // true once f.state == relaying; conn is immutable afterwards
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

func (f *flow) Upstream() any           { return f.current() }
func (f *flow) ReaderReplaceable() bool { return f.relaying.Load() }
func (f *flow) WriterReplaceable() bool { return f.relaying.Load() }

func (f *flow) Write(b []byte) (int, error) {
	if f.relaying.Load() {
		return f.conn.Write(b)
	}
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
	if f.relaying.Load() {
		return f.conn.Read(b)
	}
	for {
		conn := f.current()
		n, err := conn.Read(b)
		f.mu.Lock()
		if f.state == relaying {
			f.mu.Unlock()
			return n, err
		}
		if n > 0 && !(b[0] == 0x15 && f.again(conn)) { // an alert instead of an answer may come from the network itself
			if f.state == collecting && len(f.flight) > 0 {
				f.send() // the server spoke first, the held bytes are not a hello
			}
			f.proven(f.at)
			f.state, f.flight = relaying, nil
			f.limit()
			f.relaying.Store(true)
			f.mu.Unlock()
			return n, err
		}
		if n > 0 || err == nil || f.again(conn) {
			f.mu.Unlock()
			continue
		}
		if f.ctx.Err() == nil {
			f.forget() // an app that gave up continues with this form next time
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
	pieces, first := [][]byte{}, min(1, len(b))
	at = min(max(at, first), len(b)) // an app may write "Host:" now and the name later
	for _, piece := range [][]byte{b[:first], b[first:at], b[at:]} {
		if len(piece) > 0 {
			pieces = append(pieces, piece)
		}
	}
	return pieces
}
