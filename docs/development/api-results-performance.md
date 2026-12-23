# Paging through published API results

For a long [results list](../automation/api.md), keep the filters and sort order fixed and pass
each `next_cursor` back as `cursor`. With `stable_only=true`, the server still
checks the caller's permissions, history version and time window on each request.
A change in the selected addresses can invalidate a cursor even when the first
page looks identical. On HTTP 409, restart from the first page.

Repeated pages can reuse two kinds of work.

- For an unordered latency column with 4,096 to 131,072 rows, the server
  keeps up to eight sets of matching positions for the latest column.
  Limits between the same two measured values share a set. Missing values
  never pass a finite limit. Sorting by speed already uses a prefix search.
- For `stable_only`, the server can reuse one ordered selection and its
  stream digest for the current history snapshot and scope. This requires
  the same immutable order of at most 131,072 rows and exactly the same
  positions. Scans over temporary lists and masks containing access checks
  are evaluated again.

## Reading a new publication

Readers that see a new generation wait for one verified load. A request
already returning a page can finish with its own view. The reader drops
the old query indexes before decoding the replacement and can reuse
[matching blocks](#when-only-some-measurements-change). If verification
fails, the reader reports a broken snapshot and returns no rows.

For large rankings with short attempt arrays, the API reader hashes and
decodes the file in batches, starting with 64 KiB and then using about
16 KiB per block. It validates the attempts and leaves them out of the
public rows. If a batch boundary falls inside a nested array or a row
is too long, it starts over from the same open file and verifies that
complete read separately.
After verification, the API records which rows qualify for the history
check. It then replaces each source row with its public fields in the
same list, releasing the private fields as it goes.

During one pass, consecutive rows with the same numeric measurement time
and deadline can share the freshness decision. A new clock reading starts
a new decision.

### When every address changes

**After 3.2.0, from source.** Keep writing complete rankings. The API can
now decode new addresses faster when many rows share the same measurements.
It looks for repeated sets of fields among the first eight rows of the
first block that needs decoding. For later blocks it parses each leading
`proxy` string with the JSON decoder and requires an exact match for the
rest of the row, including the attempts, private identity and row separator.
The comparison uses the writer's JSON encoding of the previously decoded
fields. Each address gets its own row and copies of mutable fields.

If a row differs, the reader decodes that entire block and subsequent
changed blocks normally. Deeply nested fields outside the attempts also
use normal decoding. The comparison lasts for a single file read. The
reader still hashes the original bytes, verifies every manifest member
and checks each row's eligibility and freshness before serving results.

The table compares the first `GET /proxies?country=DE&limit=16` after
each atomic pointer switch with `d9548623`. One loopback client and
server ran in each fresh process on macOS ARM64 with CPython 3.14.10.
Each pair read the same two prebuilt publications of 30,000 rows, once
on startup and after five switches. The versions took turns going first.
The clock was fixed at 60 seconds after publication.

The first input used the `amber` and `blue` snapshots from
[`benchmark_api_soak.py`](../../packaging/benchmark_api_soak.py). The other
two added individual timestamps 1 ms apart, varying latency, source keys
and a nested provider record. The provider name changed with the address.
For the partial update every thousandth address changed.

| Input | CPU before, ms | CPU after, ms | HTTP before, ms | HTTP after, ms | Peak RSS before, MiB | Peak RSS after, MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All addresses changed, repeated measurements | 301.40 | 188.57 | 744.80 | 369.03 | 122.59 | 113.15 |
| All addresses changed, individual timestamps | 394.90 | 387.64 | 529.67 | 507.88 | 141.80 | 142.69 |
| 30 addresses changed, individual timestamps | 132.56 | 127.43 | 178.13 | 167.97 | 144.02 | 144.43 |

CPU measures the server thread in `Exports._view`. HTTP measures elapsed
time through receipt of the body. Both show medians over ten switches per
version for the first input and twenty each for the other two. Peak RSS
is the median process high-water mark after the last switch. Response
checksums matched for all 60 pairs, including the initial reads. Only
the first input reused repeated measurements. Host load varied widely,
so the small differences on the other two inputs are inconclusive.

Run `python -B -m unittest tests.proxies.export.test_publication_replace177 tests.web.api.test_ranked_chunks170 tests.proxies.export.test_snapshot_stream164`
for four simultaneous clients, a complete replacement, sparse changes,
expiry, malformed attempts, a damaged companion file and its repair.

#### Different measurements on each row

**After 3.2.0, from source.** The API now starts each public record with
a copy of the ordered fields and their immutable defaults. This avoids
growing a dictionary for each address. Each record gets its own source
list. Rows can share the names of known protocols without caching
arbitrary protocol strings. Equal nonzero integer counts of passes and
checks give an exact uptime of 1.0. Other ratios still use four-place
rounding. The reader keeps the previous two clock inputs separately
during the pass. Manifest
verification, eligibility, the time policy and the response fields are
unchanged. No client or publication changes are needed.

Against `9cddf45a`, building the public records alone took **42.23 ms**
of CPU instead of **63.64 ms** for 30,000 different measurements. This
used already decoded records and clock decisions, four pairs of fresh
processes and five passes each after warm-up. The local readers produced
the same checksum of all public records in order and all eligibility bits.

The table covers the first `GET /proxies?country=DE&limit=16` after
each pointer switch. CPU measures the server thread in `Exports._view`.
HTTP includes receiving the body. RSS is the process high-water mark
after the last switch. Each process ran one loopback client and server
on macOS ARM64 with CPython 3.14.10. Three pairs of processes per input took
turns going first at every switch. Each read the initial publication and
switched ten times. Times are medians over 30 switches per version per input.
All 99 pairs of response bodies matched by checksum, including startup.

| Input | CPU before, ms | CPU after, ms | HTTP before, ms | HTTP after, ms | Peak RSS before, MiB | Peak RSS after, MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 30,000 new addresses, individual times | 260.08 | 238.60 | 272.77 | 249.79 | 148.42 | 147.67 |
| 30 new addresses, individual times | 75.00 | 72.68 | 82.42 | 80.26 | 148.42 | 147.73 |
| 30,000 new addresses, repeated measurements | 149.28 | 130.08 | 157.66 | 140.72 | 115.02 | 113.06 |

Load on this host varied considerably. A separate comparison grouped
five switches together before running the other version. With six pairs
of processes per input, full replacements with individual times took
312.35 to 322.78 ms of CPU and 327.46 to 339.00 ms over HTTP. Sparse
updates took 88.17 to 90.31 ms over HTTP. Repeated measurements took
189.37 to 183.39 ms. All 108 response pairs matched. The improvement in
projection alone does not guarantee a faster request under every load.

To reproduce, start with the two sets of 30,000 measurements from
[`benchmark_api_soak.py`](../../packaging/benchmark_api_soak.py) above. Fix
publication time at 1800000000 and the request clock 60 seconds later.
For individual times, pass `age=10+i/1000` and `latency=10.0+i%227`
to `ws.measurement` for zero-based row `i`. Add
`source_keys=[f'feed-{i%41}', f'other-{i%23}']` and
`provider={'name': f'{prefix}-{i}', 'region': {'code': i%53}}`.
For the sparse input, change the prefix only at multiples of 1,000.
Save both pointers and alternate them by atomic replacement.

Run `python -B -m unittest tests.web.api.test_publication_projection179 tests.web.api.test_ranked_chunks170 tests.proxies.export.test_snapshot_reload160 tests.web.api.test_api_expiry_windows`
for both GET routes, field order, source ownership, malformed history,
scope, expiration and clock rollback.

### Reissuing the same measurements

**After 3.2.0, from source.** When two consecutive publications have
byte-identical rankings, the API can keep the decoded results. It checks
the new generation and its metadata, reads and hashes every file covered
by its manifest including `ranked.json`, and requires the same measured
scope. Invalid content stops the read. The new view has its own generation,
status and indexes. A changed clock window, per-row generation labels,
a changed scope or a different ranking prevents whole-ranking reuse.
[Partial reuse](#when-only-some-measurements-change) has its own checks.
The reader always derives the response age at request time.

The following are median HTTP times in milliseconds for the first
`GET /proxies?country=DE&limit=16` after an atomic publication switch.
The baseline is `9faf459e`. Each input used four pairs of fresh processes,
a first read and five switches per pair. The two versions alternated going
first. The 72 pairs of response bodies had identical checksums. The test
used 30,000 synthetic rows, a fixed clock, loopback and CPython 3.14 on
macOS ARM64. Other local jobs were active.

| What changed | Before, ms | After, ms |
| --- | ---: | ---: |
| New publication, identical ranking | 442.37 | 41.58 |
| Different addresses, individual measurement times and provider data | 425.56 | 387.10 |
| Different addresses, one shared measurement time | 289.88 | 298.66 |

The first case reused rows. The last two decoded everything. Changes to
clock classification reduced processing for rows with individual timestamps.
The shared-time run was slightly slower on this host. These measurements do
not represent a speedup for every publication.

To reproduce the inputs, use the [two sets described below](#memory-and-time-compared-with-c37a9e2d).
For the identical case write the second set twice without changing the address
prefix. Keep the two original pointers and alternate them for each version.
Run `python -B -m unittest tests.proxies.export.test_republication165` for expiry, metadata,
file corruption and reissue checks.

### When only some measurements change

**After 3.2.0, from source.** Keep publishing the full ranking. The API
checks the new manifest and the complete ranking, then uses unchanged
portions of the previous public result when they start at the same row
and their bytes have the same SHA-256. A changed portion goes through
normal decoding. The new view has its own indexes and rechecks every
deadline, including on clock rollback. No previous private measurement
records are saved for this comparison.

The optimization applies to the streaming reader for large, short-attempt
rankings. A different measurement scope, row-specific generation labels
in the prior ranking or a fallback to whole-document parsing prevents
reuse. The in-memory index stops at 8,192 blocks. When the first four
blocks all differ, the old rows are released immediately. If a companion
file fails verification, the API refuses the publication. Restoring that
file now triggers verification again, even if the pointer did not move.

On Apple Silicon, paired loopback API processes served
`GET /proxies?country=DE&limit=16` immediately after each switch between
two publications of 30,000 synthetic results. The baseline was
`d171b3fb`. Each row had two attempts, an individual measurement time,
one of two countries and nested provider data. Each changed row had a
different provider name. The request clock was fixed. Each column pair
shows median milliseconds for two pairs of fresh processes, five switches
per pair, alternating the first reader. Samples from two runs under
different host loads are shown separately.

| Rows changed | Before | After | Before, second run | After, second run |
|---|---:|---:|---:|---:|
| 30, one every thousand | 318.79 | 110.12 | 691.12 | 225.60 |
| 300, one every hundred | 305.31 | 164.51 | 721.88 | 348.06 |
| All 30,000 | 313.06 | 335.79 | 715.13 | 709.24 |

The first run included internal timing counters. The second used the
same 16 KiB block size without the counters. All paired responses agreed
by checksum, including the first load. Whole replacements can take
longer and used up to about 3 MiB more peak process memory in this
comparison. Reordering many rows can also limit reuse. Run
`python -B -m unittest tests.web.api.test_ranked_chunks170 tests.proxies.export.test_republication165`
to check sparse updates, hidden access metadata, expiry and repair.

### Memory and time compared with `c37a9e2d`

Each version served `GET /proxies?country=DE&limit=16` over loopback on
macOS ARM64 with CPython 3.14.10. For each input, four pairs of fresh
processes read the same two prebuilt publications of 30,000 rows, once
on startup and once after each of five atomic pointer replacements.
The versions took turns going first. The clock was fixed, and response
checksums matched across all 48 pairs of requests.

| Input and load | Peak RSS before, MiB | Peak RSS after, MiB | View CPU before, ms | View CPU after, ms | HTTP before, ms | HTTP after, ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Shared timestamp, first read | 168.51 | 117.41 | 358.22 | 336.60 | 715.32 | 652.07 |
| Shared timestamp, switches | 183.81 | 117.89 | 412.56 | 367.73 | 542.21 | 543.07 |
| Distinct timestamps, first read | 188.36 | 135.03 | 658.68 | 505.63 | 1279.48 | 1112.90 |
| Distinct timestamps, switches | 210.74 | 135.03 | 650.69 | 595.12 | 1048.01 | 1062.89 |

The first input used the fixtures in `packaging/benchmark_api_soak.py`.
The second spaced measurements 1 ms apart, varied latency and added
nested provider data and source keys. Both alternated DE and FR.
Peak RSS is the median process high-water mark (`ru_maxrss`) after the
first read and after the fifth switch. It includes the server and one
client, with fixture generation in a separate process. The timing columns
show medians over four first reads and 20 switches per input. View CPU
measures the server thread in `Exports._view`. HTTP measures elapsed time
until the client has the full body. Other local work varied considerably
during these runs. Peak RSS fell by about 36% during switches on both
inputs. HTTP switch times stayed close to the baseline.

### Earlier comparison of `e613279d` with `7ef90812`

Run `python -B packaging/benchmark_api_soak.py --seconds 41 --rows 30000 --rps 16 --switch-s 5`
from each checkout. Four loopback clients share a limit of 16 requests per
second. Each run includes one initial load and eight switches. The table
shows the median of three runs per version on macOS ARM64 with CPython
3.14.10. The HTTP percentiles include all requests that overlapped a load,
including the first one. Timing and sampled peak memory vary with host load.

| Metric | Before | After |
| --- | ---: | ---: |
| HTTP p50 during load, ms | 517.41 | 210.14 |
| HTTP p95 during load, ms | 739.06 | 317.27 |
| HTTP p50 outside loads, ms | 2.52 | 1.59 |
| Peak sampled process RSS, MiB | 288.77 | 227.88 |

The six runs used the order before, after, after, before, after, before.
All 3,738 HTTP requests succeeded. Each run recorded nine loads and no
previous views still alive at the end. The last pair ran alongside local
tests. The benchmark uses two alternating publications with the same
measurement time across all rows.

A separate paired check gave each server the same 12 new publications
after one warm-up. Each had 30,000 new addresses, distinct measurement
times spaced 1 ms apart, alternating countries and nested provider data.
The servers took turns going first. Median wall time for the first
`GET /proxies?country=DE&limit=16` was 675.4 ms before and 393.3 ms after.
The responses matched apart from the elapsed age of each measurement.

Run `python -B -m unittest tests.proxies.export.test_snapshot_stream164 tests.proxies.export.test_snapshot_reload160 tests.proxies.export.test_api_soak tests.proxies.export.test_publication_cost tests.web.api.test_api_expiry_windows tests.proxies.export.test_api_snapshot_projection`
to check publication changes, corruption, expiry and concurrent readers.

## Resuming a saved job over HTTP

For `GET /v1/jobs/{id}/results` and `GET /v1/jobs/{id}/events`, pass the last
received SSE `id` back as `cursor` on the same stream. The next frame has a
higher sequence number. Results can skip sequences because the journal also
contains other events and some measurements no longer belong to the live
collection. A cursor can survive a server restart. While the server is running,
its bounded history can evict a cursor and return HTTP 409.

The results reader checks job access and reads a new SQLite snapshot for each
batch of up to 32 rows. It reuses the decoded job input within that request
only while every stored job column matches. After a full batch it can skip
the extra index probes used to detect small queues. For cursor reads, the
server remembers up to 32 sparse windows of at most 32 sequence numbers each.
It checks the database version around the snapshot, then fetches the rows
again with the usual collection, membership, profile and observation checks.
A commit or an uncertain version forces a fresh scan. Event pages decode
each stored payload once and still remove the writer's idempotency key.

### Local comparison with `550385a1`

Each loopback HTTP server on macOS ARM64 with CPython 3.14.10 served one
completed check with 50,000 synthetic observations and 100,004 job events.
Each client opened its own connection using a synthetic scoped key. A
barrier released the clients together. The table gives wall time in
milliseconds until all clients read their full responses. Each value is the
median of 12 paired trials after one warm-up per case. Two server processes
used identical copies of the database and took turns going first. Response
bodies matched byte for byte between versions.

| Stream and page | 1 client before | 1 client after | 4 clients before | 4 clients after |
| --- | ---: | ---: | ---: | ---: |
| 128 results | 6.19 | 6.08 | 45.97 | 35.32 |
| 500 events | 13.29 | 9.81 | 68.55 | 56.77 |
| 128 results, large input | 123.52 | 16.65 | 498.86 | 74.74 |
| 500 events, large input | 36.45 | 20.45 | 122.76 | 69.41 |
| 2 results, sparse page | 25.36 | 1.51 | 191.04 | 5.99 |

The cursors came from one-frame HTTP responses near verdict 40,000. The
large-input case stored all 50,000 endpoint IDs in the job's `ids` filter.
The sparse case kept the default input and removed 9,998 memberships between
the two remaining results after the cursor. The first sparse read still scans
the gap. With four clients that first read took 183.4 ms on the revised server.
Dense pages with small inputs have little work to reuse. Timings depend on
local load and the SQLite build.

Run the loopback regression checks with
`python -B -m unittest tests.proxies.jobs.test_saved_job_pages157 tests.proxies.jobs.test_job_stream169 tests.proxies.jobs.test_reads244 tests.proxies.jobs.test_api_pages196`.
They exercise changes between batches, concurrent writers, membership
restoration, redaction, permissions and cursor reuse after a restart.

## Simultaneous private batches

The [batch endpoint](../automation/api.md#compare-saved-matches-from-one-collection) can share
one scan across concurrent identical requests. In a local HTTP comparison on
macOS ARM64, a private collection had 5,000 synthetic readings from two
countries. Each batch requested eight overlapping groups of 20 results,
sorted by latency with ceilings from 50 to 57 ms. A barrier started the
clients together. The table shows median wall time in milliseconds for all
responses, using five paired runs after warm-up. All selected groups and
their order matched the original implementation.

| Concurrent batches | Earlier implementation | Shared scan |
| ---: | ---: | ---: |
| 1 | 68.53 | 68.71 |
| 4 | 465.37 | 74.05 |

This comparison covers simultaneous reads of one unchanged snapshot.
Different grants, changed data or expiration can prevent reuse. The
[concurrency tests](../../tests/proxies/own/search/test_parallel_batch155.py) cover those cases.

## Polling for addresses shared by private jobs

**After 3.2.0, from source.** For [shared addresses](../automation/api.md#read-addresses-shared-by-private-jobs),
repeat `GET /v1/jobs/progress?ids=ID1,ID2&matches=true&intersection_want=1`
with the same filters and the previous `ETag` in `If-None-Match`. A 304
keeps the previous answer. Replace it in full on a 200.

The server checks each queue's ordered inputs, size and credential-free
access revision, including earlier approved queues. It can reuse this check
for up to 64 pairs of job ID and input digest while the SQLite commit stays
the same. It verifies the database version before and after opening the
snapshot. Any commit or uncertainty about the version requires a fresh
check. A `stable_only` read can also use checks made earlier in that same
transaction. The server keeps no addresses or results in this cache.

Each poll still reads progress, verifies the queue links and checks the
caller's grants, collection, active profiles, local rules and time limits.
An expiry can change the answer even with no writes.

The table compares `233d22ee` with this change in milliseconds over loopback
HTTP. Each cell shows **before → after**. Each job used its own profile in
one private collection and five synthetic checks per finished item. Each
queue had eight finished items and the rest pending, except for the last
two rows where every item was finished. The server clock was fixed. Each
cycle wrote a checkpoint without emitting a progress event, then read a
full answer twice and sent the second ETag for a 304. The write was outside
the timed requests. Frequent writes still cost a full queue check.

| Jobs × items | `stable_only` | First 200 after commit | Repeat 200 | Unchanged 304 |
| ---: | --- | ---: | ---: | ---: |
| 2 × 1000 | off | 3.59 → 3.54 | 3.46 → 1.86 | 2.90 → 1.35 |
| 2 × 1000 | on | 5.75 → 4.54 | 5.82 → 3.04 | 2.88 → 1.36 |
| 4 × 2500 | off | 10.80 → 10.24 | 10.66 → 2.71 | 9.55 → 1.69 |
| 4 × 2500 | on | 19.38 → 12.34 | 19.05 → 4.95 | 9.92 → 1.90 |
| 8 × 5000 | off | 34.66 → 35.08 | 34.68 → 4.93 | 33.62 → 3.06 |
| 8 × 5000 | on | 67.38 → 38.52 | 67.49 → 8.76 | 32.47 → 3.11 |
| 2 × 1000, all finished | off | 9.12 → 8.70 | 8.91 → 7.34 | 3.01 → 1.39 |
| 2 × 1000, all finished | on | 12.64 → 10.29 | 12.54 → 8.85 | 3.43 → 1.60 |

These are medians of four runs per version, each reporting the median of
15 cycles after warm-up. Fresh processes alternated which version went
first in each pair on macOS ARM64, CPython 3.14.10 and SQLite 3.54.1.
Host load varied. The first 200 without `stable_only` was similar in both
versions. A queue with more finished items can spend more time ranking
the results.

Run `python -B -c "from tests.proxies.jobs.test_interpoll190 import benchmark; benchmark()"`
for one run. Use `benchmark(dense=True)` for the last two rows. Copy the
[same test module](../../tests/proxies/jobs/test_interpoll190.py) to the baseline checkout
for comparison. Run `python -B -m unittest tests.proxies.jobs.test_interpoll190 tests.proxies.own.search.test_servicecommon186`
for changed inputs, concurrent writes, access changes, filters and expiry.

### First intersection after a write

**After 3.2.0, from source.** Keep using the same request and ETag. On
the first read after a commit, SQLite checks each item's public access ID,
revision and equality of item and endpoint IDs while reading the queue in
insertion order. When all rows follow this layout, only one ID per row
needs to cross into Python. The reader reconstructs the four original
fields for the usual digest and still checks the queue size. This saves
a second pass over pending items. The IDs are local to that check.

If an item has its own ID or any row fails the layout check, the reader
repeats the general digest and access checks. These queues can take
longer. A damaged digest, excess items or restricted access still produce
HTTP 409. Expiry and grant checks still apply even without a write.

The table gives median milliseconds for the first loopback HTTP response
after each commit, compared with `3845aa38`. One client used the eight
5,000-item queues described above. Each row covers 40 pairs after two
warm-up pairs, alternating which version ran first in the same process
on macOS ARM64 with CPython 3.14.10 and SQLite 3.54.1. Writes were outside
the timed requests.

| Write before each request | Stable only | Before, ms | After, ms |
| --- | --- | ---: | ---: |
| Checkpoint | off | 38.24 | 30.55 |
| Checkpoint | on | 43.25 | 35.10 |
| One more finished item | off | 40.65 | 33.44 |
| One more finished item | on | 47.03 | 36.95 |

All checkpoint responses matched byte for byte. For the other two rows,
the first job resumed and started. Before every request the fixture
claimed its next item and recorded a synthetic `unreachable` outcome.
Every response showed the increased finished count and the same shared
address. Results depend on local load and the queue layout.

Run `python -B -m unittest tests.web.api.test_dsreload190 tests.proxies.jobs.test_interpoll190 tests.proxies.own.search.test_servicecommon186`
for progress writes, reordered pending items, distinct item IDs, missing
access fields, deadlines, expiry and concurrent changes.

## Polling recovery for several jobs

`GET /v1/jobs/progress?recovery=true&ids=…` uses each visible queue's progress
counters for the recovery report in the same read transaction. Consecutive
jobs with the same profile revision can reuse its parsed configuration.
Each job still has to match that revision and its own saved profile digest.

A later job can extend several earlier jobs' waiting periods. The server
keeps only the delay value from each such lookup for the current request.
Every job still checks which later checkpoints count, including the limit of
100. A delay from another collection can cause a wait without exposing that
collection's deadline. The server checks the clock, local rules and current
queue evidence again on conditional requests, even without a database write.

The table shows median wall time in milliseconds until **all** clients
received HTTP 304. Seven paired runs alternated the original handler
(`47ddfad5`) and the revised handler on the same local HTTP server on
macOS ARM64 with CPython 3.14.10. A barrier started the clients together.
Each batch used one private collection, one profile and synthetic queues
with recorded service interruptions. Paused jobs had overlapping waits.
Terminal jobs had state `partial`. The initial HTTP 200 bodies and ETags
matched byte for byte. Timings depend on system load and queue contents.

| Clients | Jobs × items | Paused | Terminal | Before (ms) | After (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 10 × 100 | 10 | 0 | 100.6 | 76.5 |
| 4 | 50 × 100 | 50 | 0 | 492.5 | 319.9 |
| 4 | 50 × 500 | 50 | 0 | 991.5 | 773.9 |
| 4 | 50 × 500 | 25 | 25 | 619.0 | 417.9 |
| 4 | 50 × 500 | 0 | 50 | 113.2 | 73.2 |
| 1 | 50 × 500 | 50 | 0 | 153.4 | 135.7 |

Run `python -B -m unittest tests.proxies.jobs.test_recovery_snapshot167 tests.proxies.jobs.test_watch_recovery166`
to check the number of reads, response equality, scope, changed rules, time
boundaries and key revocation over loopback HTTP.

## Polling private HTTPS digests

**After 3.2.0, from source.** Keep sending the previous `ETag` as
`If-None-Match` on [batch reads](../automation/api.md#explain-saved-private-https-checks)
with `GET /v1/jobs/progress?ids=ID1,ID2&digest=true`. When one job changes,
the server can skip decoding unchanged observations for the other jobs.
It still reads the current queues and verdicts, checks access, membership,
profile and local rules, and compares the visible history again. A resumed
job has status 404 while running. The response includes only eligible
paused and completed jobs in its totals.

Each server process remembers one batch for one API key and set of grants.
It keeps up to 20 summaries of at most 32 KiB each, with fingerprints and
time bounds. Addresses, raw verdicts and credentials stay out of this cache.
Reuse applies to multi-ID reads of eligible `paused` and `succeeded` checks
and rechecks. Single-ID reads, searches, partial stops, missing measurements
and comparisons requiring stored failure details use the full calculation.
A different fingerprint, an expired observation or wait, or a clock reading
before the saved interval also requires a fresh calculation.

### Fewer SQLite reads on a changed queue

For a private batch the reader now keeps at most 512 KiB of verdict bytes
from the current job while checking its fingerprint. On a cache miss the
same transaction classifies those records without fetching them again by ID.
A larger job uses the original streaming reader. The temporary records do
not enter the per-key cache. No client option is required.

[The loopback test](../../tests/proxies/health/test_api_digest_batch174.py) uses two jobs
with six entries each. It counted zero extra verdict reads on the first
request and after changing a single record. Forcing the streaming path
required twelve extra reads. The response and ETag matched in both modes.

With the [benchmark](../../packaging/benchmark_api_digest.py) below, changing
all 20 queues took 38.54, 42.91 and 36.78 ms of process CPU in `9a086bda`.
Using the records from the current transaction took 36.65, 36.36 and
35.21 ms in the matching runs. The order alternated between versions.
All six output checksums matched. Small changes did not give a consistent
additional speedup. At four changed jobs, the three paired CPU times were
16.07 to 16.17, 17.45 to 19.53 and 16.33 to 15.61 ms. Host load varied.
These results compare the extra SQLite reads only. The previous comparison
below measures the effect of introducing the per-job cache.

### Loopback comparison with `df150144`

One client polled 20 completed private checks with six synthetic entries
and two mock HTTPS services each. Before a changed poll, one transaction
switched the expiry of one observation per affected job between past and
future. Job events and progress counters stayed fixed. The client received
304 for unchanged polls and 200 after updates. Response checksums matched
after replacing random job IDs with their positions.

Each cell lists the three runs in paired order on macOS ARM64 with CPython
3.14.10 and SQLite 3.54.1. Each process measured its first read separately,
then took the median of ten polls per case. The API clock was fixed.
Process CPU includes the HTTP client and server. Database writes were
outside the timed interval. Other workloads on this host varied considerably.

| Jobs changed | HTTP before, ms | HTTP after, ms | CPU before, ms | CPU after, ms |
| --- | ---: | ---: | ---: | ---: |
| First read | 59.49, 300.75, 365.05 | 102.90, 237.69, 57.81 | 38.06, 80.05, 65.40 | 48.97, 65.61, 49.05 |
| 0 | 206.40, 306.34, 330.73 | 38.42, 72.07, 18.41 | 37.24, 58.29, 49.80 | 13.12, 16.65, 12.23 |
| 1 | 255.82, 450.46, 434.56 | 36.48, 110.99, 46.69 | 39.27, 57.00, 47.26 | 16.05, 20.10, 16.94 |
| 4 | 148.85, 360.62, 323.49 | 34.57, 118.68, 41.13 | 36.66, 56.01, 54.97 | 20.56, 26.27, 19.58 |
| 20 | 248.71, 274.33, 335.20 | 78.93, 671.19, 170.60 | 36.74, 55.29, 57.28 | 43.41, 64.13, 50.67 |

With one changed job, process CPU fell by 59–65% in the three pairs.
With four, it fell by 44–64%. On the first read or a full replacement,
fingerprinting adds work and no previous summary can be reused. With all
20 changed, CPU increased by 18% and 16% in two pairs and fell by 12% in
the third. These timings cover one client and small queues.

To reproduce from the repository root with the test dependencies installed,
run the same [benchmark](../../packaging/benchmark_api_digest.py) on both versions.

```sh
before=$(mktemp -d)
git archive df150144 proxy_workbench tests | tar -xf - -C "$before"
mkdir "$before/packaging"
cp packaging/benchmark_api_digest.py "$before/packaging/"
for tree in "$before" . . "$before" "$before" .; do
    python -B "$tree/packaging/benchmark_api_digest.py"
done
```

Run `python -B -m unittest tests.proxies.health.test_api_digest_batch174 tests.proxies.health.test_api_digest170 tests.proxies.jobs.test_watch_jobs_digest171`
for a second process writing the database, changed grants during a read,
20 paused queues, cancellation, time boundaries and history updates.

## Reproduce the local timing

The table shows median CPU milliseconds per call to the list handler on
CPython 3.14.10. Each of five runs started with a new view of 100,000 rows,
then requested 31 different deep pages of 25 rows. The comparison uses
`v3.2.0` as the baseline. The first call pays for building the indexes.

| Query | Matches | First, before | First, after | Deep, before | Deep, after |
| --- | ---: | ---: | ---: | ---: | ---: |
| `max_latency_ms=75` | 76,000 | 5.568 | 6.083 | 3.205 | 0.058 |
| `stable_only=true` | 50,000 | 7.926 | 8.319 | 8.234 | 0.013 |
| Both | 38,000 | 15.698 | 13.765 | 11.730 | 0.015 |

Run this snippet with `python -B` from each checkout. It supplies the
publication and the history membership in memory. HTTP, authentication,
SQLite reads, publication parsing and JSON encoding are outside this timing.
For the loopback tests with actual saved observations, run
`python -B -m unittest tests.web.api.test_resultpages321 tests.web.api.test_stable245 tests.web.api.test_pools246`.

```python
from statistics import median
from time import process_time_ns
from types import SimpleNamespace
from unittest.mock import patch
from proxy_workbench import api, api_stability

now = 1800000000
rows = tuple(dict(proxy=f'http://item{i}.invalid:8080', latency_ms=i % 100,
                  checked_at=now - 10) for i in range(100000))
members = set(map(id, rows[::2]))
for options in (dict(max_latency_ms=75), dict(stable_only=True),
                dict(stable_only=True, max_latency_ms=75)):
    first_times = []
    repeats = []
    for _ in range(5):
        view = api._ExportView(rows, rows, dict(reader_state='ok', generation='test'), now, now+60)
        view.stability_candidates = b'\1' * len(rows)
        service = api.WorkbenchService('.', exports=SimpleNamespace(_timed_view=lambda: (view, now)))
        service._progress_version = SimpleNamespace(sample=lambda path: 1)
        call = SimpleNamespace(query=dict(limit=25, include_age=False, **options),
                               path='/v1/results', principal=None)
        with patch.object(api_stability, '_read', return_value=(members, now+60)):
            start = process_time_ns()
            first = service._op_results_list(call)
            cold = (process_time_ns()-start)/1e6
            times = []
            for i in range(31):
                call.query['cursor_seq'] = first['total'] - 24 - i * 25
                start = process_time_ns()
                page = service._op_results_list(call)
                times.append((process_time_ns()-start)/1e6)
                assert page['total'] == first['total'] and len(page['items']) == 25
            first_times.append(cold)
            repeats.extend(times)

    print(options, first['total'], page['items'][0]['proxy'], page['stream_id'], median(first_times), median(repeats))
```
