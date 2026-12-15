# Local monitoring with n8n

`integrations/n8n` contains an installable n8n community node. It lets a workflow read health and aggregate counters from a Proxy Workbench instance already running on the same computer. The node cannot start checks, collect sources, rotate proxies, change routes or settings, or return any proxy address, client address, credential or log.

Installation steps and supported versions are in [integrations/n8n/README.md](../integrations/n8n/README.md). The package targets n8n 1.x with `n8nNodesApiVersion: 1` and Node.js 18.17 or later.

## What it sends

| Operation | Request | Authentication |
| --- | --- | --- |
| Pool Health | `GET /v1/health` on `127.0.0.1` and the API port | None. The endpoint is anonymous |
| Gateway Counters | `GET /status` on `127.0.0.1` and the gateway port | None, or a password stored as a **Proxy Workbench Gateway API** credential in n8n |

The host is fixed to `127.0.0.1`. The only settings are the operation, the port, and whether to use the gateway credential. Ports must be integers from 1 to 65535. No URL, path, header or query is configurable.

Each request uses its own connection with a 3-second limit. Redirects are not followed. Proxy settings from the environment, including `HTTP_PROXY` with `NODE_USE_ENV_PROXY`, are not used, so the gateway password never goes to another program. The node also does not use n8n's generic HTTP helper.

## What it returns

The reply must be status 200 with a declared `Content-Length` of at most 256 KiB, and a JSON object. Only these fields are copied, and only as non-negative safe integers:

- Pool Health: `available`, plus `state` when it is `ok` or `error`.
- Gateway Counters: `available`, `proxies`, `resting`, `active`, `connections`, `failed`, `retries`.

The gateway's `/status` reply can list individual proxies. The node drops that list and every other field. The reply body, headers and credential never appear in output or error messages.

| Code | Meaning |
| --- | --- |
| `invalid_port` | The port setting is not an integer in range. No connection is made |
| `monitor_limit` | More than 30 requests in a rolling minute in this n8n process |
| `access_denied` | Status 401, 403 or 407, or the selected credential has an empty password |
| `service_limit` | Status 429 |
| `service_unavailable` | Any other non-200 status, including redirects |
| `response_limit` | Missing, zero or oversized `Content-Length` |
| `invalid_response` | Not a JSON object, or required fields are missing or invalid |
| `unavailable` | Connection refused, reset or timed out |

By default an error stops the workflow. With the node setting *On Error: Continue*, the item instead becomes `{"error": "<code>"}`, which an IF node can branch on.

## Limitations

- The node was not tested inside a running n8n. `tests/test_n8n_node.py` loads it with Node.js, calls `execute` with a stand-in context, and serves replies on `127.0.0.1`, including the real API and gateway handlers in a temporary directory. Without a `node` binary those tests are skipped.
- The credential has no test request, so saving it does not check the password.
- Job progress, which `mcp_status` offers with a `jobs.read` key, is not included.
- Counters above 2^53 − 1 are dropped because JavaScript numbers cannot represent them exactly.
- The request budget is shared by all workflows in one n8n process. In queue mode each worker has its own budget.
- Anyone who can edit workflows in this n8n instance can read these counters and use the stored gateway credential with this node.

Run the tests with:

```sh
python -m unittest tests.test_n8n_node
```
