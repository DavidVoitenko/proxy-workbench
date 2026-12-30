# Interpret saved service attempts

Results and the reporting modes of `service-evidence` read saved attempts offline.
Only an explicit [direct control](#pair-a-saved-direct-control) or
[private service comparison](#compare-one-private-service-directly)
contacts the network. Desktop and the CLI require [separate consent for a body check](#measure-a-direct-response-body-once).
No report changes request limits or admission.

## Explain a saved HTTPS queue

**After 3.2.0, from source.** In Desktop open **Pools & Schedules → Jobs
and their progress**. Choose **Explain HTTPS queue** on the row of a
recent check. For a paused private job you can first switch to **Paused
only**. A finished private check also works without pause protection.
For a private `run`, select the saved sweep or the specific search queue
you want to understand. Each approved successor has its own row in Jobs.
The button is hidden for collected files, searches with sources enabled
and unsupported run settings. Opening the report checks the original
membership, access, history and profile again.
For a public job you can also open **Results → Local check failures**,
select the job and choose **Explain HTTPS queue**. Filters on individual
failures do not change the queue totals.

Read the finding and suggested action first. The next lines show the
share of the original queue that passed every service and how many entries
still have no verdict. A timeout alone cannot locate a fault. Check the
measurement ages and the separate counts for each service. A private run
can show a successful check after a failure even if different entries were
tested. Its provisional attempts are separate from the saved totals.
For a saved interruption, use [Same paths after a pause](#compare-the-same-path-after-a-pause)
to see which original entries passed a later check on the same service.
A warning about the current state means the evidence is old or incomplete,
or a comparison is missing. **Refresh** in Jobs reads the same saved job
again. Neither button contacts any service, changes a verdict or resumes
work. Close the panel or change the selection to clear the explanation.

Desktop sends the selected row’s exact `job_id` and `collection_id` with
`digest: true` to the authenticated local `POST /api/results/local-failures`
endpoint. The response uses codes and counts without either ID. The
private queue must still belong to that collection. A changed membership,
access revision or archived collection makes the view unavailable. A
displayed delay refers only to the selected job. Other service limits
can still apply if you later choose to resume.

For the CLI, copy the job ID from Jobs and run one command to read all
services in that check's saved profile.

```sh
python -m proxy_workbench service-evidence --data ./data --digest --job-id job-0123456789abcdef
```

The first lines of JSON give the finding, explanation and suggested action.
Service numbers follow profile order. Entry numbers refer to the original
queue. Both start at 1. No names, addresses or job IDs appear in the report.
The command makes no connections and never resumes a check, changes a
verdict or grants access. Use it separately from `--batch`, direct checks
and file inputs.

- For your **private collection**, the ID is required. Choose an ordinary
  private `check` or `recheck`, a stored-only `run` with `no_sources: true`
  and `reuse_fresh: false`, or a [Desktop or API private search](#continue-a-private-search)
  with a fixed queue. Use an active HTTPS profile and up to 500
  credential-free entries. The command uses the same 20 recent
  jobs and fixed queue checks as [interruption review](#read-the-interruption-before-continuing),
  including the local denylist. A changed or unavailable queue can return
  `history_unavailable` (exit 2). A paused job needs a saved interruption.
  Queue totals cover only the selected job. A separate [private history](#compare-private-checks-of-the-same-paths)
  compares completed checks. A run with feeds, a generic
  goal, a schedule, a robots policy or CLI-owned execution is ineligible.
  Private checks record proxy paths only. An owner may request a separate
  [one-time direct comparison](#compare-one-private-service-directly)
  on an eligible completed private job. The local owner can also
  [compare saved direct results](#compare-saved-direct-results-for-the-same-failure)
  in this report without contacting the service.
- Omitting the ID selects the latest eligible finished **public base**
  job. The [whole-job comparison](#compare-the-whole-saved-job) can use
  earlier checks of the same profile revision, including controls that
  were explicitly recorded for them. A control for one service cannot
  establish a failure on another. No control is borrowed across collections.

For example, one confirmed pass and five pending entries give
`queue.confirmed_percent` of 16.67. Three timeouts in the last run can
explain the pause while those five entries still have no verdict.

For a **private search**, `search.found` records matches in the selected
queue at the last stop. `search.goal` is the goal for that queue. A
successor can have a smaller goal. Desktop shows a dash (`null` in JSON)
if a successor's exact goal was never saved. Earlier queues contribute
neither entries nor attempts to the selected queue totals. A `goal_reached` finding
explains why a finished search left pending entries. They have no new
verdict. Check the current results separately before using a match.

For example, a search can meet a goal of three in a queue of five by
reusing one saved pass and measuring two more. With one attempt per
service, each service shows two attempts. The queue shows three complete
entries and two pending. When the reused pass expires, the confirmed
share drops from 60% to 40% if both new passes remain valid. The recorded
match count stays at three.

| Field | How to read it |
| --- | --- |
| `queue` | `complete`, `incomplete`, `pending` and `unavailable` partition the original queue. Duplicate endpoints, invalid times and unusable records provide no credit. |
| `confirmed` | An unexpired complete pass with consistent evidence. The queue count requires every service to pass. The denominator for the percentage is the whole queue. A single planned attempt can count toward coverage. |
| `search` | `successor` marks a further approved queue. `stopped_at_goal` records a stop at the requested count. `reused` counts earlier results tied to this queue, collection, access, profile and network. `reused_confirmed` counts the ones that still pass every service. Their earlier requests are excluded from attempts, repeats and run history. |
| `fresh` | The summary requires full coverage, unexpired observations at most 60 seconds old and a fresh comparison when used. `queue.fresh` counts recent unexpired rows. Ages are measured from observation starts. An unexpired pass may outlast the comparison window. |
| `services[].attempts` | Counts by outcome from saved numbered attempts. `repeats` counts slots after the first and is already included. The separate `observations` counts give one classification per measured entry. |
| `services[].runs` | A private interruption can retain up to 20 runs. The latest run's counts include provisional requests. Never add them to the saved attempts. `event: recovery` here means all observed attempts for this service passed in a later run. The set of tested entries can change. |
| [`path_recovery`](#compare-the-same-path-after-a-pause) | For a paused or finished private job with a saved interruption, compare each affected entry and service with later attempts in this queue. |
| `services[].read_examples` | Up to three original positions with a client limit or interrupted read. Compare the observed byte range and the limit. HTTP 200 alone only confirms a response status. |

Read each service separately when results differ on the same entry.
Suppose service 1 passes on all six paths and service 2 times out while
connecting on one of them. With complete, consistent and unexpired checks,
`services[0].confirmed` is 6, `services[1].confirmed` is 5 and
`queue.confirmed` is 5. For a comparable private job the digest shows
`finding: timeout` and `service: 2`. This identifies the affected check.
The cause remains unknown.

A connection timeout has no HTTP status. Its saved stage, error code and
zero response count must agree with the attempts for that service.
If the saved totals contradict the attempts, `summary_conflict` withholds
credit for an apparent pass on that entry.
Missing attempts, conflicting totals or a mix of passes and timeouts
within one service on the same path interrupt the private history.
A repeated timeout on the same path in two comparable jobs can still
show `repeated_path` for service 2 while service 1 shows `passed`.

A private `isolated_observation` requires one failed entry across services
and passing peers. Inspect its saved connection details before changing
the list. A timeout alone cannot identify a fault. A shared connection
loss or DNS failure requires [independent control evidence](#check-whether-connectivity-returned).
For a shared service error, review the indicated service and gateway logs.
Respect a rate limit and any remaining wait. Conflicting or incomplete
evidence leaves the cause open. For recovery, distinguish a new pass on
proxy paths (`paths_recovered`) from a comparison with a new direct pass
(`recovery`). A historical finding describes the saved period only.

### Compare private checks of the same paths

**After 3.2.0, from source.** Open **Explain HTTPS queue** on the newest
private job you want to compare, or use the same `--digest --job-id`
command above. The comparison ends at that job. It never uses newer
checks or public controls. Read the selected job's limit or pause first.
The history cannot authorize a retry.

For example, if service 2 returned HTTP 500 on the same four of six
paths in two jobs while service 1 passed, look for `repeated_service`
and `4 → 4` under service 2. Compare the saved code with the service and
gateway logs. If all six paths then pass, the next digest shows
`paths_recovered` and `4 → 4 → 0`. These counts run from oldest to newest.
A gap between jobs says nothing about continuous downtime.

| JSON field | Meaning |
| --- | --- |
| `history.jobs`, `history.paths` | Number of comparable jobs including the selected job, and size of its original queue. Fewer than two jobs leaves the trend unknown. |
| `history.oldest_age_s`, `history.newest_age_s`, `history.fresh_jobs` | Ages at review time from measurement starts, and jobs whose measurements were all unexpired and at most 60 seconds old. Expired observations describe the past only. |
| `services[].history.failed_paths` | Number of failed paths per job. Equal counts alone do not prove a repeat. |
| `services[].history.consecutive` | Number of consecutive jobs ending at the selection with the same pattern for that service. After recovery this counts successful jobs. |

- `repeated_path` means the same single path failed while its peers passed.
  Inspect `failed_item` in the selected queue. Its position can change.
- `repeated_service` means this service failed on the same multiple paths
  while every other service passed. `repeated_shared` means every service
  failed on every path. These trends use only proxy measurements. They
  cannot establish the cause, a device outage or direct recovery.
- `passed` means every path passed for this service throughout the comparison.
  `paths_recovered` requires all the same paths to pass after an observed
  failure. A different failed path or response can give `unknown`.

The report walks back through the same list of 20 recent jobs. It stays
within one private collection, profile revision and measurement network.
It matches the entire queue by endpoint and access identity, including
the access revision. It needs at least three distinct proxy hosts and
HTTPS GET services with distinct hosts. Each job must have complete,
consistent measurements within one 60-second interval, with no overlap
between jobs. A single planned attempt can contribute once per job.
An incomplete, changed or unverifiable queue in that scope ends the
comparison. Reused observations and provisional requests cannot fill
a gap. A continued job still counts once. Its run counters stay separate.

#### Did the same failure return?

**After 3.2.0, from source.** In **Jobs and their progress**, choose
**Explain HTTPS queue** on a private job, then **Failures after recovery**.
Read each service separately. The jobs run from 1 (oldest) to the selected
job. A range groups consecutive jobs with failures. A single failed path
is shown by its position in the selected queue, even if the order changed.

For example, if service 2 shows a timeout at position 3 in job 1, all
paths passed in job 2 and the same timeout returned in job 3, look for
**Same failure as in job 1**. If service 1 passed throughout, its history
shows those passes separately. A different path, a change in which
services failed or a different result can explain why two failures with
the same count do not match. Mixed failures break the comparison. With
fewer than two comparable jobs the report cannot trace a return.

The history can go out of date before the selected queue does. A warning
appears when the first compared job leaves the freshness window. Counts
and ages are measured when you open or refresh the report. **Refresh**
rechecks access and rebuilds the comparison for the same job. To move
the end of the comparison, close the dialog and choose another job.
The action adds `recurrence: true` to the authenticated local Desktop
request described above. The episode links use saved proxy measurements
only. Any direct results appear separately. Opening the history cannot
resume a queue or send a probe.

In the private CLI digest, read `services[].history.recurrence` for the
service in question. The ordinary `services[].history.finding` describes
consecutive jobs. After a pass, `recurrence.finding` can show
`recurrence` even when the consecutive trend is `unknown`.

For example, `1 → 0 → 1` means that one path failed, every path passed,
then one path failed again. Check the last entry in `episodes`.

- With `first_job: 3` and `returned_from: 1`, the same path and result
  returned after the first episode's `recovered_job: 2`. For a single
  path, `failed_item` always refers to its position in the **selected**
  queue, even if an earlier queue used a different order.
- With `finding` equal to `different_failure`, the new failure has no
  matching recovered episode. The last episode's `changes` lists the
  differences from the previous recovered episode. Check `paths` for
  changed entries, `scope` for a change between one path, one service
  and all services, or `result` for a change in HTTP status, TLS failure,
  transport code or stage. Raw transport markers stay private.

Job numbers start at 1 in the same oldest-first order as `failed_paths`.
One episode spans `first_job` through `last_job` without a full pass.
`recovered_job` marks the first subsequent job where **every** path
passed for that service. A return links to the first job of the most
recent matching recovered episode. `recoveries` and `recurrences` count
these links across the comparison. A changed or ambiguous pattern within
an episode has `scope` equal to `mixed`. It counts toward neither total
and prevents links across it.

The other findings are `passed` throughout, `first_failure` without an
earlier comparable recovery, `recovered` after a full pass and `unknown`
for mixed or insufficient evidence. With fewer than two comparable jobs,
`evidence` is `insufficient_jobs` and the episode list is absent.
Otherwise `proxy_paths` covers fresh observations and `historical` means
at least one job is stale. Neither establishes the cause, continuous
downtime or recovery of the direct internet connection.

#### Compare saved direct results for the same failure

**After 3.2.0, from source.** In the primary local Desktop session, choose
**Explain HTTPS queue** on a private job. Under each affected service,
look for **Direct checks for the same proxy failure**. The first line
shows the failed proxy paths and stage. Expand **Selected queue · original
positions** for a list when several paths failed and others passed.
The list below the failure groups direct results by outcome and stage.
For example, **TLS handshake · Timeout** and **Waiting for HTTP response
headers · Timeout** have separate counts, even when the same proxy path
failed each time. Job 1 is the oldest comparable job. Positions refer to the
selected queue, even if its order changed.

For example, the same path returned HTTP 500 in jobs 1, 2, 4 and 5,
with a full pass in job 3. **HTTP 200 × 2** for jobs 1 and 4 means
the service answered successfully when checked directly after those
jobs. **HTTP 500 × 1** for job 2 means the same status occurred
directly, too. **No confirmed result × 1** for job 5 leaves its direct
outcome open. Neither result from the earlier jobs explains job 5.
Compare the affected entry and service logs for the times in question.

The local CLI reads the same comparison offline.

```sh
python -m proxy_workbench service-evidence --data ./data --digest --job-id job-0123456789abcdef
```

Look for `services[].history.direct_checks` when there are at least
two comparable jobs with two or more attempts per service. A group
appears for a repeated failure even if all direct results are missing.
A single failure in that history can also appear with a verified direct
result. A lone job still uses `private_comparison` for its own result.

| Field in each group | Meaning |
| --- | --- |
| `failed_items`, `jobs` | One-based positions in the selected queue and the number of jobs with this failure on these paths. Each job counts once. |
| `stage`, `path_result`, `path_status` | HTTP 500, failure to verify the TLS certificate, or a timeout at `dns`, `tcp` or `handshake`. Only HTTP has a status. |
| `outcomes[].count`, `outcomes[].jobs` | How often this direct outcome occurred and the corresponding job numbers, in the same order as `history.failed_paths`. |
| `outcomes[].direct_result`, `direct_status`, `finding` | The [direct comparison](#compare-one-private-service-directly) for those jobs. A missing HTTP reply alone does not establish a timeout. |
| `outcomes[].direct_stage` | Optional stage of the direct failure. Read the group's `stage` for the proxy failure. An unknown direct stage counts separately. |
| `historical` | True as soon as any contributing job reaches its original deadline. The whole group then describes the past only. Desktop displays a warning when the deadline passes. |

The comparison requires the same collection, network, profile revision,
paths, access identities and exact failure. All other services must have
passed. A mixed failure interval breaks the link. A complete pass can
separate two occurrences of the same failure.

A direct result must match the original job, full queue and service.
It must have finished after the job and before the next job on that
profile, within 60 seconds of the first measurement and before the first
expiry. Missing, unfinished, changed or unverifiable results count as
`unconfirmed`. A completed check without a known response is recorded
separately as `no_response`. These counts never change the selected
queue's verdict or proxy history. `history.direct_confirmed` stays
false. Direct comparisons stay out of the jobs API, token-only views
and ordinary exports. **Refresh** rereads the local journal and checks
access again. No direct request or approval is needed to read the report.

### Compare one private service directly

**After 3.2.0, from source.** If one of your services repeatedly fails
certificate verification, returns HTTP 500 or times out while connecting,
you can compare those failures with one direct HTTPS attempt. All other
services must pass. This action in Desktop or the CLI applies to a completed
`check` or `recheck` in your private collection.

**The approval step exposes your direct IP to the service.** Keep it
off if your policy requires a proxy. Use only a service you operate
and an HTTPS GET path that is safe to repeat and safe to show in your
local interface or shell history. A system VPN or NAT can affect the address
seen by the server. This check does not change routes or start a proxy.

#### From the Desktop Jobs list

1. In **Pools & Schedules → Jobs and their progress**, choose **Explain
   HTTPS queue** on the exact private job. Look for **Direct comparison
   for service** and the service number. Check the failure type and the
   number of affected paths. The form appears only while the saved job
   qualifies. The comparison must finish within 60 seconds of the first
   observation and before any result expires.
2. Enter your service's exact HTTPS URL from that job. Select **Preview a
   direct check**. Workbench compares the address with the saved profile
   locally. Neither opening the report nor requesting a preview performs
   DNS or contacts the service. An address that differs even in the path
   cannot replace the original target.
3. Check the service number, profile revision and URL again. Read the
   direct IP warning. If you own this service and allow one direct HTTPS
   GET, tick both boxes and choose **Check directly once**. Approval is
   valid only in this tab for at most 30 seconds, subject to the earlier
   job deadline. Editing the URL or refreshing the report clears the
   confirmation. Closing the window after dispatch cannot cancel the request.
4. Read **Saved direct check** alongside the failed proxy paths. For a
   timeout, check the stage on each line. **Stage unknown** means the
   direct record cannot distinguish where the request stopped. If the
   reply was lost, use **Refresh** or reopen the same job. Both read local
   records. An attempt reserved before DNS may still have no final result.
   The job cannot send another comparison, even from the CLI.

The primary loopback Desktop requires its authenticated browser session for
the form and the result. The private actions use the existing direct-control
handler. The local queue report contains codes and counts without exposing
the target URL, profile name or credentials. API keys, token-only clients,
LAN listeners and the public jobs API have no access to this comparison.
The result never changes queue totals. It can also appear in the owner's
[separate comparison across jobs](#compare-saved-direct-results-for-the-same-failure).

#### From the owner CLI

1. Choose a recent completed job and the service number from
   `service-evidence --digest --job-id ID --data ./data`. In this example
   service 2 is the only service with failures. Replace both IDs.

   ```sh
   proxy-workbench service-evidence --data ./data --job-id JOB_ID \
     --private-control COLLECTION_ID --service 2
   ```

   This offline preview checks the current profile, collection, queue
   and measurements. Compare `paths`, `failed_paths` and `path_result`
   with the service logs. For `state: preview`, note `comparison_sha256`
   and `expires_at`. The deadline is at most 60 seconds after the first
   observation started. A shorter result lifetime takes precedence.

2. Only if you accept direct access, repeat the selection with the exact
   saved URL and the preview digest in place of `PLAN_SHA256`.

   ```sh
   proxy-workbench service-evidence --data ./data --job-id JOB_ID \
     --private-control COLLECTION_ID --service 2 \
     --direct-service https://status.example.org/health \
     --confirm-comparison PLAN_SHA256 --confirm-owner --confirm-direct
   ```

   Workbench reserves the single comparison for this job **before DNS**.
   It resolves just that hostname, requires one public destination address,
   checks the approval again and attempts one HTTPS GET. If the certificate
   or hostname check fails, the handshake stops before any HTTP request
   reaches the service. No other connectivity probes, fallback requests,
   redirects or retries run. The server can log the connection. A new job
   on the profile, an active service pause or a changed selection can
   prevent dispatch.

3. If the reply is lost, repeat **step 1**. It reads a recorded result
   without contacting the service. You can also read `private_comparison`
   in the same CLI digest. The comparison never replaces saved proxy
   verdicts, contributes to their success count or confirms other jobs.
   Expired results describe the earlier interval only.

Read `path_result` and `direct_result` separately. For example, if
`path_result` is `certificate_verification`, `failed_paths` is 1 and
`direct_result` is `passed`, verification failed on one saved path and
the later direct GET returned HTTP 200. Review the certificate chain, name,
validity dates and clock for that path. Keep verification enabled. A
`null` in `path_status` or `direct_status` means there is no HTTP status
on that side of the comparison. A recorded `direct_result` of `timeout`
identifies an explicit timeout during name resolution, connection or
the request. Its finding stays `no_response`.

For a proxy timeout, `path_stage` gives the saved proxy stage. The optional
`direct_stage` describes where the single direct attempt failed. For
example, `path_stage` of `tcp` together with `direct_stage` of `headers`
means that the proxy path timed out connecting and the direct attempt
reached the wait for HTTP headers. Check the service logs for that time.
This does not prove that the service received the GET, identify a faulty
component or establish network filtering.

| `direct_stage` | Where the direct attempt stopped |
| --- | --- |
| `dns` | The system resolver failed or exceeded its time limit. No GET was sent. |
| `tcp` | Opening the TCP connection to the approved address. |
| `tls` | Negotiating TLS. Only `certificate_verification` confirms a certificate failure. |
| `send` | Sending the GET request. Delivery is uncertain. |
| `headers` | Waiting for or reading the HTTP response headers. |

Older timeouts and failures without a distinguishable stage omit
`direct_stage`. A connection timeout alone cannot distinguish TCP from
TLS. An explicit certificate failure already identifies TLS, even in an
older record. A missing HTTP status alone cannot establish a timeout.
The stage comes from the original operation and requires no extra request.

| Finding | What the comparison shows |
| --- | --- |
| `same_certificate_failure` | Certificate verification failed both on the affected paths and directly. The certificate and underlying reason may differ. |
| `direct_certificate_failure` | The direct certificate check failed after a different failure on the saved paths. |
| `same_response` | The selected service also returned HTTP 500 directly. Check that service and its upstream logs first. |
| `direct_passed` | The direct request returned HTTP 200 after the path failures. A change over time or a different path may explain it. |
| `direct_limited` | The service returned HTTP 429. Respect its limits. |
| `different_response` | The direct status differed. Review the HTTP code and server logs. |
| `no_response` | No direct HTTP status or confirmed certificate failure was recorded. This includes generic TLS errors and older records without a status. |
| `unconfirmed` | The comparison was reserved, but no final result could be confirmed. This includes interruptions and DNS answers rejected by the address policy. The job cannot send another comparison. |

The full credential-free private queue must have at least three distinct
proxy hosts and two HTTPS services on different hosts. Every planned
attempt must be complete, with at least two attempts per service. The
failures must agree on their type. For a certificate comparison, every
attempt on each failed path must record `TLS_CERT_INVALID` for the
service. A generic handshake error, error text alone or uncertainty about
which TLS connection failed cannot authorize a comparison. The selected
profile must accept only status 200 for that service and use a normal
GET on port 443 without a query, custom headers or content rules.
An incomplete job, a search, a suspended job, a signed regional plan
or a changed collection cannot authorize a request.

The private record contains the service number, times, HTTP status if
available, a marker for any confirmed direct certificate failure or timeout,
the failure stage when known and a digest tied to the original measurements.
It stores no URL, exit IP, raw exception, certificate, response body or
credentials. A mismatched record gives `state: unavailable` in the digest.
Both owner interfaces read the same local record.

## Pause a private check when connectivity changes

Open **Results → Retry after a service interruption**. Select **Pause new
private HTTPS checks and rechecks** before submitting your next ordinary
`check` or `recheck` for a private collection. The option starts off and is
saved in this data folder. It only changes how the local worker handles
an interruption. It sends no direct control and starts no check by itself.
You can turn it off for future checks without changing a paused job.

Use the original saved, active HTTPS URL profile and a fixed queue of up to
500 credential-free members. The option excludes public lists, schedules,
source samples, interactive rechecks, custom headers, query strings and
auxiliary probes. Ordinary checks must leave fresh-result reuse off. The
[existing retry for completed refusals](../proxies/outage-retry.md) is a separate
action that creates a bounded new job.

**After 3.2.0, from source.** The same setting protects a [private stored-only run](../automation/api.md#inspect-a-private-interruption) with `no_sources: true` and `reuse_fresh: false`. Use an ordinary HTTPS profile without
a search goal. A saved digest binds the fixed queue to that run.
Reopening the job checks the remaining budget, current profile and
the original entries again. A new member will not join that queue.
Use `GET /v1/jobs/{id}?recovery=true` to inspect it from another local client.

### Continue a private search

**After 3.2.0, from source.** Enable the same pause setting before starting
a search in Desktop or [submitting a private search](../automation/api.md#find-matches-in-an-approved-private-collection)
with `private_find: true`, `no_sources: true` and an endpoint goal in `want`.
Use an active HTTPS URL profile and choose `budget.max_items` between
`want` and 500 to keep the queue within the protection limit. Only the
manual and imported members selected at submission belong to the queue.
The worker loads no sources. The protection applies to queues of up to
500 actual entries. A generic run with just `want` or a search governed by `require_robots`
keeps its existing behavior. To protect a [saved CLI plan](../proxies/quick-find.md#пауза-при-сбое-связи-в-cli),
use `--pause-on-interruption` when creating the plan. Desktop settings
cannot enable this option for the CLI.

1. Review the interruption under **Results** or read
   `GET /v1/jobs/{id}?recovery=true`. For `wait`, check again after
   `until`. A rate limit, exhausted budget or unverifiable saved queue
   blocks continuation.
2. When the report shows `eligible`, resume the same search in Desktop
   or send `POST /v1/jobs/{id}/resume` with a new idempotency key.
   The worker checks the original queue, access, filters, profile revision
   and request profile again. It deducts preparation time and the cost of
   every attempt. **Retry** cannot create a separate copy of an interrupted
   search.
3. Check `GET /v1/jobs/{id}?progress=true&matches=true` separately to see
   current matches. Fresh results can count toward `want`. An expired
   result loses its credit and the worker leaves that finished entry alone.
   It can only check unfinished entries from the approved queue.

To [check which paths recovered](#compare-the-same-path-after-a-pause),
open **Explain HTTPS queue** on the original job in Desktop or use
`service-evidence --digest --job-id` before or after continuing. This
offline report cannot continue the search.

For example, with `want` of 3 and `max_items` of 5, one still valid match
before the pause and two more after it meet the goal. The job can end
with `want_reached` and two unchecked entries. Those entries have no new
verdict. Resuming never adds members or approves another queue.

### Read the interruption before continuing

Refresh the panel and select the original job. It considers the latest
20 eligible jobs. Expand a run to see its end time relative to submission,
cumulative queue progress and attempt counts for each numbered service in
that run. The latest 20 runs are retained. The time between two runs can
include a manual pause. It does not measure continuous downtime.

| What the worker observed | What to check |
| --- | --- |
| The operating system reported a disconnected network | Restore the device connection first. Previous observations for pending entries are kept. |
| Three distinct proxy hosts stopped answering within 60 seconds | Check the device connection and DNS. A timeout alone cannot identify a fault. The worker needs an earlier success in this check, a success in the same list, profile revision and network within 24 hours, or a previous interruption of this job. |
| Repeated rejected HTTPS 502, 503 or 504 on three hosts within 60 seconds, or an explicit service delay | Review the indicated service and its gateway logs. Check how the other services behaved. The primary stop code belongs to a service, never to every pending address. An HTTP 429 blocks continuation in this panel. |
| One queue entry failed to connect to every service while peers passed | Inspect the indicated proxy, its login and connection. This comparison requires complete checks against at least two service hosts and passing peers on at least two other proxy hosts within one minute. It cannot identify the faulty component. |

A tunnel refusal, authentication error or timeout after receiving headers
does not count toward three silent hosts. An intervening answer breaks the
silence. Multiple ports on a single proxy host count once. Unfinished rows
receive no new failure verdict or success credit during an interruption.
An independent success already in flight can still finish.
If the remaining queue is too small to confirm a pattern and nobody
succeeds on the next run, unresolved timeouts or temporary refusals can
leave it paused with **Insufficient or conflicting measurements**.

### Follow one service across continuations

Under **HTTPS by service, proxy paths only**, follow the same service number
from the oldest retained run to the newest. The newest run opens first.
The summary counts incidents, recoveries and recurrences for each service.
An interval can contain more than one HTTP refusal, even when its heading
names only the service that stopped the check.

- **Failure observed** starts an incident if every recorded attempt for
  that service in a run timed out without a reply, or every attempt
  returned the same rejected HTTP 502, 503 or 504. Further such failures
  before a success stay in that incident. Check the code in each run.
- **Successful check after a failure** requires a later run with at least
  one attempt for that service and every observed attempt passing its
  original rules. A new failure after that counts as a recurrence.
- **Conflicting results** include different refusal codes and a mixture of
  passes and failures. A service with no attempt while the queue is pending
  has no verdict. Neither case opens or closes an incident. Older runs
  without separate refusal counts show **Insufficient evidence**.
- A rate limit remains separate. HTTP 429 blocks continuation even if a
  longer delay from another service appears in the heading.

For example, both services refused requests in the first run. After
continuation, service 1 passed and service 2 still returned HTTP 504.
Only service 1 has a recovery. If a budget ends before service 2 is
checked again, its recovery remains unconfirmed.

These observations apply only to the requests through proxies in each
run. The set of tested addresses can change as the queue advances.
The panel cannot confirm direct access, recovery on every earlier path,
continuous downtime or the cause of the interruption. It offers the
single-entry comparison only for a full, uninterrupted run. Opening or
refreshing this history makes no new checks.

### Compare the same path after a pause

**After 3.2.0, from source.** In Desktop, open **Pools & Schedules →
Jobs and their progress → Explain HTTPS queue** on the original private
job. Read **Same paths after a pause**. One queue entry can count once
for each service where its check was interrupted.

Expand **Passed later**, **Failed again** or **Unconfirmed** under a
service to see the original row numbers. Follow the arrows from the first
failure to the latest attempt. A pass between them shows that the path
worked at least once before that later result. **No later attempt** means
the worker never reached that pair again. For longer lists use **Previous**
and **Next** to browse 25 rows at a time without another request.

Choose **Refresh** after continuing the same job or reaching the goal.
Desktop checks membership, credential-free access and the local denylist
again, including for finished entries. If run positions are missing, the
report lists the gaps and uses only the runs after the last gap. An empty
comparison cannot establish recovery.

In the CLI, copy the original private job ID from Jobs and run this command.

```sh
python -m proxy_workbench service-evidence --data ./data --digest --job-id job-0123456789abcdef
```

Read `path_recovery` near the top of the report. Each path is one
`service` in the approved profile and one `item` in the original queue.
Both numbers start at 1. Only a dispatched request on an entry left
unfinished at an interruption can open a comparison. The first failure
can be silence (`connection`), a device disconnect (`device_network`) or
a rejected HTTP 502, 503 or 504. A service that the worker never reached
gets no failure. An earlier saved match, a different entry or a successor
job cannot supply a follow-up.

| List | What the latest attempt on this path showed |
| --- | --- |
| `recovered` | All planned attempts for this service passed its rules in a later run. Another service can still keep the entry pending. |
| `still_failing` | All observed attempts in the latest run to reach this path showed the same failure within that run. It can differ from the first failure. |
| `unconfirmed` | No later attempt, an incomplete pass, conflicting results, HTTP 429 or another inconclusive outcome. Without a later request, `last_run` and `last_result` are absent. |

For example, service 2 returned HTTP 503 on entries 2, 3 and 4. After
continuation, entry 2 passed and met the search goal. The service summary
can say `recovery`. In Desktop, service 2 shows one path under **Passed
later** and two under **Unconfirmed**. In the CLI, only entry 2 appears in
`path_recovery.recovered`. Entries 3 and 4 remain in `unconfirmed`.

Use `first_failure` and `first_run` for the interruption. Compare
`last_result` and `last_run` for the latest follow-up. If `last_pass_run`
precedes a later failure, the path passed and failed again. Run numbers
start at 1 in the oldest of up to 20 retained runs. Older checkpoints
can lack positions. `unavailable_runs` lists gaps and comparisons start
after the last gap. Never infer recovery from aggregate counts alone.

The worker saves only a result code per position and service for this
comparison. There are no additional probes. Results describe the saved
attempts, including provisional ones. They give no new verdict, proof
of direct access or guarantee of availability now. Check `queue` for
current confirmation and the original pause or budget for any limits.

A [protected CLI plan](../proxies/quick-find.md#пауза-при-сбое-связи-в-cli) includes
the same lists under `recovery.path_recovery` in its normal `quick-find`
JSON output. If the output was lost, [inspect the saved plan](../proxies/quick-find.md#inspect-plan)
with `quick-find --data DIR --inspect-plan FILE`. A CLI plan is outside the
scope of `service-evidence`. Running `quick-find --resume` can start new
requests as soon as the wait expires.

### Continue the same queue

Once connectivity and service availability are restored, refresh and choose
**Continue unfinished checks**. Confirm the job ID and remaining count.
The worker rechecks the saved profile and membership, the local denylist,
request spacing and service delays. A newer measurement for a pending
member or a changed profile prevents dispatch. The same safeguards apply
to **Resume** from Jobs. If you request continuation too early, the job
stays paused. There is no automatic follow-up.

Each finished entry keeps its observation. An interrupted entry restarts
its measurement against all original targets, so an individual request
can recur. All requests, bytes and active seconds already spent, including
those on unfinished entries, reduce the original allowance. A dash means
that no ceiling was set for that unit. An exhausted budget leaves a partial
result. Check each service in the latest run after completion. Finishing
the queue alone does not establish recovery.

## Results view

The summary, issue pages and attempt details classify the same saved
observations. Read the recorded stage before attributing a problem.

- A CONNECT refusal in `proxy_status` is a connection failure. Status 407
  indicates proxy authentication. A 429 or 503 at this stage says nothing
  about the target's HTTP response.
- A failed assertion can follow an accepted status. A read timeout can
  occur after headers arrive. Neither proves a service outage.
- Conflicting status codes, inconsistent stages or malformed error fields
  yield `other`. An HTTP 401 alone cannot establish a proxy login failure.
  A legacy 401 with `AUTH_FAILED` is classified as a service response.
- Transport-only attempts, including rechecks based on TCP or a handshake,
  provide no evidence that the site returned a response.

Only consistent repeated refusals and a matching, contemporaneous direct
control can confirm the same failure on both paths.

The existing repeated-failure warning compares distinct addresses where another service succeeded in the same measurement. It needs at least five comparable addresses and at least 80% without a success for this service. This pattern alone cannot locate a fault.

## Local job failures

Choose **Check recovery** beside a failed row. The report follows the same
endpoint, network and profile revision across up to 20 recent eligible jobs,
including jobs that finished after the one you selected. It reads a single
local SQLite snapshot. It never requests another check. Each target has a
timeline with the selected check marked. Times are offsets from the first
observation. A new success after a failure marks recovery on that path.
A later failure starts another episode. A gap does not prove continuous
downtime. These observations cannot by themselves establish a service outage.

The same authenticated route accepts `{"job_id":"job-0123456789abcdef","item":1,"recovery":true}`.
Use the original row number in the selected job. The response has counts,
time offsets and fixed findings only. It excludes addresses, credentials and
raw responses. A window also shows whether a saved direct check found the
same refusal, reached the service while this path failed, or recorded a
device network failure. Missing and conflicting controls leave the cause
unknown. A success on this path may appear before recovery is confirmed on
both paths. See [the CLI](#follow-one-address-through-earlier-jobs) for the
two timelines.

In **Results → Local check failures**, select a finished job and a reason.
Use the page controls for additional rows. Refresh the list if a newer
job has replaced one of the last 20. The authenticated desktop route
`POST /api/results/local-failures` takes an empty JSON object for the list.
For a page send the selected `job_id`, optional `quick` category, zero-based
`offset` and a `limit` from 1 through 50.

For status-only GETs, an HTML 200 response carrying the documented
[Cloudflare verification signal](https://developers.cloudflare.com/cloudflare-challenges/challenge-types/challenge-pages/detect-response/)
is classified as a verification request. The checker does not interact
with the page. Explicit content rules retain their own verdicts.

The regular Results filters operate inside the current published selection when one exists. A check that never entered that selection can still have a saved observation. The separate local report reads one finished job without adding its addresses to Results, downloads or the gateway.

Choose one of the 20 most recently created, finished checks of the public base. An active or paused job becomes eligible only after it ends. The report uses the original position in that job's queue, starting at 1. Positions can have gaps because successes without issues are omitted. Each row gives the check time when available, the number of saved attempts that could be interpreted and the matching categories. It contains no addresses, profile names, raw messages or response bodies.

| Category | Meaning |
| --- | --- |
| `blocked` | A recorded refusal (403), a completed rate-limit response (429) or a verification request. A mention in an article or an inactive HTML template alone does not establish a refusal. |
| `rate_limit` | A completed, recorded rate-limit response. This also contributes to `blocked`. |
| `proxy_auth` | Proxy authentication was rejected or required. A service's 401 alone cannot establish this. |
| `transport_error` | A connection-stage problem, including a TLS error or timeout. The measurement alone cannot identify the responsible device. |
| `http_5xx` | A 5xx response was observed. See the independent evidence requirements below before attributing an outage. |
| `hash_mismatch` | The response did not match the saved reference. |
| `other` | Another recorded failure or conflicting status codes. |
| `unavailable` | An attempt is missing, invalid or cannot be matched to the job and access. An unreadable or oversized observation (over 512 KiB) also falls here. |

Counts are queue positions, not individual requests. A position can appear in more than one category. Counts cover the whole job. The filtered total and pages refer to the current category. Pages show up to 50 entries. If another completed job displaces the selected one from the last 20, refresh the list.

**A pause is separate from a recorded failure.** When a 429 interrupts the batch, the job records a rate-limit warning. An unfinished check gets no new failure verdict. It can appear as unavailable even when the saved 429 count is zero. A rejected 502, 503 or 504 with a valid retry delay can also interrupt a batch. Opening the report makes no request to a proxy or service.

### During a check

The checker can detect a possible service interruption without extra
requests. Three distinct endpoint hosts must report the same rejected
HTTP 502, 503 or 504 for one target within 60 seconds. Switching status
or receiving a successful response on that target breaks the streak.
Ports on one host do not count as separate evidence. A refusal during
CONNECT is a separate observation about the connection path.

An explicit retry delay takes effect immediately on the first rejected
response. If a user pause or a cleanup failure coincides with that reply,
the saved service stop still applies. An early resume returns a partial
result without another request. A resume after expiry can use the
remaining allowance. Inspect the active publication separately. It is
preserved when a check stops early.

## Read a saved check from Workbench

Use the existing Workbench data directory to inspect your own saved service
checks. There is no need to export a report. The first command uses the latest
eligible job. The second selects queue position 4 from a particular job.

```sh
python -m proxy_workbench service-evidence --data ./data
python -m proxy_workbench service-evidence --data ./data --job-id job-0123456789abcdef --item 4
```

Use the same job ID and one-based position as in **Results → Local check
failures**. The command opens `proxies.sqlite3` read-only and uses one
snapshot of the original job, its profile revision and its own observations.
It reads only the 20 most recent eligible finished checks of the public
base. Choose a job with concrete saved URL rules. A named catalogue rule
without its original URLs cannot be reconstructed reliably from today's
catalogue. An unavailable job or profile returns `history_unavailable` and
exit 2. A missing database is never created.

`total` is the queue length. By default `measurements` covers the first 25
positions. Use `--item` for any single position, including later ones.
`first_item` and `sampled` describe the slice. An empty array keeps the
position of a missing, mismatched, unreadable or oversized observation
(over 512 KiB). `unavailable` counts these gaps. A saved series with
missing attempts still shows its counts and `complete: false`. No address,
job identifier, profile name, response text or absolute time is printed.

### Compare the whole saved job

Before removing an address, check whether other addresses saw the same
failures during that job. In **Results → Local check failures**, select a
finished job and choose **Compare the whole job**. The report includes
successful rows, even when the current filter or page shows no failures.
Read the totals first, then expand a time window to see the service
results, gaps and evidence for a cause. Start with the newest window,
which opens automatically. Service 1 corresponds to target 0 in JSON.
The first line summarizes all intervals. When the evidence points to
one path, choose **Check recovery** beside its original queue number.
This works even if the current filter or page hides the row. When the
matching direct check and every path return the same gateway error,
the summary names the service and HTTP status. Conflicting intervals
leave the cause unresolved.

The authenticated Desktop request is `POST /api/results/local-failures`
with only `{"job_id":"job-0123456789abcdef","batch":true}`. If the job
has left the recent list, refresh and select another job. If the original
service rules are missing, choose a job with saved URL rules. Desktop
starts with one queue. When several jobs are available, choose **Compare
connectivity across saved jobs** for the selected job and earlier checks.
The report shows how many jobs and independent control times contributed.
This request adds `"connectivity":true` to the same body. The CLI includes
this comparison automatically. Use the latest eligible check or name one.

```sh
python -m proxy_workbench service-evidence --data ./data --batch
python -m proxy_workbench service-evidence --data ./data --batch --job-id job-0123456789abcdef
```

Point `--data` at the directory containing `proxies.sqlite3`. Omit `--item`,
`--recovery` and external control options. The command reads the queues
and their own saved direct checks in one SQLite snapshot. It sends no
requests and changes no results or selections. You can also
[compare a job with saved DNS replies](#compare-a-job-with-saved-dns-replies)
for one HTTPS service you operate.

#### Diagnose a period in Desktop

1. In **Results → Local check failures**, select the **last** job to
   include. Choose **Diagnose a period**.
2. Select **First job** and the **Service** number from the saved profile.
   The oldest available matching job is selected initially. Choose
   **Compare saved data**.
3. Check the latest findings and suggested next step. Expand a timeline
   and then **Check job** to see the dates of the contributing jobs.
   The cross-service timeline also shows the saved DNS and TCP results
   and the HTTP status of the direct check when available.

The period includes both ends and every intermediate job with the same
profile and revision among the 20 most recent eligible public jobs. If
no earlier match is available, choose a later job or refresh the list.
Changing a selection clears the previous result. The comparison uses the
original observations, including successful rows hidden by filters. It
makes no network requests and saves no changes.

Read the two timelines separately.

- **Across services** compares whole jobs with direct checks of service 1.
  Repeated DNS and TCP failures affecting every path suggest a problem
  with the device connection. If only one path failed, compare the
  original queue positions shown for each job.
  [Repeated path failures](#did-the-same-proxy-path-fail-again) require
  matching proxy identities and separate measurement and control times.
  Different failed paths or unmatched proxy lists can prevent confirmation
  of recovery even after a successful check.
- **Direct comparison for service N** uses HTTPS observations and the
  selected service's own direct controls. A matching server error on
  every path and directly points to the service or gateway logs.
  Expand **Check job** to see proxy counts and the recorded HTTP status
  when available. Without a matching direct check, failures on every
  proxy still leave the cause open. A successful check of a different
  service cannot confirm recovery of
  this one. The report distinguishes successful proxy checks from
  [confirmed service recovery](#confirm-a-service-recovery).

Each timeline numbers the jobs it could use from oldest to newest.
Offsets start at its first measurement. A job with missing times can
cut off earlier history. A gap does not establish how long an outage
lasted. Saved checks alone cannot prove a current or global outage.

Desktop uses the authenticated batch route above. The `period: "choices"`
request includes `jobs`, the displayed job IDs starting at the selected
job and going backwards. The reply contains matching zero-based positions
and a service count. The `period: "review"` request includes `service`
(one-based) and the contiguous matching `jobs` from last to first. Desktop
revalidates the range and returns `service_review` and `service_windows`
without job IDs, proxy addresses, URLs or profile names.

#### Read a service pause with unfinished checks

If a job ended early, look for `service_pause` in the batch report or
open **Compare the whole job** in Desktop. This message can appear even
when `windows` is empty. For example, `target: 1`, `http_status: 429` and
`pending: 12` mean service 2 hit a rate limit and 12 queue positions
remained unfinished. Some of those checks may never have started.

The report matches the selected job’s execution checkpoint to its terminal
event, original profile revision, rejected status and pending queue.
`RATE_LIMITED` identifies a 429. `TARGET_UNAVAILABLE` identifies a rejected
502, 503 or 504 with a retry delay or [repeated replies](#during-a-check).
Missing or inconsistent records leave the pause out of the report.

- `delay: active` gives `remaining_s` at review time, rounded up. Open the
  report again to refresh the time.
- `delay: expired` gives zero seconds. Expiry alone cannot confirm recovery.
- `delay: unspecified` means no wait time was recorded. There is no countdown.

Pending positions are included in `unavailable`. They have no failure
verdict. Completed observations remain visible. The checkpoint supplies
no direct control, and the overall diagnosis remains `unknown`. Reading
the report never resumes the job or retries a request.

#### Decide which checks need attention

In Desktop, open **Results**, select a saved job and choose **Compare
the whole job**. If rows need review, expand **Rows needing review** to
see the next step and the counts per service for each reason. A single
row can appear under several reasons. Reading the report never retries
a request.

Read `follow_up` in the `--batch` JSON for the selected queue. It covers
every interval, including those omitted from `windows`. Earlier jobs can
support the diagnosis but add no checks. A second comparison of the same
interval adds no checks either.

- `items` counts distinct queue positions with at least one gap or
  non-passing series. `checks` counts those position and service pairs.
  Each pair has exactly one reason, regardless of the number of attempts.
- Each entry in `reasons` gives the affected `items` for that reason and a
  `by_target` array in profile order. For example, if one position saw 502
  for the first two services and 504 for the third, `items` is 1 and
  `checks` is 3. The arrays are `[1, 1, 0]` for `http_502` and `[0, 0, 1]`
  for `http_504`. Adding the two item counts would count that position twice.
- A verified stop assigns `pending` to each service at unfinished positions.
  Other gaps without a usable time are `untimed`. Invalid timed records
  are `unavailable`. A repeated link to a timed observation contributes
  `duplicate_observation` at each extra position. These gaps carry no
  service verdict.
- `incomplete` can mean missing or duplicate attempts. A complete series
  with only one planned attempt gives `insufficient_attempts`. The other
  reasons describe the observed series, including `unstable`, `connection`,
  `conflict`, `repeated_interruption` and HTTP refusals. A missing direct
  control alone leaves a passing proxy series out of the counts. Check
  `diagnosis` for evidence about the cause.

Read `next_step` together with `retry`. A verified pause takes priority.

| Next step | How to proceed |
| --- | --- |
| `wait_for_pause` | Wait at least `service_pause.remaining_s` seconds and review again. `after_pause_and_confirmation` also requires confirmation before any retry. |
| `confirm_before_retry` | Check service guidance, current limits and authorization. `confirmation_required` means the recorded wait ended. If the wait was unspecified, retry timing remains `unknown`. |
| `check_network` | Review device connectivity and DNS for the period in `diagnosis`. |
| `inspect_path` | Open the saved history for `diagnosis.failed_item`. |
| `review_service` | Check the logs for `diagnosis.target` and the reported status. |
| `unknown` | Review gaps and conflicting evidence before drawing conclusions. |
| `none` | The comparison passed and a retry is `not_indicated` by these observations. |

Outside a verified wait, failures alone give no safe retry time. A retry
value of `unknown` supplies no deadline. No value authorizes a request,
schedules a retry or confirms current availability.

#### Find checks still missing after recovery

In **Results → Local check failures**, select a job, choose **Compare
the whole job** and expand **Checks after recovery**. The selected
queue shows original positions for each service. Choose **Compare
connectivity across saved jobs** to include earlier checks. The list
opens automatically if the comparison finds checks to review.

For the same comparison in the CLI, run
`python -m proxy_workbench service-evidence --data ./data --batch` and
read `recheck_plan`. This is a snapshot. Opening it never contacts an
address, schedules work or authorizes a retry. Respect service limits
and permissions. Do not retry a 403 or 429 or bypass a pause.

- `selected` groups original one-based queue `items` and zero-based
  `targets` by reason. Each listed position applies to every service in
  its group. Desktop numbers services from 1. A `valid` pass is still
  within the saved validity period. An `expired` pass is historical.
  Even a complete single attempt can be in date, although it cannot
  establish a recovery.
- `pending` identifies unfinished positions at a verified service pause.
  Check `service_pause` for the service that requested it. `budget` marks
  unfinished positions at a verified budget or deadline stop. Neither
  group has a verdict. Other reasons such as `untimed`, `unavailable`
  or `duplicate_endpoint` require review. An HTTP refusal or a single
  failing path stays in this queue report.
- `recheck` lists earlier failures without a later pass through the same
  address for the same service. `checks` counts these distinct pairs
  across all confirmed episodes. Each group gives the original positions
  in `job`, numbered as in `connectivity.windows[].rows`. Use `recent`
  to find that job in the original list of recent jobs, counting from 1
  with the newest first. Refresh the comparison if that list changes.

For example, two jobs lost connectivity through the same three addresses.
A later check passed through two of them and a different third address.
If the missing address was at position 3 in the first job and position 2
in the second, only position 2 of the second job appears in `recheck`.
With three services, this adds three checks. A directly confirmed gateway
error on one service adds only that service for each uncovered address.

A list requires a fresh passing whole-job window with its direct control
after confirmed connection loss, DNS failure or a directly confirmed
gateway response. The comparison uses the same profile revision and
matches saved endpoint identities even across reordered queues. It
requires a passing window between different causes. Partial controls,
unmatched gateway errors, a path failure, gaps and conflicting windows
cannot support this list. The separate HTTPS comparisons retain their
own [same-path recovery rules](#did-the-service-recover-or-did-one-proxy-path-fail).

Read `recovery` even when `checks` is zero. `uncovered` means the list has
entries. `covered` means all confirmed failures had later passing results.
`no_failure` means all compared windows passed. `not_compared`, `stale`,
`unconfirmed` and `ambiguous` withhold a list. The selected display covers
the first 4,096 positions and reports `omitted_items`. The comparison
withholds a partial list when more than 4,096 distinct addresses would
need matching. The existing `follow_up` counts still cover the full queue.

#### Locate an HTTPS failure in a saved job

In Desktop open **Results → Local check failures → Compare the whole job**.
When the evidence below is sufficient, the HTTPS comparison shows the
stage and which routes failed for the checked service. The panel uses only
saved observations and flags an expired comparison. It never disables
certificate verification or sends another request.

Run `python -m proxy_workbench service-evidence --data ./data --batch`.
Add `--job-id` to select a particular check. Read
[`https_comparisons` for every service](#compare-https-paths-for-each-service)
or `https_comparison` for the first service and its
[saved direct control](#pair-a-saved-direct-control). Both use only the
selected job. The existing `diagnosis` and `service_review` still cover
broader patterns and history.

Start with `finding` to locate the observations. Use `stage` to decide
which logs to review. For example, `path` with `certificate_verification`
and `failed_item` 4 means the certificate check failed repeatedly through
queue position 4. The direct check and other proxy paths passed. Review the
hostname and certificate chain for that service and the local clock.
Keep verification enabled.

| Finding | Observations for the directly checked service |
| --- | --- |
| `path` | One path failed. The one-based `failed_item` identifies it. Every other path and the direct check passed. |
| `proxy_paths` | All proxy paths had the same failure. The direct check passed. |
| `direct_only` | The direct check failed. Every proxy path passed. |
| `shared` | The direct check and every proxy path had the same failure, including the exact status for an HTTP refusal. |
| `passed` | All paths and the direct check returned the same accepted 2xx status. |
| `unknown` | Read `reason` and `recommendation`. The report withholds the stage and path attribution when coverage is insufficient or evidence conflicts. |

- `tls_negotiation` means the checker recorded `TLS_ERROR` before a
  service response. Compare the client and server handshake logs. The
  saved code cannot identify a particular protocol or cipher.
- `certificate_verification` requires the more specific
  `TLS_CERT_INVALID` code. A generic connection error or a message
  mentioning a certificate cannot establish this.
- `http` means the service request reached an HTTP responder and the
  profile rejected its 4xx or 5xx status. A gateway may have replied.
  Review application and gateway logs. A tunnel reply, a 407, a rate
  limit, a content mismatch or a partial read cannot support this finding.
- `none` indicates success. An inconclusive comparison has `stage`
  set to `unknown`.

Confirmed results include `summary`, `recommendation`, `passed_paths`,
`failed_paths` and `latest_window_fresh`. The path counts exclude the
direct check. `http_status` is the rejected status, the successful status
for `passed`, or null for a TLS failure. `direct_stage` and `direct_status`
describe the direct GET independently. A direct success establishes only
the status. A false freshness flag marks historical evidence.

The selected queue must fit one 60-second interval through completion of
the direct control. Each measurement must finish before or at control
start and remain valid through control completion. Both device checks must
pass. Use at least three distinct proxy hosts with one row each and two or
more attempts per service. All services must use HTTPS GET on distinct
hosts without custom target headers. Every other service must pass with
2xx responses on every path. A recorded successful CONNECT can precede a
TLS failure. For an HTTPS proxy, tunnel success is required to distinguish
the two TLS connections. Conflicting attempts, missing or expired controls
and incomplete jobs leave the finding unknown. The comparison cannot
identify the faulty component, establish filtering or show current availability.

##### Compare HTTPS paths for each service

In Desktop choose **Results → Local check failures → Compare the whole job**.
Expand the HTTPS service list to see the counts, failure
stage and the original row number for a single failing path. The panel
opens automatically when it finds a comparable failure. A direct
comparison covers just the [selected service](#check-one-selected-service).
This view uses only saved measurements.

Read `https_comparisons` in profile order. Each entry compares the proxy
paths for one zero-based `target`, even when there is no direct check.
For example, if `https_comparisons[1]` shows `one_path`,
`certificate_verification` and `failed_item` 4, every attempt through
queue position 4 failed certificate verification for the second service.
All the other paths passed for that service. Check the hostname, trust
chain and clock. Keep certificate verification enabled.

| `finding` | Observations for this service |
| --- | --- |
| `passed` | All paths returned the same accepted 2xx status. |
| `one_path` | One proxy path failed repeatedly. `failed_item` gives its original one-based queue number. |
| `some_paths` | At least two paths had the same failure and at least one passed. |
| `all_paths` | Every proxy path had the same failure. This alone cannot confirm a service outage. |
| `unknown` | See `reason`. Incomplete coverage, unsupported observations or conflicting results prevent a comparison. |

Read `stage` and `http_status` as above. `passed_paths` and `failed_paths`
count proxy paths. The same HTTPS profile, host and attempt requirements
apply. All proxy measurements must fit within 60 seconds from first start
to last completion and stay valid through that completion. The proxy
`latest_window_fresh` flag uses these measurements alone. Within each
service, all successes must agree on status and all failures must agree on
stage and any HTTP status. Different services can fail at different stages
in the same job.

Each entry's `direct_comparison` applies the stricter control requirements
above. For target 0 it always repeats `https_comparison`. Older snapshots
and the default direct check cover target 0, so later services keep
`unknown` with reason `first_target_only`. If you check a later service,
only that entry can show a paired finding. The other entries report
`control_missing`. The first-service windows, including `first_target_pairs`
and body comparisons, never borrow the later service's result.

##### Did the service recover, or did one proxy path fail?

In Desktop open **Results → Local check failures → Compare the whole job**.
Choose **Compare connectivity across saved jobs** to include earlier
jobs with the same profile revision. Expand **HTTPS by service · Proxy
paths and direct checks**. Each service has its own assessment. The
proxy counts describe the selected job. The assessment covers the
latest comparable interval and shows how many jobs contributed. A
successful proxy check alone cannot establish direct access.

Run `python -m proxy_workbench service-evidence --data ./data --batch`.
For service 2, start with `https_comparisons[1].review.summary` and
`recommendation`. Add `--job-id` to select an earlier job. The review
uses that job and earlier checks of the same profile revision and network.
The adjacent `direct_comparison` describes the selected job alone.

- `path` identifies the one-based `failed_item` in the selected job.
  Only this proxy path failed for this service. The direct check and
  other paths passed. Review that path before changing the proxy list.
- `shared` with HTTP 500–599 means the same error occurred directly and
  through every measured proxy while the other services passed. Check
  service and gateway logs. The error alone cannot show it was temporary.
- `proxy_paths`, `direct_only` and other `shared` results use the HTTPS
  meanings above. A TLS failure or HTTP 403 cannot establish a server outage.
- `unknown` with `inconsistent_observations` means the checks disagree
  within one window. For example, two paths failed in different jobs,
  or a success overlapped a failure. The report withholds attribution.

After a shared HTTP 5xx, look for `event` on the next successful window.
`recovery` means the same proxy paths and a direct check of **this service**
passed. `paths_recovered` means the same paths passed with no matching
direct confirmation (`finding: paths_passed`). A direct check of another
service cannot confirm recovery. A change in the proxy list gives
`unconfirmed`. An intervening inconclusive window breaks the comparison.
`previous_status` gives the shared error and `elapsed_s` measures the
time between window starts. It does not measure downtime.

Each window includes checks starting within 60 seconds of its first
measurement. The last measurement and the matching direct check must
also finish within those 60 seconds. Overlapping pairs extending past
that boundary give `extended_window`. `jobs` counts the jobs contributing
to a conclusive finding. A false `latest_window_fresh` means the review
cannot establish current conditions. Reading the report sends no requests.

In a loopback exercise with three independent CONNECT listeners, two
HTTPS names and a test CA, the second service returned 500 on all three
paths and directly. The review reported `shared`. When the same paths
succeeded without a new direct check, the event was `paths_recovered`.
A certificate for the wrong name on one path then identified that path
only. A separate run with 503 stopped the job with `TARGET_UNAVAILABLE`
and left all three items pending. The DNS answers and spacing between
windows were simulated. The TCP, TLS and HTTP exchanges were real. In a second run, an explicitly approved [direct check after the outage](#confirm-a-service-recovery) returned 200 and the event changed to `recovery`.

#### Compare a service with its controls and follow recovery

For a service you operate, use a saved profile where that service was
first and the other targets used different hostnames. Run
`python -m proxy_workbench service-evidence --data ./data --batch`.
Read `service_review.summary`, `recommendation` and `latest_window_fresh`.
The same object appears in the Desktop batch API response. Include
`"connectivity":true` there to compare earlier jobs. The existing
`diagnosis` and `connectivity` fields keep their original meanings.

Each entry in `service_review.windows` compares whole jobs. Read
`start_offset_s` and `end_offset_s` for the first and last measurement
starts. Each `controls` entry gives its job number, completion time
(`offset_s`), `dns_passed`, `tcp_passed` and the direct `http_status`
for **target 0**. A null status means no HTTP status was recorded.
All times are seconds since the first included measurement. A job contributes
at most one control. The count of distinct times is `control_times`.
An empty list cannot establish successful device checks. Controls covering
only part of a queue stay in the [separate interval report](#capture-a-control-during-a-long-check).
The 60-second comparison includes control completion. Overlapping pairs
that extend it beyond 60 seconds cannot support a finding.

Use the [diagnosis table](#read-the-overall-diagnosis) for DNS, connection,
path and gateway findings. If DNS succeeded while TCP failed, check the
device connection logs. This partial failure leaves the cause unknown.
For `interrupted_transfer`, every job must meet the
[interrupted download criteria](#compare-interrupted-downloads) for
target 0. The whole byte range across those jobs must agree within the
same tolerance. All other targets must pass and every paired direct GET
must return 200. Compare these byte counts with service and gateway logs.
A status alone cannot confirm body length. If you requested a
[direct body check](#measure-a-direct-response-body-once), read the byte count
in `controls[].direct_body` and the comparison in `service_review.direct_comparison`.

##### Did the same proxy path fail again?

Run `python -m proxy_workbench service-evidence --data ./data --batch`.
When one proxy fails to connect to every service while its peers and
the direct check pass, look for `path` in `service_review.finding`.
In each window, `failed_items` pairs the one-based `job` number from
`rows` with the original one-based queue `item`. For example, item 1
in the first job and item 3 in the second can be the same proxy after
the queue was reordered. The comparison uses the saved endpoint identity.
Addresses and endpoint IDs stay private.

If different proxies failed within one 60-second window, the window
reports `unknown` with `different_path`. The overall diagnosis is
`unstable`, even when both failures were at item 1. The selected job's
own `windows` still show its original result. A control covering only
part of a job contributes to `control_history` alone.

For two or more comparable checks, read `service_review.sequence`.
The finding `repeated_path` requires the same failing endpoint and the
same set of peers throughout, at least two distinct failure times
(`failure_times`) and two distinct direct check times (`control_times`).
Repeated timestamps alone give `insufficient_failure_times` or
`insufficient_control_times`. Consecutive path windows can join the
sequence when both their start times and the nearest direct checks
are at most 120 seconds apart. A missing control breaks the sequence.

Across separate windows, `different_path` means the failing endpoint
changed. A changed or unverifiable set of peers gives
`paths_not_comparable`. In either case the latest window can still
identify its own failure, but a subsequent passing window cannot confirm
recovery of one path across the series. These observations cannot tell
which component along the path failed.

##### Did the same download stop at the same byte count again?

Run `python -m proxy_workbench service-evidence --data ./data --batch`
and read `service_review.finding`. Compare the first service with at least
one other service on a different host. Each conclusion below requires at
least three distinct proxy hosts, two attempts per service and a paired
direct HTTP 200. The other services must have passed throughout.

| Finding | What to check |
| --- | --- |
| `client_limit` | All first-service reads reached the saved response ceiling. Compare `limit_bytes` with the expected size. A smaller run allowance has its own [per-attempt evidence](#interpret-failed-transfers). |
| `path_interruption` | Only `failed_item` stopped at the same byte count on all its attempts. The other paths completed longer responses. With multiple checks, read `sequence.finding` to see whether the same path stopped again. |
| `interrupted_transfer` | Every path stopped below the ceiling. Check `service_review.sequence.finding` to see whether it happened again. |

For example, two checks with six reads each stopping at 16,384 bytes
and a 32,768-byte limit can yield `repeated_threshold`. The two direct
checks must have distinct completion times. The same set of endpoints
must appear exactly once per job, in any order, with up to 4,096 per job.
The report compares the smallest and largest byte count across **all**
attempts in the sequence. The [same tolerance](#compare-interrupted-downloads)
applies throughout. Three checks at 16,384, 16,500 and 16,600 bytes give
`different_lengths` even though each adjacent pair is close.

Each `interrupted_transfer` window includes its sequence to date. A new sequence
starts after any other finding or a gap over 120 seconds between window
starts or between the nearest controls. `insufficient_control_times` and
`paths_not_comparable` leave the repeat unconfirmed. A shared connection
failure followed by a clean window appears separately as recovery from
`internet_connection`. A matching direct gateway error can yield
`target`. See [the diagnosis table](#read-the-overall-diagnosis).

For a single affected path, `sequence` appears from the second comparable
check onward, including checks in the same window. For example, a proxy
at position 1 stopped at 16,480 bytes in the first check. In the next
check, 90 seconds later, it moved to position 3 and stopped at 16,384.
If every other path completed at least 24,576 bytes in both checks,
`failed_item` is 3 and `sequence.finding` can be `repeated_threshold`.
`sequence.attempts` counts interrupted reads only. The smallest completed
read on the other paths is `sequence.min_completed_bytes`. Stops at
16 KiB and 20 KiB give `different_lengths` under the same tolerance.

Check `sequence.finding` for `different_path` if the same queue number
was reused by a different failing endpoint. `peer_progress_unconfirmed`
means the other paths did not all finish beyond the highest interruption
in the sequence. Neither finding confirms a repeat or recovery. Switching
between one interrupted path and all interrupted paths starts a new sequence.

When a window lacks a matching direct HTTP 200, check `service_review.reason`
and `windows[].reasons` for `control_missing`, `control_unusable` (for
example a late check) or `control_conflict`. A direct HTTP 200 confirms
only the headers. With older controls, only the other proxy paths can
supply longer completed reads. A window with an explicit body check
requires every direct read to complete beyond the highest interruption
before identifying a single interrupted path.

To confirm recovery, every completed read must exceed the **largest**
interruption in the sequence. For example, if reads stopped at
16,384–16,480 bytes and every later
attempt completed with HTTP 200 and at least 16,481 bytes, the next
clean window can show `event: recovery` and
`recovered_from: interrupted_transfer` or `recovered_from: path_interruption`
according to the preceding window. The window gives
`min_completed_bytes`. A single shorter response or one ending at
16,480 leaves the event `unconfirmed`, even when the status checks passed.
Transfer, single-path and indirect gateway recoveries require the same
set of proxy endpoints throughout both windows, with no duplicates and
at most 4,096 endpoints per queue. Queue order can change.

Recovery compares adjacent windows only. An intervening unknown window
breaks the comparison. `elapsed_s` measures time between window starts.
It cannot measure continuous downtime. A saved recovery does not establish
current availability. These observations cannot identify SNI filtering,
an IP ban, a whitelist policy or DNS tampering. For DNS answer comparisons,
use [saved replies and separate approvals](#compare-saved-dns-answers).

#### Check whether connectivity returned

Use the first command above or the comparison button in Desktop after
two or more checks of the public base.
For each job, the [independent control](#pair-a-saved-direct-control)
must have been saved while the original measurements were fresh.
A single control shared by 30 addresses still counts once. The addresses
and order can change between jobs. Each complete queue must independently
meet the [coverage requirements](#check-for-a-shared-internet-connection-failure).

For example, suppose all paths, DNS, TCP and the direct GET failed in
two checks 100 seconds apart, each with its own control five seconds later.
The second job reports `diagnosis.finding: internet_connection` and
`control_times: 2`. A clean check at 200 seconds, including a successful
control, gives `diagnosis.finding: passed` and `diagnosis.event: recovery`.
The original episode remains in `connectivity.episodes` with
`time_to_recovery_s: 200`. That is the time to the first observed
recovery. A second confirmed loss appears as `recurrence`.

The top-level queue counts and `windows` always describe the selected job.
When available, `connectivity` compares that job with earlier jobs from
the same profile ID and revision among the 20 most recently created
eligible jobs. Use `--job-id` to stop at a particular job. Each numbered
entry in `connectivity.windows[].rows` refers to a job in creation order
starting at 1. The selected window has `selected: true`. Windows are
ordered by measurement time, with offsets based on the first measurement
of each job. Each row must match the profile's network ID and mode.
The network ID cannot detect a physical change of network.

Two distinct control times must agree within one 60-second window or
two adjacent qualifying windows. In the latter case the window starts
and the nearest pair of controls must each be at most 120 seconds apart.
`supporting_control_times` includes the adjacent evidence. Contradictions
in a window, intervals spanning more than 60 seconds and missing or stale
controls prevent confirmation there. A timed gap breaks the sequence.
If an earlier queue has untimed items or ends after the selected evidence,
`connectivity.stopped_at` explains why the search stopped. An untimed
selected queue cannot support a history. A lone job without a comparison
keeps its original diagnosis.

#### Read the overall diagnosis

For a saved job, start with `diagnosis` in the `--batch` output. A
[version 2 history file](#review-incidents-and-recovery) includes the same
summary. Read `summary` and `recommendation` for the next step. Scripts can
use `finding` and `reason`. These describe the saved checks only. The
command never removes a proxy or changes a route.

| `diagnosis.finding` | Interpretation and next step |
| --- | --- |
| `dns_failure` | Saved jobs or a version 2 history file show repeated DNS failures while direct TCP by IP worked. Review the device DNS settings and resolver logs for that period. See [the required evidence](#distinguish-dns-failures-from-connection-loss). |
| `target` | Every path and the matching direct check received the same rejected 502, 503 or 504. Other services passed. Check the service and gateway logs for `status` and zero-based `target`. |
| `gateway_response` | In a saved job, every path got the same rejected 502, 503 or 504 on one later service. Other services passed. The direct check passed for the first service only. Check the affected service's logs. The cause is unknown. |
| `path` | Only one proxy path failed across services. Other paths and the direct check passed. Inspect the original one-based `failed_item` with `--item N --recovery --peers` in place of `--batch`. A history file gives `failed_rows` from the last window instead. |
| `possible_internet_connection` | All measured paths failed, as did DNS, TCP and the direct request. Check the device connection first. One job can record only one direct check, even when many rows match it. |
| `internet_connection` | Saved jobs or a history file meet the [stricter connectivity requirements](#check-for-a-shared-internet-connection-failure), including at least two distinct control times. Check the device and local network before reviewing individual proxies. |
| `passed` | All measured paths and the direct check passed. |
| `unstable` | The observations changed or disagree. Compare windows before attributing a cause. |
| `unknown` | Check `reason` and individual windows for incomplete records, insufficient coverage, conflicting summaries or missing, stale or contradictory direct checks. |

Within a job the diagnosis includes earlier windows even when their details were
omitted. A change of gateway status, failing service or affected path
prevents a single attribution. A successful last window cannot erase
earlier failures. When the evidence is mixed or incomplete,
`latest_finding` describes only the last timed window, when available.
An untimed gap leaves the overall cause unknown. A control must fit each
window it supports. The direct HTTP checks are GETs. In a history file,
a matching profile with a different method or custom headers cannot
establish a cause. In the diagnosis, `control_times` counts distinct
times supporting the finding. These checks cannot prove an IP ban, a filtering
policy or an outage across the wider internet.

#### Compare IPv4 and IPv6 proxy paths

In **Results → Local check failures**, select a saved job and choose
**Compare the whole job**. Under **Proxy hosts**, compare the number of
IPv4 and IPv6 proxies and read which group failed to connect. If the
checks have expired, use this as a record of what happened then.
When all services pass through one group, check connection logs for
the other group before attributing the failure to any one service.

To check recovery, select the later job, even if it has no failed rows.
Choose **Compare the whole job** and then **Compare connectivity across
saved jobs**. The report identifies the group that connected again if
the same proxies passed on both families. The section appears only
when there is evidence of a split or a recovery. Both views use saved
measurements and omit proxy addresses.

The same optional `endpoint_families` object is available in the Desktop
response and in `python -m proxy_workbench service-evidence --data ./data --batch`.
For example, `finding: asymmetry` with
`failed_family: 6` and `passed_family: 4` means every attempt through
each IPv6 proxy recorded a TCP connection failure. Every service passed
through each IPv4 proxy. The saved device DNS and TCP checks and the
direct GET of the first service also passed.

Read `ipv4_hosts`, `ipv6_hosts` and `latest_window_fresh` before using the
result. Check connection logs for the affected paths. The IP version
describes the proxy address. The results cannot tell which IP version
reached the service, identify the faulty component or prove that a
family is unavailable across the network. The overall `diagnosis` can
therefore remain `unknown`.

The comparison requires the whole queue and its successful control
within 60 seconds. It needs two or more distinct numeric proxy hosts per
family, one row per host, a common scheme and port, at least two service
hosts and at least two complete attempts per service. The spans from the
first to the last measurement start in each family must overlap. If
one family was checked entirely before the other, network conditions may
have changed between groups. Mixed outcomes, DNS or TLS errors, incomplete
rows and other gaps suppress the comparison.

`finding: recovery` identifies the `recovered_family` when the immediately
preceding comparable job showed asymmetry and the selected job passed
on the same addresses, scheme and port. The two jobs need separate
successful controls, the same profile revision and no overlapping checks.
An intervening incomplete job for that revision breaks the comparison.
This recovery describes those proxy paths only. It leaves the connection
loss episode counts unchanged. An absent object gives no family verdict.

#### Identify a gateway error when the direct check covered another service

For example, consider three services on different hosts. Each of three
distinct proxy hosts returns 200, 504 and 200 respectively on both
attempts. A saved direct GET of the first service returns 200 and both
device checks pass. In `service-evidence --data ./data --batch`, look for
`diagnosis.finding: gateway_response`, `target: 1` (service 2 in Desktop),
`status: 504` and `reason: target_control_missing`. The underlying window
still has `finding: target` and `cause: unknown`. No direct request to
service 2 was recorded. Review that service and gateway at the recorded
time. These replies cannot establish where the error originated.

A direct check must cover every row in the comparison. If it covers just
part of a long job, read `control_window.diagnosis` and, when available,
`control_history.diagnosis` for that period only. A missing attempt,
an unusable control or a second failing service prevents this finding.
In a merged history window all checks must agree on both service number
and HTTP status. `control_times` counts independent times of the first
service's control. Even repeated agreements cannot confirm the other
service directly, open a connection-loss incident or mark recovery.

#### Read the individual windows

Read each window's `finding` as a comparison of the saved attempts.
The separate `cause` requires corroboration. It stays `unknown` when the
direct check is missing, too late, ambiguous or inconsistent.

| Finding | What to check |
| --- | --- |
| `target` | All measured paths repeatedly received the same rejected 502, 503 or 504 on one target while the others passed. Only `cause: target` means the direct check saw that refusal too. |
| `multiple_targets` | Several targets had that pattern. Read the zero-based `failed_targets` and each target's `counts`. A status may differ between targets. Even if `corroborated_target: 0` appears, no other target had a direct check. |
| `single_address` | All targets failed to connect at one queue position. Every other position passed. With `cause: path` the first target also passed directly. Inspect `failed_item` using the same job ID and `--item` instead of `--batch`. |
| `shared_connection` | Every path failed to connect to every target. With `cause: device_network` the saved device checks also indicated a network problem without an HTTP reply. |
| `similar_interruptions` | Transfers stopped after similar byte counts on every measured path for each listed target. Other targets passed. The cause remains unknown. |
| `different_lengths` | Read errors recurred on every measured path for the listed targets, but the byte counts were too far apart to establish a common stopping point. |
| `unstable` | Attempts or paths disagree. These observations cannot distinguish intermittent connectivity from changes at the service. |
| `passed` | Every target passed on every measured path. |
| `unknown` | Read `reasons` for gaps, insufficient coverage or conflicting evidence. Authentication errors, tunnel refusals, read interruptions and client limits cannot establish a failed address. |

In `first_target_pairs`, counts refer to queue positions paired with **one**
saved control for the first URL. They do not count independent checks.
Only a consistent pairing for every row in the window can support a cause.
This comparison cannot locate a faulty component, establish a filtering
policy or prove a global outage.

Measurements are sorted by saved time. Each window runs from the first
remaining measurement through the next 60 seconds, inclusive. Offsets
are seconds from the first timed measurement. A comparison needs three
distinct endpoint hosts and two or more complete attempts per target
and row. Comparisons across services also need at least two targets on
separate hosts. A single target suffices to compare read positions across
paths. Scheme and port changes
add no hosts. Hostnames may share infrastructure. Above 4,096 endpoint
hosts in one window, `hosts_capped` marks a lower bound and the report
withholds `single_address`.

`total` counts all queue positions. `unavailable` includes `untimed`
positions without a usable observation time. These gaps have no window
and prevent isolating a single address. Invalid timed records make their
window inconclusive. The `findings` totals cover every window. The report
retains details for the most recent 20 and gives the number of earlier
windows in `omitted_windows`. With no timed records the window list is empty.

#### Compare interrupted downloads

Expand a time window in **Compare the whole job**. For a service with
interrupted reads on every row, Desktop shows the number of attempts,
the range of bytes received after HTTP 200 and the effective response
limit. In JSON, read `windows[].targets[].interruption`. Each target is
compared separately. Each row must have a complete series of at least two
verified HTTPS GETs with read errors strictly below the limit, as described
under [failed transfers](#interpret-failed-transfers). A success, a
timeout, an incomplete row or a client limit on that target prevents the
comparison. Counts of `repeated_interruption` in a batch count queue
positions with repeated errors. Read `interruption.finding` for agreement
on the number of bytes.

Across at least three distinct proxy hosts, `similar_interruptions` means
the difference between `max_bytes` and `min_bytes` is at most 1% of the
minimum rounded down, capped at 1,024 bytes (`tolerance_bytes`). For
example, six interrupted reads spanning 500–505 bytes qualify. If one
stopped at 506 bytes, the finding becomes `different_lengths`. This
tolerance applies only to the batch comparison. A single series and the
recovery timeline still require exact agreement.

For target 0, `direct_status` appears when the same saved direct HTTP
reply can be paired with every row. The `http_200` count in
`first_target_pairs`, for example, counts rows paired with a single
direct 200. If you approved a [body check](#check-your-own-endpoint-once-in-desktop),
the first target also shows the saved `direct_body` and, when comparable,
`direct_comparison`. The status alone cannot establish whether the direct
reader got past the interruption point. Even a direct
503 alongside interrupted 200 responses leaves `cause` unknown. The
pattern cannot identify a faulty address, filtering or a service outage.

### Pair a saved direct control

The Desktop history and all `service-evidence --data` modes automatically
use a matching direct control saved in the job database. No extra file
is required. Old jobs without a recorded control remain unconfirmed.

#### Check one selected service

For a service you own and are authorized to test, choose a recently
finished public job and a row with a complete series that failed on that
service. Use its position in the saved profile (`--service`, starting at 1)
and the original queue position (`--item`, also starting at 1). Supply the
exact saved URL, including the path. A mismatch stops the check before DNS.

**The first command exposes your direct IP.** It resolves the selected
host and `example.com`, checks TCP to `1.1.1.1:443` and sends one verified
HTTPS GET to the selected host. It reads the status only. It never follows
redirects, retries or contacts another profile service. The same
[destination and time limits as Desktop](#check-your-own-endpoint-once-in-desktop)
apply. Choose one direct check per job. A saved check prevents another
one, even for a different service.

```sh
python -m proxy_workbench service-evidence --data ./data --job-id job-0123456789abcdef --item 4 --service 2 --direct-service https://service.example/health --confirm-owner --confirm-direct
python -m proxy_workbench service-evidence --data ./data --job-id job-0123456789abcdef --batch
```

The first command returns `saved`, `service` and `http_status` (null when
there was no HTTP reply). The second reads the job offline. For service 2
look at `https_comparisons[1].direct_comparison`. For example, `shared`
with `stage: certificate_verification` means verification failed directly
and through every measured proxy for service 2. Keep verification enabled.
If another service also failed or the control did not cover all measurements,
the paired finding stays `unknown`. The proxy counts remain separate.

#### Confirm a service recovery

**Desktop** can check a service you own even if the new job has no
failed rows. Select the latest completed job for that profile revision,
then [compare it with earlier jobs](#did-the-service-recover-or-did-one-proxy-path-fail).

1. Look for a shared HTTP 5xx followed by successful checks on the same
   proxy paths. While those measurements are fresh and the job still has
   its direct check available, choose **Preview a direct recovery check**
   under the affected service. Comparing jobs and previewing are offline.
2. Verify the service number, URL and profile revision. Confirm ownership
   and separately authorize recovery checking. **The service sees your
   direct IP.** Choose **Check recovery directly once**. This uses the
   [same device probes and time limits](#check-your-own-endpoint-once-in-desktop)
   as a direct status check and sends at most one HTTPS GET without
   redirects, retries or body measurement.
3. Read the updated comparison. **Recovery confirmed** means the same
   paths and the direct check passed. A saved result alone cannot
   establish recovery. If only the direct check failed, the service
   entry shows that failure. You can reopen the comparison offline.

For the authenticated Desktop API, `POST /api/results/direct-control`
with `action: preview_recovery`, `job_id`, `item` (Desktop uses queue
position 1) and the explicit one-based `service`. Use `action: run_recovery`
with that same selection, the single-use `preview_token` and all three
booleans `owner`, `confirm` and `confirm_recovery` set to true. The
comparison's `recovery_ms` is a display time limit only. Desktop checks
the evidence again before sending and before saving the result.

**CLI**

When `--batch` shows `review.event` equal to `paths_recovered` for your
service, a shared HTTP 5xx was followed by successful checks on the same
paths. To check whether the service now answers directly as well, use
the **latest** completed job for that profile revision while the
measurements are fresh. Supply the exact URL, item and service number
from that job. Only do this for a service you own.

```sh
python -m proxy_workbench service-evidence --data ./data --job-id job-0123456789abcdef --item 1 --service 2 --direct-service https://service.example/health --confirm-owner --confirm-direct --confirm-recovery
python -m proxy_workbench service-evidence --data ./data --job-id job-0123456789abcdef --batch
```

The first command exposes your direct IP and uses the same DNS, TCP and
single HTTPS status check described above. It uses the job's one control
slot. The second command is offline. For service 2, look for
`https_comparisons[1].review.event` equal to `recovery`. A failed or
conflicting direct check cannot confirm recovery. A `control_recovery`
error means the selected service no longer meets these conditions.
Read the latest batch report before deciding whether to check again.

`--confirm-recovery` does not authorize a body download, an unrelated
service, a second control, or an ordinary successful job without a
preceding shared outage. Without the option, the usual requirement
for a failed item still applies.

#### Measure a direct response body once

After a public job finishes, choose a failed row for the **first service**
you own. In Desktop, follow [the preview steps below](#check-your-own-endpoint-once-in-desktop).
For the CLI, use the exact saved URL, job ID and one-based item. Run this
instead of other direct controls for that job. **This exposes your direct
IP outside the proxy.** The command resolves the target and `example.com`,
opens TCP to `1.1.1.1:443` and sends one verified HTTPS GET to the service.
Use both confirmations only if you own the service and authorize this
network traffic. The URL is visible in local command history.

```sh
python -m proxy_workbench service-evidence --data ./data --job-id job-0123456789abcdef --item 1 --direct-body https://service.example/download --confirm-owner --confirm-direct
python -m proxy_workbench service-evidence --data ./data --job-id job-0123456789abcdef --batch
```

The first command checks the URL against the saved first GET before DNS.
The [Desktop restrictions](#check-your-own-endpoint-once-in-desktop) apply,
including a unique public address, no redirects or retries, a complete
series with a failure, and completion before expiry and within 60 seconds
of measurement. An existing control blocks the request. The HTTPS request
has a five-second deadline. The body allowance is the smallest of 65,536
bytes, the profile limit and the target limit.

The first command returns `saved`, `http_status` and `direct_body`. A saved
result can be inconclusive. The second command reads the job offline.
Look in `service_review.windows[].controls[].direct_body` for the state,
`bytes` counted and `limit_bytes`. The checkpoint contains no response
content, URL, headers, IP address or raw error text.

| State | Meaning |
| --- | --- |
| `complete` | The HTTP 200 body matched its declared length or the chunked response reached its end below the limit. |
| `interrupted` | The read broke off before completion and below the limit. |
| `limit` | The reader filled its allowance without proof of completion. It never requests another chunk to test for overflow. |
| `unknown` | Examples include a timeout, an encoded response, an unframed close, or a status other than 200. Any counted bytes are insufficient to prove completion. |

For comparable interrupted reads, `direct_comparison` describes the current
window. For example, if one path stopped at 16,384 bytes, the others
finished longer responses and the direct GET completed 24,576 bytes,
`direct_read_further` supports `path_interruption`. If the direct GET
also stopped at 16,384 bytes, `direct_same_threshold` leaves the cause
unknown. Check service and gateway logs before changing that path.

`direct_also_interrupted` means direct reads also broke off outside the
shared [tolerance](#compare-interrupted-downloads). `direct_shorter` means
at least one completed direct read ended at or below the highest interruption.
`direct_unconfirmed` covers limits, uncertain reads and mixed evidence,
including a mix of status-only and body checks. When every proxy path
stopped, `interrupted_transfer` still describes those proxy attempts.
Matching sizes cannot prove that two responses contained identical data
or identify the cause of a failure.

#### Check your own endpoint once in Desktop

1. Open **Results → Local check failures** immediately after a public check.
   Choose the job, then **Check recovery** on the failed row. Choose
   the service for a status check and **Preview a direct check**, or use
   **Preview a direct body check** to compare response lengths on the first
   service. Both previews and the history work offline.
2. Check the selected target's exact URL and the profile revision. Continue only
   for a target you own and are authorized to test. **The check uses network
   traffic outside the proxy and exposes your direct IP.** It resolves the
   target and `example.com`, opens TCP to `1.1.1.1:443` and sends one direct
   HTTPS GET to the target. It follows no redirects and makes no retries.
3. For status only, tick the ownership confirmation and choose **Check directly once**.
   To measure the body, review the displayed byte limit, confirm ownership
   and separately authorize counting bytes. Choose **Measure directly once**.
   This uses the same single request. The counter stops at the smallest of
   the profile limit, the first target's limit and 65,536 bytes. The limit
   applies to counted body bytes. Network traffic can be higher. Desktop
   saves the counter and outcome locally without the content.
   Switching previews clears both confirmations and replaces the previous preview.
   A preview lasts at most 30 seconds. The check must **finish** within 60
   seconds of the original measurement and before its expiry. Closing the
   view after sending does not cancel the request.
4. Read the updated history. Desktop reports the direct HTTP status if available.
   For a body check, **Selected job · First target** shows the
   [state, count and limit](#measure-a-direct-response-body-once). A verified
   series of interrupted HTTP 200 reads on this row also shows the proxy
   byte range and the comparison with this job's direct read. The history
   API returns these details in `selected_read`. Nearby jobs in the same
   time window do not contribute to this comparison. Reopen **Check recovery**
   to read the saved result offline. Other eligible observations of this job
   and `service-evidence` use the same direct check. A second check for that
   job is refused, even if the first one measured only the status.

For a status check, authenticated `POST /api/results/direct-control`
accepts an optional one-based `service` in both `preview` and `run`.
Omitting it selects the first service. Use the same service, job and row
with the single-use preview token. Only the preview returns the exact URL.
Body actions always use service 1 and omit `service`.

Ordinary status and body checks require a complete series with a failure
for the selected target. The [recovery check](#confirm-a-service-recovery)
has separate eligibility and consent requirements. All three require
a unique GET without custom headers, a public HTTPS domain on port
443 and a simple path without credentials, query or fragment. IP literals,
internal names, suspicious paths and ambiguous destinations are refused.
DNS runs only after consent. It must return one distinct public address.
The connection uses that address and verifies TLS for the approved host.
If the selection, measurement or profile changes, open a fresh preview.
Desktop cannot take a replacement URL from the browser.

#### Capture a control during a long check

When a public job is still running, wait until the queue has saved a
few complete results. To check **your own authorized service** once
during that job, use `diagnose control` with its exact `--profile-id`,
revision, target configuration and check options. This **exposes your
direct IP**. The command performs the DNS and TCP checks described
below and one direct GET, even if the journal cannot pair the result.
For example, replace the profile ID and configuration in this command.

```sh
python -m proxy_workbench diagnose control --data ./data --config ./targets.json --profile-id my-service --profile-revision 1 --attempts 2 --no-fail-fast
```

With a named profile, a single matching running public job takes
precedence over a finished one. Its latest fresh completed row must
have a complete first service series and match the job, mode and
network. If two jobs match, the settings differ or no such row exists,
the live request cannot be attached. A diagnostic response alone does
not establish that a pairing was saved. **Do not repeat the control
for this job.** Two saved controls invalidate the pairing. Desktop's
own direct action remains available only after a check finishes.

After the job finishes, run the offline report.

```sh
python -m proxy_workbench service-evidence --data ./data --batch
```

Read `control_window.diagnosis` when only part of the queue had a valid
pair. This separate comparison covers all rows measured from 60 seconds
before the control **finished** through the time it **started**. For a live
control each row must also have finished recording before the control
started. A conflicting, invalid or late record inside the interval stays
in the comparison. Look at `rows`, `before` and `after` for the coverage.
`control_offset_s` is the control completion time relative to the first
measurement. A queue with untimed items or no valid pair cannot produce
this separate verdict. If the whole queue fits, use the usual `diagnosis`.

For example, a control starting at second 120 and ending at 125 can
support measurements at seconds 116, 117 and 118. It cannot explain
a failure at second 5 or a success at second 122. The three recent
measurements must still meet all [coverage requirements](#check-for-a-shared-internet-connection-failure)
to support a shared connectivity finding.

With several saved jobs, `control_history` compares the observed intervals
when at least one job has partial coverage. Its `partial_jobs` and
`windows[].rows` use the same one-based job numbering within that
history. Each job contributes once. Two independent control times are
still required to confirm a connection loss. Unpaired observations
between windows (`gap_before`) prevent mutual confirmation. Overlap with
an uncovered span gives `unpaired_observations`. Read
`control_history.diagnosis` for the selected interval only. Neither
interval report changes the whole-job `diagnosis` or `connectivity`.
The Desktop batch response includes the interval data, while the
Desktop headline continues to describe the entire job.

#### Record a control from the CLI

**Only if you want to send direct requests**, run the existing
`diagnose control` command just after a completed public check. It resolves
`example.com`, opens TCP to `1.1.1.1:443` and sends a direct GET to the first
URL you supply, without redirects. Use the same `--url` or `--config` and
the same check options as the original job. For example, for a job using
two attempts with early stopping disabled, substitute your own configuration
in the following command.

```sh
python -m proxy_workbench diagnose control --data ./data --config ./targets.json --attempts 2 --no-fail-fast
```

After a check, the local record belongs to the most recent matching job
among the 20 eligible jobs. If several recent profiles have identical settings, use
`--profile-id` to identify one. Use `--profile-revision` for revisions other
than 1. The first URL
must be unique in the profile and use GET without custom headers. A
device-only control cannot be matched. Repeating a control for the same
job makes the pairing ambiguous. A control must finish within 60 seconds
of the measurement, before its recorded expiry. A check with a different
mode, request profile or saved network ID cannot use the record. The
Workbench network ID identifies the request profile. It cannot detect a
change of Wi-Fi or prove that a physical route stayed the same.

The local checkpoint stores the original control times, outcomes, status
and fixed error codes with a digest tying them to the job and profile. It
adds no IP addresses, URLs, credentials, response bodies or raw errors.
The normal `diagnose control --json` output still names the probes. Keep
that output private.

If you already have the JSON output of a direct control for this measurement
and know its original Unix time in seconds, you can supply both with an
explicit job and item. A supplied pair overrides the automatic record for
that job alone.

```sh
python -m proxy_workbench service-evidence --data ./data --job-id job-0123456789abcdef --item 4 --control ./control.json --control-at 1765800000
```

Use the original `ControlVerdict.to_dict()` JSON. The same file checks as
for `--file` apply. As in version 2 history, the pair is assessed at its
later observation. A control over 60 seconds apart or taken after expiry
cannot corroborate the measurement. Omit both options if the time or
source is uncertain. File modification time and job completion time cannot
supply this evidence. A successful direct status alone cannot establish
that the direct client read the entire body.

### Follow one address through earlier jobs

Use `--recovery` with `--item` to follow one queue entry back through
the same read-only snapshot. Choose the most recent check you want to
include. If you omit `--job-id`, the latest eligible job is used.

```sh
python -m proxy_workbench service-evidence --data ./data --item 4 --recovery
python -m proxy_workbench service-evidence --data ./data --job-id job-0123456789abcdef --item 4 --recovery --controls ./controls.json
```

Position 4 identifies the address in the selected job only. In the last
20 eligible jobs, the command looks up that same endpoint and profile
revision in the selected job and earlier jobs. It compares records only
with the same saved network ID and access revision. The selected entry
must have a readable measurement. A duplicate endpoint in a matching job
makes the history ambiguous.

In this mode `total` counts matching queue entries across jobs. `sampled`
counts entries with usable observation times through the selected check.
`unavailable` includes entries without such times and unreadable or
mismatched entries. A timed gap appears as an empty array in `measurements`.
Each window's one-based `rows` point to that array. The window offsets
measure seconds from the earliest included check. Windows follow the
60-second grouping and overlap rules for [version 2](#review-incidents-and-recovery).

For each target, read the two timelines separately.

- **`observed`** tracks this address's checks. A complete series of at
  least two attempts can show a repeated read interruption, a connection
  failure or the same rejected HTTP 502, 503 or 504. A consistent device
  control failure is labelled `device_network`. A later complete, clean
  successful series can show recovery on this path. After a repeated
  interruption every successful read must also return 200 and exceed
  the earlier interruption point. Otherwise the window reports
  `read_progress_unconfirmed`. A successful read does not prove that the
  content stayed identical.
- **`service`** counts only gateway refusals and subsequent successes
  corroborated by their own direct controls. Without those controls,
  a successful check can close an observed episode while service recovery
  stays unconfirmed. A connection or device failure cannot start a service
  incident. One address cannot establish the scope of an outage.

Each `service.windows` entry includes a `cause`. A `target` finding requires
the same repeated refusal on the measured path and a matching direct reply.
A `path` finding means the direct request passed while connection attempts
through that address failed. A `device_network` finding requires a failed
device check with no contradictory HTTP reply. These observations cannot
identify a faulty component or prove a filtering policy. All other windows,
including successful checks, have `cause: unknown`. Read `finding` and
`reasons` alongside it.

An `incident` opens an episode. Further failure windows count as
`repeated` until a later `recovery`. A new episode then counts as a
`recurrence`. Mixed windows, conflicting evidence, client limits and
rate limits cannot establish recovery. In `episodes`, `first_failure_s`
is the offset of the first failure, `failure_span_s` the interval between
the first and last observed failures, and `time_to_recovery_s` the time
from the first failure to the first later qualifying success. A null
value means recovery was never observed. For failures at 0 and 120 seconds
and a success at 260 seconds, these intervals are 120 and 260 seconds.
Neither interval proves continuous downtime or current availability.

To pair multiple existing direct controls, use `--controls` with one
local JSON object keyed by original job ID. Each value has exactly
`control` (the original `ControlVerdict.to_dict()` object) and
`control_at` (its original Unix time in seconds). Supply one to 20
entries, each for this address in a matching job. Omit jobs with no
recorded control. The same file checks as for `--file` apply. Unknown
jobs or controls that cannot be matched to a readable measurement fail
with `history_unavailable`. To pair the selected job alone, use the
single `--control` and `--control-at` options above with an explicit
job ID. A stale or contradictory control cannot prove recovery.

### Compare recovery with other addresses

To find out whether failures followed one proxy path or affected other
addresses at the same time, add `--peers` to a saved recovery query.

```sh
python -m proxy_workbench service-evidence --data ./data --item 4 --recovery --peers
```

As above, use `--job-id` to end the history at a particular check. The
command finds the same address even if its queue position changed. It
reads the matching [batch window](#compare-the-whole-saved-job) in each
job, including windows omitted from the batch detail list. This can take
longer than reading one address. All comparisons use one read-only SQLite
snapshot and only the jobs' own saved direct checks. Omit `--batch`,
`--controls`, `--control` and `--control-at`. No new probes run.

Look at `peers.windows[].events` and the separate counts and episodes
in `peers.causes`. Each confirmed failure requires at least three distinct
proxy hosts, two distinct service hosts, two complete attempts per target
on each path and a consistent direct check for the first URL.

| Cause | What the comparison established |
| --- | --- |
| `target` | All measured paths repeatedly received the same rejected 502, 503 or 504 on the first URL. The direct reply agreed and the other targets passed. |
| `device_network` | All paths failed to connect to every target. The device control also indicated a network problem without an HTTP reply. |
| `path` | Only the selected address failed to connect to every target. The other addresses and direct check passed. A failure confined to a different address yields `other_address` in the comparison. |

Each cause has its own `incident`, `repeated`, `recovery` and `recurrence`
events. Only a later clean window across every measured address and
target with a successful direct check closes open episodes. For example,
a network failure after a service refusal can open a network episode.
It cannot establish that the service recovered. A subsequent clean window
can close both episodes. The offsets and durations use the selected
address's measurement times, as in the other recovery timelines.

Each one-based entry in `peers.windows[].rows` points to the same position
in `measurements` and `peers.comparisons`. Read the comparison's `finding`
for the batch pattern and `signal` for evidence about this address.
`first_target_pairs` counts rows paired with a single control. A missing,
stale or conflicting control cannot confirm a cause or recovery. A job
with untimed entries also cannot establish an event. Overlapping windows
and direct checks stay together. If the combined observations span more
than 60 seconds, `extended_window` prevents an event. These comparisons
cannot identify a faulty component, prove a global outage or establish
whether the device changed networks.

### Check for a shared internet connection failure

If every service failed, first check whether the device could connect
directly. These commands work offline on saved data.

```sh
python -m proxy_workbench service-evidence --data ./data --batch
python -m proxy_workbench service-evidence --data ./data --item 4 --recovery --peers
python -m proxy_workbench service-evidence --file ./history.json
```

For [whole jobs](#check-whether-connectivity-returned) read `connectivity.windows`.
For one address read `peers.connectivity.windows`. For a [version 2
file](#review-incidents-and-recovery) read `connectivity.windows`.
Each entry uses the row numbers and time offsets of the corresponding
peer window or file comparison.

| `finding` | How to interpret it |
| --- | --- |
| `internet_connection` | Repeated failures on all measured paths suggest a shared connection problem. Check the device's network connection before removing addresses. |
| `dns_failure` | In a batch or history file, DNS failed while direct TCP by IP worked. These windows do not count as internet connection failures. |
| `target` | A service returned the same gateway error directly and through every measured address. Check the target number in the comparison. |
| `gateway_response` | A saved job recorded a consistent gateway response on a later service. The direct check covered the first service. Read `target` and `status` in the history window, also available for directly confirmed `target` findings in batch history. |
| `path` | The failure was confined to one proxy path while the direct check and other paths passed. Review that address separately. |
| `passed` | Every measured path and the direct check passed. |
| `unknown` | Evidence is sparse or conflicts. Check `reasons` and the original comparison. |

The broader `device_network` signal can result from a single failed
device check. The stricter `internet_connection` finding requires all of
the following observations.

- Within each 60-second comparison, at least three distinct proxy hosts
  failed to reach every target on at least two distinct service hosts.
  Each target must use a separate host. Every planned attempt must be
  present, with at least two attempts per target and address.
- Both the device's DNS lookup and its direct TCP connection failed.
  The direct HTTP check of the first URL and any additional HTTP checks
  also failed to establish a connection. A missing direct GET, a response,
  a reset, a TLS error or a partial read cannot establish this finding.
- At least two distinct control times support the result. A control
  paired with many addresses counts once in `control_times`. The count
  alone does not establish that the controls were usable. A file
  comparison already requires two times in the same window. Two adjacent
  local job windows can also confirm each other when both qualify and
  their first selected measurements are at most 120 seconds apart.
  A lone observation remains `unknown` with `insufficient_control_times`.
  Adding a later job can therefore confirm an earlier observation.

The `event` field and `episodes` here track internet connection failures
only. A later `passed` window marks `recovery`. A service refusal, a
single working address or a missing control leaves the episode open.
For example, after a failure at offset 0, a target error at 90 and a
clean window at 180, `time_to_recovery_s` is 180. This measures the time
until observed recovery. Connectivity may have returned earlier.

Use one network and profile per history. If supplied, the network ID
must agree across the file. Different hostnames can share infrastructure.
These observations cannot identify a faulty component, determine a
filtering policy or establish that the wider internet was unavailable.
They never trigger retries or change the address selection.

## Interpret failed transfers

Each service entry in `measurements` has a `transfer` object. Read its
`finding` alongside the original attempt counts, `control` and
`attribution`. This field describes one target within one measurement.

| Finding | Evidence |
| --- | --- |
| `repeated_interruption` | At least two numbered attempts in a complete series. Every HTTPS GET reached an accepted 200, then recorded a read interruption at exactly the same positive `received_bytes` below `limit_bytes`. |
| `client_limit` | The engine recorded `BODY_TOO_LARGE` at the effective response ceiling (`reason: body_limit`) or explicitly marked a smaller run allowance (`reason: run_budget`). A full buffer can also mean the reader could not establish EOF within its allowance. |
| `service_response` | The same rejected 502, 503 or 504 was corroborated on the direct path under the independent control rules below. A gateway serving that URL may have sent the reply. |
| `unknown` | The series is incomplete, inconsistent or lacks evidence for these findings. Timeouts, content differences, a byte count alone and a failed CONNECT cannot establish a repeated interruption. |

For local Workbench observations, `verification: engine_policy` means the
saved HTTPS response used the checker's certificate and hostname verification
policy. The journal contains no certificate chain for independent revalidation.
For imported evidence every attempt must explicitly record
`"tls_verified": true` to report an interruption (`verification: recorded`).
The profile must supply `max_bytes`. A smaller target `max_body_bytes` takes
precedence. Byte counts are the body bytes delivered to the reader, which may
be decoded. An interruption describes the observed read errors. It cannot
locate their cause or establish service failure. If the run stopped before
saving an attempt, there is no evidence of where its reader stopped.

## Review a local file

Run the command from the repository root with an existing diagnostic bundle or an evidence file containing one original profile and its measurements.

```sh
python -m proxy_workbench service-evidence --file ./data/diagnostics/bundle.json
python -m proxy_workbench service-evidence --file ./evidence.json
```

The JSON output gives the total row count, the number sampled and a `measurements` array. Each entry is an array of service reports for that row, in target index order. Two measurements of the same address stay separate. No input text, addresses, service names or timestamps are copied to the report.

**Diagnostic bundle.** The command reads the sampled `rows.items` from a version 1 Workbench bundle, including older attempts identified only by service number. A measurement without attempts or identifiable services produces an empty array. The bundle records work performed. It lacks the original attempt budget and an independent timestamp for a direct control. Counts are available, `planned` is null, `complete` is false and attribution stays unknown. The file creation time cannot establish when a control ran.

**Paired evidence.** Use this version 1 envelope when you have the original profile and one result. These synthetic failures show the shape without including credentials.

```json
{
  "version": 1,
  "config": {"attempts": 2, "targets": [{"url": "https://service.invalid/health"}]},
  "row": {
    "checked_at": 1765800000,
    "samples": [
      {"target": 0, "attempt": 1, "ok": false, "status": 503},
      {"target": 0, "attempt": 2, "ok": false, "status": 503}
    ]
  }
}
```

This example reports `http_503` twice with unknown attribution. Use the actual profile configuration as `config` and the saved result payload with its original `samples` as `row`. When present, `row.probe_targets` must match the profile URLs in order and its attempt counts must agree with the samples. A summary containing only final statuses cannot replace the samples.

If an independent control was already saved, include two additional top-level fields together. Set `control` to the JSON object from the existing control diagnostic (`ControlVerdict.to_dict()`) and `control_at` to its original Unix timestamp in seconds. Omit both when the time or origin is uncertain. Only an exact URL match can corroborate a response. The command evaluates freshness against the current clock. An input file cannot set the review time. It cannot prove the authenticity of supplied evidence.

Use one local UTF-8 JSON file up to 2 MiB. The command rejects final symlinks, duplicate keys, nonfinite numbers and invalid record shapes. It accepts up to 25 sampled measurements, 20 services per measurement and 100 planned attempts per service. The extra confirmation round can appear in the saved data. Exit 0 means analysis completed, including an inconclusive finding. Exit 2 reports a fixed argument, file or evidence error on standard error.

## Review incidents and recovery

Use the same `service-evidence --file` command with a version 2 history
to compare 1–25 measurements from **one unchanged profile**. Keep the
original `config` once. Each item in `history` contains a version 1
`row` and, if already available, its own `control` and `control_at`.
For example, the following file has no independent controls.

```json
{
  "version": 2,
  "config": {"attempts": 2, "targets": [{"url": "https://service.invalid/health"}]},
  "history": [
    {"row": {"checked_at": 1765800000, "samples": [
      {"target": 0, "attempt": 1, "ok": false, "status": 503},
      {"target": 0, "attempt": 2, "ok": false, "status": 503}
    ]}},
    {"row": {"checked_at": 1765800120, "samples": [
      {"target": 0, "attempt": 1, "ok": true, "status": 200},
      {"target": 0, "attempt": 2, "ok": true, "status": 200}
    ]}}
  ]
}
```

The two windows report `unknown` with `control_missing` in `reasons`.
The original 503 and successful attempts remain visible in `measurements`.
No incident or recovery is confirmed. Never copy a control from another
measurement or use the bundle creation time.

**Historical scope.** Version 2 evaluates each pair at the later of
the two original timestamps. A gap over 60 seconds or a measurement
already expired at that point makes the control stale. Future timestamps
are rejected. These findings describe past observations only.

Read `targets` by zero-based target index. Each target has a chronological
list of `windows`. The one-based `rows` refer to input positions in
`history` and the matching entries in `measurements`. Each window starts at
the earliest remaining measurement or contemporaneous control and includes
the next 60 seconds. A pair that straddles the boundary extends the window
through its later observation. Overlapping pairs stay together.

| Window finding | Interpretation |
| --- | --- |
| `http_502`, `http_503`, `http_504` | All series in the window independently meet the repeated refusal and direct control requirements below for the same status. |
| `passed` | Complete successful series and a matching successful direct response, with accepted HTTP statuses and consistent saved summaries. |
| `connection` | Connection failures while the direct check succeeded. The failing component is unknown. |
| `device_network` | Connection failures coincided with a failed device check. Both device probes must be recorded. The HTTP probe can be absent if the control budget ended there. |
| `rate_limit` | Corroborated 429. Rate limits remain separate from service incidents. |
| `unstable` | Mixed attempts or differing confirmed findings in the same window. |
| `unknown` | Insufficient or conflicting evidence. Check `reasons` for incomplete attempts, missing or stale controls, or discrepancies. |

The first confirmed gateway refusal starts an `incident`. Further confirmed
gateway refusals count as `repeated` until a later `passed` window records
`recovery`. Only then can another refusal start a `recurrence`. The
`incidents` count includes recurrences. The `recoveries` count includes only
observed recoveries. A gap, a rate limit or a network failure changes
neither count. This history cannot establish uninterrupted downtime,
current availability or a global outage.

### Distinguish DNS failures from connection loss

In Desktop, open **Results**, open the local failures report, select the
saved job and compare the entire job. Choose **Compare connectivity across
saved jobs**. When direct TCP by IP worked but all required DNS checks
failed, Desktop shows a DNS finding separately from connection loss.
An expiry warning marks historical evidence. Run fresh checks before
acting on it. Reading this comparison makes no new network requests.

Read your saved Workbench checks directly from the directory containing
`proxies.sqlite3`. The command runs offline. It needs no export or DNS Lab
report. Add `--job-id job-0123456789abcdef` to select an earlier check.

```sh
python -m proxy_workbench service-evidence --data ./data --batch
```

Look for `diagnosis.finding` equal to `dns_failure` and
`diagnosis.reason` equal to `dns_failed_tcp_passed`. For example, two
complete checks at offsets 0 and 20 seconds with matching
[saved direct controls](#pair-a-saved-direct-control) at 5 and 25 seconds
can confirm this finding. The two jobs must use the same profile revision,
network ID and mode. Each queue must meet the coverage requirements below.
Both checks and their controls must fit **one 60-second window**. A single
job, even with many addresses, has only one control and leaves the diagnosis
`unknown` with `insufficient_control_times`. A partial queue can contribute
only to the separate [control history](#capture-a-control-during-a-long-check).
An anonymous DNS Lab comparison cannot replace a job's own direct GET.

Check `diagnosis.latest_window_fresh` before treating a finding as current.
It is true only when every row and paired control in the selected comparison
window is at most 60 seconds old at review time and no row has expired.
A missing control makes it false. An old window can still explain a past
failure if its controls were valid at the time. For a version 2 file, run
`python -m proxy_workbench service-evidence --file ./history.json`. Its
freshness flag covers the last chronological window.

Read `connectivity.windows` in order. A broad `device_network` comparison
becomes `dns_failure` with reason `dns_failed_tcp_passed` when all these
conditions hold in the same window.

- The [comparison requirements](#compare-failures-across-addresses-and-targets)
  hold, including three distinct endpoint hosts, at least two control times
  and complete attempts. Each service uses a distinct hostname. A numeric
  service address cannot confirm a lookup failure.
- Every device control records `DEVICE_DNS_FAILURE` on its lookup and
  succeeds on its TCP connection to an IP address.
- The direct GET for the first service, all other saved direct GETs and
  every attempt through each address recorded `DNS_ERROR` or `DNS_TIMEOUT`. The
  checks use GET without custom headers. A missing direct GET, a TCP
  timeout, a reply or conflicting evidence leaves the cause unknown.

For example, consecutive windows of `dns_failure`, `internet_connection`
and `passed` show that the TCP control first worked, then failed along
with DNS, then all checks passed. The overall diagnosis is `unstable`
with `latest_finding` set to `passed`. Only the second window opens a
connection-loss episode. DNS errors alone cannot identify which lookup
or resolver failed, prove filtering or establish that a service was down.

### Compare failures across addresses and targets

In the version 2 output, read `comparisons` for one summary per historical
window. Each summary gives the input `rows`, counts of distinct
`endpoint_hosts` and `target_hosts`, a `finding` and its `reasons`.
The period from `start_offset_s` to `end_offset_s` covers the observations,
including contemporaneous controls, relative to the first observation
in the history. Absolute timestamps and addresses stay out of the report.
The per-target incidents and recoveries above use their original criteria.
For a stricter reading of repeated device failures, see [shared internet
connection failures](#check-for-a-shared-internet-connection-failure).

| Finding | Evidence in this window |
| --- | --- |
| `device_network` | All addresses failed to connect to every target. Every paired control recorded a device check failure and no HTTP reply. This suggests a shared connectivity problem. |
| `target` | One service (zero-based `target`) consistently returned the same rejected 502, 503 or 504 across all addresses and on the direct path. The other targets passed in each measurement. The status appears in `reasons`. |
| `single_address` | All targets failed to connect through one host. The other hosts passed every target and a common direct check passed. Use the one-based `failed_rows` to locate the affected measurements in the input. |
| `passed` | All targets passed through all saved addresses and a common direct check passed. |
| `unknown` | The sample was too small, incomplete, conflicting or missing a suitable control. Read `reasons` and the individual `measurements` before drawing conclusions. |

For example, if `rows` is `[4, 5, 6]` and `single_address` lists
`failed_rows: [5]`, the failure was confined to the path used by the fifth
measurement in that window. This cannot identify the faulty component.

The comparison requires at least three distinct endpoint hosts in
`row.proxy`, two distinct target hosts, two complete attempts per target
in every row and paired controls with at least two distinct recording
times. Use the saved credential-free endpoint, such as
`http://192.0.2.1:8080`. Changing scheme or port adds no host. Names
are compared locally and may share infrastructure. Missing or unusable
hosts yield `unidentified_host`. The example above with a single target
cannot establish scope. Overlapping pairs spanning more than 60 seconds
yield `extended_window`. Authentication errors, tunnel refusals, exhausted
budgets and timeouts while reading a response cannot establish a shared
connectivity failure. These comparisons describe only the supplied history.

## Review a single series in Python

`assess_series` is an additional offline analysis for one target within one saved measurement. It leaves the Results response format unchanged. Pass the original profile, the zero-based target index and the Unix timestamp of the assessment. If an independent control was already recorded, supply its `diagnostics.ControlVerdict` or `to_dict()` value and its original Unix timestamp.

```python
from proxy_workbench.target_health import assess_series

report = assess_series(saved_row, saved_profile, 0, now=review_time,
                       control=saved_control, control_at=control_time)
```

Omit both control arguments when unavailable. The caller must pair the original measurement and profile and establish the source and time of the control. The report contains a target number, counts and fixed codes. It omits URLs, proxy identifiers, control text and raw errors.

| Field | Interpretation |
| --- | --- |
| `planned`, `observed`, `counts` | Expected attempts, valid numbered attempts within that plan, and outcomes for those attempts. The offline report counts 502, 503 and 504 rejections separately as `http_502`, `http_503` and `http_504`. |
| `complete` | Every planned slot for this target has one valid transfer attempt. Duplicate, malformed, excess or unnumbered attempts for this target prevent a complete series. A preserved older result cannot supply a new measurement. |
| `finding` | `incomplete` for gaps, `mixed` for conflicting outcomes, `connection` for connection-stage failures, otherwise the shared outcome such as `passed`, `rate_limit` or `http_503`. |
| `control` | The matching probe's result, or a reason such as `missing`, `stale`, `invalid`, `incomplete` or `inconclusive`. A device control failure is reported separately as `device_network`. |
| `attribution` | `target` for a corroborated service response, `connection` for a complete series of path failures, otherwise `unknown`. A path failure alone does not identify a faulty proxy. |

A corroborated response requires at least two attempts in a complete series, all rejected with the same 429, 502, 503 or 504, and exactly one matching direct HTTP probe of the same URL with the same refusal. Both device probes must have passed. The measurement and control must each fall within the existing 60-second outage window at review time. Future observations and measurements at or beyond their recorded expiry cannot corroborate a response.

### Gateway examples

These examples assume two planned attempts and a fresh independent control with both device checks successful. Each row describes the two saved attempts for one URL.

| Saved attempts | Direct HTTP control | Finding | Attribution |
| --- | --- | --- | --- |
| Both rejected with `status: 502` | 502 | `http_502` | `target` |
| Both rejected with `status: 504` | 502 or 200 | `http_504` | `unknown` |
| One 502 and one 504 | 504 | `mixed` | `unknown` |
| Both CONNECT attempts refused with `proxy_status: 502` | 502 | `connection` | `connection` |
| Both accepted 504 under `"statuses": [200, 504]` and then failed the content check | 504 | `assertion` | `unknown` |

With no control the two rejected 502 responses still count, and attribution stays `unknown`. If an explicit status policy allows a response, that status alone cannot explain a failed check. Conflicts between the saved attempts and the matching target summary also prevent confirmation.

`target` means the same rejection was observed on the direct path to that URL. A gateway in front of the service can produce a 502 or 504 on both paths. These observations cannot identify the faulty component or establish a global outage. A 429 indicates a rate limit and a 503 indicates temporary unavailability in the observed requests.

## Compare saved DNS answers

Use this offline review for a domain you operate. Take the approved
addresses from your service configuration or another independent record
you trust. Keep that file separate from the resolver observations. Save
the report to a new file to retain the findings and their supporting counts.

```sh
python -m proxy_workbench service-evidence --file history.json --dns-approved owner.json > review.json
```

For example, save this as `owner.json`. Use the actual Unix seconds during
which you approved these exact answer sets. The end time is exclusive.
Give each network its own short local identifier. Include A, AAAA or both
for each network. The optional `cnames` array lists the expected aliases
in order from the original question to the final name. An empty array
requires a direct answer. Omitting it leaves the chain unchecked.

```json
{
  "version": 1,
  "name": "service.invalid",
  "valid_from": 1765800000,
  "valid_until": 1765803600,
  "networks": {
    "office": {"A": ["192.0.2.1"], "AAAA": ["2001:db8::1"], "cnames": ["edge.invalid"]},
    "guest": {"A": ["192.0.2.2"], "cnames": ["edge.invalid"]}
  }
}
```

Save the following example as `history.json`. For your own measurements,
use 1–25 entries in strictly increasing order of the original observation
time. For each family include the complete saved DNS JSON reply with
`Status`, `TC`, `Question` and any `Answer` records. Omit a family if the
reply was unavailable. Never fill a gap with an earlier cached observation
or a resolver's own IP address from a leak check.

```json
{
  "version": 1,
  "history": [
    {
      "checked_at": 1765800000,
      "network_id": "office",
      "A": {
        "Status": 0, "TC": false,
        "Question": [{"name": "service.invalid.", "type": 1}],
        "Answer": [
          {"name": "service.invalid.", "type": 5, "TTL": 20, "data": "edge.invalid."},
          {"name": "edge.invalid.", "type": 1, "TTL": 60, "data": "192.0.2.2"}
        ]
      },
      "AAAA": {
        "Status": 0, "TC": false,
        "Question": [{"name": "service.invalid.", "type": 28}],
        "Answer": [
          {"name": "service.invalid.", "type": 5, "TTL": 20, "data": "edge.invalid."},
          {"name": "edge.invalid.", "type": 28, "TTL": 60, "data": "2001:db8::1"}
        ]
      }
    }
  ]
}
```

Here A has one missing and one extra address. AAAA matches. The A reply
matches the guest view, so `possible_split_dns` is true. Check the network
label, split DNS configuration, CDN rotation and approval dates first.
`network_changed` records a label change only. Workbench cannot confirm
physical network changes, ownership or the source of the files.

- `match` and `different` compare complete positive answer sets per family.
  Order, duplicate addresses, case and trailing root dots do not matter.
  Check `cname` for a changed alias even if the addresses agree.
- `unknown` covers missing, empty, truncated, unrelated or ambiguous
  answers, unsupported records, invalid chains, negative responses and
  observations outside the approved time, network or family. Check
  `reason`. Use ASCII domain names, at most 16 aliases and 64 distinct
  addresses per family. An invalid approval or future time rejects the file.
- `ttl_s` is the minimum TTL across the chain and addresses. A second
  difference before the first TTL expires is `within_ttl`. At expiry or
  later it is `difference_after_ttl`. Neither proves independent lookups.
  A subsequent match gives `returned_to_match`. An unknown result or
  network change resets the comparison for that family. All findings
  describe the recorded time and say nothing about current cache contents.

### Compare a job with saved DNS replies

In Desktop, open **Results → Local check failures**, select the saved
job and choose **Compare DNS and HTTPS**. Use **Choose DNS history**
for the original history and **Choose approved records** for the
service owner's approval. Both files must be UTF-8 JSON, up to 2 MiB
each. Select **Compare saved data**. Desktop reads the two files in
memory on this device. It makes no new DNS or HTTPS checks. Changing
either file clears the result. Switching jobs clears both file choices.

A matching comparison shows the service number, DNS history rows and
the outcome of direct and proxy checks. A single failing path is
identified by its original queue position. A shared HTTP error for one
service while others passed points to the service or its gateway.
With incomplete evidence the panel lists the gaps and withholds advice.
If independent saved checks also show a recent connection loss or DNS
failure across all paths, the panel reports that separately. This
network observation comes from the saved jobs alone. When only one proxy
failed to connect to every service and all peers and the direct check
passed, its original queue number appears separately.

The authenticated Desktop endpoint is `POST /api/results/service-evidence`.
Send the complete `job_id` from the local job list, `dns_history` and
`dns_approved`. The latter two fields are the original JSON texts.
The endpoint accepts no file paths or URLs. Its response contains
`combined_diagnosis` with codes and numeric details and, when available,
a separate `network_finding` or `connection_failed_item`. In the CLI, read
`diagnosis.finding` and, for a single connection failure, `diagnosis.failed_item`.
The interface supplies the localized
explanation. The response omits identifiers, names, addresses, absolute
times and raw records.

For the same comparison in the CLI, supply both files with the saved batch.

```sh
python -m proxy_workbench service-evidence --data ./data --batch --job-id job-0123456789abcdef --dns-history history.json --dns-approved owner.json > combined.json
```

Use the [two file formats above](#compare-saved-dns-answers). In each
history entry retain the original `"job_id": "job-0123456789abcdef"`
alongside `checked_at` and `network_id`. Use the actual job ID from your
records. The DNS entry and the corresponding key in `owner.json` must
use the same `network_id` as the saved observations. Workbench uses the
request profile digest as this identifier. It cannot verify the physical
network or authenticate the files. If a link was never recorded, leave it
unconfirmed. A DNS history without job IDs still works for separate review.

Read `combined_diagnosis.summary` first. For example, if the approved A
and AAAA replies match and HTTP 500 occurred directly and through every
proxy while the other services passed, `finding` is `shared`. Check the
service and gateway logs for that interval. A certificate failure isolated
to one proxy path gives `path` and its queue position in `failed_item`.
Keep certificate verification enabled.

The combined finding requires all of the following.

- The approved name identifies exactly one HTTPS service in the saved
  profile. Its own direct check and the repeated proxy attempts give a
  consistent [HTTPS comparison](#compare-https-paths-for-each-service)
  or meet the [transfer criteria](#compare-saved-transfers-with-dns) below.
- Each DNS entry for that job falls between the first saved measurement
  and the end of its direct check, inclusive. Another job or an unlabelled
  entry in that interval makes the association uncertain.
- Both complete positive answer sets match the approved records on that
  network. Include the ordered `cnames` list if the replies contain aliases.
- At review time the service checks are still fresh within 60 seconds,
  both reply TTLs are still running and the approval has covered the
  entire interval since the first service measurement.

A missing reply, different answer, time gap, conflict or expiry gives
`unknown` with `reasons` and no combined recommendation. Use `dns_rows`
(one-based) to locate observations in `dns_review.history` and `target`
(zero-based) to locate the service in `https_comparisons`. The ordinary
batch and DNS findings keep their separate scopes. They cannot establish
which IP a connection used or why a DNS answer differed. The command
accepts original DNS history only for this comparison. It sends no
request and cannot be combined with direct-check options.

#### Compare saved transfers with DNS

Use the same files and command for an interrupted HTTPS download from
your own first service. Desktop shows the byte range and the number of
checks. In the CLI, look for `combined_diagnosis.stage` equal to `transfer`.
A `proxy_paths` finding means all proxy paths repeatedly stopped within
the same range. For `path`, only the path at `failed_item` in the selected
queue stopped repeatedly. All other paths completed longer responses.

The DNS comparison covers the selected job only. The read history uses
the existing [repeat criteria](#did-the-same-download-stop-at-the-same-byte-count-again)
across the entire sequence. It requires the same set of at least three
distinct proxy hosts, two or more attempts per service, other services
passing and at least two distinct direct check times. Every job must
also have a saved [direct body check](#measure-a-direct-response-body-once)
that completed with HTTP 200 beyond the **largest** interrupted read in
the sequence. The latest window must still be fresh.

For example, for twelve reads stopping at 500–505 bytes across two jobs,
a complete 700-byte direct response in each job supports the comparison.
One direct body of 505 bytes or a status alone leaves the finding
`unknown`. Read `transfer.min_bytes`, `max_bytes`, `tolerance_bytes`,
`limit_bytes` and, when available, `min_direct_bytes`. These counts may
still appear when DNS records disagree or the spread exceeds the tolerance.
They describe observed reads and cannot establish why a transfer stopped.

### Import a DNS Lab comparison

If you already saved a [DNS Lab comparison](dns-lab.md#compare-the-same-cases-over-four-transports),
pass its unmodified report and the exact original approved cases in their
original order. This also works for a completed run whose verdict was `fail`.

```sh
python -m proxy_workbench service-evidence --file comparison.json --dns-approved cases.json > lab-review.json
```

Each zero-based case reports matches, address differences and inconclusive
attempts by transport. A response code difference counts as inconclusive.
Workbench verifies the counts and case structure. The lab removes names,
addresses, TTLs and alias details, so the file cannot establish the domain
identity. The overall finding stays `unknown` with `anonymous_cases`.
Ordinary HTTP job history also lacks the answers needed for this comparison.

Both commands read local files only. They print no names, addresses,
network labels or absolute observation times. Exit 0 means the review
completed, including unknown results. Neither command diagnoses filtering,
attributes a difference to a proxy or changes routing.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
