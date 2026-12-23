// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"encoding/json"
	"fmt"
	"net"
	"net/http"
	"strconv"
	"sync/atomic"
	"testing"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/adapter/outbound"
	C "github.com/metacubex/mihomo/constant"
	"github.com/metacubex/mihomo/listener"
)

type udpFarSide struct{ farSide }

func (udpFarSide) HandleUDPPacket(packet C.UDPPacket, m *C.Metadata) {
	payload := append([]byte(nil), packet.Data()...)
	go func() {
		defer packet.Drop()
		if m == nil || m.UDPAddr() == nil {
			return
		}
		target, err := net.ListenPacket("udp4", "127.0.0.1:0")
		if err != nil {
			return
		}
		defer target.Close()
		if _, err := target.WriteTo(payload, m.UDPAddr()); err != nil {
			return
		}
		_ = target.SetReadDeadline(time.Now().Add(300 * time.Millisecond))
		buf := make([]byte, 2048)
		n, addr, err := target.ReadFrom(buf)
		if err != nil {
			return
		}
		_, _ = packet.WriteBack(buf[:n], addr)
	}()
}

func TestTaskVideoBoundedAndMetered(t *testing.T) {
	var sent atomic.Int64
	var hits atomic.Int32
	server := trusted(t, func(w http.ResponseWriter, r *http.Request) {
		hits.Add(1)
		want, _ := strconv.Atoi(r.URL.Query().Get("bytes"))
		if want <= 0 {
			want = 5_000_000
		}
		if want > 2_000_000 {
			want = 2_000_000
		}
		sent.Store(int64(want))
		w.Write(make([]byte, want))
	})
	swap(t, &speedSources, []speedSource{{Name: "task-test", Down: server.URL + "/?bytes=%d"}})
	swap(t, &taskVideoBytes, int64(1_000_000))
	swap(t, &taskVideoWait, 2*time.Second)

	kbps := measureTaskVideo(context.Background(), loopback)
	if kbps <= 0 {
		t.Fatalf("expected positive kbps, got %d", kbps)
	}
	if got := sent.Load(); got > 1_000_000 {
		t.Fatalf("video probe requested %d bytes, over 1 MB cap", got)
	}

	// Broken short burst returns 0.
	broken := trusted(t, func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Length", "1000000")
		_, _ = w.Write(make([]byte, 32<<10))
	})
	swap(t, &speedSources, []speedSource{{Name: "broken", Down: broken.URL + "/?bytes=%d"}})
	if got := measureTaskVideo(context.Background(), loopback); got != 0 {
		t.Fatalf("expected 0 for short broken burst, got %d", got)
	}

	// Metered network skips downloads completely.
	hits.Store(0)
	swap(t, &speedSources, []speedSource{{Name: "task-test", Down: server.URL + "/?bytes=%d"}})
	req := openRequest{Task: "video", TaskMetered: true}
	direct := adapter.NewProxy(outbound.NewDirect())
	ordered, kbpsMap, _, _, _, matched := req.evaluateTask(context.Background(), map[int]C.Proxy{0: direct}, []int{0}, nil)
	if !matched || len(ordered) != 1 || ordered[0] != 0 || len(kbpsMap) != 0 || hits.Load() != 0 {
		t.Fatalf("metered video downloaded unexpectedly: hits=%d matched=%v kbps=%v", hits.Load(), matched, kbpsMap)
	}
}

func TestTaskUDPDelayAndSpread(t *testing.T) {
	swap(t, &taskUdpProbes, 4)
	swap(t, &taskUdpWait, 300*time.Millisecond)
	direct := adapter.NewProxy(outbound.NewDirect())

	steady := stun(t, func(q []byte) []byte {
		time.Sleep(15 * time.Millisecond)
		return success(q)
	})
	var n atomic.Int32
	jittery := stun(t, func(q []byte) []byte {
		if n.Add(1)%2 == 0 {
			time.Sleep(110 * time.Millisecond)
		} else {
			time.Sleep(10 * time.Millisecond)
		}
		return success(q)
	})

	sd, ss, _ := measureTaskUDP(context.Background(), direct, []string{steady})
	jd, js, _ := measureTaskUDP(context.Background(), direct, []string{jittery})
	if sd <= 0 || jd <= 0 {
		t.Fatalf("expected positive UDP delays, got steady=%d jittery=%d", sd, jd)
	}
	if ss >= js {
		t.Fatalf("expected steady spread (%d) < jittery spread (%d)", ss, js)
	}
	if d, s, _ := measureTaskUDP(context.Background(), connectionsOnly{direct}, []string{steady}); d != noCalls || s != -1 {
		t.Fatalf("connections-only proxy should fail UDP: d=%d s=%d", d, s)
	}
}

func TestTaskCheckAndFallback(t *testing.T) {
	origin(t)
	swap(t, &nodeTimeout, 2*time.Second)
	swap(t, &taskUdpProbes, 3)
	swap(t, &taskUdpWait, 200*time.Millisecond)
	swap(t, &stunServers, []string{stun(t, success)})

	all := nodes(t)
	raw0, _ := json.Marshal(all[0])
	tcpNode := parsed(t, string(raw0))
	tcpNode["udp"] = false

	// Dedicated Shadowsocks loopback server with UDP relay enabled.
	port := freePort(t)
	inbound, err := listener.ParseListener(map[string]any{
		"type": "shadowsocks", "name": "task-udp-ss", "listen": "127.0.0.1",
		"port": fmt.Sprint(port), "cipher": "2022-blake3-aes-128-gcm",
		"password": "AAAAAAAAAAAAAAAAAAAAAA==", "udp": true,
	})
	if err != nil {
		t.Fatal(err)
	}
	if err := inbound.Listen(udpFarSide{}); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { inbound.Close() })
	udpNode := map[string]any{
		"type": "ss", "server": "127.0.0.1", "port": float64(port),
		"cipher": "2022-blake3-aes-128-gcm", "password": "AAAAAAAAAAAAAAAAAAAAAA==", "udp": true,
	}

	list := []map[string]any{tcpNode, udpNode}
	reports, result := checked(t, openRequest{Nodes: list, Pick: -1, Task: "calls"})
	last := reports[len(reports)-1]
	hasUdp1, hasSpread1 := false, false
	for _, row := range last.Udp {
		if row[0] == 1 && row[1] > 0 {
			hasUdp1 = true
		}
	}
	for _, row := range last.Spread {
		if row[0] == 1 && row[1] >= 0 {
			hasSpread1 = true
		}
	}
	if result != '+' || last.Now != 1 || last.TaskMissed || !hasUdp1 || !hasSpread1 {
		t.Fatalf("expected node 1 with UDP and spread to win, got result=%q now=%d missed=%v udp=%v spread=%v", result, last.Now, last.TaskMissed, last.Udp, last.Spread)
	}

	// When no server fits, connect as usual and set TaskMissed.
	list[1]["udp"] = false
	reports, result = checked(t, openRequest{Nodes: list, Pick: -1, Task: "calls"})
	last = reports[len(reports)-1]
	if result != '+' || last.Now < 0 || !last.TaskMissed {
		t.Fatalf("expected fallback with TaskMissed=true, got result=%q now=%d missed=%v", result, last.Now, last.TaskMissed)
	}
}

func TestPilotKeepsTaskOnSpare(t *testing.T) {
	origin(t)
	swap(t, &taskUdpProbes, 2)
	swap(t, &taskUdpWait, 150*time.Millisecond)
	swap(t, &stunServers, []string{stun(t, success)})

	direct := adapter.NewProxy(outbound.NewDirect())
	list, _ := lines(t, 2)
	learnt := func(second C.Proxy) *pilot {
		p := &pilot{
			request: openRequest{Nodes: list, Task: "calls"},
			members: map[int]C.Proxy{0: connectionsOnly{direct}, 1: second},
			rows:    []tested{{at: 0, delay: 40}, {at: 1, delay: 80}},
			cut:     map[int]bool{},
			fits:    make(chan map[int]int, 1),
		}
		p.running = true
		p.learnTask()
		p.running = false
		p.fitted(<-p.fits)
		return p
	}
	p := learnt(direct)
	if ranked := p.rankForTask(p.ranked()); len(ranked) != 2 || ranked[0] != 1 || p.taskMissed {
		t.Fatalf("expected spare rank [1 0] without taskMissed, got %v missed=%v", ranked, p.taskMissed)
	}
	// The next question comes much later, and a change of the server asks nobody at all.
	p.running = true
	if p.learnTask(); len(p.fits) != 0 || time.Since(p.learnt) > time.Second {
		t.Fatal("measured again at once")
	}
	swap(t, &stunServers, []string{"192.0.2.1:3478"})
	began := time.Now()
	if ranked := p.rankForTask(p.ranked()); ranked[0] != 1 || time.Since(began) > 50*time.Millisecond {
		t.Fatal("a change of the server waits for measurements", time.Since(began))
	}
	swap(t, &stunServers, []string{stun(t, success)})
	// Fallback when neither spare carries UDP.
	p = learnt(connectionsOnly{direct})
	if ranked := p.rankForTask(p.ranked()); len(ranked) != 2 || ranked[0] != 0 || !p.taskMissed {
		t.Fatalf("expected fallback [0 1] with taskMissed=true, got %v missed=%v", ranked, p.taskMissed)
	}
	// Nobody has measured yet: the order of the answers counts, and nothing is said about the task.
	p.fit = nil
	if ranked := p.rankForTask(p.ranked()); ranked[0] != 0 || p.taskMissed {
		t.Fatal(ranked, p.taskMissed)
	}
}

func TestChosenPairsForTask(t *testing.T) {
	pairs := []couple{
		{First: 0, Second: 2, MS: 40, whole: 100 * time.Millisecond, kbps: 1000, udpMs: 120, spreadMs: 90},
		{First: 1, Second: 3, MS: 60, whole: 150 * time.Millisecond, kbps: 8000, udpMs: 90, spreadMs: 15},
	}
	got, matched := chosenPairsForTask(pairs, "video", false)
	if !matched || got[0].First != 1 {
		t.Fatalf("video should prefer faster pair: matched=%v got=%v", matched, got)
	}
	got, matched = chosenPairsForTask(pairs, "video", true)
	if !matched || got[0].First != 0 {
		t.Fatalf("metered video should keep default order: matched=%v got=%v", matched, got)
	}
	got, matched = chosenPairsForTask(pairs, "calls", false)
	if !matched || got[0].First != 1 {
		t.Fatalf("calls should prefer steady pair: matched=%v got=%v", matched, got)
	}
	// None fits games spread limit -> fallback keeps all valid pairs.
	unfit := []couple{
		{First: 0, Second: 2, MS: 40, whole: 100 * time.Millisecond, udpMs: 250, spreadMs: 90},
		{First: 1, Second: 3, MS: 60, whole: 150 * time.Millisecond, udpMs: 210, spreadMs: 80},
	}
	got, matched = chosenPairsForTask(unfit, "games", false)
	if matched || len(got) != 2 {
		t.Fatalf("expected fallback preserving pairs: matched=%v got=%v", matched, got)
	}
}

func TestTaskAsksOnlyWhenThereIsAChoice(t *testing.T) {
	if asksForTask(0, true) || asksForTask(1, false) || !asksForTask(1, true) || !asksForTask(2, false) {
		t.Fatal("a connection with one server is measured again, or a check is not")
	}
}
