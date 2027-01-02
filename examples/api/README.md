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

## Postman

Import [`proxy-workbench.postman_collection.json`](proxy-workbench.postman_collection.json)
using **Import → File** in Postman. It contains the same nine read-only
requests as `requests.http`, with the health and version requests unauthenticated
by default.

1. In the collection's **Variables** tab, leave `baseUrl` at
   `http://127.0.0.1:8765` (or set it to your own local API address).
2. Set `token` to your scoped API key in your local/current variable value.
   Keep the saved/shared value empty, and do not export or commit the key.
3. Run **Check service health**. A running local API should return HTTP 200.
   Use **List collections visible to this API key** to fill `collectionId` before
   sending either collection-specific request.

Use the same read permissions listed below; the collection does not submit
jobs or change collections.

## Required permissions

| Request | Permission |
| --- | --- |
| `GET /v1/health`, `GET /v1/version` | None (or key if auth is enforced on your instance) |
| `GET /v1/capabilities`, `GET /v1/readiness` | Valid API key |
| `GET /v1/queue`, `GET /v1/jobs` | `jobs.read` |
| `GET /v1/collections`, `GET /v1/collections/{id}`, `GET /v1/collections/{id}/members` | `collections.read` (scoped to the target collection) |

See [`docs/automation/api.md`](../../docs/automation/api.md) for the full endpoint and permission reference.

## Common error codes

- **401 Unauthorized:** `PROXY_WORKBENCH_KEY` is missing, malformed, expired, or revoked. Check that the environment variable is visible to your editor.
- **403 Forbidden:** The key is valid, but lacks the required permission (for example `collections.read` or `jobs.read`). Issue a new scoped key with the needed read permission.
- **404 Not Found:** The collection ID does not exist or is outside the key's scope (out-of-scope IDs intentionally return `404` so resource existence is not leaked).

License: MIT. You may copy and use these examples freely.
