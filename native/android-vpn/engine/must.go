// SPDX-License-Identifier: GPL-3.0-only
// Sites that the person has written down: only a server that opens all of them will do. They take the way of the services, with
// another reading of the answer. Only the main page is asked for, without cookies.

package main

import (
	"net/http"
	"net/url"
	"strings"
)

const hops = 3 // from the name to the page that shows itself

// opens is empty when a whole page of the site came. A page that asks whether somebody is human also came from the site: the
// person can answer it, and the server cannot help.
func (n need) opens(ask counter) string {
	address := n.Probes[0].URL
	for range hops + 1 {
		answer, text := ask(address, http.MethodGet)
		if code := judge(answer); code != "" {
			return map[bool]string{true: "", false: code}[code == "site_captcha"]
		}
		if answer.HTTP.Status < 300 || answer.HTTP.Status > 399 {
			return ""
		}
		place, _, _ := strings.Cut(text, "\n")
		if address = moved(address, place); address == "" {
			return "site_unclear" // a page without protection, or nowhere: as filters send people to their own
		}
	}
	return "site_unclear"
}

func moved(from, to string) string {
	base, err := url.Parse(from)
	if err != nil || to == "" {
		return ""
	}
	next, err := base.Parse(to)
	if err != nil || next.Scheme != "https" || next.Hostname() == "" || next.User != nil {
		return ""
	}
	next.Fragment = ""
	return next.String()
}
