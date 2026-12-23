// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"context"
	"io"
	"net"
	"net/http"
	"strconv"
	"sync"
	"testing"
	"time"
)

// pipe is a slow line: all connections share its speed, and every byte is late by `late`.
type pipe struct {
	rate float64 // bytes per second
	late time.Duration
	lock sync.Mutex
	free time.Time
}

func (l *pipe) due(size int) time.Time {
	l.lock.Lock()
	defer l.lock.Unlock()
	if now := time.Now(); l.free.Before(now) {
		l.free = now
	}
	l.free = l.free.Add(time.Duration(float64(size) / l.rate * float64(time.Second)))
	return l.free.Add(l.late)
}

func (l *pipe) carry(to, from net.Conn) {
	type piece struct {
		body []byte
		at   time.Time
	}
	way := make(chan piece, max(3, int(l.rate*2*l.late.Seconds()/speedLanes/(8<<10)*1.5))) // the window of TCP
	go func() {
		defer close(way)
		for {
			body := make([]byte, 8<<10)
			n, err := from.Read(body)
			if n > 0 {
				way <- piece{body[:n], l.due(n)}
			}
			if err != nil {
				return
			}
		}
	}()
	for next := range way {
		time.Sleep(time.Until(next.at))
		if _, err := to.Write(next.body); err != nil {
			break
		}
	}
	from.Close()
	to.Close()
	for range way {
	}
}

func shaped(down, up *pipe) dialing {
	return func(_ context.Context, host string, port int) (net.Conn, error) {
		far, err := net.Dial("tcp", net.JoinHostPort(host, strconv.Itoa(port)))
		if err != nil {
			return nil, err
		}
		gate, _ := net.Listen("tcp", "127.0.0.1:0")
		near, err := net.Dial("tcp", gate.Addr().String())
		inside, _ := gate.Accept()
		gate.Close()
		go up.carry(far, inside)
		go down.carry(inside, far)
		return near, err
	}
}

// A second method: the line itself is known. The first second of the way up is a part of the time, so that number may be lower.
func TestSpeedOfKnownLine(t *testing.T) {
	server := trusted(t, func(w http.ResponseWriter, r *http.Request) {
		if r.Method == http.MethodPost {
			io.Copy(io.Discard, r.Body)
			return
		}
		size, _ := strconv.Atoi(r.URL.Query().Get("bytes"))
		w.Write(make([]byte, size))
	})
	swap(t, &speedSources, []speedSource{{Name: "far", Down: server.URL + "/?bytes=%d", Up: server.URL}})
	swap(t, &speedTime, 5*time.Second)
	dial := shaped(&pipe{rate: 8e6 / 8, late: 50 * time.Millisecond}, &pipe{rate: 4e6 / 8, late: 50 * time.Millisecond})
	var last map[string]any
	newSpeedometer(dial).run(context.Background(), func(answer map[string]any) { last = answer })
	down, _ := last["down"].(int)
	up, _ := last["up"].(int)
	delay, _ := last["delay"].(int)
	if down < 6_000 || down > 10_000 || up < 1_500 || up > 6_000 || delay < 100 || delay > 400 {
		t.Fatal("8 and 4 Mbit/s with 100 ms became", last)
	}
}

// Filters let a burst through and then end the connection. A burst is no speed, and "enough for 4K" would be a lie.
func TestSpeedOfBrokenLine(t *testing.T) {
	for _, whole := range []bool{false, true} {
		server := trusted(t, func(w http.ResponseWriter, r *http.Request) {
			size, _ := strconv.Atoi(r.URL.Query().Get("bytes"))
			if size > 1 && !whole { // it ends in the middle
				size = 100_000
				w.Header().Set("Content-Length", strconv.Itoa(speedDown/speedLanes))
			}
			w.Write(make([]byte, size))
		})
		swap(t, &speedSources, []speedSource{{Name: "broken", Down: server.URL + "/?bytes=%d"}})
		var last map[string]any
		newSpeedometer(loopback).run(context.Background(), func(answer map[string]any) { last = answer })
		if (last["down"] != nil) != whole || (last["delay"] != nil) != whole {
			t.Fatal(whole, last)
		}
	}
}
