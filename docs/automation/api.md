# Proxy Workbench control API

Just need a working proxy in a script? Start with the short guide [API, MCP and n8n](../start/api-mcp-n8n.md).

## Getting started

Use the `/v1` URL printed by the GUI or `./run.sh serve`. Both default to
`http://127.0.0.1:8765/v1`. The [OpenAPI document](../../proxy_workbench/openapi.json)
lists the operations and request fields. Ready-made read-only requests for VS Code and JetBrains editors are in [`examples/api/`](../../examples/api/).

Create a scoped key in **API Keys** and keep its secret in
`PROXY_WORKBENCH_KEY`. The legacy server token and gateway password cannot
submit jobs. The key must cover the selected collection.

| Action | Required permissions |
| --- | --- |
| Submit a job | `jobs.submit` |
| Read progress or job events | `jobs.read` |
| Pause, resume, cancel or retry unfinished items | `jobs.control` |
| [Retry saved service refusals locally](../proxies/outage-retry.md#retry-from-the-local-api) | `jobs.control`, `jobs.read`, `jobs.submit`, `read.results` and `read.results.detail` |
| Filter published results by confirmed stability | `read.results` and `read.results.detail` |
| [Explain saved private HTTPS checks](#explain-saved-private-https-checks) | `jobs.read`, `read.results` and `read.results.detail` |
| Stream individual results | `jobs.read`, `read.results` and `read.results.detail` |

For an older application that reads a private HTTP collection through
`/get`, `/all` or `/random`, see [the separate proxy-pool listener](../gateway/proxy-pool.md).
The compatibility listener has its own port. The normal control API is unchanged.

To save result cursors while watching multiple jobs, use the [watch-jobs client](watch-jobs.md).
It resumes reading from the saved position without submitting new work.

## Guest access

Use [team-access](../gateway/team-access.md) to issue separate read-only keys for
explicit public collections and pools. Guest keys cannot create leases
or reservations. A change to the approved membership or scope requires
a new review. The guest projection omits names, provider metadata,
policy documents and free-form notes. This restriction applies even
when a regular API key with the same permission could read more.

## Read and archive a collection

With `collections.read`, use `GET /v1/collections` to find an ID within
the key's scope. Read `GET /v1/collections/{id}/members?limit=50` and pass
each `next_cursor` as `cursor` on the next request until it is empty.
An ID outside the key’s scope returns HTTP `404` whether or not it exists.

To archive a collection, read its `revision` from `GET /v1/collections/{id}`.
With `collections.write`, send `DELETE` to that path with the revision in
`If-Match` and a new `Idempotency-Key`. On HTTP `409 E_CONFLICT_REVISION`,
read the collection again and review the changes before retrying. Archiving
keeps the members. To restore them, send `PATCH` with `{"archived":false}`,
the current revision in `If-Match` and a new `Idempotency-Key`.

## Choose a job

| POST route | What the worker does | Options |
| --- | --- | --- |
| `/v1/checks/plan` | Preview a private search using local evidence | No job or network requests. Requires `jobs.submit` and `read.results`. |
| `/v1/checks/run` | Check a collection with or without loading sources | Reuses fresh results by default. Set `reuse_fresh` to `false` to measure again. |
| `/v1/checks/check` | Check members selected at submission | Set `reuse_fresh` to `true` to opt in to reuse. |
| `/v1/checks/recheck` | Measure members selected at submission again | Rejects `reuse_fresh`. |
| `/v1/checks/collect` | Add members from configured lists without checking them | `want` sets the desired total collection size. |

Reuse requires a valid observation for the same collection, network, profile
revision and access identity. A reused pass can satisfy a search without a
new request.

## Start a run

These shell examples use `curl`, `jq` and `uuidgen`. Set `COLLECTION_ID` and
`PROFILE_ID` to existing IDs you are authorized to use. Review the configured
lists and profile targets first. The example starts real work on that instance.

```sh
base=http://127.0.0.1:8765/v1
workbench_api() {
  printf 'Authorization: Bearer %s\n' "${PROXY_WORKBENCH_KEY:?}" |
    curl -qfsS --noproxy '*' -H @- "$@"
}
request_id=$(uuidgen)
body=$(jq -cn --arg c "${COLLECTION_ID:?}" --arg p "${PROFILE_ID:?}" '{
  collection_id: $c, profile_id: $p, want: 5, count_what: "ip",
  cancel_on_goal: true, prioritize_sources: true, max_seconds: 60,
  collect_budget: {max_requests: 4, max_bytes: 1048576, max_items: 200},
  budget: {max_requests: 80, max_items: 100}, workers: 4, rate: 10
}')
job_id=$(workbench_api "$base/checks/run" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: $request_id" --data "$body" | jq -er '.job_id')
workbench_api "$base/jobs/${job_id:?}?progress=true" | jq .
```

HTTP `202` means the job was accepted. An initial `items: 0` is normal for
`run`. It pins the profile revision at submission. Specify `profile_revision`
to select a particular revision.
Use a unique `Idempotency-Key` for every new mutation. If a response is
lost, resend the identical request with its original key.

- Only `POST /v1/checks/run` accepts `"check_as_collected": true`. The worker
  can start with existing members and check new batches as soon as they
  are committed. Every batch shares the same job ID, search goal, limits
  and deadline. When `budget.max_items` caps the queue, earlier batches
  can fill the available slots. Omit the field or send `false` to wait
  for collection to finish before selecting members.
  The first large queue is committed as a single transaction, including
  protocol-filtered runs. A failed write cannot leave a prefix admitted.
  Resume skips committed sources and counts every already queued item
  against the original cap. See [recovery details](run-stream-recovery.md#первая-партия-адресов).
- `collect_budget` limits list requests, decoded bytes and **new members**.
  Existing members cost no item slots. A limited collection can still lead
  to checks of available members. For standalone `collect`, use `budget`.
- `budget` on a run limits check requests, bytes and **queued endpoints**.
  The worker applies `protocol` before `max_items`. One endpoint can require
  several requests. Both phases share `max_seconds`. If `budget.max_seconds`
  is also set, the shorter limit wins.
- `prioritize_sources: true` ranks lists by the number of fresh passing
  addresses each list alone contributed, divided by its last full download
  time. Ranking needs at least 20 measurements. Ties keep their configured order.
- `want` counts passes by endpoint by default. With `count_what: "ip"`, two
  ports on one literal IP count once. `cancel_on_goal: true` interrupts
  unfinished checks at the goal. Started requests still count. Both
  `count_what` and enabled goal cancellation require `want`.

When resuming an overlapping run, Workbench skips committed lists if the
source configuration and local rules still match. Interrupted requests
still count. Using the last allowed request does not by itself make a
completed run partial. With no search goal, all current lists and queued
checks must be accounted for. A cancelled list can still have work left
even when the check queue is empty. Inspect the separate `collect`
summary for collection limits. See [restart scenarios](run-stream-recovery.md).

### Check a large local list

Use the loopback-only API. On POSIX, the worker requires descriptor-relative
file access with no link traversal. On [Windows](../program/windows-run-inputs.md),
use a fixed drive with persistent access control lists and run the worker
under the same account as the API. Windows support is in the development
checkout after 3.2.0. Choose a **private collection** and review the saved
profile targets. Existing members participate too. Use an empty collection
to check only this list. The same API key needs `import.read`, `import.commit`
and `jobs.submit` for that collection. Add `jobs.read` for progress and
`jobs.control` to pause and resume.

**After 3.2.0, from source.** The [`stage-inputs` command](#stage-files-from-the-terminal) can perform steps 1 and 2, including recovery from a lost reply. If you send the requests yourself, use the following procedure.

1. Split a UTF-8 TXT list at line boundaries. Keep each complete JSON
   request under the server body limit (8 MiB by default), with at most
   500,000 distinct addresses per chunk. Send the **text** in `content`
   to `POST /v1/collections/{id}/imports/preview` with `stage_for_run: true`.
   Use one credential-free address per line. A rejected row blocks the
   entire chunk. For a list of your own private endpoints, explicitly include
   `allow_private_endpoints: true` in both import requests for every chunk.
2. Review `counts`, `input_bytes` and the endpoint policy. Send the same
   body plus the returned `preview_digest` to `POST /v1/collections/{id}/imports`
   with a fresh `Idempotency-Key`. A changed list, policy or service restart
   requires a new preview for a new write. The `202` response includes a
   `local_input_id` and `state: "staged"`. Membership stays unchanged until
   the run. Repeat for each chunk. The ID is the import job ID in job history.
3. Submit the ordered list of 1–128 distinct IDs to `POST /v1/checks/run`
   with a new `Idempotency-Key`. Replace the illustrative IDs and revision
   below. The run contacts the approved profile targets through selected
   members. It never loads configured feeds or publishes a gateway export.

```json
{"collection_id":"my-collection","profile_id":"my-profile","profile_revision":1,
 "local_input_ids":["job-0123456789abcdef","job-1123456789abcdef"],
 "check_as_collected":true,"max_seconds":60,"want":5,"workers":4,
 "collect_budget":{"max_items":50000},"budget":{"max_items":100,"max_requests":200}}
```

With `check_as_collected`, the worker can start checks after committing
the first 128 lines of a large chunk. Later batches grow as it reads.
A small `budget.max_items` can fill before later lines arrive. Omit
`check_as_collected` to select from the entire collection after loading.
Leave `no_sources`, `private_find`, `require_robots` and
`prioritize_sources` off. `collect_budget.max_bytes` counts canonical TXT
bytes after deduplication within each chunk, including a newline per row.

Follow `collect.inputs_done` and `collect.inputs_total` on
`GET /v1/jobs/{id}?progress=true`. Resume with the original key on
`POST /v1/jobs/{id}/resume`. A fully committed chunk whose fingerprint
and local rules still match costs no additional collection bytes.
In the development checkout, this also covers committed batches within
a partial chunk, both with and without `check_as_collected`. The worker
verifies the entire staged file and resumes parsing at the next line.
Changed local rules or an older checkpoint without a saved line boundary
cause that partial chunk to restart against the remaining budget.
Without a search goal, using the last allowed request can still complete
a run if every staged input was committed and every queued measurement
is accounted for. A rejected input line or an unfinished check leaves
a shortfall when the corresponding budget is exhausted.
A rolled-back measurement can be retried and both attempts count. A
changed input or profile fails the job. Canonical files stay under
`run-inputs/` in the workspace with owner-only access. Keep them for
future runs and recovery. No API request accepts a local file path.

#### Stage files from the terminal

Use one or more local TXT files that you own. Run the command from a
private directory. Choose an existing private collection on your own
loopback API. Use a fresh checkpoint path for a new upload.

```sh
set -- stage-inputs --collection "${COLLECTION_ID:?}" --api-port 8765 \
  --input ./first.txt --input ./second.txt
proxy-workbench "$@"
```

This first command reads the complete selection offline without an API
key. Use UTF-8 with LF or CRLF. An initial BOM is optional. Do not include
passwords or user names. Empty lines and comment lines starting with `#`
are skipped. A rejected address stops the whole preview. For hostnames or
local addresses on your own network add `--allow-private-endpoints` to the
options before previewing. The command performs no DNS lookup.

Verify the collection, port and private endpoint policy. `rows` counts
input addresses. `candidates` and `input_bytes` describe the normalized
TXT, with duplicates removed within each part. An address in two parts
counts twice. Existing members are retained once per part. By default a
part ends at the first line boundary at or after 1 MiB. Adjust
`--chunk-kib` from 64 to 2048 if the local service uses a smaller request
limit. There can be at most 128 parts, and each file must contain at
least one usable address. Split an oversized input into separate uploads
and keep the same collection and policy.

Copy `approval_sha256` to `APPROVAL` and set `PROXY_WORKBENCH_KEY` privately.
Use the same files in the same order. Only the local API at 127.0.0.1
receives the normalized addresses. Confirming does not enqueue a check,
open a port or change collection membership.

```sh
proxy-workbench "$@" --confirm "${APPROVAL:?}" --resume ./morning.stage
```

To [inspect a checkpoint locally](../development/stage-inputs.md#check-progress-offline),
repeat the confirmed command with `--status`. The report gives the number
of acknowledged and remaining parts and flags an uncertain reply. The
command rechecks the input bytes and signed metadata without contacting
the server. Omit `--status` to finish the upload and retrieve the IDs.

Save the returned `local_input_ids` in order. With the **same key** submit
them in [step 3](#check-a-large-local-list) when you are ready to run the
approved profile. Keep the local API and its workspace together.
A completed checkpoint returns its saved receipt without contacting the
API. It cannot verify that the server still has the files.

- If interrupted, repeat the confirmed command with the **same checkpoint**.
  Keep its companion `.lock` file alongside it. Confirmed parts are skipped.
  A part with a missing reply keeps its original idempotency key and preview
  so that a committed part can recover the same ID even across a server restart.
- For `preview_expired`, check the collection and service, then repeat the
  same command for a new server preview of the unfinished part. For
  `api_http_429`, respect the API's retry time. No retry runs automatically.
- If the files, order, options or API key have changed, stop and review the
  selection again. Use a fresh checkpoint only for a new upload. Earlier
  parts remain private staged imports. The checkpoint contains IDs and
  authentication data for resuming. It contains no file paths, addresses or
  API secret. Keep it private.
- Credentials in an input file are refused. For accounts with logins use
  [the encrypted personal store](../proxies/personal.md#open-an-encrypted-file).

For direct API imports, a merge preview compares the submitted addresses
with members of the selected collection. The first occurrence of an
existing address counts as `already_member`. Further copies in that part
count as `duplicate_in_source`. A replace preview still compares the
entire collection. Staging accepts merge only.

### Read saved private matches

Use `GET /v1/collections/{id}/matches` for current results without a worker,
job, or network check. Set `COLLECTION_ID`, `PROFILE_ID` and `PROFILE_REVISION` as shown below.
Use a collection-scoped API key with `collections.read`,
`read.results` and `read.results.detail`. The output contains private addresses.

```sh
workbench_api -G "$base/collections/${COLLECTION_ID:?}/matches" \
  --data-urlencode "profile_id=${PROFILE_ID:?}" \
  --data-urlencode "profile_revision=${PROFILE_REVISION:?}" \
  --data-urlencode want=5 --data-urlencode countries=DE --data-urlencode min_valid_seconds=120
```

Supply the exact active profile ID, revision and `want` (1–1000). The default
`max_items` is 5000 and must cover `want`. Optional `countries` and `protocol`
filter the endpoints. Only manual or imported, credential-free members of a
private collection qualify. Results with a failed job verdict are excluded.
The optional `min_valid_seconds` (0–86400) requires more than this many
seconds left at `as_of`. By default, results use decreasing expiry, then address order.
A 200 response with `missing > 0` is a short list. Use the explicit run below
if you want to measure more endpoints. No job is scheduled by this read.

To get the five fastest matches within 150 ms, add
`--data-urlencode sort=latency --data-urlencode max_latency_ms=150` to the example.
Both options apply to saved measurements within the first `max_items` eligible
members in address order, before the server takes `want` results.

- `sort=latency` ranks lower measurements first and unknowns last. Ties follow
  the default order. Ranking can read more measurements than the default search.
- `max_latency_ms` accepts a positive number up to 600000, including fractions.
  It keeps measurements at or below the limit and excludes unknowns. Used alone,
  it preserves the default order.

With either option each item includes `latency_ms` when the accepted observation
has a valid timing. If you omit both options, the server omits this field.

**After 3.2.0, from source.** To require [confirmed stability](../proxies/result-stability.md#stable-only),
add `stable_only=true` to the GET or `"stable_only": true` to an individual
[batch group](#compare-saved-matches-from-one-collection). The flag is
returned only when enabled. Within the approved prefix, an address needs
at least five confirmed checks in seven days. The latest one must have
passed less than a day ago. At least 80% of the most recent ten must pass,
using all confirmed checks in the window if there are fewer than ten.
The collection, profile revision, network and anonymous access must match.
Scoped readers use only visible jobs. Missing evidence cannot qualify a
row. The validator can expire as checks leave the window without any
database write. The ordinary freshness and ranking rules still apply.

For repeated reads, keep the weak `ETag` when supplied and send it unchanged
in `If-None-Match` on the same request. A bodyless `304` confirms that the
selection still meets the requested remaining lifetime. Keep the previous
`as_of` and `elapsed_s` as the original sample times. Omit the header for a
new timestamp. Always check `valid_until` before using an address.

The server checks access, the active profile and database changes on each
poll. It can return a full `200` even for identical items, for example after
another write or a restart. It skips conditional reuse for future-dated
observations, a local denylist file, or a country filter using a GeoIP file.

#### Concurrent latency searches

Simultaneous reads of the same collection with the same API key and options
can share one scan when `max_items` is at least 400. This works in the
default expiry order and with `sort=latency`, including searches that
combine `max_latency_ms` and `min_valid_seconds`. The server applies these
filters within the approved prefix. A fast address beyond `max_items`
cannot fill a gap left by an expired result.

Each request still uses a rate-limit slot and its own deadline. It checks
the current measurement lifetime, profile, network and local policy before
returning rows. A changed selection or an uncertain version forces a new
read. Conditional GET requests run separately. The server discards the
shared list when the first read finishes.

Each reader receives its own response. Its `as_of` reflects when that reader
validated the data. Two concurrent 200 responses can carry the same weak
ETag. The endpoint checks the caller's credentials again before delivery.
If the key has expired, been revoked or lost access, discard the response
and check the key permissions before trying again.

#### Compare saved matches from one collection

Use `POST /v1/collections/{id}/matches/batch` to compare 1–8 selections from
one private collection and one active profile revision. This read requires
the same scoped API key as `GET /matches`, with `collections.read`,
`read.results` and `read.results.detail`. It never schedules a job or
contacts a source or target. The returned addresses are private.

The following example compares the longest-lived results in Germany with
the fastest results in Germany or the Netherlands. Use the same
`workbench_api` helper and variables as above.

```sh
body=$(jq -cn --arg p "${PROFILE_ID:?}" --argjson r "${PROFILE_REVISION:?}" '{
  profile_id: $p, profile_revision: $r,
  groups: [
    {want: 5, countries: "DE", min_valid_seconds: 120},
    {want: 3, countries: "DE,NL", sort: "latency", max_latency_ms: 150, max_items: 500}
  ]
}')
workbench_api "$base/collections/${COLLECTION_ID:?}/matches/batch" \
  -H 'Content-Type: application/json' --data "$body" |
  jq '{as_of, groups: [.groups[] | {countries, found, missing, items}]}'
```

Each group takes the [single-read filters](#read-saved-private-matches).
Supply `want` in every group, with a combined total of at most 1000.
Each group ranks only its own first `max_items` eligible addresses in
canonical order. This limit defaults to 5000 and must cover that group's
`want`. An invalid group rejects the whole request with HTTP 400.

The response lists `groups` in request order. Each has its own `eligible`,
`found`, `missing`, `goal_met` and ordered `items`. An address can qualify
in multiple groups. A short group still returns HTTP 200. All groups use
one database snapshot and one top-level `as_of` for remaining lifetime.
The response has `cached_only: true`, `requests: 0` and `bytes: 0`.
No `Idempotency-Key` is needed. Each submission reads a fresh snapshot
without an ETag. Use the single GET for conditional polling. To use the
same JSON body in a file without an API server, see
[quick-find --cached-batch](../proxies/quick-find.md#сравнить-несколько-фильтров-из-файла).

Simultaneous requests with the same key, grants, collection, profile and
ordered groups can reuse a scan while it is running. Each caller still uses
its own quota and validates the snapshot and remaining lifetimes before
delivery. A database write, a changed access grant, local exclusion rules,
GeoIP fallback or a future-dated observation can require a separate scan.
The response carries no ETag. After the last reader leaves, a new request
cannot retrieve the earlier result from an in-memory cache.

### Find matches in an approved private collection

Use the helper shown above and set `COLLECTION_ID`, `PROFILE_ID` and
`PROFILE_REVISION` to an active private collection and the exact saved
revision you intend to use. Check permission for the saved targets before
submitting. This operation queues work and can make requests to those
targets. It never refreshes source lists or changes the gateway publication.

```sh
request_id=$(uuidgen)
body=$(jq -cn --arg c "${COLLECTION_ID:?}" --arg p "${PROFILE_ID:?}" \
  --argjson r "${PROFILE_REVISION:?}" '{
    private_find:true, no_sources:true, collection_id:$c, profile_id:$p,
    profile_revision:$r, want:5, countries:"DE,NL", protocol:"http",
    max_seconds:45, workers:4, rate:5,
    budget:{max_requests:40,max_bytes:8388608,max_items:500}
  }')
job_id=$(workbench_api "$base/checks/run" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: $request_id" --data "$body" | jq -er '.job_id')
workbench_api "$base/jobs/${job_id:?}?progress=true&matches=true" | jq .matches
```

Only manual and imported members qualify. The queue retains its original
members and profile on resume. A changed profile or a member outside the
approved set can invalidate the run. Use the same key and identical body
after a lost response. After restart the durable key resolves to the same
job, even if the collection has grown.

- `private_find` and `no_sources` must both be true. `countries` is an
  optional comma-separated list of endpoint country codes. Unknown countries
  are excluded when a country filter is set. Omit it for all countries.
- `want` counts endpoints, from 1 to 1000. `budget.max_items` caps the
  eligible queue in address order, up to 5000 by default. It must cover
  the goal. The search uses fresh evidence first and stops on reaching
  the goal. A low item ceiling can result in a short list.
- The default limits are 60 seconds, 100 requests, 8 MiB of responses,
  eight workers and eight request starts per second. The worker limits
  concurrency to the goal and request budget, with one connection per host.
  Use `max_seconds` or `budget.max_seconds`. The smaller limit wins.
- Reading `matches` requires `jobs.read`, `read.results` and
  `read.results.detail` on this collection. The response can include
  private endpoint addresses. Keep it out of public logs.
- The result is a snapshot of committed, still eligible observations.
  `found`, `missing`, `reused` and `as_of` describe the returned list.
  A replaced or expired observation can disappear before the job ends.
  Read progress alone during ordinary polling and request matches when
  you need the actual list. An empty list can still have work pending.

To read the fastest current addresses at or below 150 ms, run

```sh
workbench_api "$base/jobs/${job_id:?}?progress=true&matches=true&sort=latency&max_latency_ms=150" | jq .matches
```

Both options require `matches=true` on a private search. Use either alone
or combine them. Each item includes `latency_ms` when the accepted observation
has a finite, nonnegative timing.

- `sort=latency` orders measured items from fastest to slowest, followed by
  unknown timings. Ties keep the usual order of reused items first, then
  new ones, with addresses sorted within each group.
- `max_latency_ms` takes a positive number up to 600000, including fractions.
  It excludes unknown timings and values above the limit. Used alone it
  preserves the usual order.

Selection runs before each queue's approved limit and the original
`want`. The worker continues under its original rules. A job can reach
its goal while the filtered list still has a shortfall. Progress and the
measurement stream cover the original queue. Keep the same latency options
when polling with an ETag.

To keep reused addresses first while polling a running job, omit `sort`.

```sh
workbench_api "$base/jobs/${job_id:?}?progress=true&matches=true&max_latency_ms=150" | jq .matches
```

On current databases with SQLite 3.38 or later, Workbench can skip expired
or clearly slower measurements before sorting the addresses of a large
queue. This also works without `min_valid_seconds`. Ambiguous measurements
still go through the full checks. A future-dated observation can prevent
an ETag even if its latency exceeds the limit.

For a short latency-ranked list from a long job, Workbench scans the
saved measurements and keeps a limited set of candidates in memory.
When `max_latency_ms` rules out most measurements, Workbench can skip
clearly slower results before ranking. Even if hundreds of remaining
measurements tie, it can resolve the tie in batches without scanning
the excluded results again.

Workbench checks the leading candidates against the job and current
access rules, replacing rejected items from the same set. If too few qualify
or uncertain measurements could change the order, Workbench checks
the full queue in the same database snapshot. Older databases also use
the full reader. No new proxy checks run during this request.

#### Require time left before selecting a job result

Use `min_valid_seconds` with `matches=true` on a private search. It accepts
a whole number from 0 through 86400. Omit it for the usual validity check.
For example, to require more than one minute of remaining validity, run

```sh
workbench_api "$base/jobs/${job_id:?}?progress=true&matches=true&min_valid_seconds=60" | jq .matches
```

The cutoff is strict. An address expiring exactly 60 seconds from the
snapshot is excluded. A later eligible measurement can take its place
even if the original list was full. The filter runs before each approved
queue limit and the overall `want`. It works with `sort=latency` and
`max_latency_ms`. It cannot move a future observation into the present.

If an item crosses the requested margin during the read, the server can
make one more selection in the same database snapshot. It also does this
if a result expires during a latency search with no margin. This second
selection runs no probes and returns no ETag.
Keep the filter unchanged when reusing an ETag. The tag can expire as
soon as the first selected item reaches the margin, even without a write.
For a long poll, pass the same query with the tag and `wait_s`. Check
each deadline again at use. The worker's goal and raw events stay unchanged.

For `sort=latency` on a large queue the server can rank measurement
times first and fetch the addresses of the leading candidates later.
If a tie at the requested limit grows beyond the reserved set, the
server stops that scan early and starts again with the reuse status
and address included. It still checks membership, access, observation
identity and expiry before returning any address. This only affects
reading saved measurements.

#### Concurrent reads of a running job

Simultaneous requests for the same private job with `matches=true`, the
same key and identical options can share one queue scan. This works in
the default order, with `max_latency_ms` alone and with `sort=latency`.
Requests with `If-None-Match` or `eta=true` follow their own read path.

Each waiting reader keeps its own deadline and checks the job, access
rules and result expiry in a fresh snapshot. If the first read fails or
the selection is no longer valid, the waiting reader runs its own scan.
The server checks each caller’s credentials again before returning results
and drops the shared selection when the first read ends. This also applies
to identical remaining-lifetime filters. A second credential check in
the same request can reuse the successful password derivation if the
input, salt and cost are unchanged. Workbench rereads the verifier and
grants. Each new HTTP request starts with no saved derivation.

### Poll the results of a private job

**After 3.2.0, from source.** Add `stable_only=true` to `matches=true`
on either the single job or [batch request](#poll-several-jobs-in-one-snapshot).
The same saved-history rule as `collections/{id}/matches` applies to
eligible completed members of each approved queue before its goal,
`match_limit`, quotas, union or intersection. It uses only history visible to the
same API key. A shortfall never expands `max_items` or starts a check.
The selection (`matches`, `union` or `intersection`) echoes `stable_only: true`. If present,
`history_until` is the exclusive Unix time to refresh the selection, even
an empty one. `min_valid_seconds` applies only to measurement `valid_until`.
An ETag can change at either deadline without a write.

Call `GET /v1/jobs/{id}?progress=true&matches=true` again with the exact
`ETag` from the last successful response in `If-None-Match`, including the
`W/` prefix and quotes. Keep the same key and query. On a bodyless `304`,
reuse the prior response, keeping its original `matches.as_of`. Check each
`valid_until` before using it. A `200` replaces the full answer and its tag.
If the response has no tag, discard the previous one.

To wait for a change, add `wait_s` to this same request. For example, set
`etag` to the complete header value from the first read, then run

```sh
workbench_api -i -H "If-None-Match: ${etag:?}" \
  "$base/jobs/${job_id:?}?progress=true&matches=true&wait_s=12"
```

Only `matches=true&progress=true` without `eta=true` accepts this option.
Supply one number from 0 to 15 seconds (default 0, fractions allowed).
Changing the wait duration preserves the tag. A missing or mismatched
tag, an untagged read or a terminal job gets an immediate response.
An unchanged active job returns a bodyless `304` at timeout. A completed
check, cancellation or expiry can return a new `200` before then. The
server rechecks access during the wait and again before returning data.
On access failure discard the selection.

The wait shares the [batch progress limits](#wait-for-selected-jobs-to-change)
and keeps no SQLite transaction open between reads. Closing the request
ends the wait. Reading matches never schedules another network check.
For a command-line client see [watch-jobs --matches](watch-jobs.md#see-partial-results-of-one-private-search).

A reused tag saves a queue scan. The server still checks permissions,
job scope, collection, profile, policy, a database change counter and the
first expiry in the returned list. A newly committed check, restricted
address, elapsed lifetime or rollback of the clock forces a new selection.
A changed profile or missing access can also stop the read with an error.
No address list is retained for these validators. At most 32 entries
are shared with the saved collection lookup.

For a new sample time omit the header. Requests with `eta=true` and
`matches=true`, searches bound to robots rules, local rule files, GeoIP
lookups and older database layouts use a fresh read. The server can also
omit the tag if a future-dated observation could become eligible, or a
winning observation expired during the read.

A tracked measurement write prepares an optional SQLite index for
`/v1/collections/{id}/matches`. A query with a rare or absent country
can read only that range and legacy codes. The API still checks current
collection membership, origin, access restrictions, freshness and the
denylist. Read-only calls never build the index. With a local GeoIP
database, missing country labels still use the ordinary lookup.

### Preview and approve one private search

Planning is optional unless you select [signed limits](#apply-signed-limits-to-one-private-search).
For a local estimate use the `base` and
`workbench_api` helper above. Use an API key with `jobs.submit` and
`read.results` on your own private collection. The preview reads the
local database, saved profile, local rules and country data. It queues
nothing, returns no addresses and leaves the gateway publication alone.

```sh
body=$(jq -cn --arg c "${COLLECTION_ID:?}" --arg p "${PROFILE_ID:?}" \
  --argjson r "${PROFILE_REVISION:?}" '{
    private_find:true, no_sources:true, collection_id:$c, profile_id:$p,
    profile_revision:$r, want:20, countries:"DE,NL",
    budget:{max_items:500,max_seconds:45,max_bytes:8388608,max_requests:80}
  }')
plan=$(workbench_api "$base/checks/plan" -H 'Content-Type: application/json' --data "$body") &&
  printf '%s\n' "$plan" | jq 'del(.plan_id)'
```

* Each of the `members` contributes to `selected` or one `excluded` count.
  The first exclusion wins in order of origin, restricted access, invalid
  identity, protocol, unknown or mismatched country, local deny rules and
  the item limit. The approved queue only contains eligible manual or
  imported addresses in canonical order, up to 5,000.
* `evidence` separates fresh passes, fresh non-passing results, expired,
  unusable and missing evidence for the selected collection, profile
  revision, network and access. `already_satisfied` counts passes up to the
  goal. `missing` and `minimum_new_passes` give the remaining successes
  needed. `needs_measurement` counts candidates without reusable evidence.
  `candidate_shortfall` is the remaining gap even if they all pass.
* `budget.max_seconds`, `budget.max_requests` and `budget.max_bytes`
  bound worker time, requests and response data after applying profile
  limits. Queue delay and network overhead are outside these counters.
  A check can use multiple requests. The worker stops at the goal and
  checks freshness again at execution. A preview cannot guarantee a yield.

Only continue after reviewing the counts, budget and saved targets.
The next step queues real work through the existing worker. It can contact
those targets via your selected addresses. Keep the plan ID private.

```sh
approved=$(printf '%s\n' "${plan:?}" | jq -ec --argjson body "$body" \
  'select(.plan_id | type == "string") | $body + {plan_id,confirm_plan:true}') &&
request_id=$(uuidgen) &&
workbench_api "$base/checks/run" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: ${request_id:?}" --data "${approved:?}" | jq .
```

The same key must present the original fields and both confirmation
fields. The plan expires after at most 60 seconds or at the first
reusable result expiry. The server retains hashes, deadlines, an optional SQLite version and
exclusion counts for up to 128 pending plans. It does not retain the
address list. Confirmation can reuse counts while the database stays
unchanged. It always checks measurement freshness and caller access. Restart, eviction, reuse or a changed snapshot
requires another preview (HTTP 409). The first confirmation attempt
claims the plan. The server compares the selection, measurements, rules,
profile and options in the transaction that freezes the queue.
After a lost HTTP 202 response, resend the identical approved body and
original idempotency key to recover the job. Never drop the approval
fields to work around a refusal.

### Apply signed limits to one private search

**After 3.2.0, from source.** First [install a signed release](../proxies/region-presets.md#review-and-install)
and place the independently verified publisher key in
[`region-publisher.pub`](../proxies/region-presets.md#import-a-signed-regional-update-in-desktop)
in the server's data folder. The API accepts only a country and an integer
revision. It cannot install a file, accept a publisher key or fetch a URL.

For a terminal workflow with a private plan file and explicit confirmation,
see [signed-find](../proxies/signed-find.md#start-a-search).

Use the same scoped API key with `jobs.submit` and `read.results` for both
steps. To allow [manual continuation after an interruption](#resume-an-interrupted-signed-search),
include `jobs.read` and `jobs.control` from the start.
Use your own private collection and a saved HTTPS profile suitable
for [protected checks](../vpn/target-health.md#pause-a-private-check-when-connectivity-changes).
The example selects DE revision 7. The country selects limits only.
Use `countries` separately to filter members. The protected queue requires
eligible manual or imported entries and enforces local deny rules.
`budget.max_items` defaults to 500 and cannot exceed 500.

```sh
regional=$(jq -cn --arg c "${COLLECTION_ID:?}" --arg p "${PROFILE_ID:?}" \
  --argjson r "${PROFILE_REVISION:?}" '{
    private_find:true, no_sources:true, collection_id:$c, profile_id:$p,
    profile_revision:$r, want:3, workers:2, rate:5,
    budget:{max_items:5,max_seconds:45,max_requests:20,max_bytes:32768},
    region:{country:"DE",revision:7}
  }')
review=$(workbench_api "$base/checks/plan" -H 'Content-Type: application/json' --data "$regional") &&
  printf '%s\n' "$review" | jq 'del(.plan_id)'
```

Check the saved targets, selection, `budget` and `region.warning.en` or
`region.warning.ru`. Verify `region.publisher_sha256`, `region.release_sha256`,
`region.revision` and `region.expires_at` against the approved release.
The plan expires at the earliest of its usual deadlines and the release expiry.

Compare `region.options` with `region.effective`. Worker count and request
rate can only decrease. Timeout and bytes per response use the smaller
of the signed and saved limits. The HTTP request profile must match and
the response rules must fit. `budget.max_bytes` covers the **whole queue**.
The saved profile, targets and network settings stay unchanged.

Only after approval, repeat the original selection with both confirmations.
This step can start real checks.

```sh
approved=$(printf '%s\n' "${review:?}" | jq -ec --argjson body "${regional:?}" '
  select(.region.country == $body.region.country and .region.revision == $body.region.revision)
  | $body + {plan_id,confirm_plan:true,confirm_region:true}') &&
request_id=$(uuidgen) &&
workbench_api "$base/checks/run" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: ${request_id:?}" --data "${approved:?}" | jq .
```

HTTP 202 includes the job ID, approved release and queue budget. An identical
retry with the original idempotency key recovers the same job after a restart,
even if the release later changes. It never authorizes another dispatch.
A restart before confirmation requires a new preview.

A missing or changed trust key, invalid signature, changed release or expiry
prevents confirmation (HTTP 409) or pauses subsequent requests. Check
`GET /v1/jobs/{id}?progress=true` with `jobs.read`. This approval covers one
queue and one dispatch. Direct submission, `require_robots` and `advance_from`
are incompatible. Paused or recovered jobs cannot resume or retry through
the general job controls.

### Resume an interrupted signed search

**After 3.2.0, from source.** In the terminal, use
[signed-find resume-plan and resume](../proxies/signed-find.md#continue-a-paused-job)
or [recover a lost receipt](../proxies/signed-find.md#recover-a-lost-confirmation-response).
Keep the original `job_id` and API key.
The same key needs unchanged permissions and scope, including `jobs.control`,
`jobs.read`, `jobs.submit` and `read.results`. Rotation invalidates the
original approval. Queues created before the server recorded the approving
operator require a new search.

After a network interruption, a temporary service failure or recovery
of an interrupted worker, check that the job is `paused`. Review the
device connection and service availability. The following POST reads
the original queue without starting checks or selecting any new members.

```sh
resume_url="$base/jobs/${job_id:?}" &&
review=$(workbench_api "$resume_url/resume-plan" -H 'Content-Type: application/json' --data '{}') &&
  printf '%s\n' "$review" | jq 'del(.plan_id)'
```

- Check `job_id`, collection, profile revision, filters, `stop_reason` and
  `pending_positions` (one-based positions in the original queue).
  `found_at_pause` is the recorded count. Use the job's `matches=true`
  read for current eligibility.
- Check the signed warning in `region.warning`, publisher and release
  fingerprints, `region.effective`, `region.expires_at` and the original `budget`.
- `spent` is the cumulative charge in requests, bytes and seconds.
  `last_pass` shows the part incurred since the last approval.
  `reservation` is an additional conservative charge for any unsettled
  work after a crash. `budget_remaining` already deducts that charge.
  With an open reservation, elapsed seconds continue to accrue until
  confirmation. A preview never settles the reservation.
- If `can_resume` is false, there is no `plan_id`. Wait until
  `next_attempt_at` and review again. The server never schedules a retry.
  A delay from another job can also block approval without revealing its details.

Only after reviewing the remaining work, explicitly approve one more
pass before `expires_at` (at most 60 seconds). This step can start real checks.

```sh
approval=$(printf '%s\n' "${review:?}" | jq -ec --arg id "${job_id:?}" '
  select(.job_id == $id and .can_resume == true and .plan_id)
  | {plan_id,last_seq,confirm_resume:true,confirm_region:true}') &&
resume_id=$(uuidgen) &&
workbench_api "$resume_url/resume-region" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: ${resume_id:?}" --data "${approval:?}" | jq .
```

HTTP 200 acknowledges the original job as queued and reports the balance
at confirmation. For a lost response, repeat the same request with the
same `resume_id`. Even after restart or another pause it returns the first
receipt and cannot queue more work. Read `GET /v1/jobs/{id}?progress=true`
for live status. Only pending positions can run. No source collection,
new queue, replacement key or extra allowance is accepted.

A stale preview, service hold, concurrent job, changed membership of a
queued entry, changed policy, invalid release or inconsistent ledger can
cause HTTP 409. Review again once the cause is resolved. A restart before
confirmation or another interruption requires a fresh preview and a
separate decision. HTTP 429 from a checked service, a manual pause,
cancellation, exhausted limits and completed work prevent this continuation.

### Continue a private search after a short queue

For a paused job without signed limits, use `POST /v1/jobs/{id}/resume` with `jobs.control` and
an empty JSON object. The worker keeps the original queue, completed
observations and costs, including requests already started. Read
`GET /v1/jobs/{id}?progress=true&matches=true` again to see what still
qualifies. A short list caused by a latency or lifetime filter alone
does not authorize more checks.

Start with a confirmed preview as above. Save the original `body` and the
returned `job_id`. When the job has succeeded, checked the full
`budget.max_items` queue and still has too few current matches, use the
same API key with `jobs.read`, `jobs.submit` and `read.results`. Preview the
next queue by adding the most recent job ID to the original options.

```sh
next=$(printf '%s\n' "${body:?}" | jq -ec --arg id "${job_id:?}" '. + {advance_from:$id}') &&
plan=$(workbench_api "$base/checks/plan" -H 'Content-Type: application/json' --data "$next") &&
  printf '%s\n' "$plan" | jq 'del(.plan_id)'
```

`excluded.previous` counts skipped addresses from earlier queues.
`carried` counts their still eligible matches. `queue_want` is the number
of additional matches needed for the original goal. `evidence` describes
the new queue alone, while `already_satisfied` includes carried matches.
`budget_remaining` shows the shared balance in requests, bytes and seconds
before preparing the next queue. Only the item limit renews per queue.

Review the plan before confirming. Its expiry also respects the earliest
carried result expiry. Use a new idempotency key for each new queue.

```sh
approved=$(printf '%s\n' "${plan:?}" | jq -ec --argjson next "$next" \
  'select(.advance_from == $next.advance_from) | $next + {plan_id,confirm_plan:true}') &&
request_id=$(uuidgen) &&
job_id=$(workbench_api "$base/checks/run" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: ${request_id:?}" --data "${approved:?}" | jq -er '.job_id') &&
workbench_api "$base/jobs/${job_id:?}?progress=true&matches=true" | jq .matches
```

Before dispatch the worker checks the inherited allowance again. A lost
or reduced cost record, a broken link between queues or a newly restricted
account stops the job before new probes. Review the saved job instead of
submitting the same continuation again.

Progress refers to the new queue. With `read.results.detail`, `matches`
includes current results from this job and all its predecessors. Each
request uses one database snapshot. Each selection resolves the saved
profile once for all queues and loads the local GeoIP file once if country
filtering needs it. By default, reused matches come first, then new ones,
in address order within each group.
Each queue keeps its approved goal and the combined list is capped at
the original `want`. Results that expire during selection drop out of the
list and its counts. Request `matches` again to refresh a short list.

The previous job can have only one successor. After a lost response,
replay the identical confirmation with its original key. A stale job ID,
changed collection or policy, exhausted budget, service refusal, met goal
or empty next queue prevents continuation (HTTP 409). Earlier runs without
the saved approval cannot be continued.

### Checking only an existing collection

Set `no_sources` to the JSON boolean `true` on `POST /v1/checks/run`.
Supply the collection and profile explicitly. Optionally pin the profile revision.
The worker checks the selected members against the profile targets, so this
still uses the network. It skips source resolution and downloading entirely.
It saves the check results without publishing a new gateway export or switching
the last active profile.

```json
{"collection_id":"my-collection","profile_id":"my-profile","profile_revision":1,
 "no_sources":true,"budget":{"max_items":25},"max_seconds":60}
```

To require [the owner’s local robots.txt rules](mcp-status.md#require-the-owners-local-robotstxt-rules),
include `"require_robots": true` in this request, with `no_sources: true` and an
explicit stored profile ID and revision. A missing, invalid, stale or disallowing
policy returns HTTP 412 with reason `robots_refused`. The worker checks the
profile digest and current policy again at dispatch and on resume.

For a [direct private search](mcp-status.md#let-an-agent-check-its-own-collection)
with both `private_find` and `require_robots` enabled, send an idempotency
key and use a collection-scoped API key with `jobs.submit`, `jobs.read`,
`read.results` and `read.results.detail`. Use one HTTPS target, one attempt,
2xx success statuses and `confirm_passed=true`. The `origins` policy must
explicitly allow the path. This mode checks the rules before each request
and on match reads, disables reuse and restricts execution to one worker.
It rejects plan confirmation and advancement. Neither mode controls
external applications.

The acceptance response and job details both report `no_sources: true`.
The worker freezes membership on its first handoff to the check queue.
A resume keeps that queue even if new members have since been added.
An empty queue stays empty. Do not combine this option with `collect_budget`,
`prioritize_sources: true` or `check_as_collected: true`. The [MCP tool](mcp-status.md)
and [n8n node](n8n.md) use this mode for operator-approved runs.

## Selected desktop job

Open a run in **Jobs** to follow two estimates. One covers the search goal,
the other the remaining queue. Paused time is excluded. The rate uses new
measurements, and reused results are shown separately. If collection is
still growing the interface shows the reason for waiting. It reports an
unreachable goal when the remaining candidate count cannot satisfy it.
The GUI only refreshes the selected job while its details are visible.
The displayed state of the first CLI batch can differ from the forecast
for its whole run.

## Estimate remaining work

Use `GET /v1/jobs/{id}?eta=true` on a run with the existing `jobs.read`
permission. Combine it with `progress=true` when needed. The additional
`eta` object shows fresh checks, reused results, the remaining target and
two forecasts. `eta_goal_s` estimates time to the requested result count.
`eta_queue_s` estimates time to finish the queued work. Both are in seconds.
When information is incomplete the corresponding reason explains a null
value. Estimates use active elapsed time and committed counters. Time spent
paused is excluded.

For a local, read-only snapshot of the same job, use
`proxy-workbench run-eta --data ./data --job JOB_ID`. Legacy batches with
separate child journals can return `cli_batch_journal` instead of an ETA.

For a run with `local_input_ids`, check `eta.staged` in the HTTP response
or `staged` in the CLI output. `active_s`, `bytes_per_s`, `candidates_per_s`
and `eta_read_s` refer to the committed TXT position. Zero seconds means
the last file was fully read. A null estimate comes with `eta_read_reason`,
such as `insufficient_samples`, `paused` or `insufficient_byte_budget`.
`budget_bytes_remaining` and `budget_shortfall_bytes` use the collection
byte limit and all charges, including repeated reads. If the limit or cost
is unknown, both are null. Reading files and checking addresses may overlap.
See [how the estimate is calculated](run-stream-recovery.md#сколько-ещё-читать-подготовленные-txt).

## Read queue capacity

`GET /v1/queue` and the `queue` field in `GET /v1/service` report the same
counters. Each response reads one committed snapshot. `depth` includes
`queued`, `running` and `paused` jobs. Pausing a job does not release its
slot. Only `running` counts jobs executing now. The counts apply to jobs,
not to the individual addresses within them. An unreadable job snapshot
returns HTTP 503. An empty workspace starts with zero jobs.

## List jobs for a status dashboard

Use `GET /v1/jobs?compact=true&limit=50` with `jobs.read` to skip loading large filter documents.
The response retains the normal order, collection restrictions, total and pagination.
Each item contains `id`, `kind`, `state`, `stream`, `profile_id`, `profile_revision`,
`collection_id`, `created_at`, `started_at` and `finished_at`.
Pass `compact=true` on subsequent pages along with the cursor. Omit the option for full
items including `scope` and `input_digest`. Both forms refer to the same jobs.

**After 3.2.0, from source.** If the key names specific pools, the list
includes work from those pools and ordinary jobs with no pool binding.
Collection restrictions still apply. A pool job without a recorded pool
is unavailable to a pool-restricted key. Filtering happens before the
page limit and total. Job details, progress, events, results and control
requests use the same boundaries. A job outside them returns HTTP `404`.
After changing a key's scope, restart pagination from the first page.

The optional indexes `job_created` and `job_collection_created` let SQLite
read a page in order for the full history or a single collection. When a
key can read several collections, the server selects the row IDs for a
continued page before loading the job fields. This keeps large filter
documents out of the sort for skipped jobs. Deep offsets and exact totals
can still require scanning many index entries. The runner
uses `job_state_created` to find jobs in a given state without sorting
the history of completed jobs on every poll.
The next job creation adds these indexes to an existing database. Listing
jobs never changes the schema. Order, collection restrictions, totals and
cursors are the same with and without the indexes.

## Poll several jobs in one snapshot

For [stable private results](#poll-the-results-of-a-private-job), request
`matches=true&stable_only=true`. The [watch client](watch-jobs.md#select-stable-addresses-from-saved-checks)
accepts `--stable-only` with `--matches`, `--batch-matches` or `--snapshot-matches`.

Use `GET /v1/jobs/progress?ids=job-001,job-002` with `jobs.read`.
Send one `ids` parameter containing 1–50 distinct job IDs separated by
commas without spaces. Empty entries, duplicates, repeated parameters
and invalid IDs return HTTP 400. Each ID can contain up to 128 ASCII
letters, digits or characters from `._:@-`.

The server reads the current job states, queue counts and event positions
in one SQLite read transaction. With the `job_item_state` index, SQLite
counts states in separate index ranges for each visible job. If one
queue occupies nearly the entire table, SQLite can count by page and
subtract the other items to get an exact count for one large state.
The server checks a row near the middle to choose a range to skip.
The counts stay exact even if the worker processes items out of order.
Older databases without that index use a grouped scan of the selected
queues. Both paths include committed changes that produce no event.
Neither loads measurements, profile configurations or event bodies.

If another request is already counting all the jobs you selected, your
request can share the read when the database version and collection and
pool access and the ETA option match. Each request still uses its own concurrency slot and
returns only its selected items in the requested order, with its own
totals and ETag. The server releases the snapshot before reusing a
read-only connection.

The response follows the input order. For example, if only the first job
is visible, the response might be

```json
{
  "requested": 2,
  "visible": 1,
  "totals": {"total": 7, "finished": 5, "unfinished": 2},
  "items": [
    {
      "id": "job-001", "status": 200, "kind": "check", "state": "running",
      "progress": {
        "total": 7, "finished": 5, "unfinished": 2, "last_seq": 21,
        "by_state": {
          "pending": 1, "prefiltered": 0, "probing": 1, "done": 4,
          "unreachable": 1, "blocked": 0, "partial": 0, "failed": 0
        }
      }
    },
    {"id": "job-002", "status": 404, "code": "E_STATE_NOT_FOUND"}
  ]
}
```

Missing and inaccessible jobs produce the same entry and contribute
nothing to `totals`. A visible job can have an empty queue. The counts
refer to queue items, including failures and blocked items among
`finished`. In a collecting run, the queue can still grow.

For forecasts, use `GET /v1/jobs/progress?ids=job-001,job-002&eta=true`
or [`watch-jobs --eta`](watch-jobs.md#follow-run-forecasts). Each visible
`run` gets the [same estimate](#estimate-remaining-work) under
`items[].eta` from one snapshot. Other jobs and 404 rows keep the previous
shape. Reading a TXT and checking addresses can overlap. Keep `eta=true`
on conditional requests with `If-None-Match` and `wait_s`. A saved
checkpoint alone can change the ETag. Request `matches=true` separately.

For a [staged TXT run](#check-a-large-local-list), check `items[].staged`
even while the queue is empty. The same object appears as `staged` on
`GET /v1/jobs/{id}?progress=true`. These counters describe the last
committed restart position, including complete files and any saved
prefix of the next file.

- `inputs_done` and `inputs_total` count files. `bytes_saved`,
  `bytes_total` and `bytes_remaining` count canonical TXT bytes.
- `candidates_saved`, `candidates_total` and `candidates_remaining`
  count rows after deduplication within each file. A row in two files
  counts twice. Blocked rows also count. Older records can omit
  candidate counters when their values are unknown.
- When a line boundary is saved inside a file, `current.index` gives
  its one-based position in the submitted list. `current` repeats the
  byte and candidate counters for that file alone. The counters exclude
  paths, input IDs and fingerprints.

The worker rechecks local rules on resume. It may read a prefix again
and charge the budget again. That second pass does not increase the
saved position twice. A goal or budget can stop a run with a remainder.
Use queue counters for checks and `collect.bytes` on the single job for
charged bytes. A new saved boundary can change the ETag without a new
queue event.

This Python example gets IDs from the compact listing and reads two
snapshots of the same selection. Set `PROXY_WORKBENCH_KEY` in the
client environment and adjust the loopback port to match the local API.

```python
import os
import time
import httpx

with httpx.Client(base_url="http://127.0.0.1:8765/v1/", trust_env=False,
                  headers={"Authorization": "Bearer " + os.environ["PROXY_WORKBENCH_KEY"]}) as client:
    listing = client.get("jobs", params={"compact": "true", "limit": 50})
    listing.raise_for_status()
    ids = [row["id"] for row in listing.json()["items"]]
    if ids:
        params = {"ids": ",".join(ids)}
        first = client.get("jobs/progress", params=params)
        first.raise_for_status()
        snapshot = first.json()
        print(snapshot["totals"])
        time.sleep(2)
        next_poll = client.get("jobs/progress", params=params,
                               headers={"If-None-Match": first.headers["etag"]})
        if next_poll.status_code != 304:
            next_poll.raise_for_status()
            snapshot = next_poll.json()
        for item in snapshot["items"]:
            print(item["id"], item.get("state", "unavailable"))
```

An unchanged snapshot returns HTTP 304 with an empty body when the
offered ETag matches. Keep the same ordered IDs and credentials when
revalidating. The server checks access on every request. It can skip
recounting the queues when the ordered selection, permissions, scope
and SQLite database version still match a known tag. Any database
commit triggers a fresh read, even if it leaves the response unchanged.
The server retains only validators for these polls, never response bodies.
Use the individual job endpoint for detailed counters or a [recovery report](#inspect-a-private-interruption).

### Read private matches for several jobs together

Use one GET to compare results at one point in time. With `matches=true`,
`GET /v1/jobs/progress` requires an API key with `jobs.read`, `read.results`
and `read.results.detail`. Supply your own approved private search job IDs.
The key's collection and pool restrictions still apply. A missing or hidden
job has status 404 with no `matches`. A visible job of the wrong kind rejects
the whole request. With no `matches` option the response stays address-free.

```sh
workbench_api "$base/jobs/progress?ids=${first_id:?},${second_id:?}&matches=true&match_limit=10&sort=latency&max_latency_ms=150&min_valid_seconds=60" |
  jq '.items[] | {id, status, state, matches}'
```

- Keep the response private. The credentials for using the API are not
  included. Each visible item has the usual progress and a [current
  private selection](#poll-the-results-of-a-private-job) from the same
  SQLite snapshot. Entries follow the input order. A shared `as_of`
  records the final validity check. Check `valid_until` again before use.
- `match_limit` is optional and accepts 1–1000. It caps each job's
  requested goal. With `want=30`, `match_limit=10` and eight matches,
  `missing` is 2. This never changes the worker, starts a check or spends
  more of the job's quota. Sorting and timing filters work independently
  for each job and its earlier approved queues.
- The response holds at most 1000 addresses across the group. If the
  selection exceeds that size, the server rejects the whole request
  with HTTP 400. Request fewer jobs or a smaller `match_limit`.
- A weak ETag can validate the whole selection. Send it back with the
  same IDs in the same order and unchanged filters. An optional `wait_s`
  allows a conditional request to wait up to 15 seconds while a job is
  active. A write, changed access or the first lifetime cutoff can force
  a new read. A 304 retains the original `as_of`. An untagged response
  requires a fresh read. Do not reuse cached results after an access error.

When the HTTP 200 response covers all requested IDs, the top-level
`match_scope` is a 64-character lowercase hexadecimal digest of the
workspace and ordered job identities. It remains stable as measurements
and progress change. For [a resumed group wait](watch-jobs.md#resume-a-group-wait),
the CLI makes a fresh GET without an ETag and checks this digest and each
job's `last_seq`. A digest never grants access or replaces the ETag.

For a large queue with a positive `min_valid_seconds` and no latency
sort, the server can skip clearly short-lived or slow records before
decoding the full result. Reused matches still come first. Address order
within each group is preserved.

When several clients request the same group concurrently without a tag,
the server can share the initial scan. The key, grants, job order and
filters must match. Each client gets its own progress and result objects.
A waiting reader rechecks the snapshot, visibility, access policy and
remaining lifetime. A changed selection or an uncacheable response
requires a new scan. A finished group is never retained as a result cache.

For both single jobs and groups, a latency sort can check the remaining
lifetime and latency ceiling before looking up membership and country.
A sample of up to 16 items determines the lookup order. If most sampled
items still qualify, the server checks membership and country in small
batches starting with the fastest potential matches. It continues down
the ranking to replace rejected items. Every delivered address passes
the same checks in the same database snapshot.

For a command-line client see [one private snapshot](watch-jobs.md#take-one-private-snapshot).

### Read one set of distinct private addresses

Add `until_unique=N` to `matches=true` on `GET /v1/jobs/progress` to
select exactly N different addresses across the jobs. An optional
`min_per_job=M` reserves at least M of those addresses for each job.
For example, request five addresses with two or more from each search.

```sh
workbench_api "$base/jobs/progress?ids=${first_id:?},${second_id:?}&matches=true&until_unique=5&min_per_job=2&sort=latency&min_valid_seconds=60" |
  jq '.union | select(.ready) | .items[] | {job_id, proxy, valid_until}'
```

- Keep the same API key permissions and [private job requirements](#read-private-matches-for-several-jobs-together).
  If any job is missing or hidden, the whole request returns HTTP 404
  without addresses. A job of the wrong kind returns HTTP 400.
- N and M are integers from 1 to 1000. M requires N. The per-job
  `match_limit` defaults to N. Each job's approved goal still caps
  its contribution. These effective limits must cover N in total and
  M individually. M times the number of jobs must fit within N.
  Invalid combinations return HTTP 400. The 1000-address limit applies
  before deduplication. A smaller `match_limit` can hide alternatives.
- The progress rows omit `matches`. Check the top-level `union.ready`.
  When true, `union.items` contains N addresses with their source
  `job_id` and measurement. The selection uses one snapshot and
  `union.as_of` for every job. Check each `valid_until` again before use.
- Each address counts once. As in [watch-jobs](watch-jobs.md#require-a-minimum-contribution-from-each-job),
  the server can reassign overlapping addresses to satisfy all minima,
  then fills the remaining places in request order and each job's
  result order. With `sort=latency`, it ranks candidates across jobs.
  The assigned job supplies the entire measurement. When latency,
  reuse status and address all tie, request order breaks the tie.
  The server copies only the selected measurements into a complete
  union. The 1000-address limit still applies to the input lists.
- A shortfall returns HTTP 200 with `union.ready=false`, `items=[]`
  inside `union` and no addresses. `union.found` counts distinct
  candidates up to N and `union.missing` is N minus that count.
  If two jobs can only contribute the same address, a minimum can
  fail even when `missing` is zero. The server counts the eligible
  addresses after applying each job's limit and checking expiry. It
  skips group ranking if the distinct count falls short of N or a job
  has fewer than M candidates. `union.reused` counts reused measurements
  in the delivered list.
- The initial GET returns the current snapshot immediately. To wait
  for a change, send its ETag with the same IDs, goal, minimum and
  filters and add `wait_s`. HTTP 304 retains the previous snapshot.
  On a new HTTP 200, replace it in full. Never combine addresses
  from different polls.

### Read addresses shared by private jobs

**After 3.2.0, from source.** To find addresses that passed checks for
several of your services, add `intersection_want=N` to `matches=true` on
`GET /v1/jobs/progress`. For example, request two addresses shared by
your calendar and file service jobs, with over a minute of validity left.

```sh
workbench_api "$base/jobs/progress?ids=${calendar_job:?},${files_job:?}&matches=true&intersection_want=2&sort=latency&min_valid_seconds=60" |
  jq '.intersection | {ready, found, missing, at_limit, items}'
```

Use the [same API key permissions](#read-private-matches-for-several-jobs-together)
and supply 2–8 distinct `private_find` job IDs from **one private collection**.
Choose jobs with the service profiles you need. Two jobs may reuse a
measurement, so the job count alone does not prove independent checks.
The server reads only the approved queues in one snapshot. It starts no
checks and adds no candidates.

- Each filtered list keeps its original goal unless you lower it with
  `match_limit`. N must be positive and fit every list's effective goal.
  N times the job count must fit 1000, and the actual lists together
  must contain at most 1000 entries before intersection. Use
  `until_unique` and `min_per_job` separately. Invalid combinations or
  mixed collections return HTTP 400. A missing or hidden job returns
  HTTP 404 for the whole request. A changed queue or profile revision
  can return HTTP 409.
- The result appears under `intersection`. Progress rows omit `matches`.
  An address counts once, and its protocol, host and port must agree in
  **every** list. `found` counts shared addresses up to N. `missing` is
  N minus that count. When `ready=true`, `items` contains exactly N
  addresses. A shortfall returns HTTP 200 with `ready=false` and an empty
  `items` array. If `at_limit=true`, at least one list reached its cap.
  Other matches may exist beyond that list. A small `match_limit` can
  hide an overlap even when both services have enough results.
- Each item reports the oldest `checked_at` and earliest `valid_until`
  across jobs, and a country only when all agree. `reused` is true if
  any job reused the measurement. The group counts such items in its
  delivered list. Reused addresses come first, then canonical address
  order. With `sort=latency`, the smallest worst-case `latency_ms` wins
  first, with that same order for ties. An incomplete timing sorts last
  and omits `latency_ms`. A `max_latency_ms` ceiling requires a passing
  measurement in every job.
- The [same expiry and stability filters](#poll-the-results-of-a-private-job)
  apply to every list. Check the shared `as_of`, each `valid_until` and
  any `history_until` before use. To [wait for a change](#wait-for-selected-jobs-to-change),
  reuse the ETag with identical IDs in the same order and the same
  filters. Replace the whole snapshot on HTTP 200.

### Wait for selected jobs to change

For a live dashboard, first fetch the snapshot and retain its quoted
`ETag`. Send the same ordered IDs to `GET /v1/jobs/progress` with
`If-None-Match` and `wait_s`. The default wait is zero. The server
accepts a single number from 0 to 15 seconds, including fractions.

- A missing or different ETag returns the current snapshot immediately.
- A matching ETag lets the server wait until a visible change. HTTP 200
  replaces the snapshot and its tag. HTTP 304 has an empty body.
- Close the request to stop waiting. To reconnect, reuse your last tag
  only for the same ordered selection and API identity. Start without a
  tag after changing either. Each response is a current snapshot, so a
  short-lived intermediate state can be missed. Use the job events
  stream when you need every transition.

The wait holds a concurrency slot and the key's quota while leaving
SQLite read transactions closed between samples. At most eight waits
can run at once, capped at half the configured server concurrency.
A single-slot server replies immediately. The server checks for changes
at increasing intervals up to two seconds and refreshes the snapshot and
access rights at least every four seconds during an idle wait. The wait
is also capped by the server's request timeout. Allow extra client time
for authentication, reading and response delivery.

This example watches the first page of visible jobs for up to six
responses. It sends at most one outstanding request. Use the existing
local API port and a key with `jobs.read`.

```python
import os
import time
import httpx

with httpx.Client(base_url="http://127.0.0.1:8765/v1/", timeout=25,
                  trust_env=False,
                  headers={"Authorization": "Bearer " + os.environ["PROXY_WORKBENCH_KEY"]}) as client:
    listing = client.get("jobs", params={"compact": "true", "limit": 50})
    listing.raise_for_status()
    ids = ",".join(row["id"] for row in listing.json()["items"])
    if ids:
        tag = None
        for _ in range(6):
            headers = {"If-None-Match": tag} if tag else {}
            reply = client.get("jobs/progress", params={"ids": ids, "wait_s": 12}, headers=headers)
            if reply.status_code == 304:
                time.sleep(0.5)
                continue
            reply.raise_for_status()
            tag = reply.headers["etag"]
            snapshot = reply.json()
            print(snapshot["totals"])
            for entry in snapshot["items"]:
                print(entry["id"], entry.get("state", "unavailable"))
            time.sleep(0.5)
```

Replace the entire local view on each 200, including newly hidden rows.
On 401 or 403 discard previously displayed data and stop polling. A 429
requires waiting at least the indicated `Retry-After` before reconnecting.
The example stops on errors instead of retrying automatically.

## Read progress and decide what to do next

Poll `GET /v1/jobs/{id}?progress=true`. When enabled, `check_as_collected`
is `true` in both the submission response and the job details. During
`phase: "collect"`, checks can already finish and `progress.total` can
grow. A zero pending count at this point can be temporary. The queue is
fixed once `phase` changes to `"check"`.

On paused jobs the same progress poll can return `pause_reason`.
`paused_by_user` means an explicit pause was recorded.
`heartbeat_timeout` means recovery paused a job after missing heartbeats.
The field is absent if the last state change cannot confirm the reason,
after a resume or cancellation, and on requests without `progress=true`.
A pause does not imply a failed proxy.

Read list costs under `collect` and check costs at the top level.
`budget_remaining.seconds`, when present, is the shared time remaining.
`progress.finished` includes failures. Use `passed` for
successful endpoints and `found`, `requested` and `goal_met` for the search.
A `partial` job can meet its goal early. A `succeeded` job can exhaust the
queue with fewer matches than requested.

For combined runs, compare `run_time_to_first_pass_s` and `run_time_to_n_s`
across modes. These measure active worker time from the beginning of collection
to the first pass and the goal. Collection time is counted once. Queue wait,
paused time, network delivery to the client and the next poll are excluded.
The original fields `time_to_first_pass_s` and `time_to_n_s` keep their old
origin. For a sequential run they start at the check phase. For an overlapping
run they include waiting for source batches. A cached pass can give zero.
`sampled_at` is the Unix timestamp of a live progress sample.

A progress poll reads the job, queue counts, event position and execution
checkpoint in one committed snapshot. On indexed databases, the query for
queue counts also reads `progress.last_seq`. Older stores without the
queue index keep the grouped scan and a separate event lookup within the
same snapshot.

When you poll the same job without a validator, the server can reuse
the queue counts and event position if the database version is unchanged.
It still checks access and reads the job and its checkpoints for each
response. A commit invalidates the counts even if it adds no job event.

For repeated reads of the same job, send the last quoted `ETag` in
`If-None-Match`. With `progress=true`, the server can also skip this
read for an unchanged snapshot, including when you request `eta=true`.
Keep the same query options. For [private job matches](#poll-the-results-of-a-private-job)
the check includes the validity window because matches can expire between commits.

| `stop_reason` | Next step |
| --- | --- |
| `want_reached` | Use the matches. Pending checks may remain. |
| `want_short_*`, `want_unreachable_*` | The queue yielded too few matches or none. Review the collection and search unit. |
| `E_LIMIT_BUDGET`, `E_LIMIT_BODY`, `DEADLINE_EXCEEDED` | Inspect `budget_remaining` and the profile limits. Submit a new job to change limits. |
| `RATE_LIMITED`, `TARGET_UNAVAILABLE` | Inspect `target_status` and zero-based `target_index`. Wait until `next_attempt_at` (Unix seconds) when supplied. |
| `LOCAL_NETWORK_UNAVAILABLE` | Restore local connectivity before retrying. |

Send an empty JSON object to `POST /v1/jobs/{id}/pause`, `/resume`, `/cancel`
or `/retry` with a separate idempotency key for each action. Resume keeps
the paused job's ID, spending and any fixed queue. It skips successfully
processed lists if the source plan and local rules are unchanged. Cancel
ends the job. Retry creates a new job with fresh budgets for remaining
eligible items, excluding blocked or removed members. Retrying a run before
its queue is fixed returns HTTP 409. Afterwards it starts a recheck without
downloading lists again.

For completed HTTP 502, 503 or 504 measurements in a private check,
[review the original queue and confirm one bounded retry](../proxies/outage-retry.md#retry-from-the-local-api).
Use `POST /v1/jobs/{id}/outage-retry-plan` and then `POST /v1/jobs/{id}/outage-retry`
on the same loopback-only API. A protected pause has its own
[recovery workflow](#inspect-a-private-interruption).

### Control an explicit list of jobs

Send `POST /v1/jobs/batch` with a bearer key that has `jobs.control`
and a new `Idempotency-Key`. Choose one action for the whole list.
The only actions are `pause`, `resume` and `cancel`. Supply 1–50 distinct
job IDs in the order you want the results returned.

```json
{"action":"pause","job_ids":["job-001","job-002","job-003"]}
```

An invalid action, duplicate ID or malformed list rejects the entire
request before any change. An accepted batch returns HTTP 200. Inspect
each entry in `items`, since some jobs may have refused the action.

```json
{
  "action": "pause",
  "items": [
    {"job_id":"job-001","status":200,"state":"paused","changed":true},
    {"job_id":"job-002","status":200,"state":"paused","changed":false},
    {"job_id":"job-003","status":404,"code":"E_STATE_NOT_FOUND"}
  ]
}
```

- A successful entry gives the resulting state and whether it changed.
  Resume returns the existing job to `queued`, keeping its original budget.
- Missing jobs and jobs outside the key's current scope both return 404.
- An invalid state transition gives 409 with `E_STATE_JOB_TRANSITION`.
  CLI-owned jobs, interactive rechecks and running jobs without a durable
  worker heartbeat give 409 with `E_CONFLICT_REVISION`.

Only listed jobs are considered. No action creates a retry or follows
related jobs. Changes and a receipt commit together. The receipt stores
hashes of the request identity and ordered input, plus outcome codes.
Repeat the same action and ordered IDs under the same API identity and
idempotency key to recover the original outcome, even after a restart.
Access is checked again. A replay cannot pause a job that has since resumed
or apply a previously refused action after a permission change. Changing
the action or ordered list under that key returns HTTP 409. Use a new key
for a new decision.

### Control selected jobs in Desktop

Open the jobs card and select individual rows or all eligible rows on
the current page. Choose **Pause**, **Resume** or **Cancel**. An action
is available when it applies to every selected state. Review the job IDs
and states in the confirmation dialog before applying the action.
Changing pages removes selections that are no longer visible.

The authenticated Desktop route calls the same `jobs.batch` operation.
It binds each selection to the creation time, state and last event number
shown in the table. The service compares these fields inside the write
transaction. A changed job gets an individual 409 with
`E_STALE_SELECTION`. Other eligible jobs can still change. The results
remain visible while Desktop refreshes the queue. CLI-owned jobs have no
selection checkbox, and the same ownership protections apply on the server.

If delivery of the response is uncertain, review **Repeat same request**.
It keeps the original selection, expected values and request ID. It can
complete an uncommitted request or retrieve the original outcome.
Desktop never repeats the request automatically.

### Explain saved private HTTPS checks

**After 3.2.0, from source.** To find out why a private queue stopped or
how many entries passed each service, send one of these requests with an
API key that has `jobs.read`, `read.results` and `read.results.detail`.

```http
GET /v1/jobs/job-0123456789abcdef?digest=true
GET /v1/jobs/progress?ids=job-0123456789abcdef,job-fedcba9876543210&digest=true
```

Use IDs from Jobs. For the summary send only `digest=true` on one job or
add `ids` on the batch route. Supply 1–20 distinct IDs in one comma-separated
list. An invalid list returns HTTP 400. Each read uses a single snapshot
of saved observations. It sends no requests to services or proxies, starts
no jobs and changes no verdicts.

- One job returns `id` and `digest`. A missing, hidden or ineligible job
  returns HTTP 404.
- A batch returns HTTP 200 with `requested`, `visible`, `totals` and
  `items` in request order. Read `items[].status` first. A 200 item has
  progress and a digest. A 404 item has only the supplied ID, status and
  `code: E_STATE_NOT_FOUND`. Only 200 items contribute to totals.

The reader considers the 20 most recent paused or completed private
checks, rechecks and runs in the key’s collection and pool scope. Choose
a [saved HTTPS queue](../vpn/target-health.md#explain-a-saved-https-queue)
with up to 500 credential-free entries. A paused queue needs a recorded
interruption. Search predecessors and jobs supplying reused measurements
must also be visible within that window. Ineligible profiles, removed
membership and blocked addresses make the affected digest unavailable.

Read `digest.finding`, then `queue.confirmed`, `queue.total` and
`queue.pending` inside the digest. For example, `service_pause` with
`http_status: 503` and six pending entries means the service returned
503 and those entries still have no verdict. `services[].service` follows
profile order starting at 1. `attempts` counts settled requests.
`runs` can include provisional attempts. `history` compares eligible
visible jobs on the same paths. It contributes no extra attempts to the
selected job. A recorded `wait_until` gives this job’s own deadline in
Unix seconds. It grants no permission to resume.

Repeat the same request with `If-None-Match` and the quoted `ETag`.
A 304 retains the previous report. Access, measurement validity and
waits are checked again even without a new job event. If the snapshot
keeps changing during the read, HTTP 503 means to read again later.

### Trace recurring private HTTPS failures

**After 3.2.0, from source.** Add `recurrence=true` to either
[HTTPS digest](#explain-saved-private-https-checks) request. Use the same
API key and permissions. Omit the option for the original response.

```http
GET /v1/jobs/job-0123456789abcdef?digest=true&recurrence=true
GET /v1/jobs/progress?ids=job-0123456789abcdef,job-fedcba9876543210&digest=true&recurrence=true
```

In [watch-jobs](watch-jobs.md#read-saved-private-https-digests), use
`--snapshot-digest` for one read or `--digest` to follow changes.

```sh
python -m proxy_workbench watch-jobs --job job-0123456789abcdef --snapshot-digest --recurrence
```

Read `digest.services[].history.recurrence` for each visible job. For
example, `history.failed_paths` of `[1, 0, 1]` means one path failed,
all passed, then one failed. A final episode with `returned_from: 1`
confirms the same failure on the same path. For `different_failure`,
read `changes` to see whether the paths, scope or result changed.
A `mixed` episode breaks the chain. Compare the
[episode fields](../vpn/target-health.md#did-the-same-failure-return) separately
for each service.

Job numbers in episodes start at 1 in that service's `failed_paths`,
oldest first. Only visible, complete measurements in the same collection
and profile revision with matching network, paths and access identities
qualify. A gap in comparable measurements ends the comparison.
`failed_item` uses the selected queue's order. No earlier IDs or addresses
are included. With fewer than two comparable jobs, `evidence` is
`insufficient_jobs` and there is no episode list.

Use the ETag from this view only. `evidence` changes from `proxy_paths`
to `historical` as soon as any compared job becomes stale, even if the
selected queue remains fresh. No direct service check confirms a cause.
Request path pages separately. All existing digest limits apply. If a
group exceeds the CLI's 256 KiB response limit, request fewer jobs.

### Read interrupted paths for one service

**After 3.2.0, from source.** To see which original entries passed later,
choose one interrupted private job and the service number from
`digest.services[].service`. Use the same three permissions and key as for
the [HTTPS digest](#explain-saved-private-https-checks).

```http
GET /v1/jobs/job-0123456789abcdef?digest=true&path_service=2&path_limit=50
```

The response contains `id` and `path_recovery`. Service and queue position
numbers start at 1. `queue_size` covers the original queue, `total` counts
its identified interrupted paths on the requested service. `counts` gives
totals for the whole selection, even on a short final page. The three
outcomes add up to `total`.

| `items[].outcome` | Evidence on this service and item |
| --- | --- |
| `recovered` | All planned attempts passed in the last run to reach this path. |
| `still_failing` | The path failed again. Compare `first_failure` and `last_result`. |
| `unconfirmed` | No follow-up, or the latest attempt was inconclusive or rate limited. |

For example, `item: 7`, `first_run: 1`, `first_failure: http_503`,
`last_pass_run: 2`, `last_run: 3` and `last_result: http_502` mean entry 7
passed once and failed again. Other failure codes are `http_504`,
`connection` and `device_network`. A follow-up can also be `passed`,
`inconclusive` or `rate_limit`. Without a later attempt the row omits
`last_run` and `last_result`. These [saved attempts](../vpn/target-health.md#compare-the-same-path-after-a-pause)
can be provisional. They grant no current verdict or permission to resume.

Run numbers start at the oldest of up to 20 retained runs. Comparisons
start after the last gap in `unavailable_runs`. Missing or damaged positions
can leave `items` empty even after a service-wide recovery. At the top of
`path_recovery`, `last_run` is the latest queue stop code. Optional
`stop_service`, `http_status` and `wait_until` (Unix seconds) refer to that
job. Another service can have caused the stop.

Pages follow increasing `item`. Request a `path_limit` of 1–100, default
100, subject to the server's lower page limit. Send the returned
`next_cursor` as `path_cursor` with the same selection until it is null.
Check the same `source` on every page and the final row count before
using any rows. An HTTP 409 means the cursor no longer matches. Discard
the partial report and start at page one. A conditional GET of page one
checks the entire selection, including later pages and the job's wait.
An HTTP 304 retains the previous complete report.

Only the single-job route accepts these options. Duplicate, incompatible
or malformed parameters return 400. Each page rechecks grants, current
membership, local blocks and the saved queue and profile. A missing,
ineligible or hidden job, a job without a recorded interruption, or a
service outside the profile returns 404. On denial or loss of visibility
discard the report. [watch-jobs](watch-jobs.md#read-interrupted-paths-for-one-service)
can read and validate all pages for you.

### Inspect a private interruption

**After 3.2.0, from source.** Enable [pause on a private HTTPS interruption](../vpn/target-health.md#pause-a-private-check-when-connectivity-changes)
for the worker. Use a private collection, an active HTTPS profile and up
to 500 credential-free members. In addition to ordinary checks and
rechecks, a [stored-only run](#checking-only-an-existing-collection)
can participate when `no_sources` is true and `reuse_fresh` is explicitly
false. Omit `want` and private search options for that sweep.

A [private endpoint search](../vpn/target-health.md#continue-a-private-search)
with `private_find: true` and `no_sources: true` uses the same protection
on its own fixed queue of up to 500 members. The search can reuse fresh
results and stop at `want` with entries still pending. Resume the same job.
For signed limits use the [separate review and approval](#resume-an-interrupted-signed-search)
instead of the general recovery report and controls below.
Retrying cannot duplicate the interrupted search or reset its limits.

The worker seals the member
queue once before the first attempt. It keeps both the request digest and
a separate digest of that ordered selection.

To [review several interruptions](watch-jobs.md#inspect-recovery-for-several-jobs)
in one read, use `GET /v1/jobs/progress?ids=job-001,job-002&recovery=true`
with `jobs.read`. The response preserves the order of the requested IDs.
A hidden job prevents the entire read. A wait can expire without a stored
event, so a conditional read can return a fresh body and ETag. Read
`recovery.stop_reason` and `recovery.status` per job. A successful read
does not authorize a resume.

With `jobs.read`, send `GET /v1/jobs/{id}?recovery=true` on its own.
Read the `recovery` object. The operation reads the saved job without
submitting checks or sending the service a direct request.

| `status` | Meaning |
| --- | --- |
| `eligible` | The same paused job is eligible to resume. Use `POST /v1/jobs/{id}/resume` with `jobs.control` and a new idempotency key after reviewing the cause. The worker checks again before dispatch. |
| `wait` | If present, `until` is the deadline of this job in Unix seconds. A shared wait can last longer or have no visible deadline. Read the report again before resuming. |
| `rate` | The service returned a rate limit. Continuation through this mechanism is unavailable. |
| `spent` | A budget ended with unfinished work. |
| `changed` | The original selection, evidence, profile or local rules could not be verified. |
| `history` | The job finished. Review each service’s outcomes. |
| `not_recorded` | No saved protected interruption report is available for this job and state. |

Where available, `finished` and `total` count queue entries. `remaining`
reports known limits. `services` follows the original target order and
contains the number of incidents, recoveries and the [observed outcomes](../vpn/target-health.md#follow-one-service-across-continuations)
in each retained window. A recovery in one service does not establish
the availability of another service, a direct path or every earlier proxy.
The worker never reclaims requests, bytes or active time spent before
the interruption. Adding a member cannot enlarge the original queue.

### Retry during a service cooldown

If a check has a future service deadline, `POST /v1/jobs/{id}/retry`
returns HTTP 409 with `error.code` set to `E_CONFLICT_REVISION`.
The `Retry-After` header gives the remaining seconds, rounded up.
`error.details.next_attempt_at` is the deadline in Unix seconds.
`error.details.target_status` gives the original HTTP status when known.
Other 409 responses can have different causes. Check for the deadline
before scheduling another attempt.

This refusal creates no job or queue and leaves the `Idempotency-Key`
available. Once the deadline passes, resend the same request with that
key. If the retry was already accepted, replaying it returns the same
job ID, including after an API restart.

## Source reuse and scheduled skips

A job can resume without downloading completed sources again. The optional
top-level `sources_reused` counts source plans skipped during collection
because the same job had already committed them. It is included in
`sources_done` for a collection or `collect.sources_done` for a combined
run. It is separate from network request counts, conditional downloads
and fresh check reuse. The server omits the field if it has no positive
count. A missing field is not evidence that a request was sent.

For a scheduled public check, `GET /v1/jobs/{id}?progress=true` also
reports the following fields when the scheduler recorded its decision.

| Field | Meaning |
| --- | --- |
| `quarantine_before_queue` | Addresses omitted before the job queue was frozen |
| `quarantine_in_queue` | Already queued addresses subsequently held back |
| `quarantine_skipped` | Sum of both counts |
| `quarantine_until` | Earliest known eligibility time in Unix seconds, otherwise null |

The original queue total excludes the first count and includes the
second. A blocked item can be finished without being measured. Check
`checked` for actual measurements. A partial job with no measurements
can return `E_PUBLIC_QUARANTINE` or `E_STATE_NO_OBSERVATION`. Neither
replaces an existing publication. The displayed time is a lower bound,
not a promise that a job will run at that instant. An in-flight job only
reports execution counters when they match the committed queue position.

## Stream committed measurements

### Recorded exit geography

On schema 21, `GET /v1/results/{id}/observations` returns the following
nullable fields in each observation alongside its original verdict.

| Field | Meaning |
| --- | --- |
| `exit_ip` | Normalized global IP reported by the judge for this check |
| `exit_country` | Country from the local IP database available to that scan |
| `exit_country_source` | `observed_exit` when the observed IP could be classified |
| `exit_country_at` | Time of the underlying echo, in Unix seconds |

A credential-free endpoint with only a source country has no measured
exit. If the judge is inconclusive, the new fields stay empty. A missing
country file can leave an IP with no country. A scan loads its lookup at
most once, when an eligible exit first needs it. Older verdicts are not
backfilled. A scoped caller receives only observations with a visible job,
even if several collections use the same endpoint. The 200-row limit
applies after this filter. Treat these responses as sensitive.

The local `endpoints.hosting_basis` field labels an ASN organization-name
heuristic, never proof that an address is residential. The `pools.quota_basis`
field follows the saved policy. Its values are `exit_ips` for policies with
an exit IP cap and `endpoints` otherwise. Public pool responses keep the
existing `count_unit` names.

`GET /v1/jobs/{id}/results` returns a bounded window of server-sent events
in completion order. Use it for `run`, `check`, `recheck` or `quick-test`.

```sh
workbench_api -N "$base/jobs/${job_id:?}/results?wait_s=5&limit=100&history=true"
```

For each `check.result`, parse the JSON after `data:`. Its nested `data`
object includes `proxy`, `state` and `reused`. A `done` item can have failed.
Read `data.passed` for a new measurement. Reused observations omit that
field. `checked_at` and `valid_until` are Unix seconds when present.

Save the opaque `id:` value after processing each event. Set `CURSOR` to
that value and reconnect to the same job's results stream.

```sh
workbench_api -N -G "$base/jobs/${job_id:?}/results" \
  --data-urlencode "cursor=${CURSOR:?}" --data 'wait_s=5&limit=100&history=true'
```

`limit` accepts 1–1000 events (default 100). `wait_s` accepts 0–10 seconds
(default 0). An empty window can mean work is still running. Check job
progress and keep the last cursor. The `/events` stream has separate
cursors. Keep a separate cursor for each job. After a pause, resume the
same job and continue with the last result ID, even if its queue grew
while collection was running. A retry creates a new job, so start that
stream without a cursor. Cancellation leaves committed measurements
available. Results exclude addresses removed from the collection.

The local HTTP server can reuse one idle read-only SQLite connection for
job progress, events and results. Each database read uses a fresh committed
snapshot that the server releases before sending data or waiting.
Reconnecting with a cursor checks your current access and collection
membership again.
When replaying a saved job, the server skips the event scan for an
archived or empty collection. For a partially cleared collection, only
remaining members count toward the page limit. Resume with the last
event ID. This stream does not use HTTP ETags.

The server retains a bounded history shared by streams. Replaying a
result refreshes its cursor without consuming another slot. A cursor
from a different stream is rejected (HTTP 400). If a cursor has expired
(HTTP 409), refresh job state and replay from the beginning, deduplicating
by event ID. A missing job and a job outside the key's collection scope
both return HTTP 404 for a correctly formed cursor belonging to that job.

With `history=true`, passing observations can include
`data.history.completed_intervals`. After three observed success-to-failure
intervals, look for `median_observed_uptime_s` and `suggested_recheck_at`
under `data.history`. The suggested Unix timestamp is half the median
interval after the check, capped at expiry. It changes no schedules or
validity periods.

The server reads up to 64 earlier observations per endpoint and profile
revision, then checks the collection, network and access identity. Each
batch of up to 32 results and its history share one SQLite snapshot. The
server releases that snapshot before sending the batch. When HTTP readers
request the same ordered batch from the same commit, they can share a
history scan already in progress. Each request still checks access,
membership and its cursor independently. The server discards the shared
hints when the scan finishes. Omit `history` to skip these reads.

## Read the current publication

`/status`, `/proxies` and the `/v1/results` routes read the generation named
by `exports/current.json`. The server verifies that generation's checksums
once when the pointer or the generation files change. Concurrent readers wait
for that one load and then share it. A pointer or generation that fails
verification is refused until a valid publication replaces it.

To inspect a published endpoint, use `GET /v1/results/{id}/observations`
with its `endpoint_id` and the `read.results.detail` permission. This
returns up to 200 saved observations from the local database, newest
finish first. The server selects the window before loading the full
verdicts. The response has no continuation cursor.

The parsed pointer is reused while its file identity, size and timestamps are
unchanged. During the first two seconds after a pointer is written, the
server reads it on every request, so a quick same-size edit is still
detected. Publish with `exportsvc.publish`: it replaces the pointer
atomically. On a local synthetic set of 2,000 rows, one reader's check
dropped from about 70 µs to about 22 µs. With eight concurrent readers,
throughput rose from about 4,000 to about 14,000 checks per second.
`tests/proxies/export/test_publication_cost.py` checks the number of parses and loads.

### List stable proxies

Use `stable_only=true` on `GET /v1/results`, `GET /v1/results/top` or
`GET /v1/results/random` with a key that has both `read.results` and
`read.results.detail`. For example, list the fastest stable HTTP proxies
in the current publication.

```sh
workbench_api -G "$base/results" --data-urlencode stable_only=true \
  --data-urlencode protocol=http --data-urlencode sort=speed \
  --data-urlencode include_age=false --data-urlencode limit=50
```

For a small selection, ask for the three fastest stable proxies or draw
two at random from the stable proxies checked in the last five minutes.

```sh
workbench_api -G "$base/results/top" --data-urlencode stable_only=true \
  --data-urlencode sort=speed --data-urlencode count=3
workbench_api -G "$base/results/random" --data-urlencode stable_only=true \
  --data-urlencode max_age_seconds=300 --data-urlencode count=2
```

Both selections filter the full visible publication before applying
`count`. The top route keeps the requested order and defaults to 10 rows
(1–1,000). The random route samples without replacement and defaults to
one row (1–100). A lower server limit also applies. Supply `count` and
`stable_only` at most once each. Neither selection accepts `limit` or
`cursor`. If too few rows qualify, the server returns only those rows,
possibly an empty `items` array, with HTTP 200.

Workbench checks the last 10 confirmed outcomes within seven days, up
to the published measurement time. At least five must be available,
at least 80% must have passed, and the latest confirmed outcome must
be a success less than 24 hours old. A check counts once across all
targets and retries. Only a verified transfer counts as a pass. Definite
proxy refusals and authentication failures count as failures. An outage
at the target or an inconclusive attempt contributes neither.

The filter uses local history for the exact published collection,
profile revision, network and credential-free access. Scoped keys can
use only observations attached to visible jobs. Missing history,
ambiguous timestamps or a changed measurement can leave a proxy out.
The server performs no new checks. Other filters, freshness and sorting
still apply before pagination. `sort=stability` alone orders by latency
jitter. Omitting `stable_only` or setting it to `false` skips the history
read and needs only `read.results`.

The ETag reflects the full qualifying set, even for a small selection.
A new random draw or a change in displayed ages can also change the tag.
On `GET /v1/results`, keep the same filters when following `next_cursor`.
If membership changes on any page, an old cursor returns 409. Restart
from the first page. A weekly cutoff or an expiring success can change
the list even without a new publication.

### Poll results without downloading an unchanged page

Use `GET /v1/results?include_age=false&limit=100` for repeated reads. The
default response includes `age_seconds`, which can change between requests
even when every proxy stays the same. With `include_age=false` only that
field is omitted. You can still display age from `checked_at` and the
current time. Keep the same filters and age option when following a cursor.

Save the response's `ETag`, including both quotes. On the next request
for the same page, send it in `If-None-Match`. A 304 has an empty body.
Reuse your last successful answer for that page. Replace it on 200 and
restart pagination on a cursor conflict. Never reuse data after access
is denied.

Every request checks current credentials, quotas, the publication and the
selected rows. A moving `max_age_seconds` cutoff or an expired record can
change the answer without a new publication. A changed total also changes
the ETag even if the visible items stay the same. The server remembers
up to 32 successful page validators with no payloads or access tokens.
When the validator matches, the HTTP handler can return 304 without
copying or encoding the selected rows. A cache miss still produces the
usual response, including the same field order and privacy checks.

### Poll one collection and profile

For a publication containing several collections or profiles, specify
`collection_id`, `profile_id` and `profile_revision` together. Repeated reads
and cursor pages in the same order can reuse the last nonempty group of
fresh results, including when a protocol filter is set. The server keeps
up to 131,072 matching row references in that group. It checks access on
each request and discards the group when freshness or publication changes.
Age, latency, throughput, hosting and anonymity filters still use their
own selection rules.

### Open a result card while a list is loading

Read `endpoint_id` from a listed item and request `GET /v1/results/{id}`
with `read.results.detail` on the same collection. A key with only
`read.results` can list rows but cannot open the card. An unknown ID and
an ID outside the allowed collections both return 404.

The first lookup indexes a prefix of the current publication. A later
lookup extends it if needed. A deep or missing ID can still require the
entire publication. The index stores positions, so lookups see updated
ages after expiry. Each request checks access again. A new publication
starts a new index. For a stable identity use the ID, since several
protocols may share a `host:port` name.

### Page through a filtered result list

Follow `next_cursor` to read every page of a filtered `/v1/results` listing:

```sh
workbench_api -G "$base/results" --data-urlencode protocol=http \
  --data-urlencode max_latency_ms=400 --data-urlencode sort=speed \
  --data-urlencode limit=100
```

For fresh results, Workbench builds indexes on demand by sort order,
protocol and country. It reuses measurements across pages and changes
of the numeric bounds. No access key, cursor or requested threshold is
stored in the index. It expires on a freshness transition or publication.

- `sort=speed&max_latency_ms=400` can find the last qualifying latency
  by binary search, including for a list such as `country=DE,NL`.
  For several countries, the server can sort just the fresh rows matching
  the countries and protocol, even in a larger publication. It retains
  one such order of up to 131,072 rows. Later pages can use the same
  latency column without reading throughput or walking earlier pages.
- For `sort=quality&country=DE,NL&min_mbps=4&max_age_seconds=300`, the server
  can skip sorting on the first page when the selected rows already follow
  the quality order. It can also narrow a previously ordered set that
  covers the requested countries and protocol. It checks descending score,
  then ascending latency and proxy address. Exact ties keep publication order.
  When rows arrive out of order, the server reads those three fields in
  one pass before sorting. The query and cursor format stay the same.
- `sort=bandwidth&min_mbps=4` uses binary search on descending throughput.
  Equal readings are included. A missing measurement never meets a limit.
- You can combine `min_mbps` with `max_latency_ms`, multiple countries,
  and `exclude_hosting`. The last eligible selection uses at most two
  numeric columns with a combined payload of 2 MiB. Excluding hosting
  can leave gaps in the throughput order. The service scans the numeric
  values in this case and copies only the page it returns. Building the
  columns can increase latency on the first request.

For `max_age_seconds`, the server can reuse a timestamp column across
pages of the same fresh sort, protocol and country selection. The column
holds at most 131,072 timestamps (1 MiB) for the most recent selection.
For a key restricted to some collections, the server can first narrow
the candidates by age and measurements. It applies the key's current
collection access and any profile or anonymity filters before counting
results or applying the cursor. The index contains no per-key selection.
Every request uses its own clock and permission checks. Expiry or a new
publication invalidates the column. For a first request with multiple
limits, the server can prepare timestamps and measurements in one pass.
For 128 to 131,072 rows, all five numeric sorts can use temporary
columns. The server falls back to the original ordering function for
unsupported data.

For more than 131,072 fresh rows, an age or minimum throughput filter
can still narrow the first sort. This also applies when that many rows
remain after filtering by protocol or a single country. For example, a request with
`sort=speed&max_age_seconds=600&min_mbps=35&max_latency_ms=150`
can sort just the matches if at most one eighth of the candidates pass.
For `sort=quality` and `sort=speed`, the server checks both sort
measurements in one pass over all fresh rows, including those outside
the filter. If a value such as NaN could change the order, it sorts the
full candidate list first. When rows expire, a successful check still
applies to the remaining rows. New admissions and new publications
require a fresh check. Each page rechecks the caller's access and
filters. Broader queries build a shared order that later pages can reuse.

For example, try `sort=quality&min_mbps=1&max_age_seconds=3000&limit=50`
or change `sort` to `speed`. With 131,073 to 262,144 candidates, a broad
query can scan the rows in publication order and sort their positions.
The server keeps one position array of up to 1 MiB alongside the shared
order. It discards the array when the fresh set changes. Each page
applies your current filters and access rights before counting or slicing
the results. Larger selections still support the same queries and cursors.

For this combination of age and throughput limits, the server first
checks whether more than one eighth of the candidates match. If so,
it can read the sort fields and mark matching positions together.
This applies when the key covers all fresh collections and there are
no further filters beyond a protocol or a single country. The shared
order includes rows outside the current limits, so you can start a
new search with wider limits. Missing throughput never passes a positive
minimum.

Subsequent pages can reuse one bitmap of matching positions, up to 32 KiB.
The server keeps the measured values on either side of each cutoff.
It checks the current time and limits against those values before reusing
the bitmap for the same order. If a row crosses a cutoff, the server
recalculates the selection. Expiry or a new publication discards the
bitmap. A key with narrower access cannot use it. Displayed ages and
page validators still reflect the current request.

On a local loopback test with 200,000 verified synthetic rows and
195,633 matches, the median second page over nine runs fell from
104 to 2.6 ms for `speed` and from 124 to 3.5 ms for `quality`.
Each run started with the publication loaded and no cached sort order.
The test followed the first cursor with the example limits above and
compared the entire response body and ETag against the previous version.

For a single page the server can collect matching positions in a
request-local array and read just the rows at the requested positions.
Reusing the same cursor still rechecks the caller and the current time.
An expired tail can produce an empty page.

When you combine `max_latency_ms`, a positive `min_mbps` and
`max_age_seconds` on 4,096 to 131,072 fresh candidates, the second
request in the same order sorts only the timestamps. You can switch
between several sets of limits and return to a previous one. The server
keeps up to eight recent bitmaps for each of the three measurements.
Limits that select the same measured values share a bitmap. A new latency
or throughput range requires a scan of just that column, unless the rows
are already ordered by that measurement. For example, `sort=speed` uses
binary search even for a new latency limit. Excluding hosting can break
the throughput order.

Each request checks the age limit against the current clock. If the
number of expired rows has changed, the server updates the nearest
available timestamp prefix. It combines the three sets of positions with
the current access checks, counts all matches and skips blocks of 1,024
positions on the way to a deep page.

The index covers one order and hosting mode per freshness window. It uses
one 32-bit position array and at most 384 KiB of measurement bitmap data.
For restricted reads, the server can group rows by collection, profile,
revision and anonymity during the first measurement scan. It reuses the
first page’s separate latency and throughput masks on the next page and
adjusts the expired positions for the current time. Building these masks
can add work to the first page when few rows meet the limits. The groups
share the same row order, using up to 64 disjoint bitmaps. Each bitmap
needs at most 16 KiB of bits.

Finding even one collection outside the key’s scope lets the server skip
a separate scan of all collection IDs. It can skip per-row or per-group
access checks only after confirming that the key covers every collection.

The server checks each group's access on every request and discards the
combined selection after use. More groups or unsupported fields fall back
to the usual scan. Changing sort, protocol, countries or hosting mode can
require a rebuild.

For fresh rows, the service can verify once per publication window
that a collection, profile, revision or anonymity level is uniform.
This also works with latency and throughput limits. The server records
only the uniformity flag for each requested field.
Each caller still needs access to the whole publication to use this shortcut.

Larger selections, partial permissions, mixed fields, additional filters
and requests for stale or unknown records can require
a full pass over the applicable rows.

The server checks whether the key covers every collection in the current
publication before taking a shortcut. Otherwise it checks access by
group or by row. A malformed collection identifier in a legacy file is treated as
unknown. It never grants access to a restricted key.

`tests/web/api/test_filtered_page_cost.py` follows cursors over loopback and
checks items, totals, order, scope, expiry and a publication change.
It measures access to result fields separately from the numeric scan.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
