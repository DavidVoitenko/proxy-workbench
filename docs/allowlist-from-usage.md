# Build CI destination rules from observed use

Use a **dedicated group port** for one trusted application or CI job.
The tool proposes exact hostnames for a [group destination policy](route-policy.md).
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
There is no background job. The regular [gateway traffic history](gateway-stats.md)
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
  [domain blocklist](domain-blocklist.md) and its exceptions. Neither
  an exception nor a base permission automatically selects anything.
- Use up to 2 MiB of input, 20,000 observations, 2,048 distinct eligible
  names and 256 exact permissions. Duplicate JSON members, invalid
  selections, existing output files and stale confirmations return exit
  code 2 with a fixed error code. Successful preview or export returns 0.

## Apply the reviewed policy separately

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
