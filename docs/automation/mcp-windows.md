# Check one owned page with Playwright MCP or Browser Use on Windows

Use the [Desktop owner probe](mcp-status.md#test-the-playwright-mcp-export-in-local-chrome)
with `--mcp-stdio`. This checks one HTTPS page through the personal loopback
port. It leaves the export unchanged and starts no persistent service.

## Requirements

Use a normal interactive account on 64-bit Windows 10 or 11 with 64-bit
CPython 3.13 or later. Local AppData must be on a fixed drive with persistent
Windows permissions. Running as administrator or as a service is refused.
An enclosing job that prevents Windows from assigning the new process to
its own nested job can also prevent the check.

Use an existing, trusted machine installation. The following paths are
relative to the Windows **Program Files** known folder.

| Component | Required location |
| --- | --- |
| Node.js 20 or later | `nodejs\node.exe` |
| Google Chrome | `Google\Chrome\Application\chrome.exe` |
| Official `@playwright/mcp` 0.0.86 | `nodejs\node_modules\@playwright\mcp\cli.js` |
| Bundled `playwright-core` 1.66.0-alpha-2026-11-18 | `nodejs\node_modules\@playwright\mcp\node_modules\playwright-core` |

Keep these directories and both executables under trusted administrator
control. Workbench pins the files against replacement, verifies SHA-256
digests of the launcher, both package manifests and both JavaScript bundles,
and checks the server version at initialization. Node and Chrome themselves
are trusted prerequisites. Per-user npm directories, PATH, command wrappers,
junctions and redirected network folders are unsupported. Workbench does
not install software or request elevation.

## Run from the trusted Desktop host

Prepare a dedicated metered grant with one owned hostname, download its
Playwright MCP export and save a [reviewed rules file](mcp-status.md#test-the-playwright-mcp-export-in-local-chrome)
less than 24 hours old. The rules must explicitly allow the exact path.
Use absolute local paths. Keep other clients off the port during the probe.

The host already has the authenticated owner session in memory. Pass it
on standard input. Replace the sample paths and hostname with your own.

```python
import json
import subprocess
import sys

session = dict(api_port=desktop_port, api_token=owner_token, access_id=selected_access_id)
result = subprocess.run(
    [sys.executable, "-m", "proxy_workbench.mcp_playwright", "--mcp-stdio",
     "--config", r"C:\Private\workbench-playwright-mcp.json",
     "--robots", r"C:\Private\browser-rules.json",
     "--confirm-owner", "status.example.test", "--path", "/probe"],
    input=json.dumps(session), text=True, capture_output=True, timeout=70,
)
report = json.loads(result.stdout)
```

Workbench constructs the command itself. Node and Chrome use an isolated
temporary directory and a restricted environment without the Desktop token.
Windows assigns Node to a kill-on-close Job Object at process creation.
The probe verifies membership before sending any MCP messages. Browser
descendants stay in the job. The same [navigation restrictions and meter checks](mcp-status.md#run-the-export-through-installed-playwright-mcp)
apply on Windows. The probe allows one document GET and blocks redirects,
scripts, downloads and subresources.

Exit 0 requires a 2xx response and an observed charge on the same meter.
A measured report includes `transport` set to `stdio`, `playwright_mcp` set to
`0.0.86`, `http_status`, `measured_bytes`, `limit_bytes` and `remaining_bytes`.
A redirect or refusal ends the run with exit 1. There is no automatic retry
or direct fallback. For `mcp_shutdown_timeout`, check the grant balance
before considering another run. A request may already have completed.

## Use Browser Use on Windows

For [Browser Use](mcp-status.md#browser-use) the same ordinary account,
64-bit Python 3.13 or later, protected local storage and Chrome requirements
apply. Node and Playwright MCP are only needed for the Playwright workflow.

Use a separate trusted Python environment containing `browser-use==0.11.9`
and `pydantic-settings`. Keep its interpreter and libraries under your
control. Use an absolute path ending in `python.exe` on a fixed local
drive without links or junctions. Workbench checks the client version
and holds the interpreter, helper script and Chrome executable open
against replacement. It cannot prove the identity of installed Python
libraries. The private code and data paths must be accessible to your
user without elevation.

Download the **Browser Use** profile for the same approved HTTPS hostname.
Pass the owner session from memory using the same input convention as
above. Keep the Desktop port dedicated to this one client.

```python
result = subprocess.run(
    [sys.executable, "-m", "proxy_workbench.mcp_browser_use",
     "--client-python", r"C:\Private\client\Scripts\python.exe",
     "--config", r"C:\Private\workbench-browser-use.json",
     "--robots", r"C:\Private\browser-rules.json",
     "--confirm-owner", "status.example.test", "--path", "/probe"],
    input=json.dumps(session), text=True, capture_output=True, timeout=70,
)
report = json.loads(result.stdout)
```

The isolated client receives one URL and the profile through a pipe.
It waits for a new check of the reviewed rules and traffic allowance.
The owner token stays in the parent. Version mismatch or a missing client
stops initialization. On a timeout check your meter before deciding
whether any further operation is appropriate. After a refusal stop.

## Verification scope

Both Windows branches have been exercised through the owner CLI with simulated
Win32 APIs and local pipes on macOS. Native Windows job nesting with Chrome,
filesystem permissions and end-to-end metering still need confirmation on
an actual Windows host.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
