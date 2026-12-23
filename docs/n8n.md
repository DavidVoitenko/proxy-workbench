# Local monitoring with n8n

`integrations/n8n` contains local monitoring, trigger and check nodes. The first two only read health and aggregate counters. **Proxy Workbench Checks** has separate opt-ins to start a check and to release fresh passing addresses from an approved private run. Credentials are excluded from output.

## Install the community nodes

Follow the [npm and offline installation guide](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.3/integrations/n8n/README.md#install) for `n8n-nodes-proxy-workbench` 0.5.0. Use the archive from the checkout if the registry version is unavailable. The package targets self-hosted n8n 1.x and Node.js 18.17 or later. The integration connects to the API over loopback. Keep both services in the same network namespace.

The source manifest keeps its private flag. A registry build uses a separate staging directory with only that flag removed. The four nodes, two credential definitions, license, examples and instructions must match the release checkout.

## Import a manual check workflow

Import [private-check.json](../integrations/n8n/examples/private-check.json) from a file and
save the workflow. It is inactive and contains no credentials. Configure three
**Proxy Workbench Jobs API** credentials for the same loopback API port, private
collection, approved profile and revision. Assign them to the three steps below.

1. **Check saved members** needs `collections.read`, `jobs.read` and
   `jobs.submit`. Review the limits and the saved profile's targets before
   enabling **Enable Checks**. The example requests two matches across at most
   ten members in thirty seconds.
2. **Read progress** needs only `jobs.read`. A five-second wait precedes each
   of at most twelve progress reads. Only created, queued or running jobs loop.
   The workflow stops polling on a pause, terminal failure or the poll limit.
   Stopping the workflow does not cancel the job.
3. **Read fresh results** needs `collections.read`, `jobs.read`, `read.results`
   and `read.results.detail`. Enable **Allow Private Addresses in Workflow
   Output** only for a trusted workflow. A successful job reaches this step,
   which returns at most two fresh matches.

Both switches start off. Run manually after configuration. The two read
steps receive `job_id` from the preceding item. The ID `manual-001` identifies
the first submission. Leave it unchanged for the same request and replace
it for a new one. There is no automatic resubmission.

## Find approved endpoints by country

Import [private-find.json](../integrations/n8n/examples/private-find.json)
and save it. The inactive example contains no credentials. Assign the same
three credential scopes described above. Review the saved targets and enable
the start and output switches separately. Change `find-001` for a new search.

1. In **Start Private Check**, leave **Private Find** on. **Countries** accepts
   comma-separated two-letter endpoint codes such as `DE,NL`. Blank allows
   all countries. A filter excludes unknown countries. Only manual and imported
   members qualify. The API can reuse fresh evidence and check more members
   until the goal or budget is reached. The example requests two matches.
2. **Run Progress** polls up to twelve times. The example reads addresses only
   after `succeeded`, `partial` or `timed_out`. A pause or poll limit ends
   the workflow without cancelling the job. For a later read supply its job ID.
3. Keep **Private Find** on in **Get List** or **Take One**. Enter the same
   countries as at submission. Order and case do not matter. A different
   filter or a different pinned collection, profile or revision fails closed.
   The node reads the active private collection and then the API's current
   `matches` snapshot. It never falls back to the raw measurement stream.

Use `missing > 0` to route a shortfall. `requested` is the job goal, `found`
counts fresh eligible addresses before the output limit, and `missing` is
their difference. Each item includes `proxy` with its original scheme and
explicit port, `country` (possibly null), `checked_at`, `valid_until` and
`reused`. A list may be empty. For example, when both matches are missing

```json
{"state":"partial","requested":2,"found":0,"missing":2,"as_of":1800000000,"count":0,"items":[]}
```

**Take One** returns the first item with the search summary. If empty it
raises `no_fresh_results` and includes the summary with **On Error → Continue**.
The API rechecks eligibility at read time. If the snapshot time falls
within the current millisecond but ahead of the local clock reading,
the node rechecks the clock once. It rejects future snapshots and excludes
addresses that expire before delivery. Reads do not reserve addresses.

The [native engine test](#run-the-examples-in-the-native-engine) runs the
installed search workflow against a temporary local API. Import in the n8n
editor remains unverified.

## Read-only tool for an AI Agent

**Proxy Workbench Run Status** is the sole node declared with
`usableAsTool: true`. Attach it as a tool in a compatible n8n installation.
Use a separate Jobs API credential limited to `jobs.read` on one collection,
and set **Pinned Job ID for Run Status Tool** to a known stored-only run.
Leaving it blank prevents the request. The model supplies no arguments.

One call reads the pinned run's progress and ETA and checks its collection,
profile, revision and `no_sources` flag. It returns state, phase, totals and ETA.
The tool omits identifiers, addresses, configuration and free-form text.
It cannot start a job or release results. Do not expose the manual workflow
as an agent tool.

## What it sends

| Operation | Request | Authentication |
| --- | --- | --- |
| Pool Health | `GET /v1/health` on `127.0.0.1` and the API port | None. The endpoint is anonymous |
| Check Publication Event | One local `GET /v1/health` per valid input item | None |
| Proxy Workbench Trigger | One local `GET /v1/health` per poll | None |
| Gateway Counters | `GET /status` on `127.0.0.1` and the gateway port | None, or a password stored as a **Proxy Workbench Gateway API** credential in n8n |
| Run Progress | `GET /v1/jobs/{id}?progress=true&eta=true` | Jobs API credential with `jobs.read` |
| Pause Run / Resume Run / Cancel Run | Read the private collection and job, submit one ID to `POST /v1/jobs/batch`, then read the job again | Dedicated scoped key with `collections.read`, `jobs.read` and `jobs.control` |
| Proxy Workbench Run Status | Same read with the job pinned in credentials | Separate scoped key with `jobs.read` |
| Start Private Check | `GET /v1/jobs?compact=true&limit=1`, `GET /v1/collections/{id}`, then `POST /v1/checks/run` | Jobs API credential with `jobs.read`, `collections.read` and `jobs.submit` |
| Take One / Get List | Read the collection, the job, its bounded `/results` stream and the job again | Jobs API credential with `collections.read`, `jobs.read`, `read.results` and `read.results.detail` |
| Take One / Get List with Private Find | Read the collection, then `GET /v1/jobs/{id}?matches=true` | Same four read permissions, including `collections.read` for the node's separate collection check |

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

With **Private Find** off, the node checks job read access and the active private collection before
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

## Pause, resume or cancel one private run

These actions are in **Proxy Workbench Checks**. Existing progress, start,
and results steps keep their settings and permissions. The AI tool can
only read its pinned job. No control action is enabled by default.

1. Use **Run Progress** to review the intended job. Copy its full `job_id`.
   Select a dedicated Jobs API credential with `collections.read`, `jobs.read`
   and `jobs.control` for the same private collection and exact profile
   revision. No result or submission permission is needed.
2. Select **Pause Run**, **Resume Run** or **Cancel Run**. Supply one input
   item. Enter **Pinned Run Job ID** as a literal in the node's settings.
   The workflow item cannot select another job. The node accepts only a
   stored-only `run` with `no_sources: true` and refuses CLI-owned work.
3. Give this command its own **Stable Request ID** and turn on **Allow This
   Action on the Pinned Run**. Keep n8n automatic retries off. A new pause
   after a resume needs a new request ID, even on the same job. Reusing the
   same ID from the same workflow and node for a different action or target
   causes an idempotency conflict.
4. For **Cancel Run** also select **Confirm Cancellation Cannot Be Resumed**.
   Completed observations remain saved. Cancellation ends that run.

Pause moves eligible work to `paused`. Resume returns a paused job to
`queued` with its existing scope and budget. The worker may start immediately
and contact the original profile targets. A terminal job cannot be resumed.
The node never submits a replacement job, retries a refused command, or
modifies the job's original scope.

The node uses the [batch control API](api.md) with exactly one ID. It checks
the individual outcome even on HTTP 200. The server persists a receipt,
including unchanged and refused operations. After success the node reads
the current job again. The outer `state` describes that fresh read.
`control.receipt_state` and `control.receipt_changed` describe the original
request. For example, a resume can report `queued` in the receipt and
`running` in the current state. A replay can also return an older receipt.

### Delays and refusals

**Run Progress** can show `pause_reason` (`paused_by_user` or
`heartbeat_timeout`). A saved target failure can carry `stop_reason`
(`RATE_LIMITED` or `TARGET_UNAVAILABLE`), a numeric `target_status`
and `next_attempt_at` in Unix seconds. A future target deadline blocks a
resume request locally with `service_wait`. Passing that deadline does not
make a terminal job resumable. If no deadline is present the node does not
guess one.

With **On Error → Continue**, a valid numeric HTTP `Retry-After` can appear
as `retry_after_s`, a delay in seconds. This describes the local API's
response. It is independent of the target deadline and the job's ETA.
Never use an absent delay as permission for an automatic retry.

| Code | Operator action |
| --- | --- |
| `control_disabled` | Review the fixed job and enable the action. Cancellation needs both confirmations. |
| `invalid_scope`, `job_unavailable`, `access_denied` | Check the selected private collection, pinned profile, job visibility and current key permissions. |
| `invalid_transition`, `control_refused` | Read progress again. The job state or its controlling worker may prevent the change. |
| `control_unavailable` | Use a Workbench service supporting the batch endpoint. No alternate command is sent. |
| `control_unknown` | The request may have committed. Inspect Run Progress. Keep the same request ID for any operator-approved replay of the exact command. |

Offline tests exercise pause, resume, cancellation and repeated requests
against a temporary local API with no worker. Execution inside n8n remains
unverified.

## Read fresh results with Private Find off

1. Choose **Proxy Workbench Checks → Take One** or **Get List**. Supply
   one input item and the **Run Job ID** from a successful stored-only run.
   The job must have `no_sources: true`, state `succeeded` and at most 100
   queued members. Reading results never starts a job or downloads a list.
2. Select a dedicated read-only Jobs API credential with the four read
   permissions above, scoped to that private collection. The collection ID,
   profile ID and revision must match the run. Keep the port and credential
   under the workflow owner's control.
3. Enable **Allow Private Addresses in Workflow Output**. The switch is off
   by default and independent of **Enable Checks**. For **Get List**, set
   **Maximum Results** from 1 through 100 (default 10).

**Take One** returns the first eligible entry in completion order. For example:

```json
{"proxy":"http://192.0.2.3:8080","checked_at":1800000000,"valid_until":1800000600}
```

**Get List** returns one item with `count` and an `items` array of those
entries. An empty list is valid. **Take One** reports `no_fresh_results`
when nothing qualifies. Only newly measured passes with an explicit live
deadline qualify. Failed measurements, reused verdicts, unconfirmed results
and future timestamps are excluded. The deadline is evaluated when the
node returns the results. Repeated reads can return the same address.
There is no reservation or automatic rotation.

The node reads `GET /v1/jobs/{id}/results?wait_s=0&limit=101` once. The
extra slot detects overflow. It validates all frames against the requested
job and its checked count, then checks the job binding and authorization
again before releasing any address. A missing member can shorten the
stream and cause `incomplete_results`. A malformed tail fails even **Take
One**. There is no fallback to the gateway publication or retry on refusal.

Keep the workflow and execution history private. Addresses can identify
private infrastructure. Revocation prevents new reads and cannot retract
items already delivered to n8n.

## Status over HTTP for Make and Zapier

Use a status-only workflow. The request below works from a trusted process
sharing Workbench's loopback interface. In a cloud workflow, `127.0.0.1`
belongs to the remote worker. Keep the API on loopback. Do not publish it
or pass its keys to a cloud workflow.

- **Make**. If an approved local HTTP runner is already available in the
  same network namespace, configure one GET to
  `http://127.0.0.1:8765/v1/health` using the actual local API port.
  Leave the body and authorization empty. Parse JSON and retain only
  `state` and `available` locally. Branch on HTTP 200, `state == "ok"`
  and `available < 5`. Treat a failed read as unknown.
- **Zapier**. For a cloud-only Zap, use a status snapshot that your
  organization already shares through an approved HTTPS service. For
  example, a local operator can generate the aggregate
  [home metrics JSON](home-metrics.md). In the HTTP GET step use only the
  approved snapshot URL. Check `generated_at` against your freshness
  limit, then branch on `state` and numeric `available`. The snapshot uses
  `healthy`, `stale`, `corrupt` and `unpublished`. A null count means
  unknown. This recipe also works for a cloud-only Make scenario.

For either cloud service, configure **HTTP → Make a request** in Make or
**Webhooks by Zapier → GET** in Zapier with these fields. Replace the
reserved example URL only with an already approved aggregate snapshot.

| Field | Value |
| --- | --- |
| Method | `GET` |
| URL | `https://metrics.example.invalid/workbench/health.json` |
| Header | `Accept: application/json` |
| Authentication, query, body | None |
| Response | Parse JSON on HTTP 200 |
| Filter | `schema == 1`, age from `generated_at` between 0 and 300 seconds, state `healthy` or `stale`, numeric `0 <= available < 5` |

Use a five-minute freshness window only if the snapshot updates at least
that often. Send stale publications to a separate warning branch if age
matters. Ignore missing counts and failed requests. Never map a Jobs API
response, address list or credential into these modules.

Without a trusted local runner or a separately approved snapshot, leave
the cloud step disabled. The package supplies no cloud relay. These are
configuration examples, untested against the hosted services.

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

Reads require HTTP 200 and submissions require 202. JSON responses need a declared `Content-Length`. The finite result stream uses `text/event-stream` and can end on connection close. Both are capped at 256 KiB. Health and gateway operations only copy the following fields. Numeric counters must be non-negative safe integers.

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
| `invalid_countries` | Enter comma-separated two-letter codes, excluding ZZ, or leave the filter blank |
| `results_disabled`, `run_not_succeeded` | Private output is disabled or the job has not completed successfully |
| `incomplete_results`, `no_fresh_results` | The run exceeds the bound, the stream is incomplete or there is no eligible entry to take |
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

## Run the examples in the native engine

The optional [runtime tests](../tests/native/test_n8n_runtime152.py) install the
Workbench archive offline and load its manifest with n8n's
`PackageDirectoryLoader`. Each packaged JSON file is imported into
`Workflow` with a temporary ID, three test credentials and both switches
enabled. `WorkflowExecute` runs the graph in manual mode, including the
built-in Manual Trigger, Wait and If nodes and the original expressions.

Both runs read `queued`, follow the polling loop and read `succeeded`.
The first example returns two fresh synthetic results. Private Find returns
one German match and `missing: 1`. The test host provides an in-memory
credential store and a temporary loopback Workbench API. It records
synthetic observations after the first poll. No worker contacts a proxy
or collects sources. The tests do not cover the editor, CLI import, active
workflow persistence or AI Agent discovery.

Use a disposable directory for this test runtime. The preparation step
below downloads the selected npm packages and checks the built-in nodes
archive before extracting the modules needed by these workflows. It runs
no install scripts. Run it from the checkout root with Node.js, npm, tar
and OpenSSL available. The final Python command can be repeated offline
with the same directory. Without `WORKBENCH_N8N_MODULES` these tests skip.

```sh
runtime="$(mktemp -d)"
env -i HOME="$runtime" PATH="$PATH" npm_config_ignore_scripts=true \
  npm_config_audit=false npm_config_fund=false npm_config_update_notifier=false \
  sh -eu <<'SETUP'
cd "$HOME"
echo '{"name":"isolated-workflow","private":true}' > package.json
npm install --legacy-peer-deps --omit=optional --save-exact \
  n8n-core@1.93.0 n8n-workflow@1.92.0 reflect-metadata@0.2.2 \
  zod-to-json-schema@3.24.1 basic-auth@2.0.1 isbot@3.6.13 \
  jsonwebtoken@9.0.2 lodash@4.17.21 luxon@3.4.4 moment-timezone@0.5.37 \
  sanitize-html@2.12.1 tmp-promise@3.0.3 uuid@10.0.0
npm pack --silent n8n-nodes-base@1.93.1
archive=n8n-nodes-base-1.93.1.tgz
test "$(openssl dgst -sha512 -binary "$archive" | openssl base64 -A)" = \
  '6ZLk4sGI/+e8ywsDSUJng9cEyCSiPBXmwOAyC/qXToZesFeGU7Z5TBnHTq1cnk6m7PHe1293Qcx/CdD2v0ssjg=='
mkdir node_modules/n8n-nodes-base
tar -xzf "$archive" -C node_modules/n8n-nodes-base --strip-components=1 \
  package/package.json package/dist/utils package/dist/nodes/If \
  package/dist/nodes/ManualTrigger package/dist/nodes/Wait \
  package/dist/nodes/Form package/dist/nodes/Webhook
SETUP
WORKBENCH_N8N_MODULES="$runtime/node_modules" python -m unittest -v tests.native.test_n8n_runtime152
```

## Limitations

- `tests/proxies/export/test_n8n_node.py` calls `execute` and `poll` in Node.js with stand-in contexts and serves replies on `127.0.0.1`, including the real API and gateway handlers in a temporary directory. Without a `node` binary those tests are skipped.
- `tests/proxies/checks/test_n8n_package139.py` compares two offline npm archives, installs one in a temporary directory and checks its manifest, both example graphs, tool declaration and installed node calls against a local API. The separate native engine tests above exercise both installed examples.
- The credential has no test request, so saving it does not check the password.
- Checks supports combined `run` jobs only. Other job kinds do not provide this ETA.
- Counters above 2^53 − 1 are dropped because JavaScript numbers cannot represent them exactly.
- The request budget is shared by all workflows in one n8n process. In queue mode each worker has its own budget.
- Anyone who can edit workflows in this n8n instance can read these counters and use the stored gateway credential with this node.

Run the tests with:

```sh
python -m unittest tests.proxies.export.test_n8n_node tests.web.api.test_n8n_checks136 tests.proxies.checks.test_n8n_results138 tests.proxies.checks.test_n8n_package139
```
