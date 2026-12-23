// SPDX-License-Identifier: GPL-3.0-only
// The country of a server, seen through the server itself. A list only says where a server stands, and many a list is
// wrong, so a search for one country asks before anything connects.

package main

import (
	"context"
	"sync/atomic"

	"github.com/metacubex/mihomo/common/utils"
	C "github.com/metacubex/mihomo/constant"
)

// placed is a server that also has to show which country sites see behind it. Nobody asks one that does not answer.
type placed struct {
	C.Proxy
	country *atomic.Pointer[string]
}

func (p placed) URLTest(ctx context.Context, address string, expected utils.IntRanges[uint16]) (uint16, error) {
	delay, err := p.Proxy.URLTest(ctx, address, expected)
	if err != nil || delay == 0 {
		return delay, err
	}
	if found := seen(via(p.Proxy)); found != nil && found.Country != "" {
		p.country.Store(&found.Country)
	}
	return delay, nil
}

// places wraps the outbounds of a check. The answer names the country of a position, or nothing while it is unknown.
func places(proxies map[int]C.Proxy) func(at int) string {
	known := map[int]*atomic.Pointer[string]{}
	for at, proxy := range proxies {
		known[at] = new(atomic.Pointer[string])
		proxies[at] = placed{proxy, known[at]}
	}
	return func(at int) string {
		if country := known[at]; country != nil && country.Load() != nil {
			return *country.Load()
		}
		return ""
	}
}
