# Watch existing checks and resume reading results

Use `watch-jobs` with 1–50 distinct IDs from your own `run`, `check`,
`recheck` or `quick-test` jobs. The client only reads the local
[control API](api.md). It never submits, resumes or cancels work.
To [inspect a saved wait offline](#inspect-a-saved-wait-offline), you
only need the private checkpoint file. Choose 1–20 jobs for
[saved private HTTPS digests](#read-saved-private-https-digests) or one
job to [inspect interrupted paths](#read-interrupted-paths-for-one-service).

Use a trusted Workbench listener on `127.0.0.1` and supply its scoped API
key through `PROXY_WORKBENCH_KEY`. Grant `jobs.read` for the relevant
collections and pools to [inspect recovery](#inspect-recovery-for-several-jobs)
or [follow forecasts](#follow-run-forecasts).
All modes that read results also require `read.results` and
`read.results.detail`. There is
no key argument, host override, redirect handling or environment proxy.
The API enforces the key's visibility on every request. It does not attest
who submitted a job. Select only your own IDs and use a narrow scope.

## Follow two jobs

Replace the example IDs with the IDs returned by your API. Use a private
local directory you already own for the cursor file.

```sh
./run.sh watch-jobs --job job-001 --job job-002 \
  --resume "$HOME/checks.cursor" --format jsonl --max-seconds 300
```

Repeat the same command after interruption. Keep the port, workspace
and set of IDs together. Use a new cursor file for a different workspace,
a retry with a new job ID or a separate consumer. A paused job can keep
the reader waiting until the time limit. Press Ctrl-C to stop watching.

For progress and page counts, omit `--format jsonl` or use
`--format summary`. Both formats write one JSON object per line.

* `jsonl` emits one `check.result` per measurement in completion order
  within each job. Use the pair `(job_id, seq)` for deduplication.
  Journal sequence numbers can have gaps. For example,
  `{"type":"check.result","job_id":"job-001","seq":19,"state":"done","reused":false,"passed":true}`.
  Optional fields include `confirmed`, `checked_at`, `valid_until`,
  `latency_ms` and `min_target_reliability`.
* `summary` emits a `progress` row for each changed job and a `results`
  row per delivered group with `count`, `first_seq`, `last_seq`, `passed`,
  `failed` and `reused`. Pass and fail counts require an explicit verdict.
  A reused observation has no new verdict. Progress counts describe the
  queue, and the result stream excludes removed collection members.

For [staged TXT runs](api.md#poll-several-jobs-in-one-snapshot), the
`progress` row also includes `staged`. Read `staged.bytes_remaining`
and `staged.candidates_remaining` to follow collection before and during
checks. For a saved position inside a file, `staged.current.index` starts
at 1 and `staged.current.candidates_saved` counts rows in that file.
Older checkpoints can lack candidate counts. Progress alone never moves
the result cursor.

By default both formats discard addresses, credentials, item IDs and free text.
Treat job IDs and timestamps as private. A cursor advances in either
format. Use separate files if you want both views of the same history.

## Read saved private HTTPS digests

**After 3.2.0, from source.** Choose 1–20 distinct job IDs from Jobs.
Use an API key with `jobs.read`, `read.results` and `read.results.detail`
for your collections and pools. To inspect one job, supply just one
`--job`. To inspect several in the same snapshot, run

```sh
./run.sh watch-jobs --job job-001 --job job-002 --snapshot-digest --max-requests 1
```

This prints one `digest.snapshot` JSON line and exits. Each poll uses one
[batch GET](api.md#explain-saved-private-https-checks) with `ids` and
`digest=true`. No service or proxy is contacted. The client never requests
event pages or addresses, retries a check or changes a job. Use summary
format without cursors, match options, forecasts or recovery modes.

Read `jobs` in request order. Each entry has the supplied `job_id` and
a `status`. Exit 0 means the read succeeded, even when `visible` is zero.
An absent, hidden or ineligible job has status 404 and only the code
`E_STATE_NOT_FOUND` alongside those fields. Only status 200 jobs contribute
to `totals`. The API considers the latest 20 eligible private checks,
rechecks and runs in scope. It requires a saved HTTPS queue of at most
500 entries and a recorded interruption for a paused job.

For a 200 entry, check its state and read `digest` as follows.

* `finding` describes the selected queue. `queue.confirmed` counts unexpired
  passes across all services. `queue.pending` counts entries awaiting a
  verdict. `queue.fresh` also applies the short observation window.
  For a recorded stop see `service` and `http_status`, or those fields
  inside `pause`. A `wait_until` in Unix seconds never authorizes a retry.
* `services[].service` starts at 1 in profile order. For each service read
  `history.finding`. A `repeated_path` identifies the same failing path by
  its `failed_item` position in the selected queue. A `repeated_service`
  identifies one service failing on the same paths while others passed.
  `repeated_shared` covers every path and service. `paths_recovered`
  means all paths passed after a failure. For example, `failed_paths` of
  `[4,4,0]` shows the oldest job first and one successful job at the end.
  `unknown` means the evidence cannot establish a pattern.
* `digest.history.jobs` counts comparable jobs, including the selected job
  when eligible. Compare with `fresh_jobs` when present. Expired results
  can still explain history. No direct comparison confirms a cause.
  A service's `attempts` counts settled requests in this job. Its optional
  `runs` reports interruptions and recoveries within the job and can
  include provisional attempts. Reused search results add no requests.

To keep reading after jobs finish, run

```sh
./run.sh watch-jobs --job job-001 --digest --wait-s 5 --max-seconds 120
```

The client waits locally between polls and sends the ETag with the next
request. An unchanged 304 prints nothing. Each changed line replaces the
**whole group**, including any jobs that just became unavailable. Validity,
waits and access can change without a queue event. On access denial discard
previous results. A malformed response stops the read before that snapshot
is printed. The usual [limits](#limits-and-exit-status) apply even after
all jobs finish. Stop with Ctrl-C or expect exit 3 at a limit.

In Python the one-shot call also returns the printed dictionary. Use a
private text stream to keep it off stdout.

```python
from io import StringIO
from proxy_workbench.watch_jobs import watch_jobs

async def read_group(ids):
    report = await watch_jobs(ids, snapshot_digest=True, max_requests=1, output=StringIO())
    return report["jobs"]
```

Use `await watch_jobs(ids, digest=True, wait_s=5, max_seconds=120)` for
updates. Cancelling the task stops polling. Limits raise `WatchError`.

## Read interrupted paths for one service

**After 3.2.0, from source.** Choose one interrupted private HTTPS job
from Jobs. With the same key as for a digest, supply the one-based service
number in profile order. For example, to inspect service 2 once, run

```sh
./run.sh watch-jobs --job job-0123456789abcdef --snapshot-paths 2
```

Read the single `paths.snapshot` line. Inside `path_recovery`, compare
`counts.recovered`, `counts.still_failing` and `counts.unconfirmed` with
`total`. Each row in `items` refers to an original queue position on that
service. If a service-wide recovery reports one recovered path and two
unconfirmed paths, only the first has evidence of a complete later pass.
Use `first_failure`, `last_result` and `last_pass_run` to identify a repeated
failure after a pass. Comparisons restart after the last gap in
`unavailable_runs`. See the [API field guide](api.md#read-interrupted-paths-for-one-service)
for stop codes, deadlines and limits of the evidence.

To keep watching after a job finishes, use `--paths 2 --wait-s 5` in
place of `--snapshot-paths 2`. Each new line replaces the entire previous
report. The client checks page one with its ETag. HTTP 304 prints nothing.
Both modes read saved data only, use summary format and take no match,
cursor or other view options. They never start a check or follow a successor.

```python
from io import StringIO
from proxy_workbench.watch_jobs import watch_jobs

async def interrupted(job_id, service):
    report = await watch_jobs([job_id], snapshot_paths=service, output=StringIO())
    return report["path_recovery"]
```

Use `paths=service` for repeated reads. Budget up to five GETs for 500
paths at the default page size, more with a smaller server limit.
Each page is capped at 32 KiB and each complete output line at 96 KiB.
`--max-bytes` limits cumulative response bytes and separately limits
cumulative output bytes. `--max-events` counts printed paths, charging
one for an empty report. If any page fails, no part of the new report
is printed. On `stale_snapshot` read again from the beginning. On
`access_denied` or `job_unavailable` discard prior reports. An older API
may return `request_refused`. The client never substitutes aggregate counts
for missing path evidence.

## Inspect recovery for several jobs

To see why a protected private search, check, recheck or stored-only run
paused, request one report with a key that has `jobs.read`.

```sh
./run.sh watch-jobs --job job-001 --job job-002 --snapshot-recovery --max-requests 1
```

This prints one `recovery.snapshot` line and exits. Its `jobs` array keeps
the requested order. Each entry has a `job_id`, `kind`, `state`, queue
counts and a `recovery` object. Exit 0 means the read succeeded, even if a
job is blocked. A missing, hidden or malformed job stops the entire read
before output. For long service histories, split the IDs into smaller
groups if the [response size limit](#limits-and-exit-status) is reached.

To follow changes, run

```sh
./run.sh watch-jobs --job job-001 --job job-002 --recovery --wait-s 5 --max-seconds 120
```

The watch prints a `progress` line for each changed job. It keeps reading
through pauses until every job ends, a limit is reached or you stop it.
Both commands use one `GET /v1/jobs/progress?ids=job-001,job-002&recovery=true`
snapshot per poll. A wait can expire without a new queue event. A
conditional 304 produces no output. In Python, call
`await watch_jobs(ids, snapshot_recovery=True)` or
`await watch_jobs(ids, recovery=True)`.

| `recovery.status` | `recovery.can_resume` | How to read the report |
| --- | --- | --- |
| `eligible` | `true` | The paused job passed the latest review. A separate authorized resume still requires the worker to check again. |
| `wait` | `false` | Wait and read again. If present, `until` is this job’s deadline in Unix seconds. A shared delay can keep the job waiting after that time or without a visible deadline. |
| `changed` | `false` | The original queue, evidence, profile or local rules could not be verified. |
| `rate`, `spent` | `false` | A service rate limit or exhausted budget blocks continuation. |
| `history` | `false` | The job ended. A search can reach its goal with unfinished queue entries. |
| `not_recorded` | `null` | There is no protected interruption report for this job and state. |

Where available, `pause_reason` identifies a user pause or heartbeat
timeout. `recovery.stop_reason` describes the latest recorded interval.
Read `unfinished` for the queue count and `recovery.remaining` for known
request, byte and active-second balances. `recovery.services` follows
target order and shows the saved findings, incidents and recoveries
[for each service](../vpn/target-health.md#follow-one-service-across-continuations).

Both modes use summary output only. They never fetch measurements or
addresses, start checks, retry jobs or lift pauses. Use them separately
from `--eta`, cursor files and private match options.

## Follow run forecasts

```sh
./run.sh watch-jobs --job job-001 --job job-002 --eta --wait-s 12
```

With `--eta` the client makes one
[batch progress request](api.md#poll-several-jobs-in-one-snapshot)
per poll using `eta=true`. Each changed job prints one `progress` line.
Only `run` jobs include an `eta` object. Other supported jobs still show
their queue counts. A saved forecast can change without a new queue event.
The client reuses the ETag and prints nothing for an unchanged HTTP 304.

* `eta.eta_goal_s` estimates seconds to the requested count and
  `eta.eta_queue_s` estimates seconds to finish checking the queue.
  Check `eta_goal_reason` or `eta_queue_reason` for a null estimate.
  For example, `paused` excludes time spent waiting and
  `awaiting_checkpoint` can mean a new queue event overtook the sample.
  Reused results never increase `checks_per_s`.
* `eta.staged.eta_read_s` estimates seconds left to read staged TXT files.
  Zero means the files were read. Checks may continue. For a null value,
  see `eta_read_reason` alongside it. A positive `budget_shortfall_bytes`
  means the byte allowance cannot cover the unread part. Reading and
  checking can overlap, so adding their forecasts can overstate the wait.

This summary mode uses only `jobs.read`. It never requests measurements
or updates a cursor. Use it separately from `--resume`, `--format jsonl`
and private match options. In Python pass `eta=True` to `watch_jobs`.
The watch follows `eta.state` for runs, including later CLI batches that
can remain active after the first job finishes. It keeps waiting through
pauses within the usual [limits](#limits-and-exit-status).

For a single [run forecast](api.md#estimate-remaining-work), request
`GET /v1/jobs/{id}?eta=true` or run
`proxy-workbench run-eta --data ./data --job JOB_ID` on the service host.
The local command prints the contents of `eta` directly.

## See partial results of one private search

After [submitting your private search](api.md#find-matches-in-an-approved-private-collection),
use its returned job ID and a key with `jobs.read`, `read.results` and
`read.results.detail` for that collection. **This option prints private
addresses to stdout.** Use a private terminal and keep the output out of
shared logs.

```sh
./run.sh watch-jobs --job "${job_id:?}" --matches --wait-s 12 --max-seconds 45
```

With exactly one `--job`, `--matches` adds a `matches` line in either
format before the usual measurements. The first snapshot can be empty.
Each changed list **replaces** the previous one, including when `found`
drops to zero. The line contains `job_id`, `as_of`, `found`, `missing`,
`reused` and `items`. Each item carries a credential-free `proxy`,
`country` (possibly null), `checked_at`, `valid_until` and `reused`.
Times are Unix seconds. Check `valid_until` again before use. A result can
expire or leave the collection while the check is still running.

The first `GET /v1/jobs/{id}?progress=true&matches=true` returns immediately.
With a weak ETag the client [waits for changes](api.md#poll-the-results-of-a-private-job)
using `If-None-Match` and `wait_s`. Set `--wait-s` to 1–15 seconds per
request (default 12). A completed check or an expired match can wake the
client early. An unchanged `304` prints nothing and makes no result request.
An untagged response clears the validator and the client falls back to
half-second polling. A changed sample time alone does not repeat the list.
An error stops the read without replaying an old answer.

`--resume` and `--max-events` still apply to measurements. Match snapshots
use the same request, time and byte limits but never advance the cursor.
Restarting with `--matches` requests a new snapshot even when all earlier
measurements have been delivered. In Python use `matches=True`.

### Select stable addresses from saved checks

Add `--stable-only` to `--matches`, `--batch-matches` or `--snapshot-matches`.
For example, to take two distinct stable addresses from two private jobs,
run

```sh
./run.sh watch-jobs --job job-001 --job job-002 --snapshot-matches \
  --stable-only --until-unique 2 --min-per-job 1 --sort latency
```

Only finished members of the approved queues can qualify. The API uses
saved checks visible to your key for the same private collection, profile
revision, network and access. It requires at least five confirmed checks
in the last seven days, at least 80% passes among the latest ten and
a latest confirmed result that passed less than 24 hours ago. Missing
or ambiguous evidence can leave a shortfall. No new checks run.

The filter applies before each queue goal, `--match-limit` and any union.
It leaves progress and measurement events unchanged. A filtered selection
includes `stable_only: true`. If present, `history_until` is the exclusive
Unix time to refresh the selection, even an empty one. A past failure
can age out and change the list. Check each measurement's `valid_until`
separately. Only that deadline uses `--min-valid-seconds`.

Use the same filter when resuming a saved wait. If the rating expires
during delivery, discard the output marked by `matches_expired` and
request a fresh snapshot. In Python pass `stable_only=True` to `watch_jobs`
with a matches mode.

### Select by measured latency

With either address option, add `--sort latency` to see the fastest
current addresses first. Unknown timings follow measured ones. Within a tie the API lists
reused items first and sorts each group by address. Use
`--max-latency-ms 150` to require a measured latency of at most 150 ms.
The limit accepts fractions and must be greater than zero and at most
600000. Either option includes `latency_ms` when available.

Both options work independently and with `--until-matches` or
`--until-unique`. The API applies
them to eligible measurements before each queue limit and the original
search goal. They leave the worker's stopping rule, progress and the
`check.result` stream unchanged. For example, to take the first two
qualifying addresses as soon as both are available, run

```sh
./run.sh watch-jobs --job "${job_id:?}" --matches --until-matches 2 \
  --sort latency --max-latency-ms 150 --min-valid-seconds 60
```

In Python pass `sort="latency"` and `max_latency_ms=150` alongside
`matches=True`. A later check may yield a faster address after the reader
has exited.

For short ranked lists from long queues, the API can avoid decoding
measurements that cannot win. Simultaneous readers can [share a ranking](api.md#concurrent-reads-of-a-running-job)
without sharing permissions, time limits or the cursor file.

### Select by remaining lifetime

Add `--min-valid-seconds S` to either address option for a continuous
watch or to `--matches` for a single complete selection. Use a whole
number from 0 through 86400.
For example, to see results with more than two minutes left, run

```sh
./run.sh watch-jobs --job "${job_id:?}" --matches --min-valid-seconds 120 --wait-s 5
```

Use a matching version of the server. It [applies the cutoff](api.md#require-time-left-before-selecting-a-job-result)
before limiting the list, so a later fresh result can replace one that
expires too soon. The client checks again using the local clock. Progress
and measurement events still cover all rows. This option does not extend
the original job or its deadlines. For a saved wait use the same value
when resuming. In Python pass `min_valid_seconds=120` with `matches=True`.

## Take one private snapshot

For one or more approved jobs, use [one HTTP snapshot](api.md#read-private-matches-for-several-jobs-together)
to get the current lists and exit. This prints private proxy addresses.
Keep output away from shared logs.

```sh
./run.sh watch-jobs --snapshot-matches --job "${first_id:?}" --job "${second_id:?}" \
  --match-limit 20 --sort latency --max-latency-ms 150 --min-valid-seconds 60 \
  --max-requests 1
```

In Python use `await watch_jobs([first_id, second_id], snapshot_matches=True,
match_limit=20, max_requests=1)`. The client writes one `matches.snapshot`
JSON line with a common `as_of` and a `jobs` array in request order.
Each job has its `job_id`, current `items`, `found`, `missing`, `reused`
and `progress`. A short list is valid. Inspect `missing` for each job.
The client validates all rows before printing. An unavailable job,
malformed response or lack of access stops the request without partial output.

The optional `--match-limit` sets a smaller goal for each read. The API
allows up to 50 IDs and 1000 addresses in total. The client's response
limit of 256 KiB also applies. Lower the goal or split large requests if
needed. This mode reads no event pages and does not accept `--resume`.
Match checkpoints require `--until-matches` or `--until-unique`. For continuous updates use
`--batch-matches`.

### Find addresses that passed every selected service

**After 3.2.0, from source.** Suppose one private search checked your
calendar and another checked your document service. Use their job IDs
to request addresses that still have a current pass in both selections.

```sh
proxy-workbench watch-jobs --job job-001 --job job-002 \
  --snapshot-matches --intersection-want 2 --sort latency \
  --max-latency-ms 150 --min-valid-seconds 30
```

This reads [one API snapshot](api.md#read-addresses-shared-by-private-jobs)
using the key and permissions above. It never schedules a check. Choose
2–8 private search jobs in the same collection. Each must allow at least
the number you request. The input lists together may contain up to 1000
entries. Use `--match-limit` to restrict each list before comparison.
A small limit can hide common addresses. The report marks `at_limit` when
at least one list reached its cap.

- On exit 0, `ready` is true and `items` contains the requested number.
  Each entry uses the same address and protocol in every job. With
  `--sort latency`, lower *worst* times rank first. A 150 ms limit must
  be met in every job. `valid_until` is the first expiry. `--stable-only`
  applies to each selection separately.
- On exit 4, the JSON line contains `found` and `missing` with an empty
  `items` array. Diagnostics go to stderr. Check the original jobs and
  review the cap before trying again.
- This is a single snapshot. Do not combine it with wait goals,
  `--min-per-job` or a checkpoint. Only a server that implements this
  request can return a result. The reader never merges earlier snapshots.

Python callers can keep the validated result in memory.

```python
from proxy_workbench.watch_jobs import NotModified, read_match_intersection


async def read_common(calendar_job, documents_job, previous=None):
    snapshot = await read_match_intersection(
        [calendar_job, documents_job], intersection_want=2, sort="latency",
        max_latency_ms=150, min_valid_seconds=30,
        etag=previous.etag if previous is not None else None, wait_s=2,
    )
    return previous if isinstance(snapshot, NotModified) else snapshot
```

Reuse an ETag only with the same jobs, permissions and options. A
`NotModified` result preserves the original sample time. Check `ready`
and each `valid_until` again before use. If you request stable matches,
also check `history_until` when present. Keep the results private.

### Wait for every selected job

Add `--until-matches N` to `--snapshot-matches` when your application
needs N usable results from **each** job at the same time.

```sh
./run.sh watch-jobs --job "${first_id:?}" --job "${second_id:?}" \
  --snapshot-matches --until-matches 5 --sort latency \
  --max-latency-ms 150 --min-valid-seconds 120 --max-seconds 45
```

In Python use `await watch_jobs([first_id, second_id], snapshot_matches=True,
until_matches=5, sort="latency", max_latency_ms=150, min_valid_seconds=120,
max_seconds=45)`. The client requests one whole group at a time. A weak
ETag lets the server wait for a change in any job. Until all jobs meet
the goal together, nothing is printed. A result that disappeared from
an earlier snapshot cannot complete the group. No events or cursors are
read. A proxy can match more than one job.

Choose N no larger than any job's approved goal. The number of IDs times
N must not exceed 1000. Omit `--match-limit` or use the same N.
Exit 4 means a terminal job has too few current matches. A shared time,
request or byte budget ending first gives exit 3. Use only output with
exit 0. If the output stream stalls until a measurement expires, the
command reports `matches_expired` with exit 2. Discard the entire line.
Check validity again when you use the results.

### Wait for distinct addresses across jobs

Use `--snapshot-matches --until-unique N` when any of the selected jobs
can supply the addresses. For example, one job could supply all five,
or two jobs could supply three and two.

```sh
./run.sh watch-jobs --job "${first_id:?}" --job "${second_id:?}" \
  --snapshot-matches --until-unique 5 --sort latency \
  --max-latency-ms 150 --min-valid-seconds 120 --max-seconds 45
```

In Python use `await watch_jobs([first_id, second_id], snapshot_matches=True,
until_unique=5, sort="latency", max_latency_ms=150, min_valid_seconds=120,
max_seconds=45)`. Both formats print one private `matches.union` JSON line
and the Python call returns `None`. For in-memory results, use
[`read_match_union`](#read-a-typed-union-in-python) for one read or
[`watch_match_union`](#watch-a-typed-union-in-python) for updates.
The line contains the common `as_of`,
`found` equal to N, `missing` equal to zero, a `reused` count and exactly N
`items`. Each item includes the source `job_id` alongside its match fields.

By default the client asks the [group API](api.md#read-one-set-of-distinct-private-addresses)
for just the N selected addresses. While the group falls short, the API
sends counts and progress without addresses. The client checks the source
jobs, addresses, counts, order, quotas and remaining lifetime before printing.
It uses one ETag for the exact group and filters. An unchanged response
prints nothing.

Selection follows command order and keeps the first occurrence of each
full `proxy` address, including scheme and port. With `--sort latency`
all candidates are ranked together before removing duplicates. Lower measured
times win, unknown times come last and ties follow the API's reused-first
and address order. Equal copies keep the earlier job's measurement.

Choose N from 1 through 1000. The per-job `--match-limit` defaults to N.
Each job's approved goal still applies. The sum of the effective limits
must cover N. The API accepts at most 1000 returned addresses before
deduplication. Reduce `--match-limit` if the group would exceed that cap.
A lower limit can hide results behind duplicates. Use only one of
`--until-unique` and `--until-matches`.

Every address must qualify in the same response. If even one job is
unavailable, the whole read fails without printing the others. An empty
completed job does not stop a wait while another job can still contribute.
Exit 4 means all jobs have ended and the current selection falls short.
The group shares one deadline and request and byte budgets. Use the line
only on exit 0 and recheck each `valid_until` before use.

The client can still select locally from one full set of per-job lists.
If only one request remains when starting or resuming, it requests these
lists immediately so it can replace a result that expires before output.
It also requests fresh lists if a selected address expires locally, if an
older API explicitly rejects the new query parameters, or if a quota
shortfall involves both finished and active jobs. In the last case, the
lists show whether the finished jobs can meet their minima together.
Switching formats discards the ETag. Both requests and both response
bodies count against the same limits. Access errors and invalid responses
stop the wait.

### Read a typed union in Python

Use `await read_match_union(...)` for one [compact group request](api.md#read-one-set-of-distinct-private-addresses)
to the local control API. It reads `PROXY_WORKBENCH_KEY` on every call,
writes nothing to stdout and keeps no cache. Use the same scoped key and
private jobs as above. Pass `api_port` if the listener uses a port other
than 8765.

```python
from proxy_workbench.watch_jobs import NotModified, read_match_union

async def pair_from_two_jobs(first_id, second_id, api_port=8765):
    ids = [first_id, second_id]
    options = dict(api_port=api_port, until_unique=2, min_per_job=1, match_limit=5,
                   sort="latency", max_latency_ms=150, min_valid_seconds=60)
    result = await read_match_union(ids, **options)
    if not isinstance(result, NotModified) and not result.ready and result.etag:
        result = await read_match_union(ids, etag=result.etag, wait_s=5, **options)
    if isinstance(result, NotModified) or not result.ready:
        return ()
    return result.items
```

An HTTP 200 returns a frozen `MatchUnion` with `as_of`, `ready`, `found`,
`missing`, `reused`, `items` and optional `etag`. When ready, `items` is a
tuple of exactly `until_unique` distinct `MatchItem` values. Each has
`job_id`, `proxy`, `country`, `checked_at`, `valid_until`, `reused` and
optional `latency_ms`. Keep these values private and recheck the remaining
lifetime before use. On a shortfall, `ready` is false and `items` is empty.
Check `ready` even if `missing` is zero. A job may lack its required share.
`all_terminal` means every selected job has ended. The `final` property
is true when the selection is ready or all jobs have ended.

Pass the returned `etag` unchanged for the same workspace, key, ordered
IDs and options. A conditional GET may wait 0–15 seconds (`wait_s`, default
0). HTTP 304 returns `NotModified` with only `etag`. An untagged 200 clears
the validator. Each 200 replaces the whole previous selection.

Each call makes one GET, with no retries or fallback to per-job lists.
The same 256 KiB response limit applies. The example makes a second
call only after a shortfall with a validator.
Failures raise `WatchError`. Examples include `access_denied` for a revoked
permission, `job_unavailable` for a hidden or missing job, `invalid_response`
for inconsistent results and `matches_expired` when an address loses its
required lifetime in transit. Discard prior results on error.

### Watch a typed union in Python

Use `async for` to receive the first `MatchUnion`, changes in the number
of distinct candidates and a final snapshot. The first snapshot may
already be final. The iterator writes nothing to stdout.

```python
from proxy_workbench.watch_jobs import watch_match_union

async def wait_for_pair(first_id, second_id, on_progress, api_port=8765):
    async for result in watch_match_union(
        [first_id, second_id], api_port=api_port, until_unique=2,
        min_per_job=1, sort="latency", min_valid_seconds=60, max_seconds=45,
    ):
        on_progress(result.found, result.missing)
        if result.final:
            return result.items if result.ready else ()
```

Success ends the watch immediately, even if jobs are still running.
If all jobs end before the selection qualifies, the last snapshot has
`final=True`, `ready=False` and empty `items`. A quota conflict can leave
`missing=0` throughout the wait. The final snapshot is delivered even
when the count stays the same. Counts can fall as measurements expire.
Each update comes from a single compact read. Addresses never accumulate
across reads.

The iterator handles ETags and skips HTTP 304 and progress-only changes.
Keep the same API key for the entire watch. Each conditional request can
wait up to `wait_s` seconds (0–15, default 12). The watch allows up to
`max_requests` GETs (1–1000, default 120), including 304s.
`max_seconds` (over 0 through 3600, default 300) covers the whole watch,
including time spent handling updates. A limit raises `WatchError` with
`request_limit` or `time_limit`. If the deadline passes while handling an
update, the next read raises the error. Other read errors also propagate.

Break the loop to stop between updates. No request runs in the background.
To interrupt an active read, cancel the consuming task with `task.cancel()`
and await it. Cancellation closes the request and propagates
`asyncio.CancelledError`. Stopping the watch leaves the jobs running.

### Resume a typed union watch in Python

Use `match_checkpoint=path` once with a new file in a private local
directory. After an interruption, pass `resume_matches=path` instead.
Close the first iterator before restarting. The example uses
`aclosing` to release the file lock even on an early return.

```python
from contextlib import aclosing
from proxy_workbench.watch_jobs import watch_match_union

async def follow_pair(ids, path, on_progress, *, restart=False):
    stream = watch_match_union(
        ids, until_unique=2, min_per_job=1, max_seconds=300,
        max_requests=40, max_bytes=2 * 1024**2, retries=2,
        match_checkpoint=None if restart else path,
        resume_matches=path if restart else None,
    )
    async with aclosing(stream):
        async for result in stream:
            if result.final:
                return result
            on_progress(result.found, result.missing)
```

Call `follow_pair(..., restart=True)` with the same workspace, key, port,
ordered jobs, filters, goals and limits. Resume always starts with a fresh
authorized compact GET without an ETag. The reader checks the group
identity, sample time and per-job journal positions against the last
validated reply. It skips an unchanged intermediate count, but yields a
final success or terminal shortfall even if the count never changed.

The [private file rules](#continue-an-interrupted-wait-for-matches) apply.
Time away, previous requests, response bytes, retries and pending retry
delays count toward the original limits. With a file, `max_bytes` defaults
to 8 MiB and `retries` to 3. Without a file, the default is no retries
and only the 256 KiB per-response cap. In either mode you can set a total
byte budget (1 byte through 64 MiB) and retry count (0–10). Exhaustion
raises `WatchError` with `byte_limit` or `retry_limit`. Exhausted retries
close the file.

`watch_match_union` records the intermediate count immediately before yielding and
closes the checkpoint before yielding the final result. A crash between
that write and processing the update can lose the update. For recovery
after a handler failure, [acknowledge processed updates](#acknowledge-processed-updates-in-python).
The file stores no addresses, job IDs, keys, ETags or response bodies. You can
[inspect it offline](#inspect-a-saved-wait-offline) with the CLI.
Only `watch_match_union` can resume this file. After completion, choose
a new file for a separate watch.

### Acknowledge processed updates in Python

Use `consume_match_union` when you need to finish handling each update
before the reader records it as delivered. Pass an async handler that
returns `True` only after its work is durable. The example assumes
`save_update` can safely process the same update more than once.

```python
from proxy_workbench.watch_jobs import consume_match_union

async def consume_pair(ids, path, save_update, *, restart=False):
    async def handle(update):
        await save_update(update)
        return True

    await consume_match_union(
        ids, handle, until_unique=2, min_per_job=1, max_requests=40,
        match_checkpoint=None if restart else path,
        resume_matches=path if restart else None,
    )
```

The handler receives one `MatchUnion` at a time, including the final
success or terminal shortfall. No read runs while it works. Any return
value other than `True` raises `WatchError('ack_required')`. Handler
exceptions and cancellation propagate. The reader releases the lock and
leaves the update pending. After the final acknowledgement the reader
closes the checkpoint and returns `None`.

Use a new private file on the first call. To restart, call the example
with `restart=True` and the same options. Only `consume_match_union` can
resume this file. The [iterator's budgets and identity checks](#resume-a-typed-union-watch-in-python)
apply. Leave time, requests and bytes for a fresh authorized read on
restart. Without that read the handler receives nothing.

* An unacknowledged intermediate count is delivered with its original
  `as_of` and no addresses. A newer count or a final snapshot follows
  after acknowledgement. Counts that changed between reads can be missed.
* For an unacknowledged final result the file stores only a pending
  marker alongside the usual checkpoint data. The reader delivers the
  current selection on restart. Addresses may have changed, and the watch
  may continue if the jobs are active and the selection now falls short.
  Recheck `valid_until` before using private addresses.
* A crash after the handler saves its work but before the acknowledgement
  reaches disk can cause a repeat. Make writes idempotent.

### Require a minimum contribution from each job

Add `--min-per-job M` to `--snapshot-matches --until-unique N` to require
at least M of the N distinct addresses from **each** selected job. For
example, the following wait needs five addresses, with at least two from
each job. Either job can supply the fifth.

```sh
./run.sh watch-jobs --job "${first_id:?}" --job "${second_id:?}" \
  --snapshot-matches --until-unique 5 --min-per-job 2 \
  --sort latency --min-valid-seconds 60 --max-seconds 45
```

In Python use `await watch_jobs([first_id, second_id], snapshot_matches=True,
until_unique=5, min_per_job=2, sort="latency", min_valid_seconds=60,
max_seconds=45)`. The same private `matches.union` line reports the
chosen source in each item's `job_id`.

Each address counts once. If the first job has A and B and the second
has only A, a minimum of one assigns B to the first job and A to the
second. The reader can change several assignments to meet all minima.
It then fills any remaining places in the usual order, skipping reserved
addresses. The final list follows that order and keeps the measurement
from the assigned job, even if another job had a faster copy.

M must be a positive integer within every job's approved goal and the
per-job read limit. M times the number of jobs must fit within N.
The reader uses only the filtered candidates returned in one authorized
snapshot. A low `--match-limit` can hide alternatives. Exit 4 also applies
when finished jobs cannot meet their minima together, even if another
job is still running. No partial selection is printed.

### Resume a group wait

Choose a new checkpoint in a private local directory. To keep the same
wait across interruptions, run the first command once. Run the second
only after an interruption.

```sh
./run.sh watch-jobs --job "${first_id:?}" --job "${second_id:?}" \
  --snapshot-matches --until-matches 5 --min-valid-seconds 120 \
  --max-seconds 300 --match-checkpoint "$HOME/group.wait"

./run.sh watch-jobs --job "${first_id:?}" --job "${second_id:?}" \
  --snapshot-matches --until-matches 5 --min-valid-seconds 120 \
  --max-seconds 300 --resume-matches "$HOME/group.wait"
```

For a distinct-address wait, replace `--until-matches 5` with
`--until-unique 5` in both commands. Keep the same per-job limit and,
if used, the same `--min-per-job` value in both commands.
The checkpoint stores no addresses. Every restart repeats the whole
selection and deduplication on a fresh response.

Keep the same workspace, API key, port, job IDs **in order**, filters
and limits. Use a server that supplies [`match_scope`](api.md#read-private-matches-for-several-jobs-together).
The first GET after a restart requests the whole group without an ETag.
After the first validated snapshot, the reader checks the workspace and
job identities, the common sample time and each job's journal position.
A replaced job or a rollback stops the wait before output. Only current
results from one response can satisfy the goal.

In Python add `match_checkpoint=path` to the group call above, then use
`resume_matches=path` in its place. Success writes one `matches.snapshot`
line for a per-job goal or one `matches.union` line for a distinct-address
goal and returns `None`. The [checkpoint rules](#continue-an-interrupted-wait-for-matches)
apply to the whole group, including time away and all previous requests.

## Follow several private searches

Use `--batch-matches` for 2–50 distinct private search jobs of your own.
**Both output formats print private addresses.** Keep stdout private.
Omit both address options to watch measurements alone.

```sh
./run.sh watch-jobs --job "${first_id:?}" --job "${second_id:?}" \
  --batch-matches --sort latency --max-latency-ms 150 --min-valid-seconds 60 \
  --format jsonl --resume "$HOME/searches.cursor"
```

In Python use `await watch_jobs([first_id, second_id], batch_matches=True,
sort="latency", max_latency_ms=150, min_valid_seconds=60)`. The call
streams records and returns `None` on success.

Each job emits its own initial `matches` record, then replacements only
when its selection changes. Use `job_id` to replace just that job's list,
even when it becomes empty. Jobs can report in any order. Filters apply
independently to each search. The client checks remaining lifetime again
before writing. Check `valid_until` before use, including after a job has
finished and its updates have stopped. Access failure stops the whole
watch. Discard earlier selections in that case.

Each job has its own conditional GET and ETag. Up to four requests can
run at once. With more than four jobs left, the client skips long waits
and polls unchanged selections at half-second intervals. With four or
fewer it waits up to `--wait-s` per tagged read, shortened to the next
local validity cutoff. A slow job can still be waiting while another
delivers results. Finished jobs leave the watch after their results drain.

All jobs share one deadline and all request, retry, byte and event limits.
Allow at least one request per job for the first snapshots, plus requests
for result pages and updates. Only measurements count toward `--max-events`
and advance `--resume`. Restarting reads all selections afresh.
For a shared goal, switch to [a snapshot wait](#wait-for-every-selected-job).
Match checkpoints work with `--until-matches` in the single-job and
group snapshot modes, and with `--until-unique` in the group snapshot mode.

## Stop after the first N current matches

Use `--matches --until-matches N` with one private job to get a single
usable list as soon as the job has enough results. The job keeps running.
For example, to wait up to 30 seconds for two addresses with more than
one minute of validity left, run

```sh
./run.sh watch-jobs --job "${job_id:?}" --matches --until-matches 2 \
  --min-valid-seconds 60 --max-seconds 30
```

Both formats print one private `matches` line on success. It contains
the first N qualifying items in API order from **one** snapshot.
`found` is N, `missing` is zero relative to this request and `reused`
counts the selected items. The client checks `valid_until > local time + S`
immediately before writing. It uses one current server response.
N must be 1–1000 and within the original search goal. The optional
`--min-valid-seconds S` accepts 0–86400 and defaults to zero.

The reader skips progress output and the measurement stream, so there
are no partial lists or measurement acknowledgments. A supplied
`--resume` cursor is checked and stays in place. `--max-events` counts
only measurements. Request, byte and time limits still apply.

Exit 0 in this mode means the list was delivered. Exit 4
(`match_shortfall`) means the job ended with too few qualifying matches.
Limits still return 3 and errors return 2. Check the exit code before
using the line. A slow output stream can receive bytes before a failed
flush, a deadline or `matches_expired` during delivery. Discard the
output in that case. Check validity again when using the addresses.

In Python the same call writes the line and returns the decoded record.
Use a private output stream to keep addresses off the terminal.

```python
from io import StringIO
from proxy_workbench.watch_jobs import watch_jobs

async def first_pair(job_id):
    result = await watch_jobs([job_id], matches=True, until_matches=2,
                              min_valid_seconds=60, max_seconds=30, output=StringIO())
    return result["items"]
```

As with ordinary reads, failures raise `WatchError`. The error code for
a terminal shortfall is `match_shortfall`.

## Continue an interrupted wait for matches

To keep one wait across client restarts, choose a new file in a trusted
local directory. Start the wait with `--match-checkpoint FILE`.

```sh
./run.sh watch-jobs --job "${job_id:?}" --matches --until-matches 2 \
  --sort latency --max-latency-ms 150 --min-valid-seconds 60 \
  --max-requests 20 --max-seconds 300 --match-checkpoint "$HOME/pair.wait"
```

After an interruption, repeat the command with `--resume-matches FILE`
in place of `--match-checkpoint FILE`. Use the same API key, local port,
ordered job IDs, mode, filters, format and limits. Keep stdout private on both runs.

```sh
./run.sh watch-jobs --job "${job_id:?}" --matches --until-matches 2 \
  --sort latency --max-latency-ms 150 --min-valid-seconds 60 \
  --max-requests 20 --max-seconds 300 --resume-matches "$HOME/pair.wait"
```

The first request after restart is a fresh, authorized GET without an
ETag. It checks each job's identity, scope and journal position against
the last validated snapshot. The reader selects from the new reply alone.
The versioned file holds times and budget counters, retry state, journal
positions, a completion flag and keyed authentication codes. For a group
it also records whether the reader already requested a replacement for
a result that expired in transit. It omits the API key, job IDs,
addresses, ETags and response bodies. The same private file and lock
rules as for measurement cursors apply. Use only one of the three file
options per invocation. In Python use `match_checkpoint=path` for the
first call and `resume_matches=path` for the next one.

The deadline includes time spent away. Requests, response bytes and
retries already spent stay charged. Any outstanding retry delay still
applies. The reader reserves one request and up to 256 KiB before each
GET. An abrupt process kill during the request can leave the unused
part of that reservation charged. An orderly interruption returns unused
bytes. Exhausted request, byte or time limits return 3 across restarts.

A successful flush and final validity check, terminal shortfall or
exhausted retries close the checkpoint. To start a separate wait, use
a new file. A crash between delivery and recording completion can cause
a second delivery on resume. Discard output after any nonzero exit.
Exit 2 covers a missing, existing, malformed, incompatible, changed or
closed checkpoint. For example, `checkpoint_mismatch` means the key,
options, file contents or job identity differ. Check the original
command and workspace before starting another wait.

## Inspect a saved wait offline

After an interruption, check how much of the original wait remains.
Use `--inspect-matches FILE` alone for either a single job or a group.

```sh
./run.sh watch-jobs --inspect-matches "$HOME/group.wait"
```

This reads a private CLI or Python checkpoint without using an API key,
contacting the server, changing the file or spending any requests.
Time away still counts. Keep the checkpoint in a private local directory
and stop the original reader first. A measurement cursor from `--resume`
has a different format.

Exit 0 means the command printed one `matches.checkpoint` JSON line,
even for a closed or expired wait. Check the following fields.

* `mode` is `matches`, `snapshot-matches`, `watch-match-union` (the
  [Python iterator](#resume-a-typed-union-watch-in-python)) or
  `consume-match-union` (the [Python handler](#acknowledge-processed-updates-in-python)).
  Only the handler reports `pending`, a boolean indicating whether an
  update awaits acknowledgement. `bound`
  indicates whether the reader recorded job identity from a validated
  reply. `job_count` is 1 for a single wait. For a group it stays `null`
  until that first reply. Only `snapshot-matches` reports include
  `refilled` for the one replacement read.
* `remaining_seconds` and `retry_after_seconds` round up to whole seconds.
  The reader observes any remaining delay automatically. Both fields
  are `null` if the clock is behind the last update.
* `remaining_requests`, `remaining_bytes` and `remaining_retries` include
  all previous charges. Zero retries still allows a request if the other
  limits permit one.
* `blockers` lists local reasons the wait cannot proceed. Check the
  clock for `clock_rollback`. Start a new wait for `checkpoint_closed`,
  `time_limit`, `request_limit`, `byte_limit` or `retry_at_deadline`
  (the retry delay consumes all time left).

An empty `blockers` list means the local checks passed. The report always
says `"authenticated":false`. A changed file can still look plausible.
Follow `resume_requires` and repeat the original command with
[`--resume-matches`](#continue-an-interrupted-wait-for-matches)
or use `resume_matches=path` in the same Python function, keeping
the workspace, key, port, ordered jobs, mode, options and limits the same.
Only resume verifies the authentication code and requests fresh authorized
results. The report omits IDs, addresses, absolute times, journal positions,
file paths and authentication codes. A missing, busy, unsafe, malformed
or incompatible file gives exit 2 and a fixed error code on stderr.

## What survives a restart

With `--resume FILE`, the client locks a sibling `.lock` file for the
session. The parent directory must exist. On POSIX it must belong to
you and disallow writes by group and others. The cursor file must be a
private regular file. On macOS keep it outside `/Volumes`.
The file holds a schema identifier, port and one result cursor per job.
It contains no key, response body or progress ETag. Use a separate file
for each server even if you reuse a port.

The client flushes each result line or summary group to the text output,
then writes and syncs a temporary file and atomically replaces the
checkpoint. Progress alone never moves a result cursor. A crash between
output and replacement can replay a line. Flushing a pipe does not
acknowledge processing by its reader. Without `--resume`, each invocation
starts from the earliest available result.

By default one conditional `GET /v1/jobs/progress` watches the selection with
`If-None-Match` and `wait_s`. An unchanged snapshot costs no result
requests. After processing a changed snapshot the client can start
the next conditional wait immediately, including while a job is paused.
The client fetches up to 64 events per job per round through
`GET /v1/jobs/{id}/results`. On HTTP 409 it refreshes that job's progress
and replays its stream from the start once per snapshot, skipping already
delivered sequence numbers. Access denial, an unavailable job, a cursor
ahead of the journal or an invalid page stops the reader.

## Limits and exit status

| Option | Default | Range |
| --- | ---: | ---: |
| `--api-port` | 8765 | 1–65535 |
| `--wait-s` per long poll or between digest or path reads | 12 | 1–15 |
| `--max-seconds` including retry waits | 300 | 1–3600 |
| `--max-requests` including all attempts | 120 | 1–1000 |
| `--max-events` delivered measurements or paths | 1000 | 1–10000 |
| `--max-bytes` response body bytes read | 8388608 | 1–67108864 |
| `--retries` across the session | 3 | 0–10 |

Each successful response body is capped at 256 KiB. Transport failures,
incomplete frames and HTTP 429, 502, 503 or 504 use bounded backoff.
The reader honors `Retry-After` in seconds or HTTP date form. The session
deadline also covers that delay. A blocked local output sink can delay
shutdown.

For a continuous watch other than `--digest` or `--paths`, exit 0 means all selected
jobs reached terminal states. In modes that stream results the reader
also drained the available
measurements. Inspect `progress.state` in summary mode
to tell successful jobs from failed, cancelled or partial jobs. Exit 3
indicates a time, request, event or byte limit. Exit 2 indicates a refusal,
invalid input, exhausted retries or an output or checkpoint failure.
Diagnostics use fixed JSON codes on stderr. Ctrl-C returns 130.

## Python

```python
import asyncio
from pathlib import Path
from proxy_workbench.watch_jobs import WatchError, watch_jobs

async def follow():
    try:
        await watch_jobs(["job-001", "job-002"], format="summary",
                         resume=Path.home() / "summary.cursor", max_seconds=90)
    except WatchError as exc:
        if str(exc) != "time_limit":
            raise

asyncio.run(follow())
```

Use `await watch_jobs(...)` directly inside an existing event loop. An
optional `output` text stream must support `write` with a character count
and `flush`. The client uses synchronous writes to preserve delivery order.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
