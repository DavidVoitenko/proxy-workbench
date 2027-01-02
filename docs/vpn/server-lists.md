# The free server lists

The free VPN takes servers of other people from lists that their authors publish openly. Nothing is read before you agree to servers of other people. The app reads each list from its own address or from a copy of it, and it needs no account.

This page is about versions newer than 4.0.0. You need none of it to [connect without a key](../start/no-key.md).

## What is read, and when

| When | What | Size |
| --- | --- | --- |
| You press **Connect** on a computer and allow public servers | Local reserves and the short signed `reliable.txt` list, then full lists as needed | Depends on the number of lists needed |
| You choose a country on a computer | The pre-checked list from GitHub, these 19, 9 more lists and one small file for each of 45 countries | about 1.5 MB |
| The Android app needs new servers | As few of the whole lists as it needs, in the same order | usually under 0.05 MB for a list, 0.5 MB at most |

The numbers are compressed sizes on 29 December 2026. Lists marked `late` in the catalog wait until many servers are wanted, so the first connection is not slower than before. If some country files do not arrive, the app uses the others and keeps the servers it already had. From every list the app takes one server in turn. A list of four thousand servers cannot push out a list of forty.

A list is only a list. The app opens your sites through a server first and connects after that.

<a id="first-page"></a>

### The first page comes before the lists

On a computer the servers that are already there go first: those that worked here before, and the short signed list. They have the line to themselves for three seconds. When one of them opens your sites, the full lists are not read at that moment at all. When all of them are silent, the lists begin at once.

About 20 seconds after connecting, the app reads the lists through the connection, at most twice a day. In them it finds spare servers for the time when the present one stops. It does not do that when you have chosen a country, and not on a line that counts as weak.

The servers are asked together, but they load the pages of the check one after another, the quickest to answer first. Each check loads about 40 KB from every site, because some networks stop a connection after the first kilobytes. Twelve servers at once used to fill a slow phone line for ten seconds. If a server takes long, the next one begins beside it. Nothing is left out of the check: every site still has to open.

## A country in a title is a claim

Titles of servers often name the wrong country. On 22 December 2026 we tried 445 servers for 24 countries from 16 lists that sort by country. 180 opened a page, and 114 of them came out in the country of their list.

One list looks at the exit itself, and the app reads it by country: [Au1rxx/free-vpn-subscriptions](https://github.com/Au1rxx/free-vpn-subscriptions). Of 392 servers 287 opened a page, 286 of them in the promised country. If another list calls the same server by another country, the app believes this one. The country counts as checked only after your own app has seen it.

## Pre-checked list from GitHub

Every three hours and on request the GitHub workflow collects public lists. It rechecks responding servers after a pause, leaves out servers that show false pages, and lets machines and owners [take turns](#who-stands-where). The `servers` branch contains `fresh.txt` and `fresh.json`. The main list has up to 3,000 servers, up to 100 per country. The short `reliable.txt` list holds up to 100 addresses. You can withdraw permission to use public servers and keep your own keys.

After a server with a visible exit country opens a page, the engine runs one small download of at most 512 KB and 4 seconds to measure speed (stopping early once enough bytes arrive). The speed step has a total time limit so a run always finishes on time; if time runs short, the rest of the servers stay unmeasured and are still published.

The branch keeps `life.json` with hashed server keys (the first 16 hex characters of the node key), how many checks in a row each server passed, and since when. If a server misses one check, its count is halved. If it misses two checks in a row, its count is cleared. A missing or broken `life.json` starts a fresh count.

Within each country, stability over the last 24 hours comes first, then lifetime, speed class and response time. See `median_ms`, `median_life_h` and `median_kbps` in `fresh.json` for the medians.

<a id="hosting"></a>

### Which hosting companies pass in your network

A network often closes a whole hosting company at once, or stops every connection to it after the first kilobytes. Then many servers are silent for one reason. From version 4.8.0 each title in our list may end with the number of the network in which the server stands, for example `AS24940`. The number comes from the free database of [DB-IP](https://db-ip.com) (CC BY 4.0) and is missing where the address is a name. Older versions read the list as before.

When the app looks for a server, it counts for each company how many of its servers opened a page, how many were silent and how many stopped halfway. It compares a company only with the other servers of the same search, because on a bad evening all of them are silent. In the next search servers of companies that pass here come earlier and those of closed ones later. No server is left out.

The counts stay on your device, apart for every network, under a hash and not under its name. After four days an old count is worth half, and after two weeks nothing. Your own servers are not counted.

### Signature rule for mirrors

After writing all list files, the workflow writes `manifest.txt` (`version 1`, UTC `time`, then sorted lines of SHA-256, byte size, and relative path for `fresh.txt`, `proxies.txt`, `opens.json`, `report.json`, every `servers/XX.txt`, and every `proxies/*.txt`). When the repository secret `LIST_SIGNING_KEY` is set, the workflow also writes `manifest.sig`: the base64 Ed25519 signature over the exact bytes of `manifest.txt`. Without that secret, the workflow still publishes the list without `manifest.sig` and prints one notice line.

For the apps, the rule is simple. A list straight from GitHub is taken as it is, because the connection itself proves where it comes from. A list of servers from a mirror (jsDelivr, githack, Statically) counts only with our signature. It stands in the first line of every list: `# signed 1`, the path, the time, the number of lines in a block, the hashes of the blocks of 50 lines and an Ed25519 signature. So the beginning of a list that a network has cut can be proved as well. With lines of somebody else the whole list is refused, and the app asks the next mirror. Other programs see the line as a comment. The public keys are in `proxy_workbench/unblock/nodes/signed_list.py` and `native/android-vpn/engine/signed.go`. `manifest.txt` and `manifest.sig` are for everybody who wants to check the whole branch, with the lists of proxies.

To keep many devices from crowding on the same few servers, each device makes one random seed locally (never sent anywhere) and chooses in its own random order among servers that answered within a similar speed band (1.5 times or 100 ms of the best). Starred, pinned and own servers, as well as the Games search for the lowest UDP time, stay exact. Daily list renewals spread over up to 30 minutes of jitter, send `If-None-Match` and `If-Modified-Since` where supported, and back off when GitHub answers 429 or 5xx. When you choose a country with fewer than 20 known servers, the computer and the phone also load `servers/XX.txt` using the same mirrors and checks.

On a computer, Proxy Workbench reads `fresh.txt` first as a regular list of strangers' servers: the same consent, risk warnings and checks apply, and nothing is trusted because of its place. If `fresh.txt` is missing or damaged, the app uses the other lists as usual. A check from GitHub says nothing about your own network: a server that answered from GitHub may be blocked, slow or unreachable from your provider, and your own app still tests it before connecting.

The same run also checks HTTP and SOCKS5 proxies from `proxy_workbench/source-catalog.json` (public addresses without logins), keeping up to 30 per country and 1,000 in total in `proxies.txt` with counts under `proxies` in `fresh.json`. Both the computer and the Android app read `proxies.txt` first under the same consent, warnings and local checks, and fall back to the other lists if it is missing.

The workflow also publishes per-country files (`servers/DE.txt` and others), separate proxy files (`proxies/http.txt` and `proxies/socks5.txt`), SVG status badges (`servers/badge.svg`, `servers/countries.svg`, `servers/checked.svg`), a small `history.json` (up to 90 days, under 200 KB, including a three-hour recheck of up to 300 random servers from the previous list), and a generated `README.md` on the `servers` branch. You can browse the numbers, world map, searchable country list, history charts and voluntary reports (when at least 5 people reported the same country and network type) on the [live servers page](https://proxyworkbench.com/servers.html).

When the server check succeeds, the same run also writes `opens.json`: it asks up to three servers per exit country (from different subnets when possible) whether four AI services from the desktop catalog (ChatGPT, Claude, Gemini, and Copilot) open through them right now. The file holds only per-country counts (`asked`, `opened`, `refused`), with no server addresses, IPs, or links. Only country or region refusals count in `refused`; timeouts, broken servers, and browser checks count in `asked` only. If fewer than ten countries answer or the check fails, the previous `opens.json` stays while it is younger than 24 hours; when present, it is also listed in `manifest.txt`.

<a id="who-stands-where"></a>

### Who stands where in the list

On 2 January 2027 we asked 13,914 servers twice within ten minutes, among them every list of the last two days. This is what we changed in version 4.8 because of it:

- **One machine, one place.** 1,828 entries led to 1,013 different machines: many have several doors, such as Shadowsocks, VMess and VLESS. Now every machine of a country comes once before any second door to it, and no machine has more than three. `machines` in `fresh.json` says how many different ones there are.
- **Not everything on one owner.** One owner had 1,253 of the 1,828 entries and 85 of the 100 places in `reliable.txt`. If his port is closed in your network, all of them are silent. Now he gets at most half of the beginning of every country list, and two fifths of `reliable.txt` and of the iPhone profiles, as long as others answer just as steadily. In `reliable.txt` those come first that have not missed a single check in the last day. An owner is guessed by a common account, address or exit.
- **Good servers are not lost by chance.** About 96 of 100 servers still worked three hours later, but only 91 of 100 stood in the next list. Most of the others had simply not been asked, for example because a list of somebody else did not arrive. Now the robot asks the servers of the last list first. When no open list names a server any more, it stays for two days at most, and only while it answers.
- **New servers wait.** Of those that had answered only once, half were silent three hours later. A country with ten or more steady machines lists a new server only after it has answered in the next run too.
- **A second chance for rare countries.** Where the last list had three servers or fewer, a silent one is asked again. It still has to answer twice.
- **False pages.** The robot looks at the certificates of four known sites and at three unprotected pages that never change. A server that shows something else twice in a row leaves the list with everything on the same machine and stays out for 14 days. That day none of 6,788 working servers did it. New servers and the short list are looked at every time, the others about once a day. The file `stability.json` keeps a code made from the address of such a server, not the address.
- **The servers in the package have to last.** They are for the first press where neither GitHub nor its copies open. Of the servers packed on 23 December 2026, 146 of 273 still worked ten days later. Now those come first that the robot has seen answer for days: after eight days 77 of 100 servers that had been known for a day still worked, and only 28 of 100 new ones.

On the same morning the robot of version 4.7.0 and the new one made their lists in the same minutes. Three hours later 1,746 of 1,910 entries of the old list answered (91.4%) and 1,576 of 1,629 of the new one (96.7%). If the largest owner had stopped that day, 15 servers of the old `reliable.txt` would have been left and 60 of the new one.

How many servers of a list still answered, all measured in the same ten minutes:

| Age of the list | Still answered |
| --- | --- |
| 40 minutes | 96.8% |
| 4 hours | 96.3% |
| 6 hours | 95.6% |
| 16 to 20 hours | 90% |

`sources` in `fresh.json` shows for every open list how many servers it named, how many were asked and answered, and how many of those no other list had.

<a id="report"></a>

## Public report

On the [servers page](https://proxyworkbench.com/servers.html), choose the count of dropped proxies or open the [report](https://proxyworkbench.com/report.html). The time at the top is in UTC. The main list sizes and AI site counts come from checks less than a day old. A country counts if at least one server there opened the site.

The age chart also includes servers from the separate country lists. Only servers that passed the latest check count. Age is the time since the first check, capped at three hours per repeat check. The median is the middle of these ages. It cannot predict how long a server will keep working.

The second chart counts how often the robot dropped a proxy after seeing a false certificate twice for the same site. One proxy can be checked several times a day. We count probes from published runs. Skipped ports and whole batches that timed out without results do not count.

Each night the robot tries **Connect** with fresh settings. A try succeeds if at least one of three sites opens and the check detects no direct connection. The actual fraction appears beside the rate per hundred. This section stays hidden without a nightly result from the last two days.

[Download report.json](https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/report.json). Its `rows` hold one entry per UTC day for up to 400 days, newest last. Days before the first report have only list sizes from `history.json`. Missing fields mean no data. The report contains no addresses or user records.

## How many servers there are

**In titles**: different servers whose title names the country, before and after the new lists. **Seen there**: servers through which a page opened and came out in that country, from one home connection at one moment. Free servers change every hour.

| Country or region | In titles | Seen there |
| --- | --- | --- |
| Albania | 2 → 3 | 1 → 2 |
| Argentina | 5 → 11 | 3 → 9 |
| Armenia | 1 → 1 | 0 → 0 |
| Australia | 24 → 33 | 15 → 24 |
| Austria | 38 → 64 | 29 → 54 |
| Bulgaria | 18 → 23 | 14 → 19 |
| Chile | 2 → 6 | 2 → 6 |
| Colombia | 4 → 6 | 4 → 6 |
| Croatia | 5 → 9 | 6 → 9 |
| Czechia | 12 → 16 | 6 → 10 |
| Denmark | 8 → 13 | 4 → 8 |
| Egypt | 3 → 4 | 0 → 0 |
| Estonia | 40 → 44 | 7 → 10 |
| Greece | 7 → 13 | 4 → 9 |
| Hungary | 4 → 7 | 3 → 5 |
| India | 18 → 23 | 3 → 3 |
| Indonesia | 0 → 1 | 0 → 0 |
| Ireland | 20 → 24 | 4 → 8 |
| Israel | 13 → 15 | 8 → 10 |
| Kazakhstan | 5 → 7 | 3 → 4 |
| Lithuania | 27 → 29 | 17 → 18 |
| Malaysia | 6 → 9 | 4 → 7 |
| Mexico | 20 → 24 | 13 → 15 |
| New Zealand | 4 → 9 | 4 → 9 |
| Norway | 14 → 19 | 14 → 18 |
| Peru | 3 → 9 | 3 → 9 |
| Portugal | 10 → 12 | 9 → 10 |
| Serbia | 4 → 6 | 0 → 0 |
| Slovakia | 10 → 13 | 8 → 11 |
| South Africa | 9 → 13 | 8 → 12 |
| Taiwan | 21 → 32 | 6 → 10 |
| Türkiye | 31 → 45 | 12 → 17 |
| Ukraine | 7 → 13 | 7 → 11 |
| Vietnam | 7 → 15 | 1 → 7 |

All countries together: 5,488 different servers before, 6,071 after, counted again in the first minutes of 23 December. In the 36 places we looked at, 222 working servers before, 350 after. No list had a working server in Armenia, Egypt, Georgia, Indonesia, Kenya or Serbia that day. In countries with hundreds of servers, such as the United States, Germany or the Netherlands, little has changed.

## The new lists

40 servers of each list that the app did not know yet, checked through its own core:

| List | New servers | Opened a page |
| --- | --- | --- |
| [0xRadikal/Free-v2ray-Configs](https://github.com/0xRadikal/Free-v2ray-Configs), the checked part | 257 of 2,429 | 40 of 40, later 37 of 40 and 33 of 34 |
| [Mahdi0024/ProxyCollector](https://github.com/Mahdi0024/ProxyCollector) | 102 of 1,405 | 38 of 40, later 36 of 40 and 26 of 34 |
| [chenzhihan1751-cyber/node-sub-zixf](https://github.com/chenzhihan1751-cyber/node-sub-zixf) | 163 of 1,344 | 22 of 40, twice, later 11 of 34 |

`fastnodes-hysteria2` opened a page through 4 of 98 servers, so it is now read last.

On 29 December 2026 the lists were looked through again. The repository of `kneta` no longer answers, and MetaFetch took its place. Freedom-V2Ray is read only when many servers are wanted. Both are renewed several times a day, and both have the MIT licence. Their servers were compared with those that the robot on GitHub had checked within three hours:

| List | New servers | Of those already known, passed the check |
| --- | --- | --- |
| [lanzm/MetaFetch](https://github.com/lanzm/MetaFetch) | 26 of 195 | 121 of 169 |
| [MahanKenway/Freedom-V2Ray](https://github.com/MahanKenway/Freedom-V2Ray) | 804 of 1,271 | 349 of 467 |

On 2 January 2027 MetaFetch had grown to 1,605 servers, and of the 1,279 that only it named 16 worked. It is now read only when many servers are wanted. Its place among the first lists went to [morpheusadam/v2ray-config](https://github.com/morpheusadam/v2ray-config), where 469 of 481 answered.

That day we also tried eleven more repositories with a licence. They named 4,036 servers that the other lists did not have, 57 of them answered twice, and 15 led to a machine that we did not know. Eight of these came from [NiREvil/vless](https://github.com/NiREvil/vless), among them one in Egypt, so this list was added. It took the place of barry-far/V2ray-Config, where none of the 162 servers that only it named answered. The other ten would only have cost time.

Of the servers in all the earlier lists together, 2,954 of 8,400 had passed. The same robot checks the new servers along with the others.

One list was tried and left out: 50 of the 57 new servers of HamoonSoleimani/Pr0xySh4rk are entrances of Cloudflare WARP. Their titles say United States, but WARP comes out near you.

## Add a list

The catalog is `proxy_workbench/unblock/public_sources.json`. The computer and the phone use the same file.

- `sources` are whole lists. `format` is `links`, `base64` or `clash`; the phone skips `clash`. `nodes` is the number of servers on the day in `checked`, and it goes up and down.
- `late` means: read only when many servers are wanted.
- `countries` are lists with one file for each country. `{CC}` in the address is the two-letter code, `places` names the countries to read.
- Every list needs a second address on another host.

Before you add one, check that it was updated within three days, that it has servers the others lack, that they are not entrances of Cloudflare WARP, and that a page opens through a sample of them.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
