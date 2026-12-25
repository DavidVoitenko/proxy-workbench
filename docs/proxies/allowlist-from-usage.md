# Build CI destination rules from observed use

Use a **dedicated group port** for one trusted application or CI job.
The tool proposes exact hostnames for a [group destination policy](../gateway/route-policy.md).
The owner decides which names to include. Frequency alone never grants
access. Nothing is imported, started or enabled by the export.

## Collect in the desktop

1. Open **Gateway → Group ports**. Choose a running loopback group that
   only your application uses. Send that application's requests through
   the chosen group port. An unrelated client using the same port would
   contribute to the same sample.
2. Open **CI rules from active connections** below the group panel.
   Choose **List running groups**, select the port and set a duration
   from 3 to 300 seconds. Consent to temporary collection in this tab
   and choose **Start observing**.
3. Exercise the intended CI steps while the panel stays visible. Choose
   **Finish early** to review a partial observation, or **Stop and clear**
   to discard it. Withdrawing consent during collection, closing the
   panel, changing tabs, hiding the page or changing the UI language
   discards the observation. If the listener changes during sampling,
   refresh the group list and start again.
4. Set the minimum number of snapshots. Select the exact names you
   recognize. **Remove** excludes an entry from this review. A threshold
   change clears the selection. No name is selected by default.
5. Choose **Preview rules**, review the entire JSON, then choose
   **Download rules** and confirm. Save the file under a new name. The
   download contains only the policy. Keep it private because destination
   names can reveal internal project dependencies.

The tab requests one snapshot of open connections at a time, waiting a
second between replies. Each hostname counts once per snapshot. A long
connection can appear repeatedly, while a short request may go unseen.
No DNS query, packet inspection, client identification or request replay
is performed. Sampling does not establish that the service was available
or needed. A gateway that already blocks a destination cannot show it as
an active upstream relay.

The desktop uses its existing authenticated session. It requests
`POST /api/gateway/connections` with `{"action":"groups"}` for the
listener menu. Each explicitly enabled `POST /api/allowlist-from-usage`
sample binds the group ID to its temporary listener binding. The response
contains only eligible names and a skipped count. The tab keeps the
counts in memory and sends only the selected names for policy preview.
There is no background job. The regular [gateway traffic history](../gateway/gateway-stats.md)
does not contain destination names and cannot reconstruct them later.

## Use an existing local application log instead

Supply a UTF-8 JSON array with one record per observation. A saved
`{"connections":[...]}` object from the existing local connections view
also works. There is no need to obtain or copy GUI session credentials.
A minimal example for `usage.json` follows.

```json
[
  {"transport":"connect","host":"packages.example.test","outcome":"ok"},
  {"transport":"http","host":"PACKAGES.example.test."},
  {"transport":"socks5","host":"artifacts.example.test"},
  {"transport":"connect","host":"unused.example.test"}
]
```

Each record must have a separate `host` field. Use the gateway transport
names `http`, `connect` or `socks5`. For a completed log you can supply
`outcome` or `ok`. An explicit non-success is excluded. Without an
outcome the record counts as an observation only. The CLI counts rows,
so use a single event per connection if you need that frequency.
Extra fields such as paths, headers, ports, identifiers and byte counts
are ignored. Prefer a log that omits those fields at source.

Start with a local preview. The command accepts `--input -` for standard
input. Use a private terminal because the preview lists eligible names.

```sh
python -m proxy_workbench allowlist-from-usage --input usage.json --exclude unused.example.test
```

The example yields two observations of `packages.example.test` and one
of `artifacts.example.test`. The output includes counts of invalid,
unsuccessful, excluded and below-threshold records. Choose names with
repeated `--allow` options. Review the returned `policy` before using its
`preview_id`.

```sh
python -m proxy_workbench allowlist-from-usage --input usage.json \
  --min-count 2 --exclude unused.example.test --allow packages.example.test
```

Repeat the same selection and supply the reviewed ID as `PREVIEW_ID`.

```sh
python -m proxy_workbench allowlist-from-usage --input usage.json \
  --min-count 2 --exclude unused.example.test --allow packages.example.test \
  --output ci-rules.json --confirm "$PREVIEW_ID"
```

Only a nonempty selection can create a file. The preview ID binds the
normalized candidates, frequencies, omission counts, threshold and exact
rules. A changed review requires a new confirmation. The output must be
a new local file. It contains no observations or approval token.

- `--exclude NAME` omits one exact name. Quote `--exclude '*.example.test'`
  to omit subdomains while keeping the parent separate.
- `--base existing.json` limits candidates to destinations allowed by
  an existing group policy. Use it when narrowing an existing group.
- `--blocklist filters.json` applies a compiled local
  [domain blocklist](../vpn/domain-blocklist.md) and its exceptions. Neither
  an exception nor a base permission automatically selects anything.
- Use up to 2 MiB of input, 20,000 observations, 2,048 distinct eligible
  names and 256 exact permissions. Duplicate JSON members, invalid
  selections, existing output files and stale confirmations return exit
  code 2 with a fixed error code. Successful preview or export returns 0.

## Narrow a stopped CI group from a local log

Stop the dedicated group, quit the GUI and keep the data folder private.
Use the group ID from `list`. This workflow requires an existing destination
policy. The group must already allow the selected names in its ordered
rules. An empty policy allows no names. The built-in sensitive-site
restrictions also apply. Optional `--base`, `--blocklist` and `--exclude`
filters can only remove candidates.

```sh
python -m proxy_workbench.route_policy list --data DATA
python -m proxy_workbench allowlist-from-usage plan --data DATA --group ID \
  --input usage.json --min-count 2 --allow packages.example.test
```

Check the group, port, observation counts and entire proposed `policy`
in a private terminal. Only exact names selected with `--allow` remain
permitted. All other destinations, including IP literals, are blocked.
The `destinations` summary compares rule counts and ordered edits. Keep
the output out of shared CI logs. Supply the two IDs from this review
after approval, using the same arguments and data folder.

```sh
python -m proxy_workbench allowlist-from-usage apply --data DATA --group ID \
  --input usage.json --min-count 2 --allow packages.example.test \
  --confirm "$PLAN_ID" --approve-policy "$POLICY_ID"
```

A plan with `changes: 0` needs only `--confirm` and makes no edit. An
export's `preview_id` cannot approve an edit. A different effective
observation review, selection, filter, group or group configuration
invalidates approval. Ignored log fields stay outside the review.
On exit code 2, inspect the fixed error code and review a new plan.
Use a trusted approval step separate from the job supplying observations.

The command holds the GUI owner lock while applying the
[group plan](../gateway/group-plan.md). It makes a private copy under
`DATA/group-plan-backups/`, updates only the selected policy and reopens
the file for verification. A handled failure after a write restores the
original file only while the writer still owns that version. A concurrent
edit stops recovery with `config_changed`. No listener starts. The rules
affect clients using this group once you start it manually. They cannot
enforce routing for every process on the runner.

## Run one trusted CI command

Use a dedicated **stopped** group with an existing destination policy
and a current publication containing eligible results. Quit the GUI.
Choose the command, limits and exact names in a trusted build step.
You can use the saved policy from the previous section or a narrower
subset of another group policy. The job needs a program that honors HTTP
proxy environment variables and supports proxy authentication.

```sh
python -m proxy_workbench allowlist-from-usage run --data DATA --group ID \
  --allow packages.example.test --max-bytes 10485760 --timeout 120 \
  --max-connection-bytes 2097152 --connection-timeout 30 \
  -- python build.py
```

Repeat `--allow` for each exact hostname the program needs. Any name
outside the group's ordered permissions, a sensitive destination that
requires a personal exit, a local or metadata name, an IP literal or a
wildcard stops the launch. The listener permits only the selected names
on this run. The same group filters, denylist and published results apply.
The narrower rules live in memory. There is no policy edit to undo.

Workbench holds the profile lock, starts an authenticated listener on the
group's own `127.0.0.1` port, runs the program without a shell and closes
the listener on completion. Each launch gets a fresh proxy password. The
child gets `HTTP_PROXY` and `HTTPS_PROXY` with that password and lowercase
variants on Unix. Workbench keeps only basic path, home, temporary
directory, system, terminal and locale variables. It drops existing proxy
variables, `NO_PROXY`, Workbench control settings and custom CI variables.
Keep arguments free of secrets. Use a trusted runner and disable logging
of the child environment. The child and its descendants can read these
URLs, and the child controls its own output.

The two job limits are required. `--max-bytes` is the positive aggregate
ceiling on relayed bytes across all connections in both directions. The
group's remaining allowance also applies. `--timeout` allows 1 to 86400
seconds for the direct child. A child timeout kills it and returns 124.
Other completed commands pass through the child's exit status. Setup and
accounting errors return 2.

Either optional limit can tighten each connection independently.

- `--max-connection-bytes` accepts a whole number from 1 to `--max-bytes`.
  Uploads and downloads share this allowance. The last write can be cut
  short, even in a header or body.
- `--connection-timeout` accepts whole seconds from 1 to `--timeout`.
  The clock starts when the gateway begins handling the connection. It
  includes the client handshake, upstream setup, upload, response headers
  and data transfer. Traffic and interim responses never restart the clock.
  Other gateway timeouts can still end a connection sooner.

In the example, each connection gets up to 2 MiB and 30 seconds. Hitting
either limit closes that connection. The program and its other connections
can continue within the 10 MiB and 120 second job limits. Retries open new
connections and still draw from the same job and group balances. Have the
client check for incomplete downloads before using them.

For plain HTTP, one connection carries one forwarded request and its
response. Both sets of forwarded headers and bodies count. For CONNECT
and SOCKS5 the limit covers the entire tunnel, including any TLS handshake
and all requests or streams inside it. Workbench does not intercept TLS
or identify individual HTTPS responses. Proxy negotiation and locally
generated replies are outside the relay byte count.

Check the desktop journal for the group ID, name count, limits, exit
status and relayed bytes. Workbench omits names, arguments and passwords
from these entries.

By default, the policy covers only connections sent through this listener.
A program can ignore proxy settings and connect directly. Detached processes
can outlive the command.

### Require a public DNS answer for each tunnel

Add `--public-dns` before the command separator for a trusted job that
only needs HTTPS CONNECT or SOCKS5 tunnels. This discloses approved names
to the runner's system resolver. Workbench checks the exact name against
the job policy before resolving it as an absolute name. If resolution
fails or any returned address is private, link-local, multicast, reserved
or otherwise ineligible, the connection is refused. A mixed answer is
rejected even when the first address looks usable. The listener rechecks
on every new connection and sends one numeric address to the upstream
for all attempts on that connection. The client still verifies the TLS
certificate for the original hostname.

Plain HTTP forwarding and SOCKS4a upstreams cannot enforce this contract.
Use a compatible upstream and HTTPS. A blocked CONNECT returns HTTP 403.
The job journal records the mode and limits without destination names.
This policy cannot verify the behavior of an untrusted upstream, inspect
the tunnel or stop direct connections outside the listener. For Linux
jobs combine it with the private network option below.

### Require private networking on Linux

Add `--strict-linux` before the command separator to restrict direct IP
access for the command and its descendants. Use a regular non-root account,
a Python installation of Workbench and a Linux runner that permits
unprivileged user, network and PID namespaces. The runner needs `/proc` and
ordinary standard streams such as pipes, files or a terminal.

```sh
python -m proxy_workbench allowlist-from-usage run --data DATA --group ID \
  --strict-linux --public-dns --allow packages.example.test --max-bytes 10485760 \
  --timeout 120 -- python build.py
```

The job sees a private loopback interface. The sole Workbench endpoint
there is the authenticated group proxy on `127.0.0.1` at the group's port.
Workbench serves that socket from the runner and applies the same exact
names, authentication, connection limits and job budget. It opens no listener on
the runner's network and leaves its interfaces and routes unchanged.
Programs that ignore the proxy cannot connect directly to the runner's
IP services or an external network. Configure clients to send hostnames
to the proxy since direct network DNS is unavailable.

If isolation is unavailable, including in a frozen executable, under root
or with a socket as a standard stream, setup returns 2 with
`isolation_unavailable`. Workbench never retries in ordinary mode. The
command starts only after the private gateway is serving. The start journal
entry includes `strict_linux: true`. The job's PID namespace ends with the
command or its timeout, including detached descendants. A timeout returns
124.

Use this option only for trusted jobs. Files, filesystem Unix sockets,
local helper services and standard streams remain shared with the runner.
Keep sensitive files and privileged service sockets out of reach of the
job account. Without `--public-dns`, a remote server may resolve permitted names
independently. The private network option alone cannot check those addresses.

## Undo the latest change

While the group is still stopped, review the previous ordered rules.
Restoring them can reallow destinations removed by the CI plan. Review
both IDs again before confirming.

```sh
python -m proxy_workbench allowlist-from-usage rollback-plan --data DATA --group ID
python -m proxy_workbench allowlist-from-usage rollback --data DATA --group ID \
  --confirm "$UNDO_PLAN_ID" --approve-policy "$UNDO_POLICY_ID"
```

Only the most recent change can be undone this way. The desktop journal
records the operation, backup filename and a digest without destination
names or observations. The command checks the receipt, original backup,
profile, group and the entire current group file. A same-group `run` can
carry a valid receipt across its own locked usage checkpoints. Review a new
rollback plan afterwards. Other writes, including checkpoints from a
desktop listener, invalidate undo. It never restores counters, removes
a policy or accepts an arbitrary backup path. If the journal entry has
expired, the process was interrupted or `rollback_available` is false
after applying a change, inspect the current policy and private backup
before using the manual editor.

## Apply an exported file separately

An installed policy blocks unmatched destinations, including IP literals.
A rule for a hostname covers all ports and paths under that exact name.
It does not include subdomains. The exporter normalizes case, a single
trailing DNS dot and unambiguous IDNA labels. It omits IP addresses,
wildcards, local or metadata names and suspicious credential-like labels.
Only supply ordinary destination names. An arbitrary secret embedded in a
valid DNS label cannot always be recognized.

In **Gateway → Group ports**, stop the intended port and open **Access
rules**. Export its current rules first if you need a rollback copy. Load
the downloaded JSON and use **Preview decision** to review a selected
hostname and an unrelated name. Choose **Apply access rules** only after
review. This replaces the group's existing policy. Start the port manually.

For the CLI alternative, quit the GUI before editing the stopped group.
Use the actual group ID shown by `list`. These commands do not start a
listener.

```sh
python -m proxy_workbench.route_policy list --data DATA
python -m proxy_workbench.route_policy validate ci-rules.json
python -m proxy_workbench.route_policy dry-run packages.example.test --file ci-rules.json
python -m proxy_workbench.route_policy dry-run other.example.test --file ci-rules.json
python -m proxy_workbench.route_policy import ci-rules.json --data DATA --group ID
```

To roll back, stop the port and import the previous policy. Clearing
the policy removes the restriction entirely. This policy applies only to
clients using that group. It cannot enforce routing across an entire host
or CI runner, prevent a program from connecting directly, or validate the
ultimate address behind a hostname.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
