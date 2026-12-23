// SPDX-License-Identifier: GPL-3.0-only
// What sites learn about the address of the present connection, and whether anything goes past it.
// The app gets facts with the number of services behind each of them, never a score.

package main

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"net"
	"net/http"
	"net/netip"
	"slices"
	"strings"
	"sync"
	"time"

	"github.com/metacubex/mihomo/adapter/outbound"
	"github.com/metacubex/mihomo/component/resolver"
	"github.com/miekg/dns"
)

// Variables only for the loopback tests.
var (
	knownURL  = "https://proxycheck.io/v3/" // the same service as on the desktop
	secondURL = "https://api.ipquery.io/"
	torURL    = "https://check.torproject.org/api/ip"
	traceURL6 = "https://[2606:4700:4700::1111]/cdn-cgi/trace"
	// Lists that anybody may ask, also through a public resolver. Spamhaus refuses those, so it could only say "unknown".
	blackLists = []string{"dnsbl.dronebl.org", "bl.spamcop.net", "psbl.surriel.com"}
	// Names whose owner answers with the address of the resolver that has asked.
	resolverNames = []string{"o-o.myaddr.l.google.com.", "whoami.ds.akahelp.net."}
	cleanTime     = 14 * time.Second
	systemPort    = "53"
)

const cleanWait = 6 * time.Second // for one service

// opinion is what one service says about an address.
type opinion struct {
	Country, Provider string
	Place             string // home, mobile, office, center or empty; "other" is anything but a data centre
	Hides, Tor        bool   // it calls the address a VPN or a proxy, or an exit of Tor
}

func fetchJSON(ctx context.Context, client *http.Client, address string, result any) bool {
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, address, nil)
	if err != nil {
		return false
	}
	request.Header.Set("User-Agent", "WorkbenchVPN")
	reply, err := client.Do(request)
	if err != nil {
		return false
	}
	defer reply.Body.Close()
	body, err := io.ReadAll(io.LimitReader(reply.Body, 64<<10))
	return err == nil && reply.StatusCode == http.StatusOK && json.Unmarshal(body, result) == nil
}

// firstOpinion asks proxycheck.io. A reply without the wanted fields is no opinion.
func firstOpinion(ctx context.Context, client *http.Client, address string) *opinion {
	var rows map[string]json.RawMessage
	var row struct {
		Network    struct{ Provider, Type string }
		Location   struct{ Country_code string }
		Detections *struct{ Proxy, VPN, Tor, Hosting, Anonymous *bool }
	}
	if !fetchJSON(ctx, client, knownURL+address, &rows) || json.Unmarshal(rows[address], &row) != nil || row.Detections == nil {
		return nil
	}
	d := row.Detections
	if d.Proxy == nil || d.VPN == nil || d.Tor == nil || d.Hosting == nil {
		return nil
	}
	place := map[string]string{"Residential": "home", "Wireless": "mobile", "Business": "office", "Hosting": "center"}[row.Network.Type]
	if *d.Hosting {
		place = "center"
	}
	return &opinion{twoLetters(row.Location.Country_code), row.Network.Provider, place, *d.Proxy || *d.VPN, *d.Tor}
}

// secondOpinion asks ipquery.io.
func secondOpinion(ctx context.Context, client *http.Client, address string) *opinion {
	var row struct {
		ISP      struct{ Org string }
		Location struct{ Country_code string }
		Risk     *struct{ Is_mobile, Is_vpn, Is_tor, Is_proxy, Is_datacenter *bool }
	}
	if !fetchJSON(ctx, client, secondURL+address, &row) || row.Risk == nil {
		return nil
	}
	r := row.Risk
	if r.Is_vpn == nil || r.Is_tor == nil || r.Is_proxy == nil || r.Is_datacenter == nil {
		return nil
	}
	place := "other"
	if *r.Is_datacenter {
		place = "center"
	} else if r.Is_mobile != nil && *r.Is_mobile {
		place = "mobile"
	}
	return &opinion{twoLetters(row.Location.Country_code), row.ISP.Org, place, *r.Is_vpn || *r.Is_proxy, *r.Is_tor}
}

func twoLetters(text string) string {
	if len(text) == 2 && strings.Trim(text, "ABCDEFGHIJKLMNOPQRSTUVWXYZ") == "" {
		return text
	}
	return ""
}

// agreed is the place that both services confirm.
func agreed(one, two *opinion) string {
	switch {
	case one == nil || two == nil || one.Place == "":
		return ""
	case one.Place == two.Place, one.Place != "center" && two.Place == "other":
		return one.Place
	}
	return ""
}

// known says how many of the two services call the address a VPN, or nothing when one of them is silent.
func known(one, two *opinion) string {
	if one == nil || two == nil {
		return ""
	}
	switch {
	case one.Hides && two.Hides:
		return "yes"
	case one.Hides || two.Hides:
		return "some"
	}
	return "no"
}

// secureClient asks the encrypted resolvers of this app, through the way that is being examined.
type secureClient struct{ client *http.Client }

func (s secureClient) exchange(ctx context.Context, question *dns.Msg) *dns.Msg {
	packed, err := question.Pack()
	if err != nil {
		return nil
	}
	for _, server := range secureDNS {
		request, err := http.NewRequestWithContext(ctx, http.MethodPost, server, bytes.NewReader(packed))
		if err != nil {
			return nil
		}
		request.Header.Set("Content-Type", "application/dns-message")
		reply, err := s.client.Do(request)
		if err != nil {
			continue
		}
		body, err := io.ReadAll(io.LimitReader(reply.Body, dns.MaxMsgSize))
		reply.Body.Close()
		answer := new(dns.Msg)
		if err == nil && reply.StatusCode == http.StatusOK && answer.Unpack(body) == nil && answer.Response {
			return answer
		}
	}
	return nil
}

// onList asks one black list, with the rules of probe_dnsbl.py: an address in 127.0.0.0/8 is a match, no such name
// means "not listed", and 127.255.255.0/24 only says that the list does not answer this resolver.
func onList(answer *dns.Msg) string {
	if answer == nil {
		return "unknown"
	}
	if answer.Rcode == dns.RcodeNameError {
		return "clear"
	}
	if answer.Rcode != dns.RcodeSuccess {
		return "unknown"
	}
	for _, row := range answer.Answer {
		if found, ok := row.(*dns.A); ok {
			switch text := found.A.String(); {
			case strings.HasPrefix(text, "127.255.255."):
				return "unknown"
			case strings.HasPrefix(text, "127."):
				return "listed"
			}
		}
	}
	return "unknown"
}

// reputation finds out what sites are told about the exit of a connection. No address is in the answer.
func reputation(ctx context.Context, dial dialing) map[string]any {
	return reputationFor(ctx, dial, false)
}

func reputationFor(ctx context.Context, dial dialing, allowWarp bool) map[string]any {
	ctx, cancel := context.WithTimeout(ctx, cleanTime)
	defer cancel()
	client := siteClient(dial, cleanWait)
	defer client.CloseIdleConnections()
	var tor struct {
		IsTor *bool
		IP    string
	}
	var group sync.WaitGroup
	var place *exit
	group.Go(func() {
		if place = seenTrace(dial, traceURL, allowWarp); place == nil && ctx.Err() == nil {
			place = seenTrace(dial, traceURL, allowWarp)
		}
	})
	group.Go(func() { fetchJSON(ctx, client, torURL, &tor) })
	group.Wait()
	if place == nil {
		return map[string]any{"code": "silent"}
	}
	address := netip.MustParseAddr(place.Address)
	var one, two *opinion
	group.Go(func() { one = firstOpinion(ctx, client, place.Address) })
	group.Go(func() { two = secondOpinion(ctx, client, place.Address) })
	marks := make([]string, len(blackLists))
	if address.Is4() { // two of these lists know no other addresses
		if name, err := dns.ReverseAddr(place.Address); err == nil {
			for at, zone := range blackLists {
				group.Go(func() {
					question := new(dns.Msg).SetQuestion(strings.TrimSuffix(name, "in-addr.arpa.")+zone+".", dns.TypeA)
					question.Id = 0
					marks[at] = onList(secureClient{client}.exchange(ctx, question))
				})
			}
		}
	}
	group.Wait()
	result := map[string]any{"place": agreed(one, two), "known": known(one, two), "lists": count(marks, "listed"),
		"asked": count(marks, "listed") + count(marks, "clear")}
	// The country needs two that agree. A third one may still disagree, and a site may believe that one.
	votes := map[string]int{}
	countries := []string{place.Country}
	for _, one := range []*opinion{one, two} {
		if one != nil {
			countries = append(countries, one.Country)
		}
	}
	for _, code := range countries {
		if code != "" {
			votes[code]++
		}
	}
	for code, number := range votes {
		if number > 1 {
			result["country"] = code
		} else if len(votes) > 1 {
			result["other"] = code
		}
	}
	if result["country"] == nil {
		delete(result, "other")
	}
	for _, one := range []*opinion{one, two} {
		if one != nil && one.Provider != "" && result["provider"] == nil {
			result["provider"] = shorten(one.Provider)
		}
	}
	exits, answers := 0, 0
	if tor.IsTor != nil && tor.IP == place.Address {
		answers++
		exits += map[bool]int{true: 1}[*tor.IsTor]
	}
	for _, one := range []*opinion{one, two} {
		if one != nil {
			answers++
			exits += map[bool]int{true: 1}[one.Tor]
		}
	}
	if answers > 1 {
		result["tor"] = exits > 1
	}
	return result
}

func count(list []string, word string) (number int) {
	for _, item := range list {
		if item == word {
			number++
		}
	}
	return
}

// shorten keeps the name of a provider readable and free of what could break a line.
func shorten(name string) string {
	letters := []rune(strings.Join(strings.Fields(strings.Map(func(r rune) rune {
		if unreadable(r) || r >= 0x2028 && r <= 0x202E || r >= 0x2066 && r <= 0x2069 {
			return ' '
		}
		return r
	}, name)), " "))
	return string(letters[:min(len(letters), 48)])
}

// ---- Does anything go past the VPN ----

// leaks compares what sites see through the rules of this session, as for every app, with what they would see
// without it. The address of the phone stays here: the app only learns whether it was visible.
func (r openRequest) leaks(ctx context.Context) map[string]any {
	ctx, cancel := context.WithTimeout(ctx, cleanTime)
	defer cancel()
	app := throughCore("")
	past := via(&open{Direct: outbound.NewDirectWithOption(outbound.DirectOption{Name: openDirect}), steps: []step{{}}})
	var far, near6, far6 *exit
	var near []*exit
	var mine, theirs []netip.Addr
	var group sync.WaitGroup
	allowWarp := r.isSealed()
	group.Go(func() {
		if far = seenTrace(app, traceURL, allowWarp); far == nil && ctx.Err() == nil {
			far = seenTrace(app, traceURL, allowWarp)
		}
	})
	// Behind a pair that ends at a stranger or Cloudflare nobody is asked from here as well: he would know both ends.
	silent := r.Double != nil && (allowWarp || len(r.Double.Own) == 0)
	if !silent {
		group.Go(func() { near = myself("", r.Double == nil) })
		group.Go(func() { near6 = seenAt(past, traceURL6) })
	}
	group.Go(func() { far6 = seenTrace(app, traceURL6, allowWarp) })
	group.Go(func() { theirs = whoAsked(ctx, resolver.ServeMsg) })
	group.Go(func() {
		if local := r.local(); !silent && len(local) > 0 {
			mine = whoAsked(ctx, plainly(local[0]))
		}
	})
	group.Wait()
	result := map[string]any{"address": "unknown", "six": "unknown", "names": compareNames(theirs, mine)}
	if own := ownAddress(far, near...); own != nil {
		result["address"] = sure(*own, "visible", "hidden")
	}
	switch {
	case subscriber(far6, near6):
		result["six"] = "visible"
	case far6 != nil && (near6 != nil || !routed6()): // compared, or this phone has no such address at all
		result["six"] = "hidden"
	case far6 == nil && far != nil: // the server has no such way, and the TUN takes these packets, so they go nowhere
		result["six"] = "closed"
	}
	return result
}

// subscriber tells whether two answers saw one subscriber. An IPv6 address changes its second half every day.
func subscriber(one, two *exit) bool {
	if one == nil || two == nil {
		return false
	}
	a, b := netip.MustParseAddr(one.Address), netip.MustParseAddr(two.Address)
	return a == b || a.Is6() && b.Is6() && neighbours(a, b)
}

// neighbours are in one network of a provider: the last byte of an IPv4 address, or a /48.
func neighbours(a, b netip.Addr) bool {
	bits := 24
	if a.Is6() {
		bits = 48
	}
	net, err := a.Prefix(bits)
	return err == nil && a.Is4() == b.Is4() && net.Contains(b)
}

type inquirer func(context.Context, *dns.Msg) (*dns.Msg, error)

// plainly asks the resolver of the network that the phone is in, as every app does without a VPN.
func plainly(server string) inquirer {
	return func(ctx context.Context, question *dns.Msg) (*dns.Msg, error) {
		if host, _, err := net.SplitHostPort(server); err == nil {
			server = net.JoinHostPort(host, systemPort)
		}
		client := &dns.Client{Timeout: 3 * time.Second}
		answer, _, err := client.ExchangeContext(ctx, question, server)
		return answer, err
	}
}

// whoAsked returns the resolvers that the owners of the test names have seen.
func whoAsked(ctx context.Context, ask inquirer) (list []netip.Addr) {
	for _, name := range resolverNames {
		attempt, cancel := context.WithTimeout(ctx, cleanWait)
		answer, err := ask(attempt, new(dns.Msg).SetQuestion(name, dns.TypeTXT))
		if cancel(); err != nil || answer == nil {
			continue
		}
		for _, row := range answer.Answer {
			text, ok := row.(*dns.TXT)
			if !ok || len(text.Txt) == 0 || text.Txt[0] == "ecs" || text.Txt[0] == "ip" {
				continue // the network of the phone, not the resolver
			}
			if ip, err := netip.ParseAddr(text.Txt[len(text.Txt)-1]); err == nil {
				list = append(list, ip.Unmap())
			}
		}
	}
	return
}

// Networks of the large public resolvers. When the phone uses one of them anyway, meeting it again proves nothing.
var publicResolvers = []string{"172.64.0.0/13", "162.158.0.0/15", "104.16.0.0/12", "141.101.64.0/18", "188.114.96.0/20", "2400:cb00::/32", "2606:4700::/32",
	"2a06:98c0::/29", "172.217.0.0/16", "172.253.0.0/16", "74.125.0.0/16", "173.194.0.0/16", "108.177.0.0/17", "2607:f8b0::/32", "2a00:1450::/32",
	"2404:6800::/32", "66.185.112.0/20", "74.63.16.0/20", "2620:171::/40"}

func compareNames(theirs, mine []netip.Addr) string {
	if len(theirs) == 0 {
		return "unknown"
	}
	for _, one := range theirs {
		if !slices.ContainsFunc(mine, func(two netip.Addr) bool { return neighbours(one, two) }) {
			continue
		}
		if slices.ContainsFunc(publicResolvers, func(prefix string) bool { return netip.MustParsePrefix(prefix).Contains(one) }) {
			return "unknown"
		}
		return "visible"
	}
	return "hidden"
}

// routed6 tells whether this network gives the phone a way to IPv6. Nothing is sent. Silence of a page would not tell it.
var routed6 = func() bool {
	conn, err := net.Dial("udp6", "[2606:4700:4700::1111]:443")
	if err == nil {
		conn.Close()
	}
	return err == nil
}
