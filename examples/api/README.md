# Ready-made API requests

`requests.http` contains nine read-only requests for the Proxy Workbench local control API (`http://127.0.0.1:8765/v1`). It works directly in VS Code (REST Client extension) and JetBrains editors.

## Setup

1. Start Proxy Workbench or run `./run.sh serve`.
2. Open **API Keys** and create a scoped key for the collection(s) you want to inspect.
3. Export the key secret in your environment (never paste it into `requests.http` or commit it):

   ```sh
   export PROXY_WORKBENCH_KEY="your-scoped-key-here"
   ```

   On Windows PowerShell:

   ```powershell
   $env:PROXY_WORKBENCH_KEY = "your-scoped-key-here"
   ```

4. Open [`requests.http`](requests.http), replace `replace-with-collection-id` with an ID returned by `GET /v1/collections`, and click **Send Request** above any entry.
   - In **VS Code (REST Client)**, keep `@token = {{$processEnv PROXY_WORKBENCH_KEY}}`.
   - In **JetBrains HTTP Client**, switch to the commented `@token = {{$env.PROXY_WORKBENCH_KEY}}` line instead.

## Required permissions

| Request | Permission |
| --- | --- |
| `GET /v1/health`, `GET /v1/version` | None (or key if auth is enforced on your instance) |
| `GET /v1/capabilities`, `GET /v1/readiness`, `GET /v1/queue` | `read.status` |
| `GET /v1/jobs` | `jobs.read` |
| `GET /v1/collections`, `GET /v1/collections/{id}`, `GET /v1/collections/{id}/members` | `collections.read` (scoped to the target collection) |

See [`docs/automation/api.md`](../../docs/automation/api.md) for the full endpoint and permission reference.

## Terminal status

Run [`status.py`](status.py) from a development checkout with Python 3.11+.
Start the local app or run `./run.sh serve`, and set `PROXY_WORKBENCH_KEY`
in your environment as above. The read-only key needs both
`read.status` (readiness and queue) and `collections.read` (collection list
and members), scoped to the collections you want to see.

```sh
python examples/api/status.py
python examples/api/status.py --once
```

The first command prints a new status report every five seconds until Ctrl+C.
The second reports once and exits. The API listens on loopback only in this
example; add `--port PORT` if you started it on a different local port. A
report shows worker readiness, queue occupancy (including paused jobs), and
the number of saved members in each visible collection. It obtains the count
from a one-row member page's total, not from the page size; it does not display
proxy addresses or the API key. The counts are saved membership, not a fresh
test of proxy availability. The script explains 401/403, a missing key, and
connection failures in plain words and exits with status 1 on error. It
needs no third-party Python packages.

## Common error codes

- **401 Unauthorized:** `PROXY_WORKBENCH_KEY` is missing, malformed, expired, or revoked. Check that the environment variable is visible to your editor.
- **403 Forbidden:** The key is valid, but lacks the required permission (for example `collections.read` or `jobs.read`). Issue a new scoped key with the needed read permission.
- **404 Not Found:** The collection ID does not exist or is outside the key's scope (out-of-scope IDs intentionally return `404` so resource existence is not leaked).

License: MIT. You may copy and use these examples freely.
