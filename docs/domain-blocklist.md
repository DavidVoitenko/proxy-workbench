# Local domain blocklists

`proxy_workbench.domain_blocklist` turns saved block lists into a reviewed, declarative domain list for your own client. It reads local files only. It downloads nothing, answers no DNS queries, adds no direct routes and changes no system settings. It never adds an allow rule to a policy.

## Supported input

The default `--format auto` detects each line. Choose `hosts`, `domains` or `adblock` to require one syntax.

| Line | Meaning |
| --- | --- |
| `0.0.0.0 ads.example.test` (also `127.0.0.1`, `::`, `::1`) | Exact name. Several names per line are allowed. |
| `ads.example.test` | Exact name. Use `--plain subdomains` to include its subdomains. |
| `*.ads.example.test` | Subdomains only. The parent name stays separate. |
| `\|\|ads.example.test^` | Name and all its subdomains. |
| `#`, `!` and `[Adblock Plus 2.0]` | Comments. |

Names are normalized to lower case without a final dot. Use ASCII or `xn--` punycode. Every other line is skipped and counted with up to ten line numbers per reason:

- `redirect` means a hosts line maps a name to a real address. This tool does not perform DNS substitution.
- `list_exception_ignored` means an `@@` rule from a list. Lists cannot remove entries; only your own exceptions can.
- `modifier`, `cosmetic`, `regex`, `url_pattern` and `wildcard_pattern` cover adblock syntax outside `||name^`. `||name` without `^` is a URL prefix and is refused as well.
- `single_label`, `local_name`, `ip_address`, `invalid_name`, `non_ascii_name`, `ambiguous_pattern`, `malformed`, `wrong_format`, `control_characters` and `line_too_long` cover unsafe or unclear entries. A single label such as `||test^` would block a whole top-level domain. Local names such as `.local`, `.lan` and `.home.arpa` never pass the gateway.

Symlinks, non-regular files, files over 32 MiB, NUL bytes and invalid UTF-8 reject the whole file. A UTF-8 BOM and CRLF line endings are accepted. The limits are 32 files and one million entries. There is no public suffix database. Review subdomain rules for shared suffixes such as `co.example`.

## Commands

```sh
python -m proxy_workbench.domain_blocklist inspect hosts.txt filters.txt
python -m proxy_workbench.domain_blocklist compile hosts.txt filters.txt --output blocklist.json \
    --except-file my-exceptions.txt --except-name '||cdn.example.test^'
python -m proxy_workbench.domain_blocklist check https://a.ads.example.test/x --list blocklist.json
python -m proxy_workbench.domain_blocklist policy --list blocklist.json --base rules.json --output rules-filtered.json
```

`inspect` prints the coverage report: per-file line counts, accepted and refused rules, duplicates, names already covered by a broader `*.` pattern, exceptions applied and unused, and the share of supported rules. The report contains file names and line numbers, never the listed names or addresses.

`compile --strict` fails on any refused rule and writes nothing. Neither `compile` nor `policy` overwrites an existing file. Status 0 means success, including a "not blocked" check result. Status 2 means invalid input, a refused file or an existing output file. The error code is printed as JSON to standard error.

## Exceptions

Exceptions come only from `--except-file` and `--except-name`. They use the domain syntax above. An exception line that cannot be parsed refuses the run, so it is never ignored silently. An exception removes matching entries. An exception inside a remaining `*.name` entry is stored in the compiled list and checked before blocking.

## Compiled list

```json
{"schema": 1, "kind": "proxy-workbench-domain-blocklist",
 "block": ["ads.example.test", "*.ads.example.test"], "exceptions": []}
```

`Blocklist.from_document()` accepts only this canonical form: sorted, without duplicates or covered entries. Use `blocklist.match(host)` or `blocklist.blocks(host)` in the client before connecting. IP literals never match a domain list.

## Use with route and VPN policies

For a local [VPN policy preview](vpn-policy.md#apply-a-local-domain-blocklist), keep the compiled list separate. Add `--blocklist blocklist.json` to `vpn-policy validate` and `vpn-policy dry-run`. This preserves owner exceptions under a wildcard and keeps the separate list outside the 256-rule limit. The compiled list is read only when supplied. A listed name that the policy would otherwise permit returns `domain_blocked`. An exception still needs ordinary policy approval and a verified exit.

For a merged policy file, use the `domain-blocklist policy` command above. The [route policy](route-policy.md) and the [VPN policy](vpn-policy.md) already block unmatched destinations. `policy` therefore prepends block rules only for listed names that fall under one of your allow rules. It reports how many entries were already blocked by default or by your base rules. A base block rule or allow rule entirely covered by a prepended block rule is dropped, because it can no longer match. The result is checked with the target module's own parser.

Two cases are refused instead of being approximated. An exception inside a prepended `*.name` rule that overlaps an allow rule would need a new allow rule. In `too_many_rules`, the result would exceed the 256-rule policy limit. Use the compiled list in the client instead or narrow your allow rules. Validate and test the output with the target module before importing it.

A domain list cannot stop a connection to a literal IP address or an encrypted DNS lookup. It does not inspect traffic inside a tunnel.
