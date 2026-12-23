//go:build !android

// SPDX-License-Identifier: GPL-3.0-only
// Only for release/ads.py on the computer that renews the list: packs the names of a hosts file. The core of the phone does
// not contain this file.

package main

import (
	"bufio"
	"compress/gzip"
	"io"
	"net/netip"
	"os"
	"strings"

	"github.com/metacubex/mihomo/component/trie"
)

const adsFlag = "--ads"

func init() {
	if len(os.Args) == 2 && os.Args[1] == adsFlag {
		if packAds(os.Stdin, os.Stdout) != nil {
			os.Exit(1)
		}
		os.Exit(0)
	}
}

// adNames takes the lines "0.0.0.0 name" and leaves out comments, names of the computer itself and addresses.
func adNames(hosts io.Reader) (names []string, err error) {
	lines := bufio.NewScanner(hosts)
	for lines.Scan() {
		text, _, _ := strings.Cut(lines.Text(), "#")
		words := strings.Fields(text)
		if len(words) != 2 || words[0] != "0.0.0.0" || !strings.Contains(words[1], ".") {
			continue
		}
		if _, err := netip.ParseAddr(words[1]); err != nil && validHost(words[1]) {
			names = append(names, strings.ToLower(words[1]))
		}
	}
	return names, lines.Err()
}

func validHost(name string) bool {
	return len(name) <= 253 && strings.Trim(strings.ToLower(name), "abcdefghijklmnopqrstuvwxyz0123456789-._") == "" && !strings.HasPrefix(name, ".")
}

func packAds(from io.Reader, to io.Writer) error {
	names, err := adNames(from)
	if err != nil {
		return err
	}
	var set trie.DomainSetBuilder
	for _, name := range names {
		if err := set.Insert(name); err != nil {
			return err
		}
	}
	packed, err := gzip.NewWriterLevel(to, gzip.BestCompression) // without a time, so the same list gives the same bytes
	if err != nil {
		return err
	}
	if err = set.Build().WriteBin(packed); err != nil {
		return err
	}
	return packed.Close()
}
