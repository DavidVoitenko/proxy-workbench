// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"fmt"
	"math"
	"slices"
	"strconv"
)

const (
	fnvOffset uint64 = 0xcbf29ce484222325
	fnvPrime  uint64 = 0x100000001b3
	marginMs         = 100
	factor           = 1.5
)

// mix64 computes FNV-1a 64-bit seeded with seed over key, finalized with SplitMix64.
// Matches Spread.java and proxy_workbench/unblock/nodes/spread.py.
func mix64(seed uint64, key string) uint64 {
	h := fnvOffset ^ seed
	for i := 0; i < len(key); i++ {
		h ^= uint64(key[i])
		h *= fnvPrime
	}
	h ^= h >> 30
	h *= 0xbf58476d1ce4e5b9
	h ^= h >> 27
	h *= 0x94d049bb133111eb
	h ^= h >> 31
	return h
}

// goodLimit returns the upper bound of the good-speed band: max(best + 100, round(best * 1.5)).
func goodLimit(best int) int {
	if best <= 0 {
		return 0
	}
	margin := best + marginMs
	ratio := int(math.Round(float64(best) * factor))
	return max(margin, ratio)
}

func nodeSpreadKey(raw map[string]any, at int) string {
	if raw == nil {
		return strconv.Itoa(at)
	}
	kind, _ := raw["type"].(string)
	server, _ := raw["server"].(string)
	port := fmt.Sprint(raw["port"])
	for _, field := range []string{"uuid", "password", "token", "private-key", "username"} {
		if value, ok := raw[field].(string); ok && value != "" {
			return kind + "|" + server + "|" + port + "|" + value
		}
	}
	return kind + "|" + server + "|" + port + "|" + strconv.Itoa(at)
}

// orderGood places nodes within goodLimit(minDelay) first in seed order, followed by slower nodes by delay.
func orderGood(rows []tested, seed uint64, keyOf func(int) string) []tested {
	out := slices.Clone(rows)
	if len(out) <= 1 || seed == 0 {
		slices.SortStableFunc(out, func(a, b tested) int { return a.delay - b.delay })
		return out
	}
	minDelay := 0
	for _, row := range out {
		if row.delay > 0 && (minDelay == 0 || row.delay < minDelay) {
			minDelay = row.delay
		}
	}
	if minDelay == 0 {
		return out
	}
	limit := goodLimit(minDelay)
	var good, slow []tested
	for _, row := range out {
		if row.delay > 0 && row.delay <= limit {
			good = append(good, row)
		} else {
			slow = append(slow, row)
		}
	}
	cmpHash := func(a, b tested) int {
		ha, hb := mix64(seed, keyOf(a.at)), mix64(seed, keyOf(b.at))
		switch {
		case ha < hb:
			return -1
		case ha > hb:
			return 1
		case a.at < b.at:
			return -1
		case a.at > b.at:
			return 1
		default:
			return 0
		}
	}
	slices.SortFunc(good, cmpHash)
	slices.SortFunc(slow, func(a, b tested) int {
		if a.delay != b.delay {
			return a.delay - b.delay
		}
		return cmpHash(a, b)
	})
	return append(good, slow...)
}
