# Check a personal or group port

Open **Gateway → Check setup** (**Шлюз → Проверить настройку**).
The panel lists running Workbench personal and group ports on 127.0.0.1.
Select one to read its destination counters. Opening or refreshing the list
makes no external request. The panel cannot start a listener, change proxy
settings or route the current browser tab. A stopped or replaced listener
requires a new selection, even if it uses the same port number.

## Run one check

1. Enter the HTTPS URL of an echo server you operate and repeat the exact
   hostname without the scheme, path or port. Use a canonical ASCII URL with
   a DNS name, no credentials, query or fragment. Omit the default port.
2. Optionally select your own three [observation files](#dns-and-ipv6).
3. Review the disclosure, check the consent box and choose **Run once**.
   Each new run needs fresh consent. Changing the inputs clears consent.

The desktop makes one HTTPS GET via HTTP CONNECT through the selected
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
  An extra address is a reason to investigate. This comparison cannot
  establish what a remote WebRTC peer sees.

## DNS and IPv6

For a separate device observation, provide the original `before.json`,
`after.json` and `policy.json` from your own authorized
[HTTPS observer](vpn-leaks.md#prepare-the-measurement-service).
Each UTF-8 file may contain up to 64 KiB. Only select files for this device
and route. They contain private data and go to the local desktop process
only after confirmation.

The panel validates the version 1 identity fields, public addresses and
time window with the existing paired comparison. It displays channel
counts and policy results only while the window is valid and the after
snapshot includes the current echo IP. The panel cannot authenticate the
files. For a rotating port the current IP may differ from the snapshot.
A missing observed address set leaves that channel unknown. The files
describe the measured device. They cannot establish this tab’s DNS path.

The panel never makes a direct IPv6 request or triggers an external
browser DNS test. An IPv6 destination in the counters, an IPv6 echo
response through the port and a WebRTC host address are distinct from a
direct IPv6 observation. There is no overall leak-free verdict.

Close the panel or change Workbench tabs to clear the view. A completed
check clears automatically after five minutes. Closing cannot recall an
already sent request. The review creates no report file or saved setting.
Ordinary gateway accounting and any server-side logging still apply.
