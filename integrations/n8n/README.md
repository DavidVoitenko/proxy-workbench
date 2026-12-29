# n8n-nodes-proxy-workbench

Run checks on your own proxy collection and use fresh results in self-hosted n8n. Monitor the local gateway, react to changes, or check a saved job's progress without exporting addresses.

[Download Proxy Workbench](https://github.com/DavidVoitenko/proxy-workbench/releases/latest) · [Setup guide](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.3/docs/n8n.md) · [Example workflows](https://github.com/DavidVoitenko/proxy-workbench/tree/v3.3.3/integrations/n8n/examples) · [Website](https://proxyworkbench.com/) · [Set up with the Telegram bot](https://t.me/ProxyWorkbenchBot) · [News in the Telegram channel](https://t.me/ProxyWorkbench)

This is a community integration for self-hosted n8n. It requires a separate Proxy Workbench instance on the same machine. It is not verified by n8n or available on n8n Cloud. Starting a check and reading results require separate opt-ins.

## Supported versions

| Component | Version |
| --- | --- |
| n8n | Community node API v1. Tested with the n8n 1.x components listed below. Older releases may lack the IF v2.2 node used by both examples. |
| Node.js | 18.17 or later, CommonJS |
| Proxy Workbench | Local API with `no_sources` and run ETA for Checks, `/v1/jobs/batch` for run controls, `/v1/health` for monitoring, `/status` on the local gateway |

This package uses the n8n runtime and has no separate build step or bundled dependencies. Both packaged examples ran in manual mode with n8n-core 1.93.0, n8n-workflow 1.92.0 and the built-in nodes from n8n-nodes-base 1.93.1 against a temporary local API. Editor import and AI Agent discovery remain unverified.

## Install

### 1. Install Proxy Workbench

Install [Proxy Workbench](https://github.com/DavidVoitenko/proxy-workbench/releases/latest) and check the matching SHA-256 before opening a file. Start its local API. Keep your API key in n8n's credentials storage.

The integration uses `127.0.0.1`. With Docker, both processes must share the same network namespace. A separate container has its own loopback address. Keep the control API private.

### 2. Install in self-hosted n8n (npm)

Check for version 0.5.0 with `npm view n8n-nodes-proxy-workbench@0.5.0 repository.url`. Expect the DavidVoitenko/proxy-workbench repository. If the version is missing, use the offline installation below.

If your instance permits community packages, open **Settings → Community nodes → Install**, enter `n8n-nodes-proxy-workbench` and review the package before confirming. Community nodes run with the privileges of your n8n instance.

For [manual installation](https://docs.n8n.io/integrations/community-nodes/installation-and-management/manual-installation/), use the account running n8n and restart n8n afterwards. Adjust the path if you use a custom data folder. In Docker, install in the persistent data directory used by the running instance.

```sh
mkdir -p ~/.n8n/nodes && cd ~/.n8n/nodes || exit 1
[ -f package.json ] || npm init -y
npm install --ignore-scripts n8n-nodes-proxy-workbench@0.5.0
```

### Alternative offline installation

The checkout keeps `private: true` to prevent accidental publication. You can build and install a local archive with npm.

```sh
cd integrations/n8n
npm pack --offline --ignore-scripts
```

Install the archive in the local community nodes directory for the account running n8n. Use your installation's actual data folder.

```sh
mkdir -p ~/.n8n/nodes && cd ~/.n8n/nodes || exit 1
[ -f package.json ] || npm init -y
npm install --offline --no-audit --no-fund --ignore-scripts /absolute/path/to/n8n-nodes-proxy-workbench-0.5.0.tgz
```

Restart n8n. The package provides **Proxy Workbench**, **Proxy Workbench Trigger**, **Proxy Workbench Checks** and **Proxy Workbench Run Status**.

Import `examples/private-check.json` from the package as a workflow. It has a manual trigger and contains no credentials. Save it before running.

1. **Allow the check to start:** In the **Check saved members** node, `allowRun` defaults to `false`. The check does not start until you explicitly allow it in the node.
2. **Execution history is not saved:** The example sets `saveDataErrorExecution` and `saveDataSuccessExecution` to `none`, and sets `saveManualExecutions` and `saveExecutionProgress` to `false`. As a result, finished runs do not appear in execution history.

Assign a collection-scoped Jobs API credential to each Workbench action. Use `collections.read`, `jobs.read` and `jobs.submit` for submission, `jobs.read` for progress, and the four read permissions below for results. Enable both opt-ins only after reviewing the workflow. Change `manual-001` before an intentional new check. The workflow waits five seconds between up to twelve progress reads. Only a successful run reaches the address output.

For a country search import `examples/private-find.json` with the same credential scopes and opt-ins. **Private Find** selects approved manual and imported members. Set **Countries** identically on submission and output (default example `DE,NL`, blank for all). Use a new stable ID for each new search. The final **Get List** reads `?matches=true` on success, partial completion or timeout. Check `missing` before using `items`. Switch to **Take One** for a single address. Saved evidence can qualify while fresh. If the local clock is a few milliseconds behind the API, the node waits once and checks the time again without requesting new data. It rejects a snapshot that is still in the future and drops results that expired during the wait.

If your instance supports community tools, use only **Proxy Workbench Run Status** with a separate `jobs.read` credential. Set **Pinned Job ID for Run Status Tool** to one stored-only run. The tool takes no model parameters. It reports counters and ETA, never addresses or job IDs. It cannot start jobs or choose a different collection.

Checks defaults to reading a known run. Bind the API port, scoped key, collection ID and approved profile revision in a dedicated Jobs API credential. Starting work requires an explicit switch and a stable request ID. The worker can generate real network traffic through the selected members.

## Operations

| Operation | Request | Output fields |
| --- | --- | --- |
| Pool Health | `GET http://127.0.0.1:<API port>/v1/health` | `state` (`ok` or `error`), `available` |
| Check Publication Event | Same health request for an export Webhook item | `current`, `firstSeen`, plus `available`, `minimum`, `below` for current events |
| Proxy Workbench Trigger | Same health request on a polling schedule | `event` (`below`, `recovered`, or manual `sample`), `available`, `minimum`, `below` |
| Gateway Counters | `GET http://127.0.0.1:<gateway port>/status` | `available`, and when present `proxies`, `resting`, `active`, `connections`, `failed`, `retries` |
| Start Private Check | Check job read permission and private collection, then `POST /v1/checks/run` | `job_id`, `state` |
| Run Progress | `GET /v1/jobs/{id}?progress=true&eta=true` | `job_id`, `state`, `phase`, `total`, `finished`, `unfinished`, `eta` |
| Pause Run / Resume Run / Cancel Run | Verify private collection and run, submit a single job to `POST /v1/jobs/batch`, refresh progress | Current progress plus `control.action`, `control.receipt_state`, `control.receipt_changed` |
| Take One / Get List | Read a completed private run and its committed measurements | Fresh passing addresses with measurement and expiry times. Requires a separate output opt-in |

Use a private workflow for results. The **Allow Private Addresses in Workflow Output** switch is off by default. Scope a separate read-only credential to one private collection with `collections.read`, `jobs.read`, `read.results` and `read.results.detail`. Addresses can appear in n8n execution history. Both actions make only local GET requests and omit all usernames and passwords.

For controls use a separate credential with `collections.read`, `jobs.read` and `jobs.control` for one private collection. Enter the fixed job ID, choose a new stable request ID for each distinct command and explicitly enable control. Cancellation has an additional confirmation. Resume can generate traffic within the original run's limits. A timeout can occur after the change. Inspect Run Progress before deciding whether to repeat the identical action with the original ID. The node never retries on its own. These actions have not been run in n8n.

Default ports are 8765 and 8899. If the gateway has a password, choose **Authentication: Gateway Password** and store it as a **Proxy Workbench Gateway API** credential in n8n. It is sent only as `Proxy-Authorization` to the gateway port.

Errors use short codes including `invalid_port`, `invalid_minimum`, `invalid_event`, `monitor_limit`, `access_denied`, `service_limit`, `service_unavailable`, `response_limit`, `invalid_response`, `unavailable`. With the action node setting *On Error: Continue*, each failed item becomes `{"error": "<code>"}`.

License: [MIT](LICENSE).
