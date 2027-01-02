# Workbench VPN for Android

Standalone GPL-3.0-only source project, package `org.proxyworkbench.vpn`.
The app is for **devices running Android 8 (API 26) or later**, with a package each for arm64-v8a, armeabi-v7a and x86_64,
also for [televisions](#television-and-other-processors), and speaks 24 languages, the 12 of the desktop app among them. It needs no desktop process, account
or local proxy port. What a person does with it is described in
[Workbench VPN for Android](../../docs/phone/personal-vpn-android.md). It has three
independent parts:

* [**Open internet**](#open-internet-mode) is the main page. It opens blocked sites and works
  without a server, with your own nodes (VLESS with Reality, VMess, Trojan,
  Shadowsocks, Hysteria2, TUIC, WireGuard and AmneziaWG, AnyTLS, SOCKS5 and HTTP proxies) or with an
  https subscription.
* **A private pool** of one to eight Trojan/TLS servers with a strict DNS
  check. Everything below that mentions a pool, a server number or a DNS
  resolver describes this part. It is behind **More → For experienced people**.
* [**USB mode**](#mobile-proxy-over-usb), on the same page, serves one approved HTTPS destination.

The source supports an unsigned local APK (`./build.sh`), a disposable
test APK (`./build.sh --test-only`), and signed release packaging for
stable `v3.3.3+` tags (requires the owner's keystore matching
`release/certificate.sha256`; an arbitrary key is rejected; CI accepts
only a real tag push by the repository owner; see
[Android APK signing and verification](../../docs/development/signing.md#sign-and-verify-the-android-apk)).

## Open internet mode

Install the app and tap the big button. The first question has two answers, with or without
servers of strangers, and a tap on one connects. Android asks for the VPN permission once.
The screen says "key" for what this text calls a node.

**Without a server.** The phone divides the first TLS record inside the name
of the site and sends the halves in separate TCP segments. If the network
still resets the connection or does not answer for four seconds, the app
repeats the same first bytes in the next form: ordinary records in several
segments, then a first segment that arrives after the rest, then the
unchanged bytes for old servers. The working form is remembered for an hour
in memory. Names are resolved over HTTPS by 1.1.1.1, 8.8.8.8 and 9.9.9.9. The
network's own DNS is asked only when none of them answers. Sites see your real
IP address, and a block by IP address needs a node.
**Check sites without a server** opens YouTube, Discord and Instagram
without starting the VPN, first with ordinary bytes and then with the divided
ones. The result says whether a site opens anyway, only with the bypass, or not
at all. In a network that answers nothing this takes up to 30 seconds, because
every form gets its turn.

This mode starts at once and then opens the same three sites through the running
VPN. Only an opened site is called a working bypass. If none opens, the status
gives the reason: the bypass does not help here, the internet does not answer, or
the network opens only approved sites. Traffic leaves exactly as it did before,
so a mobile network that opens only listed sites, or a hotel page that asks you
to sign in, stays reachable.

**With nodes.** **Add a key** takes the clipboard, a QR code from the camera or from a
picture, a file, typed text, and links or files that another app opens or shares.
A message with other words around a link is fine. Any of these is accepted:

* links `vless://`, `vmess://`, `trojan://`, `ss://`, `hysteria2://` (`hy2://`),
  `tuic://`, `anytls://`, `wireguard://`, one per line, or their base64 list
* one `https://` subscription address that returns such a list
* the text of a WireGuard or AmneziaWG `.conf`. Each peer with an address becomes
  a node, and the DNS servers of the file are asked inside the tunnel
* a [pool version 2](#pool-version-2), a protected `pool.pwb`, a `.pwopen` bundle
  of the desktop, or a series of QR codes that starts with `PWQ1/`

Links are read as on the desktop, including the names used by Xray,
Shadowrocket and Mihomo, so the same node imported on both devices is one node.
Review the list before saving. An arrow marks a second server that XHTTP
downloads from. Clash and sing-box files are refused, ask the
provider for the link format. The app keeps up to 512 nodes. Refreshing a
subscription replaces its nodes and keeps those added by hand.

* The automatic choice tests the nodes in parallel when connecting and keeps the six
  fastest. The wait for the others ends soon after the first answer, and nodes that had no
  time to answer fill the free places. A silent node does not hold up the next test. A single
  or a chosen node is not tested before the start: the page that proves the connection tests
  it. The node that worked last stays in use, so sites do not see a new
  address after every change of the network. The app moves to another node when
  the current one refuses connections, when bytes leave and nothing comes back
  for ten seconds, or when the network stops its connections after the first
  kilobytes. Old connections are closed at that moment, so apps connect again at
  once. If all six fail, the app tests the whole list. With one node there is nowhere to
  move, so two failed connections in a row start a new check, and the status stops
  saying "connected" when it fails.
* Nodes from public lists are a reserve. They are tested only when no node of your
  own answers, and the status warns you not to enter passwords through them.
* **Use only this key** keeps exactly the node you choose. **Check all** measures all of
  them without starting the VPN.
* By default all sites use the node while one is connected, and none of them falls back to a direct
  connection. **Only blocked sites** in **Which sites go through the connection** sends out the rest
  directly. A built-in list covers the services that are blocked most often and Telegram's networks.
  When a direct connection is reset or silent before the first reply, the app repeats it through a
  node and remembers the site for an hour.
* **Always hide my address** goes further: the app never opens sites without a node, not even when no
  node answers. It is off by default and needs all sites on the node.
* If the encrypted DNS servers do not answer directly, sites are resolved
  through a node. The network's own DNS then sees only the names of the node
  servers and of home devices such as `router.lan`. The app remembers until it is closed or
  the network changes that they were silent, so the next connection does not wait 2.5 seconds for them.
* The same page adds sites for the nodes and keeps up to 50 apps
  outside the VPN. Banks and government services often refuse to work with one.
* Android Auto, the messages and calls of the phone itself, and on a stranger's server the sites of banks, payments and
  sellers' accounts can go past the VPN by the rules of `state/Passing.java`: by themselves only with **Only blocked sites**,
  offered once with all sites, and only explained in a stronger mode. `PassingStore` keeps the answers, `session/AndroidApps.java`
  finds the apps, `release/direct_sites.py` writes the sites from `proxy_workbench/vpn/sensitive.py` into the APK, and
  `sparing` in `engine/sites.go` holds the line for the sites. A stronger choice opens the interface again at once
  (`TunnelService.settle`). The new interface is there before the old one closes, so no app goes out in between.
* QUIC (UDP 443) is closed by default. Browsers then use TCP, where the app can
  hide the name and notice a block. When you allow it, the core reads the name in the first
  packet, so a listed site goes through the node also from a browser with its own DNS.

Devices of the same network, such as a TV or a printer, stay outside this VPN: the
routes of the interface leave out the private addresses, and Android sends each packet to
them itself. Everything else enters the tunnel, NAT64 and 6to4 included. The core also
refuses UDP to private addresses while **Everything** is chosen. It sends all datagrams of one
socket the way of the first, so a web page could otherwise lead the later ones past the VPN.
An app that asks the router itself for a name does so in the open, as without a VPN.

While the app looks for a
working node or waits for a network, covered traffic is blocked. What happens
when no node answers depends on the rules. With **Everything** all
traffic stays blocked until a node answers or you turn the mode off. Without it
ordinary sites keep opening directly, as they do in this mode anyway, and the
sites that need a node stay closed. They never fall back to a direct connection.
The app looks for a working node every 30 seconds at first and then less often.
Turning the mode off restores ordinary networking.

When Android stops the app, the interface goes with it and covered traffic leaves directly.
The service of this mode is therefore sticky: Android starts it again, and it opens the saved
choice, unless the person has disconnected, the permission is gone or another VPN is on.
The private pool is never started this way, because each of its sessions needs a review.
When a session of either mode ends without the person and the app is not on the screen, a
second notification tells it. After a restart of the phone and after an update of the app `Restarted` starts
the saved choice again if a session was on: Android allows a service to an app in the background in both cases. For the
private pool, or where a phone refuses the start, one notification tells that the VPN is off and offers to connect.

### Updates that come by themselves

`Updates` decides without Android: which version is the newest, whether a file is genuine (the list `SHA256SUMS`, then the
certificate of the installed app) and what comes next (`Updates.next`). `AutoUpdate` does it. `UpdateJob` wakes it once a day, and
the window calls it when it opens, at most once an hour. The file lies in the private folder `update`.

* **The network.** `Look.Download.through` names the server that carries the session, so GitHub sees that server. With
  **Always hide my address** the core must not try another way, and without a session nothing is asked.
* **The release.** A release becomes the latest one only when all its files are there, `SHA256SUMS` too. One on GitHub without
  that list is not complete, so the phone waits for the next look. Another address may have no list.
* **The installation.** One `PackageInstaller` session. Since Android 12 it carries `USER_ACTION_NOT_REQUIRED`, which counts for an app that replaces
  itself, and runs in a job that needs an idle phone. After two days without such an hour, on older phones and when Android
  wants an answer, one notification leads to the page. `Installed` receives the answer of Android.
* **Never** while a connection is being made, while the window is open, or for the test build.

A store that builds the app itself also updates it. `release/release.py store` writes the manifest without the two permissions to
install and `Delivery.java` with `STORE = true`. That package never looks for a version, and its pages do not offer one. The
[recipe for F-Droid](../../packaging/fdroid/README.md) uses it.

**Always-on VPN** in the settings of Android starts this mode with the saved keys and rules
after a restart of the phone, without the window of the app. Without keys it starts only if the
last session ran without a server and the address need not stay hidden, otherwise a notification
tells what is missing. If another country was chosen since the last session, the search for it
begins at once.
**Block connections without VPN** closes the gaps between two starts. It also closes devices
of the same network for everything outside the interface, so then the interface takes
all addresses and the core passes TCP to such devices. With **Everything** their UDP stays
closed, and casting to a TV may not work. Apps that you keep outside the VPN have no
internet under that setting. After changing it, disconnect and connect again.

A running session never goes on without its key. If the last key is deleted, or the way
without a server is chosen while the address must stay hidden, the session ends and says so.

### Proxies of sellers

`ProxyLines` reads SOCKS5 and HTTP proxies in every spelling that the desktop knows: `host:port:login:password`,
`login:password@host:port`, a letter with labels, cells below each other, a table, JSON, `socks5://`, `tg://socks` and
a `curl` command. `tests/desktop/proxies.json` holds the answers of the desktop, and `ProxyLinesTest` compares them.

* A line without a scheme is SOCKS5 or HTTP, and only the proxy knows. The app tests both readings and shows one server.
  The one that answers is saved. Without an answer both are saved, and the first connection removes the wrong one.
* `https://` is a proxy behind TLS, or an HTTP proxy that opens HTTPS sites. Both are tried in the same way.
* SOCKS4, a proxy for Telegram alone and an IPv6 address without brackets are refused with a sentence about it.
* A proxy without TLS hides nothing from the provider, and the page of the new server says so.
* UDP is refused for these servers, so apps take TCP at once.
* A proxy in a public list is never taken: its owner and the network could read along.

### Free proxies of strangers

`ProxiesScreen` shows them, `PlacesScreen` chooses the country, `ProxyFinder` keeps them in memory, `engine/proxies.go` finds them. `release/proxy_lists.py` writes
the set `quick` of `proxy_workbench/source-catalog.json` into the APK, so the phone and the computer read the same lists first.
Lists on GitHub also have their addresses on the delivery network.

* Up to 38 connections live at the same time, 34 of them for the checks. The page may check one proxy again beside them.
* Addresses that several lists name come first, then one port of every address. After three silent ports of
  an address its others are left out. With a chosen country, addresses that a list places there come before all.
  This only sets the order: the country that is shown comes from `www.cloudflare.com/cdn-cgi/trace` through the proxy.
* A proxy opens `www.gstatic.com`, and five seconds later a second page. Both certificates are checked. When an open port
  does not speak the kind that the list names, the other kind is tried. SOCKS4 is left out.
* Two proxies behind one exit address count once.
* The process ends with the page. News go to the app in frames of the kind `P`, with the silent addresses too, so that
  **Find more** does not ask them again for a quarter of an hour.

`PWB_PROXY_LISTS=<file> go test -run TestProxiesOfToday -v` makes a real search and prints its numbers. The file comes from
`python3 -I -B release/proxy_lists.py <file>`. The ordinary tests use loopback only.

### AI services

ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney and Mistral let only some addresses and countries in,
and some show their page all the same. The app asks them by the rules of the desktop. `proxy_workbench/data/service_sets.json`
goes into the APK unchanged, `Services` takes the rules out of it, and `engine/services.go` asks and reads the answers.
`testdata/services.json` holds 189 recorded answers with the verdicts of the desktop, and `TestServices` gives the same ones.

* Nothing signs in and no key is used. "Works" means that the service lets this address and this country in.
* The ticked services are a wish, like a country. A search takes only a server with which all of them work, and never the way
  without a server. What runs goes on until such a server is found, and stays when there is none.
* A check asks them through every server that answers, four servers at a time. Servers in countries that a service leaves out
  by its own list are not asked while there are others.
* A tick alone starts nothing. After a search in vain a lost connection does not wait for the ticks.
* The answers stay in memory and belong to one server. Through another one they are not shown.

### The sign-in page of a network

Before a sign-in no server can be reached, and a browser is inside the VPN. The app is outside of its own VPN, so
`SignInScreen` opens the page in a `WebView` of its own: only http and https, no files, no location, and nothing is kept
afterwards. That page is the only reason for `usesCleartextTraffic` and `res/xml/network.xml`, and `test_android_screens.py` lets no other class use the
network classes of Android. After every loaded page the app asks Android to look at the network again
(`reportNetworkConnectivity`), because by itself Android does so only after minutes. A new network gets six seconds to show such
a page before a search starts by itself. The app never waits for the word "validated" alone: where the test address of Android is
blocked, it never comes.

### What a server has to open

A free server that answers may still open nothing that matters. A check opens the four often blocked sites of the desktop through
it, `proofSites` in `engine/services.go`, and two of them have to show their page. Not all four: one that refuses every question
would make every server fail. Own servers are used as they are.

`WhyScreen` asks a site through the server in use when that server carries it, and only then says anything about the server.
"Find a server that opens this site" is a wish for one search, like the AI services. Below the VPN a site sees the address of the
phone, so with "always hide my address" every such question needs a yes first. `test_no_page_asks_a_site_past_the_server_without_a_question`
fails when a page forgets that.

### A crash

`Crash` writes an uncaught error of any thread to a private file and lets Android end the app as before. On Android 11 and
later it also reads what Android remembers about a crash below Java and about a main thread that stood still. The last words
of a dead core go into a second file: `CoreProcess` keeps its error stream for that. `Trace` chooses what may be written:
classes, methods, lines and plain words, but no site, address, login or quoted text. The next start asks once, in a window of
Android over the main page, because every other page may be what has broken. Help shows the same for 14 days. Nothing sends it.

### What "connected" means

The status **Connected** needs a page that came back through the
running VPN: its rules, its names and the node in use. A started service, an open
tunnel or a node that passed a test is shown as a check in progress. After that
the core sends 40 KiB over one connection. If the network stops it halfway, which
is common for foreign servers in Russia, the app takes another node or says that
long downloads are cut.

| Status | Meaning |
| --- | --- |
| Connected | A page came through the named key |
| On, without a server | The named blocked sites opened without a server |
| It did not work without a server | The internet works, no blocked site opened |
| Weak connection, reconnecting… | A connection that worked is lost, another way is being looked for. The main page is amber then, before any failure |
| No network | The phone has no Wi-Fi and no mobile data |
| The internet does not answer | There is a network, nothing answers in it |
| Only a few sites open here | Sites of the operator's list open, foreign ones are silent |
| No key answers | The internet works, the keys do not |
| The date of this phone is wrong | At least two well-known sites showed a certificate that is good except for its dates |
| The connection is not confirmed | Some addresses answered and that proves nothing |

The status **On, without a server** appears with the first test site that opens. A silent one
is still tried for a quarter of a minute. The sites are not asked again while they open. Only when
apps send and not one byte comes back does the core look again, at most every two minutes.

The core asks `1.1.1.1/cdn-cgi/trace` through the active node which address and country sites see.
It also asks directly for a single server or a pair with a personal exit. Only two answers allow
an address comparison. The app keeps the exit address in memory only and remembers the country of the node.
A direct request without an answer means that this way is closed, so the other answer came through
the node. Behind Cloudflare WARP the answer proves nothing and is dropped.

The core checks the certificates of all these pages against the roots that came with Android. A root
that somebody has installed on the phone does not count, so a forged page is no connection.

To find the reason the app greets `ya.ru`, `vk.com`, `max.ru`, `example.com`,
`github.com`, `www.wikipedia.org`, `1.1.1.1` and `8.8.8.8` directly. It does so only
after every node, or without a server every test site, has failed, or during a search that could
use [the reserve](#the-search-for-a-way). Traffic that comes back
through the node confirms the connection for free. A small request follows only when bytes
leave without an answer, and once in half an hour while nobody uses the phone.
Opening the app checks at once.

Limits of this mode:

* The owner of a node sees which sites you visit. Use nodes you trust. A node
  that does not prove its identity is marked in the review. It can be impersonated on the way.
* While you browse, a site that answers with a page saying "blocked", or that slows
  down after the connection opens, looks like a working site. Add it to **Always
  through the key**.
* The pinned core loses an AmneziaWG data packet that is exactly as long as a
  handshake packet. This is possible when 148+S1, 92+S2 or 64+S3 equals 32+S4 plus
  a multiple of 16 and that S differs from S4. Such a tunnel connects, then some
  requests stall. Change that S by one on the server and in the file.
* The app does not use its own VPN. A subscription is therefore downloaded by the
  core: directly, then with the bypass, then through the nodes that are already in
  the list. If all of that fails, open the address elsewhere and paste the text.
* In a network that allows only listed sites the mode without a server does not
  help. There you need a node that such a network lets through.

The nodes, the subscription address and the choices are encrypted with their
own Android Keystore key in the app's no-backup directory. **Delete all keys**
removes the file and the key.

### Servers of strangers

`engine/guard.go` stands in `relay`, through which everything for the group goes, so no rule can forget it. A session request names the
positions of strangers (`Strangers`), and own servers never meet any of this.

* A connection to one of `plainPorts` ends in the process. On ports 80 and 8080 a small server answers: a GET on port 80 gets a 307 to
  `https://` when that host has a valid certificate there, everything else a page of explanation in the language of the person (`Notice`).
  On other ports the first word of a connection is read, and an HTTP method ends it. The chain of a new connection is looked at again,
  because the group may move meanwhile. `P` and `p` on the control socket open and close all this until the process ends, and `Plain` in the
  request tells the next process. `p` also hangs up everything that goes through a stranger, or a mail connection opened before
  would go on in the clear, and asks for a new look at once.
* `pilot.watch` looks at certificates: once for every new server, and every 5 to 10 minutes while over 64 KiB have come since.
  `examine` asks for all watched sites, and only a look without any false certificate is `genuine`. A false one is held against the server
  when another server of the group shows the site as genuine, or when nobody else can be asked and the site is in `Proven` (recognised on
  this phone in the last 30 days). Two such sites, or one that another server has confirmed and that is false a second time, are `forged`. One
  site of `Proven` without that is `doubt`, and it leaves `Proven` (`Lost`), so a site with a new issuer costs one server and not all.
  Three false ones of any kind are `doubt` too: the list of issuers of the phone has accepted the test page through the same node, so it
  is not to blame. What is left is `unclear`: the server stays, and neither page shows a tick for it again. An expired
  certificate never counts.
* Without any answer a look is `silent` and comes again after 30 seconds. After three of them, while the test page opens through the node, it
  is `mute`.
* After `forged`, `doubt` or `mute` the relay refuses the node, its connections are closed, and `Bad` keeps it out of the next processes.
  `Safety` stores `Node.place()`, a part of the hash of the server's address, for good after `forged`, or for this run of the app after the other
  two. The lists have the same server with several accounts and fingerprints, so the key of a node would not do. A server that is known by its
  name and by its address counts as two. `AutoRun.betrayed` begins the next search without the usual 15 seconds.
* `Safety.asks` keeps strangers (and the way without a server) out while an own server exists and the person has not answered. The
  request then lists all strangers as `Bad`, so the core cannot take a spare one by itself. The answer lasts for one search and the
  connection that it finds, and `Safety.resumed` gives it to a connection that Android or an update has interrupted. A stranger's server
  that stays in the saved choice is no answer. The next search asks the own servers first, also when they were silent in the last one.
  A page on which a person picks a stranger's server by hand calls `Safety.agree()`.
* The main page speaks of a stopped page only when a browser has asked for it (`text/html` in the request). What apps ask in the
  background is only counted. Bytes on port 80 that are no HTTP, such as those of messengers, end the connection at once.
* `Safety.lines` is the list "What is protected now". A tick needs a report of this connection. "Pages without encryption are stopped" comes
  from a request to `stop.invalid` that has to be answered by this very process.

`Node.closed` keeps servers without encryption and addresses of home networks out of every list, seed, reserve and saved choice.

### The search for a way

`AutoWay` is the ladder and `AutoRun` its hands. The ways are the person's own keys, public
servers, the way without a server and the reserve. Public servers and the reserve need the consent to
servers of strangers. A way counts only when `Health` says that a page came through it.

* What has worked before goes first, but not before own keys that were added since. After the consent
  the way without a server never goes first: a person who connects expects a server, and the page says
  honestly when sites see the phone. **Always hide my address** and a chosen country skip this way.
* With a chosen country only its servers are tried. `AutoRun.portion()` hands them out: a server that the person has
  tapped, then those that have shown this country before (`Finds`), then 200 from `Atlas`, where a flag, a code or a
  name in the title claims it, and behind them those whose titles say nothing. The next search goes on behind that
  portion for half an hour in the same network. A title proves nothing: the check asks the core with `Places`, which
  country `1.1.1.1/cdn-cgi/trace` sees behind every server that answers, and takes only one that stands there. The session
  is asked once more. A server that turns out to be elsewhere is remembered for its real country and gives
  way to the next one. When none works, the search ends with `COUNTRY_SILENT` and offers the fastest
  server of any country, but never takes it by itself. If a connection worked before the change, it
  goes on and the choice is the previous one again.
* The first press must not wait for a download. `Known.all` is the last list and behind it the servers of the package
  (`Seeds`), and their test begins at once, while up to four fresh lists are on their way. Fresh servers interrupt the
  test of old ones. When all are silent, the next lists of the catalog follow. A list read in this hour is not
  asked again.
* `Queue` gives every kind of server its turn: Reality, web transports, TLS, datagrams, the rest. One look at the network
  tells whether datagrams pass. Kinds that were seen closed come last, and nothing is left out. What has carried a connection
  on this phone goes first.
* A check of strangers' servers sends 32 KiB through each one that answers (`Whole` in the request). Some networks stop
  foreign connections after the first kilobytes, and such a server opens no page. It has to do only when no
  better one answers within ten seconds. When it shows later, the search moves on three times at most, and never to
  the way without a server.
* On a slow line, where a greeting takes over 2.5 seconds, the core repeats the test with four servers at a time and 12 seconds
  for each, and the step gets 35 seconds more.
* A captive portal ends the search before it begins (`sign_in`), and the second press searches anyway. After a search in
  vain a network callback starts the next one in another network, or after the sign-in, while a page is open.
* `Known` keeps the last public list, sealed like the keys, for the page Countries and for a day when
  no list can be downloaded. The page reads all lists once a day after the consent, on mobile data every third day, and asks up
  to three servers of every country, at most 240, on a network without a data limit.
* `Atlas` is the index of all lists, about ten thousand servers. In memory it is three numbers for every country. The links
  stay in `atlas-v1.<time>`, packed and sealed in one block for each country, with a key that the Keystore seals together
  with the numbers in `atlas-v1`. A search opens one block. Another class that needs servers of a country calls
  `Known.there(context, code)` on a thread of its own and checks them with `CoreSession.places()`.
* A network with approved sites only puts the reserve right after the own keys. An operator turns
  such limits on and off within minutes, in one and the same network. So every search and every
  death of a way looks at the network again, and a look counts for 60
  seconds. When it shows that the limits have just begun, the search goes to the reserve at once.
* A way chosen under limits, or the reserve, is a detour. While it works, the app looks every two
  minutes whether the limits are over, but not when the screen has been off for ten minutes. Two looks
  15 seconds apart have to agree. Then an own server and after it one of a fresh public list is tested
  beside the detour, which carries the traffic and stays on the page until the other one has opened a
  page. An own server that works stays. After a return in vain the next look comes in a quarter of an
  hour.
* While sites see a server, the app replaces it by itself only with another way that hides the address:
  after a loss, after the limits and after the choice of another country. A new server through which
  sites see the phone, such as one at home, is refused. The way without a server comes last, after the
  reserve, and never when the address must stay hidden. It is tested while the traffic is still closed,
  and a server that has come back meanwhile stays. When it does take over, a notification says **Sites
  see your address again** and offers to disconnect. While no page of the app is on the screen this way is
  closed (`AutoRun.hide`): the VPN stays on, sites stay closed, the search goes on, and a notification asks: **Open without a
  server** or **Disconnect**. The first
  notification comes again when Android starts the VPN in that state after a restart of the phone. The core moves
  among several own servers by itself, and a move from one that was proven to hide the address to one that does not
  is told in the same way.
* A setting or a server that the person changes while connected ends neither the search nor the watch,
  and a search in vain does not take it back. Another server chosen by hand is the one to watch from then on.
* When the chosen way is silent for 15 seconds, the search goes on, with another server of
  the same kind first. If nothing helps, the session stays, the core goes on trying, and the next
  search follows after 1, 3 and then every 10 minutes. Only the person, a withdrawn consent
  or Android ends the VPN.
* A search in vain puts the old choice back, so an always-on VPN does not start its last attempt.
  When Android ends the app, the search or the watch goes on with the restarted session, without
  the window.

**"Always hide my address"** is a rule of the core (`engine/hide.go`), so no page and no start of Android has to remember it. A
session with `Hide` begins closed: `relay` refuses every connection that is not one of the core itself, questions about names too.
`myself()` asks for the address of the phone at two pages and two servers of STUN, `ownAddress()` compares, and only a server
behind which sites see another address opens the way. A refused one gives its place to the next. When none is left the report says
`visible` or `unproven`, and the tunnel stays. `Sure` names servers of the person that may be used without a comparison
until the phone leaves this network, see `Where.trusts()`. A check that opens sites of the person follows the same rule.

**WARP and Tor** are two ways with a question of their own. `OpenNodes.Mode.SERVICE` holds what carries the traffic then: it is in
no list, so it is never shared, exported or taken for a server of the person. `Moment` offers both after a search in vain, and the
main page offers Tor while a search is still on. A way whose consent is taken back ends at once, and
`TunnelService.again` does not start it either.

* `WARP` stands before the way without a server. `Warp` keeps the registration sealed, and `engine/warp.go` does the rest: it registers
  after the person has accepted the terms, looks for an address with real handshakes one after the other, first
  behind a packet that opens HTTP/3 to an ordinary site and some random ones, then among random ones, then plain, and
  returns the first address through which a page has come. The packets are thrown once for every phone (`warpMask`). The owner of
  the service knows the address of the phone and may pass it on, so this way never counts as one that
  hides: it is closed under **Always hide my address**, comes after everything that hides once a server has done so, and then a
  notification tells about it.
* `TOR` is the last one, and also a detour: while it works the app looks for a better way as it does after limits. First a
  core without a TUN starts it, shows the progress in `report.Tor` and opens a page, and only then the session does the same.
  `engine/tor.go` finds bridges that answer before tor begins: those of the person, those that have worked, those that the Tor Project
  names for the country, and the public ones in `engine/bridges.json`. A volunteer is called only after five seconds of
  silence. Then `libtor.so` runs as a child. It gets no arguments of a bridge, only a word for each and the secret of this run, and the
  core dials. Both sockets of tor are files in the private folder. The only port is that of the transport on loopback, and
  without the secret it closes the connection, so no other app can use it or learn an address through it.
* The transports obfs4, WebTunnel, meek and Snowflake are the packages of the Tor Project, linked into the core. Their
  connections take its encrypted names and its divided first bytes. `bridges.go` brings the offer of Snowflake to the meeting
  point itself, through several fronts and the page cache of a search engine.

`Learned` and `Where` remember per network which way worked, the kind of the stranger's server and the form of the first bytes
(`report.Form`, `openRequest.Form`). A network is a salted hash of the operator or the router. The memory changes only
the order. Tor in front gets 90 seconds and another turn at the end, and in an unknown network neither of the two goes first.

**Two servers in a row** (`Shield`, `Pairs`, `engine/double.go`). `Shield` keeps the level that the person has chosen, and
`Shield.doubled` decides everywhere whether only a pair may carry traffic.

* A pair is one node of the list whose field `via` holds the first server, so the search, the watch, the reserve of the
  running core and the saved choice need no second kind of entry. The core gets both as outbounds, with `dialer-proxy` on
  the second one, and only pairs are in the group.
* A check with `Double` in its request (`quest`) tests `Entries` directly and `Exits` only through a living first server.
  `Pairs.later` assigns a default position by hash. A country choice can change it, but a saved second server is excluded
  from the public first servers. The search times up to 40 KiB of actual response bodies. A 204 cannot prove download
  speed. Up to four first servers carry eight tests each. The first pair ends the search
  within three seconds, and up to three pairs go to the session, with different first servers where possible.
* `sealed` says what may be the second one: TLS or Reality inside of TCP, with its certificate always checked. An
  encryption that rests on a password from a public list protects nobody from a first server that knows the same list.
  `Pairs.sealed` is the same rule, and both tests have the same table.
* `apart` refuses a common address, /16 or /32 network, domain, account or list sign, two addresses of one large front
  company, and one country. The countries and the addresses come from `1.1.1.1/cdn-cgi/trace` through the first server and
  through both. The name of a second server is asked at `pairFar` through the first one, that of a first server directly
  (`stands`). `outer` repeats the comparison for every session, and `OpenNodes.parse` takes no pair from a file. The phone has
  no database of provider numbers, so two networks of one provider can pass.
* `services` gives the phone Quad9 for its own names and the pair the other two resolvers. Known public addresses of
  those resolvers are excluded from the phone's fallback. The direct question to the trace service is asked only when
  the search involves a personal server or the active pair has a personal exit. That service can then link the addresses.
  Without both answers the exit report omits `own`. `TestNobodyIsAskedFromBothEnds` counts these questions.
* `enclose` closes the direct way: `DefaultSocketHook` refuses a socket to the address of a second server, and `ordered` a
  question about its name. `TestNoServerSeesBothEnds` runs real servers on loopback whose owners write down what they
  see, and reads the connection list of the core.
* A session with `Double` refuses every node without `via`. `Pairs.mark` sets it whenever the level is chosen, also when
  Android starts the VPN with a choice saved before. Without a pair the search ends with `no_pair`. Then `NO_PAIR` asks for
  one server (`Shield.lower`), which counts until the next start: `Shield.connect` and `onStartCommand` end it, and with **Always hide my address**
  `NO_PAIR_CLOSED` does not ask.
* Every start of a saved choice goes through `Shield.connect`, and `AutoRun.adopt` begins a search at once when the person
  changes the choice of a running session to a single server, because the core refuses that one. Without consent the
  core receives empty entries at the saved public positions. Two servers of the person are tried first (`ownKeys`).
  `Known.met` uses bounded sets of hash prefixes across restarts. It ranks previously tested servers last among the
  second servers and excludes remembered first servers that carried traffic, including a reserve that took over.
* `Health.pair` comes from the entry in use. A name such as "🇵🇱 → 🇯🇵" proves nothing, because any list can use it.
* `Look` sends downloads through the active pair only. A failed transfer cannot retry directly. Before a session,
  `Shield.direct` restricts which personal servers may help with a download.
* `ReserveKeeper` and the measurements of the page Countries rest while the level is chosen: they contact servers directly.

`PWB_PAIRS=list.json PWB_PAIRS_STEP=search go test -run TestRealPairs -v .` tries it with real servers.

**The reserve** (`Reserve`, `ReserveKeeper`) is for the day when nothing can be downloaded. It
holds up to 100 live servers, encrypted like the keys. Names of servers become addresses while the
network is open, because later nobody may answer for them. Servers at approved addresses come first,
one of every subnet before the second one of any, then those that have worked, then port 443 over TCP. In every country the
servers that have answered in a search join it, and an empty one begins with `Seeds.limited`. `public_sources.json` alone
decides which lists are downloaded for it: a region
has them when some list there is made for such networks, and its other small lists fill up
the rest. In a mobile network of any other country nothing is downloaded, and without a mobile
network every such region counts. A new list for another country needs no change of the code.
The app collects them once a day after the consent on a network without a data limit, or up to 60 servers every
third day on mobile data, not while roaming, and only while it is on the screen or its VPN runs. Servers of strangers from the codes of a computer, a `.pwopen` file or
a public list join it at once. **Delete all keys** deletes it too, and the list of `Known`.

### Pool version 2

The desktop and the phone exchange nodes as JSON in Mihomo's own spelling.

```json
{"pwbpool": 2,
 "nodes": [{"name": "Home", "type": "vless", "server": "203.0.113.7", "port": 443,
            "uuid": "…", "tls": true, "servername": "www.example.com",
            "reality-opts": {"public-key": "…", "short-id": "…"}}],
 "subscription": "https://example.com/list"}
```

Each entry is `Node.outbound()` of
[`proxy_workbench/unblock/nodes/model.py`](../../proxy_workbench/unblock/nodes/model.py).
The same table of accepted fields is applied in the app and again in the core
process, so an imported file cannot name a certificate path, another
outbound or an interface. Entries of other types are skipped and counted.
`subscription` is optional. `public`, also optional, lists the positions of nodes
that the desktop took from public lists, and the review warns about them. In an encrypted `pool.pwb` the container equals
[version 1](#import-and-connect) with the version byte `0x02` and up to 1 MiB of
UTF-8 text. The byte belongs to the authenticated header. Version 1 files work
as before.

### How it works

The service hands the TUN to a child process of the same app, as for the
private pool, and sends one framed request over a one-use Unix socket. The
child builds the Mihomo configuration itself. There is no listening port or
controller, and the core writes no files. Names resolve to placeholder
addresses inside the core, so a node receives the name of the site and the
local network never sees it in a DNS request. Each start of the child takes
another block of 198.18.0.0/15. An app that still holds an address from before a
change of the network then reaches the right site by the name in its first bytes,
or gets an error at once, and never another site. The child reports only list
positions and delays. A network change ends the child and starts a new one with
the same TUN after a second. When Android only confirms the same network again, a working
child stays and checks its connection.

The first byte on the socket names the request: `1` and `2` are the private pool
with and without the TUN, `3` and `4` the same for this mode, `5` is
[a question about the network](#questions-about-the-network). Then follow the
length (uint32, big endian) and the JSON body. The child answers with one-byte
tags:

| Tag | Content |
| --- | --- |
| `B` | One unconnected socket to bind to the network. The app answers `B` |
| `S` | uint16 length and a report: `now`, `rows`, `denied`, `cuts`, `slow`, `forms`, and for a session `real`, `cut`, `sites`, `why`, `calls`, `silent` |
| `+` | The session works or the check passed. Repeated every ten minutes |
| `!` | Nothing answers, or it is time to choose again. The child ends |
| `D` | uint32 length and `{"id", "name"}`: a name for Android's resolver. The app answers `D` with `{"id", "outcome", "addresses"}` |
| `L` | uint32 length and `{"at", "size", "whole"}`: one of several lists. Its bytes follow as `F` |
| `F` | uint32 length and a part of a download |
| `R` | uint32 length and the result of a question. The child ends |

`C` from the app asks a session to check its connection now.

### The button in the quick settings

`QuickTile` belongs to Android's `TileService`, `TileFace` decides what it shows and what a tap does. It is lit only for
`CONNECTED` and `BYPASS`. It is no "active" tile: Android then asks for the state whenever the person opens the quick settings,
so an ended process or a restart never leaves a lit button behind. While they are open, `QuickTile.changed()` follows every
message of the service and of the search. A tap starts `TunnelService.AGAIN` only when the question about strangers is answered,
Android allows the VPN, no other VPN runs and a choice is saved. Otherwise it opens the window. `AutoRun.searchNext` lets the search go on
without the window when the saved server is silent. On a locked phone only switching off asks for the PIN.

### Sites past the VPN, sites that must open, ads and calls

* `sites.go`: `Direct` in the request lists the sites that the person has sent past the nodes. Their rules stand right after those of the
  private networks and lead to `DIRECT`, never to the outbound that takes a closed site to a node. When a longer name of `Domains`
  lies below one of them, it goes first. Datagrams to such a site are refused, because the core sends every datagram of one local socket
  the way of the first. The app sends no list while **Always hide my address** is on.
* `ads.go`: `BlockAds` puts one rule in front of all others. It refuses the exact names of `ads.gz`, about 92,000 of Steven Black's
  hosts file (MIT, `ads.LICENSE`), except below the names of `Domains` and `Direct`. The set takes about 1 MiB of memory and 0.5 MB in the
  APK. Checks of a node do not run through the rules. `release/ads.py` renews the file from a pinned commit, and the tests
  fail when a name that the app needs is in it.
* The sites that have to open (`MustScreen`, up to four) take the way of the AI services, as questions with `Site` in `services.go`. `Must`
  holds the words, `ServiceDesk.wanted()` joins them with the ticked services, and `AutoRun.seek()` looks for the server.
* `calls.go`: after the first proof of a node that carries all sites, STUN questions go through that node to two operators.
  `calls` in the report is the shortest answer in milliseconds, `-1` when no datagram came back, and is missing while nobody knows.

### Questions about the network

A child without a TUN answers one question. The app binds each of its sockets to
the physical network, so the answer never describes the tunnel.

* **`site`** finds out why a site does not open. The steps, codes and confidence
  are those of [`unblock/diagnosis/diagnose.py`](../../proxy_workbench/unblock/diagnosis/diagnose.py). When the
  site is closed, the child also tries the bypass on it and reports whether that
  opened the site here.
* **`allowed`** tells whether the network opens only approved sites, and whether datagrams pass. `scene.go` goes further than
  the desktop: `github.com` and `8.8.8.8` alone prove no open network, because strict ones were seen to leave them open. Then
  large services, a few everyday sites of the country and quiet pages of different owners are asked. When something opens and every
  quiet page is silent, only approved sites open here. No list of the country is needed.
* **`entry`** does a task of the desktop wizard that prepares an entry server. The
  format is described in
  [`unblock/servers/entry_wizard.py`](../../proxy_workbench/unblock/servers/entry_wizard.py). Besides the
  address in the task it contacts only the approved and control sites of the
  wizard, whatever the task says. It refuses to run while a VPN is on.
* **`fetch`** downloads one https address: directly, with the bypass, then through
  the nodes of the person. This app is outside its own VPN, so without it an update
  or a subscription would stop at the block that the VPN goes around.

* **`warp`** registers this phone, deletes the registration or finds an address, see above.

* **`lists`** loads several lists in one child, three at a time. The addresses of a list race: the next one begins after
  two seconds in which hardly anything comes, and after five the nodes help. A list that keeps coming has the line for
  itself, and it comes packed, which is an eighth of its size. A host that has failed goes last for the next list, and
  the form of the first bytes that opened one host is the first for the others. A list that the network cuts is worth its
  whole lines, and of a long one the app reads 400, spread over all of it. While a session is on (`Only`), the nodes are the
  only way.

The encrypted resolvers judge names with the root certificates inside the core.
A root that somebody installed on the phone is therefore noticed.

### Questions about the connection

The page "Speed and cleanliness" asks the core of the running session, with `Q`, a length and `{"ID","Kind"}`. The answers have the same letter,
a 16-bit length and the number of the question. A new question ends the one before. `speed.go` and `clean.go` answer:

* **`speed`** takes at most 10 seconds and 25 MB: a delay, four downloads, four uploads. It reports every 200 ms. An upload counts after the
  server has confirmed it, because the buffers of the phone take bytes at once. The test files are those of `speed.cloudflare.com`, whose
  own open-source test uses the same addresses, and of `cachefly.cachefly.net`, the public test file of that network. The test hosts of Hetzner are not used: they close every request from a hosting address. An unmeasured value is missing, never zero.
* **`clean`** learns the exit from `1.1.1.1` and asks [proxycheck.io](https://proxycheck.io/api/) (100 questions a day without a key),
  [IPQuery](https://ipquery.io/) (single addresses without a key; its page states no further terms), the Tor Project and three black lists that anybody
  may ask through a public resolver. Spamhaus refuses such resolvers, so it is not asked. The rules for answers of a list are those of `proxies/checks/probe_dnsbl.py`.
* **`leaks`** compares the address, its IPv6 twin and the resolver behind two test names with and without the session. The address of the phone stays in the
  core. `Checkup.routes` adds what Android says about the routes of the VPN.

`SpeedTest` and `AddressCheck` turn the answers into words, and `CheckTest` keeps silence from becoming a good word.

### Parts of the source

The engine: `main.go` has the handoff and the private pool, `policy.go` the request,
the accepted fields and the rules, `hello.go` the divided first bytes, `names.go`
the resolvers, `session.go` the choice of nodes, `health.go` the proof of a
connection, `tor.go`, `bridges.go` and `warp.go` the two ways with a question of their own, `probes.go` and `datagrams.go` single measurements, `diagnose.go`,
`reasons.go` and `advice.go` the conclusions, `proxies.go` the search for free proxies, and `look.go` the questions.

Classes without Android, tested on the JVM: `Health` (the status), `SiteCheck`,
`EntryTask`, `QrSeries`, `Qr` and `QrReader`, `Handoff` (`.pwopen` files),
`FieldReport`, `Updates`, `AutoWay` (the ladder), `Learned` (what passed in each network), `Reserve`, `Queue` (the order of strangers' servers), `Proof` (what the core says about certificates), `Seeds`, `Approved` (approved subnets), `Moment` (the main page), `Trouble`, `Progress`, `Countries`, `Spellings` (what people type for a country), `Atlas` (all servers by country), `Finds` (servers that have shown their country), `Exit`, `Rate`, `TunnelRoutes`, `PublicLists`, `ProxyFinder` (free proxies), `ProxyLines` (proxies as sellers write them), `LocalPage`, `Incoming`, which tells what
a scanned or pasted text is, `Problem`, which turns a code into words, `Project` (links to GitHub, the rules of the one invitation and the form for an error) and `Lang`.
Android parts: `Invite` places that invitation on the main page, `Look` asks the questions, `ApkFiles` reads signatures, `ShareFiles`
hands files to other apps, `CodeCamera` gives the frames of the camera.

`MainActivity` is the only window. It keeps a stack of pages, each a subclass of
`Screen` named after what it shows, and `Ui` draws their controls. `Offer` has the one
sentence for every failure, the quiet button under **Try again** and the steps that follow a
site check. It needs no Android, and `OfferTest` goes through every case: "no network" never
sounds like a block, and no advice turns off a key that works. `Flag` reads the country from
the name of a key, and nobody is asked for it. Everything that
comes from outside, a link, a shared text or a file, goes through `take` and
`openFile` and ends on a page that asks the person. A page that holds
somebody's servers is not restored after the process was stopped. `TunnelService.update`
gives new keys or rules to a running session behind the same interface.

The app has no third-party library besides the core and the program tor. Android itself cannot read QR
codes without Google services, and a decoder library would be one more dependency to
trust and to update in an app that holds keys, so `QrReader` does it in 330 lines.
`CodeCamera` uses the
older camera interface: it gives grey frames in one array and works on
every phone.

### The model for the pages

A page asks `Model` and nothing else, on the main thread. It gets immutable values and needs no
word about nodes, ways or modes. `MainActivity` refreshes the page after every change.

| The page wants | It calls |
| --- | --- |
| The main page | `Model.now(app)`: `state`, and only the fields that belong to it |
| The big button | `Model.press(app)`. It switches off while `now.on`, also after a failure. While `Model.asked(app)` is false, show the question and call `Model.agree(app, others)` |
| The ring of a search | `now.step`, `now.done` of `now.total`, `now.fraction`, which never goes back |
| "For sites you are here: Netherlands" | only when `now.hidden`; the country is `Countries.name(now.country)`, the address `now.exit.address`. With `now.serverless` sites see this phone, and the page says so |
| A failure | `now.reason.text()` and up to three buttons `now.help`: `help.text()`, `Model.take(app, help)`. Also in `CONNECTED`, when the country just chosen does not answer and the connection before goes on |
| Countries | `Model.openCountries(app)` once, then `Model.countries(app)`, `Model.loading()`, `Model.choose(app, null)` for the fastest server. A row is `checked()` only when sites have seen the country, else `claimed` tells how many servers there are to try |
| One country | `CountryScreen.open(app, code)`. The page draws `Model.place(app, code)`, and every button of it is `Model.hunt(app, code, server, other)` |
| Speed graphs | `Model.watch(app, drawn)` in `resumed()`, `Model.unwatch()` in `paused()` and `leave()`, `Model.rate()` in between |
| Settings | `Model.everything(app)`, `Model.alwaysHide(app)`, `Model.others(app)`, `Model.apart(app)` for the apps that stay outside |

`trouble_*`, `help_*` and `step_*` in `strings.xml` belong to these enums. The model never says
"key".

### The look of the pages

Every page outside of the main one is made of `Parts`: a page says what it shows, and this class how it
looks. A page has one headline, at most two short sentences and one bright button. What only some people
need is behind **More details**.

The app is dark unless the person chooses otherwise. `Theme` puts the choice into the configuration of the window, and
`Locales.wrap` passes it on together with the language, so `drawable-night-nodpi` follows it as well. The style in the manifest is
dark in every folder: Android draws the first window from it before any code runs.

| Part | For |
| --- | --- |
| `head`, `lead` | The way back, the sign of the app, the headline and the sentences below it |
| `art`, `emblem` | A picture of `drawable-nodpi`, or a large sign in glass where there is none |
| `card`, `group`, `row`, `toggle`, `choice`, `answer`, `step` | Panes of glass and what lies on them. TalkBack reads a row once, as a button, a switch or a choice |
| `main`, `second`, `danger`, `quiet`, `pair` | Buttons by their weight |
| `Field`, `chips`, `details` | What is typed, small answers, and the rest behind one tap |
| `busy`, `result`, `code` | Work in progress, its end with a picture, and a QR code |
| `calm` | A short page: spreads the free height, called at the end of `build()` |

Pictures move and rings turn only while the window is visible, and not at all when the person has
turned animations off in Android. `line_*.xml` are icons of two strengths that take one tint, `site_*.xml` the
signs of known sites, `art_*.webp` illustrations without a background, one for each theme. A QR code stays
dark on white with nearly square corners and a border of four points: weak readers miss inverted codes and round
corners. aapt2 adds a version to the names of the folders of the art, so `release/release.py` knows both names
and compares every illustration with its source.

### Texts and languages

Every text of the screen is in `res/values*/strings.xml`: English and the 11 other
languages of the desktop, with the same names everywhere. The code asks for a text
by its name, `Lang.t("add_key")`, so the classes that run on the JVM use the same
files. Values are numbered, `%1$s`. `TextsTest` fails when a name has no text, a
text is not used, a language lacks one or changes its values, Russian words are
left in another language, a button is too long for a screen of 320 dp, or a page for everybody says
"key" instead of server, link, code or file.
`tests/android/test_android_screens.py` in the repository root compares the main labels
with the Open internet tab of the desktop and the list of permissions with the
reviewed one. A phone with a language that is not among the 12 gets English, or
Russian where that is understood more often. `resources.arsc` holds all of it.

## Television and other processors

`ABIS` names the packages that `build.sh` makes. Everything but the core is the same in all of them, also the `versionCode`.

| `ABIS` | File | Devices |
| --- | --- | --- |
| `arm64-v8a` (default) | `…-android-arm64.apk` | nearly every phone |
| `armeabi-v7a` | `…-android-armv7.apk` | older and small phones, most TV boxes |
| `x86_64` | `…-android-x86_64.apk` | Chromebooks, emulators |

```sh
OUT_DIR="$(mktemp -d)" NDK=/path/to/ndk ABIS="arm64-v8a armeabi-v7a x86_64" ./build.sh --test-only
```

Go links a program for Android on ARM64 by itself. For the other two it needs the C compiler of the Android NDK. Only the start of a
thread comes from C then: names and users stay in Go (`netgo`, `osusergo`), so all three behave alike. The segments of every core
have an alignment of 16 KiB.

**Updates.** `Updates.installed()` takes the kind of the package from the folder of its core, never from what the device understands:
an ARM64 phone can also run the 32-bit package. `Updates.judge()` compares the folders of `lib/` in the file and in the installed app, so a
mirror cannot hand out another kind.

**The remote control.** `Remote.java` draws the light around the control that has the focus, gives it to the bright button of a page
first (`setFocusedByDefault`), returns it to the same row after Back or when a list is filled again, and ignores OK for 450 ms
after a new page or after the light had to move to another control by itself, so a double press never answers the question about shared
servers and never cancels the search that it has started. With a finger on the screen it does nothing. New controls need no code for
this as long as they come from `Ui` or `Parts`. On a television the window has margins of 48 and 27 dp.

`tests/device/remote.py` walks through the app with keys on an emulator, `open_key.py` gives it a key and opens a page through its VPN. The workflow `android-tv.yml` does it on images of
Android TV, Google TV with memory pages of 16 KiB, and phones with Android 8.0 (1 GB of memory), 8.1, 9, 10, 16 and 17, all x86_64, and runs the tests of the core
as a 32-bit program. No emulator for ARM runs on those machines. So `tests/device/old_arm.py` starts the core for arm64-v8a and Tor with QEMU
and the linker and libraries of the real images of Android 8.0 and 9, and the core for armeabi-v7a with those of Android 7.1, the last image that has them
for 32 bits.

**More checks on emulators**, all in `android-tv.yml`. Start it by hand with one part, or with `all` for a tag before a release:

| Part | Script in `tests/device` | What has to come true |
| --- | --- | --- |
| `start` | `help_walk.py` | Help in three questions in airplane mode, with the keys on a television and with a finger on a phone: every answer ends in one step with a button |
| `start` | `talkback.py` | Android 16 and 17: TalkBack of the image names the big button, the country, an error and the disconnect. `Voice.java` is the voice of Android here and writes down what it is told to say |
| `start` | `home_network.py` | Android 17 with the permission for the home network and after it was taken away |
| `second` | `second.py` | One emulator fetches the package for a TV box, refuses changed and foreign files and hands it to a second emulator, which installs it as a 32-bit app |
| `life` | `life.py` | The VPN comes back after a killed process, an update, a restart and ten minutes of deep sleep, and stays off after a manual disconnect: Android 8.0, 10, 16, 17 and Android TV |
| `night` | `night.py`, `soak.py` | 24 times deep sleep with a count of wake-ups, processor time, alarms and packets, and thirty rounds through every page. Every Friday night |

With `trial` the English words stand in for texts that are not translated yet. `packages` takes the number of an earlier run when only a script
has changed.

**Android 17.** The app runs there and still has `targetSdkVersion` 35. With 37 Android would close the home network until the person answers
a question. Sharing the VPN with a console would stop after an update, and the sign-in page of a hotel, which mostly has an address of the local
network, would stay empty. There is also no image of a television with Android 17 to try it on. Before the target moves, these places need the question
in front of them: every page with `HomeNetwork.warn`, servers of the person in the home network, and the core with "Block connections without VPN", which
carries printers and boxes through the tunnel. `onBackPressed` needs an `OnBackInvokedCallback` from target 36 on.

**Packages for other devices.** `OtherDevice` and `ApkFiles` fetch the package of the installed version for another processor, only by a tap and with the
checks of `Updates`. It lies in `no_backup/others` until `Restarted` hears of the next version. A build for a store has no such choice, because the store signs
its own package.

**Help without internet.** `help_tree.json` is a copy of `frontend/app/help-tree-data.js` with the words in 24 languages. `packaging/help_tree.py --write` makes
it, and `packaging/help_tree_android.json` names the page behind each button.

**Android 8 and 9.** `minSdkVersion` is 26. `tests/levels` lets D8 name every call that is newer, and the build ends when one has no question for the
version around it. What stands in for the missing parts:

| Missing below Android 10 | What the app does |
| --- | --- |
| `VpnService.isLockdownEnabled`, `isAlwaysOn` | `OldAndroid`: two rows of `Settings.Secure` decide what the app does (home network inside the tunnel, no pause). They are no promise to apps, so the screen never says that sites stay closed. It asks the person to look and opens the settings |
| `NetworkCallback.onBlockedStatusChanged` | `LinkCallback`: the first word about the addresses of a network counts as "open". `getActiveNetwork` gives no network when this app may not use it |
| `DnsResolver` | `Look.ask`: `Network.getAllByName` on up to six threads. The reason of a missing name is unknown then |
| `VpnService.Builder.setMetered` | Nothing. Android 8 and 9 take that from the network below |
| `MediaStore.RELATIVE_PATH` | The person chooses the place for a picture (`ACTION_CREATE_DOCUMENT`) |
| `InetAddresses`, `BiometricPrompt` with a PIN, `Intent.setIdentifier` | `Os.inet_pton`, the window of the keyguard, an address in the intent |

Android 8 also lacks `SigningInfo`, `ImageDecoder`, `Typeface.create` with a weight, `DisplayCutout` and headings for TalkBack. Below Java, the C
code of Go looks for a free place in the memory of a thread by itself before Android 10 (armeabi-v7a, x86_64). The core for arm64-v8a has no C code and uses none.

## Private pool quick start

1. **Requirements.** You need your own Trojan/TLS server(s), a public IPv4
   DNS resolver reachable from those servers over TCP and UDP port 53, and
   an Android 8+ device.
2. **App build.** Use
   [Build and test](#build-and-test),
   [Build a disposable test APK](#build-a-disposable-test-apk), or
   [Build and verify a signed release APK](#build-and-verify-a-signed-release-apk)
   (signing requires the owner's keystore matching
   `release/certificate.sha256`; an arbitrary key is rejected). Never import
   real credentials into a disposable test build.
3. **Export and check from Desktop (or CLI).** Use
   [Desktop export](../../docs/phone/personal-vpn-android.md#quick-start-transfer-and-run-on-android-8-arm64)
   with **Encrypt the Android pool (pool.pwb)** or
   [`node-port --android-pool … --encrypt-android-pool`](../../docs/phone/personal-vpn-android.md#export-an-encrypted-pool).
   Plaintext `pool.txt` is accepted only for compatibility.
4. **Transfer privately.** Copy only `pool.pwb` to the phone over a private
   local channel and keep the transfer passphrase separate. After import,
   Desktop is not needed.
5. **Import and check on the phone.** Open **More → For experienced people → Your own
   server pool**. Tap **Open a file** (or
   **Replace the pool**), enter the passphrase and tap **Unlock** (cancel
   if **The open TXT…** appears unexpectedly). Review the servers, enter the
   approved DNS resolver IPv4 and tap **Confirm**. Delete transfer
   copies. Optionally run **Check the pool without VPN** → **Check all**.
6. **Connect.** Set optional session flags (**If the DNS check fails…**,
   **Mobile data only…**, or **Only selected apps in this session**), tap **Connect** and approve Android's VPN prompt. Wait for
   the TCP DNS check to pass. Switch servers later with
   **Switch server** → **Switch to No. …**.
7. **Disconnect and remove data.** Tap **Disconnect** in the app or
   notification. To erase the saved pool and its Android Keystore key,
   disconnect first and tap **Delete the pool**.

**Limitations of the private pool:**

- Imported pools contain server credentials and drop desktop destination
  restrictions.
- The private pool never starts by itself, also not as an always-on VPN; stopping,
  revoking permission or killing the app can restore ordinary networking.
- DNS on port 53 exits unencrypted between your server and resolver; other
  apps may use their own DNS.
- A passing TCP DNS check does not verify UDP, IPv6, throughput or every app.

## License and source

The app is under the [GPL-3.0](LICENSE), because the engine links Mihomo. The complete source of a released APK is this folder at the tag of the release, the libraries that `engine/go.mod` pins, and what `build.sh` takes from `proxy_workbench` and `packaging` of the same tag.
`packaging/notices.py` reads the names and versions of the Go libraries out of the finished `libowned.so`, takes their license files from the module cache and writes `assets/THIRD_PARTY_NOTICES.txt`. The build ends when a license is unknown or does not go together with the GPL-3.0. The page **More → Help → Licenses** (`LicencesScreen`) shows that file. [The licenses of the whole project](../../docs/program/licences.md).

## Build and test

Use macOS or Linux x86-64 with Go 1.27.5, JDK 21, Python 3 and curl.
Put the tools on PATH and run this in the directory containing this README.

```sh
OUT_DIR="$(mktemp -d)" ./build.sh
```

The build downloads open-source tooling and Go modules. When run without
flags, it prints the SHA-256 and absolute path of
`workbench-vpn-arm64-unsigned.apk`. Keep OUT_DIR private. Reusing the same
directory caches the build tools. Nothing is installed or uploaded. There
is no publisher private key, keystore or debug keystore in this source tree
(only the public certificate pin in `release/certificate.sha256`).

* [Mihomo 1.19.36](https://github.com/MetaCubeX/mihomo/tree/v1.19.36)
  runs in the packaged arm64 process. The Android `cmfa` tag lets the app manage
  the TUN without reading Android's package database. The `with_gvisor` tag
  enables the userspace packet stack. Tailscale, ZeroTier, EasyTier and Naive are
  excluded. The build follows upstream's protobuf replacement and pins LZ4
  to v4.1.35 in place of its retracted v4.1.27.
* [miekg/dns v1.1.63](https://github.com/miekg/dns/tree/v1.1.63) implements
  the TCP DNS check. See `engine/go.mod` and `engine/go.sum` for direct and
  transitive dependencies and checksums. The build verifies the modules.
* The build script pins the [public API 35 stubs](https://android.googlesource.com/platform/prebuilts/sdk/+/3af7c93524be6f51e092b87b17f009f13ee98b43/35/public/)
  from AOSP, AAPT2 8.11.1-12782657 and D8 from R8 8.11.32 from Google Maven.
  Their URLs and SHA-256 values are in `build.sh`. No Android Studio, SDK
  manager, Gradle daemon or NDK is needed.

The script runs the input validator, pool edit, app selection and network
recovery tests on the JVM. Simulated app lookups and builder calls cover
stale consent, mixed modes, UID collisions and partial list failures.
A simulated clock, network and worker exercise loss and return, changes
during cooldown, repeated callbacks, stale results, mobile-only pauses,
manual switches, cancellation and explicit stop. A loopback test checks that Mihomo hands off an
unconnected socket and refuses to dial when approval fails.
The Go test exercises descriptor
passing, Mihomo configuration and an encrypted Trojan/DNS exchange on
loopback. Incorrect server names and passwords must fail before recovery.
The JVM USB test produces a real ClientHello using SSLEngine and checks
authenticated CONNECT, refusal before dialing, bidirectional bytes, stop,
traffic limits and expiration against a local TCP fixture. It checks the
numeric destination before substituting the fixture. No external server,
test certificate or Android device is required for that test.
Simulated network callbacks cover blocked or missing startup confirmation,
late events after stop, suspension, default network replacement and loss
during a transfer. The test checks that both sockets close and the old
listener refuses reconnection even when the network returns.
The build verifies the APK archive, manifest, native architecture and alignment.
These checks don't establish that Android has routed device traffic.

The phone repeats words, files and conclusions of the desktop. The examples in
`engine/testdata` and `tests/desktop/phone.json` were recorded from the Python
modules, and the Go and Java tests replay them. `tests/android/test_android_desktop_parity.py`
in the repository root fails when a desktop module starts to answer differently.
After an intended change record the examples again and bring the phone in line.

```sh
python native/android-vpn/tests/desktop/golden.py   # from the repository root
```

The Go test also exercises the open mode on loopback. It starts real Mihomo
servers for VLESS Reality, VMess, Trojan, Shadowsocks, Hysteria2, TUIC and
AnyTLS, runs the whole socket exchange in a child process, and sends requests
through the shipped rules behind a stand-in for a network that blocks by name.
The stand-in inspects single segments, reassembled records and divided records.
WireGuard and AmneziaWG connect to a server built from the same libraries.
The JVM test of links, subscriptions, saved choices and the request text
compares its output with the text that the Go test feeds to the core, and the
keys of its links with those that the desktop computes.

The way through Tor is tested with real bridges of obfs4 and WebTunnel on loopback, imitated services of the Tor Project, and an
imitation of the program tor: the test starts itself under that name, reads the configuration and speaks the control
protocol. WARP is tested against an imitated service and a real WireGuard server. One test leaves the
computer, and only when somebody asks for it. It needs a program tor for this computer, for example from the Tor Expert
Bundle, and calls public bridges:

```sh
cd engine && PWB_REAL_TOR=/path/to/tor PWB_REAL_BRIDGES=snowflake go test -tags with_gvisor,cmfa -run TestRealNetwork -v .
```

`PWB_REAL_BRIDGES` is one of `obfs4`, `snowflake`, `cache`, `meek_lite`, `webtunnel` and `settings`.

`build.sh` runs all these tests.

**The program tor.** `build.sh` takes `libTor.so` out of the Tor Expert Bundle for Android, which the Tor Project builds and signs,
and checks its pinned SHA-256. In the APK it is `lib/arm64-v8a/libtor.so`, because Android starts programs from no other place, and
only in this package: elsewhere the app does not offer the way through Tor. `assets/licenses-tor.txt` has the licences and the address of the source. It adds 3 MB to the APK and the transports in the
core as much again. `WITHOUT_TOR=1 ./build.sh --test-only` makes an APK without the program, and the app then never offers this way.
For a new version change the number and the checksum there, and take the bridges of `engine/bridges.json` from
`https://bridges.torproject.org/moat/circumvention/builtin`.

For the [CLI transfer](../../docs/phone/personal-vpn-android.md#export-an-encrypted-pool)
test, run `python3 -m unittest tests.vpn.clients.test_androidpool160` from the repository
root as a regular macOS or Linux user with Workbench dependencies and
`JAVA_HOME` set to JDK 21. The test passes a real CLI file to the JVM reader
using simulated node checks. It also checks changes to the header, payload
and tag, truncated and oversized files, an incorrect passphrase and duplicate
rows inside an authenticated file.

### Build a disposable test APK

```sh
OUT_DIR="$(mktemp -d)" ./build.sh --test-only
```

This creates `workbench-vpn-arm64-test.apk` with the separate package ID
`org.proxyworkbench.vpn.test` and the Android
[`testOnly` flag](https://developer.android.com/guide/topics/manifest/application-element#testOnly).
Use JDK 21 with `keytool` on PATH. The test build pins Google's `apksig`
8.11.1, generates a disposable signing key in a temporary directory, and
[verifies the APK](https://developer.android.com/tools/apksigner) against
the test certificate using both v2 and v3. Checking v2 independently uses
a verifier range below API 28. The app requires API 26 or later, and Android 8 reads only v2.
A new build has a different identity and cannot update a previous test
installation in place. Keep an independent copy of your own server settings
before uninstalling any test build. No release key is used.

On an authorized arm64 test device with Android 10 or later, use the
[Android Debug Bridge](https://developer.android.com/tools/adb#-t-option)
with the generated path. Never import real credentials for a test.

```sh
adb install -t /path/to/workbench-vpn-arm64-test.apk
```

### Build and verify a signed release APK

Signing requires the owner's PKCS#12 keystore (alias `workbench`, same
store/key password) matching `release/certificate.sha256`; an arbitrary
key is rejected. The repo contains no keystore. Tags must be stable
`vMAJOR.MINOR.PATCH` (`v3.3.3` → `versionCode=3003003`), and `OUT_DIR`
must remain the parent of the release build directory so `release.py`
finds the pinned `apksig.jar`.

```sh
# Two-step (matches CI; --dest must not already contain the outputs)
export OUT_DIR="$(mktemp -d)"
./build.sh --prepare-release v3.3.3
PWB_ANDROID_KEYSTORE_FILE=/path/to/workbench.p12 \
PWB_ANDROID_PASSWORD_FILE=/path/to/password.txt \
python3 -I -B release/release.py sign v3.3.3 "$(cat "$OUT_DIR/release-build-path")" --dest /path/to/new-dist

# Single-step (outputs under $OUT_DIR/build.*/dist)
OUT_DIR="$(mktemp -d)" \
PWB_ANDROID_KEYSTORE_FILE=/path/to/workbench.p12 \
PWB_ANDROID_PASSWORD_FILE=/path/to/password.txt \
./build.sh --release v3.3.3
```

**Servers for the first press.** `SEEDS=/path/to/seed_servers.json` puts servers of public lists into the package, for
people whose network closes every host of the lists. Without it the build takes the
servers of the desktop package, and without those too `--prepare-release` and `--release` stop. The release workflow makes the
file on the day of the release in a job of its own, which has no signing key:

```sh
(cd engine && CGO_ENABLED=0 go build -tags with_gvisor,cmfa,no_tailscale,no_zerotier,no_easytier -o /path/to/engine .)
python3 release/seeds.py /path/to/seed_servers.json --engine /path/to/engine
```

`seeds.py` takes only lists whose licence allows a copy, tests their servers with the core of the app from the computer that
runs it, and keeps up to 240 of many kinds and places. This makes hundreds of short connections to servers of strangers.
Without a network the file is empty.

Outputs are `workbench-vpn-VERSION-android-arm64.apk` and `.apk.sha256`, and the same for every other package in `ABIS`
(only the verified entries of `contents()` in `release/release.py`, v2/v3 signatures only, no
`android:testOnly` or `android:debuggable`). For CI (real tag push by the
repository owner only), `apksigner` verification against
`release/certificate.sha256`, attestation and `keytool` validity checks,
see [docs/development/signing.md](../../docs/development/signing.md#sign-and-verify-the-android-apk).

### Reproducible Android acceptance (B28)

From this directory, use the exact path and SHA-256 printed by your own
`./build.sh --test-only` run. Leave the APK in its build directory so the
check can reuse the pinned tool cache under OUT_DIR. No downloads are needed.

```sh
python3 tests/device/accept.py "$APK" "$SHA256"
python3 tests/device/test_accept.py
```

The first command verifies the digest, package, test flag, app contents and
v2/v3 signatures. It builds a separate instrumentation APK. Android requires
matching signers, so a new disposable key signs the runner and a temporary
copy of the app. Each file inside the copy must match its original SHA-256.
The original APK stays intact. The second command tests host safeguards
with a simulated ADB. Neither command contacts Android.

For the device stage, use current Android platform-tools and an authorized,
unlocked, single-user, offline arm64 Android 10+ test phone or AVD. Use USB
for a phone. Leave VPN consent unset and the screen awake. Set SERIAL to
that device's ADB serial. Keep the test device idle throughout the run.

```sh
python3 tests/device/accept.py "$APK" "$SHA256" --serial "$SERIAL"
```

This repeats the host check and targets only the named device. It refuses
existing installs of `org.proxyworkbench.vpn.test` or
`org.proxyworkbench.vpn.acceptance`. It installs both with `-t` and runs
the following checks inside the test app's process.

1. Check the first page of a new installation, then open **More → For experienced
   people → Your own server pool**. Supply a temporary pending Downloads document
   with two dummy entries and a random password as the result of **Open a file**. Confirm the
   review dialog and check both server rows. The system picker UI is skipped.
2. Verify the non-exportable Android Keystore AES key, decrypt the no-backup
   file with GCM, compare the contents and recreate the activity.
3. Try replacing the pool with a duplicate entry. Require Android's rejection
   message and verify the encrypted file is unchanged.
4. Cancel an exclusion and compare the encrypted bytes. Promote the second
   row, verify that backup consent cleared, then remove the promoted row.
   Decrypt each saved pool to check the order, retained credentials and DNS.
5. Enable app selection. Reject empty, self and malformed entries. Clear
   the option and verify the saved pool is unchanged.
6. Import a protected document with a fresh passphrase. Check the original
   encrypted bytes after a wrong phrase, after cancelling the review and
   just before approval. Confirm and verify the replacement through Keystore.
7. Open the real Android VPN consent screen and choose the system **Cancel**
   button. Check its package, negative button ID and localized label before
   the click. If any of these cannot be verified, stop the test. Require
   consent to remain pending and the VPN service to be stopped. Never grant
   consent during this test.
8. Confirm **Delete the pool** and verify that both the file and key are gone.

The runner deletes its documents and the host uninstalls only packages it
successfully installed. After a disconnect or interruption, check for these
two test packages and pending `acceptance-*.txt` or `acceptance-*.pwb` fixtures
before retrying.
The command fails if the OS hides the rejection toast or consent window
from UI automation. Only a successful device run confirms this stage.
The separate network checks require controlled endpoints. For an isolated
Android 13 guest, use the [network acceptance procedure](tests/guest/README.md).
It checks both IP families, DNS, app selection, failure, a new physical
network and recovery. The scripts belong in a disposable guest only.

## Import and connect

Both encrypted `pool.pwb` exports and compatibility ASCII TXT files carry
one to eight lines, LF or CRLF, 4,096 bytes total before encryption. Each
server must have a different IPv4 and port pair. Use this syntax,
substituting your actual values.

```text
trojan://PASSWORD@IPV4:PORT?sni=DNS_NAME
```

Use a public IPv4, port 1–65535 and a password of 12–128 ASCII letters,
digits, underscores or hyphens. Use a lowercase DNS name matching the
TLS certificate. Optional fields are `&security=tls` and `&type=tcp`.
No labels, percent escapes, other settings or arbitrary profiles.

After importing (see [Quick start](#private-pool-quick-start)):

* While disconnected, select a row and use **Move to the top** or
  **Remove the server** to [edit the encrypted list](../../docs/phone/personal-vpn-android.md#edit-the-saved-pool).
  Confirm the new order with **Save**. Saving clears session choices
  and selects the first row without starting any traffic.
* Use [**Check the pool without VPN**](../../docs/phone/personal-vpn-android.md#check-the-pool-before-connecting)
  to test saved servers without starting the VPN. Set the mobile-only
  option first if required. **Check all** runs one foreground DNS
  pass, with at most two checks in parallel. Compare elapsed times, tap a
  passing row and confirm with **Select No. …**. Closing the report keeps
  the previous selection.
* Before connecting, check **If the DNS check fails…** to allow
  backup servers (all listed servers are eligible, starting with the
  selected entry; disconnect first to change this permission). Select
  **Mobile data only…** for a [pause on all Wi-Fi](#mobile-only-session),
  and optionally [choose specific apps](../../docs/phone/personal-vpn-android.md#choose-apps-for-one-session).
  Allow notifications to see status and the stop action. The service routes
  covered IPv4 and IPv6 traffic via the selected server and excludes its
  own UID so the core can reach it. Devices or policies may have
  additional system exemptions. Use only a server you trust with this traffic.
* To [switch without disconnecting](../../docs/phone/personal-vpn-android.md#switch-servers-without-disconnecting)
  choose another row, tap **Switch server** and confirm **Switch to No. …**.
  To retry the same row tap **Reconnect and check** and **Retry No. …**.
  Both actions require an eligible network and make a single attempt.
  **Replace the pool** and **Delete the pool** work while disconnected.

The optional check uses the same core and TCP DNS exchange. Its one-use
local socket carries a check-only marker without a TUN descriptor. The
child waits for Android to bind its socket to the current default network
before dialing, returns one result and exits without applying a profile.
No VPN service starts. Leaving the panel, changing network or reaching
five minutes cancels the pass. Verify cancellation, a mixed pass and a
mobile-only refusal on Wi-Fi during device acceptance.

The binary transfer format starts with ASCII `PWBPOOL`, version byte
`0x01`, 16 random salt bytes and a random 12-byte nonce. The entire
36-byte header is additional authenticated data. PBKDF2-HMAC-SHA256 with
600,000 iterations on the exact UTF-8 phrase derives the 32-byte key.
AES-256-GCM encrypts the TXT and appends a 16-byte tag. The reader limits
input to 4,148 bytes, authenticates the protected content before parsing,
and discards a pending review when the activity pauses. No plaintext
transfer file is created by the protected export or import.

The app encrypts the stored pool with AES-256-GCM in the app's no-backup
directory. It passes the selected entry, resolver, network mode and TUN descriptor to its
same-UID child over a one-use Unix socket. No SOCKS, HTTP, DNS or control
port listens on the phone in VPN mode. The core has one match-all encrypted route.
DNS uses the configured resolver through the tunnel. After it exits the
server, DNS on port 53 is unencrypted. Other apps may use their own DNS.

The service handles a confirmed manual change on its main looper. The
review must still match the pool revision and current attempt. It cancels
the previous worker and timer while retaining the same TUN. The single
worker queue waits for child exit before handing the TUN to the next
process. Until DNS succeeds, covered traffic remains blocked. A failed
manual check, **Cancel the switch** or loss of the network during that
check leaves the service waiting for manual action, even after network
recovery. Success restores normal recovery with the original permissions.

Before reading the TUN and every 15 minutes afterwards, the core checks for
a matching root NS answer through the selected server over TCP. UDP, IPv6
and individual apps need separate checks. If the DNS check fails, the core
exits. Android's service retains the TUN descriptor. By default it retries
the same endpoint after 15 minutes. With backup permission, a failed DNS
check advances to the next listed server, wrapping to the first as needed.
A full unsuccessful pass normally triggers a 15-minute wait. Success resets the
attempt count. A local process failure waits and retries the same endpoint.
A refused page or application response is never a trigger. The service
displays the current server number in its foreground notification.

While the service is running, it watches the default network for its
excluded UID. Loss, suspension, blocking or replacement stops the child
and cancels any pending retry. The service keeps the same TUN, including
both default routes. It waits for an unblocked, unsuspended non-VPN
network with the Internet capability. When the network returns, even
with the same identity, the service gives it two seconds to settle and
starts a fresh pass with the interrupted server or the next scheduled
retry. Network-triggered passes start at most once per minute. This can
shorten the 15-minute wait. Android revalidation is another recovery
signal. By default Android validation is optional. The VPN always checks DNS.
Stopping the VPN cancels all retries and unregisters the network callback.

Stopping the service, losing permission or killing the app can restore ordinary networking.
Android starts an always-on VPN only in the open mode.

### App selection

The default builder uses `addDisallowedApplication` only for this app.
**Only selected apps in this session** instead uses
`addAllowedApplication` once per reviewed package. The manifest declares
a MAIN/LAUNCHER visibility query for Android 11+. Workbench looks up typed
names individually and requests no additional permissions. It rejects its
own UID, shared UIDs, unavailable packages and duplicate names.

Only a random ticket crosses the service start boundary. The in-memory
request binds the pool revision, server, network and backup settings to
the reviewed packages, UIDs and installation and update times. Split
approval expires five minutes after preview and permits one setup attempt.
The service checks the selection around interface establishment and again
during recovery. A partial failure discards the builder. Selected package
removal or a detected identity change stops the worker and retries while
the original TUN stays open until disconnect. Unselected apps continue
to use the ordinary network. Package changes and Android routing updates
are asynchronous, so disconnect before replacing a selected app.

### Mobile-only session

**Mobile data only…** is off by default. Select it before connecting
to pause on every Wi-Fi network, Ethernet and other non-cellular defaults.
It grants no exception for home Wi-Fi. The app neither reads SSIDs nor
changes the default network. During a pause the parent keeps both TUN routes.
Covered apps lose connectivity, including DNS. There is no direct fallback.

The session waits for a validated cellular default with no other reported
transport, including at initial startup. The same two-second delay and
one-minute rate limit apply. A successful DNS check allows traffic. Mobile
charges can apply. Manual retries and server changes keep this restriction.
Backup permission is independent. **Disconnect** ends the session, cancels
automatic return and resets the choice.

For this mode the core sends each unconnected transport socket over the
existing control channel. The service checks the session's network against
the current default before and after Android's `Network.bindSocket`.
The core waits for acknowledgment before connecting. A failed bind closes
the channel. This also covers new dials while a change callback is queued.

### Selecting the network below the tunnel

On Android 13 a default network callback can report the newly established
VPN even though its own app is excluded. Binding the next socket to that
interface would be incorrect. Workbench listens separately for internet
networks with `NET_CAPABILITY_NOT_VPN`. It tracks capabilities and blocked
status for each network and waits for both before starting a check.
Default network events prompt a lookup of the excluded UID's active
network on the main queue after the callback. A secondary connection
does not become eligible just because it is available. Losing the selected
link or receiving a block pauses the session. The service checks the UID's
network again around each socket bind.

## Mobile proxy over USB

Follow the [phone and ADB steps](../../docs/phone/personal-vpn-android.md#mobile-proxy-over-usb)
for **Mobile proxy over USB**. This is a separate, manually confirmed
mode on the page **For experienced people**. Keep the panel visible, VPN disconnected and your
own validated cellular connection as the default. No pool is required.
`ACCESS_NETWORK_STATE` allows the app to inspect the active network and
monitor changes. The listener waits up to ten seconds for Android to report
both eligible capabilities and unblocked access on the selected network.
It rechecks the default network during panel updates as well as before
and after socket binding and connection. A failed check ends the session.
It binds each outgoing socket to that one Android Network.
There is no fallback to Wi-Fi, network reconfiguration or background proxy.
The one allowed destination is a reviewed domain and public IPv4 on port
443. A random 32-byte session password protects the IPv4 loopback listener.
Before review, choose 1–8192 KiB and 1–300 seconds. Each blank field
uses its maximum. The panel reports both directions and the shared
remaining TLS byte allowance. Writes reserve bytes before forwarding.

After loss, the panel releases the listener, sockets and callback. A
[fresh review](../../docs/phone/personal-vpn-android.md#after-a-mobile-interruption)
keeps the same destination. Lowering either limit also keeps the counters
and the original deadline through all interruptions and reviews. With both
limits at their maximum you have up to five minutes to authorize another
full session. Every new session requires manual confirmation, a fresh
password and new Android network checks. No prior approval, callback or
open connection transfers.

Use the [paired command-line check](../../docs/phone/personal-vpn-android.md#verify-a-forward-from-the-computer)
to verify the forwarded session and make one request without sending
the password to a listener. The phone and computer exchange fresh
challenges bound to the target. Standard HTTP clients still use Basic
authentication over the local forward.

To check on your own device, cancel the review first. Verify that Wi-Fi as
the default, an active VPN, an incorrect password and a different SNI cannot
reach the service. Check the source in your server logs on an authorized
request. Test **Stop**, leaving the activity, losing mobile data and
changing the default network during transfer. Verify the old port closes
and no connection retries over Wi-Fi. Remove each ADB forward separately.
The JVM test covers invalid limits, expiry while waiting for approval,
stale credentials, delayed callbacks and an exact two-way limit shared
across a reconnection. A separate Android 13 test used a virtual USB
controller and a simulated cellular link in a Linux guest. It exercised
the app, ADB, the CLI and an isolated TLS service, including loss, refusal
of the old password and reconnection after a fresh review. Check physical
USB, carrier behavior, Wi-Fi transitions and VPN exclusion on a phone.

## Device acceptance before distribution

On an authorized phone with the disposable test build, import two
controlled servers. Decline consent first and verify no VPN starts. Accept
on the next attempt. With the computer disconnected, check both IP families
and DNS against your own test services. Confirm the observed source is the
selected server, and check that no direct DNS goes to the access network.
Interrupt that server, observe the failed check, restore it and observe a
successful retry. Repeat with backup permission and verify the next server
is selected automatically. Disconnect both test endpoints and verify that
the client waits after one pass and does not send application traffic
directly. During the 15-minute wait, restore one server and cycle the
default network. Check that the client retries early. Repeat with a
Wi-Fi to cellular change while connected and with a temporary suspension
of the same network. Verify no direct app traffic during either transition.
Stop while offline and verify the VPN stays off when the network returns.
Repeat with **Mobile data only…** selected. Start on Wi-Fi and
check that both app traffic and server probes stay blocked, including after
a manual retry. Switch to validated mobile data and check the DNS probe,
server address and app traffic. Return to Wi-Fi during transfer and during
a retry wait. Check the Wi-Fi capture for direct app traffic and server
connections. Disconnect while paused and verify cellular return leaves
the VPN off and the box unchecked.
Cancel a server change at review and check that the old connection survives.
Confirm the change during a transfer. Check the old sockets close, the VPN
interface remains and the source changes only after a successful DNS check.
With backup allowed, try an unreachable server. Verify no direct app traffic
or extra probes after 15 minutes or network recovery. Repeat with cancellation
during the check and with network loss. Confirm a manual retry to resume.
Test app selection with two controlled apps. Cancel the preview first.
Approve just one app. Compare IPv4, IPv6 and DNS at your own endpoints
for both apps during use, Wi-Fi pause, network return and server changes.
The unselected app should retain ordinary connectivity. Remove a selected
test app during review and then during an active test session. Verify
startup refusal or a halted tunnel respectively. Check that network return
cannot resume an invalid selection. Disconnect and verify the list clears.
Verify stopping from the notification, revocation from Android Settings,
reopening the encrypted pool, and deleting it. Keep credentials out of
screenshots and logs. These device checks remain outstanding.

Check the open mode separately. Without a server open a blocked site in two
browsers and compare **Check sites without a server**. Add a list with a dead first node and
verify that the automatic mode skips it, then stop the current node and verify
the switch. With **Everything** confirm at your own endpoints that
IPv4, IPv6 and DNS leave only through the node, including during a change from
Wi-Fi to mobile data. Without it confirm that an ordinary site sees your own
address. Verify that an app marked in **Apps without the VPN** does not see a VPN.
The test build starts in Russian so that the acceptance checks above find
their labels. **More → Language and theme** changes it.

Check by hand before a release:

* Scan a code with the camera, a series of codes, and a picture with a code, also through
  **Open a file**. Refuse the camera once: the page asks again. Refuse it twice, then allow it
  in the settings of Android and come back.
* Refuse the VPN permission. Then set another VPN as always-on and tap **Connect**: the page
  must say that Android showed no window and open its VPN settings.
* On the page of a task turn Wi-Fi off from the shade. The page must notice it by itself.
* Open a `pwb-entry://task/` link and a `.pwopen` file from a messenger, a browser and the
  file manager. Share the text of a key to the app.
* Install an older signed build, connect, and let it update from a release: on Android 8 to 11 by the notification, on 12 or newer
  while the phone lies idle on Wi-Fi. The VPN must come back, and the notification must not appear twice for one version.
* Open every row of **More → About the project** and the button **Report on GitHub** after `adb shell am crash`: the browser
  must show the page or the filled form, and nothing may be posted. Install the app once from a browser and once from a file
  manager, and look whether the first connection shows the line about GitHub.
* Send the APK over Bluetooth. Turn on the hotspot, use **Open the page** and download both
  files with another phone. Leave the app and verify that the page stops answering.
* Install an update from the page **Update the app** and from a bundle. Verify that a file with
  another signature is refused.
* Turn on **Always-on VPN** and restart the phone: the VPN must come back after the first
  unlock. Repeat with **Block connections without VPN**, then without any key.
* Restart the phone and update the app while connected without that setting. A notification must
  tell that the VPN is off, and its button must connect.
* Cast to a TV and open the page of the router while connected with **Everything**.
* Change the key, the sites and the rules while connected. Verify with a capture that
  nothing leaves directly while **Everything** is chosen.
* Use TalkBack, the largest font, the dark theme, a turned phone and a screen of 320 dp.
* With another VPN connected, open the app and verify that the other VPN stays on until
  **Connect** is tapped.
* Connect with a key, then end the process with `adb shell am crash org.proxyworkbench.vpn`. The VPN
  must come back by itself. Do it again with another VPN turned on right after the crash, and verify
  that the other one stays.
* Turn the VPN off in the settings of Android while the app is closed. A second notification must
  say it.
* Leave the connected phone asleep for an hour, open the app and verify that **Connected** still
  stands two minutes later.
* Stop the only key's server while connected. The status must change without a tap as soon as
  a listed site is opened twice.
