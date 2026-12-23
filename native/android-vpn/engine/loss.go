// SPDX-License-Identifier: GPL-3.0-only
// Bounded UDP packet loss measurement through the selected server using STUN Binding Requests (RFC 8489).
// Nothing leaves past the node, nothing runs in the background, and connection startup is unchanged.

package main

import (
	"context"
	"encoding/binary"
	"net"
	"net/netip"
	"slices"
	"strconv"
	"sync"
	"sync/atomic"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/component/resolver"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/tunnel"
)

// Published voice and real-time game thresholds:
// 0-1% good (ITU-T G.107, Cisco Enterprise VoIP QoS),
// 2-5% fair (tolerable with FEC/PLC and game interpolation; 1 drop in 20 probes = 5%),
// >5% poor (noticeable drops in voice calls and online games).
var (
	lossProbes        = 20
	lossWindow        = 2 * time.Second
	lossInterval      = 70 * time.Millisecond
	lossTail          = 500 * time.Millisecond
	lossMaxBytes      = 20 * 2048
	lossQuickProbes   = 10
	lossQuickWindow   = 1200 * time.Millisecond
	lossQuickStep     = 60 * time.Millisecond
	lossQuickTail     = 450 * time.Millisecond
	lossGoodMax       = 1
	lossFairMax       = 5
	lossPenaltyPerPct = 15
)

type udpLoss struct {
	DelayMs  int
	SpreadMs int
	LossPct  int
	Sent     int
	Got      int
}

func noLossResult() udpLoss {
	return udpLoss{DelayMs: noCalls, SpreadMs: -1, LossPct: -1}
}

func lossScorePenalty(lossPct int) int {
	if lossPct <= 0 {
		return 0
	}
	return min(100, lossPct) * lossPenaltyPerPct
}

func summarizeLoss(sent int, samples []int) udpLoss {
	if sent <= 0 {
		return noLossResult()
	}
	if len(samples) == 0 {
		return udpLoss{DelayMs: noCalls, SpreadMs: -1, LossPct: 100, Sent: sent, Got: 0}
	}
	slices.Sort(samples)
	got := len(samples)
	delay := samples[got/2]
	spread := samples[got-1] - samples[0]
	lossPct := min(100, max(0, ((sent-got)*100+sent/2)/sent))
	return udpLoss{DelayMs: delay, SpreadMs: spread, LossPct: lossPct, Sent: sent, Got: got}
}

func isStunBindingSuccess(data []byte) ([12]byte, bool) {
	var tx [12]byte
	if len(data) < 20 || data[0] != 1 || data[1] != 1 {
		return tx, false
	}
	if int(binary.BigEndian.Uint16(data[2:4])) != len(data)-20 {
		return tx, false
	}
	if binary.BigEndian.Uint32(data[4:8]) != stunMagic {
		return tx, false
	}
	copy(tx[:], data[8:20])
	return tx, true
}

func burstOneOperator(ctx context.Context, node C.Proxy, server string, count int, interval, tail time.Duration, maxBytes int) (sent int, samples []int, readBytes int) {
	if node == nil || count <= 0 || maxBytes <= 0 || ctx.Err() != nil {
		return 0, nil, 0
	}
	host, text, err := net.SplitHostPort(server)
	if err != nil {
		return 0, nil, 0
	}
	port, err := strconv.ParseUint(text, 10, 16)
	if err != nil || port == 0 {
		return 0, nil, 0
	}
	var address netip.Addr
	if ip, parseErr := netip.ParseAddr(host); parseErr == nil && ip.Is4() {
		address = ip
	} else {
		resCtx, resCancel := context.WithTimeout(ctx, min(time.Second, max(200*time.Millisecond, tail)))
		address, err = resolver.ResolveIPv4(resCtx, host)
		resCancel()
		if err != nil {
			return 0, nil, 0
		}
	}
	m := &C.Metadata{NetWork: C.UDP, Host: host, DstIP: address, DstPort: uint16(port)}
	conn, err := node.ListenPacketContext(ctx, m)
	if err != nil {
		return 0, nil, 0
	}
	if d, ok := ctx.Deadline(); ok {
		_ = conn.SetReadDeadline(d)
	}

	var mu sync.Mutex
	pending := make(map[[12]byte]time.Time, count)
	allSent := false
	byteCapHit := false
	allDone := make(chan struct{}, 1)
	var wg sync.WaitGroup
	wg.Add(1)
	go func() {
		defer wg.Done()
		buf := make([]byte, 2048)
		for {
			n, _, rerr := conn.ReadFrom(buf)
			if rerr != nil {
				return
			}
			now := time.Now()
			tx, ok := isStunBindingSuccess(buf[:n])
			mu.Lock()
			readBytes += n
			if ok {
				if sentAt, exists := pending[tx]; exists {
					delete(pending, tx)
					samples = append(samples, max(1, int(now.Sub(sentAt)/time.Millisecond)))
				}
			}
			stop := readBytes >= maxBytes
			if stop {
				byteCapHit = true
			}
			finished := stop || (allSent && len(pending) == 0)
			mu.Unlock()
			if finished {
				select {
				case allDone <- struct{}{}:
				default:
				}
				return
			}
		}
	}()

	addr := m.UDPAddr()
	for i := range count {
		if ctx.Err() != nil {
			break
		}
		mu.Lock()
		stop := byteCapHit
		mu.Unlock()
		if stop {
			break
		}
		txBytes := random(12)
		var tx [12]byte
		copy(tx[:], txBytes)
		question := append(binary.BigEndian.AppendUint32([]byte{0, 1, 0, 0}, stunMagic), txBytes...)
		began := time.Now()
		mu.Lock()
		pending[tx] = began
		mu.Unlock()
		if _, werr := conn.WriteTo(question, addr); werr != nil {
			mu.Lock()
			delete(pending, tx)
			mu.Unlock()
			break
		}
		sent++
		if i+1 < count && interval > 0 {
			timer := time.NewTimer(interval)
			select {
			case <-timer.C:
			case <-ctx.Done():
				timer.Stop()
			case <-allDone:
				timer.Stop()
			}
		}
	}

	mu.Lock()
	allSent = true
	remaining := len(pending)
	stop := byteCapHit
	mu.Unlock()
	if !stop && remaining > 0 && ctx.Err() == nil && tail > 0 {
		timer := time.NewTimer(tail)
		select {
		case <-allDone:
			timer.Stop()
		case <-timer.C:
		case <-ctx.Done():
			timer.Stop()
		}
	}
	_ = conn.Close()
	wg.Wait()

	mu.Lock()
	outSamples := slices.Clone(samples)
	outBytes := readBytes
	mu.Unlock()
	return sent, outSamples, outBytes
}

func measureUDPLoss(ctx context.Context, node C.Proxy, servers []string, probes int, window, interval, tail time.Duration) (res udpLoss) {
	res = noLossResult()
	defer func() {
		if recover() != nil {
			res = noLossResult()
		}
	}()
	if node == nil || !node.SupportUDP() || len(servers) == 0 || probes <= 0 || window <= 0 || ctx.Err() != nil {
		return res
	}
	burstCtx, cancel := context.WithTimeout(ctx, window)
	defer cancel()

	ops := servers[:min(len(servers), 2)]
	if len(ops) == 1 {
		sent, samples, _ := burstOneOperator(burstCtx, node, ops[0], probes, interval, tail, lossMaxBytes)
		return summarizeLoss(sent, samples)
	}

	counts := [2]int{probes / 2, probes - probes/2}
	byteCap := max(2048, lossMaxBytes/2)
	type opOutcome struct {
		sent    int
		samples []int
		bytes   int
	}
	var outcomes [2]opOutcome
	var wg sync.WaitGroup
	for i := range 2 {
		wg.Add(1)
		go func(idx int) {
			defer wg.Done()
			defer func() { _ = recover() }()
			s, got, b := burstOneOperator(burstCtx, node, ops[idx], counts[idx], interval, tail, byteCap)
			outcomes[idx] = opOutcome{sent: s, samples: got, bytes: b}
		}(i)
	}
	wg.Wait()

	got0, got1 := len(outcomes[0].samples) > 0, len(outcomes[1].samples) > 0
	if got0 && got1 {
		combined := append(slices.Clone(outcomes[0].samples), outcomes[1].samples...)
		return summarizeLoss(outcomes[0].sent+outcomes[1].sent, combined)
	}
	if got0 || got1 {
		work := 0
		if got1 {
			work = 1
		}
		// One operator is silent or blocked for this server: do not count its unanswered probes as loss.
		sent := outcomes[work].sent
		samples := slices.Clone(outcomes[work].samples)
		usedBytes := outcomes[work].bytes
		extra := probes - sent
		if extra > 0 && burstCtx.Err() == nil && usedBytes < lossMaxBytes {
			s2, g2, _ := burstOneOperator(burstCtx, node, ops[work], extra, interval, tail, lossMaxBytes-usedBytes)
			sent += s2
			samples = append(samples, g2...)
		}
		return summarizeLoss(sent, samples)
	}
	return summarizeLoss(outcomes[0].sent+outcomes[1].sent, nil)
}

func probeCallsLoss(node C.Proxy, servers []string) udpLoss {
	tail := min(lossQuickTail, stunTime)
	step := lossQuickStep
	window := lossQuickWindow
	if stunTime < 400*time.Millisecond {
		step = max(5*time.Millisecond, stunTime/4)
		window = min(lossQuickWindow, max(stunTime*4, 400*time.Millisecond))
	}
	return measureUDPLoss(context.Background(), node, servers, lossQuickProbes, window, step, tail)
}

func measureTaskUDPLoss(ctx context.Context, node C.Proxy, servers []string) udpLoss {
	if taskUdpProbes <= 0 {
		return noLossResult()
	}
	count := taskUdpProbes
	if taskUdpProbes >= 4 && taskUdpWait >= time.Second {
		count = max(taskUdpProbes, lossQuickProbes)
	}
	tail := min(lossQuickTail, taskUdpWait)
	step := min(lossQuickStep, max(10*time.Millisecond, taskUdpWait/4))
	window := lossQuickWindow
	if taskUdpWait < time.Second {
		needed := time.Duration(max(count-1, 0))*step + tail + 100*time.Millisecond
		window = min(lossQuickWindow, max(taskUdpWait*2, needed))
	}
	return measureUDPLoss(ctx, node, servers, count, window, step, tail)
}

func callLoss(proxies map[int]C.Proxy) func(at int) int {
	known := make(map[int]*atomic.Int32, len(proxies))
	for at, proxy := range proxies {
		if c, ok := proxy.(calling); ok && c.loss != nil {
			known[at] = c.loss
		}
	}
	return func(at int) int {
		if val := known[at]; val != nil {
			return int(val.Load())
		}
		return -1
	}
}

func lossList(values map[int]int) [][2]int {
	return spreadList(values)
}

func activeServerProxy() C.Proxy {
	proxies := tunnel.Tunnel.Proxies()
	group, ok := proxies[autoGroup].(*adapter.Proxy)
	if !ok {
		return nil
	}
	r, ok := group.ProxyAdapter.(relay)
	if !ok {
		return nil
	}
	name := r.now()
	if name == "" {
		return nil
	}
	return proxies[name]
}

func (r openRequest) examineLoss(ctx context.Context) map[string]any {
	unavailable := map[string]any{"delay": noCalls, "spread": -1, "loss": -1, "sent": 0, "got": 0}
	if len(r.Nodes) == 0 || !r.Everything || len(stunServers) == 0 {
		return unavailable
	}
	node := activeServerProxy()
	if node == nil {
		return unavailable
	}
	res := measureUDPLoss(ctx, node, stunServers, lossProbes, lossWindow, lossInterval, lossTail)
	return map[string]any{
		"delay":  res.DelayMs,
		"spread": res.SpreadMs,
		"loss":   res.LossPct,
		"sent":   res.Sent,
		"got":    res.Got,
	}
}
