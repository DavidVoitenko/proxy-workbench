# Retry a private check after a service interruption

Open **Results → Retry after a service interruption**. Select the original
job by its time and ID. Reading this report uses local records only. Review
the profile ID, revision, number of services, counts and limits before
choosing **Queue this set**. Confirm only if you may check those members
against every service in the original profile.

The list considers the latest 20 completed or partial checks, rechecks,
quick tests, scans and combined runs in active private collections.
It shows jobs with recorded service refusals, service pauses or a previous
retry. Review is bounded to 500 queue entries and 8 MiB of observations
per job. Records outside these bounds or without a readable original
profile can be absent.

## What the counts mean

- **HTTP 502, 503 or 504** counts completed measurements with a consistent
  rejection at one target. The original observation must match the job,
  endpoint, access, profile revision and saved target URLs. A status that
  the target accepted cannot establish a refusal. A service response alone
  cannot prove an outage or locate the faulty component.
- **Connection or login issues** includes connection, DNS, TLS, timeout,
  authentication and rejected CONNECT attempts. A proxy returning 503
  during CONNECT has not supplied an HTTP response from the site.
- **Unfinished** is separate. A service pause may leave several positions
  without observations, including positions never attempted. The job-level
  HTTP status cannot establish a result for any of them.
- **Other** includes mixed failures, missing or contradictory evidence and
  blocked entries. HTTP 429 indicates a rate limit and disables this retry.
  No direct control requests are made. See [service evidence](../vpn/target-health.md).

Removed, re-added, denied or superseded entries are excluded. The repeat
set includes only current, anonymous measurements in the same private
collection. Personal vault logins, public lists and new addresses cannot
be supplied to the action.

## Limits and result

Only ordinary check and recheck jobs with the original active HTTPS URL
profile can be queued. Profiles using query strings, custom headers, DNSBL,
anonymity, speed or extra capability probes are excluded. Scheduled jobs
and interactive rechecks retain their own controls. An explicit service
delay must have elapsed. If another job for this collection and profile
is active or paused, finish it first.

One confirmation covers the exact reviewed set for two minutes. The
server repeats the review under the queue write lock. Changes to the
selected evidence, membership, profile or local denylist require another
review. A new job checks the fixed set using the normal Desktop worker.
It cannot collect sources or replace the active gateway publication.
The limits are 10 entries, 20 requests, one worker, at most one request
start per second, 60 seconds and 2 MiB. Lower original ceilings still
apply. An oversized set is refused in full.

**Refresh** the report to see the retry ID, state, completed count and
saved pass count when available. Completion alone does not mean success.
The original job keeps its observations. Reopening the dialog or repeating
the confirmation cannot create a second retry for that job. If another
service interruption occurs, review it in **Jobs and their progress**.
There is no automatic follow-up.

## Retry from the local API

**After 3.2.0, from source.** Use a loopback-only Workbench API with the
worker running. Supply an existing bearer key for the original collection
with `jobs.control`, `jobs.read`, `jobs.submit`, `read.results` and
`read.results.detail`. Keys restricted to pools cannot use this action.
A Desktop confirmation belongs to Desktop alone.

Choose the original job ID from Jobs or `GET /v1/jobs`. The API reviews
the latest 20 jobs described above within your collection scope. Use a
completed or partial ordinary check or recheck without a search goal or
reuse. All members of the original queue must still be verifiable manual
or imported entries with anonymous access. A missing member, a vault
restriction anywhere in the queue, a recorded HTTP 429 or an active service
delay blocks the action. For a protected interruption, use
[the original job's recovery report](../automation/api.md#inspect-a-private-interruption).

### Review the saved results

Send the following request with the original ID. The example uses
placeholders. Keep your key and the returned approval private.

```http
POST /v1/jobs/job-0123456789abcdef/outage-retry-plan
Authorization: Bearer <existing key>
Content-Type: application/json

{}
```

The HTTP 200 response contains the original collection, profile and
revision, target count, outcome counts, and `positions` numbered from 1
in the original queue. These positions are the entire proposed set. No
address, URL or new check is sent during review. Inspect `limits` and
`min_host_interval_s`. The API also caps the new job at the verified
remaining request, byte and time allowances. If all planned requests
cannot fit, the whole proposal is refused.

### Confirm once and follow the result

Only after reviewing the set and verifying your permission to check it,
send the exact `approval` to the same API instance with the same key.
Use a fresh `Idempotency-Key`. The approval expires at `expires_at`
in Unix seconds, within two minutes.

```http
POST /v1/jobs/job-0123456789abcdef/outage-retry
Authorization: Bearer <existing key>
Content-Type: application/json
Idempotency-Key: <unique request ID>

{"approval":"<approval from the review>","confirm":true}
```

HTTP 202 returns the new `job_id`, `parent_job_id`, collection, item count
and initial `state` of `queued`. Follow the response's `Location` with
`?progress=true`. Read `state` together with `progress.finished`,
`progress.unfinished`, `passed` and `budget_remaining.requests`.

For an ordinary private check or recheck without a search goal or reuse,
including this retry, the worker reports `succeeded` when the last allowed
request completes the queue and every position has its own saved measurement.
The remaining request count stays at zero. For example, a single completed
measurement with an HTTP 503 refusal can yield `succeeded` and `passed: 0`.

If the limit prevented a required attempt or cut a response short, the
job stays `partial` with `E_LIMIT_BUDGET`. Check the reported `stop_reason`
for a service pause, deadline or write failure. Zero unfinished positions
alone cannot confirm that every measurement was saved.

The worker acquires SQLite's write lock before reading the records it needs
to save a batch of measurements and their costs. The API may wait briefly
to record its audit entry. If a write failure pauses the job with
`E_DATA_WRITE`, review the saved progress and remaining limits before
resuming. Requests already spent still count against the budget.

If the reply is lost, resend **the same body and Idempotency-Key** with
the same operator key. An accepted request returns its original receipt
even after approval expiry or an API restart, subject to current access
and retained job records. Neither a second confirmation nor Desktop can
queue another retry for that original job. The general API `/retry`
action cannot give a service retry a fresh budget.

- HTTP 400 indicates invalid fields or a missing request ID.
- HTTP 401 or 403 requires checking the key, local listener and permissions.
  HTTP 404 also covers a job outside the permitted collection.
- HTTP 409 can indicate a stale review, an ineligible job, an existing
  retry or a changed request under the same ID. Check the original job
  and review again if appropriate. Avoid automatic retries.
- HTTP 429 from the API can indicate full capacity or a request quota.
  Respect the API delay. An HTTP 429 in a saved service response prevents
  this action entirely.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
