# Local monitoring with n8n

`integrations/n8n` contains local monitoring, trigger and check nodes. The first two only read health and aggregate counters. **Proxy Workbench Checks** can also start a check of saved private members with explicit permission. No node returns proxy addresses or credentials.

Installation steps and supported versions are in [integrations/n8n/README.md](../integrations/n8n/README.md). The package targets n8n 1.x with `n8nNodesApiVersion: 1` and Node.js 18.17 or later.

## What it sends

| Operation | Request | Authentication |
| --- | --- | --- |
| Pool Health | `GET /v1/health` on `127.0.0.1` and the API port | None. The endpoint is anonymous |
| Check Publication Event | One local `GET /v1/health` per valid input item | None |
| Proxy Workbench Trigger | One local `GET /v1/health` per poll | None |
| Gateway Counters | `GET /status` on `127.0.0.1` and the gateway port | None, or a password stored as a **Proxy Workbench Gateway API** credential in n8n |
| Run Progress | `GET /v1/jobs/{id}?progress=true&eta=true` | Jobs API credential with `jobs.read` |
| Start Private Check | `GET /v1/jobs?compact=true&limit=1`, `GET /v1/collections/{id}`, then `POST /v1/checks/run` | Jobs API credential with `jobs.read`, `collections.read` and `jobs.submit` |

The host is fixed to `127.0.0.1`. Ports must be integers from 1 to 65535.
No URL, path, header or query is configurable. The trigger and event check
use a positive integer minimum, default 5. Neither reads gateway credentials.

Each request uses its own connection with a 3-second limit. Redirects are not followed. Proxy settings from the environment, including `HTTP_PROXY` with `NODE_USE_ENV_PROXY`, are not used, so the gateway password never goes to another program. The node also does not use n8n's generic HTTP helper.

## Check a private collection

1. Review the existing private collection and the exact saved profile revision
   in Workbench. A worker will contact the selected members and the services
   defined by that profile. Use only destinations you are authorized to test.
2. Create a dedicated **Proxy Workbench Jobs API** credential in n8n. Enter the
   fixed local API port, a key scoped to that collection with the permissions
   above, the collection ID, profile ID and revision. Keep keys out of workflow
   items. The node never inherits a gateway password or environment token.
   Only share this credential with workflows allowed to perform those actions.
3. Give **Proxy Workbench Checks** one input item. Choose **Start Private Check**,
   enable checks explicitly and set **Stable Request ID** to a unique event
   identifier. Use 1–128 ASCII letters, digits, dots, underscores or hyphens,
   starting with a letter or digit. Keep it unchanged when inspecting an
   uncertain submission from the same workflow and node.
4. Choose **Maximum Members** (1–100, default 10), **Maximum Seconds** (1–120,
   default 30) and **Wanted Matches** (1 through the member limit, default 1).
   The job stops on reaching the goal. The node caps the request budget at
   four times the member limit or 100, whichever is smaller, and the byte
   budget at 4 MiB. It requests two workers, rate 2 and one worker per host.

The node checks job read access and the active private collection before
submission. It always sends `no_sources: true` and `reuse_fresh: false`.
It refuses an unsupported API without retrying or dropping the source
restriction. Keep n8n's own automatic retries off. The API's idempotency
key derives from the workflow, node and stable request ID. A changed
request under a used key can return `request_conflict`. Use a new ID only
for an intentional new run. HTTP 202 returns `job_id` and `state` and
confirms submission. A running Workbench worker is required for progress.

For observation, add a second **Proxy Workbench Checks** node in its default
**Run Progress** mode. Use the same collection and profile revision, a
read-only key with `jobs.read`, and the submitted `job_id` as **Run Job ID**.
One execution reads one snapshot. It never schedules a retry or resumes a job.
The result includes `phase`, `state`, `total`, `finished` and `unfinished`.
`eta.eta_goal_s` and `eta.eta_queue_s` estimate seconds to the goal and
queue completion. A null estimate has a reason such as `collecting` or
`insufficient_samples`. A zero estimate is distinct from an unknown one.
Counts reflect the API's committed progress. See [API job semantics](api.md).

## Trigger when the pool drops

Choose **Proxy Workbench Trigger**, set the API port, minimum and polling
schedule. A 30-second interval uses two of the shared 30 requests per minute.
The first low reading or a drop below the minimum emits an item such as

```json
{"event":"below","available":3,"minimum":5,"below":true}
```

An IF node can select `event` equal to `below` for alerts. Reaching the
minimum again emits `recovered`. Repeated readings on the same side of the
threshold stay quiet. A manual poll emits `sample` without changing the saved
state. The trigger remembers the port and last successful threshold state
in node-scoped workflow data. Missing or broken publications raise an error
and preserve that state. A verified empty publication counts as zero.
Polling can detect expired rows even without a new publication. Brief changes
between polls can be missed.

## Check a publication before acting on it

Connect a trusted local n8n Webhook receiving [export events](export-events.md)
to **Proxy Workbench → Check Publication Event**. Keep the Webhook's original
`headers` and `body` fields. The node validates the five numeric body fields
and compares `headers["idempotency-key"]` with the SHA-256 digest of the
active generation. Delayed events return `{"current":false,"firstSeen":false}`.
For a match the answer can look like

```json
{"current":true,"firstSeen":true,"available":3,"minimum":5,"below":true}
```

Branch on both `current` and `firstSeen` to handle a newly observed
publication. The live API supplies `available`. The earlier export count
can include rows that have since expired. A repeat of a matching event
returns `firstSeen: false` with a fresh count, even after a rollback to a
recent generation. The node remembers up to 64 distinct generation digests
in workflow static data. It also recognizes the previous single-digest
format. A batch that stops with an error saves no new digests. With
**Continue**, successful items count as processed. Manual previews do
not save receipts.

Protect the incoming Webhook separately. The public generation digest
identifies an event and cannot authenticate the sender. Webhook inputs can
remain in n8n's own execution history. Static data persistence depends on
successful active workflow executions. Overlapping calls in the same Node.js
process share receipts for the same workflow and node. A slow response for
a previous generation cannot replace a newer observation. Other worker
processes and downstream failures remain outside that protection. Use a
unique event key in the same transaction as the downstream change.

## What it returns

Reads require HTTP 200 and submissions require 202. Responses must be JSON objects with a declared `Content-Length` of at most 256 KiB. Health and gateway operations only copy the following fields. Numeric counters must be non-negative safe integers.

- Pool Health: `available`, plus `state` when it is `ok` or `error`.
- Gateway Counters: `available`, `proxies`, `resting`, `active`, `connections`, `failed`, `retries`.

The gateway's `/status` reply can list individual proxies. The node drops that list and every other field. The reply body, headers and credential never appear in output or error messages.

| Code | Meaning |
| --- | --- |
| `invalid_port` | The port setting is not an integer in range. No connection is made |
| `invalid_minimum` | Minimum Available must be a positive safe integer |
| `invalid_event` | The input lacks the expected event header or numeric body |
| `start_disabled`, `single_item_required` | Submission requires an explicit opt-in. Checks accepts one input item per execution |
| `invalid_scope`, `invalid_job` | Check the pinned collection, profile revision and run ID |
| `invalid_limits`, `invalid_request_id` | Review the numeric limits and stable ID |
| `incompatible_api`, `request_conflict` | API rejected the request, lacked the required contract or found a conflict. Inspect the job before retrying |
| `monitor_limit` | More than 30 requests in a rolling minute in this n8n process |
| `access_denied` | Status 401, 403 or 407, or the selected credential has an empty password |
| `service_limit` | Status 429 |
| `service_unavailable` | Any other non-200 status, including redirects |
| `response_limit` | Missing, zero or oversized `Content-Length` |
| `invalid_response` | Not a JSON object, or required fields are missing or invalid |
| `unavailable` | Connection refused, reset or timed out, or no verified active publication for the event check or trigger |

By default an error stops the workflow. With the node setting *On Error: Continue*, the item instead becomes `{"error": "<code>"}`, which an IF node can branch on.

## Limitations

- The nodes were tested outside n8n. `tests/test_n8n_node.py` calls `execute` and `poll` in Node.js with stand-in contexts and serves replies on `127.0.0.1`, including the real API and gateway handlers in a temporary directory. Without a `node` binary those tests are skipped.
- The credential has no test request, so saving it does not check the password.
- Checks supports combined `run` jobs only. Other job kinds do not provide this ETA.
- Counters above 2^53 − 1 are dropped because JavaScript numbers cannot represent them exactly.
- The request budget is shared by all workflows in one n8n process. In queue mode each worker has its own budget.
- Anyone who can edit workflows in this n8n instance can read these counters and use the stored gateway credential with this node.

Run the tests with:

```sh
python -m unittest tests.test_n8n_node tests.test_n8n_checks136
```
