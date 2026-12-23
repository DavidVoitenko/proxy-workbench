// SPDX-License-Identifier: GPL-3.0-only
// The switch "Block ads and trackers". It works by names: a connection to a name of the list is refused at once. The list is
// that of Steven Black, https://github.com/StevenBlack/hosts, MIT, packed by release/ads.py. Nothing is downloaded on the phone.

package main

import (
	"bytes"
	"compress/gzip"
	_ "embed"
	"slices"
	"sync/atomic"

	"github.com/metacubex/mihomo/component/trie"
	C "github.com/metacubex/mihomo/constant"
)

var (
	//go:embed ads.gz
	adsPacked []byte
	//go:embed ads.LICENSE
	adsLicense string // travels with the list

	adsBlocked atomic.Int64 // connections of this session
)

// adRule stands before all others. It matches only exact names, as a hosts file does.
type adRule struct {
	names *trie.DomainSet
	keep  []string // sites of the person, which are never blocked
}

func ads() *trie.DomainSet {
	packed, err := gzip.NewReader(bytes.NewReader(adsPacked))
	if err != nil {
		return nil
	}
	names, err := trie.ReadDomainSetBin(packed)
	if err != nil || adsLicense == "" {
		return nil
	}
	return names
}

func (r openRequest) blocking(rules []C.Rule) []C.Rule {
	if !r.BlockAds {
		return rules
	}
	names := ads()
	if names == nil {
		return rules
	}
	return slices.Insert(rules, 0, C.Rule(adRule{names, slices.Concat(r.Domains, r.Direct)}))
}

func (a adRule) Match(m *C.Metadata, _ C.RuleMatchHelper) (bool, string) {
	host := m.RuleHost()
	if host == "" || !a.names.Has(host) || slices.ContainsFunc(a.keep, func(site string) bool { return under(host, site) }) {
		return false, ""
	}
	adsBlocked.Add(1)
	return true, a.Adapter()
}

func (adRule) RuleType() C.RuleType    { return C.DomainSuffix }
func (adRule) Adapter() string         { return "REJECT" }
func (adRule) Payload() string         { return "ads" }
func (adRule) ProviderNames() []string { return nil }
