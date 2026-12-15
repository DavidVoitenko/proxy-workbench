# Compare private VPN test results offline

Use this tool with two measurements from one authorized test of your own configuration. Prepare the expected address lists independently of the observations. Keep the input private. The comparison reads standard input, makes no connections and changes no settings.

```sh
python -m proxy_workbench.vpn_leaks < observations.json
```

The Python entry points are `proxy_workbench.vpn_leaks.evaluate(document)` for a decoded dictionary and `evaluate_json(raw)` for UTF-8 bytes. Both return the same report as the CLI. Use the bytes entry point to enforce the input size limit and detect duplicate JSON keys.

## Example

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

The example returns `no_leak_observed`. Adding `"192.0.2.53"` to `after.dns` yields `leak_signal` with `outside_count: 1` for DNS. Removing `after.webrtc` from the original example yields `incomplete`.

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
- Supply bare external unicast IP literals. The parser compares exact addresses, normalizes IPv4-mapped IPv6 to IPv4 and counts duplicates once. It rejects family mismatches, ports, brackets, scope IDs, CIDRs, hostnames and local addresses. Documentation addresses are accepted for synthetic fixtures.
- The CLI accepts one UTF-8 JSON object up to 64 KiB with at most 64 items per list. Duplicate keys, extra fields, invalid addresses and contradictory policies invalidate the input.

## Report

| Exit | `verdict` | Interpretation |
| --- | --- | --- |
| 0 | `no_leak_observed` | All four channels had distinct, matching evidence or an explicitly verified block in this test. |
| 1 | `leak_signal` | An unexpected address or blocked path was observed. This takes precedence over missing evidence. Check for outdated expectations as well as a possible leak. |
| 2 | `incomplete` | At least one channel lacks enough evidence to distinguish the paths. |
| 3 | `invalid_input` | Correct the input using the fixed `reason` code. |

Each valid report includes `checks` keyed by channel. Each check has a verdict, a reason and unique address counts before and after. `baseline_matches` counts post-connection addresses also seen on a direct path or in the same baseline channel. `outside_count` counts addresses outside that channel's allowlist and is `null` when its policy is unknown. The report and errors contain no input addresses, paths, hostnames or raw parser messages.

The tool trusts the provenance, completeness and pairing of the measurements. It cannot certify anonymity, identify DNS transport, test answer integrity or prove how a resolver was reached. It does not assess other UDP, QUIC, firewall or shutdown behavior. See the [VPN foundation](vpn-foundation.md) for the separate core preflight.
