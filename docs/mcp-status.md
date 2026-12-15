# Read-only status over MCP

An optional local process lets an MCP client read aggregate health and progress from a running Proxy Workbench instance. Nothing starts with the desktop app. Installing this extra does not configure any assistant or operating system service.

## Start the server

Install from this checkout in an isolated Python environment.

```sh
python -m pip install ".[mcp]"
python -m proxy_workbench.mcp_status
```

For a client supporting [standard input and output](https://modelcontextprotocol.io/specification/latest/basic/transports), use the absolute path to this environment's Python interpreter as the command. An example command definition follows. Adapt the enclosing configuration to the client.

```json
{
  "command": "/absolute/path/to/venv/bin/python",
  "args": ["-m", "proxy_workbench.mcp_status", "--api-port", "8765", "--gateway-port", "8899"]
}
```

The [Python SDK](https://github.com/modelcontextprotocol/python-sdk) handles the stdio transport. The server opens no listening socket. It only makes GET requests to the two distinct ports on `127.0.0.1`. Verify which programs own those ports before providing credentials.

| Tool | Information returned | Authentication |
| --- | --- | --- |
| `pool_status()` | Health and number available | Local API health endpoint |
| `gateway_status()` | Counts of available and resting proxies, connections, failures and retries, when available | Set `PROXY_WORKBENCH_MCP_GATEWAY_TOKEN` in the server process if the gateway requires a password |
| `job_status(job_id)` | Job state and permitted progress counters for a known job | Supply a dedicated key with only `jobs.read` in `PROXY_WORKBENCH_MCP_KEY` |

Keep keys out of command arguments, configuration files and prompts. Only set credentials for the endpoints you intend to use. The normal application API key is not inherited as a job key. Anyone controlling this client can query the configured counters. The server does not distinguish individual client users. Review what the client itself sends or logs.

The defaults are 30 upstream requests per rolling minute and 8,000,000 bytes of response bodies per process. Adjust them with `--per-minute` and `--max-bytes`. Each body needs a known length of at most 256 KiB. Redirects are refused. A missing job key returns `job_key_required`, denied credentials return `access_denied`, and unavailable services return a short error code.

There are no operations to return proxy addresses or credentials, start jobs, change a route or modify settings. To stop the service, close the stdio connection. For the SDK integration test use `PWB_TEST_MCP=1 python -m unittest tests.test_mcp_status` in the environment with the optional extra installed.
