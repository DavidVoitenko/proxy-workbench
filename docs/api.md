# Proxy Workbench 3.1.0 control API

Use the `/v1` URL printed by the GUI or `./run.sh serve`. Both default to
`http://127.0.0.1:8765/v1`. The [OpenAPI document](../proxy_workbench/openapi.json)
lists the operations and request fields.

Create a scoped key in **API Keys** and keep its secret in
`PROXY_WORKBENCH_KEY`. The legacy server token and gateway password cannot
submit jobs. The key must cover the selected collection.

| Action | Required permissions |
| --- | --- |
| Submit a job | `jobs.submit` |
| Read progress or job events | `jobs.read` |
| Pause, resume, cancel or retry | `jobs.control` |
| Stream individual results | `jobs.read`, `read.results` and `read.results.detail` |

## Choose a job

| POST route | What the worker does | Options |
| --- | --- | --- |
| `/v1/checks/run` | Read configured lists, then check the selected collection under one ID | Reuses fresh results by default. Set `reuse_fresh` to `false` to measure again. |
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
`run`. It pins the profile revision at submission and builds the check queue
after collection. Specify `profile_revision` to select a particular revision.
Use a unique `Idempotency-Key` for every new POST action. If a response is
lost, resend the identical request with its original key.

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

## Read progress and decide what to do next

Poll `GET /v1/jobs/{id}?progress=true`. On a run, `phase` moves from
`collect` to `check`. Read collection costs under `collect` and check costs
at the top level. `progress.finished` includes failures. Use `passed` for
successful endpoints and `found`, `requested` and `goal_met` for the search.
A `partial` job can meet its goal early. A `succeeded` job can exhaust the
queue with fewer matches than requested.

When available, `time_to_first_pass_s` and `time_to_n_s` measure active
check time to the first pass and the goal. A cached pass can give zero.
`sampled_at` is the Unix timestamp of a live progress sample.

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

## Stream committed measurements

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
cursors. If a cursor has expired (HTTP 409), refresh job state and replay
from the beginning, deduplicating by event ID.

With `history=true`, passing observations can include
`data.history.completed_intervals`. After three observed success-to-failure
intervals, look for `median_observed_uptime_s` and `suggested_recheck_at`
under `data.history`. The suggested Unix timestamp is half the median
interval after the check, capped at expiry. It changes no schedules or
validity periods.
