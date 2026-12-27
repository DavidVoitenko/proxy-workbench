// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"encoding/base64"
	"regexp"
	"slices"
	"strings"
)

var (
	shadowName     = regexp.MustCompile(`^[a-zA-Z0-9_.:-]{1,253}$`)
	shadowPin      = regexp.MustCompile(`^[a-f0-9]{64}$`)
	shadowBrowsers = strings.Fields("chrome firefox safari ios android edge 360 qq random randomized chrome120 firefox120 safari16 " +
		"chrome_psk chrome_psk_shuffle chrome_padding_psk_shuffle chrome_pq chrome_pq_psk")
	shadowKey = regexp.MustCompile(`^mlkem768x25519plus\.(?:native|xorpub|random)\.[01]rtt\.` +
		`(?:100(?:-(?:3[5-9]|[4-9][0-9]|[1-9][0-9]{2,3})){2}\.(?:[0-9]{1,3}-[0-9]{1,4}-[0-9]{1,4}\.){0,11})?` +
		`([a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)*)$`)
)

// Links are normalised by Java. A saved pool can reach the engine without that step.
func validShadow(item map[string]any) bool {
	if v := item["disable-reuse"]; v != nil {
		if _, ok := v.(bool); !ok {
			return false
		}
	}
	if item["shadow-tls-opts"] == nil {
		return true
	}
	opts, ok := item["shadow-tls-opts"].(map[string]any)
	if !ok || item["reality-opts"] != nil {
		return false
	}
	password, _ := opts["password"].(string)
	if password == "" || strings.ContainsAny(password, "\r\n\u0085\u2028\u2029") {
		return false
	}
	if _, given := opts["version"]; !given {
		opts["version"] = int64(2)
	}
	version, _ := opts["version"].(int64)
	if len(opts) != 2 || version < 1 || version > 3 {
		return false
	}
	if (item["type"] == "vless" || item["type"] == "vmess") && item["tls"] != true {
		return false
	}
	if item["type"] == "vmess" {
		// Mihomo requires both fields even for a pool that omitted the defaults.
		if item["alterId"] == nil {
			item["alterId"] = int64(0)
		}
		if item["cipher"] == nil {
			item["cipher"] = "auto"
		}
		aid, ok := item["alterId"].(int64)
		_, hasCipher := item["cipher"].(string)
		if !ok || aid < 0 || aid > 65535 || !hasCipher {
			return false
		}
	}
	if enc := item["encryption"]; enc != nil && enc != "none" && !shadowVLESS(item) {
		return false
	}
	alpn, ok := item["alpn"].([]any)
	if item["alpn"] != nil && !ok {
		return false
	}
	for _, v := range alpn {
		if _, ok := v.(string); !ok {
			return false
		}
	}
	network, ok := item["network"].(string)
	if item["network"] != nil && !ok {
		return false
	}
	switch strings.ToLower(network) {
	case "mkcp", "kcp":
		return false
	case "xhttp", "splithttp":
		x, ok := item["xhttp-opts"].(map[string]any)
		if item["xhttp-opts"] != nil && !ok || x["download-settings"] != nil || len(alpn) == 1 && alpn[0] == "h3" {
			return false
		}
	}
	return shadowTLSOptions(item)
}

func shadowTLSOptions(item map[string]any) bool {
	for _, field := range []string{"sni", "servername", "name-cert-verify"} {
		if item[field] != nil {
			name, _ := item[field].(string)
			if !shadowName.MatchString(name) {
				return false
			}
		}
	}
	if item["skip-cert-verify"] != nil {
		if _, ok := item["skip-cert-verify"].(bool); !ok {
			return false
		}
	}
	if item["fingerprint"] != nil {
		pin, _ := item["fingerprint"].(string)
		if slices.Contains(shadowBrowsers, pin) {
			delete(item, "fingerprint")
			if item["client-fingerprint"] == nil {
				item["client-fingerprint"] = pin
			}
		} else {
			pin = strings.ToLower(strings.Join(strings.Fields(strings.NewReplacer(":", "", "-", "").Replace(pin)), ""))
			if !shadowPin.MatchString(pin) {
				return false
			}
			item["fingerprint"] = pin
		}
	}
	if item["client-fingerprint"] != nil {
		browser, ok := item["client-fingerprint"].(string)
		if !ok {
			return false
		}
		browser = strings.ToLower(browser)
		switch {
		case browser == "none":
			delete(item, "client-fingerprint")
		case slices.Contains(shadowBrowsers, browser):
			item["client-fingerprint"] = browser
		default:
			item["client-fingerprint"] = "chrome"
		}
	}
	if item["ech-opts"] != nil {
		ech, ok := item["ech-opts"].(map[string]any)
		if !ok {
			return false
		}
		if ech["enable"] == nil || ech["enable"] == false {
			delete(item, "ech-opts")
		} else if ech["enable"] != true {
			return false
		} else if ech["config"] != nil {
			config, _ := ech["config"].(string)
			text := strings.NewReplacer("-", "+", "_", "/").Replace(strings.Join(strings.Fields(config), ""))
			raw, err := base64.RawStdEncoding.DecodeString(strings.TrimRight(text, "="))
			if err != nil || len(raw) == 0 {
				return false
			}
			item["ech-opts"] = map[string]any{"enable": true, "config": base64.StdEncoding.EncodeToString(raw)}
		} else if ech["query-server-name"] != nil {
			name, _ := ech["query-server-name"].(string)
			if !shadowName.MatchString(name) {
				return false
			}
		}
	}
	return true
}

func shadowVLESS(item map[string]any) bool {
	enc, _ := item["encryption"].(string)
	match := shadowKey.FindStringSubmatch(enc)
	if match == nil {
		return false
	}
	for _, part := range strings.Split(match[1], ".") {
		if len(part) != 43 && len(part) != 1579 {
			return false
		}
	}
	return true
}

// A public VMess password also lets the first server impersonate the second.
func (r openRequest) unverified(at int, node map[string]any) bool {
	hop := node
	first, paired := node[before].(map[string]any)
	if paired {
		hop = first
	}
	if hop["shadow-tls-opts"] == nil || hop["type"] != "vmess" {
		return nodeUnverified(hop)
	}
	own := !slices.Contains(r.Strangers, at)
	if r.Double != nil {
		if paired {
			own = !slices.Contains(r.Double.Open, at)
		} else {
			own = slices.Contains(r.Double.Own, at)
		}
	}
	return !shadowProtected(hop, own)
}

// The outer certificate belongs to the cover site. Only the inner protocol can prove identity.
func shadowProtected(item map[string]any, own bool) bool {
	switch item["type"] {
	case "vless":
		return shadowVLESS(item)
	case "vmess":
		cipher, _ := item["cipher"].(string)
		return own && slices.Contains([]string{"auto", "aes-128-gcm", "chacha20-poly1305", "aes-128-cfb"}, strings.ToLower(cipher))
	}
	return false
}
