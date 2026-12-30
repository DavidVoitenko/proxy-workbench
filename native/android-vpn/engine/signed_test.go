// SPDX-License-Identifier: GPL-3.0-only

package main

import (
	"bytes"
	_ "embed"
	"testing"
	"time"
)

//go:embed testdata/signed_list.txt
var signedSample []byte // written by tests/unblock/nodes/test_signed_list.py

const sampleKey = "03a107bff3ce10be1d70dd18e74bc09967e4d6309ba50d5f1ddc8664125531b8"

func TestSignedList(t *testing.T) {
	swap(t, &listKeys, []string{sampleKey})
	_, body, _ := bytes.Cut(signedSample, []byte("\n"))
	if sure, ours := proved("fresh.txt", signedSample); !ours || !bytes.Equal(sure, body) {
		t.Fatal("the whole list", ours, len(sure))
	}
	if sure, ours := proved("fresh.txt", signedSample[:len(signedSample)*2/3]); !ours || !bytes.HasPrefix(body, sure) || bytes.Count(sure, []byte("\n"))%50 != 0 || len(sure) == 0 {
		t.Fatal("a list that was cut", ours, len(sure))
	}
	made := time.Date(2026, 12, 23, 18, 0, 0, 0, time.UTC)
	part, _ := proved("fresh.txt", signedSample[:len(signedSample)*2/3])
	for name, c := range map[string]struct {
		sure  []byte
		after time.Duration
		whole bool
	}{
		"new":             {body, time.Hour, true},
		"a clock behind":  {body, -48 * time.Hour, true},
		"last month":      {body, 30 * 24 * time.Hour, false},
		"only its begin":  {part, time.Hour, false},
		"nothing of this": {nil, time.Hour, false},
	} {
		swap(t, &signedNow, func() time.Time { return made.Add(c.after) })
		if signedWhole(signedSample, c.sure) != c.whole {
			t.Error(name)
		}
	}
	for name, raw := range map[string][]byte{
		"no signature":              body,
		"nothing":                   nil,
		"a server of somebody else": bytes.Replace(signedSample, []byte("server7.example"), []byte("serverX.example"), 1),
		"another time":              bytes.Replace(signedSample, []byte("18:00:00Z"), []byte("19:00:00Z"), 1),
		"more servers behind ours":  append(bytes.Clone(signedSample), bytes.Repeat(body[:600], 9)...),
	} {
		if _, ours := proved("fresh.txt", raw); ours {
			t.Error(name)
		}
	}
	if _, ours := proved("servers/DE.txt", signedSample); ours {
		t.Error("one list stands for another")
	}
	for address, path := range map[string]string{
		"https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt":                    "",
		"https://raw.githubusercontent.com/somebody/copy/main/DavidVoitenko/proxy-workbench/servers/fresh.txt": "fresh.txt",
		"https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/fresh.txt":                              "fresh.txt",
		"https://cdn.statically.io/gh/DavidVoitenko/proxy-workbench/servers/servers/DE.txt":                    "servers/DE.txt",
		"https://testingcf.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/servers/NL.txt":               "servers/NL.txt",
		"https://proxyworkbench.com/gh/DavidVoitenko/proxy-workbench/servers/fresh.txt":                        "fresh.txt",
		"https://files.example.org/pwb/DavidVoitenko/proxy-workbench/servers/fresh.txt":                        "fresh.txt",
		"HTTPS://files.example.org/pwb/DavidVoitenko/proxy-workbench/servers/fresh.txt":                        "fresh.txt",
		"https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt":                        "",
		"https://cdn.jsdelivr.net/gh/somebody/lists@main/fresh.txt":                                            "",
	} {
		if found := signedPath(address); found != path {
			t.Error(address, found)
		}
	}
}

func TestForgedMirrorLosesToTheNextOne(t *testing.T) {
	swap(t, &nextMirror, 150*time.Millisecond)
	swap(t, &listKeys, []string{sampleKey})
	// The sample has a date. Three days later it is an old list, and the phone looks for a newer one.
	swap(t, &signedNow, func() time.Time { return time.Date(2026, 12, 23, 19, 0, 0, 0, time.UTC) })
	const path = "/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt"
	_, forged := mirror(t, "trojan://x@forged.example:443\n")
	_, ours := mirror(t, string(signedSample))
	list := gather(t, &gatherTask{Lists: [][]string{{forged + path, ours + path}}, Limit: 1 << 20, Wait: 10})
	_, body, _ := bytes.Cut(signedSample, []byte("\n"))
	if len(list) != 1 || !list[0].Whole || list[0].text != string(body) {
		t.Fatal(tell(list))
	}
	if list = gather(t, &gatherTask{Lists: [][]string{{forged + path}}, Limit: 1 << 20, Wait: 4}); len(list) != 0 {
		t.Fatal("a forged list is better than none", tell(list))
	}
}
