# n8n-nodes-proxy-workbench

A read-only [n8n](https://n8n.io) community node for monitoring a Proxy Workbench instance that is already running on the same machine. It returns only health and aggregate counters, mirroring the allowlist of `proxy_workbench/mcp_status.py`.

## Supported versions

| Component | Version |
| --- | --- |
| n8n | 1.x, community node API `n8nNodesApiVersion: 1` |
| Node.js | 18.17 or later, CommonJS |
| Proxy Workbench | `/v1/health` on the local API, `/status` on the local gateway |

The package has no build step and no dependencies. It was tested with Node.js and a stand-in n8n execute context, not inside a running n8n instance. See [docs/n8n.md](../../docs/n8n.md) for details.

## Install locally

The package is marked `private` and is not published to npm. Install it from this checkout into the n8n custom extensions directory:

```sh
cd integrations/n8n
npm pack
mkdir -p ~/.n8n/custom && cd ~/.n8n/custom
npm install /absolute/path/to/n8n-nodes-proxy-workbench-0.1.0.tgz
```

Restart n8n. For another directory, set `N8N_CUSTOM_EXTENSIONS` to it before starting n8n. The package provides **Proxy Workbench** and **Proxy Workbench Trigger**.

## Operations

| Operation | Request | Output fields |
| --- | --- | --- |
| Pool Health | `GET http://127.0.0.1:<API port>/v1/health` | `state` (`ok` or `error`), `available` |
| Check Publication Event | Same health request for an export Webhook item | `current`, `firstSeen`, plus `available`, `minimum`, `below` for current events |
| Proxy Workbench Trigger | Same health request on a polling schedule | `event` (`below`, `recovered`, or manual `sample`), `available`, `minimum`, `below` |
| Gateway Counters | `GET http://127.0.0.1:<gateway port>/status` | `available`, and when present `proxies`, `resting`, `active`, `connections`, `failed`, `retries` |

Default ports are 8765 and 8899. If the gateway has a password, choose **Authentication: Gateway Password** and store it as a **Proxy Workbench Gateway API** credential in n8n. It is sent only as `Proxy-Authorization` to the gateway port.

Errors use short codes including `invalid_port`, `invalid_minimum`, `invalid_event`, `monitor_limit`, `access_denied`, `service_limit`, `service_unavailable`, `response_limit`, `invalid_response`, `unavailable`. With the action node setting *On Error: Continue*, each failed item becomes `{"error": "<code>"}`.
