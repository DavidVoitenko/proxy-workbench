# n8n-nodes-proxy-workbench

Monitor a Proxy Workbench instance on the same machine from [n8n](https://n8n.io). The separate **Proxy Workbench Checks** node can also start a bounded check of an approved private collection when explicitly enabled.

## Supported versions

| Component | Version |
| --- | --- |
| n8n | 1.x, community node API `n8nNodesApiVersion: 1` |
| Node.js | 18.17 or later, CommonJS |
| Proxy Workbench | Local API with `no_sources` and run ETA for Checks, `/v1/health` for monitoring, `/status` on the local gateway |

The package has no build step and no dependencies. It was tested with Node.js and a stand-in n8n execute context, not inside a running n8n instance. See [docs/n8n.md](../../docs/n8n.md) for details.

## Install locally

The package is marked `private` and is not published to npm. Install it from this checkout into the n8n custom extensions directory:

```sh
cd integrations/n8n
npm pack
mkdir -p ~/.n8n/custom && cd ~/.n8n/custom
npm install /absolute/path/to/n8n-nodes-proxy-workbench-0.3.0.tgz
```

Restart n8n. For another directory, set `N8N_CUSTOM_EXTENSIONS` to it before starting n8n. The package provides **Proxy Workbench**, **Proxy Workbench Trigger** and **Proxy Workbench Checks**.

Checks defaults to reading a known run. Bind the API port, scoped key, collection ID and approved profile revision in a dedicated Jobs API credential. Starting work requires an explicit switch and a stable request ID. The worker can generate real network traffic through the selected members. See [check permissions and limits](../../docs/n8n.md#check-a-private-collection).

## Operations

| Operation | Request | Output fields |
| --- | --- | --- |
| Pool Health | `GET http://127.0.0.1:<API port>/v1/health` | `state` (`ok` or `error`), `available` |
| Check Publication Event | Same health request for an export Webhook item | `current`, `firstSeen`, plus `available`, `minimum`, `below` for current events |
| Proxy Workbench Trigger | Same health request on a polling schedule | `event` (`below`, `recovered`, or manual `sample`), `available`, `minimum`, `below` |
| Gateway Counters | `GET http://127.0.0.1:<gateway port>/status` | `available`, and when present `proxies`, `resting`, `active`, `connections`, `failed`, `retries` |
| Start Private Check | Check job read permission and private collection, then `POST /v1/checks/run` | `job_id`, `state` |
| Run Progress | `GET /v1/jobs/{id}?progress=true&eta=true` | `job_id`, `state`, `phase`, `total`, `finished`, `unfinished`, `eta` |
| Take One / Get List | Read a completed private run and its committed measurements | Fresh passing addresses with measurement and expiry times. Requires a separate output opt-in |

Use a private workflow for results. The **Allow Private Addresses in Workflow Output** switch is off by default. Scope a separate read-only credential to one private collection with `collections.read`, `jobs.read`, `read.results` and `read.results.detail`. Addresses can appear in n8n execution history. Both actions make only local GET requests and omit all usernames and passwords.

Default ports are 8765 and 8899. If the gateway has a password, choose **Authentication: Gateway Password** and store it as a **Proxy Workbench Gateway API** credential in n8n. It is sent only as `Proxy-Authorization` to the gateway port.

Errors use short codes including `invalid_port`, `invalid_minimum`, `invalid_event`, `monitor_limit`, `access_denied`, `service_limit`, `service_unavailable`, `response_limit`, `invalid_response`, `unavailable`. With the action node setting *On Error: Continue*, each failed item becomes `{"error": "<code>"}`.
