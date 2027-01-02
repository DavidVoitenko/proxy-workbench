# Migrate a ProxyBroker queue to local Workbench results or a private port

Read **your own checked endpoints** from a private Workbench collection or
a Fresh JSON download. Scripts that consume `Broker.find()` or `Broker.grab()`
can keep their queues. Both operations read the same saved results without
starting checks, listeners, provider clients or background services.
To keep an existing `from proxybroker import Broker` line and
`Broker(queue)` call, [run the script with the temporary import](#run-an-existing-script).
To [start one checked personal account](#start-a-personal-port-from-the-cli), use the CLI.
It can also [launch a trusted server script](#launch-a-server-script-from-the-cli)
and close the listener when the script finishes.
For a running personal gateway in the same process, use
[Broker.serve](#serve-an-existing-personal-port) or
[launch a trusted server script](#launch-a-server-script-from-desktop).
Neither needs an export.

## What carries over

The adapter covers a local subset of the [0.3.2 commands](https://github.com/constverum/ProxyBroker/blob/v0.3.2/proxybroker/cli.py)
and [Python examples](https://proxybroker.readthedocs.io/en/latest/examples.html).
Replace the executable with `proxy-workbench proxybroker` and supply the
local source or account. Use `-v` or `--version` to see the Workbench version.

| Original call | What Workbench does |
|---|---|
| `find --types HTTP HTTPS -c DE -l 10` | Select up to ten fresh records by scheme and country. Add `--file my-fresh.json` or specify a private collection. |
| `grab -c DE -l 10 -f JSON` | Read the same checked sources. No unchecked addresses enter the queue. |
| `serve --host 127.0.0.1 --port 8888 --types HTTP -l 10` | Require an approved HTTP account. The pool contains only this account. Supply the vault directory, account, revision and confirmation. |
| `from proxybroker import Broker` | Launch a trusted queue script with `run`, or use the temporary import inside the owner process. |
| `from proxybroker import ProxyPool` | [Share a checked queue between HTTP clients](#share-a-queue-with-proxypool). Return an item with `pool.put(proxy)`. |
| `from proxybroker.cli import cli, handle` | [Keep a command wrapper or queue writer](#keep-a-command-wrapper-or-queue-writer) inside a saved-result script. |
| `from proxybroker.cli import create_parser, outformat` | [Parse the old flags and write custom columns](#write-a-custom-queue-report) from that same queue. |
| `from proxybroker.cli import add_grab_args, add_limit_arg` | [Reuse argument groups in your own parser](#reuse-argument-groups-in-your-own-parser) and write a checked report. |

These commands use `python -m proxy_workbench proxybroker` followed by
the arguments shown. Replace the sample paths and vault selection with
your own. The port commands require [an approved account](#start-a-personal-port-from-the-cli).

| Working arguments | Effect and differences from ProxyBroker |
|---|---|
| `find --file fresh.json --provider west.txt east.list -f txt` | Select checked entries appearing in either local list. No provider fetches. |
| `--provider west.txt east.list grab --file fresh.json --data - -f json < wanted.txt` | Intersect the union of two local lists with redirected input and current results. |
| `serve --data DATA --account ACCOUNT_ID --revision REVISION --confirm-owner --max-conn 1 --timeout 2` | Admit one TCP client at a time and bound handshake and relay waits. No parallel checks. |
| `serve --workbench-data DATA --data owned.txt --types HTTP -s` | [Limit an approved account by list and scheme](#limit-a-personal-port-by-address-list). Supply the account ID, revision and confirmation too. |
| `run --file fresh.json --confirm-owner script.py` | The trusted script can use `Broker(queue, providers=['west.txt', 'east.list'])`. |

Use [`--judge`](#select-a-saved-judge) with a private collection to select
a saved echo from your own judge. Add [`--lvl`](#filter-by-saved-http-level) to
select a measured HTTP level. The adapter never contacts providers, judges,
DNS blocklists or check targets.
Use [`find --dnsbl`](#filter-by-saved-dnsbl-answers) to require previously
recorded clear answers or [`find --post`](#filter-by-a-saved-post) for a
previously measured POST to your own HTTP service.
Use [`--verify-ssl`](#require-verified-service-certificates)
with a private collection to select saved HTTPS checks. For `serve`, see
[TCP settings](#choose-the-tcp-queue-and-http-request-mode).
The original package and its modules stay untouched.

## Keep ProxyBroker 0.3.2 output

If your consumer reads `geo.country.code` or iterates over a list of
`types` in JSON, add `--legacy-output` after `find`, `grab` or `run`.
A Python host can use `local_proxybroker(..., legacy_output=True)` with
a file or collection. The option affects display and serialization only.

```sh
python -m proxy_workbench proxybroker -t 8 find --file fresh.json --types HTTP HTTPS --legacy-output -f json
python -m proxy_workbench proxybroker grab --file fresh.json --legacy-output --countries US --limit 10 --outfile proxies.txt
python -m proxy_workbench proxybroker run --file fresh.json --confirm-owner --legacy-output basic.py
```

- The default line, `str(proxy)` and `repr(proxy)` look like
  `<Proxy DE 0.10s [HTTP, HTTPS] 192.0.2.1:8080>`. Missing country or
  timing prints as `?`. This display includes the address. Keep logs private.
  You can [reuse these lines as an address filter](#reuse-a-saved-text-report).
  For a reusable URI choose `-f text` or read `proxy.uri`.
- JSON and `proxy.as_json()` include `host`, `port`, `geo`, `types`,
  `avg_resp_time` in seconds and `error_rate`. Region code and name,
  city and missing measurements are `null`. Each type has a `type` name
  and an empty `level` unless you request [saved HTTP levels](#filter-by-saved-http-level).
  On the Python object, `proxy.types` remains a
  dictionary. Use [verified types](#match-any-verified-protocol-in-an-existing-script)
  when a URI scheme alone is insufficient.
- With `-f json`, the unpaged array follows the 0.3.2 queue writer. It puts
  each record on its own line with commas between records, leaves a blank
  line in an empty array and stops immediately after `]`. A page still uses
  the Workbench `items` and `next_cursor` object. You can
  [reuse the array or one page as an address filter](#reuse-a-saved-json-report).
- Omit the option for Workbench JSON including the scheme and timestamps.
  The two formats use the same freshness, owner and filter checks.

### Release examples and limits

The [PyPI release](https://pypi.org/project/proxybroker/0.3.2/) contains
the CLI and Python API. The [v0.3.2 examples](https://github.com/constverum/ProxyBroker/tree/v0.3.2/examples)
are separate. The following results apply to the temporary import on Python 3.14.

| Example | Local result |
|---|---|
| `basic.py` | Runs unchanged and prints the HTTP(S) queue. |
| `find_and_save.py`, `only_grab.py` | Run unchanged. Each opens `proxies.txt` for writing in the current directory and can overwrite it. Use a separate empty directory. The first script builds its own scheme from the type names, which can differ from a saved tunnel's URI. |
| `proxy_server.py` | The original server options work on a [matching private listener](#require-response-codes-and-stop-on-errors). The test changed just the assigned port and the target URL list. An ordinary listener without those settings refuses the script. |
| `find_and_use.py` | The test replaces only the three lists `providers`, `judges` and `urls` with local inputs. The original imports, pool, strict HTTP levels, `Queue(loop=loop)` and concurrent client get two real loopback responses. The public lists in the original file cannot run as supplied. |
| `proxy_smtp_port.py` | Requires SMTP, CONNECT:25 and DNS blocklist checks. Unsupported. |

The upstream README's `grab` flags work with a local source and a new
output file. Its `find --lvl High` example needs your private collection
and exact saved HTTP judge URL. The parser comparison covers the original
flag names. `grab` and `find` have all of them. `serve` supports
[`--post` for an approved personal account](#require-a-personal-post-check).
It lacks `--lvl` and `--dnsbl` because personal accounts have no matching
measurements. The original global flag names are present, with the local
restrictions above. A saved collection judge cannot apply to a personal
port. [`--verify-ssl serve`](#require-a-verified-https-check-before-serving)
uses the selected personal account's own check. `serve --strict` checks
the single account's transport.
Run [an offline preflight](#check-a-serve-command-before-migration) to
see which settings and measurements your existing command would need.
The adapter exposes no public discovery, SMTP, SOCKS4, updater, raw proxy
connections or upstream `Provider`, `Judge`, `Checker` and `Server` objects.

To repeat the release tests from this repository, set
`PROXY_WORKBENCH_TEST_PROXYBROKER_032` to the absolute path of the tagged
`examples` directory and run the following command.

```sh
python -m unittest -v tests.integrations.proxybroker.test_livebroker215 tests.integrations.proxybroker.test_limits216 tests.integrations.proxybroker.test_broker217 tests.integrations.proxybroker.test_proxycompat226 tests.integrations.proxybroker.test_clients228 tests.integrations.proxybroker.test_broker231 tests.integrations.proxybroker.test_localbroker233 tests.integrations.proxybroker.test_broker239 tests.proxies.checks.test_broker241 tests.integrations.proxybroker.test_broker243 tests.integrations.proxybroker.test_broker245 tests.integrations.proxybroker.test_broker321 tests.integrations.proxybroker.test_broker323 tests.proxies.checks.test_broker_post163 tests.integrations.proxybroker.test_broker_preflight166 tests.integrations.proxybroker.test_proxybroker171 tests.proxies.own.test_broker_script174
```

The tests check SHA-256 before running each example in temporary storage.
They need no upstream installation. The local server and pool clients use an existing
`aiohttp` installation. The tests restrict sockets to loopback.
With the tagged source tree alongside `examples`, the writer test also
checks the digest of `proxybroker/cli.py` and compares output bytes with
the original `handle` and `outformat` functions for empty and populated queues.
The custom report tests also compare parsed options with the release parser
and run its unchanged `handle` with Workbench's `outformat`. To also compare
`--data -` with the original parser and queue loader, place the unmodified
0.3.2 source distribution at `release.tar.gz` in the test directory.
The pool test compares return thresholds and selection order with the
release's `ProxyPool` class from this same archive. The
pipe, [two-column list](#read-a-two-column-ipv4-list) and text report tests
verify its SHA-256 before reading those functions.
The text report tests also compare the address selection for a line
with an HTTP level and CONNECT labels, then run the unchanged `basic.py`
with that line as its address filter.
The JSON input test checks the digests of `proxybroker/proxy.py` and
`proxybroker/cli.py`, then reads an array written by the release's
`Proxy.as_json`, `handle` and `outformat` functions.
The [address index](#look-up-a-queued-result-by-address) test checks the
digest of `proxybroker/api.py` and compares the keys and values with the
release's `Broker._is_unique`.

## Keep a shared command prefix

Wrappers can put `--provider`, `--show-stats` and the explicit Broker
defaults before or after `find` and `grab`. Keep the Workbench source,
country and output options after the command. These examples reuse the
same [local lists](#select-from-several-local-provider-lists) and print
[selection counts](#inspect-a-local-selection) on stderr.

```sh
set -- --timeout 8 --max-conn 200 --max-tries 3 --show-stats --provider west.txt east.list
python -m proxy_workbench proxybroker "$@" find --file fresh.json -c DE -f json
python -m proxy_workbench proxybroker "$@" grab --file fresh.json -f txt
```

Use `-t` as a short form of `--timeout`, including for `serve`.
The three numeric options are optional. Supply each at most once with
the exact value shown. They let a wrapper forward its defaults unchanged.
No connection, retry or new check occurs. Other values fail with
`invalid_arguments` before output is written. Keep this prefix separate
from `serve`, which has its own limits for a running listener.

## Read a private collection directly

Use the existing Workbench data directory. No export or running worker is
needed. First list the active private collections and saved profile revisions.

```sh
python -m proxy_workbench proxybroker scopes --data ./data
```

The two JSON lists contain IDs and revisions only. Choose a collection you
own and the profile revision used to check it. An available pair can still
have no matching results. Replace the sample IDs and numbers below with
your selection. In a POSIX shell you can reuse the same arguments across
commands. Review [the script and its permissions](#run-an-existing-script)
before using `run`.

```sh
set -- --data ./data --collection col-owner --collection-revision 3 \
  --profile owned --profile-revision 2 --confirm-owner
python -m proxy_workbench proxybroker find "$@" -p HTTP HTTPS -c DE NL --limit 10
python -m proxy_workbench proxybroker grab "$@" --page-size 10
python -m proxy_workbench proxybroker run "$@" examples/proxybroker/queue_app.py
```

All six options are required together. Use the profile ID without an
`@revision` suffix. `--confirm-owner` confirms permission to use every
endpoint in the selected collection. Keep the output private. If Workbench
reports `collection_revision_changed` or `scope_unavailable`, check the
current IDs and revisions again. The adapter never selects a default
profile, another collection or a different revision for you.

Workbench opens the database read-only and applies the same checks as
[`quick-find --cached-only`](../proxies/quick-find.md). Only manually added or imported
members without restricted access can qualify. Saved results must match
the collection, profile revision, network and access revision and pass
the profile and local denylist policy. No check starts if the list is short.

The lookup considers up to 5,000 eligible addresses in canonical order.
CLI `find` and `grab`, pages, file output and latency sorting keep up to
1,000 matches, longest remaining validity first, then by URI.
Broker applies its supported schemes, 900-second age ceiling, filters and
limit to that snapshot. Large collections can have further matches outside
these bounds. For a [streaming Python queue](#stream-a-collection-to-several-consumers),
the order and the point where the limit applies differ. Use a limit of
0–1,000. Country comes from stored endpoint
metadata. Broker takes the timing directly from the same admitted result
as the timestamps, including the selected profile and revision. It never
borrows a value from another check of that address.

## Select a saved judge

Choose the [private collection and profile revision](#read-a-private-collection-directly)
from your prior Workbench `scan` with `--judge-url`. The judge is your own
HTTP(S) page that echoes the client address and headers. Use the exact
saved URL, including the path, query and any explicit port. An ordinary
service check alone cannot supply the echo.

```sh
python -m proxy_workbench proxybroker find "$@" --judge "$JUDGE_URL" -p HTTP -f json
python -m proxy_workbench proxybroker --judge "$JUDGE_URL" grab "$@" --page-size 10
python -m proxy_workbench proxybroker run "$@" --judge "$JUDGE_URL" examples/proxybroker/queue_app.py
```

Keep URLs free of credentials and fragments. Shell history and process
listings can expose command arguments. To keep a private URL off the command
line, supply it inside the trusted script through the legacy constructor.

```python
from proxybroker import Broker

broker = Broker(queue, judges=[judge_url])
await broker.find(types=["HTTP", "HTTPS"], limit=10)
```

The native constructor also accepts `judges=[judge_url]` with `source=source`
and `confirm_owner=True`. To restrict every broker inside an import, set
`local_proxybroker(source=source, confirm_owner=True, judges=[judge_url])`.
A script cannot relax the host or `run` restriction. Both lists must include
the profile's judge. You can supply up to 64 alternatives per list. Repeat
`--judge` for each URL, or pass several after one flag before the command
or after `find` or `grab`. Keep all choices unchanged when resuming a page.

A match requires [verified protocols](#require-verified-protocols) and a
confirmed judge verdict in the same fresh result, with a direct baseline,
a successful HTTP response and a nonempty echo. A transparent verdict also
counts. This filter makes no anonymity guarantee. The protocol evidence
and [TLS filter](#require-verified-service-certificates) describe the
service check. The judge record does not authenticate the responder.
A different URL, missing observation, challenge or conflicting verdict
yields no match. Fresh JSON and personal ports cannot supply this evidence.

The adapter starts no check and prints no judge URL or exit address.
The script parser rejects `--lvl` and `--level` when the source is
a Fresh JSON file. These files do not contain judge evidence. With a
private collection the parser accepts the level and the selection still
requires a matching saved judge.

Using `--judge` alone leaves the level empty. The output still includes
the selected proxy addresses. Keep the results and trusted scripts private.

## Filter by saved HTTP level

Reuse the [private collection arguments](#read-a-private-collection-directly)
and the exact URL of your own **plain HTTP** judge from a tracked Workbench
`scan`. Include `HTTP` in `--types`. ProxyBroker 0.3.2 calls this option
`--lvl`. Workbench also accepts `--level`. Names are case-insensitive.

```sh
python -m proxy_workbench proxybroker find "$@" --judge "$JUDGE_URL" --types HTTP --lvl Transparent Anonymous --legacy-output -f json
python -m proxy_workbench proxybroker find "$@" --judge "$JUDGE_URL" --types HTTP --level High --legacy-output
```

In a script using the temporary import, pass the same judge in the
constructor or pin it on `run`. The native Workbench constructor also
needs `source=source, confirm_owner=True`.

```python
broker = Broker(queue, judges=[judge_url])
await broker.find(types=[("HTTP", ("High", "Anonymous"))])
```

A mapping such as `{"HTTP": "High Anonymous"}` works too. The requested
levels are exact alternatives. A matching HTTP result is required even
when other protocols are listed. With `--strict`, every listed protocol
must also have passed in the same measurement.

| Workbench echo | HTTP level | What the judge recorded |
|---|---|---|
| `transparent` | `Transparent` | The echo contained a direct baseline address. |
| `anonymous` | `Anonymous` | The echo showed proxy headers without a baseline address. |
| `elite` | `High` | The echo showed an address without either signal. |

The level describes just that echo at measurement time. It cannot guarantee
privacy or authenticate the responder. Workbench requires the original
scan profile whose ID matches its configuration, a verified HTTP transfer,
a direct baseline and a successful, nonempty echo with an address. The
current result and its linked history record must agree. A missing, stale,
superseded or inconsistent observation produces no match. An HTTPS judge
uses a tunnel and cannot establish this plain HTTP level.

For example, `proxy.types` can be `{"HTTP": "High", "HTTPS": None}`.
Legacy text displays `[HTTP: High, HTTPS]` and legacy JSON sets the HTTP
entry's `level` to `"High"`. You can reuse either the
[display lines](#reuse-a-saved-text-report) or
[legacy JSON](#reuse-a-saved-json-report) as an address filter.
To require the same level again, repeat the judge and level options.

```sh
python -m proxy_workbench proxybroker find "$@" --judge "$JUDGE_URL" -p HTTP --lvl High --legacy-output -o high.txt
python -m proxy_workbench proxybroker find "$@" --judge "$JUDGE_URL" -p HTTP --lvl High -i high.txt
```

Only the current saved echo can establish the level.
Keep the same levels and judge choices when resuming a page.
Fresh files and personal ports lack this evidence. The CLI accepts
`--lvl` only on `find`.

## Filter by saved DNSBL answers

With the [private collection arguments](#read-a-private-collection-directly)
in `"$@"`, use the zone names from your earlier Workbench scan. Replace the
example names with your own. The adapter reads local results only and sends
no DNS queries.

```sh
python -m proxy_workbench proxybroker find "$@" --dnsbl first.example second.example -p HTTP HTTPS -f json
```

Both the native Workbench broker and a script launched with `proxybroker run`
accept the same list on `find`. The original positional call in a script is
`find(types, data, countries, False, strict, zones, limit)`.

```python
await broker.find(types=['HTTP', 'HTTPS'], dnsbl=['first.example', 'second.example'], limit=10)
```

- Supply 1–12 zone names. Case and a single trailing dot are ignored.
  Repeating the flag combines the lists. Keep the same set when resuming
  a page. A changed observation also invalidates the cursor.
- Every requested zone must belong to the selected profile. The saved
  screen must say `clean` with a `clear` answer for every configured zone,
  including any others in that profile. Missing answers, errors, skipped
  queries, listings and `unknown` all exclude the result.
- The [verified service protocols](#require-verified-protocols) and the
  DNSBL report must come from the same current observation with a matching
  policy digest. Untracked results without an observation cannot qualify.
  The 900-second age limit starts at the DNSBL screen, which precedes the
  service request. An earlier result expiry still applies.
- The screen concerns the proxy endpoint IP. It says nothing about a
  different exit IP or the proxy's safety. Fresh JSON and personal ports
  lack the required evidence. Omit the filter or use `dnsbl=None` to keep
  the usual selection.

## Filter by a saved POST

Use this filter if your Python integration already saved a tracked Workbench
check of your own HTTP or [HTTPS service](#read-a-verified-https-post). Choose its original
[private collection and profile revision](#read-a-private-collection-directly).
The ordinary `scan` CLI accepts GET and HEAD only. The Broker reads the saved
measurement without sending a request, loading secrets or replaying a POST.
Here `--profile` takes the 20-character ID of that check, digits and `a` to
`f`. A name such as `owned` gives `invalid_arguments`.

```sh
python -m proxy_workbench proxybroker find "$@" --types HTTP --post -f json
python -m proxy_workbench proxybroker run "$@" --post report.py find --types HTTP
```

The second command pins the filter for the whole [wrapper](#keep-a-command-wrapper-or-queue-writer)
session. You can also put `--post` after the wrapper's `find`. In either
Python import use `await broker.find(types=['HTTP'], post=True)`.
In a 0.3.2 script the fourth positional argument of `find` is `post`.
A host can pin `local_proxybroker(source=source, confirm_owner=True, post=True)`.
The script cannot remove this requirement by omitting the argument or
setting it to `False`.

- With `--post` alone, each POST target must be explicitly marked `own=true`, `scope=trusted`,
  with a plain HTTP URL and no request body, credentials or redirects.
  The profile must have one attempt and no confirmation round. Its ID
  and stored digest must match the configuration used by the completed job.
- Each POST must have its own recorded method, sent headers, successful
  transfer, status 200 and exact service URL, including path, query and port.
  The current result, its observation and the completed job item must agree.
  Missing, replaced or expired measurements cannot qualify. Keep `--post`
  and the other filters unchanged when resuming a page.
- The result can qualify as `HTTP` or, with a recorded unauthenticated
  SOCKS5 handshake, `SOCKS5`. Other GETs in the profile contribute no types
  to this selection. Plain HTTP does not authenticate the service or protect
  its traffic. Use the separate HTTPS mode below for certificate evidence.
- Fresh JSON, address reports and personal accounts cannot establish a
  collection POST. A report can still narrow a valid private selection by
  address. The `grab` command does not accept this flag. The
  [personal port](#require-a-personal-post-check) uses separate evidence.

### Read a verified HTTPS POST

**Since 3.3.0.** If your authorized integration already
measured a single empty POST to your own HTTPS service, use the same
[private collection and revision](#read-a-private-collection-directly).
Include both switches.

```sh
python -m proxy_workbench proxybroker --verify-ssl find "$@" --post --types HTTPS SOCKS5 -f json
```

For the Python adapter, construct `Broker(queue, source=source,
confirm_owner=True, verify_ssl=True)` and call
`await broker.find(post=True, types=['HTTPS', 'SOCKS5'])`. The temporary
import and `run` can pin both requirements as well. The adapter only
reads previously recorded results. The command never sends a POST.

Use a tracked Python profile with a single `own=true`, `scope=trusted`
HTTPS POST target, one attempt, no credentials or body, and no
confirmation round. The measurement must record sent headers, an
empty request, HTTP 200 and a certificate and hostname verified on the
response connection. A separate digest binds the service URL and endpoint
to that method. A GET result, a successful CONNECT response alone or
a legacy result without this evidence cannot supply it.

An HTTP endpoint must have completed CONNECT to the service and
qualifies as `HTTPS`. A SOCKS5 endpoint must have a complete recorded
unauthenticated handshake and qualifies as `SOCKS5`. The original
observation, job and current private result must still agree. Keep both
flags on later pages. The TLS mode rejects a plain HTTP POST or a mixed
profile. An incompatible profile has no fallback to another method.
For a [personal lease](#require-a-verified-https-check-before-serving)
start with a verified HTTPS GET and then approve a separate empty
[POST for the same account](#require-a-personal-post-check) if needed.

## Require verified service certificates

Use `--verify-ssl` or `-ssl` once, before or after `find`, `grab` or `run`.
Reuse the [private collection arguments](#read-a-private-collection-directly)
for the profile that checked your HTTPS service. For example, with a
profile containing one HTTPS GET, these commands select HTTP endpoints
that reached that exact service through CONNECT.

```sh
python -m proxy_workbench proxybroker --verify-ssl find "$@" --types HTTPS -f json
python -m proxy_workbench proxybroker grab "$@" -ssl --types HTTPS --page-size 10
python -m proxy_workbench proxybroker run "$@" -ssl examples/proxybroker/queue_app.py
```

In a script using the temporary import, set `Broker(queue, verify_ssl=True)`.
The native adapter accepts `Broker(queue, source=source, confirm_owner=True,
verify_ssl=True)`. A host can require the filter for the whole script with
`local_proxybroker(source=source, confirm_owner=True, verify_ssl=True)` or
the `run` switch. A constructor default of `False` inside the script
cannot relax that requirement.

- The normal Workbench check records whether the final HTTPS response
  stream verified the certificate chain and the requested hostname.
  Each observation is tied to the endpoint and complete service URL.
  Every HTTPS target in the chosen profile must have successful GET
  attempts with status 200, matching transfer evidence and verified TLS.
  A failed or missing attempt, old record without this evidence or
  inconsistent route disqualifies the result. To populate missing evidence,
  run your usual check again on the owned collection.
- This filter uses [verified protocols](#require-verified-protocols).
  At least one selected type must be `HTTPS` (HTTP CONNECT) or `SOCKS5`
  (an unauthenticated SOCKS5 connection to the HTTPS service).
  Plain HTTP alone cannot qualify. `--strict` still requires every
  requested protocol. Address lists, countries, timing limits and
  provider filters still apply. Keep the TLS switch and filters unchanged
  on subsequent cursor pages.
- A queue read makes no new connection. The result describes the saved
  check with the trust roots available at that time. Keep certificate
  verification enabled in your own HTTP client. Fresh JSON cannot supply
  this evidence. A personal port uses [its own saved check](#require-a-verified-https-check-before-serving).

## Require verified protocols

For a private collection, use `-s` or `--strict` with `-p` to require
**all** the listed protocols in one saved result. For example, to find
HTTP endpoints that handled both a plain request and an HTTPS tunnel,
reuse the collection arguments above.

```sh
python -m proxy_workbench proxybroker find "$@" -s -p HTTP HTTPS --json
python -m proxy_workbench proxybroker grab "$@" --strict -p SOCKS5 --limit 5
```

Both Python imports accept the same option on `find` and `grab`. A script
started with `proxybroker run` can set it directly on the queue call.

```python
await broker.find(types=['HTTP', 'HTTPS'], strict=True, countries=['DE'], limit=5)
```

This subset of [ProxyBroker's strict option](https://proxybroker.readthedocs.io/en/latest/api.html)
normally uses successful GET attempts with status 200 and a saved flag confirming
that the client sent the request headers. The target must have passed
in the selected profile with evidence of a successful transfer.
With [`find --post`](#filter-by-a-saved-post), only the POST attempts count.
The adapter checks these additional details.

| Requested type | Endpoint URI | Evidence from the same attempt |
| --- | --- | --- |
| HTTP | `http://` | Plain HTTP target |
| HTTPS | `http://` | HTTPS target with an observed CONNECT and a 200 tunnel response |
| SOCKS5 | `socks5://` | SOCKS5 negotiation without authentication and a successful CONNECT reply |

For example, a strict HTTPS match keeps its `http://` URI. Its
`proxy.types` is `{'HTTPS': None}`. The JSON result adds a `types` object
with the requested protocol names and `null` values. No anonymity level
is inferred. The selection says nothing about unrequested protocols.

If evidence is missing, the endpoint is skipped. Measurements from
different URIs or profile revisions cannot be combined. Older results
may lack the necessary attempt details. An empty queue is valid.
Fresh JSON lacks these details entirely, so strict mode requires a
private collection and explicit types. It rejects `SOCKS5H`, SOCKS4,
CONNECT port filters and requests for additional checks.
No new checks start. Keep the same strict setting when resuming a page.

### Match any verified protocol in an existing script

If your consumer checks `"HTTPS" in proxy.types`, the URI scheme alone
can miss a working tunnel on an `http://` endpoint. Add `--verified-types`
to `find`, `grab` or `run` with the [private collection arguments](#read-a-private-collection-directly).
For a page, keep this flag unchanged when supplying the cursor.
The [queue example](../../examples/proxybroker/queue_app.py) keeps its
`from proxybroker import Broker` import and its original `find` call.

```sh
python -m proxy_workbench proxybroker --log INFO find "$@" --verified-types --types HTTP HTTPS -c DE NL -l 10 --legacy-output -f json
python -m proxy_workbench proxybroker grab "$@" --verified-types --types HTTPS -f txt
python -m proxy_workbench proxybroker run "$@" --verified-types examples/proxybroker/queue_app.py
```

A Python host can set `local_proxybroker(source=source, confirm_owner=True,
verified_types=True)` with a `PrivateCollection`. The setting applies to
every `find` and `grab` inside that temporary import.

| Script call | Eligible saved results |
| --- | --- |
| `find(types=["HTTP", "HTTPS"], countries=["DE", "NL"], limit=10)` | Up to ten matching endpoints with evidence of a plain request, a tunnel or both. |
| `find(types=["HTTPS"])` | An HTTP endpoint with a verified HTTPS tunnel. An `https://` URI alone cannot qualify. |
| `find(types=["HTTP", "HTTPS"], strict=True)` | Both protocols must have succeeded in the same measurement. |
| `grab(countries=["DE"])` | Any verified HTTP, HTTPS or SOCKS5 result in DE. |

Each item keeps its original URI. Its `types` dictionary and the JSON
`types` field include only the requested protocols proven for that item.
The [address filters](#filter-by-an-existing-address-list) at launch and
in the script must both allow the same protocol. A triple such as
`("192.0.2.1", 8080, ("HTTPS",))` narrows the allowed protocols to HTTPS.
A full URI still selects the exact stored scheme. Country, latency and
request counts retain their [saved meanings](#read-a-legacy-queue-report).

Missing protocol evidence skips the item. The same protocol restrictions
as for strict mode apply. Fresh JSON and personal ports cannot use this
setting. Non-strict calls select by URI scheme unless you request verified
types or [verified service certificates](#require-verified-service-certificates).

## Filter by an existing address list

If your script already calls `find(data=...)`, keep that list to select
from your checked results. The list can only narrow the selection. Missing,
expired and disallowed addresses yield no item. An empty list selects
nothing. Workbench never tests an address from the list or adds it to
your collection.

```python
addresses = ["192.0.2.1:8080", ("192.0.2.2", 8080), "https://owned.invalid:8443"]
await broker.find(types=["HTTP", "HTTPS"], data=addresses, limit=10)
```

Both Python imports accept `data=` on `find` and `grab`. Supply a list of
strings, `(host, port)` pairs or [typed addresses](#read-a-legacy-queue-report),
or pass multiline text such as
`Path("addresses.txt").read_text(encoding="ascii")`. Strings are always
addresses or inline text. The adapter never opens a path supplied to
`data=`.

You can also pass redirected `sys.stdin`, an open pipe, a regular file,
`io.StringIO` or `io.BytesIO`. Use ASCII content and strict decoding. Each
call reads from the current position through EOF and leaves the stream
open. Rewind a file before reusing the same filter. An exhausted stream
selects no rows. Give the broker exclusive use of the reader until the call
finishes. Custom readers, sockets and interactive input are refused.

```python
import sys

await broker.find(types=[("HTTP", None), "HTTPS"], data=sys.stdin)
```

For example, if `reader.py` passes `sys.stdin` directly as above, run
`python -m proxy_workbench proxybroker run "$@" reader.py < addresses.txt`
with the [private collection arguments](#read-a-private-collection-directly).
Keep `-i -` off this launcher so the script receives the input.

A pipe writer must close its end within **three seconds** of the start
of reading. This is one deadline for the entire list, even if data keeps
arriving. The same rule applies to CLI `-i -`, `--data -` and the
[script parser](#write-a-custom-queue-report). Workbench waits for the
full list before selecting any rows. A timeout returns `invalid_filter`.
Use a regular file for a slower producer. Stopping the broker while it
waits leaves no background reader. Supply a fresh list after interruption.

In `types=`, pairs such as `("HTTP", None)` in a list and mappings such
as `{"HTTP": None, "HTTPS": None}` mean the same as plain type names.
An HTTP pair can also select [saved levels](#filter-by-saved-http-level)
with a private collection and an explicit judge. Other types require `None`.

For the CLI, put one entry per line in a private local ASCII file.
Use `--input-file` (`-i`) alongside the collection arguments above or
`--file` for Fresh JSON. On `find --file` or `grab --file`, the original
`--data addresses.txt` spelling works in place of `-i addresses.txt`.
Use `-i -` or `--data -` to read redirected ASCII input through EOF.
Interactive input is refused. In collection mode use `--data DIR -i FILE`
or `--workbench-data DIR --data FILE`. The latter keeps the original
ProxyBroker address argument in `find` and also works with `grab` and
`serve`. Keep the collection, profile, revisions and confirmation unchanged.

```sh
python -m proxy_workbench proxybroker find "$@" -i addresses.txt --limit 10
python -m proxy_workbench proxybroker find --file my-fresh.json --data addresses.txt --types HTTP
python -m proxy_workbench proxybroker grab --file my-fresh.json -i addresses.txt
python -m proxy_workbench proxybroker run "$@" -i addresses.txt examples/proxybroker/queue_app.py
```

- A bare `host:port` or pair matches any saved scheme at that address.
  A canonical URI such as `https://owned.invalid:8443` also requires the
  same scheme. Use `[2001:db8::1]:1080` in text or `("2001:db8::1", 1080)`
  in Python. Use lowercase names and the spelling from your results.
- Use at most 1,000 entries. Files and inline text are limited to 2 MiB.
  A malformed entry, blank line or login rejects the full list. The file
  must be regular and cannot be a symbolic link.
- Saved result order applies unless you sort by latency. Repeated entries
  have no effect. Keep the same set of entries when resuming a page.
- `run -i` and `local_proxybroker(data=...)` apply the selection before
  the script starts. The script can narrow the queue further on each call.
  This filter only affects the adapter. Run trusted scripts only.

### Read a two-column IPv4 list

If your old script reads a list with separate IPv4 and port columns,
keep the file and pass it to `find(data=...)` or `grab(data=...)`.
Use an open file in Python or `-i` on the command line.

```python
with open("owned.csv", encoding="ascii") as addresses:
    await broker.find(types=["HTTP", "HTTPS"], data=addresses)
```

```sh
python -m proxy_workbench proxybroker find --file fresh.json --data owned.csv --types HTTP HTTPS
python -m proxy_workbench proxybroker run "$@" -i owned.csv examples/proxybroker/queue_app.py
```

For example, `192.0.2.1,8080` and `192.0.2.1 8080` select the same
saved results as `192.0.2.1:8080`. Use spaces, tabs, a comma or a
semicolon between fields. A comma or semicolon can be followed by spaces
or tabs. The port must have 2–5 digits, no leading zero and a maximum
value of 65535. Use the usual `host:port` form for a single-digit port,
a hostname or a bracketed IPv6 address.

Use plain rows without headers, quotes, comments, credentials or extra
columns. One malformed row rejects the whole list, even with `--limit 1`.
The same rules apply to inline text, redirected input and
[local provider files](#select-from-several-local-provider-lists)
with their usual `.txt` or `.list` extension.

### Reuse a saved text report

Use your own 0.3.2 default text output or a Workbench `--legacy-output`
text file with `-i`, `--data` in file mode or Python `data=`. For example,
save a selection today and look up the same addresses in a later Fresh
download.

```sh
python -m proxy_workbench proxybroker grab --file today.json -c DE --legacy-output -o saved.txt
python -m proxy_workbench proxybroker find --file later.json --data saved.txt --types HTTPS
```

Each line selects just the **host and port**. As with a bare address, any
saved scheme at that address can match. The current source supplies the
country, latency, freshness and protocol evidence. Pass `-c DE` again to
require Germany in the new results. To keep the exact URI scheme when
reusing a selection, save it with `-f text` instead.

Use whole lines such as `<Proxy DE 0.10s [HTTP: High, HTTPS] 192.0.2.1:8080>`
or `<Proxy -- 0.00s [] 192.0.2.2:8080>`. The brackets may contain
`HTTP`, `HTTPS`, `SOCKS4`, `SOCKS5`, `SOCKS5H`, `CONNECT:80` or `CONNECT:25`
once each, separated by a comma and a space. HTTP can appear as
`HTTP: High`, `HTTP: Anonymous` or `HTTP: Transparent`. These labels
describe the old report only. They add no protocols to `--types` and
cannot satisfy [a level filter](#filter-by-saved-http-level).
Unknown or repeated labels, log prefixes, login details and trailing
text reject the entire list. The same address list limits apply.

### Reuse a saved JSON report

Use a saved `find` or `grab` JSON array or a single page as an address
filter. Keep your current Fresh file or private collection as the source.

| Saved format | What must match in the current results |
| --- | --- |
| Workbench queue from `-f json` or `--json` | Scheme, host and port. An HTTP endpoint stays HTTP even if it previously passed an HTTPS tunnel check. |
| ProxyBroker 0.3.2 JSON or `--legacy-output -f json` | Host and port across all saved schemes. |

A [page](#resume-a-saved-queue) selects only the entries in `items`.
The reader checks the format of `next_cursor` and never follows it. To
resume the original selection, use `--cursor` with its original filters.

```sh
python -m proxy_workbench proxybroker find --file today.json --page-size 10 -o first.json
python -m proxy_workbench proxybroker grab --file later.json -i first.json
python -m proxy_workbench proxybroker grab --file today.json --legacy-output -f json -o saved.json
python -m proxy_workbench proxybroker find --file later.json --data saved.json --types HTTPS
python -m proxy_workbench proxybroker grab --file later.json -i - < saved.json
```

In collection mode use `-i saved.json`. The same filter works on `run -i`
and in the script's `find --data`. Both Python imports accept a decoded
array or page, inline JSON text or an open stream.

```python
import json
from pathlib import Path

records = json.loads(Path("saved.json").read_text(encoding="ascii"))
await broker.find(data=records, countries=["DE"])
```

The current source supplies freshness, country, latency and all protocol
evidence. A saved report can be older than the current results. An empty
array or empty page selects nothing.

Keep a single record format throughout each report. Both formats include
`host`, integer `port` and `avg_resp_time`. Workbench adds `scheme`, `country`,
`checked_at`, `valid_until` and optionally a `types` object. The legacy format
adds `geo`, a `types` array and `error_rate`. Extra fields, malformed records,
login details and duplicate JSON keys in the input text reject the whole
report. The limits are 1,000 entries per array, 100 per page and 2 MiB of text.

### Select from several local provider lists

Use `--provider` or `--providers` with one or more local `.txt` or
`.list` paths. You can repeat either option before or after `find`, `grab` or `serve`.
Use one text entry per line in these files. Supply up to 16 regular files,
with at most 2 MiB and 1,000 entries **combined**. One invalid file rejects
the request. Empty files contribute no addresses.

The union of the lists filters the Fresh file or private collection.
An additional `-i` list or Python `data=` filter narrows that union.
The adapter preserves result order and applies the limit after filtering.
Keep the same combined set when resuming a page.

Both Python imports accept `providers=[path1, path2]` at construction.
The broker reads these lists once. Construct a new broker to reload them.
In a temporary import the launch selection still applies to every call.

```python
broker = Broker(queue, file="fresh.json", providers=["west.txt", "east.list"])
await broker.grab(countries=["DE"], limit=5)
```

## Select by recorded latency

For example, to take the five fastest fresh results at or below 250 ms,
reuse the collection arguments above or select a Fresh JSON file.

```sh
python -m proxy_workbench proxybroker find "$@" --max-latency-ms 250 --sort latency --limit 5 --json
python -m proxy_workbench proxybroker grab --file my-fresh.json --max-latency-ms 250 --sort latency --limit 5
python -m proxy_workbench proxybroker run "$@" --max-latency-ms 250 --sort latency examples/proxybroker/queue_app.py
```

- `--max-latency-ms` (also `--max-latency`) accepts a positive finite number
  of **milliseconds**. A missing or invalid timing in the database, or
  `null` in a Fresh export, means unknown. A maximum excludes unknowns.
- `--sort latency` (also `--sort speed`) orders the selected snapshot
  from fastest to slowest, with unknowns last. Ties keep their original
  order. The first eligible occurrence of each URI wins before sorting.
  The limit or page size applies after sorting.
- The output field `avg_resp_time` uses **seconds**. A saved 125 ms becomes
  `0.125`. Unknown timings remain `None` in Python and `null` in JSON.

Both Python imports accept
`await broker.find(max_latency_ms=250, sort='latency', limit=5)` and the
same keywords on `grab`. Pass `max_latency_ms` and `sort` to
`local_proxybroker()` or the two CLI options to `run` to apply them to
all calls in an existing script. A call can tighten the launch maximum
but cannot add a row that was excluded at launch.

## Prepare the input

To use an existing file instead, choose `--file` alone as the source.
In Workbench **Results → Fresh**, filter the table to the personal endpoints
you are authorized to use. Download the current results as JSON without
the optional exit-region fields. Keep this file private. The adapter accepts
the six-field array produced by `exportsvc.render_current_results(rows, "json")`.
For example, one record could look like this:

```json
[
  {
    "proxy": "https://owned.invalid:8443",
    "country": "DE",
    "checked_at": 1800000000,
    "valid_until": 1800000600,
    "latency_ms": 125,
    "min_target_reliability": 1
  }
]
```

The example is synthetic and its timestamps are illustrative. Use a current
export from a trusted source. The file format cannot prove ownership, detect
fabricated timestamps or establish that a previous check is still valid on
a different network. A plain URI list lacks the required measurements.

## Run an existing script

Review the script and its imports first. Run only your own trusted Python
code. The launcher gives the script ordinary Python permissions, including
access to your files and network. The adapter only reads local results.
Any requests, subprocesses or logging in your script remain your responsibility.

From the repository root, try the [queue example](../../examples/proxybroker/queue_app.py).
It prints the host, port and country for up to ten matching HTTP or HTTPS
records in DE or NL. It makes no connections. An empty selection prints nothing.
The example checks for the temporary module before importing, so starting
it directly cannot accidentally launch a separately installed collector.

```sh
python -m proxy_workbench proxybroker run --file my-fresh.json --confirm-owner examples/proxybroker/queue_app.py
```

Replace the example path with your local `.py` file. Put any arguments for
that script after its name. Place all Workbench options before the name.
The launcher supplies an event loop when needed for older scripts that
call `asyncio.gather(...)` at module level and then use
`asyncio.get_event_loop().run_until_complete(...)`, including on Python 3.14.
The entry script can keep `asyncio.Queue(loop=loop)` and
`asyncio.gather(..., loop=loop)` when the argument names its current open
loop. The launcher adapts `import asyncio` and `from asyncio import Queue, gather`
in that script. It leaves the host and imported helper modules on standard
asyncio. Remove these obsolete arguments from helpers and from programs
using `local_proxybroker` directly.

`--confirm-owner` confirms you have permission to use **every** endpoint in
the export or selected collection. The launcher validates the source before
starting the script. It pins the rows already fresh at launch and checks
expiry again on delivery. For a database, each queue call also rechecks
admission and drops any records that are no longer approved. Start a new
run to include newly added or rechecked endpoints.

A Python host can also enable the same import for a single block.
Enter it before importing your application or any of its queue helpers.

```python
import asyncio
from proxy_workbench.proxybroker import local_proxybroker

with local_proxybroker(file="my-fresh.json", confirm_owner=True):
    from my_queue_app import main
    asyncio.run(main())
```

Use a dedicated process. All threads see the temporary module name.
An already imported `proxybroker` or nested session causes `module_in_use`.
The name is released on exit, including when a script raises. Installed
packages and system settings stay unchanged. Finish all consumers inside
the block. Cached broker references cannot read a later session's data.

The temporary module exports `Broker`, `Proxy`, `PersonalLease` and `BrokerError`.
Its `__version__` is the Workbench version. Queue sessions also provide
`ProxyPool` and `NoProxyError`.
The [ProxyBroker API](https://proxybroker.readthedocs.io/en/latest/api.html)
import paths `from proxybroker.api import Broker` and
`from proxybroker.proxy import Proxy` also work within the block.
For a file or collection, use the following queue operations.

- Pass an empty, dedicated `asyncio.Queue` to `Broker(queue)`. Omitting the
  queue creates an unbounded one available as `broker.queue`. An explicit
  `loop=` must be the same loop that runs the producer.
- Both imports accept wrappers forwarding the original constructor defaults
  in order, as in `Broker(queue, 8, 200, 3, None, None, False, loop)`, or by
  keyword. Only `timeout=8`, `max_conn=200`, `max_tries=3`, `judges=None`,
  `providers=None` or [local lists](#select-from-several-local-provider-lists),
  and `verify_ssl=False` are accepted for all saved results.
  A private collection also supports [`judges=[judge_url]`](#select-a-saved-judge)
  and [`verify_ssl=True`](#require-verified-service-certificates).
  The deprecated integer spellings `max_concurrent_conn=200` and
  `attempts_conn=3` work with those same defaults for files and collections.
  A nondefault value in either spelling fails. These configure no requests
  and change no certificate policy.
- Use `await broker.find(types=['HTTP', 'HTTPS'], countries=['DE'], limit=10)`
  or `await broker.grab(countries=['NL'], limit=5)`. Either accepts all three
  filters by keyword. Positional calls can use
  `find(types, data, countries, False, strict, None, limit)` and
  `grab(countries, limit)`. Use an [address list](#filter-by-an-existing-address-list)
  or `None` for `data`. With `strict=False`, the default is scheme filtering.
  The launcher can [match any verified protocol](#match-any-verified-protocol-in-an-existing-script)
  instead. Use `strict=True` to [require all requested protocols](#require-verified-protocols).
- Read through the final `None` and await the producer to catch errors.
  You can then [look up a result by address](#look-up-a-queued-result-by-address).
  Calling `broker.stop()` on the producer loop withdraws pending results
  from an active queue and leaves one `None` per consumer. Already consumed items
  remain with the application. Check `checked_at <= time.time() < valid_until`
  just before use.
- Disabled defaults such as `data=None`, `post=False`, `strict=False` and
  `dnsbl=None` are accepted. With a private collection, `find` also accepts
  [`post=True`](#filter-by-a-saved-post), [saved DNSBL zones](#filter-by-saved-dnsbl-answers) and
  [HTTP level tuples](#filter-by-saved-http-level). Network providers, extra
  checks, network tuning and `serve` are refused in these sessions.
  For paging use the direct Workbench import below. For `serve`, the Python
  host must [select a running personal listener](#serve-an-existing-personal-port).

### Share a queue with ProxyPool

Run the [pool example](../../examples/proxybroker/pool_app.py) to print
one local URI per available client scheme. It sends no requests.

```sh
python -m proxy_workbench proxybroker run --file fresh.json --confirm-owner examples/proxybroker/pool_app.py
```

In an existing script, keep `from proxybroker import Broker, ProxyPool`
or `from proxybroker.server import ProxyPool`. Import `NoProxyError`
from `proxybroker.errors` to handle exhaustion. For the direct import,
all three names are in `proxy_workbench.integrations.proxybroker.queue`.

```python
import asyncio
from proxybroker import Broker, ProxyPool
from proxybroker.errors import NoProxyError

async def use(pool, scheme):
    try:
        proxy = await pool.get(scheme=scheme)
    except NoProxyError:
        return
    try:
        print(proxy.uri)
    finally:
        pool.put(proxy)

async def main():
    queue = asyncio.Queue(maxsize=1)
    broker = Broker(queue)
    pool = ProxyPool(queue)
    await asyncio.gather(broker.find(types=['HTTP', 'HTTPS'], limit=10),
                         use(pool, 'http'), use(pool, 'https'))
    await queue.join()

asyncio.run(main())
```

- Use one dedicated queue, one pool and one `find` or `grab` call. Keep
  `consumers=1` even with several clients. By default, the first `get` collects up to
  1,000 results through the final `None` and acknowledges the queue.
  Start the producer and clients together when the queue has a size limit.
  Always await the producer to catch a failed selection.
- `get` accepts `http` or `https` and checks `proxy.schemes` and expiry.
  When no fresh matching item is free it raises `NoProxyError` immediately.
  Returning a borrowed item can make it available again. Return that exact
  object once. Copies, unrelated objects and duplicate returns are refused.
- The default `ProxyPool(queue, min_req_proxy=5, max_error_rate=0.5,
  max_resp_time=8)` checks the saved statistics on reuse, including
  candidates set aside for another scheme. At the request minimum, a higher
  error rate, a longer response time in seconds or missing timing excludes
  the result. Fresh files lack request counts, so the thresholds apply only
  to collection results with recorded counts. Returned results take priority,
  with lower measured error rate and latency first and unknown values last.
  The pool never updates measurements or connects to an endpoint.
- Admission, membership and policy checks occur during selection. The pool
  rechecks the timestamps on each handoff. To refresh membership or access,
  start a new selection with a new pool. A temporary pool ends with its import.

### Use the first result before the queue is complete

**Since 3.3.0.** Place `ProxyPool` in an `async with`
block for early delivery from a local queue. A consumer can borrow
a fresh HTTP result while another is still waiting for HTTPS.
See [stream_app.py](../../examples/proxybroker/stream_app.py). Run it
with a [private collection](#read-a-private-collection-directly) or
a previously saved file.

```sh
python -m proxy_workbench proxybroker run --file fresh.json --confirm-owner examples/proxybroker/stream_app.py
```

Use the `show` function from that example with either Python import.
With the native Workbench import also pass `file=...` or your approved
collection when constructing `Broker`.

```python
queue = asyncio.Queue(1)
broker = Broker(queue)
async with ProxyPool(queue) as pool:
    async with asyncio.TaskGroup() as group:
        group.create_task(broker.find(types=['HTTP', 'HTTPS']))
        group.create_task(show(pool, 'http'))
        group.create_task(show(pool, 'https'))
    await queue.join()
```

The scoped reader acknowledges each queue item once, including the end
marker. Keep the producer and every consumer inside the block. The pool
owns the reader only. The inner task group waits for the producer even
if all clients have finished. It also cancels the other tasks if a client
or the producer raises an error. On exit, the reader stops and the pool
closes. Create a new pool for the next selection.

- One end marker and the 1,000-result limit apply across the entire
  selection. Client count and returns do not change that limit.
- Until the end marker arrives, `get` waits for a matching result or a
  return. After the marker, it can still lend a fresh matching item.
  Otherwise it raises `NoProxyError`.
- A later batch can fail after early delivery. Check the producer result
  before treating a selection as complete. To wait for the full selection
  before borrowing, keep the ordinary `ProxyPool(queue)` call above.
- The [streaming collection limits](#stream-a-collection-to-several-consumers)
  still apply. File validation and a requested global sort happen before
  the first delivery. Neither mode performs a new check.

[The queue tests](../../tests/integrations/proxybroker/test_poolstream190.py) hold back the second
result until the first has been borrowed and returned. They also cover
a late error, cancellation, expiry and an invalid queue.

## Keep a command wrapper or queue writer

For scripts importing `proxybroker.cli`, choose a Fresh file or private
collection in [the launcher](#run-an-existing-script). For example, save
this wrapper as `report.py` or use an existing wrapper with the same call.

```python
from proxybroker.cli import cli

cli()
```

Place the original command after the script name. With the
[collection arguments](#read-a-private-collection-directly) in `"$@"`,
the last command requires both saved HTTP and HTTPS evidence.

```sh
python -m proxy_workbench proxybroker run --file fresh.json --confirm-owner report.py grab -c DE NL -l 10 -f json
python -m proxy_workbench proxybroker run "$@" -i allowed.txt report.py find --types HTTP HTTPS -s --data wanted.txt -o selected.json -f JSON
```

- `cli()` reads the script arguments. `cli(['grab', '-c', 'DE'])` accepts
  an explicit list. Call it outside a running asyncio loop. It returns
  `None` on success and leaves the host's idle loop available.
- `find` requires `--types`. Its `--data` takes a local address list or
  redirected input with `-`, including when the launcher uses a collection.
  Only entries in both lists above can qualify. Each call uses the same
  pinned source and [queue order](#stream-a-collection-to-several-consumers)
  as the script's Broker. A wrapper cannot replace the launch source.
- Both commands support `-c`, `-l`, `-o`, `-f default`, `-f json` and
  `--show-stats`. The [0.3.2 output](#keep-proxybroker-032-output) applies
  automatically. Stats go to stderr. A named output receives the complete
  result in a [new private file](#save-a-queue-to-a-new-file).
  Invalid selections raise `BrokerError` before publication. Uncaught
  broker errors give launcher exit code 2. This wrapper supports only
  saved `find` and `grab` commands.

Inside an async script, use the original `handle` call to write a queue.

```python
import asyncio
import sys
from proxybroker import Broker
from proxybroker.cli import handle

async def main():
    queue = asyncio.Queue(maxsize=1)
    broker = Broker(queue)
    await asyncio.gather(broker.grab(limit=10), handle(queue, sys.stdout, 'json'))
    await queue.join()

asyncio.run(main())
```

Use one dedicated queue and pass stdout, `io.StringIO` or an open regular
text file you control. Choose `None`, `'default'` or `'json'`. The writer
acknowledges each item, waits for the first `None`, rechecks expiry and
writes once. It leaves the stream open. The script controls permissions
and any earlier truncation of an open file. Always await the producer
to distinguish a stopped or failed call from a complete selection.

### Reuse argument groups in your own parser

If your wrapper already owns its commands, add individual 0.3.2 groups
inside the temporary import. For example, save this as `my_export.py`.
It adds country selection and output options to a single command and
defaults to ten saved records.

```python
import argparse
import asyncio
from proxybroker import Broker
from proxybroker.cli import (
    add_broker_args, add_grab_args, add_limit_arg, add_outfile_arg,
    add_format_arg, add_show_stats_arg, add_help_arg, handle,
)

parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
options = parser.add_argument_group('My export')
add_broker_args(options)
add_grab_args(options)
add_limit_arg(options, _def=10, _help='Maximum records in this report')
add_outfile_arg(options)
add_format_arg(options)
add_show_stats_arg(options)
add_help_arg(options)
args = parser.parse_args()

async def main():
    broker = Broker(timeout=args.timeout, max_conn=args.max_conn,
                    max_tries=args.max_tries, providers=args.providers,
                    judges=args.judges, verify_ssl=args.verify_ssl)
    await broker.grab(countries=args.countries, limit=args.limit)
    await handle(broker.queue, args.outfile, args.format)
    if args.show_stats:
        broker.show_stats()

asyncio.run(main())
```

```sh
python -m proxy_workbench proxybroker run --file fresh.json --confirm-owner my_export.py -c DE NL -f JSON -o report.json --show-stats
```

The new private file contains the JSON array. The wrapper prints the
selected count to stdout. Pass `-o -` or omit `-o` for the report on
stdout and omit `--show-stats` if another program reads that stream.
Use a new output name for each run.

- Keep `allow_abbrev=False` on your parser and subparsers. Use `add_help=False`
  when calling `add_help_arg`. Your parser handles unknown options, missing
  values and usage messages. The wrapper decides how to use `log` and
  `show_stats`.
- For `find`, also call `add_find_args(options)` before parsing. It requires
  `--types` and supplies `types`, `anon_lvl`, `data`, `dnsbl`, `post` and
  `strict`. Pass these filters to `Broker.find` as in the
  [custom report example](#write-a-custom-queue-report). Use `add_grab_args`
  for `countries` in either mode.
- `--data` reads a bounded snapshot when the option is parsed. Pass
  `args.outfile` to `handle` or `outformat` in that same import to publish
  a new file. Building the parser or closing a buffer publishes nothing.
- Repeat `--provider` for local list files and `--judge` for exact saved
  judge URLs in a private collection. The offline broker accepts only
  `--timeout 8`, `--max-conn 200` and `--max-tries 3`. Set mandatory
  restrictions on the launcher.
- `add_serve_args` lets a separate subparser read local configuration
  fields such as `host`, `port` and `srv_max_tries`. Only `127.0.0.1` is
  accepted. The broker and server groups each define `--max-tries`, so
  keep them on separate parsers. Saved-result scripts cannot start a server.

### Write a custom queue report

Use `create_parser().parse_args()` inside a trusted script to keep the
0.3.2 command options while choosing your own columns. For example, save
this script as `columns.py` to write just the country and protocol names.

```python
import asyncio
import json
from proxybroker import Broker
from proxybroker.cli import create_parser, outformat

args = create_parser().parse_args()

async def main():
    queue = asyncio.Queue()
    broker = Broker(queue, providers=args.providers, judges=args.judges,
                    verify_ssl=args.verify_ssl)
    filters = dict(countries=args.countries, limit=args.limit)
    if args.command == 'find':
        types = list(args.types)
        if args.anon_lvl:
            types.remove("HTTP")
            types.append(("HTTP", args.anon_lvl))
        await broker.find(types=types, data=args.data, strict=args.strict,
                          post=args.post, dnsbl=args.dnsbl, **filters)
    else:
        await broker.grab(**filters)
    with outformat(args.outfile, args.format):
        first = True
        while True:
            item = await queue.get()
            queue.task_done()
            if item is None:
                break
            fields = [item.geo.code, sorted(item.types)]
            if args.format == 'json':
                args.outfile.write(('' if first else ',\n') + json.dumps(fields))
            else:
                print(*fields, file=args.outfile)
            first = False

asyncio.run(main())
```

```sh
python -m proxy_workbench proxybroker run --file fresh.json --confirm-owner columns.py find --types HTTP HTTPS --data - -f json -o columns.json < wanted.txt
python -m proxy_workbench proxybroker run --file fresh.json --confirm-owner columns.py grab -c DE NL
```

- Parse before starting the loop. Pass a list to `parse_args` to supply the
  arguments yourself. The parser supports the same saved `find` and `grab`
  options as `cli()`. The script decides how to use the options, including
  stats and logging. Put mandatory restrictions on the launcher.
- For `find`, `args.data` is `None` or an `io.StringIO` snapshot of the
  validated address list. A pipe must reach EOF. The usual 2 MiB and
  1,000-entry limits apply. An empty pipe selects nothing.
- `outformat` supplies the opening and closing JSON brackets. Write your
  own separators and rows. For default text it supplies no framing.
  Stdout and caller-owned streams receive writes immediately and stay
  open. An exception can leave a partial report on those streams.
- With `-o FILE`, pass `args.outfile` to `outformat` or `handle` once.
  Workbench buffers the report in memory and publishes a new private
  file when that writer finishes successfully. Parsing the arguments
  or closing the buffer alone creates no file. An exception or cancellation
  escaping the writer discards the buffer. Existing files remain untouched.
  The example awaits the producer first on an unbounded queue so producer
  errors surface before writing. With concurrent consumers, a stop or
  failure can also send `None`. Check producer completion before leaving
  the writer if your report requires the whole selection.

## Read a legacy queue report

The [original queue examples](https://proxybroker.readthedocs.io/en/latest/examples.html)
use a producer and a consumer that stops at `None`. Older consumers also
read [Proxy fields](https://proxybroker.readthedocs.io/en/latest/api.html#proxy)
and [request statistics](https://github.com/constverum/ProxyBroker/blob/master/proxybroker/proxy.py).
Save this example as `report.py`. Use the [private collection arguments](#read-a-private-collection-directly)
with `python -m proxy_workbench proxybroker run "$@" report.py`.
Replace the sample addresses with your own. The example only prints local results.

```python
import asyncio
from proxybroker import Broker

async def report(queue):
    while True:
        item = await queue.get()
        if item is None:
            return
        if item.is_working and item.error_rate is not None and item.error_rate <= 0.25:
            print(item.host, item.port, item.geo.name, item.priority)

queue = asyncio.Queue()
broker = Broker(queue)
addresses = {("192.0.2.1", "8080", ("HTTP", "HTTPS")), ("192.0.2.2", 8080, ("HTTP",))}
loop = asyncio.get_event_loop()
loop.run_until_complete(asyncio.gather(
    broker.find(types=["HTTPS"], data=addresses, strict=True, countries=["DE"], limit=10),
    report(queue)))
loop.run_until_complete(asyncio.gather(broker.grab(countries=["NL"], limit=5), report(queue)))
```

A `(host, port, types)` triple follows the [original address tuple](https://proxybroker.readthedocs.io/en/latest/api.html#proxybroker.providers.Provider.proxies)
format. Supply one to four plain type names in a tuple, list or set.
Each triple narrows one address. By default the stored URI scheme must
match one of its types. With `strict=True`, a single triple for that address
must include all requested types, and the same saved result must prove
them. The HTTPS call above can select an `http://` endpoint with a verified
tunnel. Hints alone cannot establish protocol support. An untyped pair
for the same address still selects any scheme. An invalid hint rejects the
whole input. No provider connection is involved.

Both imports expose these fields on queue items.

| Field | Local meaning |
|---|---|
| `geo.code`, `geo.name` | Endpoint country code and its English name from the Workbench country list. An unknown name is `None`. |
| `geo.region_code`, `geo.region_name`, `geo.city_name` | All three return `None`. Unpacking `geo` still gives two country fields. |
| `avgRespTime` | Legacy alias for `avg_resp_time` in seconds, or `None` if missing. |
| `schemes` | HTTP client scheme names inferred from `types` as in 0.3.2. SOCKS5 maps to both HTTP and HTTPS. This mapping adds no measured protocols. Read `scheme` for the endpoint URI. |
| `is_working` | True only for a saved successful transfer still within its validity window. Fresh JSON lacks this evidence and returns False. No network test or new permission check occurs. |
| `stat` | A copy with `requests` and an `errors` counter. All failed attempts share the key `failed`. |
| `error_rate` | Failed attempts divided by total attempts for the selected measurement, rounded to two decimals. |
| `priority` | The pair `(error_rate, avg_resp_time)`. Check for missing values before sorting. |
| `get_log()` | A tuple of timed attempts in recorded order. Each entry contains the uppercase endpoint scheme, `passed` or `failed`, and elapsed seconds. Target names, raw messages and credentials stay private. |

Fresh JSON has only the minimum reliability across targets. It cannot
supply an overall failure rate. For that source and for private rows with missing or inconsistent
counts, `stat` and `error_rate` are `None` and `get_log()` returns `()`.
The example skips these items. Older collection results with counts alone
can still supply a rate. Untimed attempts contribute to counts only.
The CLI and `as_json()` use the Workbench schema unless you select
[legacy output](#keep-proxybroker-032-output). The original network
methods, mutable statistics and full negotiation logs are unavailable.

## Python migration

Replace the import with `from proxy_workbench.proxybroker import Broker`
and pass one source when constructing the broker. Keep the queue consumer
and run it concurrently with the producer.

```python
import asyncio
from proxy_workbench.proxybroker import Broker

async def consume(queue):
    while True:
        proxy = await queue.get()
        try:
            if proxy is None:
                return
            print(proxy.host, proxy.port, proxy.geo.code, proxy.types)
        finally:
            queue.task_done()

async def main():
    queue = asyncio.Queue(maxsize=10)
    broker = Broker(queue, file="my-fresh.json")
    await asyncio.gather(
        broker.find(types=["HTTP", "HTTPS"], countries=["DE", "NL"], limit=10),
        consume(queue),
    )

asyncio.run(main())
```

For a database, replace the `broker =` line in `main()` with the following
selection, using your own IDs and revisions.

```python
from proxy_workbench.proxybroker import PrivateCollection

source = PrivateCollection(data="./data", collection="col-owner", collection_revision=3,
                           profile="owned", profile_revision=2)
broker = Broker(queue, source=source, confirm_owner=True)
```

The same `source=` and `confirm_owner=True` arguments work with
`local_proxybroker()` in place of the file arguments. Choose only one of
`file`, `source` and the listener's `app`.

The direct `Broker` import rereads the file or database on each call.
By default, a successful call sends zero or more immutable `Proxy` objects followed by `None`. Invalid input
signals completion and raises `BrokerError` on the producer. Keep draining a
bounded queue through its sentinel. Use one producer per queue at a time.

`str(proxy)` is a canonical URI, including brackets for IPv6.
`proxy.avg_resp_time` is the recorded latency in seconds, or `None` if
unavailable. By default, `proxy.types` maps the stored scheme to `None` because no
anonymity level is known. `proxy.geo.code` is the endpoint country or
`None`. It does not certify the exit country. By default, `proxy.as_json()` returns
a dictionary with host, port, scheme, country, avg_resp_time, checked_at
and valid_until. Recheck the deadline before using an item held in a queue.

### Look up a queued result by address

Both Python imports expose `broker.unique_proxies` after a successful
`find` or `grab`. For example, after the queue consumer and producer finish,
look up the first record for an address using its host and integer port.

```python
record = broker.unique_proxies.get(("192.0.2.1", 8080))
if record is not None:
    print(record.geo.code, sorted(record.types))
```

Each read returns a new dictionary of still-fresh results delivered by
the latest call or page. The broker keeps up to 1,000 entries. If several
schemes share a host and port, the first delivered record wins. Its expiry
removes the address from subsequent reads. The queue still delivers each
selected URI separately and `show_stats()` counts all delivered rows.
Protocol evidence stays with its own record.

The dictionary is empty while a selection runs, after failure or cancellation
and after the temporary import closes. A copy you already hold can outlive
the selection. Keep it private and recheck validity before use.

## Stream a collection to several consumers

For ordinary Python `find` and `grab` calls, both imports read the selected
collection in groups of up to 64 eligible addresses in URI order. Within
each group the longest validity comes first, with ties by URI. Filters
apply before the queue limit (up to 1,000 matches across all groups).
A matching address in a later group can have a longer lifetime than the
first item. To get global ordering use [pages](#resume-a-saved-queue) or
[sort by latency](#select-by-recorded-latency). Those options and
`outfile` need a complete selection before the first item. Fresh files
still undergo full validation before delivery.

A full queue pauses delivery and the next database read. The reader keeps
a read-only SQLite snapshot open for the call, or for the whole temporary
import with `run` or `local_proxybroker`. Keep that scope short so SQLite
can reclaim its write-ahead log. Before each group the adapter checks
current approval again. A new measurement cannot enter the pinned set.
An item already selected for the group can expire while waiting. Check
its deadline at use. An error in a later group can follow earlier output.

To share one queue, set `consumers` on either broker and start that many
readers. The default is 1. Each result goes to one reader and each reader
gets one `None`. Use 1–100 readers. A bounded queue needs at least one slot
per reader so all end markers fit even if every reader has stopped.
For example, reuse `source` and `consume` from the Python example above.

```python
async def share(source):
    queue = asyncio.Queue(maxsize=2)
    broker = Broker(queue, source=source, confirm_owner=True, consumers=2)
    async with asyncio.TaskGroup() as group:
        group.create_task(broker.grab(["DE"], 100))
        group.create_task(consume(queue))
        group.create_task(consume(queue))
    await queue.join()
```

Call `queue.task_done()` for every retrieved item, including `None`.
Use a dedicated empty queue. A concurrent call on the same broker raises
`queue_busy` and leaves the first producer alone. To end an active call,
use `broker.stop()` on its event loop and await the producer. Cancelling
the running producer instead raises `asyncio.CancelledError` after cleanup.
Both withdraw unclaimed rows and leave the outstanding end markers.
Drain those markers before `queue.join()` or reuse. If a reader fails and
the task group cancels the other readers, discard the dedicated queue or
drain the remaining markers yourself. The personal listener always has one
consumer.

## CLI

```sh
python -m proxy_workbench.proxybroker find --file my-fresh.json --types HTTP HTTPS --countries DE NL --limit 10
python -m proxy_workbench.proxybroker grab --file my-fresh.json -p SOCKS5H -l 5 --json
```

- By default, `-p / --types` accepts space-separated `HTTP`, `HTTPS`, `SOCKS5` and
  `SOCKS5H`. Filtering is case-insensitive and uses the endpoint scheme.
  HTTPS denotes TLS to the proxy. The scheme alone proves neither CONNECT
  support nor remote DNS behavior. Use [`-s / --strict`](#require-verified-protocols)
  for protocol checks in a private collection. Use
  [`--verify-ssl / -ssl`](#require-verified-service-certificates) to require
  verified service certificates in the same checks.
- `-c / --countries` accepts space-separated two-letter endpoint country
  codes. Omit a filter to include all matching rows.
- `-l / --limit` defaults to 0 for all eligible results. The first eligible
  occurrence of each canonical URI wins, in file or collection snapshot order.
- Output defaults to one URI per line. `--json` or `--format json` returns
  a JSON array. Empty results are successful. Invalid requests exit with
  code 2 and a fixed JSON error on stderr.

## Inspect a local selection

Use [ProxyBroker's `--show-stats` option](https://github.com/constverum/ProxyBroker/blob/master/proxybroker/cli.py)
before or after `find` or `grab` to count results after filters, limits and paging.
The CLI writes one JSON summary to stderr on success. Stdout or the
output file still contains only the requested results.

For diagnostics, pass `--log LEVEL` once before or after either command.
`INFO` reports how many records were selected. `DEBUG` and `NOTSET` also
show the source kind. `WARNING` or a bare `--log` reports an empty selection.
`ERROR` and the default `CRITICAL` keep successful calls silent. These logs
contain no addresses, input paths or request data. Failures still use the
fixed JSON error. With logging enabled, read the final stderr line for
`--show-stats`, or omit `--log` for a single JSON document.

```sh
python -m proxy_workbench proxybroker --log DEBUG find "$@" -i addresses.txt --show-stats --json
python -m proxy_workbench proxybroker grab --file my-fresh.json --limit 5 --show-stats
```

In Python, call `broker.show_stats()` after awaiting the producer. It
prints the count as JSON on stdout. `broker.show_stats(verbose=True)`
or the older `broker.show_stats(full=True)` prints the same fields as the CLI.

```json
{"by_country": {"DE": 2}, "by_scheme": {"http": 2}, "selected": 2, "with_latency": 1}
```

Python counts rows delivered to the queue during the latest completed
call. Expiry during delivery can reduce the count compared with a saved
file. Before completion or after a failed selection, `show_stats()` raises
`BrokerError("stats_unavailable")`. Country uses stored metadata or
`unknown`. Scheme uses the endpoint URI even in strict mode. The counts
contain no addresses, connection logs or claims of new checks.

## Save a queue to a new file

Use `-o FILE` or `--outfile FILE` with `find` or `grab`. Choose a new name in
an existing private local directory you control. The CLI writes the whole
selection atomically and leaves stdout empty. Omit the option or use
`-o -` to print instead.

```sh
python -m proxy_workbench proxybroker find "$@" -p HTTP -f txt -o addresses.txt
python -m proxy_workbench proxybroker grab --file my-fresh.json --format json --outfile matches.json
python -m proxy_workbench proxybroker find "$@" --page-size 10 -o first-page.json
```

Choose one format with `-f` or `--format`. CLI names are case-insensitive.
The flag alone selects `default`. The file extension has no effect.

| Format | Contents |
| --- | --- |
| `default` | One canonical URI per line, or a [ProxyBroker display line](#keep-proxybroker-032-output) with `--legacy-output`. |
| `text` | One canonical URI per line, including the scheme. |
| `txt` | One `host:port` per line, with brackets around IPv6 addresses. Different schemes at the same address can produce identical lines. |
| `json` or the flag `--json` | An array of `proxy.as_json()` records, or one [page](#resume-a-saved-queue) including its cursor. |

Use these files with [`-i` address filters](#filter-by-an-existing-address-list).
URI lines and [Workbench queue JSON](#reuse-a-saved-json-report) keep the
scheme restriction. Queue JSON cannot replace a Fresh download for `--file`. Empty selections
produce a zero-byte text file, an empty JSON array or an empty page.

Both Python imports accept `outfile=` on `find` and `grab`. Use a file path
and optionally `format=`. In the earlier Python example, replace the
producer call inside `asyncio.gather` with the following call.

```python
broker.find(types=["HTTP"], limit=10, outfile="matches.json", format="json")
```

The producer saves the selected snapshot before delivering it to the queue.
It reads the selection once and returns the usual cursor for paged calls.
Queue delivery rechecks freshness, so a slow consumer can receive fewer rows.
Stopping the consumer or cancelling the producer cannot retract a file write
already in progress. Recheck validity before use.

Keep the output private. Workbench creates the file with owner-only
permissions on POSIX. On Windows choose a folder with private permissions.
An existing destination, including a symbolic link, gives `output_exists`.
URLs, network paths, paths through symbolic links or `..`, and write failures
give `output_unavailable`. There is no overwrite or append mode. On failure
the CLI prints only the error to stderr. A Python output error leaves a
single `None` on the queue and raises `BrokerError` on the producer.

## Resume a saved queue

Use `--page-size` (1–100) to pause between batches. Each call returns a
JSON object with `items` and `next_cursor`. After processing the entire page,
save the cursor locally. Pass it to either command for the next page.
Stop when `next_cursor` is `null`. Omit `--limit` and use only JSON output.
Choose a new file name for each page when using `--outfile`.

```sh
python -m proxy_workbench proxybroker find --file my-fresh.json -c DE --page-size 10
# Set CURSOR to the returned next_cursor string before resuming.
python -m proxy_workbench proxybroker grab --file my-fresh.json -c DE --page-size 10 --cursor "$CURSOR"
```

In Python, reuse the `consume` function above. The producer still sends
`None` at the end of each page. Its return value is the next cursor or
`None` when the queue is complete.

```python
async def read_page(cursor=None):
    queue = asyncio.Queue(maxsize=10)
    broker = Broker(queue, file="my-fresh.json")
    next_cursor, _ = await asyncio.gather(
        broker.find(countries=["DE"], page_size=10, cursor=cursor),
        consume(queue),
    )
    return next_cursor
```

For both sources, keep the same latency ceiling and sort order. Changing
either invalidates the cursor even if the same rows would still qualify.
For a database, repeat all six collection options and the same filters on
each page. Each request reads the current approved results again. A cursor
is tied to the database, both IDs and revisions, and the complete ordered
snapshot, including the saved counts, timed attempts and evidence of
service certificate verification. Restart a collection page sequence
created before those fields were supported.
A changed timing on another page or a result removed by expiry gives
`invalid_cursor`. Start over without the cursor and handle any repeats.
The cursor cannot authorize a different selection.

For file input, keep the same file bytes, types and countries. Filter order and case can
change, as can the page size. Each call validates the whole export again.
The first page fixes the eligible rows and their order. Later pages skip
expired items, so a final page can be empty. A changed export, different
filters or a damaged cursor produce `invalid_cursor` for otherwise valid
input. Start over without the cursor to use a new export.

The cursor contains a start time, a position and a checksum. It grants no
access and contains no endpoint, path or credentials. If the consumer stops
mid-page, retry with the previous cursor. This can repeat items from that
page. Use a page size of 1 to save progress after each item.

## Admission and limits

For `--file`, use one regular local file, up to 2 MiB and 1,000 records. A malformed
record, duplicate JSON key, extra field, noncanonical URI or embedded
credential rejects the entire file before output. URLs and symbolic links
cannot serve as input. Results need a positive recorded reliability and
`checked_at <= now < valid_until`. Workbench also limits age to 900 seconds
from the observation. Missing or zero reliability, future observations
and expired measurements yield no queue item.

This is a migration subset. Third-party sources, public directory lookup,
network probes, replay of client requests and
unrecognized options are unavailable. The adapter does not replace an
empty personal selection with a public collection.

## Check a serve command before migration

Put the old ProxyBroker 0.3.2 `serve` command after `--`. You can omit
the initial `proxybroker`. This offline check requires no vault or installed
copy of ProxyBroker. It opens no port and runs no part of the command.

```sh
proxy-workbench proxybroker preflight -- proxybroker serve --types HTTP --port 8181
proxy-workbench proxybroker preflight -- serve --types HTTP --lvl High --dnsbl zone.example --post
```

The first report is `pending` until you select an account. The second is
`blocked` because a personal check cannot establish a judge baseline
or clear DNSBL answers. An approved POST cannot establish either of
those measurements. Keep the judge and zone filters on
[saved results](#select-a-saved-judge). A collection result for an address
cannot qualify a personal account using that address.

For an existing command saved in a private text file, use
`proxy-workbench proxybroker preflight --line-stdin < command.txt`.
Supply one line of up to 65,536 characters and 1,024 arguments, with POSIX
quoting. The reader splits words without expanding variables, substitutions
or wildcards. Avoid pasting untrusted commands into your shell. Keep secrets
out of arguments and shell history. Reports omit all supplied values.

To compare the proposed TCP settings with one encrypted file account, close
Desktop and [get its ID and revision](#start-a-personal-port-from-the-cli).
Put all four Workbench options **before** `--`. Use the hidden passphrase
prompt or `--passphrase-stdin` with a private pipe. The latter cannot share
stdin with `--line-stdin` or the proposed address filter `--data -`.

```sh
proxy-workbench proxybroker preflight --workbench-data DATA \
  --account ACCOUNT_ID --revision REVISION --confirm-owner \
  -- serve --types HTTP -s --max-resp-time 0.25 --port 8181
```

Read each `checks` entry for the option, status and local requirement.
A supported setting can still require the account to match. The check uses
the current account revision, freshness, quarantine and account traffic limit.
It compares scheme, country and saved latency when requested. By default it
inspects only the spelling of `--data` and `--provider` paths. To check
membership before startup, [opt in to reading your local files](#check-and-pin-local-filters).

| JSON result | CLI exit | Meaning |
|---|---|---|
| `matched` | 0 | All requested comparisons passed for this account at review time. |
| `pending` | 0 | No known conflict. An account or file check remains. |
| `blocked` | 1 | At least one conflict or missing measurement. Review all blocked options. |
| `error` on stderr | 2 | Invalid input, a stale revision or unavailable vault. No report was issued. |

Every report has `applied: false`. Port availability, the denylist and
provider budget remain startup checks. Workbench selects a port automatically
when you omit `--port`, even if the old client expected 8888. Starting
[`serve`](#start-a-personal-port-from-the-cli) requires a separate command
with a fresh owner confirmation.

In Python, pass a list or tuple of arguments or a single quoted command.
The function returns the same dictionary and raises `BrokerError` on input
or vault errors. To compare one account, supply keyword arguments `data`,
`account`, `revision` and `confirm_owner=True`.

```python
from proxy_workbench.proxybroker import preflight

report = preflight(["serve", "--types", "HTTP", "--post"])
for check in report["checks"]:
    if check["status"] == "blocked":
        print(check["option"], check["detail"])
```

### Require a verified HTTPS check before serving

**Since 3.3.0.** In **My proxies**, check your authenticated
file account against your own HTTPS service. Use a GET that returns 200
with a trusted certificate for that hostname. Close Desktop. Place
`--verify-ssl` or `-ssl` once **before** `serve`. For an account whose
proxy address starts with `http://`, use the following commands.

```sh
proxy-workbench proxybroker preflight --workbench-data DATA \
  --account ACCOUNT_ID --revision REVISION --confirm-owner \
  -- --verify-ssl serve --types HTTP --port 8181
```

Read the `--verify-ssl` entry in `checks`. If the result is `matched`,
copy `preflight_sha256` into the next command as `PLAN_SHA256`. The
confirmation binds the option, port, account revision and encrypted
file snapshot. When using lists or a trusted script, also
[review the files](#check-and-pin-local-filters) before confirming.

```sh
proxy-workbench proxybroker --verify-ssl serve --types HTTP --port 8181 \
  --workbench-data DATA --account ACCOUNT_ID --revision REVISION \
  --confirm-owner --confirm-preflight PLAN_SHA256 --seconds 60
```

The type describes the proxy address. Choose `HTTPS` for `https://`
and `SOCKS5` for `socks5://`. Workbench needs a successful tunnel
setup and a verified response on the service connection. It checks
the requested hostname, certificate verification and successful
GET on that connection. A successful CONNECT response alone cannot
qualify. The encrypted file retains a digest tied to the exact
access, revision, endpoint, service profile and observation. The
digest adds no URL, certificate, login or body to the stored example.

The **latest** check must pass and be fresh. A later unsuccessful
check, an older record without the evidence, an ambiguous timestamp,
a manual service CA, a paired reference or an IPv6 pin cannot supply
this confirmation. Run an ordinary check again if necessary. Only
the standard personal TCP listener is eligible. Keep the DNS override,
PAC and UDP modes separate. The filter makes no extra requests and
does not inspect later traffic. Keep TLS verification on in your
own clients. Other local users may reach the port on a shared host.

For an [existing live listener](#serve-an-existing-personal-port),
use `Broker(queue, app=app, verify_ssl=True)` or set `verify_ssl=True`
on `local_proxybroker` to require the check for every script in that
scope. A script using the constructor default cannot turn the host's
requirement off. A changed or missing measurement ends the handoff
on a subsequent readiness check. The Desktop owner retains the port.

### Require a personal POST check

**Since 3.3.0.** Use this option only for a test endpoint
you operate. **Even an empty POST can change server state.** Before
confirming, make sure that the service accepts an empty POST without
creating a resource, starting a job or making a purchase.

1. In **My proxies**, check exactly one authenticated account from the
   encrypted file with an ordinary HTTPS GET to your test URL. It must
   return HTTP 200 with a verified hostname and certificate. Use the
   default status range or select 200 explicitly. Leave additional body
   rules, references, IPv6 pins and manual service CAs off. Use the
   default HTTPS port and a nonsensitive path without a query string.
   The URL will be visible in command arguments. Close Desktop.

2. Obtain the [account and revision](#start-a-personal-port-from-the-cli).
   Substitute them and the local data folder in this **offline preview**.
   Use the same URL as in step 1. The commands below use POSIX shell syntax.

   ```sh
   set -- --workbench-data DATA --account ACCOUNT_ID --revision REVISION --confirm-owner
   proxy-workbench proxybroker post-check "$@" --target https://status.example.org/health
   ```

   `state: preview` gives `confirm_post` and `expires_at`. Review
   `warning`. The approval window ends within five minutes of the GET.
   A changed account, encrypted file, selection or local denylist can
   invalidate the preview. Neither the GET nor a lookup is repeated.

3. **Only for the approved test service**, replace `REVIEW_SHA256` with
   `confirm_post`. This command can send **one empty POST through that
   private account**. It reads at most 4,096 response body bytes, checks
   TLS and requires HTTP 200. It follows no redirect and never retries.
   The service can log the request and your provider can count the traffic.

   ```sh
   proxy-workbench proxybroker post-check "$@" --target https://status.example.org/health \
     --confirm-post REVIEW_SHA256
   ```

   The encrypted file records a reservation before the connection.
   After a lost reply repeat step 2. A recorded response returns
   `attempted_now: false`. `passed` is the only success. `service_pause`
   requires checking the service's limits. `failed` or `unconfirmed`
   cannot establish success or authorize another POST. A reserved but
   interrupted request can have reached the service. Check the service
   logs before choosing another test. A new GET invalidates the previous
   POST qualification.

4. Only after a pass, use the same file account for [an offline migration
   review](#check-a-serve-command-before-migration) and, separately, a
   personal TCP listener. For example, for an HTTP proxy use the following.

   ```sh
   proxy-workbench proxybroker preflight "$@" -- --verify-ssl serve --types HTTP --post
   proxy-workbench proxybroker --verify-ssl serve "$@" --types HTTP --post --seconds 60
   ```

   Use `--confirm-preflight` with the review digest to pin all reviewed
   options. The listener checks the saved GET and POST again while
   running. `--max-resp-time` applies to both. The same condition works
   in Python with `broker.serve(post=True, port=approved_port)` on an
   existing personal listener. The adapter sends no POST when starting
   or monitoring a listener. The condition neither inspects nor restricts
   the HTTP methods of applications using the local port.

### Check and pin local filters

With Desktop closed, check the exact files you intend to use. Put
`--check-files` and the four account options before `--`. Review the
paths yourself. This mode reads files named in the proposed command.

```sh
proxy-workbench proxybroker preflight --check-files --workbench-data DATA \
  --account ACCOUNT_ID --revision REVISION --confirm-owner \
  -- --provider west.txt east.list serve --types HTTP -s --data owned.txt
```

The account must appear in `owned.txt` and in at least one provider list.
You can also use either filter alone. A bare host and port match any
transport. A scheme in an address must match the stored scheme too.
Use [personal port inputs](#limit-a-personal-port-by-address-list).
The data file accepts complete legacy reports. Workbench JSON pages and
queue objects cannot qualify a personal port. A missing, invalid or
mismatched filter gets its own `blocked` entry. No address is imported.

- Supply one data file and/or up to 16 provider files ending in `.txt` or
  `.list`. The data file and the combined provider lists each allow up to
  2 MiB of ASCII and 1,000 entries. Omit credentials. Use regular local
  files and keep links, URLs and parent traversal out of file paths.
- Use explicit arguments. `--line-stdin` and an address list on stdin
  (`--data -`) are unavailable here. A private passphrase pipe still works.
- Only a fully `matched` file review returns `preflight_sha256`. Copy
  that value to the following command and repeat your approval.

```sh
proxy-workbench proxybroker --provider west.txt east.list serve --types HTTP -s \
  --data owned.txt --workbench-data DATA --account ACCOUNT_ID \
  --revision REVISION --confirm-owner --confirm-preflight SHA256 --seconds 60
```

The digest binds the vault snapshot, account, revision, saved check,
proposed TCP settings and the ordered files for each filter, including
their paths, identities and contents. Keep the same settings and file
order. You can choose the listener lifetime and JSON output separately.
This comparison is available for ordinary TCP only. It grants no access
by itself. The usual freshness, policy, budget and port checks still apply.

A change detected before binding prevents startup, even if a replacement
file still contains the address. The listener rechecks the files before
announcing the port and on its monitoring loop (about once per second).
If it detects a change or loses read access, it closes the port and
reports `filter_changed`. Changes between observations may go undetected.
After a mismatch, a vault update or an expired check, review the current
inputs again. A new review requires a current successful account check.

Python can obtain the same result and start the same synchronous CLI
entry point. Supply `directory`, `account_id` and `revision` from your
own approved account. Both calls prompt for the vault passphrase.

```python
from proxy_workbench import proxybroker

command = ["--provider", "west.txt", "east.list", "serve",
           "--types", "HTTP", "-s", "--data", "owned.txt"]
report = proxybroker.preflight(command, data=directory, account=account_id,
                               revision=revision, confirm_owner=True, check_files=True)
if report["result"] == "matched":
    print("Local filters match. Review before starting.")
```

Once you decide to start the port, call the following in the same session.

```python
status = proxybroker.main([*command, "--workbench-data", str(directory),
                           "--account", account_id, "--revision", str(revision),
                           "--confirm-owner", "--confirm-preflight", report["preflight_sha256"],
                           "--seconds", "60"])
```

## Start a personal port from the CLI

In the Linux AppImage, keep the launcher running. The CLI monitors its
wrapper and closes the personal port when the launcher disappears.
Stop the client first and confirm shutdown before reusing the port.

Use this mode with one of **your own recently checked accounts** in the
encrypted file vault. Close Desktop first. The command holds the same
data-folder lock for its whole lifetime. It cannot use session-only
accounts, start scheduled checks or refresh provider lists. The Python
adapter for a running Desktop is described below.

1. In **My proxies**, import an account into the encrypted file vault and
   check it against your own service. Close Desktop when the check ends.
2. Run `proxy-workbench proxybroker serve --data DATA --list-accounts`.
   Enter the vault passphrase at the hidden prompt. Review the endpoint
   names, account IDs, revisions and freshness marks in a private terminal.
   No port opens during this step. The final admission check also inspects
   account limits, history, the denylist and the live listener.
3. Choose a fresh row and supply its exact ID and revision. Replace
   `ACCOUNT_ID`, `REVISION` and `DATA` with your own values.

```sh
proxy-workbench proxybroker serve --data DATA --account ACCOUNT_ID \
  --revision REVISION --confirm-owner --host 127.0.0.1 --port 8181 --seconds 120
```

The command opens the existing private HTTP proxy implementation on
IPv4 loopback only. Other processes on this computer can also reach
that port without a local password. Use a trusted, single-user host.
The upstream login stays in the vault. Relayed traffic counts against
the account and provider budgets. There is no upstream rotation.

Optional `--types` and `-c / --countries` filters check the upstream scheme
and country recorded for the selected account before opening the port.
A missing country fails a country filter. Use `--max-resp-time 0.25` to
require the latest successful check to have taken at most 250 ms. Supply
one positive finite value in seconds. Missing timings fail this filter.
This is an admission check only. It leaves relay timeouts unchanged.
A mismatch returns
`account_filter_mismatch`. The pool cap `-l / --limit` must be positive
(default 100). Every positive cap admits at most the single approved
account. It sets no client or request limit. Omit these filters with
`--list-accounts`.

To limit actual TCP clients, add `--max-conn N` (1–24). Handshakes count.
An extra client receives HTTP 503. Existing connections keep their slots.
Account, provider and traffic limits still apply. Use `--timeout S` (1–8
whole seconds) to bound the complete client handshake, the upstream connect
attempt, each HTTP response header wait and relay inactivity. Without
`--timeout` these bounds are 30, 8, 15 and 90 seconds respectively.
The listener lifetime remains separate. These flags also work before
`serve`. Supply each at most once and omit both for `--list-accounts`,
UDP or PAC preview. Limits apply before the CLI opens its socket.

Specify a free port from 1024 to 65535, or omit `--port` for an
OS-assigned port. A busy port fails without trying another one. The
first line printed after admission is the local HTTP proxy URL. With
`--json` it is an object containing `address` and `seconds`. Keep this
process running while your application uses the address. The default
lifetime is 300 seconds, with a range of 1–900. A failed readiness check
or a changed vault stops serving early. Stop your client before closing
the port to avoid connecting to an unrelated service that later reuses it.

Ctrl+C stops the listener and settles usage. Wait for the process to
exit before opening Desktop. If the machine or process crashes, a
reservation can remain until reviewed. A changed revision requires a
new selection. For automation, `--passphrase-stdin` accepts a single line
from a private pipe that is then closed. Keep the passphrase out of
arguments, environment variables, logs and shell history.

### Limit a personal port by address list

Keep the account, revision and confirmation from the [CLI setup](#start-a-personal-port-from-the-cli).
Use `--workbench-data DIR` to reserve `--data FILE` for an existing list.
The equivalent spelling is `--data DIR -i FILE`.

```sh
proxy-workbench proxybroker --provider west.txt east.list serve \
  --workbench-data DATA --account ACCOUNT_ID --revision REVISION --confirm-owner \
  --data owned.txt --types HTTP --strict --log INFO
```

The approved upstream must occur in `owned.txt` and in at least one of
the provider files. Use the same [credential-free list formats](#filter-by-an-existing-address-list)
as for `find`, with the upstream address, excluding its login. The files
cannot choose an account, change the destination policy or enable rotation.
By default the command reads them once before opening the listener.
[Confirm a file review](#check-and-pin-local-filters) to monitor them during use.
Empty or mismatched lists cannot start the port. Never use `--data -` or `-i -` together with
`--passphrase-stdin`. Omit these filters with `--list-accounts`.

Without `-s`, the schemes in `--types` are alternatives. With `-s` or
`--strict`, every named scheme must equal the account's stored transport.
An HTTP account qualifies for `--types HTTP -s`. No single transport can
qualify for `--types HTTP HTTPS -s`. This admission rule provides no
multi-protocol measurement. Strict mode needs an explicit scheme and
rejects CONNECT labels. To verify actual protocol support on saved
measurements use [strict find](#require-verified-protocols).

`--log INFO` reports listener readiness and shutdown on stderr. `DEBUG`
also reports account selection. These messages omit IDs, addresses and
credentials. The client address stays on stdout.

### Choose the TCP queue and HTTP request mode

Use these options on a new personal TCP listener. The example requires an
HTTP or HTTPS proxy that accepts CONNECT to the intended destination port.

```sh
proxy-workbench proxybroker serve --data DATA --account ACCOUNT_ID \
  --revision REVISION --confirm-owner --backlog 5 --max-conn 2 \
  --prefer-connect --max-tries 1
```

- `--backlog N` passes the pending TCP queue length to the operating system
  before accepting clients. Use 1–100, default 100. The OS may adjust it.
  `--max-conn` separately limits clients already accepted by the gateway.
- `--prefer-connect` requires a CONNECT handshake for plain HTTP requests
  through this HTTP(S) account. The request must have exactly one Host
  header matching the URL. The upstream login goes only in the handshake.
  After a successful handshake the gateway sends the path and query to the
  destination. HTTP inside the tunnel is still plaintext. For confidential
  data use HTTPS. A refused CONNECT ends the request without a second
  attempt. Without this option, plain HTTP uses normal proxy forwarding.
  Client CONNECT requests retain their usual handling.
- `--max-tries` works before or after `serve`. One is the ordinary
  single-handshake policy. With two or three the listener can make
  additional TCP dials to the same account only when the OS reports a
  missing route or unsupported address family before TCP connects.
  The original deadline and one vetted DNS result cover all dials.
  A refusal, timeout, TLS failure or any bytes sent end the attempt.

Supply each option once and omit all three for account listing, UDP and
corporate PAC modes. `--prefer-connect` rejects SOCKS accounts.

### Require response codes and stop on errors

On a new private TCP port you can restrict final HTTP responses and stop
accepting clients if failures persist. The command below uses the same
account and revision as the basic `serve` command.

```sh
python -m proxy_workbench proxybroker serve --data "$DATA" \
  --account "$ACCOUNT" --revision "$REVISION" --confirm-owner \
  --prefer-connect --max-tries 3 --min-req-proxy 5 --max-error-rate 0.5 \
  --max-resp-time 8 --http-allowed-codes 200 301 302
```

An explicit minimum, error fraction, code list or dial cap above one
enables monitoring. The defaults are five completed requests, an error
fraction of 0.5 and eight seconds. Leave out the code list to pass HTTP
responses through normally. Each option can appear once.

- A final plain HTTP code outside the list returns a local 502. The client
  receives neither the rejected headers nor the body. A denied status never
  initiates a retry. HTTPS remains encrypted, so only setup and arrival of
  tunnel bytes can be assessed. The list cannot inspect HTTPS status codes.
- After the minimum, the port stops accepting clients when either the error
  fraction or mean time to the first response **exceeds** its threshold.
  Measurements cover the current listener and exclude time in the slot
  queue. A service error does not establish that the account itself is bad.
  Review the route and start a fresh listener to reset counters.
- Specify 1–1,000,000 requests, a fraction of 0–1, a positive number of
  seconds up to 86,400, and distinct integer codes from 200 through 599.
  The initial saved latency filter still applies when explicitly requested.

To use the original 0.3.2 server example from an existing Python process,
configure the port **before** launching [the script](#launch-a-server-script-from-desktop).

```python
app.personal.handle("connect", dict(
    ids=[account_id], expected_accesses=[["file", revision]], confirm=True,
    backlog=100, prefer_connect=True,
    broker_limits=dict(max_tries=3, min_req_proxy=5, max_error_rate=0.5,
                       max_resp_time=8, http_allowed_codes=[200, 301, 302]),
))
selected_port = app.personal.listener.port
```

Use the assigned port and your own URLs in the script. Its limits must match
the owner's configuration. `app.personal.listener.info()["broker_quality"]`
shows the request count, errors and stop reason. When `prefer_connect=True`
and the list offers `CONNECT:80`, this alternative uses an HTTP(S) account
with mandatory CONNECT. It gives no evidence about the anonymity of the
other alternatives. A request for an anonymity level alone is rejected.

### Relay UDP to one application on your own server

For the Linux AppImage, pass the echo endpoint and key through
[the explicit startup pipe](../program/portable.md#pass-an-echo-key-to-one-appimage-session).
The portable launcher clears inherited Workbench variables before startup.

Choose a fresh, authenticated SOCKS5 or SOCKS5h account as above.
Use this mode only on a trusted single-user computer. Local processes
can reach the control port without a password. SOCKS5 does not encrypt
your upstream login or your data.

1. On your server and on the Workbench computer, [configure the UDP echo address and private key](../vpn/vpn-devices.md#measuring-one-approved-socks-exit).
   Start `python -m proxy_workbench.vpn_udp --serve-once` on your server.
2. Run your application on the **same public IPv4 address**. It can use
   a different UDP port from the echo responder. Replace `SERVER_IPV4`
   and `4321` below with the application's exact address and port
   (1024–65535). Both services must be yours.
3. Start the CLI. The two confirmations approve the account, one live
   UDP measurement and the exact application destination.

```sh
proxy-workbench proxybroker serve --data DATA --account ACCOUNT_ID \
  --revision REVISION --confirm-owner --seconds 120 \
  --udp-target SERVER_IPV4:4321 --confirm-udp
```

Wait for `socks5://127.0.0.1:PORT`. Each launch verifies a signed reply
through that account and pins the measured proxy IPv4 address. A manual
note or an earlier Desktop check cannot replace the live UDP exchange.
The application port is authorized separately and might still be
unreachable. There is no direct retry or alternate proxy.

Use a SOCKS5 client that binds its UDP socket to `127.0.0.1` first and
sends the actual UDP source port (1024–65535) in UDP ASSOCIATE. A zero
address means the TCP peer. A zero port is refused. Keep the TCP
connection open and send from that socket to the returned loopback port.
Use unfragmented IPv4 SOCKS frames for the approved address and port
with 1–1,200 payload bytes. Workbench accepts replies only from the
negotiated relay at the pinned IP, with the same destination header,
up to one reply per request and 64 outstanding replies. Account and
provider budgets cover whole relayed frames in both directions, including
the ten-byte SOCKS header. A frame cannot be sent in part.

Closing either TCP connection ends its association. A 30-second idle
timeout, the CLI lifetime and the original account check's 15-minute
validity also limit use. Changed vault or echo settings and matching
denylist rules stop forwarding. This mode refuses HTTP, SOCKS CONNECT,
hostnames, IPv6 and DNS Lab overrides. Omit both UDP options to return
to the ordinary TCP listener, which refuses UDP ASSOCIATE.

### Resolve the personal proxy over DoT or DoH

First [save a DNS Lab selection](../vpn/dns-lab.md#reuse-a-dot-or-doh-selection-in-dns-lab)
with `--save-lab-profile` using your own local authoritative servers.
Keep the original Workbench Clash export, selection and public CA PEM in
a directory you control. Choose a recently checked HTTP, HTTPS or SOCKS5H
account from the file vault as above and approve the DNS server and CA
separately with `--confirm-dns`.

```sh
proxy-workbench proxybroker serve --data DATA --account ACCOUNT_ID \
  --revision REVISION --confirm-owner --seconds 120 \
  --dns-profile personal-device.yaml selected-dns.json \
  --ca-file lab-ca.pem --confirm-dns
```

The account must have a qualified hostname. Its hostname, scheme, port
and Workbench exit ID must match an exported entry. An export made from
the bare endpoint also works. If the export contains logins, add
`--confirm-credentials` and keep the file private. The gateway takes its
credentials from the vault. It does not import routing rules from the
export. Numeric upstreams need no DNS lookup. Plain SOCKS5 would require
a separate local lookup for client destinations. Both are refused in
this mode.

Before opening the port, Workbench verifies the selection against the
export and CA bytes. Changed inputs or a different upstream prevent
startup. Stop and restart to load new settings. The local URL confirms
listener readiness. DNS checks begin with client traffic.

For each new upstream connection the gateway sends A and AAAA questions
for **only the proxy hostname** to the chosen `127.0.0.1` port, over the
selected transport with recursion disabled. Both replies must be
authoritative and complete within three seconds in total. Supply direct
records, with NOERROR and an empty answer for a missing family. All
returned addresses must be public. The gateway uses the first address
(A before AAAA), applies its usual denylist and keeps the original host
for HTTPS verification. The local DNS connection trusts only the
approved PEM and checks the IP identity on every handshake.

An invalid certificate, timeout, alias, nonpublic answer or lack of
usable addresses fails that connection. There is no retry over plaintext,
via another server or via system DNS. Client destinations still go to
the proxy. This option does not change system DNS, the separate account
check, other listeners or applications. Omit all DNS options on a new
launch to return to the usual resolver.

## Serve an existing personal port

Use this Python entry point inside the process that owns the Workbench
`gui.App`. In **My proxies**, choose one of your own recently checked
accounts and start its personal listener explicitly. Copy the port number
displayed for that listener. Pass the running application object and that
number to your integration. The adapter does not start a gateway, unlock
a vault, change system settings or add a listening socket.

To keep a trusted script's `from proxybroker import Broker` and `Broker(queue)`,
have the owner open the [temporary import](#run-an-existing-script) before
loading the script. Supply the approved integer port and confirm permission
to use this account. Run the block on the producer loop, separate from the
listener's own thread.

```python
from proxy_workbench.proxybroker import local_proxybroker

async def run_existing(app, selected_port):
    with local_proxybroker(app=app, port=selected_port, confirm_owner=True):
        from my_queue_app import main
        await main(selected_port)
```

With an explicit queue, start `broker.serve("127.0.0.1", selected_port)`
as a task alongside the consumer, as in the direct example below.
With the temporary import only, `serve()` uses the approved port.
Both imports accept `serve(host, port, limit, types=..., countries=..., max_resp_time=...)`
with the same single-account admission rules as the CLI. The optional
`max_resp_time` is in seconds. It compares the latest saved latency once
at startup. For [list and scheme checks](#limit-a-personal-port-by-address-list),
use `Broker(providers=["west.txt"])` in the temporary import and
`broker.serve(types=["HTTP"], strict=True, data=addresses)` with a
nonempty address list or open file. The direct import also accepts these
options with its usual queue, app and port. Scripts can retain explicit
`post=False` and `dnsbl=None`. Other values for those two arguments, a
different host or port, online providers, `find` and `grab` are refused.

Both imports accept `backlog` and `prefer_connect` on `serve` as requirements
on the existing port. Omitting either uses its owner's setting. The usual
Desktop settings are `backlog=100` and `prefer_connect=False`. A mismatch
returns `unsupported_mode` before publishing a lease. Neither call changes
the running listener. The constructor default of three never enables
retries. Explicit limits on `serve` must match the [owner's policy](#require-response-codes-and-stop-on-errors).
No request is sent twice.

To run a script that requires different [TCP settings](#choose-the-tcp-queue-and-http-request-mode),
the owner can start a new ordinary listener in the Desktop process with
the same settings. Select the fresh approved account and its current storage
and revision first. Leave any existing listener under its owner's control.
The following example assumes the account is in the file vault.

```python
app.personal.handle("connect", dict(
    ids=[account_id], expected_accesses=[["file", revision]], confirm=True,
    backlog=5, prefer_connect=True,
))
selected_port = app.personal.listener.port
```

Use the selected port with the temporary import below. The legacy script
can then call `broker.serve("127.0.0.1", selected_port, 10, backlog=5,
prefer_connect=True, max_tries=1)`. The owner remains responsible for
disconnecting the port in Desktop after clients finish. Custom settings
cannot be combined with a device grant, asset cache or protected port.

### Launch a server script from the CLI

Close Desktop. [Select your checked file account](#start-a-personal-port-from-the-cli)
and review your Python script and everything it imports. Only run trusted
code on a single-user computer. It runs in the process with the unlocked
vault and can use your normal Python permissions, including network access.

For a script like [my_server.py](#launch-a-server-script-from-desktop)
that takes the port in `sys.argv[1]`, first review the launch without
opening a port. Repeat the TCP settings and address list in both commands.
Put the script options **before** the separator in the review.

```sh
proxy-workbench proxybroker preflight --check-files --workbench-data DATA \
  --account ACCOUNT_ID --revision REVISION --confirm-owner \
  --script my_server.py --script-arg '{port}' \
  -- serve --types HTTP --data owned.txt
```

If the result is `matched`, copy `preflight_sha256` into the launch command.

```sh
proxy-workbench proxybroker serve --types HTTP --data owned.txt \
  --workbench-data DATA --account ACCOUNT_ID --revision REVISION --confirm-owner \
  --script my_server.py --script-arg '{port}' --confirm-preflight SHA256 --seconds 120
```

- The [file review](#check-and-pin-local-filters) binds the local `.py`
  entry file (up to 2 MiB), its ordered arguments and any address lists.
  You can omit `--data owned.txt` from both commands. The review reads
  the entry file without importing, parsing or executing it. It cannot
  check your script's logic or pin the helpers and files it opens itself.
  In Python pass `script="my_server.py", script_args=["{port}"]` alongside
  `check_files=True` to `proxybroker.preflight`.
- Repeat `--script-arg` once per argument, up to 1,024 arguments and
  65,536 printable characters in total. Use `--script-arg=--name` for
  switches. Keep secrets out of arguments. Only a whole `{port}` argument
  becomes the assigned port. For a fixed port in the code, omit the
  placeholder and set the matching `--port` on both `serve` commands.
  `Broker().serve()` without an explicit port uses the approved one.
- After confirmation and listener readiness, the CLI runs the approved
  bytes with the same temporary import as Desktop. The script owns stdout,
  so omit `--json`. Its `Broker.serve` options must meet the existing
  [personal listener requirements](#serve-an-existing-personal-port).
  The script cannot reconfigure the listener through the adapter.
- Finish all clients before returning. Script exit closes the port and
  settles usage. The listener independently enforces `--seconds` and
  monitors all reviewed files, even if the script blocks. A change can
  close the port with `filter_changed`. Losing the port does not terminate
  arbitrary Python code. The CLI waits for the script to exit before
  releasing the data folder. Review again before the next launch.

### Launch a server script from Desktop

In the Python process that owns the running Desktop app, call the
`proxybroker run` command with the live app object. Use a thread with
no running event loop, separate from the listener. Only launch a
[trusted script](#run-an-existing-script) on a trusted single-user
computer. It runs with the owner's Python permissions and temporarily
changes the process's imports, arguments and module search path.

```python
from proxy_workbench import proxybroker

port = str(selected_port)
status = proxybroker.main(
    ["run", "--port", port, "--confirm-owner", "my_server.py", port],
    app=app,
)
```

The first port selects the already running listener. The second is
`sys.argv[1]` for this example script. Omit the second if the script
already knows the correct port. The launcher checks ownership and
readiness before executing the script. Supplying the number in a
separate terminal without the live app fails with `app_required`.
Do not combine `--port` with collection, file or result filter options.

For example, the server portion of `my_server.py` can keep its old import
and synchronous startup. Here `use_proxy` is your own async client. It
must finish reading the response and close its connections before returning.

```python
import asyncio
import sys
from proxybroker import Broker
from my_client import use_proxy

loop = asyncio.get_event_loop()
host, port = "127.0.0.1", int(sys.argv[1])
broker = Broker(loop=loop)
broker.serve(host, port, 10, types=["HTTP", "HTTPS"], max_resp_time=0.25,
             prefer_connect=False)
try:
    loop.run_until_complete(use_proxy(host, port))
finally:
    broker.stop()
```

The launcher supplies an idle loop when necessary and closes only a
loop it created. If your application loads the file itself, provide a
current, idle loop for synchronous `Broker()` scripts without a queue.

```python
import asyncio
import runpy
from proxy_workbench.proxybroker import local_proxybroker

with asyncio.Runner(), local_proxybroker(app=app, port=selected_port, confirm_owner=True):
    runpy.run_path("my_server.py", run_name="__main__")
```

In this form `broker.serve(...)` waits for admission and returns before
the script runs its clients with `loop.run_until_complete(...)`. Call
`broker.stop()` on the idle loop before closing it. The monitor runs when
the script drives that loop. Stopping this lease leaves the owner's
listener open. Stop clients before ending the lease. To have Workbench
open and close the port itself, use [CLI serve](#start-a-personal-port-from-the-cli).

Entering the block verifies the personal HTTP listener and pins its identity.
Each call checks readiness again. Even a replacement on the same port
requires a new block. Finish consumers and await producers inside the block.
Exiting also stops active leases and disables cached broker methods. Import
`Broker` again inside each new block, including in any cached helper modules.

### Use a managed connection

With the direct Workbench import, pass the application to `Broker` and the
approved port to `serve` explicitly.

```python
import asyncio
from proxy_workbench.proxybroker import Broker

async def use_personal_port(app, selected_port, use_local_stream):
    queue = asyncio.Queue(maxsize=1)
    broker = Broker(queue, app=app)
    producer = asyncio.create_task(broker.serve(port=selected_port, seconds=120))
    try:
        while True:
            lease = await queue.get()
            try:
                if lease is None:
                    break
                try:
                    async with lease.connection() as (reader, writer):
                        await use_local_stream(reader, writer)
                finally:
                    lease.close()
            finally:
                queue.task_done()
    finally:
        broker.stop()
        await producer
```

`use_local_stream` is your application's existing proxy client working
with asyncio streams. The connection is to the owner's local gateway.
The adapter supplies no destination or upstream credentials. The original
listener still handles admission, the account, destination rules, provider
slots, traffic budgets and any device grant. Real client traffic through
that listener still counts toward its limits. No traffic is produced by
publishing or monitoring a lease.

With an explicit queue, both Python imports accept
`Broker(queue, timeout=2, max_conn=1, app=app)` for a personal listener.
Omit `app=app` in the temporary import. These values affect only this
lease's `connection()` contexts. A shorter timeout (1–3 whole seconds)
bounds local connection setup including readiness checks. A limit (1–24)
counts pending opens and active contexts together. Excess opens raise
`connection_limit`. The legacy constructor defaults of 8 and 200 leave
the usual three-second setup bound and gateway limits in place.
The shared listener, its relay timeouts and clients using a copied URL
stay under the owner's control. Synchronous scripts without a queue cannot
set these limits.

Use one dedicated, initially empty `asyncio.Queue` and one producer on
the same asyncio loop. Pass `port` explicitly with the direct import,
`host` (only `127.0.0.1`) and optional `seconds` (1–900, default 300). The queue
receives a `PersonalLease` and, on shutdown, `None`. A lease still waiting
in the queue at shutdown is withdrawn. Await the producer to observe
admission failures, even if the first item is `None`. Do not block this
event loop while using the lease.

- `lease.active` checks the pinned listener identity. `lease.host`,
  `lease.port` and `str(lease)` expose the active local HTTP proxy address.
  Their address reads fail after closure. `await lease.wait_closed()`
  yields the termination reason.
- Prefer `async with lease.connection()` for lifecycle control. It accepts
  no host or port. It rechecks ownership after connecting and before giving
  your client the streams. An ended lease aborts streams opened through it.
  A copied URI used independently by an external application cannot be
  revoked by the adapter. Stop that application yourself before the listener
  closes or a port number could be reused.
- `broker.stop()` and `lease.close()` finish the producer with `stopped`.
  The time limit returns `expired`. Cancelling the producer propagates
  cancellation after cleanup. The owner's gateway and unrelated clients
  remain under Workbench control.
- The monitor checks the original runner, server, loopback socket and
  service every quarter second while idle. It also requests a local
  readiness check about every two seconds and around stream handoff.
  Loss of the original listener, even if another listener takes the same
  port, or a failed readiness check ends the lease with `BrokerError`
  (`gateway_changed` or `gateway_unavailable`). A stale measurement, locked
  vault, exhausted budget, revoked grant, offline replay, cooldown or a
  busy listener can cause refusal. There is no retry or fallback.

The file, collection and application modes are mutually exclusive. Public and group
gateways, LAN addresses and arbitrary upstream URLs are outside this interface.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
