# Local domain blocklists

Compile a local domain list or explicitly request a published preset.
The Desktop preview works with your own files. Loading a preset is a
separate opt-in CLI operation. Neither path changes system DNS.

For one switch in the app that needs no files, see [Block ads and trackers](internet-connection.md#block-ads-and-trackers) · [Блокировать рекламу и слежку](internet-connection.ru.md#блокировать-рекламу-и-слежку). It uses the **unified** list below.

## Choose a published blocklist

List the built-in choices without contacting a server.

```sh
proxy-workbench domain-blocklist preset
```

The catalog links to the [AdGuard Hostlists Registry](https://github.com/AdguardTeam/HostlistsRegistry/blob/main/assets/filters.json).
Choose **adguard** for AdGuard DNS filter, **lite** for 1Hosts Lite or
**unified** for Steven Black's list. The last two include rules intended for
malicious domains. Read the upstream project's terms and review the result
before applying any list. Coverage changes with each upstream release.
No list identifies every tracker or harmful site.

Only `--download` requests a list from the registry. It makes a direct
HTTPS request, so the provider can see the computer's IP. There are no
redirects, user-supplied download URLs, credentials or automatic updates.
The download must be plain UTF-8 text up to 32 MiB. If your environment
requires an outbound proxy, obtain the file separately and use the local
`compile` operation.

```sh
proxy-workbench domain-blocklist preset --name lite --download
```

Review `sample`, the reported counts and unsupported rule types. The
compiler accepts only the domain-based subset described below. Rules that
require interpreting scripts, page contents or third-party exceptions
do not take effect. You can apply your own local `--except-file FILE`
in both commands. Repeat the same exception options when saving.
The first call writes nothing. Copy the reviewed
**sha256** of the compiled list into `REVIEWED`. The separate
`source_sha256` identifies the original downloaded bytes.

```sh
proxy-workbench domain-blocklist preset --name lite --download \
  --confirm-sha256 "$REVIEWED" --output blocklist.json
proxy-workbench domain-blocklist check ads.example.org --list blocklist.json
```

A different compiled result needs a fresh review. A change to comments
alone may change `source_sha256` while leaving `sha256` unchanged.
The operation never overwrites an existing file or enables filtering.
Use the resulting
[personal gateway list](#use-with-the-personal-gateway), [merge it into
a family policy](#use-with-route-and-vpn-policies), or export DNS rules.

## Use the same rules in AdGuard Home

In the Desktop preview choose **AdGuard Home · DNS (.txt)**. For a CLI
preset, reuse the compiled list digest from the preview.

```sh
proxy-workbench domain-blocklist dns-export --list blocklist.json \
  --confirm-sha256 "$REVIEWED" --output workbench-dns.txt
```

The optional `--confirm-sha256` checks the exact JSON bytes before
export. If the file changed, `preview_changed` stops the export. For
a local list, omit the option to export the current validated file.
An existing destination stays intact. The export reports the rule count
and a new `sha256` for the text file. For example, the input
`||ads.example.test^` produces two lines, `ads.example.test` and
`|*.ads.example.test|`. An exception for the exact parent removes
the first line and leaves the subdomains blocked.

Review the [AdGuard DNS rules](https://adguard-dns.io/kb/general/dns-filtering-syntax/)
before importing. An exception inside a broader block, such as
`pixel.ads.example.test` under `*.ads.example.test`, could override other
filters if written as a global allow. Workbench refuses that export.
Keep those exceptions in the personal gateway list or prepare a separate
DNS policy with an explicit scope.

### Import and refresh a local file in AdGuard Home

1. On your own AdGuard Home server, put the reviewed text file at a path
   already allowed by `filtering.safe_fs_patterns`. The server needs read
   access to the file. If you have no approved location, you can paste
   the reviewed lines into **Custom filtering rules** instead.
2. In **DNS blocklists**, add a custom blocklist named **Workbench**.
   Enter the absolute path on the server. Check the imported rule count
   and test a listed name and an exception using that resolver.
3. For an update, export to a **new file**, review it and keep a copy of
   the previous file. Replace the server file at the registered path and
   refresh the blocklists. Check both names again. For pasted rules,
   replace only the lines you added.
4. To undo the import, disable or remove the Workbench blocklist or
   remove the pasted lines. Other filters may still block the same names.

Workbench never changes DNS settings or updates the server itself.
A server-wide list can affect every device using that resolver. DNS
filtering does not assign devices to family profiles.

### Reproduce the local integration check

From a source checkout on Apple silicon, supply the
[AdGuard Home v1.0.2 macOS arm64 ZIP](https://github.com/AdguardTeam/AdGuardHome/releases/download/v1.0.2/AdGuardHome_darwin_arm64.zip).

```sh
python packaging/verify_adguard.py --archive /path/to/AdGuardHome_darwin_arm64.zip
```

The check verifies the pinned SHA-256 before extraction and requires
`sandbox-exec`. It runs a temporary instance on loopback with a local
DNS fixture, without installing a service. It compares both imported
files with the CLI digests and checks 14 A and AAAA answers per stage
before import, after import and after refresh. In the last stage the
parent name resolves while its subdomains remain blocked. The test
uses NXDOMAIN for blocks. Your resolver may use another blocking mode.

## Desktop walkthrough

1. In **Sources**, open **Ad and tracker domain filters** beside **My proxies**. Pick local text lists. Optionally select your own exception files or type one exception per line. The Desktop form accepts up to 32 lists totalling 3 MiB, including typed exceptions as one list. The JSON request must fit in 4 MiB. Use the CLI below for larger files.
2. Click **Preview rules**. Compare exact and subdomain counts, duplicates, skipped rules by file and line, and the number of exceptions that removed blocks or remained inside wildcard rules. File numbers follow picker order. For example, try `||ads.example.org^` in a list and `images.ads.example.org` in your exceptions. Check both `ads.example.org` and `images.ads.example.org` with **Check locally**. Only this draft is evaluated. A name with no remaining block may still be refused by another restriction.
3. To use the draft with the personal gateway, stop any active gateway, preview again, acknowledge the reviewed rules and click **Make available in My proxies**. This stages one additional list in the running Workbench process. It leaves the original configured file untouched. If a file is already configured, each list can refuse a request independently. An exception in one list cannot cancel a refusal in the other. The displayed totals then count rules across both lists, including any overlap. Compare the **gateway** fingerprint shown in the panel when following the connection instructions below. Each listener requires its own opt-in.
4. To remove the additional list, stop the gateway, refresh the panel and choose **Remove list and restore previous setting**. Confirm its fingerprint. Review the original setting again in **My proxies**. Quitting Workbench also clears the additional list. Closing the panel discards the draft and keeps the selected list available. A new preview replaces the previous draft across tabs. Drafts are valid for ten minutes and stale drafts are dropped on the next panel request.

### Prepare a family policy file

From the same preview, choose **Download blocklist.json** to keep just the newly compiled list for a [VPN policy preview](vpn-policy.md#apply-a-local-domain-blocklist). To make a single policy file, select an existing route or VPN policy in UTF-8 JSON (up to 128 KiB) and choose **Download filtered policy copy**. Review the number of new restrictions and removed permissions before using `family-filtered.json`. The original file stays in place. Keep it to restore the previous policy. If the merged policy cannot preserve exceptions or meet policy limits, use the separate list. Neither download installs anything on family devices.

The browser sends the selected text and any test name to the local Workbench process. It sends no file paths. The panel retains the compiled draft in memory and writes no settings. Downloads contain readable names and, for VPN policy copies, exit IDs. Store and share them accordingly. Only the newly reviewed list is included in either export. A separately configured personal gateway file stays private to that gateway.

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

For a merged policy file, use the `domain-blocklist policy` command above. The [route policy](../gateway/route-policy.md) and the [VPN policy](vpn-policy.md) already block unmatched destinations. `policy` therefore prepends block rules only for listed names that fall under one of your allow rules. It reports how many entries were already blocked by default or by your base rules. A base block rule or allow rule entirely covered by a prepended block rule is dropped, because it can no longer match. The result is checked with the target module's own parser.

Two cases are refused instead of being approximated. An exception inside a prepended `*.name` rule that overlaps an allow rule would need a new allow rule. In `too_many_rules`, the result would exceed the 256-rule policy limit. Use the compiled list in the client instead or narrow your allow rules. Validate and test the output with the target module before importing it.

A domain list cannot stop a connection to a literal IP address or an encrypted DNS lookup. It does not inspect traffic inside a tunnel.

## Use with the personal gateway

You can use the Desktop selection above without any environment variable. To keep a compiled `blocklist.json` available across launches, set `PROXY_WORKBENCH_GATEWAY_BLOCKLIST` to an absolute path to a local regular non-symlink file before starting the app. Setting the variable enables nothing by itself. Other gateways, checks and provider synchronization are unaffected.

In **Sources → My proxies**, select one checked account. Click **Review
domain blocklist**. Compare the number of rules, the exceptions and the
first 16 characters of the SHA-256 digest with the gateway fingerprint in the panel or, for a single configured file, the file digest. Select
**Use this list until the private gateway stops**, then start the gateway
and confirm. Workbench compares the entire digest on startup. A missing or
changed list prevents that connection. Review the new file or explicitly
clear the option. The open panel reports how many requests were refused.

A request whose HTTP destination and Host header disagree is refused.
Explicit IP addresses cannot be matched to domain names. Exceptions to
this list do not turn off other restrictions, including the traffic saver.

### Local API

The owner-only Desktop endpoint `POST /api/blocklist-panel` accepts `status` and `preview` actions. Preview takes arrays of decoded text in `sources` and `exceptions` and a `plain` mode of `exact` or `subdomains`. Pass the returned `ticket` to `check` (with `target`), `export`, `dns-export`, `policy` (with the original JSON string in `base`), `select` or `discard`. Selection also requires the reviewed `digest`. Use `restore` with the current `selected` value as `digest`. Both exports, policy, select and restore require explicit `confirm: true`. Errors contain only `ok: false` and a fixed `code`.

1. Call `POST /api/personal/blocklist-review` with `{}` (`desk.handle('blocklist-review', {})`). The request accepts no file path from the client.
   - `{"state": "disabled"}` when the environment variable is unset or empty and there is no Desktop selection.
   - `{"state": "unavailable"}` when the path is not absolute, points to a symlink, FIFO or missing file, exceeds size or time limits, has invalid JSON or duplicate keys, or fails `Blocklist.from_document()`.
   - `{"state": "ready", "blocked": <int>, "exceptions": <int>, "digest": "<64-hex sha256>"}` when valid. With both sources selected, the fingerprint binds the two digests in order. A changed or missing original file makes the selection unavailable until reviewed again.
2. To enable the reviewed list for one listener session, include `"blocklist_digest": "<digest>"` in `POST /api/personal/connect`. Omitting `blocklist_digest` keeps the default unfiltered behavior. If the file changed, disappeared or no longer matches `blocklist_digest` when opening the listener, `connect` fails with `blocklist_changed` before creating any budget reservation or usage entry.

Once connected, the listener pins an immutable snapshot of the blocklist for that session and matches HTTP, `CONNECT` and SOCKS5 domain requests with `Blocklist.match()` (including user exceptions; IP literals never match). Blocked requests are refused locally with HTTP `403` or SOCKS5 reply code `2` before DNS resolution, provider slot admission, upstream connection, decryption, logging or budget charges. It works independently of `save_traffic`, and an overlapping refusal is counted once. When enabled, `listener` in `connect`, `list` and `listener-status` adds `blocklist_active: true` and `blocklist_blocked` (count of local refusals only; no domains, paths or file contents are exposed).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
