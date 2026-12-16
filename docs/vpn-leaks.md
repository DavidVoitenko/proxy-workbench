# Compare private VPN test results offline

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


Use this tool with two measurements from one authorized test of your own configuration. Prepare the expected address lists independently, before the test. Keep all three inputs private. The comparison makes no connections and changes no settings.

## Separate snapshots and policy

Supply three local regular files. Each option is required exactly once in this mode. The CLI ignores standard input.

```sh
proxy-workbench vpn-leaks --before before.json --after after.json --policy policy.json
```

In Python, call `proxy_workbench.vpn_leaks.evaluate_pair(before_bytes, after_bytes, policy_bytes, *, now=None)`. The first three arguments are the original UTF-8 bytes. The default clock is system time. For a reproducible test, supply `now` as Unix seconds.

For example, the following three files describe a synthetic test. With `now=1800000000`, this pair returns `no_leak_observed` and `documentation_only`. After the policy expires, the same pair returns `incomplete`.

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

The single-document Python entry points are `proxy_workbench.vpn_leaks.evaluate(document)` for a decoded dictionary and `evaluate_json(raw)` for UTF-8 bytes. Both return the same report as the CLI. Use the bytes entry point to enforce the input size limit and detect duplicate JSON keys.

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

Each valid report includes `checks` keyed by channel. Each check has a verdict, a reason and unique address counts before and after. `baseline_matches` counts post-connection addresses also seen on a direct path or in the same baseline channel. `outside_count` counts addresses outside that channel's allowlist and is `null` when its policy is unknown. The report and errors contain no input addresses, paths, hostnames or raw parser messages.

The analyzer derives `address_kind` from all normalized input addresses. The possible values are `documentation_only`, `public_only`, `mixed` and `no_addresses`. A mixed document changes otherwise successful checks to `incomplete` with reason `mixed_address_evidence`. Known leak signals retain priority. A `public_only` classification describes the address ranges and cannot authenticate the observations.

## Keep the observations together

Keep the independently approved expectations and the two phases together for one test of a specific configuration revision. If the device, configuration or test setup changed, collect a new pair. Use the original evidence from a trusted source. A run name, version string or claimed verdict in an untrusted file cannot establish that the phases belong together. The required integer `version` identifies only the document format.

The [platform review](vpn-platform-evidence.md) compares the normalized `before` and `after` observations across all runs in the file, including expired and replaced records. Changing an allowlist, timestamp, address spelling, list order or duplicate count cannot turn the same pair into independent evidence. Identical pairs yield `reused_evidence` even if separate tests happened to see exactly the same addresses.

Use `supersedes` for a later, complete independent measurement of the same scenario and OS release. A synthetic, skipped, failed-to-run, incomplete or reused retry cannot clear a previous failure. The replacement must match the reviewed application revision and core version.

Matching fields cannot authenticate the source or detect rewritten timestamps, fabricated observations or a policy copied from the results. Even the [readiness report](vpn-readiness.md) can mark a synthetic comparison complete. This grants no permission to enable a tunnel and establishes no protection on the current system.

The tool cannot certify anonymity, identify DNS transport, test answer integrity or prove how a resolver was reached. It does not assess other UDP, QUIC, firewall or shutdown behavior. See the [VPN foundation](vpn-foundation.md) for the separate core preflight.
