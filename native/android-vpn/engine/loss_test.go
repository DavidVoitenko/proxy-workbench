// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"net"
	"sync/atomic"
	"testing"
	"time"

	"github.com/metacubex/mihomo/adapter"
	"github.com/metacubex/mihomo/adapter/outbound"
	C "github.com/metacubex/mihomo/constant"
)

func TestLossDropsEveryThird(t *testing.T) {
	direct := adapter.NewProxy(outbound.NewDirect())
	var seq atomic.Int32
	server := stun(t, func(q []byte) []byte {
		if seq.Add(1)%3 == 0 {
			return nil
		}
		return success(q)
	})
	began := time.Now()
	res := measureUDPLoss(context.Background(), direct, []string{server}, 20, 2*time.Second, 20*time.Millisecond, 250*time.Millisecond)
	took := time.Since(began)
	if res.Sent != 20 {
		t.Fatalf("expected 20 sent, got %+v", res)
	}
	if res.Got < 13 || res.Got > 14 {
		t.Fatalf("expected 13-14 replies, got %+v", res)
	}
	if res.LossPct < 30 || res.LossPct > 35 {
		t.Fatalf("expected 30-35%% loss, got %+v", res)
	}
	if res.DelayMs <= 0 || res.SpreadMs < 0 {
		t.Fatalf("expected positive delay and non-negative spread, got %+v", res)
	}
	if took > 2200*time.Millisecond {
		t.Fatalf("loss probe exceeded window bound: %v", took)
	}
}

func TestLossTwoOperatorsOneSilent(t *testing.T) {
	direct := adapter.NewProxy(outbound.NewDirect())
	silent := stun(t, func([]byte) []byte { return nil })
	good := stun(t, success)
	res := measureUDPLoss(context.Background(), direct, []string{silent, good}, 20, 2*time.Second, 15*time.Millisecond, 200*time.Millisecond)
	if res.DelayMs <= 0 || res.Got <= 0 || res.LossPct != 0 {
		t.Fatalf("silent second operator must not produce false loss: %+v", res)
	}
}

func TestLossTwoOperatorsBothAnswer(t *testing.T) {
	direct := adapter.NewProxy(outbound.NewDirect())
	var hitA, hitB atomic.Int32
	fast := stun(t, func(q []byte) []byte {
		hitA.Add(1)
		return success(q)
	})
	slow := stun(t, func(q []byte) []byte {
		hitB.Add(1)
		time.Sleep(25 * time.Millisecond)
		return success(q)
	})
	res := measureUDPLoss(context.Background(), direct, []string{fast, slow}, 20, 2*time.Second, 15*time.Millisecond, 250*time.Millisecond)
	if hitA.Load() == 0 || hitB.Load() == 0 {
		t.Fatalf("expected both operators probed, got a=%d b=%d", hitA.Load(), hitB.Load())
	}
	if res.Sent != 20 || res.Got != 20 || res.LossPct != 0 {
		t.Fatalf("expected 20/20 with 0%% loss, got %+v", res)
	}
	if res.SpreadMs < 15 {
		t.Fatalf("expected spread >= 15 ms, got %+v", res)
	}
}

func TestLossNeverPastServer(t *testing.T) {
	direct := adapter.NewProxy(outbound.NewDirect())
	var hits atomic.Int32
	server := stun(t, func(q []byte) []byte {
		hits.Add(1)
		return success(q)
	})
	res := measureUDPLoss(context.Background(), connectionsOnly{direct}, []string{server}, 20, time.Second, 15*time.Millisecond, 150*time.Millisecond)
	if res.DelayMs != noCalls || res.LossPct != -1 || res.Sent != 0 || res.Got != 0 {
		t.Fatalf("connections-only proxy should report no UDP: %+v", res)
	}
	swap(t, &stunServers, []string{server})
	exam := openRequest{}.examineLoss(context.Background())
	if exam["delay"] != noCalls || exam["loss"] != -1 {
		t.Fatalf("examineLoss without nodes should return unavailable: %+v", exam)
	}
	if hits.Load() != 0 {
		t.Fatalf("sent %d packets past the server", hits.Load())
	}
}

func TestLossBoundedInTimeAndBytes(t *testing.T) {
	direct := adapter.NewProxy(outbound.NewDirect())
	silent := stun(t, func([]byte) []byte { return nil })
	began := time.Now()
	res := measureUDPLoss(context.Background(), direct, []string{silent}, 20, 250*time.Millisecond, 30*time.Millisecond, 200*time.Millisecond)
	if took := time.Since(began); took > 700*time.Millisecond {
		t.Fatalf("silent server waited too long: %v", took)
	}
	if res.DelayMs != noCalls || res.LossPct != 100 || res.Got != 0 || res.Sent <= 0 {
		t.Fatalf("expected 100%% loss on silent server, got %+v", res)
	}

	// Oversized garbage replies stop once lossMaxBytes is reached.
	swap(t, &lossMaxBytes, 3000)
	var sentByServer atomic.Int32
	noisy := stun(t, func(q []byte) []byte {
		sentByServer.Add(1)
		return make([]byte, 1200)
	})
	_ = measureUDPLoss(context.Background(), direct, []string{noisy}, 20, time.Second, 20*time.Millisecond, 200*time.Millisecond)
	if sentByServer.Load() > 10 {
		t.Fatalf("expected byte cap to stop burst early, server saw %d packets", sentByServer.Load())
	}
}

type lossProxy struct {
	C.Proxy
	dropEvery int32
	delay     time.Duration
	seq       atomic.Int32
}

type lossPacketConn struct {
	C.PacketConn
	parent *lossProxy
}

func (c *lossPacketConn) WriteTo(p []byte, addr net.Addr) (int, error) {
	if c.parent.dropEvery > 0 && c.parent.seq.Add(1)%c.parent.dropEvery == 0 {
		return len(p), nil
	}
	if c.parent.delay > 0 {
		time.Sleep(c.parent.delay)
	}
	return c.PacketConn.WriteTo(p, addr)
}

func (p *lossProxy) ListenPacketContext(ctx context.Context, m *C.Metadata) (C.PacketConn, error) {
	conn, err := p.Proxy.ListenPacketContext(ctx, m)
	if err != nil {
		return nil, err
	}
	return &lossPacketConn{PacketConn: conn, parent: p}, nil
}

func TestTaskPrefersLosslessWhenAlike(t *testing.T) {
	swap(t, &taskUdpProbes, 10)
	swap(t, &taskUdpWait, 300*time.Millisecond)
	swap(t, &stunServers, []string{stun(t, success)})
	direct := adapter.NewProxy(outbound.NewDirect())
	fastLossy := &lossProxy{Proxy: direct, dropEvery: 3, delay: 5 * time.Millisecond}
	steadyClean := &lossProxy{Proxy: direct, dropEvery: 0, delay: 15 * time.Millisecond}

	if taskFits("calls", 0, 50, 10, 6) || !taskFits("calls", 0, 50, 10, 5) {
		t.Fatal("calls taskFits loss threshold must reject >5% and accept <=5%")
	}
	if taskFits("games", 0, 50, 10, 6) || !taskFits("games", 0, 50, 10, 5) {
		t.Fatal("games taskFits loss threshold must reject >5% and accept <=5%")
	}

	for _, task := range []string{"calls", "games"} {
		ordered, _, udp, _, loss, matched := (openRequest{Task: task}).evaluateTask(
			context.Background(),
			map[int]C.Proxy{0: fastLossy, 1: steadyClean},
			[]int{0, 1},
			nil,
		)
		if !matched || len(ordered) != 2 || ordered[0] != 1 {
			t.Fatalf("%s should prefer lossless proxy 1: ordered=%v matched=%v udp=%v loss=%v", task, ordered, matched, udp, loss)
		}
		if loss[0] < 20 || loss[1] != 0 {
			t.Fatalf("%s unexpected loss map: %v", task, loss)
		}
	}
}

func TestCallsCheckReportsLoss(t *testing.T) {
	swap(t, &stunTime, 150*time.Millisecond)
	var seq atomic.Int32
	server := stun(t, func(q []byte) []byte {
		if seq.Add(1)%3 == 0 {
			return nil
		}
		return success(q)
	})
	swap(t, &stunServers, []string{server})
	direct := adapter.NewProxy(outbound.NewDirect())
	proxies := map[int]C.Proxy{0: udpTestProxy{Proxy: direct, delay: 25}}
	udp := callTimes(proxies)
	loss := callLoss(proxies)
	_, _ = proxies[0].URLTest(context.Background(), "", nil)
	if d := udp(0); d <= 0 {
		t.Fatalf("expected positive udp delay, got %d", d)
	}
	if pct := loss(0); pct < 20 || pct > 45 {
		t.Fatalf("expected 20-45%% loss, got %d", pct)
	}
}

// The greeting of a far server delays only what is sent before its end. It says nothing about calls.
func TestLossForgetsTheGreeting(t *testing.T) {
	direct := adapter.NewProxy(outbound.NewDirect())
	var seq atomic.Int32
	server := stun(t, func(q []byte) []byte {
		if seq.Add(1) == 1 {
			time.Sleep(300 * time.Millisecond)
		}
		return success(q)
	})
	res := measureUDPLoss(context.Background(), direct, []string{server}, 10, 1200*time.Millisecond, 20*time.Millisecond, 200*time.Millisecond)
	if res.Sent != 10 || res.Got != 10 || res.LossPct != 0 || res.SpreadMs > 60 {
		t.Fatalf("the greeting is counted: %+v", res)
	}
}
