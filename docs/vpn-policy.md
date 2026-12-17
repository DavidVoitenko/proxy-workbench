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

## Check sensitive destinations

Every policy uses the [built-in domain list](../proxy_workbench/vpn_sensitive.py). It covers selected banks and payment services (`finance`), mail providers (`mail`), sign-in services (`accounts`), password managers (`passwords`), government services (`government`), healthcare (`health`), exchanges and wallets (`crypto`) and corporate sign-in (`organization`). The list ships with the application and needs no download.

Inspect an address against the example policy, even before selecting an exit.

```sh
python -m proxy_workbench vpn-policy explain accounts.google.com --file ci.json
python -m proxy_workbench vpn-policy explain api.example.test --file ci.json
```

The first address matches the built-in `accounts` category. The example policy has no permission for it, so `reason` is `default_block`. The second address matches rule 2 and needs a DNS answer. Use `--blocklist` to include the same filter as in a dry run. The explanation always reports `action: "block"` and `simulation: true`. It evaluates the destination without application, exit or DNS evidence.

- `required_exit: "owner_approved"` applies to every destination. Both verified third-party nodes and untrusted exits are ineligible. There is no direct fallback.
- `builtin_categories` and `local_categories` give all matching categories. Only this explicit local explanation displays them. Keep it out of shared logs.
- `sensitive: true` means the name requires a matching profile and bound DNS evidence if permitted by the rules. A base denial or blocklist denial still takes priority. A blocklist exception cannot remove the profile requirement.
- `sensitive: false` means no suffix matched. The list is incomplete. It cannot recognize every alias or establish ownership. A literal IP or invalid target has `sensitive: null`.

The [public gateway and group ports](route-policy.md#sensitive-sites-on-shared-pools)
also apply the built-in name restrictions before opening an upstream connection.
Group rules cannot override these restrictions.
A visible HTTP or CONNECT `Host` can identify a protected name even when
the target is numeric. If a client supplies only an IP, the public gateway
can check only the address. It cannot infer a service from a shared IP.
A personal gateway remains subject to its own destination and device restrictions.
Local extensions of a VPN policy apply to that policy only.

### Compare the three trust classes

Use the same policy with a URL or an explicit port. The optional `--transport` accepts `tcp` (default), `udp` or `quic`.

```sh
python -m proxy_workbench vpn-policy explain https://api.example.test --file ci.json
python -m proxy_workbench vpn-policy explain api.example.test:53 --transport udp --file ci.json
```

Read `classes.own.reasons`, `classes.verified.reasons` and `classes.untrusted.reasons` separately. Every row reports `action: "block"`. The first reason for `own` is the top-level `reason`. An unsupported transport takes priority there. The rows retain any rule or blocklist denial as well.

| Class | How to read the first example |
| --- | --- |
| `own` | Rule 2 matches. `resolution_required` and `verification_required` mean the application still needs the name's full answer set and current evidence for a listed, owner-approved exit. |
| `verified` | `unapproved_exit` blocks use here. `node_admission_required` and `verified_tls_or_reality_required` identify missing independent admission and transport verification. A node operator can still see the destination. |
| `untrusted` | `unapproved_exit` also applies here. The selected name and TCP port 443 alone cannot establish admission, application identity, a TLS handshake or trusted encrypted DNS. |

For a protected name, both third-party classes show `sensitive_owner_only`. A permitted protected name still needs a matching owner profile and a DNS answer bound to its check. A literal IP leaves sensitivity unknown. An unmatched or blocked site cannot satisfy the untrusted class's site selection requirement.

For the second example, all three rows include `unsupported_transport`. The untrusted row also reports `tcp_443_required` and `plaintext_dns_forbidden`. That class would require a selected application and site, recognized TLS over TCP 443 and a trusted DoH or DoT resolver. A bare host supplies no port. An HTTP URL remains cleartext even on 443. An HTTPS URL supplies a default port but leaves `tls_unconfirmed`.

The CLI never measures or accepts claims of public exit admission. Such checks would require at least 24 hours of observation, 20 checks, 90% success over 24 hours, no history of tampering, elite anonymity, a hosting network and checks against Spamhaus XBL, SBL and FireHOL level1. Nodes would also need full certificate verification or a validated Reality key. This command runs no canary, tracks no session lifetime and grants no exception, direct route or downgrade.

### Extend the list locally

Add the following optional top-level field to `ci.json`. Use domains reviewed by the owner or organization, including separate sign-in, recovery and payment services. These examples are synthetic. Adding a parent or child under another category preserves every built-in match. There is no exclusion, disable flag or replacement catalog in the policy.

```json
{
  "sensitive_domains": {
    "mail": ["mail.example.test"],
    "finance": ["bank.example.test", "payments.example.test"],
    "accounts": ["login.example.test"],
    "passwords": ["vault.example.test"],
    "government": ["services.example.test"],
    "health": ["clinic.example.test"],
    "crypto": ["wallet.example.test"],
    "organization": ["sso.example.test"]
  }
}
```

Include any nonempty subset of these categories. Each must contain a nonempty array. Use up to 1,024 distinct local domains in total. The policy rejects unknown categories, duplicate local names after normalization, wildcards, URLs and IP addresses. A name protects itself and every subdomain. For example, `login.mail.example.test` matches `mail.example.test`, while `notmail.example.test` does not. Both the entries and every label of an allowed target name must round-trip through Python's IDNA codec. This includes prefixes allowed by a wildcard. Use the corresponding ASCII IDNA form for base rules, targets and DNS evidence. Case and a single final dot are insignificant.

```sh
python -m proxy_workbench vpn-policy validate ci.json
python -m proxy_workbench vpn-policy explain login.mail.example.test --file ci.json
python -m proxy_workbench vpn-policy dry-run login.mail.example.test --file ci.json --app ci-build --exit-id aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa --answer 93.184.216.34
```

Validation reports a local `sensitive_count` of 9. The explanation identifies the local `mail` category. The dry run returns `sensitive_profile_required` and blocks the destination even with an answer. Neither validation nor the dry run includes the domain or its category.

For a matching name, `Policy.decide` requires all normal checks plus a current profile ID matching the owner-approved exit check and a fresh DNS answer bound to that very check. A policy containing local additions or a name permission overlapping a built-in suffix refuses otherwise allowed literal destinations with `sensitive_name_required`. This includes a wildcard such as `*.google.com` covering `accounts.google.com`. The IPv4 lab exporter is unavailable for those policies. Other explicit IP permissions still require an owner-approved exit. Never substitute an IP for a requested name.

The policy ID includes the built-in list and the local additions. Obtain fresh checks after upgrading from an earlier version without built-in protection, after a catalog change or after editing local categories. Review each new authority and redirect independently. Only callers of `Policy.decide` enforce this policy. It does not configure system-wide traffic filtering.

## Apply a local domain blocklist

The optional `--blocklist` flag takes one compiled [domain blocklist](domain-blocklist.md). To try it with the example policy, put the single line `||ads.example.test^` in a local file named `filters.txt`. Run these commands from the repository root.

```sh
python -m proxy_workbench domain-blocklist compile filters.txt --strict --output blocklist.json
python -m proxy_workbench vpn-policy validate ci.json --blocklist blocklist.json
python -m proxy_workbench vpn-policy dry-run ads.example.test --file ci.json --app ci-build --exit-id aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa --blocklist blocklist.json
```

Validation reports `blocklist_count: 2` for the exact name and its subdomains. The preview reports `domain_blocked` before requiring an answer for either `ads.example.test` or `a.ads.example.test`. Its rule number still points to the original policy. A different name such as `api.example.test` continues through the usual checks. The blocklist itself does not match IP literals.

Only a base permission can reach the filter. An owner exception removes the extra denial for that name. It cannot change a base refusal, skip address checks, confirm an exit or select a direct route. A missing, malformed or repeated list argument fails the command. Without the flag, the CLI reads no blocklist. The VPN policy commands do not write to either file.

In Python, pass the compiled document explicitly. The policy takes an immutable snapshot. The application must create a new policy when it changes the list. Adding, removing or changing the filter or its exceptions changes the policy ID and invalidates earlier exit evidence.

```python
from proxy_workbench.domain_blocklist import read_document
from proxy_workbench.vpn_policy import Policy

policy = Policy(reviewed_json, blocklist=read_document("blocklist.json"))
```

The filter applies to both `preview` and `decide`. The IPv4-only lab exporter refuses filtered policies with `unsupported_rules`. No DNS service or operating system filter is installed.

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
# Capture the exact Exit, access revision, policy and profile at check time.
check = ExitCheck(checked_exit, checked_revision, checked_policy_id,
                  check_status, checked_at, check_expires_at,
                  profile_id=checked_profile_id)
resolution = Resolution(canonical_name, tuple(all_answers), resolved_at,
                        dns_expires_at, check=check)
decision = policy.decide(target, app=authenticated_application, exit=current_exit,
                         revision=current_revision, check=check, resolution=resolution,
                         profile_id=current_profile_id)
```

Only `decision.action == "allow"` permits this TCP destination on the selected exit. For a literal IP, omit `resolution`. The policy ID hashes the normalized rules, application and sorted ID list. The check must have status `passed` and the same policy ID, positive revision and exact in-memory exit. A rotated password keeps the exit ID but invalidates the old check. Both evidence types use Unix seconds and expire at the earlier of the supplied expiry and 180 seconds after measurement. Future timestamps and a missing or incomplete resolution are refused. The trusted resolver must supply all answers, up to 32. IPv6 requires independent positive forwarding evidence on the exit. UDP is refused.

Use the 24-character lowercase hexadecimal ID from `personal_history.profile_id` for the checked target and its response requirements. Compare it with the independently selected current profile. For a profile-bound check, obtain the resolution at or after the check and attach the same `ExitCheck` object. A different check, missing profile or changed profile invalidates that binding. `decision.expires_at` is the earliest expiry across both pieces of evidence. Discard the decision at that instant or on any earlier change of scope. Existing profile-free decisions remain available for local analysis. They cannot produce a lab configuration.

Pin the connection to one of the returned `decision.addresses`. Preserve the original HTTP authority and TLS verification name. Reject conflicting authorities, repeat admission for every new destination and redirect, and refuse a transport that would resolve the name again. A caller that cannot verify answer completeness, current ownership, caller identity or destination binding must stop. Use only `decision.public()` in events. The decision carries private addresses in memory.

## Check a planned destination during configuration preflight

A trusted application can include a name and its pinned addresses in the [readiness report](vpn-readiness.md). Keep the original target and approved address tuple independently of the DNS answer being checked. Pass the current policy and the exact selected exit. The example uses the application inputs above.

```python
from proxy_workbench.vpn_readiness import DestinationReview, assess

review = DestinationReview(
    policy=policy, app=authenticated_application, target=target,
    revision=current_revision, profile_id=current_profile_id, check=check,
    resolution=resolution, pinned_addresses=previously_approved_addresses,
)
report = assess(data_dir, exits=(current_exit,), destination=review)
```

With a review supplied, `assess` requires one exit and reruns `Policy.decide` against the current clock. Supply the complete tuple of distinct canonical addresses retained from the earlier approval. Even a change to another public address returns `destination_pins_changed`. A failure sets `can_check_config` to `false`. A passing `checks.destination` entry contains only a state and code. It permits no connection, export or tunnel. Recheck at the connection boundary.

The CLI and browser cannot submit a review. Without one, the report covers the usual installation and selection checks and makes no statement about a destination. The application must protect the original pins and target. This comparison cannot authenticate a DNS answer or detect a coordinated replacement of all trusted inputs.

## Offline mihomo fixture

Use a separate IPv4-only policy for an isolated configuration test. The mixed domain and IP example above is intentionally ineligible. Converting a DNS answer into a permanent IP permission could admit other sites on the same address.

```python
from proxy_workbench.vpn_policy import render_lab_config

fixture = render_lab_config(
    policy, bindings, app=authenticated_application, exit=current_exit,
    revision=current_revision, check=check, profile_id=current_profile_id,
)
# During the same approval, pass the private bytes directly to the isolated test.
private_bytes = fixture.to_bytes()
```

- Supply a session `vpn_core.Bindings` and one currently approved, freshly checked personal exit. The exporter requires a profile ID, accepts no caller-supplied clock or base configuration, and has no CLI or web entry point.
- `policy.mihomo_rules` compiles the ordered IPv4 literal and CIDR rules. Every address rule uses `no-resolve` and targets either `REJECT` or the explicit `exit-<id>`. The first rule rejects UDP and the last rule rejects unmatched traffic. Domain rules, IPv6 rules, exit loops and incomplete approval reject the entire configuration.
- The exporter uses the [core adapter](vpn-foundation.md) to render a singleton and checks the protected settings. It retains the password-protected loopback mixed port. It omits the management controller, controller secret and proxy selector. There is no direct route, secondary exit, provider, DNS listener or TUN. IPv6 stays disabled even for a capable exit.
- `LabConfig.to_bytes()` returns UTF-8 JSON with plaintext credentials. It checks wall and elapsed time before handoff. Use the bytes immediately and never return them to a client, include them in logs or store them as a reusable profile. On `VpnError`, discard the fixture. Never substitute the core's default configuration.

Once bytes leave Python, the file cannot enforce expiry or detect changed authority. The isolated test owner must discard it on expiry, revocation, credential rotation or policy and profile changes. The module does not run the core. The offline tests compare the serialized rules with policy decisions and the core renderer. They do not establish network isolation, DNS leakage protection, process identity or operating-system enforcement.
