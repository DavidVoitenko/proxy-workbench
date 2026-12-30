// SPDX-License-Identifier: GPL-3.0-only
// Lists of this project that come from a mirror. GitHub hands them out itself, and TLS proves that. A mirror is somebody
// else, and it could hand out a list of its own servers under our name. So the first line of every list is signed:
//
//	# signed 1 fresh.txt 2026-12-24T03:00:00Z 50 <hash>,<hash>,... <signature>
//
// Each hash belongs to the next 50 lines, so the beginning of a list that a network has cut can be proved as well. The same
// rule is in proxy_workbench/unblock/nodes/signed_list.py.
//
// A mirror can also hand out a true list of last month, or only its beginning. Such a list is not whole: another address is
// asked, and it is used only when nobody has a better one.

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
	"time"
)

// GitHub makes a new list every three hours. After three days without one a mirror has forgotten us, or wants to.
const signedFresh = 3 * 24 * time.Hour

var signedNow = time.Now // a variable for the tests

// listKeys may sign. The second lies apart, for the day when the first is lost.
var listKeys = []string{
	"5c17fd1c5b7dd65399b428a45fb2413a8f8482d8c7f8febe8c2016ab551586b9",
	"0f5715a28186e765c98cbfc10b465622171488831e56ac52f8fb87f9614f96dc",
}

var (
	ourList    = regexp.MustCompile(`^(?i:https)://[^/]+/(?:[^?#]+/)?DavidVoitenko/proxy-workbench[@/]servers/((?:fresh|servers/[A-Z]{2})\.txt)$`)
	ownList    = regexp.MustCompile(`^(?i:https)://(?i:raw\.githubusercontent\.com)/DavidVoitenko/proxy-workbench/servers/((?:fresh|servers/[A-Z]{2})\.txt)$`)
	signedHead = regexp.MustCompile(`^(# signed 1 (\S+) (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (\d{1,4}) ([0-9a-f,]*)) ([A-Za-z0-9+/]{86}==)$`)
)

// signedPath tells which list of ours this address of a mirror means. Empty: nothing has to be proved.
func signedPath(address string) string {
	if ownList.MatchString(address) {
		return "" // Only our own folder there. The copy of somebody else on GitHub is a mirror as well.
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
	lines, err := strconv.Atoi(string(found[4]))
	if err != nil || lines < 1 {
		return nil, false
	}
	signature, err := base64.StdEncoding.DecodeString(string(found[6]))
	if err != nil || !signedByUs(found[1], signature) {
		return nil, false
	}
	sure, hashes := 0, strings.Split(string(found[5]), ",")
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

// signedWhole tells whether sure, the proved part of raw, is all of a list that is still fresh.
func signedWhole(raw, sure []byte) bool {
	first, _, _ := bytes.Cut(raw, []byte("\n"))
	found := signedHead.FindSubmatch(first)
	if found == nil {
		return false
	}
	made, err := time.Parse(time.RFC3339, string(found[3]))
	lines, bad := strconv.Atoi(string(found[4]))
	if err != nil || bad != nil || lines < 1 || signedNow().Sub(made) >= signedFresh {
		return false
	}
	rows := bytes.Count(sure, []byte("\n"))
	if len(sure) > 0 && sure[len(sure)-1] != '\n' {
		rows++
	}
	return (rows+lines-1)/lines == bytes.Count(found[5], []byte(","))+1
}
