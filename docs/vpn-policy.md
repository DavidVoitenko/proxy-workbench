# Offline destination policy for a personal exit

Use `proxy_workbench.vpn_policy` to validate a policy or review a destination before a request. It opens no sockets, performs no DNS lookup, and makes no system or application changes. It does not activate a gateway, a tunnel, or a firewall. A program must explicitly enforce the decision at its connection boundary.

## Review a policy

Save this example as `ci.json`. The ID is a placeholder for one reviewed personal access. An ID in a file cannot prove ownership or a successful check.

```json
{
  "schema": 1,
  "app": "ci-build",
  "exit_ids": ["aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"],
  "rules": [
    {"match": "private.example.test", "action": "block"},
    {"match": "*.example.test", "action": "allow"},
    {"match": "example.test", "action": "allow"},
    {"match": "93.184.216.35", "action": "block"},
    {"match": "93.184.216.0/24", "action": "allow"}
  ]
}
```

```sh
python -m proxy_workbench.vpn_policy validate ci.json
python -m proxy_workbench.vpn_policy dry-run api.example.test --file ci.json --app ci-build --exit-id aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa --answer 93.184.216.34
```

Use `-` for standard input. Supply a host, IP or HTTP(S) URL without credentials, query or fragment. Keep secrets out of the command line. For a name, repeat `--answer` for every address in the synthetic DNS answer. Use no answers for a literal IP.

The example matches rule 2 and reports `destination: "allow"` with `action: "block"` and `reason: "verification_required"`. The CLI accepts no assertion of trust or health. It only simulates the destination check. Omitting the answer yields `resolution_required`. Adding a second answer of `127.0.0.1` yields `unsafe_address`. The explicit denial for `private.example.test` takes precedence even with a public answer.

Status 0 means the validation or simulation completed, including a refusal. Status 2 means invalid input, invalid policy or a file error. Treat neither status nor the preview's `destination` field as authorization. The JSON summary omits names, addresses, paths, credentials and policy contents.

## Rules and limits

- Each document names one application or CI identity. Use 1–63 lowercase ASCII letters, digits, underscores or hyphens, starting with a letter. Bind this ID to the authenticated caller outside this module. The identifier cannot authenticate a process or client.
- Use 1–1,000 distinct 64-digit lowercase hexadecimal [personal exit IDs](vpn-foundation.md). Choose one exit explicitly. No direct connection, group change, country routing, IP rotation or fallback is available. The ownership requirement applies to every destination, including sensitive sites.
- The [group-port parser](route-policy.md) supplies exact names, subdomain wildcards, IP literals and strict CIDR prefixes. Case and a final dot are insignificant in DNS names. A wildcard excludes its parent. Ports and paths do not change a rule. The first matching rule wins. An empty list or unmatched target blocks the request.
- Allow rules must name a qualified domain or public address. Limit an IPv4 permission to a /24 or narrower and IPv6 to a /64 or narrower. Use wildcards only for namespaces under your control. This component has no public suffix or domain ownership database.
- The only permitted overlap is a specific block before a broader allow. Duplicate or shadowed patterns, ambiguous order, extra fields and duplicate JSON keys invalidate the whole document. Limits are 256 rules and 128 KiB.
- Localhost, local networks, metadata addresses, multicast, scoped and mapped IPv6, transition ranges and nonpublic answers are refused. Every answer to an allowed name must pass this check and avoid any explicit IP denial. A name permission does not require an additional IP allow rule. An IP permission alone never grants access to a name.

## Application contract

Construct evidence only inside a trusted integration. Never deserialize it from a request, configuration, provider or CLI. Select a current, independently owner-approved `Exit` with a public IPv4 server literal. Check that the selected access is active, in budget, outside quarantine and still approved. Use the actual result and timestamps from a check for this exact access and policy.

```python
from proxy_workbench.vpn_policy import ExitCheck, Policy, Resolution

policy = Policy(reviewed_json)
# Capture the policy ID, access revision and exact Exit instance when checking.
check = ExitCheck(checked_exit, checked_revision, checked_policy_id,
                  check_status, checked_at, check_expires_at)
resolution = Resolution(canonical_name, tuple(all_answers), resolved_at, dns_expires_at)
decision = policy.decide(target, app=authenticated_application, exit=current_exit,
                         revision=current_revision, check=check, resolution=resolution)
```

Only `decision.action == "allow"` permits this TCP destination on the selected exit. For a literal IP, omit `resolution`. The policy ID hashes the normalized rules, application and sorted ID list. The check must have status `passed` and the same policy ID, positive revision and exact in-memory exit. A rotated password keeps the exit ID but invalidates the old check. Both evidence types use Unix seconds and expire at the earlier of the supplied expiry and 180 seconds after measurement. Future timestamps and a missing or incomplete resolution are refused. The trusted resolver must supply all answers, up to 32. IPv6 requires independent positive forwarding evidence on the exit. UDP is refused.

Pin the connection to one of the returned `decision.addresses`. Preserve the original HTTP authority and TLS verification name. Reject conflicting authorities, repeat admission for every new destination and redirect, and refuse a transport that would resolve the name again. A caller that cannot verify answer completeness, current ownership, caller identity or destination binding must stop. Use only `decision.public()` in events. The decision carries private addresses in memory.

## Offline mihomo fixture

`policy.mihomo_rules(app=app, exit=current_exit, revision=current_revision, check=check)` returns a tuple of rule lines for offline analysis only. It accepts exclusively IPv4 literal and CIDR policies. Each rule uses `no-resolve` and targets `REJECT` or the explicit `exit-<id>` name from the [core adapter](vpn-foundation.md). The first rule rejects UDP and the last rejects all unmatched traffic. Any unsupported rule, exit loop, stale check or missing approval raises `VpnError`. Discard the whole result on failure. Never fall back to the core's default group.

A rule fragment cannot enforce caller identity, expiration, DNS pinning or credential changes by itself. This module never installs it. Real-core compatibility, leakage, process identity, per-key authorization, connection monitoring and operating-system enforcement remain outside the offline tests.
