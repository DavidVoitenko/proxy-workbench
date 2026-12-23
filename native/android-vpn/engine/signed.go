// SPDX-License-Identifier: GPL-3.0-only
// Lists of this project that come from a mirror. GitHub hands them out itself, and TLS proves that. A mirror is somebody
// else, and it could hand out a list of its own servers under our name. So the first line of every list is signed:
//
//	# signed 1 fresh.txt 2026-12-24T03:00:00Z 50 <hash>,<hash>,... <signature>
//
// Each hash belongs to the next 50 lines, so the beginning of a list that a network has cut can be proved as well. The same
// rule is in proxy_workbench/unblock/nodes/signed_list.py.

package main

import (
	"bytes"
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"regexp"
	"strconv"
	"strings"
)

// listKeys may sign. The second lies apart, for the day when the first is lost.
var listKeys = []string{
	"5c17fd1c5b7dd65399b428a45fb2413a8f8482d8c7f8febe8c2016ab551586b9",
	"0f5715a28186e765c98cbfc10b465622171488831e56ac52f8fb87f9614f96dc",
}

var (
	ourList    = regexp.MustCompile(`^https://[^/]+/(?:gh/)?DavidVoitenko/proxy-workbench[@/]servers/((?:fresh|servers/[A-Z]{2})\.txt)$`)
	signedHead = regexp.MustCompile(`^(# signed 1 (\S+) \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ (\d{1,4}) ([0-9a-f,]*)) ([A-Za-z0-9+/]{86}==)$`)
)

// signedPath tells which list of ours this address of a mirror means. Empty: nothing has to be proved.
func signedPath(address string) string {
	if strings.HasPrefix(address, "https://raw.githubusercontent.com/") {
		return ""
	}
	if found := ourList.FindStringSubmatch(address); found != nil {
		return found[1]
	}
	return ""
}

// proved returns the part of the list that is surely ours, without its first line, and false when it is not ours at all.
func proved(path string, raw []byte) ([]byte, bool) {
	first, body, _ := bytes.Cut(raw, []byte("\n"))
	found := signedHead.FindSubmatch(first)
	if found == nil || string(found[2]) != path {
		return nil, false
	}
	lines, err := strconv.Atoi(string(found[3]))
	if err != nil || lines < 1 {
		return nil, false
	}
	signature, err := base64.StdEncoding.DecodeString(string(found[5]))
	if err != nil || !signedByUs(found[1], signature) {
		return nil, false
	}
	sure, hashes := 0, strings.Split(string(found[4]), ",")
	for at := 0; sure < len(body); at++ {
		end := sure
		for range lines {
			next := bytes.IndexByte(body[end:], '\n')
			if next < 0 {
				end = len(body)
				break
			}
			end += next + 1
		}
		if at >= len(hashes) {
			return nil, false
		}
		if sum := sha256.Sum256(body[sure:end]); hex.EncodeToString(sum[:16]) != hashes[at] {
			if end == len(body) { // the network has cut it here
				break
			}
			return nil, false
		}
		sure = end
	}
	return body[:sure], true
}

func signedByUs(message, signature []byte) bool {
	for _, text := range listKeys {
		if key, err := hex.DecodeString(text); err == nil && len(key) == ed25519.PublicKeySize && ed25519.Verify(key, message, signature) {
			return true
		}
	}
	return false
}
