# Check a personal or group port

Open **Gateway → Check setup** (**Шлюз → Проверить настройку**).
The panel lists running Workbench personal and group ports on 127.0.0.1.
Select one to read its destination counters. Opening or refreshing the list
makes no external request. The panel cannot start a listener, change proxy
settings or route the current browser tab. A stopped or replaced listener
requires a new selection, even if it uses the same port number. If the check
detects this change, the panel clears the selection and counters. Choose
**Refresh ports** and select the running port again.

## Check my IP or a measured exit

**Development checkout, Desktop on 127.0.0.1.** On the **Gateway** tab,
find **Proxy network check**. No lookup starts automatically. This check is
separate from the port and WebRTC observations described below.

- Choose **Check my IP** and review the disclosure. On confirmation, Workbench
  makes one HTTPS request to [ipify](https://www.ipify.org/) and submits
  the resulting address to [proxycheck.io v3](https://proxycheck.io/api/).
  Both providers can see the public address of your connection. The requests
  ignore proxy environment variables. A system VPN or NAT can still change
  the address observed. This action never changes the gateway.
- **Show measured exits** reads the latest local publication. Only current
  public-base rows with an observed public exit address qualify. If the list
  is empty, check that your authorized measurement recorded an exit IP and
  publish the results locally. Browse the list in groups of up to 32. The
  address shown in the selector is the published proxy. The family label
  describes the measured exit, which can differ from the proxy itself.
- Select an entry, choose **Check selected exit** and confirm only if you
  have permission to share its measured address. One direct HTTPS POST goes
  to proxycheck.io. The request sends the IP in the body. The proxy URL,
  credentials, other records and service names are not sent. Review again
  if the publication changes, the selection expires or you navigate away.
  Start the check within 60 seconds of loading the list. Workbench checks
  that the selected measurement is still current before sending the request
  and again when the reply arrives. If another row expires and the selected
  proxy moves up the list, the result still applies to your original choice.

Workbench reads two separate flags in the [provider's v3 specification](https://proxycheck.io/resources/proxycheck-openapi.yaml).
`proxy` indicates a detected proxy. **Possible compromise** corresponds to
`compromised`, which means the provider observed attacks from that IP.
A VPN, anonymity, residential allocation or high risk score alone cannot
trigger either finding. Two explicit negative flags mean neither signal
appeared in this report.

Workbench accepts a matching single-address response with status `ok` or
a [successful `warning` with a message](https://proxycheck.io/api/#status_codes_v3).
It ignores the message text. List overrides or an invalid
[delisting date](https://proxycheck.io/api/#api_responses_v3) give
**Insufficient information**, even with two negative flags. If the address was
listed earlier and has been removed since, two negative flags still count as
clear, and Workbench adds that the provider listed it before. With a positive
flag a closed listing gives **Insufficient information**. The same
applies when the supplied `last_seen` time is invalid, lacks a time zone
or falls in the future. A recent record update alone cannot renew a
detection. If the provider supplies no expiry, Workbench relies on its
current flags.

The online check automatically starts a one-hour local pause only when
**both** flags are positive for the selected exit. With a
[verified local file](#add-a-local-ip2proxy-snapshot) you can also choose
to pause an exit offline. Either pause covers new connections through all
published entries with that measured IP in public gateways and group ports
using the same data folder. Listeners in the checking process apply it immediately. Other
running processes pick it up on their next refresh (normally within two
seconds). New listeners check before opening, including after an application
restart. A group with no remaining eligible entry cannot start.

An existing connection stays open. Personal ports, exported files and other
data folders are unaffected. If a report with two negative flags disagrees
with a PX10 proxy label or an active manual pause, the panel reports the
disagreement and leaves the current status unknown. Two negative flags during
an online pause also leave the result inconclusive. Failed, inconclusive and
single-signal checks leave the deadline unchanged. Only a new online report
with both flags can renew an active pause. It becomes the displayed reason
for the next hour. The first refresh after expiry restores otherwise eligible
entries. For a lasting exclusion use your local denylist.

The private `.exit-pauses` directory holds a writer lock and two bounded
snapshots, `active` and `backup`. Each file contains the full set of up to
1,024 fingerprint records, the salt, original wall and monotonic
timestamps, a version number and a checksum bound to the local data folder.
Each paused exit takes one salted SHA-256 address hash. A manual pause
takes one extra fingerprint derived from that hash to retain its reason.
Neither file stores plain IPs, proxy URLs, API keys or provider reports.
Expired records are ignored and removed on the next pause write. Protect
both files like the original measurements. Someone with either file can
test candidate IPs against the hashes.

On startup and refresh, Workbench checks changed snapshots independently
and uses the newest complete, valid version. If one file is missing, damaged
or older, Workbench can restore it from the other while pauses are active.
This also creates a backup for a valid older single-file installation.
Recovery never restarts the hour or contacts a provider. Unsafe links are
skipped and never repaired. A listener can still use the good copy if
repair fails. Connection selection uses the in-memory result.

Workbench confirms a new pause only after writing and checking both
copies. If a write fails, the check reports failure. A partially completed
write can still leave a usable pause. If both copies are missing or invalid,
running listeners keep the pauses they already know until expiry. **A new
process may admit these exits** because it cannot reconstruct lost records.
The checksums detect damage and copies from another data folder. They cannot
protect against someone who controls the folder or detect a rollback of
both files together.

A flag is a reason to investigate. It cannot establish which device was
involved, whether it was infected or whether the owner consented. Check
your own router, VPN and provider information before drawing conclusions.
Shared or reassigned addresses can yield misleading results. Missing flags,
a failed check or no match do not establish that a device is safe.

The integration uses the [unregistered allowance](https://proxycheck.io/api/)
without a key. The local process caps attempted lookups at 100 per rolling
24 hours. Other clients on a shared address can exhaust the provider's quota
earlier. Workbench never follows redirects or retries a failed request here.
Provider reports stay in memory. The two providers may keep logs.

### Add a local IP2Proxy snapshot

In the Desktop data directory, place a trusted
[IP2Proxy PX10](https://www.ip2location.com/databases/px10-ip-proxytype-country-region-city-isp-domain-usagetype-asn-lastseen-threat-residential)
IPv4 decimal-range CSV as `ip2proxy-px10.csv`. Use the 14-column UTF-8
format without a header, sorted by increasing, non-overlapping ranges.
The file limit is 32 MiB. To enable the check, put the expected SHA-256
alone, as 64 hex digits, in `ip2proxy-px10.sha256`. Use ordinary files
without links. Verify the source separately. The digest checks the bytes
and cannot authenticate the publisher. Remove the digest file to disable
the check. Workbench never downloads or updates the data.

Workbench validates all rows before showing any match. During the session
it keeps at most one range index in memory. The index contains numeric
ranges, flags and relative ages. It stores no search history. Each page
rechecks the entire file against the pin, including when reusing the index.

Choose **Show measured exits** and select a row. This stays offline.
The note refers to the measured exit, even if the proxy has another IP.
Workbench also shows the local result after a successful **Check my IP**
or **Check selected exit**. Both buttons still require the external
requests described above. A file error leaves the online check available.

The note distinguishes residential proxies (RES), public proxies (PUB),
web proxies (WEB) and Tor exits (TOR). A matching row can also carry a
separate BOTNET label from the same publisher. **Last seen** counts days
relative to the publisher’s snapshot. The date of the snapshot and the
current status remain unknown, even if you just installed the file. The
exact sample linked below is marked **Publisher sample**. Neither label
proves infection or lack of consent. A missing match, IPv6 address or failed file
check leaves current use unknown. [IP2Proxy LITE](https://lite.ip2location.com/ip2proxy-lite)
covers PUB, WEB and TOR. The vendor's free sample includes some RES
records. It cannot provide current residential network coverage.

#### Pause a measured exit offline

1. In **Gateway → Proxy network check**, choose **Show measured exits**.
   Select a current measurement you are authorized to manage. Review the
   proxy type, BOTNET label and age. Browsing alone never changes a route.
2. **Pause offline for 1 hour** appears only for an unpaused IPv4 exit with
   RES, PUB, WEB or TOR and BOTNET in the same row, plus a Last Seen value
   of 1–255 days. This is a manual precaution. The two labels come from one
   source and cannot establish a current threat. The action sends no address
   outside Desktop and uses no online lookup allowance.
3. Confirm within 60 seconds of loading the list. Desktop rechecks the
   file, pin, selected measurement and pause state before saving. If the
   file changed, the publication was replaced or another process already
   paused the exit, reload the list. Cancelling leaves the gateway unchanged.
4. Choose **Show measured exits** again to check the reason. All published
   entries with the same measured exit share the pause, including IPv4
   addresses written in IPv6 mapped form. A proxy measured with a different
   exit is evaluated against that new address on refresh. Removing the
   PX10 file or restarting Desktop cannot cancel a saved pause. When the hour
   ends, a listener still needs a fresh, eligible measurement to use the exit.

#### Pause marked exits on one page

In **Show measured exits**, expand **Marked rows on this page** when two
or more rows qualify for the offline pause. Each page contains at most
32 entries. With a single qualifying row, use the individual action above.

1. Review the numbered list. Each group shows the published proxies sharing
   one measured exit, the PX10 labels and the age relative to the snapshot.
   The summary counts marked rows on this page, distinct exits and all
   current published proxies sharing those exits across pages. An IPv4
   address and its IPv6 mapped form count as one exit. The measured IPs
   stay in Desktop.
2. Choose **Pause marked exits offline for 1 hour** and confirm separately
   within 60 seconds of loading the page. Opening the preview or cancelling
   leaves routing unchanged. No external lookup runs. Only the listed
   exits are paused. All proxies sharing those exits are affected, including
   those on other pages. A previously paused exit keeps its own deadline.
3. Reload **Show measured exits** to check the manual pause. A new page,
   a changed publication, an expired measurement or a replaced PX10 file
   or pin invalidates the preview. If another process pauses a listed exit
   first or storage lacks space for the full set of fingerprints, the
   entire request is refused. Review the refreshed list before trying again.

Both snapshot files receive the whole group with one start time. If a
write fails between copies, the complete group can still be active.
Reload the list to check. The same [recovery and expiry
rules](#check-my-ip-or-a-measured-exit) apply after restart.

Run `PROXY_WORKBENCH_TEST_CHROME=1 python -m unittest -v tests.gateway.test_ippause174`
in a POSIX shell with Chrome and the test dependencies. The
[synthetic tests](../../tests/gateway/test_ippause174.py) cover cancellation, duplicate
exits across pages, a competing writer, both listeners in another process
and restart around the one-hour deadline. They use local fixtures only.

#### Reproduce the offline comparison

To reproduce the offline comparison, download the original
[IPv4 range and CIDR samples](https://github.com/ip2location/sample-databases/tree/9359d9eb0009cc76b26361ebef7516166ae42bb8/IP2Proxy/PX10)
as `ip2proxy-px10-sample.ipv4.csv` and `ip2proxy-px10-sample.ipv4.cidr.csv`
in one directory. Set `PWB_TEST_IP2PROXY` to that directory and run
`python -m unittest -v tests.gateway.test_ipproof216 tests.gateway.test_ip154`. Set
`PROXY_WORKBENCH_TEST_CHROME=1` to include the Desktop selector in Chrome.
The [test](../../tests/gateway/test_ipproof216.py) pins both SHA-256 digests and checks
the shared single-address entries through Desktop. The two samples agree
on 12 RES and one PUB entry in that comparison. They cover different
subsets from the same vendor. Agreement cannot establish current accuracy.

The [manual pause test](../../tests/gateway/test_ip154.py) reads all 19,538 range rows.
Of 42 rows carrying BOTNET, 14 PUB, one RES and one TOR row qualify.
The 23 DCH and three VPN rows do not. Local loopback tests exercise consent
in Chrome, a simulated conflicting report, automatic listener refresh in
another process, changed measurements and restart just before and at the
simulated one-hour deadline. These counts describe the sample only. No
live reputation service or personal address is used in the tests.

### What the offline check covers

Run `python -m unittest -v tests.gateway.test_ipcheck321` to exercise the Desktop
handler and gateway selection with simulated replies and no network traffic.
This covers changes in row order during a check, expired selections,
conflicting reports and the exact deadline after a repeat check.

Run `python -m unittest -v tests.gateway.test_ipresults215 tests.gateway.test_exitscreen208 tests.gateway.test_exitscreen220 tests.gateway.test_exitscreen223`
with the project test dependencies. Set `PROXY_WORKBENCH_TEST_CHROME=1`
to include the Chrome controls. [The replay test](../../tests/gateway/test_ipresults215.py)
uses fields from all nine single public IP examples in the
[v3 test console](https://proxycheck.io/api/#test_console_v3) (24 June 2026
version, selections 3–11) and its near-quota warning. It sends them over
loopback HTTPS with certificate verification, using fresh local publications
and a fixed clock for the historical detection window. The tests make no
external lookups.

The examples include a proxy without an attack flag and a VPN with an
attack flag. None contains both required flags. The [provider's dashboard
example](https://proxycheck.io/blog/post/introducing-our-new-v3-api-and-enhanced-dashboard)
describes that combination. A separate synthetic response exercises the
pause and recovery through a local gateway and a group port in a separate
process, including a restart. The [recovery test](../../tests/gateway/test_exitscreen223.py)
truncates the primary snapshot and starts a separate gateway process one
second before the simulated deadline. It checks the repaired bytes and
reopens both listeners at the original deadline. These checks verify how
Workbench interprets reports. The console uses dummy data, so current
coverage, false positive rates and missed detections remain unmeasured.

## Run one check

1. Enter the HTTPS URL of an echo server you operate and repeat the exact
   hostname without the scheme, path or port. Use a canonical ASCII URL with
   a DNS name, no credentials, query or fragment. Omit the default port.
2. Optionally select [live DNS or IPv6 measurements](#live-dns-and-ipv6)
   before confirming. They require the Workbench observer below and work
   without files. You can also supply [a separate file comparison](#separate-device-files).
3. Review the disclosure, check the consent box and choose **Run once**.
   Each new run needs fresh consent. Changing the inputs clears consent.

The port check makes one HTTPS GET via HTTP CONNECT through the selected
listener. Normal gateway policies, usage charges and limits apply. TLS
verification is required. There is no direct fallback, redirect, automatic
HTTP retry or third-party IP lookup. The server sees the exit address and
the proxy may see the hostname. The check relies on your declaration of
ownership and the accuracy of your echo service.

Use a dedicated TLS server that observes the actual peer IP. Avoid forwarding
headers, CDNs, response caches and intermediate proxies. Return HTTP 200
with a plain public IP literal or a JSON object with an `ip` string. Keep
the uncompressed response within 4096 bytes. No other echo fields are
treated as observations. A refusal, timeout or unusable response leaves
the exit unconfirmed.

## Read the results

- The counters include completed destinations observed by this listener
  since startup. They are sampled before this request. A literal IPv4 or
  IPv6 address may come from local resolution, a cache or an intentional
  numeric destination. Check the client’s DNS settings. For supported
  SOCKS5 clients, `socks5h` requests proxy-side name resolution.
- The exit family comes from the echo. Country uses the local DB-IP
  database and any configured second source. Missing or conflicting data
  leaves the country unknown. The comparison uses the country’s listed
  IANA zones, including aliases and the UTC offset at capture time. The
  primary language is compared with one reference language for that
  country. Multilingual users and regional preferences are common.
  [IP geolocation by DB-IP](https://db-ip.com), CC BY 4.0.
- The tab gathers local WebRTC host candidates for up to five seconds,
  with no STUN or TURN servers. It compares visible public literals against
  a fresh salted SHA-256 digest of the echo address. The digest is sensitive
  and should stay private. Candidates and the browser language stay in the
  tab. The local process receives the tab zone, offset and timestamp.
  An opaque mDNS name is never resolved. Missing candidates, collection
  failure or missing Web Crypto leave the comparison inconclusive.
  If a visible public address matches the exit but another candidate cannot
  be compared, the result stays inconclusive. The panel still reports any
  visible public address that differs from the exit. This comparison cannot
  establish what a remote WebRTC peer sees.

<a id="dns-and-ipv6"></a>

## Live DNS and IPv6

These are two independent, single-use permissions. Both start off. Opening
the panel, selecting a port and refreshing its counters stay local. Keep both
boxes clear for the ordinary port echo and local WebRTC comparison. Changing
the port, server or files clears both permissions. Running a check consumes
them, including on failure. The selected port does not reconfigure the tab.

Each run allows one GET through the port. DNS adds one GET from this tab.
IPv6 adds one GET from this tab and one direct GET from Desktop. With both
options selected, the observer can receive up to four GETs in total.

### Prepare your server

Use the [direct TLS observer](vpn-leaks.md#prepare-the-measurement-service)
on port 443. Enable its extra GET handlers explicitly. Use a dedicated test
zone on your own infrastructure and restrict access to your approved test.
The browser endpoints accept credential-free, opaque-origin requests. An
opaque origin does not authenticate a client.

```python
from proxy_workbench.vpn_observe import observer_handler

# origin is the exact HTTPS origin, without a path, trailing slash or port.
handler_class = observer_handler(
    origin, dns_sources=lookup_complete_query_sources, desktop_review=True
)
```

Attach that class to your existing HTTPS server. Point the base host at
the actual listener. Use a certificate covering that host and its wildcard
subdomains. Provide the following records for your chosen measurements.

* **DNS** needs a wildcard for fresh names of the form
  `pwb-<32 lowercase hexadecimal digits>.<host>`. Point them directly at
  this same server. Your log reader receives each absolute name with a final
  dot. Return the complete list of public query source addresses for that
  exact name from your authoritative log, or `None` if incomplete or delayed.
  Never perform a lookup there. Omit the callback for IPv6-only deployments.
* **IPv6** needs an AAAA record at the base host and an explicit AAAA-only
  `v6.<host>` on the same server. Keep that subdomain free of A records.
  The listener must see the actual IPv6 peer. Do not put an HTTP proxy,
  CDN, other forwarding service or response cache in front of it.

Enter the base HTTPS origin in **Check setup** and repeat just its lowercase
hostname. Each selected measurement discloses request source addresses to
your server. Browser requests also carry ordinary browser headers. The
observer can correlate all requests for this run. The browser uses its own
network settings, which may include a configured proxy, resolver or tunnel.
Normal gateway traffic accounting applies to the port request.

### Interpret the measurements

* **DNS** uses a fresh name for the port echo and a different fresh name
  for one HTTPS GET by this tab. The latter runs in a short-lived isolated
  local frame. Both requests go to the observer's fixed review endpoint.
  The frame permits only the assigned HTTPS URLs, omits credentials and
  referrers, refuses redirects and does not execute remote code. Workbench
  compares distinct sources from the two authoritative log entries using
  per-run salted digests. It also compares the HTTPS peer for this tab
  with the port exit. Keep digests private. No authoritative records,
  missing TLS responses or blocked browser requests leave the affected
  comparison unknown. Echo addresses, DNS answers and gateway counters
  never fill in for log entries. Differences can reflect browser secure DNS,
  upstream proxy resolution or resolver rotation. Review the browser's
  proxy and DNS settings and your own resolver log.
* **IPv6** allows one GET from this tab to the IPv6-only name and one
  separate direct GET from Desktop to the base host without the application
  proxy. Desktop resolves the base host, rejects mixed public and private
  answers and pins one public IPv6 destination with TLS verification.
  It does not retry another address or fall back to IPv4. This intentional
  direct request can reveal the device's address even if the browser uses
  a proxy. The panel compares the tab's observed IPv6 source with the direct
  source and the selected port's exit. If the tab shares the direct source,
  check proxy exclusions and OS routes. System tunnels can carry both
  requests. A different family, address rotation or a shared exit can
  complicate interpretation. Missing AAAA records, TLS errors, timeouts
  and absent replies cannot establish blocking or rule out a leak.

Each comparison depends on its own evidence. For example, an unavailable
port echo leaves the exit unknown even when a direct IPv6 request arrived.
The extra requests are independent measurements and never replace a failed
port echo. A browser without the required sandbox, Fetch metadata or CORS
support may leave the tab measurement unavailable.

## Separate device files

For a separate device observation, provide the original `before.json`,
`after.json` and `policy.json` from your own authorized
[HTTPS observer](vpn-leaks.md#prepare-the-measurement-service).
Each UTF-8 file may contain up to 64 KiB. Only select files for this device
and route. They contain private data and go to the local desktop process
only after confirmation.

The panel validates the version 1 identity fields, public addresses and
time window with the existing paired comparison. It displays channel
counts and policy results only while the window is valid and the after
snapshot includes the current echo IP. If the policy expires while the
panel is open, it clears the file verdicts and counts. Results from the
live check remain visible. The panel cannot authenticate the files.
For a rotating port the current IP may differ from the snapshot.
A missing observed address set leaves that channel unknown. The files
describe the measured device. They cannot establish this tab’s DNS path.

Selecting files alone does not trigger live measurements.
An IPv6 destination in the counters, an IPv6 echo
response through the port and a WebRTC host address are distinct from a
direct IPv6 observation. There is no overall leak-free verdict.

Close the panel or change Workbench tabs to clear the view. A completed
check clears automatically after five minutes. Closing cannot recall an
already sent request. The review creates no report file or saved setting.
Ordinary gateway accounting and any server-side logging still apply.

## Reproduce the local check

With the project test dependencies, Chrome, Playwright and IPv6 loopback
available, run this from the source checkout in a POSIX shell.

```sh
PROXY_WORKBENCH_TEST_CHROME=1 python -m unittest -v tests.vpn.test_dualstack152
```

The test uses temporary certificates and real HTTPS requests to the
Workbench observer on `127.0.0.1` and `::1`. The group and browser use
separate local CONNECT proxies. Public peer addresses, DNS answers and
authoritative log records are synthetic. WebRTC collection is disabled.
This checks the request flow, consent and comparisons locally. It cannot
establish how a particular external network routes traffic.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
