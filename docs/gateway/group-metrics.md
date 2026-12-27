# Group metrics

This optional Python command turns the traffic counters of your [group ports](group-ports.md) into local time series. Each run reads `group-ports.json` once and writes one timestamped sample. It runs separately from the GUI and the group manager. It doesn't open a listener, start a port, probe an address or connect through any proxy. A saved group therefore never counts as a working port.

For the published list, use [home metrics](../automation/home-metrics.md). For live traffic and gateway quality, scrape each running listener as described below.

## Live group ports

Point Prometheus at `GET /metrics` on each running port. For example, with
two local group ports and a collector on the same machine, add this job to
the collector's configuration.

```yaml
scrape_configs:
  - job_name: workbench_groups
    metrics_path: /metrics
    scrape_interval: 30s
    static_configs:
      - targets: ["127.0.0.1:8901", "127.0.0.1:8902"]
```

The route uses the same access checks as `/status`. Group ports accept
local clients without a password. For a password-protected gateway, use
[Basic authentication](gateway-stats.md#prometheus). A scrape refreshes
the in-memory pool from local data. It makes no test connections. Scrapes
count as incoming connections and never as client exchange outcomes.

Prometheus text 0.0.4 is the default. Request
`Accept: application/openmetrics-text; version=1.0.0` for OpenMetrics 1.0.
Its counter metadata names the family, counter samples end in `_total`
and the body ends with `# EOF`.

The following gauges use the prefix `proxy_workbench_gateway_`. The
`group` label is the same unkeyed pseudonym that the offline command
generates by default. A separate `--key-file` changes the offline names
only. Other listeners use the fixed labels `pool` and `private` for the
new gauges. Group ports also label the existing traffic, retry and error
counters. Raw group IDs, names, upstream addresses and destinations stay
out of the payload. Prometheus adds its own scrape target labels locally.

| Gauge | Measurement |
| --- | --- |
| `pool_addresses` | Address counts by `state`. `matching` follows the default binding and denylist. `available` excludes resting or full addresses. `busy` counts distinct addresses with reserved slots. The sets overlap. |
| `inflight` | Client exchanges currently acquiring an upstream or relaying data. |
| `judged` | Completed exchanges with an outcome in the quality window. Empty and stopped sessions are excluded. |
| `success_ratio` | Successful completions divided by `judged`, from 0 to 1. HTTP errors and failures of unknown origin count against success. |
| `setup_observations` | Upstream selections that reached readiness or final failure in the window. |
| `setup_mean_seconds` | Mean elapsed seconds from selection start until the upstream is ready or all attempts fail, including retries. HTTP response time and subsequent tunnel lifetime are excluded. |
| `window_complete` | 1 after the full window has been observed, 0 after startup or a clock reset until that time has elapsed. |

The last five gauges use `window="5m"` with ten-second buckets. Setup
is timed with a monotonic clock and counted when it ends. An active tunnel
can contribute a setup sample before it has a completion. A long tunnel
closing today cannot refresh an old setup measurement. A detected clock
jump clears the windows and drops setup times spanning the jump. With no
current observations the ratio or mean is omitted, so a chart has a gap.
A ratio of zero means there were judged exchanges and none succeeded.
Check the sample counts and coverage before interpreting either number.
These observations describe gateway use and do not supply a working
address count for the offline badges.

## Print a sample

```sh
python -m proxy_workbench.group_metrics --data ./data
```

```json
{"configured": 2, "groups": {"g3f0c…": {"limit_bytes": 1000000, "limited": true, "period": "day", "remaining_bytes": 750000, "reservation_open": false, "reset_at": 1700006400, "used_bytes": 250000, "used_bytes_lower_bound": null}, "g9a1d…": {"limit_bytes": 500000, "limited": true, "period": "month", "remaining_bytes": null, "reservation_open": true, "reset_at": 1701388800, "used_bytes": null, "used_bytes_lower_bound": 100000}}, "reservations_open": 1, "schema": 1, "snapshot": "ok", "t": 1700000000}
```

Use `--format prometheus` to print the textfile instead.

## What the numbers mean

| Field | Meaning |
| --- | --- |
| `snapshot` | `ok`, `absent` (no file, zero groups), `corrupt` (fails the manager's own validation, a symbolic link or too large) or `unavailable` (data folder missing or unreadable). Only `ok` and `absent` carry counts. |
| `used_bytes` | Exact bytes relayed in the current window. |
| `used_bytes_lower_bound` | The last saved checkpoint while a reservation is open. The real usage can be higher. |
| `remaining_bytes` | Exact bytes left in the current window. |
| `reservation_open` | The manager reserved the balance on disk for a running port, or a previous process stopped before its final checkpoint. |
| `reset_at` | When the current day or month window ends, in UTC. `null` for the total period. |

The rules follow the group manager and [traffic limits](traffic-budget.md):

- A reserved balance is never reported as usage. While a reservation is open in the current window, `used_bytes` and `remaining_bytes` are `null`. The manager itself charges such a group its whole limit until the window ends.
- When a reserved window has ended, the new window starts at zero. The manager writes the next window to disk before its first byte, so an unwritten window has no usage.
- Unlimited groups aren't metered, so their usage is `null`.
- Unknown values are `null` in JSON and left out of the textfile. Dashboards show them as `unknown`, never as zero.
- Counters change on disk only when the app checkpoints them: when you view a running group's status and when you stop it.

## Privacy

Groups appear only as pseudonyms such as `g3f0c9a1d2b4e5f60`, a truncated SHA-256 of the random group identifier. Public outputs contain counts, byte totals, periods, states and Unix timestamps. When recording working counts, private history also stores an opaque settings fingerprint to recognize changes. They never contain group names, tags, pool names, ports, endpoint countries, members, access rules, addresses or the identifiers themselves.

Pseudonyms stay the same between runs, so time series continue. Anyone who has your `group-ports.json` can recompute them. To make them unlinkable to the file, pass `--key-file PATH`. The command creates the file with 32 random bytes, readable only by you, if it doesn't exist. Keep it outside the output folder and use the same file every time.

## Save the files and history

```sh
python -m proxy_workbench.group_metrics --data ./data --key-file ./group-metrics.key --write ./group-metrics
```

| File | Use |
| --- | --- |
| `group-metrics.json` | The latest sample |
| `proxy_workbench_group.prom` | The node_exporter textfile collector |
| `group-metrics-history.jsonl` | One sample per line, oldest first, readable only by you |

The two documents are written in full and each is replaced in a single step. Then the sample is added to the history, which is also replaced in one step. The history keeps up to `--keep` samples (default 10080, one week at one run per minute). The oldest records also roll off when the file reaches 64 MiB. A sample from the same second replaces the previous one. Damaged lines are skipped and dropped on the next write. The `--write` folder follows the same rules as home metrics: it can't be the data folder, a folder inside `exports/`, a folder that contains the data folder or a symbolic link.

Run the command from cron or a systemd timer. In Python, read the history with `group_metrics.read_history(path)` and get one series with `group_metrics.series(history, 'used_bytes', 'g…')`. Missing values are `None`.

## Usage trends and limit forecasts

```sh
python -m proxy_workbench.group_metrics --history ./group-metrics/group-metrics-history.jsonl
```

The command only reads a history that `--write` already saved. It doesn't read `group-ports.json` or change the history. The default JSON includes [working-address stability](#working-address-stability) and a usage forecast for each group of the latest readable sample. Only the budget fields are shown here.

```json
{"as_of": 1699963200, "gap_seconds": 900, "generated": 1699963260, "groups": {"g3f0c…": {"coverage_percent": 100, "exhaust_at": 1699976000, "forecast": "exhaust_at", "gaps": 0, "limit_bytes": 1000000, "limited": true, "period": "day", "points": 25, "rate_bytes_per_hour": 180000, "reason": null, "remaining_bytes": 640000, "reset_at": 1700006400, "segment_start": "history_start", "span_seconds": 7200, "used_bytes_in_span": 360000}}, "other_pseudonyms": 0, "samples": 25, "schema": 1, "unusable_samples": 0, "window_seconds": 86400}
```

A rate compares only exact counters of one pseudonym. Every compared sample has the same period and limit and belongs to the same fixed window, and no reservation is open. The counted samples stop at the first older sample that breaks this rule. `segment_start` says which one:

| `segment_start` | The older sample |
| --- | --- |
| `history_start` | None: the history starts here |
| `window_start` | Is more than one day older than `as_of` |
| `group_absent` | Doesn't have this group |
| `conditions_changed` | Has a different period or limit |
| `period_reset` | Belongs to the previous day or month window |
| `counter_reset` | Has higher usage, so the counter was reset in between |
| `reservation` | Has an open reservation. Its balance can later be charged in full, so a rise across it isn't proven traffic. |

Samples whose snapshot was damaged or unavailable are skipped and leave a pause. A pause longer than three typical sample intervals, and at least 5 minutes, is a gap (`gap_seconds`). `coverage_percent` is the share of the span without gaps. Usage across a gap is still exact, because the counters on both sides are exact.

`forecast` is one of:

| `forecast` | Meaning |
| --- | --- |
| `exhaust_at` | At the current rate the limit runs out at `exhaust_at`, before the window resets |
| `not_before_reset` | The balance lasts until `reset_at` |
| `no_usage` | A total limit with no usage in the span |
| `exhausted` | Nothing is left |
| `unlimited` | No limit |
| `unknown` | Not enough information. `reason` says why. |

| `reason` | Meaning |
| --- | --- |
| `latest_unusable` | Samples after `as_of` couldn't be read |
| `reservation_open` | The latest sample has an open reservation, so usage and balance are unknown |
| `stale` | The latest sample is older than one gap. The window may have reset since. |
| `too_few_points` | Fewer than 3 exact samples |
| `too_short` | The samples cover less than 30 minutes |
| `gaps` | Gaps cover more than half of the span |

The forecast assumes the average rate over the span continues. It isn't a guarantee: traffic can stop or spike. Groups that appear only in older samples, for example under another `--key-file`, are counted in `other_pseudonyms` and never merged. The report has the same privacy as the samples: pseudonyms, counts, byte totals and Unix timestamps only. A missing, non-regular or linked history file gives exit code 2 and `{"result": "history_unavailable"}`.

## Working-address stability

Record a working count alongside each budget sample. Use the same key and one
source on each run. A [local measurement file](#supply-a-local-measurement-file)
can report a measured zero. Alternatively, use `--working-from-publication`
in place of `--working ./counts.json` to count verified matches. A publication
with no matches supplies no reading, so it cannot establish a loss.

```sh
python -m proxy_workbench group-metrics --data ./data --working ./counts.json --write ./group-metrics
python -m proxy_workbench group-metrics --history ./group-metrics/group-metrics-history.jsonl
python -m proxy_workbench group-metrics --history ./group-metrics/group-metrics-history.jsonl --format prometheus
```

With a working source, the private JSONL gains an optional `observations`
object with the source, age limit and a count, check time and opaque
settings fingerprint per measured group. The public budget JSON and
textfile stay unchanged. Old budget-only lines still support forecasts and
contribute unknown time. Older programs that require an exact set of
schema 1 keys can skip extended lines. Keep their output folders separate.

Read `groups.<pseudonym>.stability` in the JSON report. All times are Unix
seconds. The span runs from the first saved sample or the start of the last
24 hours of history, whichever is later, through the final saved sample.
A damaged final snapshot extends unknown time beyond the budget's `as_of`.

| Field | How to read it |
| --- | --- |
| `state`, `working`, `checked_at` | `working` means a positive count, `empty` means a measured zero. Missing, rejected, future or stale readings give `unknown` and two nulls. The last sample must be within `gap_seconds` and the check within its recorded age limit. |
| `events` | Each `loss` goes from a positive count to zero. A `recovery` goes from zero to a positive count. `previous_at` and `checked_at` bracket the change, with `before` and `after` counts. |
| `losses`, `repeat_losses`, `recoveries` | Counts of observed transitions. Only losses after the first in the same uninterrupted sequence count as repeats. Several consecutive zeros produce no extra losses. `last_empty_at` also records an isolated zero. |
| `working_seconds`, `empty_seconds` | Time bracketed by comparable checks that both found working addresses or both found zero. |
| `confirmed_seconds`, `coverage_percent` | Sum of those times and its percentage of `span_seconds`, rounded down. Coverage is null for a single instant. |
| `unknown_seconds`, `unknown_by_reason` | Remaining time, partitioned by reason. This plus confirmed time equals `end_at - start_at`. |

For example, counts `2, 0, 0, 1, 0` at one-minute intervals with matching
save and check times give two losses, one repeat and one recovery. The
middle pair confirms 60 seconds empty. The other 180 seconds are
`transition` time because the exact instant of each change is unknown.

A long pause (`gap`), a different source, age limit or saved group settings
(`settings_changed`), a missing group (`group_absent`), damaged data
(`unusable`) or missing reading (`unmeasured`) breaks the sequence.
The interval between checks and between saves must fit both `gap_seconds`
and the recorded age limit. Reusing the same check cannot extend coverage.
Unbracketed time, including the tail after the last check, is
`unconfirmed`. A new check can only establish a transition within one
comparable sequence. Renames, traffic increments and billing resets alone
leave the address settings unchanged.

These intervals describe sampled counts. Short changes between checks can
go unseen. No traffic, an exhausted budget or an open reservation says
nothing about working addresses. The report cannot establish listener
uptime, destination reachability or why an individual proxy failed.

The optional Prometheus report uses gauges with a `group` label and the
prefix `proxy_workbench_group_stability_`. Fields are `working`,
`checked_timestamp_seconds`, `losses`, `repeat_losses`, `recoveries`,
`working_seconds`, `empty_seconds` and `unknown_seconds`. Unknown counts
and check times are omitted. Event counts cover a rolling span. Check
coverage before treating zero observed events as evidence of stability.

## Prometheus

| Metric | Labels | Meaning |
| --- | --- | --- |
| `proxy_workbench_group_snapshot_state` | `state` | 1 for the current snapshot state |
| `proxy_workbench_group_generated_timestamp_seconds` | | When the sample was taken |
| `proxy_workbench_group_configured` | | Groups in the snapshot |
| `proxy_workbench_group_reservations_open` | | Groups with an open reservation |
| `proxy_workbench_group_period` | `group`, `period` | 1 for the group's budget period |
| `proxy_workbench_group_limited` | `group` | 1 if the group has a byte limit |
| `proxy_workbench_group_reservation_open` | `group` | 1 while a reservation is open |
| `proxy_workbench_group_limit_bytes` | `group` | Byte limit |
| `proxy_workbench_group_used_bytes` | `group` | Exact usage, when known |
| `proxy_workbench_group_used_bytes_lower_bound` | `group` | Checkpoint while a reservation is open |
| `proxy_workbench_group_remaining_bytes` | `group` | Exact balance, when known |
| `proxy_workbench_group_reset_timestamp_seconds` | `group` | End of the day or month window |

All are gauges. Usage resets at the start of each window, so don't apply `rate()` to it. Example alerts:

```text
proxy_workbench_group_snapshot_state{state="ok"} == 0
proxy_workbench_group_remaining_bytes == 0
time() - proxy_workbench_group_generated_timestamp_seconds > 3600
```

## Grafana dashboard

Import `integrations/grafana/proxy-workbench.json` in **Dashboards → New → Import** and pick a Prometheus data source. It has three rows: group budgets, the publication from home metrics and the gateway's `/metrics`. A row stays empty if you don't collect that source. Every expression in it is checked by the tests against the real output of the three generators. Panels show `unknown` where a value is missing. The dashboard sets no colors, links, images or environment-specific labels.

## Badges and home dashboards

```sh
python -m proxy_workbench.group_metrics --data ./data --key-file ./group-metrics.key --badges ./group-badges
```

The command writes a JSON document for Homepage, Homarr or Dashy and one [shields.io endpoint](https://shields.io/badges/endpoint-badge) document per group. It only writes local files. It doesn't upload, host, publish or draw anything and makes no request.

| File | Use |
| --- | --- |
| `group-dashboard.json` | Every group's state, counts and budget for a home dashboard |
| `shields/<pseudonym>.json` | One shields.io endpoint document per group |

### Assigned and working addresses

The two counts are kept apart:

- `assigned` counts manually selected addresses. A group defined only by filters, a pool or a tag has no fixed selection and reports `null`.
- `working` uses either a verified local publication or a supplied file. Without a fresh reading the field is `null` and the badge shows only the known assignment and budget.

### Count addresses in the current publication

```sh
python -m proxy_workbench group-metrics --data ./data --working-from-publication --format dashboard
python -m proxy_workbench group-metrics --data ./data --working-from-publication --working-max-age 900 --badges ./group-badges
```

The command reads the current complete publication under `exports/` and checks
the pointer, scope, file sizes and checksums. All groups use one generation.
Each group counts distinct published addresses with a successful measurement
and an explicit unexpired lifetime. Both the publication and the measurements
must fall within `--working-max-age`. Republishing an old result cannot renew
its measurement. `working_checked_at` is the oldest check included in that
group's count.

The group port's country, protocol, latency, manual selection, tags, active
pool membership and local denylist rules apply. This reads local tag or pool
data when the group requires it. No listener or probe starts. The count says
which published addresses passed those checks. It cannot confirm that a
port is running, a slot is free or a particular destination is reachable.

If a group requires a successful check of a specific target, the command also
reads the matching local profile and the recorded attempts in that publication.
Only addresses with successful evidence for that target count. An overall
pass can include a failed attempt at one service. If the target, profile
revision or evidence cannot be verified, that group has no reading. Groups
without a target filter still use the ordinary publication checks. The output
omits target IDs, addresses and service names.

If no fresh measurement matches, `working` stays `null`. Only the explicit
file can report a measured zero. An expired publication increments
`working_dropped.stale` for every group. A missing, incomplete, damaged or
replaced publication increments `working_dropped.rejected` instead. The
dashboard and badges are still rewritten with budget information so an
earlier green count cannot survive. The `snapshot` field continues to
describe the separate group configuration.

### Supply a local measurement file

The working file is a local JSON document that you or your own script write, keyed by the pseudonyms of the samples:

```json
{"schema": 1, "groups": {"g3f0c9a1d2b4e5f60": {"working": 2, "checked_at": 1700000000}}}
```

`working` is a whole number of working addresses and `checked_at` is the Unix time of that check. The file must not contain anything else. A file that is a symbolic link, larger than 1 MiB, not UTF-8 JSON, has a duplicate key, an unknown field, a malformed pseudonym or a value that isn't a non-negative whole number is refused as a whole: the command exits with code 2, prints `{"result": "invalid_working"}` and writes nothing.

Valid readings are still dropped from the output and counted in `working_dropped` when:

| Reason | The reading |
| --- | --- |
| `unmatched` | Names a pseudonym that isn't in the current snapshot, for example one made with another `--key-file` |
| `rejected` | Is dated more than 5 minutes in the future, or is higher than the group's `assigned` count |
| `stale` | Is older than `--working-max-age` seconds (default 3600) |

A dropped reading never reappears: every run builds the output from the current snapshot and file only.

### group-dashboard.json

```json
{"configured": 2, "generated_at": 1700000000, "groups": {"g3f0c…": {"assigned": 3, "limit_bytes": 1000000, "limited": true, "period": "day", "remaining_bytes": 750000, "reservation_open": false, "reset_at": 1700006400, "state": "working", "used_bytes": 250000, "used_bytes_lower_bound": null, "working": 2, "working_age_seconds": 600, "working_checked_at": 1699999400}, "g9a1d…": {"assigned": null, "limit_bytes": 500000, "limited": true, "period": "month", "remaining_bytes": null, "reservation_open": true, "reset_at": 1701388800, "state": "reserved", "used_bytes": null, "used_bytes_lower_bound": 100000, "working": null, "working_age_seconds": null, "working_checked_at": null}}, "schema": 1, "snapshot": "ok", "working_dropped": {"rejected": 0, "stale": 0, "unmatched": 0}, "working_max_age_seconds": 3600, "working_source": "file"}
```

The budget fields are the same as in the sample. `working_source` is `publication` with `--working-from-publication`, `file` with `--working` and `none` by default. In the default mode `working_dropped` and `working_max_age_seconds` are `null`. In a Homepage `customapi` widget, map a field by its path, for example `groups.g3f0c9a1d2b4e5f60.working`.

`state` is the first that applies:

| `state` | Condition | Badge |
| --- | --- | --- |
| `exhausted` | The limit is used up | `1 assigned · limit reached`, red |
| `working` | A fresh reading above zero | `2 working of 3 assigned · 10 min ago`, green |
| `down` | A fresh reading of zero | `0 working of 3 assigned · just now`, red |
| `unlimited` | No limit and no reading | `2 assigned · no limit`, grey |
| `metered` | Exact balance, no reading | `3 assigned · 750 kB of 1 MB left`, blue |
| `reserved` | An open reservation hides the balance | `≥100 kB of 500 kB used`, grey |

`N assigned` and `of N assigned` appear only when the count is known. Sizes use decimal units and are rounded down. The age text is fixed when the file is written, so run the command on a schedule. `--label` changes the badge label (default `proxies`, up to 32 letters, digits, spaces, dots, underscores and hyphens). Each document is checked against the endpoint schema before it's written.

### Updates and removal

The dashboard and the badges are written in full and each is replaced in a single step. After that, badges of groups that are no longer in the snapshot are removed. Only regular files named `g` + 16 hex digits + `.json` in `shields/` are removed. Other files, folders and symbolic links stay. An empty snapshot (`absent`) removes every badge.

If the snapshot is `corrupt` or `unavailable`, every existing badge is replaced with a red `check failed` error badge and none is removed, so a stale green badge never stays online. The dashboard then has no groups.

The `--badges` folder follows the same rules as `--write`. It may be the same folder: the file names don't overlap. With `--write` and `--badges` together, both come from one read of the snapshot and share the timestamp. Use `--format dashboard` to print the dashboard document instead of writing files.

To show a badge in a README, publish `shields/<pseudonym>.json` to a public address yourself and pass that address to `https://img.shields.io/endpoint?url=...`. Don't put credentials or tokens in that address. The pseudonym is the only group reference in the files.

### Live loopback endpoint for local dashboards

```sh
python -m proxy_workbench group-metrics --data ./data --serve-port 0
python -m proxy_workbench group-metrics --data ./data --working-from-publication --serve-port 8910
```

Pass `--serve-port PORT` (`0` for an automatic port, or `1024..65535`) to serve the same anonymized documents dynamically on IPv4 loopback (`127.0.0.1`) without writing files. On startup, the command flushes one JSON line with `base_url` and `dashboard` to stdout (`{"base_url": "http://127.0.0.1:8910", "dashboard": "http://127.0.0.1:8910/group-dashboard.json", "port": 8910, "result": "serving"}`). Stop it with `Ctrl-C` (exit code `130`), which releases the port.

- Only `GET` and `HEAD` for `/group-dashboard.json`, `/widgets.json`, `/widgets/<pseudonym>.json`, and `/shields/<pseudonym>.json` are served. Every other route, query string, path traversal, `Origin` header, CORS preflight, `PUT`/`POST`, or `HTTP/0.9` request is refused, and `Host` must match `127.0.0.1:<port>` exactly.
- Requests log nothing, run no outbound connections or proxy probes, and return only pseudonymous counts, budget summaries, states, and timestamps (never paths, addresses, group names, internal IDs, or error details).
- Snapshots and working counts are cached for at most a second and re-read whenever a source file changes or an age/window limit expires. On Windows, Workbench rechecks the publication manifest on every request because a file can change without a new timestamp. A damaged or missing snapshot or expired reading never reuses an earlier success (`503` with `check failed` badges for damaged snapshots, and `503` with an empty body on `/widgets.json` and `/widgets/<pseudonym>.json`).
- Static output flags (`--format`, `--write`, `--keep`, `--badges`, `--history`) cannot be combined with `--serve-port` and write nothing in this mode.

#### Compact widget JSON (opt-in routes)

For local Homepage, Homarr, or Dashy dashboards running on the same machine, request the opt-in widget paths on the same loopback server (`127.0.0.1:<port>`): no extra listener is opened and no external requests are made.

| Endpoint | Local URL example | Use |
| --- | --- | --- |
| Aggregate widget JSON | `http://127.0.0.1:8910/widgets.json` | Compact status and counts for all groups |
| Single-group widget JSON | `http://127.0.0.1:8910/widgets/g3f0c9a1d2b4e5f60.json` | Compact status and counts for one pseudonym |
| Full dashboard JSON | `http://127.0.0.1:8910/group-dashboard.json` | Full anonymized dashboard snapshot with budgets |
| Shields.io endpoint badge | `http://127.0.0.1:8910/shields/g3f0c9a1d2b4e5f60.json` | Existing badge JSON for one pseudonym |

`GET /widgets.json` (or `HEAD /widgets.json`):

```json
{"groups": {"g3f0c9a1d2b4e5f60": {"age_seconds": 600, "assigned": 3, "state": "working", "working": 2}, "g9a1d2b4e5f607890": {"age_seconds": null, "assigned": null, "state": "reserved", "working": null}}, "schema": 1}
```

`GET /widgets/g3f0c9a1d2b4e5f60.json` (or `HEAD /widgets/g3f0c9a1d2b4e5f60.json`):

```json
{"age_seconds": 600, "assigned": 3, "state": "working", "working": 2}
```

- Each group row contains only `state`, `working` (`int` or `null`), `assigned` (`int` or `null`), and `age_seconds` (`int` or `null`). It omits IP addresses, group names, file paths, secrets, `--label` values, URLs, ports, budget sizes/counters, and internal error messages.
- Missing, stale, rejected, or unavailable measurements report `working: null` and `age_seconds: null`. A measured zero reports `working: 0` (typically `state: "down"`, or `"exhausted"` when the limit is used up) and is never turned into `null`.
- An unreadable or damaged snapshot returns HTTP `503` with an empty body; an unknown pseudonym returns HTTP `404`. All `Host`, `Origin`/CORS, path, method, and `no-store` cache rules match `/group-dashboard.json` and `/shields/<pseudonym>.json`.
- Because `Origin` headers are rejected, configure Homepage, Homarr, or Dashy to fetch these `127.0.0.1` URLs via server-side HTTP/JSON requests on the same host and read `state`, `working`, `assigned`, and `age_seconds` (or `groups.<pseudonym>.working`, etc.).

### CLI contract

| Option | Rule |
| --- | --- |
| `--badges DIR` | Write `group-dashboard.json` and `shields/`. Can be combined with `--write`, not with `--format` or `--serve-port`. Logs `{"result": "badges_written", "snapshot", "badges", "removed", "working", "dropped"}`. |
| `--format dashboard` | Print the dashboard document to stdout. |
| `--serve-port PORT` | Serve `/group-dashboard.json`, `/widgets.json`, `/widgets/<pseudonym>.json`, and `/shields/<pseudonym>.json` on `127.0.0.1:PORT` (`0` or `1024..65535`). Cannot be combined with `--format`, `--write`, `--keep`, `--badges`, or `--history`. |
| `--working FILE` | Opt in to working counts. Only with `--write`, `--badges`, `--format dashboard`, or `--serve-port`. Read before anything is written or served. |
| `--working-from-publication` | Count fresh published measurements for `--write`, `--badges`, `--format dashboard`, or `--serve-port`. Mutually exclusive with `--working FILE`. |
| `--working-max-age SECONDS` | 60 to 10000000, default 3600. Requires either working-count source. |
| `--label TEXT` | Badge label. Only with `--badges`, `--format dashboard`, or `--serve-port`. |

`--history PATH` accepts only the optional `--format prometheus` for stability gauges. Omit the format for the JSON report. Exit codes are the same as below. An invalid working file gives code 2 and changes nothing. A badge folder that can't be written or a port that can't be bound gives code 1 (`{"result": "write_failed"}` or `{"result": "serve_failed"}`).

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | The sample was printed or written. A damaged snapshot is reported in `snapshot`, not in the exit code. |
| 1 | The files or history couldn't be written, or `--serve-port` couldn't bind. |
| 2 | Invalid arguments, an invalid output folder, key file or working file, a missing data folder or an unavailable history file. |
| 130 | Interrupted. |

## Метрики групп

Для наблюдения за работающими портами настройте в Prometheus отдельную
цель `/metrics` для каждого порта группы. Доступ такой же, как к
`/status`. По умолчанию ответ приходит в формате Prometheus 0.0.4.
С заголовком `Accept: application/openmetrics-text; version=1.0.0`
доступен OpenMetrics 1.0. В Grafana видны число доступных адресов,
текущие запросы, доля успешных завершений и среднее время выбора и
подключения к выходу в секундах с учётом повторных попыток. Для доли и
времени используются наблюдения за пять минут. Без свежих измерений
соответствующее значение отсутствует. Учитывайте число наблюдений и
полноту окна после запуска. Для метки группы используется псевдоним
без ключа. Флаг `--key-file` действует только на автономную выгрузку.

Команда `python -m proxy_workbench.group_metrics --data ./data` читает сохранённый `group-ports.json` и выдаёт по каждой группе расход, остаток, лимит и период. Она не включает порты, не проверяет адреса и не подключается через прокси, поэтому запись о группе не означает, что порт работает. Записанный резерв не считается расходом: пока резерв открыт, точный расход неизвестен и показывается только нижняя граница по последней контрольной точке. У групп без лимита расход неизвестен. Неизвестные значения в JSON равны `null`, в Prometheus отсутствуют, а дашборд показывает `unknown`.

Группы обозначаются необратимыми псевдонимами. Имена, метки, пулы, порты, адреса и идентификаторы в вывод не попадают. С `--key-file` псевдонимы нельзя сопоставить с файлом настроек. С `--write ПАПКА` команда заменяет JSON и файл для node_exporter и дописывает локальную историю. Готовый дашборд Grafana лежит в `integrations/grafana/proxy-workbench.json`.

Команда `--history ФАЙЛ` читает уже записанную историю и для каждой группы последней читаемой выборки показывает расход за последние сутки и момент исчерпания лимита в текущем окне. Сравниваются только точные счётчики одного псевдонима при неизменных периоде и лимите в одном окне и без открытого резерва. Сброс окна или счётчика, смена условий и резерв начинают отсчёт заново. Если данных мало, есть крупные разрывы, резерв открыт или история устарела, прогноз равен `unknown`, а поле `reason` объясняет причину.

### Устойчивость групп по истории

Для каждого замера выполняйте `python -m proxy_workbench group-metrics --data ./data --working ./counts.json --write ./group-metrics`. В [файле замеров](#supply-a-local-measurement-file) указывайте число рабочих адресов и время проверки. Вариант `--working-from-publication` учитывает проверенные совпадения. Если совпадений нет, состояние неизвестно. Подтвердить ноль может только явный замер из файла. Прежняя история без замеров сохраняет прогноз расхода, а время работы в ней неизвестно.

Откройте `python -m proxy_workbench group-metrics --history ./group-metrics/group-metrics-history.jsonl`. Раздел `groups.<псевдоним>.stability` охватывает до суток, заканчивающихся последней записью. В поле `state` значение `working` означает наличие рабочих адресов, `empty` — измеренный ноль, `unknown` — отсутствие достоверного свежего замера. В `events` у каждого перехода к нулю (`loss`) и восстановления (`recovery`) есть время двух проверок и число адресов до и после. Счётчики `losses`, `repeat_losses` и `recoveries` показывают число переходов к нулю, повторных потерь в непрерывной серии и восстановлений. Несколько нулей подряд не добавляют сбоев.

Время между сопоставимыми проверками с одинаковым состоянием входит в `working_seconds` или `empty_seconds`. Их сумма равна `confirmed_seconds`. Остальное время (`unknown_seconds`) разбито в `unknown_by_reason` по причинам, включая разрывы, смену настроек, отсутствие группы или замера, повреждение данных и интервалы перехода. Повторная запись старого замера не продлевает покрытие. Нулевой расход не говорит о сбое, а по числу адресов нельзя судить о доступности порта или причине отказа отдельного прокси. Флаг `--format prometheus` выводит [показатели устойчивости](#working-address-stability) с префиксом `proxy_workbench_group_stability_`.

### Значки и локальная панель

Параметр `--badges ПАПКА` записывает `group-dashboard.json` для Homepage, Homarr и Dashy и по одному документу shields.io на группу. Параметр `--format dashboard` выводит тот же JSON. Поле `assigned` показывает число адресов, выбранных вручную.

Чтобы получить число рабочих адресов без отдельного файла, выполните `python -m proxy_workbench group-metrics --data ./data --working-from-publication --format dashboard`. Учитываются успешные проверки в актуальной локальной публикации с учётом фильтров группы. Возраст показывается по самому старому учтённому замеру. Если нет подходящих свежих результатов или публикация повреждена, `working` равно `null`. Старое зелёное показание в значке заменяется сведениями о лимите. Команда не запускает проверок и ничего не отправляет в сеть.

Для группы с фильтром по цели команда сверяет локальный профиль и результаты попыток для выбранного сервиса в этой публикации. Если подтвердить цель, версию профиля или успешность попыток нельзя, поле `working` остаётся равным `null`. Группы без такого фильтра продолжают учитывать общие результаты. Отчёт не содержит идентификаторов целей, адресов и названий сервисов.

Собственные замеры по-прежнему можно передать через `--working ФАЙЛ`. Выберите один источник показаний. Для обоих действует `--working-max-age` (по умолчанию 3600 секунд). Повреждённый файл ручных замеров отклоняется целиком без записи.

Для динамической отдачи локальному дашборду без записи файлов на диск укажите `--serve-port ПОРТ` (`0` для автоматического выбора порта или `1024..65535`). Сервер слушает только IPv4 loopback `127.0.0.1`, печатает в `stdout` стартовую строку JSON с полями `base_url` и `dashboard` и корректно освобождает порт по `Ctrl-C` (код `130`). Доступны только `GET` и `HEAD` на `/group-dashboard.json`, `/widgets.json`, `/widgets/<псевдоним>.json` и `/shields/<псевдоним>.json` с точным заголовком `Host: 127.0.0.1:<порт>`, без `Origin`, CORS, лишних параметров, логов, путей, адресов, имён групп и подробностей ошибок. Снимки перечитываются при изменении файлов или истечении срока действия (не дольше секунды кэша), а при повреждении или устаревании данных прошлый успех не отдаётся. Статические флаги вывода (`--format`, `--write`, `--keep`, `--badges`, `--history`) с `--serve-port` несовместимы.

Для локальных Homepage, Homarr и Dashy на той же машине используйте опциональные краткие пути без открытия новых портов: `http://127.0.0.1:8910/widgets.json` (`{"schema": 1, "groups": {"g3f0c9a1d2b4e5f60": {"state": "working", "working": 2, "assigned": 3, "age_seconds": 600}}}`) и `http://127.0.0.1:8910/widgets/<псевдоним>.json` (`{"state": "working", "working": 2, "assigned": 3, "age_seconds": 600}`), а также уже имеющиеся `http://127.0.0.1:8910/group-dashboard.json` и `http://127.0.0.1:8910/shields/<псевдоним>.json`. В ответе виджетов нет IP, имён групп, путей, секретов, ярлыков, URL, портов, размеров бюджетов и внутренних ошибок; при отсутствии, просрочке или недоступности замеров `working` и `age_seconds` равны `null`, реальный замер `0` сохраняется как `0`, ошибка чтения отчёта даёт `503`, неизвестный псевдоним — `404`. Настраивайте серверные HTTP/JSON-запросы на том же хосте без заголовка `Origin`.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
