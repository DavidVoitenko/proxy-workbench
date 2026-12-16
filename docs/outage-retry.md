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
  No direct control requests are made. See [service evidence](target-health.md).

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
