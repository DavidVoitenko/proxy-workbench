# Local status and approved private checks over MCP

An optional local process lets an MCP client read aggregate health and progress from a running Proxy Workbench instance. Nothing starts with the desktop app. Installing this extra does not configure any assistant or operating system service.

For a known job, `job_status` can return `sources_reused` and the
numeric fields `quarantine_skipped`, `quarantine_before_queue` and
`quarantine_in_queue`. A combined run can include `phase` and a small
`collect` object with source, request, byte and membership counts.
For a partial job, `RATE_LIMITED` and `TARGET_UNAVAILABLE` may include the
HTTP `target_status` (429, 502, 503 or 504) and a saved `next_attempt_at`
in Unix seconds. A missing deadline gives no recommendation about when to
retry. The monitor also recognizes `E_PUBLIC_QUARANTINE` and
`E_STATE_NO_OBSERVATION`. It never forwards target indices, URLs, source
identities, the resume cursor or the raw checkpoint. See [job counters](api.md#source-reuse-and-scheduled-skips).

## Start the server

The installed command `proxy-workbench mcp-status` accepts the same options as
`python -m proxy_workbench.mcp_status`. Run `proxy-workbench mcp-status --help`
for the complete list. Starting a server requires the optional MCP SDK. Creating a
local budget file does not require the SDK.

Install from this checkout in an isolated Python environment.

```sh
python -m pip install ".[mcp]"
python -m proxy_workbench.mcp_status
```

For a client supporting [standard input and output](https://modelcontextprotocol.io/specification/latest/basic/transports), use the absolute path to this environment's Python interpreter as the command. An example command definition follows. Adapt the enclosing configuration to the client.

```json
{
  "command": "/absolute/path/to/venv/bin/python",
  "args": ["-m", "proxy_workbench.mcp_status", "--api-port", "8765", "--gateway-port", "8899"]
}
```

The [Python SDK](https://github.com/modelcontextprotocol/python-sdk) handles the stdio transport. The server opens no listening socket. By default it only makes GET requests to distinct ports on `127.0.0.1`. With explicit permission, `start_private_search` can check owned members by country or `start_run` can submit a fixed job to the same API port. A separate opt-in adds `cancel_run` for that job. Verify which programs own those ports before providing credentials.

| Tool | Information returned | Authentication |
| --- | --- | --- |
| `pool_status()` | Health and number available | Local API health endpoint |
| `gateway_status()` | Counts of available and resting proxies, connections, failures and retries, when available | Set `PROXY_WORKBENCH_MCP_GATEWAY_TOKEN` in the server process if the gateway requires a password |
| `job_status(job_id)` | Job state and permitted progress counters for a known job | Supply a dedicated key with only `jobs.read` in `PROXY_WORKBENCH_MCP_KEY` |
| `job_list(state=None, limit=20)` | Newest visible job IDs with their states, the total and counts per state | Same `jobs.read` key; the key's collection scope decides which jobs are visible |

Keep keys out of command arguments, configuration files and prompts. Only set credentials for the endpoints you intend to use. The normal application API key is not inherited as a job key. Anyone controlling this client can query the configured counters. The server does not distinguish individual client users. Review what the client itself sends or logs.

The defaults are 30 upstream requests per rolling minute and 8,000,000 bytes of response bodies per process. Adjust them with `--per-minute` and `--max-bytes`. Each JSON body needs a known length of at most 256 KiB. Redirects are refused. A missing job key returns `job_key_required`, denied credentials return `access_denied`, and unavailable services return a short error code.

`job_list` reads `GET /v1/jobs?compact=true` in at most 4 pages of 250 rows, oldest first. Each page counts against the request and byte limits above. Up to `limit` (1 to 50) of the newest matching rows are returned, newest first, as `items` of `{"id", "state"}`. `state` keeps only one of `created`, `queued`, `running`, `paused`, `succeeded`, `partial`, `failed`, `cancelled` or `timed_out`. `total` is the number of visible jobs reported by the API, `scanned` the number read, and `states` the counts per state among them. When `complete` is `false`, newer jobs were not read, so `items` and `states` describe only the oldest 1000 jobs. Kinds, collections, profiles, filters, times and stream names are dropped. A malformed row, an unknown state, a duplicate ID or an unexpected cursor rejects the whole answer with `invalid_response`. Invalid arguments return `invalid_state` or `invalid_limit` without a request.

## Share one agent budget across restarts

Create one file per agent in an existing private local directory. Run this
command once, outside the client. It exits without starting a server and
refuses to overwrite any file.

```sh
python -m proxy_workbench.mcp_status --init-budget "$HOME/agent-a.sqlite3" \
  --per-minute 30 --max-bytes 8000000
```

Add the same absolute path to every launch for this agent. Substitute the
real path in a client configuration. The client may not expand `$HOME`.

```json
{"command":"/absolute/path/to/venv/bin/python","args":["-m","proxy_workbench.integrations.mcp.status","--budget-file","/absolute/path/to/agent-a.sqlite3"]}
```

Check the balance without starting the server or spending any quota.

```sh
proxy-workbench mcp-status --budget-status "$HOME/agent-a.sqlite3"
```

The JSON contains `requests_left` for the rolling minute, `bytes_left` for the
lifetime of the file, the two limits and `available`. Either limit can block
the next call. The report contains no timestamps, client names or API keys.

The file fixes the rolling 60-second limit (1–600 requests) and total
response allowance (1–500,000,000 bytes). Omit both limit flags when
using `--budget-file`. All processes using that file share both limits.
The byte allowance never renews automatically. To grant a new allowance,
stop those clients, create a new file and update their configurations.
Without a file each process still starts with its own full budget.

The server reserves a request before contacting the local service. Failed
attempts can count. After reading the headers it reserves the body length
before reading JSON. For a finite event stream it reserves up to 256 KiB
and returns unused bytes after the read. An interrupted read can leave
the reservation charged. Concurrent requests can reach the service before
one consumes the last bytes. A body that no longer fits returns
`response_limit`. An exhausted budget returns `monitor_limit` before the
next request.

The SQLite file stores limits, remaining bytes and recent request times.
It contains no keys, addresses or response data. Keep it on local storage
under the operator's control. The server refuses to open a missing or
invalid budget. If accounting fails during a call, the tool returns
`unavailable`. Check the file, permissions, local clock and other writers
before retrying. This file grants no API access and covers only processes
launched with it.

### Read the balance from MCP

Add `--budget-tool` to the server arguments and call `budget_status()` with
no arguments. This read-only tool works even at zero balance. It needs no
key, makes no API requests, consumes no quota and cannot change the limits
or choose another budget file. For example, two requests may have filled
the rolling minute while some bytes remain.

```json
{
  "scope": "shared_file",
  "per_minute": 2,
  "requests_left": 0,
  "next_request_release_s": 17,
  "max_bytes": 100000,
  "bytes_left": 64000,
  "max_body_bytes": 64000,
  "available": false,
  "stop_reasons": ["request_limit"]
}
```

* `scope` is `shared_file` with `--budget-file` or `process` otherwise.
  Both balances come from the same snapshot. Another client using the
  file can spend the remaining allowance before the next call.
* `next_request_release_s` is the time until the oldest request leaves
  the window, rounded up to whole seconds. It is `null` for an empty
  window. Expiry frees request slots only.
* `bytes_left` already excludes outstanding reservations. `max_body_bytes`
  is the smaller of this balance and 256 KiB. A JSON body can use the full
  amount. A finite stream must end below it. A completed stream releases
  unused bytes. A read interrupted by the deadline retains the full charge.
* `stop_reasons` lists `request_limit`, `byte_limit` or both when exhausted.
  An empty list means `available` is true. This only means a request can
  start. A large response may still exceed the remaining bytes.

A missing or unreadable budget or a clock behind the last recorded request
returns `{"error":"unavailable"}`. The monitor never substitutes a cached
balance. The report omits file paths, exact timestamps and client identities.

## Let an agent check its own collection

Use this mode when a trusted local agent should choose the country and
number of members to check. The owner selects the private collection,
permitted countries, profile revision, output and budget. No job ID is
needed at setup.

1. In a running local API with job execution enabled, use your own manual
   or imported members. Use a saved URL profile with one HTTPS target you
   control, one attempt, 2xx success statuses and `confirm_passed=true`.
   [Save current site rules](#require-the-owners-local-robotstxt-rules)
   in the API data directory using the `origins` format with an explicit
   Allow for that path.
2. Give this server a dedicated API key through `PROXY_WORKBENCH_MCP_KEY`,
   scoped to that collection with `jobs.submit`, `jobs.read`, `read.results`
   and `read.results.detail`. [Initialize a budget](#share-one-agent-budget-across-restarts)
   per agent, for example 60 requests per minute and 8,000,000 bytes.
3. Replace the paths, IDs and countries in this client entry. Keep the
   budget file across restarts. Pick a new, private export filename.

```json
{"mcpServers":{"workbench":{"command":"/absolute/path/to/venv/bin/python","args":["-m","proxy_workbench","mcp-status","--budget-file","/private/agent-a.sqlite3","--budget-tool","--allow-private-search","--run-collection","my-private","--run-profile","my-https-check","--run-revision","1","--run-id","batch-001","--match-countries","DE,NL","--allow-matches","--match-export-file","/private/selected.json"]}}}
```

With only `--match-export-file`, the agent gets counts and the owner gets
the file. Add `--allow-matches` only to share addresses with this client.
Omit the export option for an address-only client. Use a separate process
for a fixed job. The API enforces the site policy for this mode, so omit
`--match-robots-data` and `--run-robots`.

* Call `gateway_status()` and `budget_status()` to inspect current capacity.
* Call `start_private_search(country="DE", limit=5)`. It returns
  `accepted` and `job_id`. The two-letter country refers to the endpoint.
  The integer limit defaults to 1 and ranges from 1 to 20. The worker
  checks up to that many eligible members in canonical order, including
  a second measurement for each success. It never loads sources or reuses
  earlier checks. One worker starts at most two requests per second.
  The job has a 30-second deadline and a 1 MiB body allowance.
* Poll `job_status(job_id)` until `succeeded`. Stop on failure or a partial
  result. Then call `private_matches(country="DE", limit=5)` for the
  fresh addresses, or `export_private_matches(country="DE", limit=5)`
  for a [private file](#export-an-exact-count-without-showing-addresses-to-the-client).
  A shortfall produces no file. The API rechecks membership, expiry,
  the saved profile and site approval. The client cannot change the path,
  job, targets, limits or collection.

Each submission reserves the POST plus `2 × limit + 1` worker request
slots and 1 MiB from the agent's shared file before contacting the API.
The spare slot keeps the final confirmation below the engine's partial
completion threshold. A request for five reserves 12 slots in all.
The API response, polling and subsequent reads also consume quota.
Reservations count in the minute of submission. The worker can run
later. Refused, interrupted or repeated submissions retain their charges.
A repeated call with the same key, operation label, country and limit
recovers the original job even after restart. Changing the limit for
that country returns `run_conflict`. Use a new owner-selected label
for a new check.

The API requires `private_find`, `no_sources` and `require_robots` together
for this operation on `POST /v1/checks/run`. It accepts a direct request
with an idempotency key and rejects plan confirmation or advancement
in this mode. Workbench checks the exact rules on submission, dispatch,
resume, immediately before each request and when reading matches.
A change can stop the next request, including the confirmation. It
cannot recall a request already sent. HTTP 3xx, 4xx or 5xx and recognized
verification challenges stop the search without trying another member.
The worker creates `mcp-robots.blocked` in the API data directory to
suspend further agent searches and their results. Keep that stop in
place until the owner has reviewed the refusal, verified permission
and refreshed the rules. Only the owner should move the marker aside.
If storage fails, the worker retains the stop in memory. In that case
check the site's policy and restore writable storage before restarting.

These limits cover local API reads and the worker allowance reserved
by this MCP mode. The MCP server cannot control how a separate client
uses addresses after disclosure. For browser traffic use the
[measured personal port](#connect-a-local-ai-browser-to-one-metered-personal-port)
and respect the site's rules independently.

## Give an agent fresh results from one private search

First complete an [API private search](api.md) with `private_find=true`,
`no_sources=true` and an explicit country list. Use a dedicated key scoped to
that collection with `jobs.read`, `read.results` and `read.results.detail`.
Pass it through the server process environment as `PROXY_WORKBENCH_MCP_KEY`.
For clients using `mcpServers`, merge this line into the client configuration
after replacing the interpreter path, job ID and collection ID.

```json
{"mcpServers":{"workbench":{"command":"/absolute/path/to/venv/bin/python","args":["-m","proxy_workbench.integrations.mcp.status","--allow-matches","--match-job","job-0123456789abcdef","--match-collection","my-private","--match-countries","DE,NL","--per-minute","30","--max-bytes","8000000"]}}}
```

Ask for five German proxies with `private_matches(country="DE", limit=5)`.
The country describes the endpoint. Exit location is unverified. Only a
country allowed by both the operator and the saved search is eligible.
The limit defaults to 1 and ranges from 1 to 20. Each call reads
`GET /v1/jobs/{id}?matches=true` once. The API rechecks current manual or
imported membership, profile and freshness against the original observations.
Only a successful job can supply addresses. The result contains `found`,
`shortfall` and `items` with credential-free `proxy`, `country`, `checked_at`
and `valid_until` in Unix seconds. The search's original `want` caps the
whole response across countries. A shortfall never triggers another search,
retry or route change.

Use a separate [budget file](#share-one-agent-budget-across-restarts) for each agent.
These limits cover local API reads. They do not meter subsequent browser
traffic or enforce robots.txt. Only enable address access for trusted clients
that respect site restrictions and stop on blocks.

### Export an exact count without showing addresses to the client

Use `export_private_matches` when the agent should save a selection for
the owner. Start with one successful private search and the same three
read permissions as above. Choose a new file in an existing private
directory outside the gateway publication directory. Put the current
[`mcp-robots.json` rules](#require-the-owners-local-robotstxt-rules) in
the API data directory. Use the `origins` format even for one site.

```sh
python -m proxy_workbench.mcp_status --api-port 8765 \
  --match-job "$CHECK_JOB_ID" --match-collection "$COLLECTION_ID" \
  --match-countries DE,NL --match-robots-data "$API_DATA_DIR" \
  --match-export-file "$HOME/private/selected.json" \
  --per-minute 10 --max-bytes 1000000
```

Both paths must be absolute. Omit `--allow-matches` here. For this fixed-job workflow, the server
refuses to combine the two modes. A client with separate access to the
filesystem could still read the file. Keep its file permissions limited.

Call `export_private_matches(country="DE", limit=5)`. The client can select
only the endpoint country and an integer from 1 to 20, default 1. Each
valid request uses one metered API read. The server checks the successful
job, current private matches and expiry times as above. It also opens
`proxies.sqlite3` in the specified API directory read-only to verify the
same job and exact profile revision and digest. The local rules must
explicitly allow every saved target. Missing or stale rules, a blocked
path or a local job or profile mismatch returns `robots_refused`.
Use an initial search job for this workflow. A follow-up job can return
more combined matches than its own queue goal and fail validation.

* With five matches the client receives `records` and `bytes` only. The
  private JSON file contains `found`, `shortfall` and the five `items`
  with the same four fields as `private_matches`. The file is limited to
  16 KiB, created with mode 0600 on POSIX and never overwritten.
* With three matches the reply is
  `{"records":0,"found":3,"shortfall":2}`. No file is written. A stopped
  or unsuccessful job cannot supply a partial export.

This approval applies at export time only. Measurements must pass the
saved profile. If you need a second check, enable confirmation in the
profile before the search. The tool makes no requests
through proxies and starts no checks. It cannot verify past compliance
or enforce site rules on subsequent traffic. Recheck `valid_until`
before use and stop on a site refusal.

## Connect a local AI browser to one metered personal port

Open **Gateway → Developer tools** and choose **Playwright MCP** or
**Browser Use 0.11.9**. The exporter only reads an active, unpaused
[personal port with a measured device grant](../gateway/listener-usage.md).
Use a separate grant and a separate operator-approved site list per
client. The upstream proxy stays inside Workbench.

1. In **VPN setup**, issue a single-access grant with an exact destination
   list and a finite traffic allowance. An unlimited grant cannot be exported.
   Use only sites you own and have permission
   to automate. Restrict automated use to actions permitted by the site.
2. In **My proxies**, start the local gateway for that grant. The
   [destination policy](../gateway/listener-usage.md#destination-rules-for-this-grant)
   is enforced by the personal gateway. A public pool, unmetered port,
   absent policy, wildcard, local address or sensitive destination cannot
   be exported. Reduce the list to at most 16 names.
3. Review the displayed port and HTTPS hostnames before copying the JSON
   or downloading it. The JSON contains those names and the port. It has
   no password or API key. Keep it private.
4. Close the browser client before stopping the listener. Delete the
   client configuration if the port changes. A copied port number cannot
   authenticate a future listener on the same number.

### Playwright MCP

Use an already installed, trusted [Playwright MCP](https://github.com/microsoft/playwright-mcp)
executable named `playwright-mcp`. Merge the single server entry from
`workbench-playwright-mcp.json` into the client's `mcpServers` object.
If your client requires an absolute executable path, use the path to your
trusted local installation. The export selects an isolated browser, one
proxy URL and the approved HTTPS origins. The browser's origin list alone
cannot restrict every redirect. Keep the port's destination policy enabled.

### Test the Playwright MCP export in local Chrome

A trusted Desktop integration can run one test before handing the export
to a client. By default the test uses Python Playwright and installed Google Chrome.
Add [`--mcp-stdio`](#run-the-export-through-installed-playwright-mcp) to use the official local MCP server.
It never runs the command in the JSON, starts a model or installs software.
Use a dedicated grant allowing just one owned hostname. Keep other clients
off that port during the measurement.

1. Download `workbench-playwright-mcp.json` as described above.
2. Save your complete reviewed site rules in a separate local JSON file
   such as `browser-rules.json`. The example below approves only one path.
   The copy must be at most 24 hours old. Workbench never retrieves it.

   ```json
   {"origin":"https://status.example.test","robots_txt":"User-agent: *\nDisallow: /\nAllow: /probe$"}
   ```

3. Use the same [authenticated owner session](crawlee.md#read-the-approved-port-from-desktop)
   as the host application. The host supplies the Desktop port, token and
   selected access ID in memory. Desktop does not display this token. Keep
   it out of MCP configuration, prompts, command arguments and logs.

   ```python
   import json
   import subprocess
   import sys

   session = dict(api_port=desktop_port, api_token=owner_token, access_id=selected_access_id)
   result = subprocess.run(
       [sys.executable, "-m", "proxy_workbench.mcp_playwright",
        "--config", "/private/path/workbench-playwright-mcp.json",
        "--confirm-owner", "status.example.test", "--path", "/probe",
        "--robots", "/private/path/browser-rules.json"],
       input=json.dumps(session), text=True, capture_output=True, timeout=60,
   )
   report = json.loads(result.stdout)
   ```

The module reads the owner session from a pipe on standard input.
It reads the meter from `POST /api/developer-export` before launching,
before navigation and after closing Chrome. A single fixed exit uses
`playwright-meter` for all three reads. [Assigned exits](#keep-one-browser-port-across-trusted-networks)
also require a reservation. The host compares the export, access,
metering session and finite allowance. Use absolute
local file paths. A missing listener or expired allowance can produce
`desktop_unavailable`. A changed profile or session stops the test.

The isolated context sends one HTTPS document GET with the Workbench
User-Agent. An explicit matching Allow is required. Use a literal path
without query, escapes, repeated slashes or dot segments. Scripts, service
workers, further document requests, subresources and redirects are blocked.
A refusal such as HTTP 429 ends the test. There is no automatic retry,
alternate port or direct fallback.

Exit 0 requires a successful 2xx navigation and an observed charge on the
same meter. The JSON reports `ok`, `http_status`, `limit_bytes`,
`remaining_bytes` and `measured_bytes`. These are session counters and
include traffic in both directions. A failure exits 1 with a measured HTTP
result or a short `error` code. Check the grant balance even if a test
failed. The default test checks only Python Playwright.

### Run the export through installed Playwright MCP

Use the same owner session, single-host export and rules as above. Add
`--mcp-stdio` to the host's argument list. For example, replace the call
to `subprocess.run` with the following.

```python
result = subprocess.run(
    [sys.executable, "-m", "proxy_workbench.mcp_playwright", "--mcp-stdio",
     "--config", "/private/path/workbench-playwright-mcp.json",
     "--confirm-owner", "status.example.test", "--path", "/probe",
     "--robots", "/private/path/browser-rules.json"],
    input=json.dumps(session), text=True, capture_output=True, timeout=60,
)
report = json.loads(result.stdout)
```

This mode requires trusted local Google Chrome, Node.js 20 or newer and
the official global npm installation of `@playwright/mcp` 0.0.86 with its
bundled `playwright-core` 1.66.0-alpha-2026-11-18. On POSIX, Workbench
checks the first package found under `lib/node_modules/@playwright/mcp`
in `/opt/homebrew`, `/usr/local` or `/usr`, with `bin/node` under the same
prefix. On Windows follow the [machine installation and job requirements](mcp-windows.md). Keep that installation and its directories under trusted control.
Workbench checks the launcher, package metadata and core bundle hashes
and verifies the Playwright server version at initialization. Repackaged
or different builds may be refused. No installer, assistant, account
login or Python Playwright dependency is needed for this mode.

Workbench starts the server over private standard input and output in
a temporary directory. It constructs fixed arguments from the verified
port and origin. The Desktop token and access ID stay in the host process.
The client calls `browser_tabs` to prepare an isolated blank tab with
request and response interception, rechecks the rules and meter, then
calls `browser_navigate` once. The result uses the HTTP status observed
by Chrome and the Desktop meter. Page text, tool output and child logs
are excluded. A measured HTTP result adds `"transport":"stdio"` and
`"playwright_mcp":"0.0.86"` to the fields above. A 3xx, 4xx or 5xx
result stops the probe with exit 1. No other client is tried.

| Error | What to check |
| --- | --- |
| `mcp_unavailable`, `mcp_installation_refused`, `mcp_version_refused` | Check the local installation path, ownership, permissions and exact release. |
| `mcp_browser_unavailable` | Chrome or the interception setup failed before site navigation. |
| `mcp_shutdown_timeout` | Chrome or the MCP server did not stop within 12 seconds. The page request may have completed. Check the meter before considering another run. |
| `mcp_timeout`, `mcp_protocol_error`, `navigation_blocked` | The server timed out, its response was invalid or navigation could not be verified. Check the balance before any further action. |

This verifies the single controlled probe. Other MCP hosts can use
different arguments and tools. Keep their access separate and retain
the personal port's destination and traffic limits.

### Browser Use

Use the [Browser Use 0.11.9 export](https://github.com/browser-use/browser-use/blob/0.11.9/browser_use/browser/profile.py)
to check one owned HTTPS path with the official local client. This checks
the HTTP status. It never gives page content to a model or opens a cloud
browser.

1. Download `workbench-browser-use.json` for one owned hostname. Keep this
   measured port dedicated to the probe. Prepare the same reviewed
   [site rules and owner session](#test-the-playwright-mcp-export-in-local-chrome)
   as for Playwright. The exact path needs an explicit Allow.
2. Use a separate trusted Python environment with `browser-use==0.11.9`
   and `pydantic-settings` (imported by this release). For example, run
   `python -m pip install "browser-use==0.11.9" pydantic-settings` inside
   that environment. Keep the environment and interpreter under your
   control. Use sandboxed Google Chrome. On POSIX install it in
   `/Applications`, `/opt/google/chrome/chrome` or `/usr/bin/google-chrome`.
   On Windows use the [Browser Use setup](mcp-windows.md#use-browser-use-on-windows).
3. From the trusted host, run the Workbench module with the client
   interpreter's absolute path. Supply the Desktop session only on stdin.

```python
import json
import subprocess
import sys

session = dict(api_port=desktop_port, api_token=owner_token, access_id=selected_access_id)
result = subprocess.run(
    [sys.executable, "-m", "proxy_workbench.mcp_browser_use",
     "--client-python", "/private/browser-use/bin/python",
     "--config", "/private/workbench-browser-use.json",
     "--confirm-owner", "status.example.test", "--path", "/probe",
     "--robots", "/private/browser-rules.json"],
    input=json.dumps(session), text=True, capture_output=True, timeout=60,
)
report = json.loads(result.stdout)
```

Workbench validates the exact export against the live single-host grant.
Both browser formats share Desktop's `playwright-meter` operation. The
host checks the selected access, port, session revision and finite
allowance before startup, immediately before navigation and after the
client exits. The Desktop credentials stay in the host process.

The isolated Browser Use process starts a temporary Chrome profile with
extensions, cloud sync, telemetry and version checks disabled. Only the
probe's blank browser context gets the exported proxy. The client calls
`Page.goto` once with the Workbench User-Agent. Chrome permits one exact
document GET and stops at response headers, before rendering, downloading
or following redirects. A refusal or a lost port ends the probe without
retry, direct fallback or an exit change.

Exit 0 requires HTTP 2xx and a charge on the same meter. A measured
response includes `browser_use` set to `0.11.9`, `ok`, `http_status`,
`limit_bytes`, `remaining_bytes` and `measured_bytes`. These session
counters include TLS traffic in both directions. Other HTTP statuses
such as 302 and 429 return exit 1. Setup or measurement failures return
exit 1 and a short `error` code. Check the client environment and Chrome
for `browser_use_unavailable` or `browser_use_version_refused`. After a
timeout or blocked navigation, check the meter even if no status appeared.

### Keep one browser port across trusted networks

For an owned site, you can reuse the same downloaded JSON after moving
between two approved networks. The network watcher changes the private
exit when it observes the approved connection. Neither browser selects
an exit. A failed request never triggers a network change.

1. Follow [Choose a private exit for each trusted network](../gateway/trusted-networks.md#choose-a-private-exit-for-each-trusted-network).
   Remember each checked exit with its own finite grant and identical rules
   allowing just the one HTTPS hostname. Review the final port and confirm
   the network assignments in Desktop.
2. Download the browser settings for that final port. Run one of the
   controlled probes above with the matching access ID and reviewed rules.
   Let the client close before changing networks.
3. After the watcher reports the expected exit and the port is unpaused,
   verify the number is unchanged. For a new, separately approved probe,
   pass the **new active access ID** in the trusted host's stdin session.
   Keep the same JSON file, hostname and rules. The previous access ID,
   a paused port or a replacement outside this assignment fails the check.
   If you stop the gateway, download fresh settings before using it again.

The new session's `limit_bytes` is capped by both its grant and the unused
balance of the preceding exit. For example, with 40,000 bytes left and
a second grant of 65,536 bytes, the second session starts with at most
40,000 bytes. Account and provider limits still apply. A change during
a probe invalidates the measurement.

For assigned exits, Desktop uses `browser-begin` immediately before navigation
and `browser-finish` after closing the client. The empty `mcp-browser.blocked`
directory in the Desktop data folder reserves the probe for both clients.
Only a measured 2xx on the same session clears it automatically. After a
redirect, refusal such as 403 or 429, interrupted navigation or lost meter,
the reservation blocks both probes and new browser exports even across
network changes and restarts. A later probe can report `desktop_unavailable`.
Stop the clients and check the site rules, permission and meter with the
owner. Only after resolving the cause and receiving fresh permission should
the owner close Desktop and remove that empty directory.

On macOS the local test used two loopback CONNECT servers, synthetic
network readings and the original exports with Playwright MCP 0.0.86 and
Browser Use 0.11.9 in Chrome. It checked the request path and accounting
on each exit and the shared stop after 429. An independently launched
browser using only the JSON does not participate in this probe protocol.

### What the limits cover

The grant meters traffic that actually goes through the listener. MCP
API budgets apply per process or shared file. Neither setting isolates
other processes, enforces robots.txt in third-party software or restricts
a separate model provider. A client with network access outside the
listener can still make other connections. Stop on service refusals and
review the site's automation policy.

## Optional launch of one approved run

Use this option only with a trusted MCP client. The operator chooses an
existing collection, a saved profile and its exact revision. Review the
collection members and profile targets before enabling the tool. A worker
can make network requests to check those members. The MCP process itself
contacts only the configured loopback API.

Give the process a dedicated `PROXY_WORKBENCH_MCP_KEY` with `jobs.read`
and `jobs.submit` scoped to the approved collection. Keep that key out of
the command line. Supply the collection and profile IDs, their approved
revision and a nonsecret operation label through the launch arguments.

```sh
python -m proxy_workbench.mcp_status --api-port 8765 --allow-run \
  --run-collection "$COLLECTION_ID" --run-profile "$PROFILE_ID" \
  --run-revision 1 --run-id daily-example-001
```

All five run options are required together. The revision is a positive
integer. The operation label accepts up to 64 ASCII letters, digits,
underscores and hyphens, beginning with a letter or digit. The special
`unprofiled` selector is refused. Cancellation and export each require a separate opt-in.

Call `start_run()` with no arguments. The tool rejects extra arguments,
including targets, sources, addresses, tokens and overrides of the limits.
It requests one successful endpoint and stops at that goal. The fixed caps
are 20 queued members, 40 check requests, 1 MiB and 30 seconds. The worker
may use two workers, two requests per second and one check per host.
It can reuse fresh results. Every submission sends `no_sources=true` to
check existing members only. A server that rejects this option must be
upgraded before using the tool.

Each explicit call makes at most three requests, sharing the monitor's
request and byte budgets. It first verifies read access to the compact
jobs list, then sends one `POST /v1/checks/run`. After acceptance it reads
`GET /v1/jobs/{id}?progress=true&eta=true` for current progress. Each
request has a three-second deadline. There are no automatic retries,
redirects or attempts on another port.

A successful answer contains `job_id`, `state`, queue counters in
`progress`, the current phase when available, and `eta`. The estimates
`eta_goal_s` and `eta_queue_s` use the same committed data as `run-eta`.
A null estimate carries a reason such as `not_running` or
`insufficient_samples`. Poll `job_status(job_id)` to read progress and
ETA for that job from the same MCP process without submitting it again.

Repeat a lost response with the same label, settings, API instance and
API identity. The tool sends the same idempotency key and payload. The
job store reuses the saved job even after the API restarts. A conflicting
payload returns `run_conflict`. A timeout may happen after acceptance,
and `accepted: true` with an error means the progress read failed after
HTTP 202. Keep the same label when recovering. Use a new label only to
authorize a new run. A different API identity has its own idempotency
namespace.

### Cancel the approved run

Add `--allow-cancel` to the complete `--allow-run` command above only if the
same collection-scoped key already has `jobs.control`. The flag grants no
permissions. The API permission covers more actions than this tool exposes.
Keep the key private and use one MCP process per trusted client.

Call `start_run()` and wait for a verified job ID. Then call `cancel_run()`
with no arguments. A job ID from a list or status call never authorizes
cancellation. The tool rejects arguments and checks the original credential,
job ID, input digest, collection, profile revision and stored-only mode.
A fresh progress read requires current `jobs.read` access. For an active or
paused job the tool sends one empty JSON object to `POST /v1/jobs/{id}/cancel`
with its own idempotency key. Both calls share the monitor limits. The API
checks control rights and collection access before cancelling.

Success returns only `{"state":"cancelled"}`. Saved observations remain.
An already cancelled job gives the same answer without another POST.
Other terminal states return `run_finished`. If a response is lost or
the API returns `run_conflict`, check `job_status(job_id)` for the outcome.

A new process returns `run_required` until a successful `start_run()`.
To recover the previous job, replay the original submission against the
same API and job store with the same key, operation label and settings.
A new label or identity can start another job. Cancellation itself never
submits a run.

### Require the owner's local robots.txt rules

For an approved check of your own HTTPS services, save each current,
complete robots.txt in **one** `mcp-robots.json` in the **API's data
directory**. Use a local UTF-8 JSON file of at most 128 KiB in total
without symbolic or hard links. Replace the example IDs, revision,
origins and text with your own values.

**Several services in one profile.** For example, a profile checks
`https://service.invalid/health` and `https://status.invalid:8443/ready`.
Give each origin its own rules in `origins`.

```json
{
  "collection_id": "approved-collection",
  "profile_id": "approved-profile",
  "profile_revision": 1,
  "origins": {
    "https://service.invalid": "User-agent: *\nDisallow: /\nAllow: /health$\n",
    "https://status.invalid:8443": "User-agent: *\nDisallow: /\nAllow: /ready$\n"
  }
}
```

* List exactly the 1–40 distinct HTTPS origins in the saved profile.
  Use lowercase DNS names, include each nondefault port and omit `:443`,
  paths and trailing slashes. Separate ports and subdomains need separate
  entries. Duplicate, missing or unused entries reject the whole run.
* Every target path must match a winning `Allow` for its own origin.
  An unrelated `Disallow` alone gives no approval. If the complete rules
  do not explicitly permit a path, leave that target out of the profile.
* Workbench saves a SHA-256 digest of the file with the job. At dispatch
  and on resume the worker requires the same file contents, even if a
  change only affects formatting. After any edit, review the profile and
  submit a new run with a new operation label. Replaying a previous
  submission can return the original job.

**Single-service compatibility.** The original format still accepts one
exact origin. In this format unmatched paths in an applicable group are
allowed and the worker evaluates the current file without pinning its
digest. To require explicit approval and pin the file for a single
service, use one entry in `origins` instead. Mixing formats is invalid.

```json
{
  "collection_id": "approved-collection",
  "profile_id": "approved-profile",
  "profile_revision": 1,
  "origin": "https://service.invalid",
  "robots_txt": "User-agent: *\nDisallow: /\nAllow: /health\n"
}
```

Add `--run-robots` to the approved launch command above and choose a new
operation label. The client still calls `start_run()` without arguments.
The flag sends `require_robots=true` on the existing stored-only run
request. There are no additional API permissions or requests. Upgrade
the API and worker together before enabling this option.

The API checks **all** saved targets before queuing the job. The worker
checks the same profile contents and the current file at dispatch and
on resume. Replace the file after reviewing changes to your service's
rules and at least daily while using this option. A modification time
in the future or more than 24 hours old blocks approval. Workbench
does not fetch the rules or verify when you obtained the copy.

* Use a saved URL profile with 1–40 GET or HEAD targets in total on the
  listed origins and the built-in `ProxyWorkbench/<version>` User-Agent.
  Catalog profiles, speed tests, anonymity checks and DNS blocklist
  lookups are unavailable in this mode.
* Supported directives are `User-agent`, `Allow` and `Disallow`, with
  `#` comments. Groups for `ProxyWorkbench` combine case-insensitively.
  The `*` groups apply only when the product has no group.
* Saved URLs must have literal paths beginning with `/` and containing only
  ASCII letters, digits, `/`, `.`, `_`, `~` and `-`. Queries and encoded
  paths prevent approval.
* In `Allow` and `Disallow`, paths match case-sensitive prefixes. A `*`
  matches zero or more characters, including `/`. A final `$` requires the
  path to end there. Adjacent stars, a misplaced or repeated `$`, malformed
  rules or unsupported directives such as `Crawl-delay` invalidate the whole
  file, even in a different group. Keep the complete rules intact.

For example, the following rules for one origin allow a saved target at
`/releases/stable/status.json` and refuse both `/releases/stable/status.json.bak`
and `/releases/internal/status.json`.

```text
User-agent: *
Disallow: /
Allow: /releases/*/status.json$
Disallow: /releases/internal/status.json$
```

The longest matching rule wins. Workbench compares lengths both with and
without `*` and `$` and requires both comparisons to permit the path. On a
tie, `Allow` wins for identical literal prefixes. Conflicting top rules
involving a pattern block approval.

A missing, invalid, stale or mismatched policy, no applicable group,
or one forbidden target returns `robots_refused` at submission. The
client receives no origin, paths or rules. A later refusal at dispatch
or resume fails the queued job. Changing the file cannot interrupt a
running check. This fixed-run opt-in applies only to the configured run. It does
not control separate API clients, browser traffic or personal ports.

## Optional local export of the approved run

The operator can enable `export_run()` alongside `start_run()`. Give the
same collection-scoped key the additional permissions `read.results`
and `read.results.detail`. The process needs these permissions to read
measurements from the job. The MCP client receives only `records` and
`bytes` or a short error code.

Choose a new absolute filename in an existing private local directory.
Keep the report outside the gateway's publication directory.

```sh
python -m proxy_workbench.mcp_status --api-port 8765 --allow-run \
  --run-collection "$COLLECTION_ID" --run-profile "$PROFILE_ID" \
  --run-revision 1 --run-id daily-example-001 \
  --allow-export --export-file "$HOME/approved-run-001.json"
```

1. Call `start_run()` in this process. To recover an existing run, use
   its original operation label, key and settings. Reading a job by ID
   does not authorize an export.
2. Wait for `job_status(job_id)` to report `succeeded`.
3. Call `export_run()` without arguments. The tool rejects caller-supplied
   paths and job IDs. It creates the selected file exclusively, using
   mode 0600 on POSIX. An existing entry, including a symlink, is refused.
   The destination appears only after the complete report is written and flushed.

The tool verifies the job ID, approved collection, exact profile revision
and saved input digest before and after reading the job's finite
`GET /v1/jobs/{id}/results` stream. It accepts up to 20 measurements and
writes up to 16 KiB. The three API reads share a six-second deadline and
the configured monitor quotas. If a member was removed, the stream may no
longer contain all checked rows. A count mismatch returns
`incomplete_results` without creating the file.

The local JSON contains `job_id`, `collection_id`, `profile_id`,
`profile_revision` and `results`. Treat it as private. It includes
credential-free addresses and recorded measurements in completion
order. A successful job can contain failed checks. Reused observations
omit `passed`. The report does not publish a gateway snapshot or change
which addresses the gateway serves.

## Optional progress for selected jobs

Start `python -m proxy_workbench.mcp_status --job-batch` with a dedicated
`PROXY_WORKBENCH_MCP_KEY` scoped to the intended collections with
`jobs.read`. This adds one read-only tool, `job_batch(job_ids, cursor=None,
wait_s=0)`. It needs no result, submission or control permission.

1. Choose 1–50 distinct IDs from `job_list`. The MCP tools accept up to
   128 ASCII letters, digits, underscores or hyphens per ID.
2. Call `job_batch(job_ids=["job-001", "job-002"])` for an immediate
   snapshot. Save it and its `next_cursor`.
3. Use `job_batch(job_ids=["job-001", "job-002"], cursor=next_cursor, wait_s=12)`
   to wait up to 12 seconds. With `changed: true`, replace the snapshot
   and cursor. With `changed: false`, only `next_cursor` accompanies the
   flag. Keep the previous snapshot and reuse that cursor.

Snapshots contain `requested`, `visible`, `totals` and ordered `items`.
Each visible item includes `id`, `status: 200`, `state` and `progress`
with `total`, `finished`, `unfinished` and counts `by_state`. Totals sum
the first three counts over visible jobs. Finished items include failures
and blocked checks. Missing and inaccessible jobs return only `id` and
`status: 404`. Addresses, raw reasons, event positions and upstream
validators stay out of the reply.

Each call makes one [conditional API read](api.md#wait-for-selected-jobs-to-change)
under the shared request and byte limits. The wait accepts 0–15 seconds,
including fractions. The monitor allows three additional seconds for the
request. A wait can delay other calls on this process. A change to an
event position alone can refresh the snapshot. Use `job_events` to see
individual stages when intermediate transitions matter.

Each process retains up to 64 recently used cursors. Start without a
cursor after changing the key, ID order or selection, restarting the
process or receiving `invalid_cursor`. Every read checks current access.
Invalid selections and waits return `invalid_jobs` and `invalid_wait`.
An inconsistent snapshot returns `invalid_response`.

## Optional summary for one check

Start `python -m proxy_workbench.mcp_status --job-summary` to enable
`job_summary(job_id)` for that process only. The operator supplies a
collection-scoped `jobs.read` key in `PROXY_WORKBENCH_MCP_KEY`. Each call
uses one `GET /v1/jobs/{id}?progress=true` on loopback with the shared
request and byte limits and a three-second deadline. It needs no result
or job-control permissions.

For example, a paused check with two items still in its queue could return

```json
{
  "state": "paused",
  "paused": true,
  "total": 11,
  "finished": 9,
  "unfinished": 2,
  "issues": [{"state": "unreachable", "count": 3}, {"state": "blocked", "count": 1}]
}
```

`finished` counts all terminal items, including blocked ones. It does
not measure how many checks passed. `unfinished` includes pending,
prefiltered and in-flight work. For a combined run the current queue can
still grow. These counts come from the queue even when the worker has
yet to save a checkpoint.

`issues` ranks the nonzero counts of `blocked`, `failed`, `partial` and
`unreachable` by frequency, breaking ties alphabetically. These are item
outcomes. They cannot identify an underlying network cause. The tool
omits identifiers, raw errors, addresses, filters and collection names.
A mismatched job ID, an unsupported job kind, an unknown item state or
inconsistent totals return `invalid_response`.

### Why a check stopped

`job_summary` also reports the job-level `stop_reason` when the same
snapshot supplies a public code. The optional `target_status` belongs
to the checked service. For example, a partial job can report
`"stop_reason": "TARGET_UNAVAILABLE", "target_status": 503` even when
all items remain pending and `issues` is empty.

| Reported code | Meaning |
| --- | --- |
| `RATE_LIMITED` | The target limited requests. Its HTTP status, when recorded, is 429. |
| `TARGET_UNAVAILABLE` | The target was temporarily unavailable. The recorded status can be 502, 503 or 504. |
| `LOCAL_NETWORK_UNAVAILABLE` | The worker reported a local connectivity problem. |
| `E_LIMIT_BUDGET`, `budget_exhausted`, `E_LIMIT_BODY` | A job budget or response body limit stopped the check. |
| `DEADLINE_EXCEEDED`, `deadline_exceeded` | The time allowance ran out. |
| `E_PUBLIC_QUARANTINE`, `E_STATE_NO_OBSERVATION`, `E_DATA_WRITE` | Quarantine, missing observations or a write failure interrupted the work. |
| `stopped`, `recheck_passing` | The worker stopped or entered a recheck of passing candidates. |
| `complete`, `want_reached`, `want_short_*`, `want_unreachable_*` | A search ended, reached its goal, found too few matches or found none. The suffix is `endpoint`, `ip` or `exit`. |

A paused job reports `"paused": true`. The optional field `pause_reason`
distinguishes an explicit pause (`paused_by_user`) from recovery after a
missing heartbeat (`heartbeat_timeout`). It identifies no person. The
summary never infers a cause from leftover budgets,
item failures or retry times. A missing reason or HTTP status stays
absent. An unknown code or inconsistent reason and status returns
`invalid_response`. A `service_limit` error means the local API refused
the monitor's request, independently of any target status.

## Optional check timeline

Start `python -m proxy_workbench.mcp_status --job-events` to enable
`job_events(job_id, cursor=None, limit=25)` for that process. Use a
collection-scoped `jobs.read` key. Each call reads one finite page from
`GET /v1/jobs/{id}/events`. The limit counts events before grouping
and accepts 1 through 50. This tool shares the other monitors' request
and byte quotas. The event stream ends when the connection closes.
Its body must stay below 256 KiB and below the remaining byte allowance.
The read deadline is three seconds.

The first page verifies the check's creation event. `count` is the
number of events on this page. Each entry in `stages` has the current
job `state`, the first event time `at` in whole Unix seconds and
`counts` for activity in that stage. Each transition starts a new
stage. A page may start midway through an existing stage. Counts cover
observation records, verdicts by outcome, checkpoint saves, progress
updates and membership changes. Several events can describe one item.
Use `job_summary` for total finished and unfinished items.

Pass `next_cursor` back as `cursor` for the same job and process.
An empty page keeps the cursor for the next poll. Restart from the
beginning if a cursor expires or the process restarts. Every page
requires fresh API authorization. Unexpected event types, gaps, invalid
transitions or malformed frames reject the whole page. The client
receives no item identities, event payloads, notes or upstream cursors.

## Optional country availability

Start `python -m proxy_workbench.mcp_status --country-status` to enable
`country_status(country, minimum=1)`. Supply a collection-scoped key with
`read.results` through `PROXY_WORKBENCH_MCP_KEY`. This permission allows
the local process to read results. The MCP client receives only the
filtered total, whether it meets the minimum and the remaining shortfall.

For example, calling `country_status` with `{"country":"DE","minimum":5}`
when three fresh matches are visible returns

```json
{"available":3,"enough":false,"shortfall":2}
```

Use one two-letter endpoint country code, case insensitive, and a positive
integer minimum below 2⁵³. Each call requests one page with
`GET /v1/results?country=DE&limit=1` under the shared request and byte limits.
The monitor checks the first row and discards it. It never follows a cursor
or returns addresses, identifiers or credentials. The total covers all
matching fresh rows in the key's scope. Country refers to the endpoint.
No new check runs, so availability reflects the most recent saved measurements.
An unavailable publication or malformed page produces an error.

## Optional health report for one private collection

The operator can bind one read-only tool to a private collection, the ID
and exact revision of an approved saved profile, a minimum number of fresh
published rows and a maximum age in seconds. Use a collection-scoped key
with `collections.read` and `read.results` in `PROXY_WORKBENCH_MCP_KEY`.
The optional `--health-job` adds a separate measurement from a specific
completed job and requires `jobs.read`.

~~~sh
python -m proxy_workbench.mcp_status --collection-health \
  --health-collection "$COLLECTION_ID" --health-profile "$PROFILE_ID" \
  --health-revision 3 --health-minimum 5 --health-max-age 900 \
  --health-job "$CHECK_JOB_ID"
~~~

Call `collection_health()` with no arguments. The tool refuses arguments
that would change the scope or thresholds. The revision and minimum must
be positive integers below 2⁵³. The maximum age is 1–2,592,000 seconds.
The tool makes two or three GET requests to the configured API port on
`127.0.0.1`, with a shared six-second deadline and the configured monitor
budgets. It does not start a check, load a provider or change a schedule.

This example shows three fresh rows against a minimum of five.

~~~json
{
  "state": "below_minimum",
  "publication": "complete",
  "minimum": 5,
  "max_age_seconds": 900,
  "available": 3,
  "enough": false,
  "shortfall": 2,
  "next_check_in_seconds": 0,
  "next_check_basis": "below_minimum",
  "checked": 8,
  "passed": 4,
  "success_rate": 0.5,
  "rate_reason": null
}
~~~

The monitor reads `GET /v1/collections/{id}` for the private, unarchived
collection. It queries `GET /v1/results` with that collection, profile,
revision and age cutoff. The report uses the API's filtered total.
It describes published rows, including the publication state if partial.
It cannot establish that every current member was measured or that the
profile is still the newest version. The monitor verifies the profile
identity on the returned rows without requesting shared profile settings.

For `meets_minimum`, the recommended next review is due at the earliest
of the publication deadline, the returned rows' recorded expiries and
their age cutoffs, rounded down to whole seconds. A shortfall recommends
review now. The monitor reads at most the first 100 rows and never follows
a cursor. If the minimum exceeds this sample and is met, the deadline is
`null` with `sample_limit`. The deadline is a conservative reminder.
The schedules API does not bind its next run to a profile revision.

An empty filtered page cannot show whether this profile was checked.
Missing, stale, unverified or inconsistent results produce `unavailable`
with a fixed `reason` and null availability counts. A missing deadline is
never treated as fresh evidence.

The optional `GET /v1/jobs/{id}?progress=true` contributes `passed / checked`
only for a successful check, recheck or run bound to the same collection
and profile revision, started within the age limit. This rate is independent
of publication availability. It becomes `null` with a `rate_reason` when
the job is absent, stale, incomplete, inconsistent or inaccessible.
The local monitor discards names, IDs, raw addresses, cursors, targets
and job details. Only numbers, booleans, nulls and fixed codes reach the tool.

## Optional queue monitor

Run `python -m proxy_workbench.mcp_status --queue-status` to expose
`queue_status()`. Supply a key with `read.status` through
`PROXY_WORKBENCH_MCP_KEY`. The queue is **service-wide**. It does not filter
counts by the client's collections. The tool has no arguments, returns no
job identifiers and does not start, resume or cancel anything. To list
individual jobs the key must separately have `jobs.read`.

Each call reads `GET /v1/queue` once. `depth` includes waiting, running
and paused jobs. `capacity` is the service limit, and `full` is true when
the occupied count reaches or exceeds it. A snapshot with `breakdown: true`
has separate `queued`, `running` and `paused` counts. Older services provide
only `depth` and `capacity` reliably, so the monitor returns
`breakdown: false` and omits the individual counts. Inconsistent totals
produce `invalid_response`. A busy or unavailable service can still decline
work even when the last snapshot showed a free slot.

## Optional group dashboard

Start the [local group metrics server](../gateway/group-metrics.md) separately. For
example, use an available port and request counts from an existing publication.

```sh
python -m proxy_workbench group-metrics --data ./data --working-from-publication --serve-port 8910
```

In the MCP client's local process configuration, enable the extra tool
with the same port.

```sh
python -m proxy_workbench.mcp_status --group-metrics-port 8910
```

Without any optional monitoring flags only the four default tools are available.
Choose a port from 1024 through 65535 distinct from the API and gateway
ports. If the metrics server chose a port automatically, use its reported
number. The monitor never starts the metrics server or probes a proxy.

`group_dashboard()` takes no arguments. It reads only
`GET /group-dashboard.json` on that loopback port without credentials,
environment proxies or redirects. The tool shares the request and byte
budgets above. A read has a total three-second deadline and a maximum
response size of 256 KiB. At most 256 groups are accepted.

The answer includes `snapshot`, `configured`, `working_source` and `groups`.
Group keys are pseudonyms. Each value contains the state, assigned and
working counts, working age in seconds, budget period, limit and reservation
flags, and the limit, usage, lower bound and remaining balance in bytes.
An open reservation can leave only a lower bound. Unknown counts and
expired readings are `null`. A measured zero stays zero. Published counts
describe saved checks and do not establish that a group port is running.

The monitor rejects inconsistent or malformed snapshots as `invalid_response`.
It returns `stale_response` if the dashboard was generated more than six
seconds ago, comes from the future or crosses a budget reset in transit.
Names, network destinations, tokens, rules, identifiers and exact timestamps
are excluded. Stable pseudonyms still let the client correlate groups
over time. Keep the local server and MCP client under your control.

Only the optional `private_matches` tool returns proxy addresses directly. No tool returns credentials, changes a route or modifies settings. Job submission requires opt-in to a private search or a fixed run. To stop the service, close the stdio connection. For the SDK integration test use `PWB_TEST_MCP=1 python -m unittest tests.integrations.mcp.test_mcp_status tests.integrations.mcp.test_mcp_jobs tests.integrations.mcp.test_mcp_group_dashboard tests.integrations.mcp.test_mcp_budget156 tests.integrations.mcp.test_mcp_usage167 tests.integrations.mcp.test_mcp_matches192 tests.web.api.test_mcp_accept198` in the environment with the optional extra installed.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
