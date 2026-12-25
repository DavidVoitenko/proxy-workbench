# Record and compare private VPN observations

## Capture both phases in Desktop

By default, the tab receives only counts, channel states and verdicts after
the comparison. To see the addresses themselves, choose **Show the observed
addresses in this tab for 60 seconds after comparison** before reviewing the
policy. The choice applies to one run on the loopback Desktop. Its screen
view contains the observed IPv4, IPv6 and DNS addresses and any independently
supplied WebRTC evidence. Missing measurements stay unknown. The expected
address list never substitutes for an actual measurement.

Choose **Hide addresses now**, close the panel or hide the tab to clear the
address view. Hiding the tab also cancels a pending display request. Addresses
are separate from **Save report without addresses** and are never included in
that JSON. Anyone viewing your screen can see them while displayed.

Enable the optional VPN preview and open **Sources → VPN observations before
and after**. Set up [your own HTTPS observer](#prepare-the-measurement-service)
and prepare a short-lived version 1 policy with your actual allowed addresses.
The demonstration addresses in this guide are for offline examples only.

1. Enter your HTTPS origin and select the local policy JSON file. Choose
   **Review policy locally**. This sends the file to your local Workbench
   process. Review makes no external request. The desktop holds one run at
   a time for up to five minutes, within the policy validity window.
2. Before connecting, optionally select an independent WebRTC measurement
   for this phase as described below. Review the disclosure, select the
   consent box, choose **Capture before** and confirm the exact origin.
3. Keep this panel open in the same tab. Connect to your VPN yourself.
   Wait for the new route to settle and for the next whole second. Supply
   a fresh optional WebRTC measurement for this phase. Confirm again and
   choose **Capture after and compare**. The second capture uses the
   same origin, policy, device ID, run ID and revision as the first.
4. Review the overall result, the four channel verdicts and this tab’s WebRTC comparison.
   **Save report without addresses** exports JSON counts, fixed result codes
   and evidence availability. It omits addresses, hostnames, raw device and
   run IDs, policy contents and the temporary run ticket. The exported report
   is a summary and cannot replace original observations in an offline review.

In manual mode, each confirmation authorizes one local browser capture, an owner-zone DNS
lookup and at most one HTTPS measurement per available address family.
The desktop calls the same collector as the CLI. If neither HTTPS request
can establish an observation, Desktop retains unknown network channels so
independent evidence can still be considered. Failure to contact the
observer never counts as proof of blocking.

**Clear this run**, closing the panel or leaving the Sources tab discards
the current review. A new review replaces a previous pair. Resetting cannot
recall a request already sent. The local process automatically expires
unfinished runs. Completed reports stay in the tab until cleared or closed.

### Measure twice with one approval

On a loopback Desktop with both VPN preview and [system VPN controls](../gateway/host-vpn.md)
enabled, choose **Measure twice with one approval** before reviewing the
policy. Manual capture remains the default. The system VPN controls appear
inside the observation panel for this run.

1. Load your saved profiles and select one inactive VPN. Keep it disconnected.
   Enter your observer origin and select the policy file. If you have an
   [independently updated WebRTC file](#use-an-updating-webrtc-file), select
   it now. Choose **Review policy locally**.
2. Check the consent box and choose **Start both measurements**. Verify the
   origin, profile UUID and deadline in the confirmation. Approval covers
   one baseline now and one automatic measurement after connection, within
   two minutes of review or until the policy expires, whichever comes first.
   Each uses the same local browser, DNS and HTTPS limits as manual capture.
3. Wait for the baseline. Use the system VPN controls here to review and
   confirm the connection yourself. Keep this panel open and the tab visible.
   The observation panel never starts or stops a VPN. It waits for the
   successful connection action in this tab, then checks the saved profile
   revision and the single owned activation again before measuring.
4. Review this tab’s WebRTC comparison and save the address-free report.
   A phase without independent WebRTC evidence shows **No confirmed
   observation** for that channel. The other measurements keep their own
   results. Missing evidence cannot establish a clean result.

On Linux, use a saved NetworkManager profile. During a confirmed WireGuard
connection, NetworkManager 1.52.1 can advance the profile's `VersionId` once.
For this paired run, Workbench compares the non-secret settings in memory
using PyGObject and libnm. It accepts that single increment only if the
settings match apart from a last-used timestamp in the connection window.
The settings stay out of the browser and report. Without these optional
bindings the revision must stay unchanged. A later edit or a replacement
activation cancels the second measurement.

**Clear this run** cancels the pending measurement. Hiding or leaving the
tab, closing the panel, locking the vault, a reported network or sleep
transition, LAN exposure, an ambiguous or changed profile, a failed observer
or expiry can also stop the run. Even a VPN connection may trigger a network
change on some systems. Use manual capture if that happens. There is no
background polling, retry or automatic reconnection. Cancelling leaves any
VPN connection you made in place. It cannot recall traffic already sent.

### Use an updating WebRTC file

In **Measure twice with one approval**, browsers with a local file picker
(`showOpenFilePicker`) offer **Select an updating WebRTC file** before
policy review. Select one dedicated JSON file written by your own independent
browser connectivity test. Choose **Use no WebRTC file** to deselect it
before review. To change it later, clear the run and review again. If this
option is unavailable, you can still select separate files in manual mode.

- Prepare a [WebRTC-only snapshot](#browser-evidence) for `before` in the
  selected file. Verify the extra file permission in the confirmation.
  The tab reads the file once after each local ICE check and sends the
  snapshot to the local Workbench process. The HTTPS observer receives
  neither the file nor its name.
- After connecting, your independent test must update that same file with
  the `after` snapshot. Its capture time must follow the baseline and be
  at least the next whole Unix second after Workbench verifies the new
  activation. Workbench waits 1.5 seconds after verification before
  starting the second local ICE check. It reads the file once when that
  check finishes. Use manual mode if your test needs more time.
- A missing, unreadable, stale, malformed or unrelated snapshot leaves
  that phase's external WebRTC state `unknown`. There is no polling or
  retry. The saved report records which phases had usable files under
  `external_webrtc`. The app drops its file handle on reset or completion.
  It cannot verify the writer's identity or collect external WebRTC
  addresses for you. Never point it at a file containing secrets.

### Browser evidence

Both Desktop modes include a local WebRTC check in the measurement consent.
Each phase uses the same [local ICE routine](#compare-webrtc-host-candidates-in-one-tab)
with no STUN or TURN servers. The visible address sets stay in this tab.
Only counts, capture time, visibility state and comparison codes go to the
local Workbench process. Even **Show the observed addresses** keeps these
local candidates hidden.

The result shows how many distinct public host addresses remained visible
in both phases for each family. For example, if one of two IPv4 addresses
changes, the set changed but one address remains. In the saved report,
`tab_webrtc.after.baseline_matches` records each count. A missing family,
an opaque mDNS name, a timeout or failed collection can leave a count
unknown (`null`). Zero means both readings were usable and shared no address.

The Desktop summary and `tab_webrtc.status` distinguish three outcomes.

- `retained` means at least one address remained visible.
- `inconclusive` means no match was established and at least one family
  could not be compared.
- `disjoint` means both families were comparable with no matches.

The first two outcomes limit an otherwise clear Desktop result to
`incomplete`. An external `leak_signal` always takes priority. A local
comparison alone cannot establish a leak, confirm an exit or clear an
incomplete channel. The four external channel verdicts stay unchanged.

For a complete four-channel comparison, optionally provide the results
of your own independent external WebRTC observations. Each file must be a
version 1 snapshot with the policy's exact `device_id`, `run_id` and
`revision`, the respective `phase` and an integer `captured_at` timestamp.
Use **only** the `webrtc` key under `channels`, with a nonempty array of
observed public IP literals. Capture the evidence within the last minute
and the approved policy window. The second observation must follow the
first desktop capture. Do not copy addresses from the expected list.

The desktop checks the format, identity fields and time bounds. It cannot
authenticate an independently supplied file. Without these observations
the external WebRTC channel remains incomplete even if local candidates
changed. An observed address outside the policy still takes priority.

## Capture before and after with your own HTTPS observer

`vpn-observe` is an optional live collector. It requires your own HTTPS
origin, control of the DNS zone below that hostname, and explicit consent
for each phase. It does not configure or start a VPN. The existing
`vpn-leaks` comparison stays offline.

### Prepare the measurement service

On a server you control, use a dedicated HTTPS origin with a valid certificate.
Make its A and AAAA records point directly at your own IPv4 and IPv6 listeners.
Both listeners must receive the actual client connection. A CDN, forwarding
proxy or intermediate TLS terminator would measure its own path instead.

Use the same lowercase HTTPS origin on the server and measuring device,
including the port if specified. Set `SERVER_IPV4` and `SERVER_IPV6` to
the server's local interface addresses. Supply one literal per available
family. Omit the unavailable address. Wildcard binds and hostnames are
refused. Protect access to the port for the duration of your test.
The observer has no client authentication. Anyone who can reach it and
knows a challenge can request that challenge's resolver list.

Use a PEM certificate chain valid for the hostname and an unencrypted PEM
key. Keep them in trusted local storage. Use regular files up to 64 KiB each
without links. On POSIX, the server account must own the key and DNS files
(mode `0600`) and DNS directory (mode `0700`). On Windows, restrict access
to that account using file permissions.

```sh
proxy-workbench vpn-observe serve --origin "$OWN_ORIGIN" --confirm-owned \
  --bind "$SERVER_IPV4" "$SERVER_IPV6" --cert chain.pem --key key.pem \
  --dns-directory ./dns --seconds 900
```

Wait for `listening`, then [record the pair](#record-an-authorized-pair)
or use the Desktop VPN panel. For IP only, omit `--dns-directory`. The client
still performs the DNS lookup. The server reads the peer IP directly from
the TLS connection, ignores forwarding headers, makes no outbound requests
and writes no access log. Loopback and private peers cannot supply a public
measurement. Only the VPN observation POST is available. The separate
**Check setup** GET routes are disabled.

Use Ctrl+C to stop. The server handles one connection at a time for up to
eight seconds each and stops after 64 accepts or the selected time limit
(1–900 seconds, default 900), whichever comes first. `stopped` reports that
the listeners closed. It says nothing about successful measurements. For
`observer_unavailable` (exit 3), check the certificate and matching key,
file permissions, local addresses and port availability.

#### Supply authoritative DNS records

Your own DNS service must handle unique names under the observer hostname.
The client asks the system resolver for A records once per phase and never
connects to the addresses in that answer. Configure your authority's export
to publish one UTF-8 JSON file in the existing private directory for each
exact query name, before the HTTPS request arrives. The observer does not
operate a DNS server or infer completeness from ordinary query logs.

For example, the file `0123456789abcdef0123456789abcdef.json` for a synthetic
challenge might contain the following fields. Replace all example values
with actual measurements. Documentation addresses are refused.

```json
{
  "name": "pwb-0123456789abcdef0123456789abcdef.observer.example.org.",
  "observed_at": 1800000000,
  "complete": true,
  "sources": ["203.0.113.8"]
}
```

- Name the file with the 32 lowercase hexadecimal challenge digits and
  `.json`. Include the exact absolute name with its trailing dot and no port.
- Use integer Unix seconds when the query was observed. The record must be
  from this server run, at most 60 seconds old and never in the future.
- Set `complete` to true only after collecting **all** external source IPs
  for that name across your authoritative servers. Include 1–64 public
  IP literals. Never substitute DNS answers, expected addresses or HTTP data.
  Publish the finished file atomically and leave it unchanged for both families.
- Missing, late, malformed, oversized (over 64 KiB) or incomplete records
  yield `dns: null` for that request. A valid peer measurement remains usable.
  The observer cannot authenticate your exporter's claim of completeness.
  Protect these logs and manage their retention yourself.

#### Integrate with an existing HTTPS service

If you already operate a Python TLS server, the original handler remains
available. Supply a function that receives the absolute name and returns the
complete source list or `None` if unavailable. Never initiate a DNS query
in this callback.

```python
from proxy_workbench.vpn_observe import observer_handler

handler_class = observer_handler(origin, dns_sources=lookup_complete_query_sources)
```

An equivalent owner-operated service can accept a single JSON POST per
available address family at `/.well-known/proxy-workbench/observation-v1`.
The request has exactly `family` (`ipv4` or `ipv6`) and `challenge` (the
32 hex digits). Respond with HTTP 200, `application/json`, no compression,
and those same two fields plus `address` (the peer literal) and `dns`
(the complete source list or JSON null). The client limits a response to
8192 bytes and follows no redirects. Both requests share the phase's
challenge. No device ID, run ID, expected addresses or configuration
revision are sent.

### Record an authorized pair

1. Prepare the version 1 `policy.json` described below in a private local
   directory. Use a fresh run ID, the actual revision, current Unix times
   and your independently approved public addresses. The collector refuses
   documentation addresses. Use mode `0600` on POSIX. Choose a new run
   directory under a parent you own. Windows requires Python 3.13 or newer.
2. Set `OWN_ORIGIN` to the exact HTTPS origin you control. Use a lowercase
   DNS hostname and optionally a port. Omit the trailing slash. Paths,
   credentials, query strings, IP literals and private destinations are
   refused. Keep this value the same for both phases.
3. Before connecting, run the first command. Confirm it recorded a baseline.
   Connect using your existing VPN controls. Wait for the connection to
   settle and for the next whole second, then run the second command
   within the same policy window.

```sh
proxy-workbench vpn-observe before --origin "$OWN_ORIGIN" --confirm-owned --policy policy.json --directory ./trial
proxy-workbench vpn-observe after --origin "$OWN_ORIGIN" --confirm-owned --directory ./trial
```

Each phase resolves the approved hostname once and selects at most one
validated public destination per family. Connections use the numeric address
with the original TLS name and normal certificate verification. The collector
does not use HTTP proxy environment variables, scan additional addresses,
send cookies, or contact a fallback service. A proxy-only application setup
may therefore produce different results from a system tunnel.

The first command saves the original policy, `before.json` and a private
`observer.json` receipt binding their bytes to the origin. Exit 0 means the
baseline was saved. The second command refuses a changed origin, policy or
baseline, writes `after.json` without overwriting existing evidence and
returns the standard comparison report. Keep these files private. They
contain addresses. A receipt detects accidental changes but cannot prove
authenticity against a person able to replace the entire directory.

An absent address family, timeout or failed request leaves that channel
`unknown`. A missing AAAA record does not establish that IPv6 was blocked.
`vpn-observe` has no independent WebRTC measurement. It always leaves that channel
unknown. Expect `incomplete` (exit 2) unless an observed leak signal takes
precedence (exit 1). If neither family returned a valid observation, the
command returns `not_recorded` and saves no snapshot. For a fresh measurement,
choose another directory and run ID. To review an existing pair offline, use

```sh
proxy-workbench vpn-leaks --before ./trial/before.json --after ./trial/after.json --policy ./trial/policy.json
```

### What was measured with WireGuard

In an isolated Linux guest the CLI compared two observations across a
kernel WireGuard connection. The independent receiver saw changed IPv4,
IPv6 and DNS origins. An [aiortc ICE client](https://aiortc.readthedocs.io/en/latest/api.html)
gathered a server-reflexive candidate for each phase from a separate
[STUN receiver](https://www.rfc-editor.org/rfc/rfc8489.html). Without
the two WebRTC files the comparison returned incomplete (exit 2).
With them all four channels passed (exit 0). The addresses and DNS zones
belonged to the virtual lab. This result applies only to that link and
client. [Desktop tests](../../tests/vpn/test_leaks198.py) exercised the file
picker and pairing separately with a simulated profile switch.

### Combine observer and WebRTC files offline

In Desktop, open **Sources → VPN setup → Compare two separate snapshots**.
Select the two observer files and the policy first. If you have separate
WebRTC observations, add them to the optional **Before connection** or
**After connection** fields below the policy. Choose **Analyze selected
files**. The report shows the before and after state of each channel
without exposing addresses. The comparison makes no external request.
To correct a mix-up, replace the file and run the comparison again.
Changing any input clears the previous report and download.

You can also compare the files in the terminal.

If you have separate external WebRTC measurements from the same authorized
test, keep the original `vpn-observe` files intact. Supply the browser
snapshots alongside them. The comparison reads local files only, merges
the channels in memory and prints one report without addresses.

```sh
proxy-workbench vpn-leaks --before ./trial/before.json --after ./trial/after.json \
  --policy ./trial/policy.json --webrtc-before ./rtc-before.json --webrtc-after ./rtc-after.json
```

Each optional file follows the [version 1 snapshot format](#separate-snapshots-and-policy)
with just `webrtc` under `channels`. This synthetic `rtc-before.json`
uses the policy below.

```json
{
  "version": 1, "device_id": "lab-1", "run_id": "trial-7", "revision": 3,
  "phase": "before", "captured_at": 1799999937,
  "channels": {"webrtc": ["192.0.2.1"]}
}
```

Use the external source addresses from the respective phase. A local
candidate list or the Desktop summary cannot substitute for these files.
For an offline exercise with the [synthetic example below](#separate-snapshots-and-policy),
set `webrtc` to `"unknown"` in both synthetic observer files. Use the
browser snapshot above and a second one with `phase` set to `"after"`,
`captured_at` set to `1799999987` and `webrtc` set to `["198.51.100.2"]`.

- All snapshots must match the policy's device, run and revision. Every
  `before` timestamp must precede every `after` timestamp, even across
  sources. Both sources must stay inside the policy window.
- Each option fills only an unknown or missing WebRTC value for that phase.
  A second source for an existing measurement yields
  `conflicting_webrtc_evidence`. Other channels in the WebRTC file yield
  `invalid_webrtc_snapshot`.
- You can supply either optional file alone. A missing measurement stays
  `unknown`. An unexpected address after connecting still yields
  `leak_signal` even if the baseline is missing. IPv4, IPv6 and DNS keep
  their own results.

In Python, pass the optional files as original bytes using the keyword
arguments `webrtc_before` and `webrtc_after` of `evaluate_pair`.

## Compare this browser tab with an expected time zone

In the optional desktop VPN panel open **VPN setup**, enter an IANA name
such as `Europe/Berlin` in **Expected time zone**, then choose **Check this
tab**. Confirmation reads this tab’s zone name and current UTC offset and
sends them to the local desktop process with the capture time. The comparison
uses bundled time zone data for that instant, including daylight saving
transitions. The response contains only the verdict and two comparison flags.
Changing the expected zone clears the result.

The comparison makes no external request. The expected zone is supplied by
the operator. A country can have multiple zones and a mismatch alone cannot
establish an IP, DNS, IPv6 or WebRTC leak. Cancelling leaves the reading
unsent. This check does not change the computer’s clock or network.


Use this tool with two measurements from one authorized test of your own configuration. Prepare the expected address lists independently, before the test. Keep all input files private. The comparison makes no connections and changes no settings.

## Separate snapshots and policy

Supply the three required local regular files, each exactly once. You can also [add separate WebRTC files](#combine-observer-and-webrtc-files-offline). The CLI ignores standard input.

```sh
proxy-workbench vpn-leaks --before before.json --after after.json --policy policy.json
```

In Python, call `proxy_workbench.vpn.leaks.evaluate_pair(before_bytes, after_bytes, policy_bytes, *, webrtc_before=None, webrtc_after=None, now=None)`. The first three arguments are the original UTF-8 bytes. The default clock is system time. For a reproducible test, supply `now` as Unix seconds.

For example, the following three files describe a synthetic test. With `now=1800000000`, this pair returns `no_leak_observed` and `documentation_only`. The CLI uses the system clock. It returns `invalid_input` while a capture time is in the future and `incomplete` after this policy expires.

**policy.json**

```json
{
  "version": 1, "device_id": "lab-1", "run_id": "trial-7", "revision": 3,
  "valid_from": 1799999880, "valid_until": 1800000600,
  "expected": {
    "ipv4": ["198.51.100.2"], "ipv6": "blocked",
    "dns": ["203.0.113.8"], "webrtc": ["198.51.100.2"]
  }
}
```

**before.json**

```json
{
  "version": 1, "device_id": "lab-1", "run_id": "trial-7", "revision": 3,
  "phase": "before", "captured_at": 1799999940,
  "channels": {
    "ipv4": ["192.0.2.1"], "ipv6": ["2001:db8::1"],
    "dns": ["192.0.2.53"], "webrtc": ["192.0.2.1"]
  }
}
```

**after.json**

```json
{
  "version": 1, "device_id": "lab-1", "run_id": "trial-7", "revision": 3,
  "phase": "after", "captured_at": 1799999990,
  "channels": {
    "ipv4": ["198.51.100.2"], "ipv6": "blocked",
    "dns": ["203.0.113.8"], "webrtc": ["::ffff:198.51.100.2"]
  }
}
```

- Match the same `device_id`, unique `run_id` and positive integer configuration `revision` across all three files. IDs are case sensitive, start with an ASCII letter or digit and contain up to 64 ASCII letters, digits, underscores or hyphens. Use opaque IDs without personal data.
- All timestamps in the files are positive integer Unix seconds. The policy window lasts at most 900 seconds. The comparison requires `valid_from <= before.captured_at < after.captured_at < valid_until`. Neither observation may be in the future.
- Missing or extra top-level fields, misplaced phases, mismatched identities and invalid time bounds yield `invalid_input`. Only the policy can supply `expected`. A missing channel leaves the corresponding check incomplete under the rules below.
- At or after `valid_until`, otherwise successful checks become `incomplete` with reason `stale_pair`. A leak observed during the window still yields `leak_signal` even if the policy has since expired or another measurement is missing.

## Single document via standard input

The original format below has no identity or time checks.

```sh
python -m proxy_workbench.vpn_leaks < observations.json
```

The single-document Python entry points are `proxy_workbench.vpn.leaks.evaluate(document)` for a decoded dictionary and `evaluate_json(raw)` for UTF-8 bytes. Both return the same report as the CLI. Use the bytes entry point to enforce the input size limit and detect duplicate JSON keys.

These documentation addresses describe a synthetic test with IPv6 blocking and one approved DNS source.

```json
{
  "version": 1,
  "expected": {
    "ipv4": ["198.51.100.2"],
    "ipv6": "blocked",
    "dns": ["203.0.113.8"],
    "webrtc": ["198.51.100.2"]
  },
  "before": {
    "ipv4": ["192.0.2.1"],
    "ipv6": ["2001:db8::1"],
    "dns": ["192.0.2.53"],
    "webrtc": ["192.0.2.1"]
  },
  "after": {
    "ipv4": ["198.51.100.2"],
    "ipv6": "blocked",
    "dns": ["203.0.113.8"],
    "webrtc": ["::ffff:198.51.100.2"]
  }
}
```

The example returns `no_leak_observed` with `address_kind` set to `documentation_only`. This checks the example data and says nothing about a real device. Adding `"192.0.2.53"` to `after.dns` yields `leak_signal` with `outside_count: 1` for DNS. Removing `after.webrtc` from the original example yields `incomplete`.

## Compare WebRTC host candidates in one tab

Open **WebRTC in this tab** in VPN setup. Check the consent box, then
choose **Capture before**. Once the first snapshot finishes, connect
using the configuration you want to test. Return to the same tab and
choose **Capture after** within five minutes. Each capture has a five-second
deadline. To start over, choose **Clear snapshots**.

This local check uses an empty ICE server list and a local offer only.
It never requests camera or microphone access, sends the offer to a peer,
or contacts STUN or TURN servers. The browser may use multicast DNS on
the local network to mask host addresses. The panel never looks up those
names. Use the offline file comparison above if local discovery is unwanted.

The panel compares sets of distinct, visible public host candidates for
IPv4 and IPv6 separately. Private, shared, documentation and reserved
addresses do not count. IPv4-mapped IPv6 addresses count as IPv4. A
change in candidate order or repeated entries makes no difference.
An empty set in either phase leaves that family inconclusive. An opaque
mDNS name or an unreadable host candidate prevents a reliable comparison
for both families. The panel discards partial results on error or timeout.

Only counts and comparison results are displayed. The first set stays
in tab memory until comparison, reset, consent withdrawal, panel closure,
navigation or expiry. No candidate addresses, names, session descriptions
or identifiers are sent to Workbench, stored on disk or included in a
report by this panel. Every new pair requires fresh consent.

A visible host address identifies a potential interface, not the source
observed by a remote service. Neither an unchanged set nor a changed set
proves a leak or confirms the VPN exit. This local review leaves the four
network evidence channels and their verdict unchanged.

## Optional tab time zone check

After the user explicitly requests this check and consents, compare the
current tab's reading with an independently chosen IANA time zone.
Multiple zones can be valid in one country. Choose the expected zone for
the test location. This comparison does not locate the user or query a
service. It changes no browser or operating system settings.

The standalone command reads one UTF-8 JSON object from standard input.

```sh
python -m proxy_workbench vpn-leaks --timezone < tab.json
```

For example, this synthetic reading represents July 1, 2025 at 00:00 UTC.

```json
{
  "consent": true,
  "expected": "Europe/Berlin",
  "observed": "Europe/Berlin",
  "captured_at": 1751328000,
  "offset_minutes": 120
}
```

Use the time zone reported by `Intl.DateTimeFormat().resolvedOptions().timeZone`.
For a single `Date` instance, supply its time in whole Unix seconds and
the **negative** of `getTimezoneOffset()`, meaning minutes east of UTC.
The CLI only compares supplied evidence. It does not read a tab itself.

The Python function `vpn_leaks.evaluate_timezone(payload)` accepts the
decoded object. Only literal `true` grants consent. The two comparisons are
`zone_matches` (IANA aliases are accepted) and `offset_matches` (the
expected zone's offset at the captured instant, including daylight saving
time). Different zones can share the same offset. A discrepancy alone
cannot establish a VPN leak. The output contains no names, timestamps or
offset values.

| Exit | Standalone verdict | Meaning |
| --- | --- | --- |
| 0 | `match` | Both checks passed. |
| 1 | `mismatch` | The zone, offset or both differed. |
| 2 | `incomplete` | Consent, evidence or bundled time zone data was missing. |
| 3 | `invalid_input` | The input was malformed or a zone was unknown. |

In the single version 1 document, the same object is optional under
`timezone`. The report returns its result separately under `timezone`.
The four network checks still determine the overall verdict and exit
code. The three-file mode remains unchanged.

## Version 1 contract

`before` is the direct baseline. `after` records the same tests with the configuration active. Each channel contains an array of all distinct external source addresses seen during that phase. In `expected`, an array lists the acceptable addresses for that channel. Every observed address must be allowed. The test can exercise a subset of the list.

| Channel | Evidence |
| --- | --- |
| `ipv4`, `ipv6` | Client addresses seen by your own external observer for each address family. |
| `dns` | Source IPs of queries seen by your authoritative DNS service for unique test names in each phase. Allow only the specific trusted resolver or exit sources expected there. A local resolver setting or the records returned by a DNS lookup cannot establish these sources. |
| `webrtc` | External source IPs observed in the authorized browser connectivity test. Exclude local interface candidates, hostnames and relay metadata. |

- For `ipv6` and `webrtc`, `expected` may specify `"blocked"`. Use `"blocked"` in `after` only with independent evidence that the tested path was blocked. A timeout alone is insufficient. A blocked IPv6 policy also covers IPv6 browser egress. It permits an independently operated upstream resolver to use IPv6.
- Use `"unavailable"` for confirmed lack of IPv6 in either observation. This leaves IPv6 unverified. A blocked-path test needs a working baseline.
- Mark missing, partial or failed measurements as `"unknown"`. Omitted fields, `null` channel values and empty lists also leave the result incomplete. A shared source before and after can make the paths indistinguishable, even when the address is approved.
- Supply bare external unicast IP literals. The parser compares exact addresses, normalizes IPv4-mapped IPv6 to IPv4 and counts duplicates once. It rejects family mismatches, ports, brackets, scope IDs, CIDRs, hostnames, local addresses and the special-purpose ranges excluded by VPN admission.
- For a synthetic fixture use only addresses from `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24` and `2001:db8::/32`. Mixing these examples with public addresses in any section, including an unused allowlist entry, prevents a successful verdict.
- Each input must be a UTF-8 JSON object up to 64 KiB with at most 64 items per list. Duplicate keys, extra fields, invalid addresses and contradictory policies invalidate the input.

## Report

| Exit | `verdict` | Interpretation |
| --- | --- | --- |
| 0 | `no_leak_observed` | All four channels had distinct, matching evidence or an explicitly verified block in this test. |
| 1 | `leak_signal` | An unexpected address or blocked path was observed. This takes precedence over missing evidence. Check for outdated expectations as well as a possible leak. |
| 2 | `incomplete` | Evidence is insufficient or the policy window has expired. |
| 3 | `invalid_input` | Correct the input using the fixed `reason` code. |

Each valid report includes `checks` keyed by channel. Each check has a verdict, a reason and unique address counts before and after. The `before_state` and `after_state` fields distinguish `addresses`, `unknown`, `unavailable` and `blocked` even when the count is zero or a leak signal takes precedence. `baseline_matches` counts post-connection addresses also seen on a direct path or in the same baseline channel. `outside_count` counts addresses outside that channel's allowlist and is `null` when its policy is unknown. The report and errors contain no input addresses, paths, hostnames or raw parser messages.

The analyzer derives `address_kind` from all normalized input addresses. The possible values are `documentation_only`, `public_only`, `mixed` and `no_addresses`. A mixed document changes otherwise successful checks to `incomplete` with reason `mixed_address_evidence`. Known leak signals retain priority. A `public_only` classification describes the address ranges and cannot authenticate the observations.

## Keep the observations together

Keep the independently approved expectations and the two phases together for one test of a specific configuration revision. If the device, configuration or test setup changed, collect a new pair. Use the original evidence from a trusted source. A run name, version string or claimed verdict in an untrusted file cannot establish that the phases belong together. The required integer `version` identifies only the document format.

The [platform review](../development/vpn-platform-evidence.md) compares the normalized `before` and `after` observations across all runs in the file, including expired and replaced records. Changing an allowlist, timestamp, address spelling, list order or duplicate count cannot turn the same pair into independent evidence. Identical pairs yield `reused_evidence` even if separate tests happened to see exactly the same addresses.

Use `supersedes` for a later, complete independent measurement of the same scenario and OS release. A synthetic, skipped, failed-to-run, incomplete or reused retry cannot clear a previous failure. The replacement must match the reviewed application revision and core version.

Matching fields cannot authenticate the source or detect rewritten timestamps, fabricated observations or a policy copied from the results. Even the [readiness report](../development/vpn-readiness.md) can mark a synthetic comparison complete. This grants no permission to enable a tunnel and establishes no protection on the current system.

The tool cannot certify anonymity, identify DNS transport, test answer integrity or prove how a resolver was reached. It does not assess other UDP, QUIC, firewall or shutdown behavior. See the [VPN foundation](../development/vpn-foundation.md) for the separate core preflight.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
