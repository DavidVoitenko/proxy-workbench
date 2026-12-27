# Monitor your own pages with changedetection.io, Crawl4AI or Firecrawl

Use a dedicated **personal gateway** for an authorized monitoring job on a
trusted machine. Workbench keeps the upstream password. The exported
[changedetection.io proxy list](https://github.com/dgtlmoon/changedetection.io/wiki/Proxy-configuration)
contains one fixed HTTP loopback endpoint. It contains no upstream addresses,
credentials, watched pages or direct fallback. You can [prepare paused watches](#prepare-paused-watches)
with that entry selected for each page, or [run a bounded series](#run-a-bounded-series)
with history for one page. For static pages with no UI or scheduler,
verify the listener and choose [Crawl4AI](#crawl4ai) or [Firecrawl](#firecrawl).
For a repeating job, either converter can [compare with the last successful
check](#compare-with-the-last-successful-check) in a private local directory.
To check two to five approved pages on one host, use a
[page set](#check-several-pages-on-one-host).

## Verify the listener

### Select the approved port through Desktop

Use this mode from a trusted integration that already owns a Desktop
session. For a manually copied port, use [manual readiness](#manual-readiness).
In **My proxies**, select one checked access and start a [metered grant](../gateway/listener-usage.md) allowing exactly the lowercase DNS name of your
own service. Review the allowance and charges. Leave
`PROXY_WORKBENCH_GATEWAY_TOKEN` unset.

Use the [same trusted session as Crawlee](crawlee.md#read-the-approved-port-from-desktop).
Supply the verified loopback **Desktop HTTP port**, current owner token
and selected access ID from your application. Desktop does not display the
owner token. It controls the application. Keep it out of arguments, files,
environment variables, monitor settings and logs. A browser session or
`/v1` key will fail. Never send the token to a port found by scanning.

Pass one JSON object through a private pipe, then close the pipe. The
following Python helper invokes the regular CLI from your trusted application.
Set `host` to the exact approved hostname you operate.

```python
import json
import subprocess
import sys

def run_monitor(*options):
    session = dict(api_port=desktop_port, api_token=owner_token,
                   access_id=selected_access_id)
    return subprocess.run(
        [sys.executable, "-m", "proxy_workbench", "change-monitor",
         "--desktop-stdin", "--confirm-personal", "--confirm-owner", host, *options],
        input=json.dumps(session), text=True, capture_output=True,
    )

ready = run_monitor()
ready.check_returncode()
print(ready.stdout)
```

A successful check reports `identity_verified: true`. The two authenticated
POSTs to Desktop on `127.0.0.1` read `/api/developer-export` (the personal
`browser-use` profile) and `/api/personal/listener-status`. They confirm one
approved hostname, the selected access, a metered personal listener and
its loopback port. Workbench repeats these checks after `GET /status`.
Changed or missing byte limits, exhausted budgets, a revoked grant or a
different route stop the command. Remaining allowances can decrease.
There is no switch to a manually supplied port or direct request.

For a page check, first prepare [Crawl4AI](#crawl4ai) or [Firecrawl](#firecrawl)
and publish the [owner marker](#compare-one-page). Set `page` to that HTTPS
URL and `marker` to its public marker. This example checks one page.

```python
result = run_monitor("--firecrawl", page, "--owner-meta", marker)
result.check_returncode()
print(result.stdout)
```

Use `--crawl4ai` instead for that worker. For a persistent watch, append
`"--state-dir", watch_directory` and handle [exit code 3](#compare-with-the-last-successful-check)
as a change before calling `check_returncode()`. The CLI checks Desktop again
after the GET and after conversion. A failed check discards the result and
leaves the previous fingerprint intact. These are snapshots. Desktop cannot
reserve the listener through CONNECT or detect every same-port restart.
Stop the job before restarting Workbench or the listener.

For changedetection.io with preconfigured pages, [prepare paused watches](#prepare-paused-watches).
For an empty project or a proxy list alone, call `run_monitor("--compose-dir", monitor)` or
`run_monitor("--output", proxies_path)` with the paths described below.
Check the return code before starting the monitor. The CLI repeats its
approval checks after writing. On failure, leave the monitor stopped and
discard any new settings. Future changedetection.io requests are independent
of these checks. Select the exported entry for each watch and restrict
watches to the approved service.

### Keep one port across two trusted networks

For two networks you control, use [Desktop's exit assignments](../gateway/trusted-networks.md#choose-a-private-exit-for-each-trusted-network).
Remember two different checked exits with finite grants allowing only the
same owned host. Confirm one exit per network on the final personal port.
Keep the watcher running and the port dedicated to this job.

In the trusted Desktop integration, review the final response to the
assignment or send an authenticated `POST /api/network-trust` with
`{"action":"status"}`. Check the two `port.networks` and corresponding
`port.routes` in order, the current rule and exit, and the final port
number. Keep that original `port.number` and `port.revocation` in memory.
Do not refresh them automatically. In the [helper above](#select-the-approved-port-through-desktop)
use the following session and add `"--trusted-port"` alongside
`"--desktop-stdin"`. Keep both IDs and the assignment out of logs.

```python
session = dict(api_port=desktop_port, api_token=owner_token,
               access_id=selected_access_id, port=approved_port,
               assignment=approved_revocation)
```

1. On the first network, run the helper for the desired workflow. For
   example, use `run_monitor("--firecrawl", page, "--owner-meta", marker,
   "--state-dir", watch_directory)` with a fresh private directory.
   The same options work with `--crawl4ai`. Use a separate directory
   for each converter.
2. Finish the entire command before moving. After the watcher reports
   the second approved network, its expected exit and an unpaused port,
   review the remaining allowance. Authorize the next command with the
   **new active** `selected_access_id`. Keep the original port and
   assignment and the same watch directory. A changed fingerprint gives
   exit 3 as usual.
3. For changedetection.io use a new private project for each
   [bounded series](#run-a-bounded-series). Both projects get the same
   proxy URL. Keep the watches paused. The standalone `proxies.json`
   and `--client-settings` exports also keep the URL. Independently
   launched clients do not perform these per-request checks.

On success, `limit_bytes` is the current device session ceiling,
`remaining_bytes` is its latest balance and `measured_bytes` sums meter
decreases during verified page requests (zero for settings alone). A new
exit inherits at most the previous unused balance and its own grant limit.
Account and provider limits still apply. The private fingerprint record
binds to the reviewed assignment, port and network-to-exit mapping.
A new assignment needs a new directory. Without `--trusted-port`, Desktop
fingerprints remain bound to one access and its byte limits.

Workbench never chooses another exit on failure. A changed session,
port, unknown network or pause stops the command, including between
checks in a series. Desktop checks are snapshots and cannot prevent every
race with a network event. Each managed GET reserves the
[shared browser hold](mcp-status.md#keep-one-browser-port-across-trusted-networks).
Only a measured, complete 200 with a verified marker releases it. A
refusal, lost marker or interrupted GET can leave `mcp-browser.blocked`
in place across network changes and restarts, also blocking browser
probes and exports. Stop the job and follow the owner review procedure
in the linked guide. Never retry a refusal via the other network.

### Manual readiness

In [My proxies](../proxies/personal.md), start the personal gateway for one checked
account. Copy its current port. Keep Workbench open. Do not select the
main gateway, a group port or a shared LAN endpoint. Run the following in a
POSIX shell from the Workbench checkout and enter the port when prompted.

```sh
umask 077
read -r personal_port
python -m proxy_workbench change-monitor --personal-port "$personal_port" --confirm-personal
```

With no output or page option, this checks readiness only. The check makes
one direct, unauthenticated `GET /status` request to the selected port on
`127.0.0.1`. It expects one available route, the default binding, no published
generation and an empty upstream list. This check never contacts a watched
site. The optional `--reuse-seconds` accepts 60 to 86400 seconds, default 300.

**Check the port yourself in Workbench.** A local program can imitate status
counters, so the result reports `identity_verified: false`. Any process in the
same network namespace can use the listener while it is running. Stop the
monitor before closing or restarting the listener.

## Pass one approved port to a local application

Use the [authenticated Desktop helper](#select-the-approved-port-through-desktop)
with one personal gateway whose metered grant allows only your exact HTTPS
host. Keep the application and listener in the same network namespace.
A container with its own loopback cannot reach this address.

```python
reply = run_monitor("--client-settings", "crawl4ai")
reply.check_returncode()
from crawl4ai import CrawlerRunConfig
config = CrawlerRunConfig(**json.loads(reply.stdout)["settings"])
```

For [Crawl4AI](https://docs.crawl4ai.com/advanced/proxy-security/), this
sets `proxy_config.server` on your run configuration. For a trusted local
[Firecrawl installation](https://docs.firecrawl.dev/contributing/self-host),
use `run_monitor("--client-settings", "firecrawl")`. Check its return code
and add the returned `settings` mapping to the service's launch environment.
It contains only `PROXY_SERVER`, with the loopback address and port.
Clear any old proxy credentials and prevent direct egress in the application
environment. Keep private destinations blocked at the gateway. Never
expose an unrestricted scraping service or the Desktop API to other users.

The command verifies the Desktop access, service name and limits again
after the readiness probe. It does not configure or start a third-party
service. Treat the returned setting as valid for this run only. External
software must stop on refusal or loss of the approved route. Workbench
cannot control requests an independent application sends outside its proxy.

## Run the self-hosted HTTP servers with Compose

Use `--compose-server` to run the full [Firecrawl](https://github.com/firecrawl/firecrawl/blob/main/docker-compose.yaml)
or [Crawl4AI](https://github.com/unclecode/crawl4ai/blob/main/docker-compose.yml)
service locally for a check. This mode needs native Linux, a non-root
user authorized to run local Docker Compose, and an approved
[Desktop personal port](#select-the-approved-port-through-desktop).
Docker access is powerful. Use a private, trusted system with enough
memory and disk for the entire stack. Keep the Desktop session and
selected personal port active until the command exits.

### Prepare the pinned images

Choose `arm64` or `amd64` for the machine that runs Docker. The first
command only prints the image inventory. Verify the repository names and
digests before pulling anything. Pulling contacts the named registries.
Use a trusted connected staging machine if your monitoring machine is offline.

```sh
proxy-workbench change-monitor server-images firecrawl --arch arm64
proxy-workbench change-monitor server-images crawl4ai --arch arm64
```

After reviewing the list, the following example pulls only the chosen
stack. It requires `jq` and targets the same local Docker socket that the
monitor uses. Replace `firecrawl` with `crawl4ai` for the other service.

```sh
proxy-workbench change-monitor server-images firecrawl --arch arm64 |
  jq -r '.[] | .ref' |
  while IFS= read -r ref; do
    docker --host unix:///var/run/docker.sock pull "$ref" || exit 1
  done
```

Each `ref` identifies a platform manifest. The `image` field must match
the local Docker image ID, which hashes the configuration. The monitor
will not pull, build, select a newer tag or switch to another runtime if
a required image is unavailable.

### Check the page through one approved address

Publish the owner marker on your HTTPS page as described in
[Compare one page](#compare-one-page). Use the `run_monitor` helper from
[the Desktop instructions](#select-the-approved-port-through-desktop)
or its [two-network version](#keep-one-port-across-two-trusted-networks).
Supply your own approved `page` and `marker` and choose a new empty private
directory for each engine. Leave out `--state-dir` for a single reading.

```python
reply = run_monitor("--firecrawl", page, "--owner-meta", marker,
                    "--state-dir", firecrawl_history, "--compose-server")
if reply.returncode not in (0, 3):
    reply.check_returncode()
print(json.loads(reply.stdout)["changed"])
```

For Crawl4AI, use `--crawl4ai` with its own history directory.
Exit 3 means the verified text changed. On the first run `changed` is
null. When changing trusted networks between commands, keep the same
port, assignment, page and state directory. Use the current access ID.
The remaining metered allowance follows the assignment.

Only Workbench retrieves the page, through the approved personal gateway.
It checks the HTTPS response, ownership marker and current route. Docker
Compose then supplies a private HTTP API for conversion. Firecrawl uses
`POST /v2/parse` with a file named `page.html` alongside Redis, PostgreSQL,
RabbitMQ and the browser service. Crawl4AI uses `POST /md` with the checked
HTML as raw input. This avoids handing a URL or proxy credentials to a
web-facing crawler. Neither API can make a second site request. This
mode monitors static content. An independent crawler schedule, JavaScript
rendering of a live site and transparent fallback to a direct connection
are outside this procedure.

The project has no published ports or external network. The services
share only their stack’s loopback interface. The command creates temporary
credentials, disables container logs, checks a local sample through the
API before requesting your page, and receives only the Markdown SHA-256
from the API client. The application inside Docker can read the entire
approved page. Use only a page suitable for local processing. On normal
exit and handled errors, Workbench removes the isolated project and its
volumes. A failed shutdown blocks the baseline update. If you see
`compose_server_cleanup_failed` or kill the process, review the
`pwb-api-` projects on your own Docker host. Never remove unrelated projects.

[The installed-service check](../../tests/integrations/monitor/test_monitorserver215.py) ran the
actual CLI twice per server on Linux ARM64, with a personal listener,
two controlled HTTPS exits and an isolated Docker daemon. The returned
hashes changed, the port and budget carried over, and an old access ID
or closed listener did not produce another page request. The test did
not contact public sites. AMD64 inventory is provided separately and its
service execution has not been verified.

## Run the converters with Docker Compose

This opt-in path uses the same [owner marker and HTTPS limits](#compare-one-page)
as the Podman path. Only Workbench contacts your personal listener. The
worker receives checked HTML over stdin and emits one SHA-256 digest.
It has no network interface for external traffic, host mounts or Desktop
credentials. The converter works on a static page, without launching a
browser or a Firecrawl API server.

On a trusted Linux machine with local Docker Engine and Compose, use a
regular account already authorized for `/var/run/docker.sock`. Docker access
is powerful. Do not grant it to untrusted users. Review the
[Compose build file](../../integrations/compose.monitors.yaml) and the two
Containerfiles first. Building fetches dependencies. Monitoring uses only
a matching local image and never downloads a replacement.

<!-- {% raw %} -->

```sh
docker compose -f integrations/compose.monitors.yaml build crawl4ai firecrawl
crawl_id="$(docker image inspect --format '{{.Id}}' localhost/workbench-crawl4ai:0.9.0)"
fire_id="$(docker image inspect --format '{{.Id}}' localhost/workbench-firecrawl:1af9901a5d61)"
```

<!-- {% endraw %} -->

Review the two image IDs. Store approved values with your private job
settings. Do not rediscover a mutable image tag on each scheduled check.
Use the port, page, owner and public marker from the [page check](#compare-one-page).

```sh
proxy-workbench change-monitor --personal-port "$personal_port" --confirm-personal \
  --crawl4ai "$page" --confirm-owner "$owner" --owner-meta "$marker" \
  --compose-worker "$crawl_id"
proxy-workbench change-monitor --personal-port "$personal_port" --confirm-personal \
  --firecrawl "$page" --confirm-owner "$owner" --owner-meta "$marker" \
  --compose-worker "$fire_id"
```

Both commands also accept `--desktop-stdin` instead of `--personal-port`.
Use a separate [state directory](#compare-with-the-last-successful-check)
for each image and set of pages. Replacing the converter requires reviewing
the new image ID and starting a new history. The previous history remains
intact. `compose_image_mismatch` means the tag does not match your supplied
ID or the image declares a volume. `compose_unavailable` means the local
CLI, daemon, Compose validation or isolated run failed. A failed preflight
stops before the HTTPS request. There is no fallback to another route.

## Run locally with Compose

Use **native Docker Engine on Linux** on a trusted machine. The
[Compose example](../../integrations/changedetection/compose.yaml) uses
[host networking](https://docs.docker.com/engine/network/drivers/host/)
to reach the same loopback listener. This also exposes host network services
to the container. A default bridged container has its own loopback. Keep the
Workbench gateway bound to `127.0.0.1`. Run the monitor as a non-root user.

Have the trusted [0.71.3 release](https://github.com/dgtlmoon/changedetection.io/releases/tag/0.71.3)
image available locally as `dgtlmoon/changedetection.io:0.71.3`. The template
disables pulls and version checks. Use a clean shell, since exported variables
take precedence over the generated settings.

```sh
unset MONITOR_UID MONITOR_GID MONITOR_DATA MONITOR_PROXIES MONITOR_UI_PORT MONITOR_WATCH_SHA256 COMPOSE_PROJECT_NAME
monitor="$(mktemp -d "$HOME/monitor.XXXXXXXX")"
python -m proxy_workbench change-monitor --personal-port "$personal_port" \
  --confirm-personal --compose-dir "$monitor"
```

Save the reported `monitor_url` and the value of `$monitor`. Keep the path
free of symlinks, apostrophes and backslashes. The separate
`url` points to the gateway. Preparation creates a read-only mount source
`proxies.json`, an empty writable `datastore/` and private `monitor.env` with
a unique project name, file locations, owner IDs and a temporary UI port.
Keep the directory private, especially after the monitor creates access
tokens and page history in the datastore. Preparing the files never starts Docker.

```sh
stack=integrations/changedetection/compose.yaml
docker compose --env-file "$monitor/monitor.env" -f "$stack" config --quiet &&
  docker compose --env-file "$monitor/monitor.env" -f "$stack" up --wait monitor
```

After the health check passes, open `monitor_url`. Confirm that the monitor
is [paused on loopback](https://github.com/dgtlmoon/changedetection.io/blob/0.71.3/changedetectionio/__init__.py)
and the list is [empty](https://github.com/dgtlmoon/changedetection.io/blob/0.71.3/changedetectionio/store/__init__.py).
Add only a page you own. Choose the basic HTTP client and **Workbench personal**
for that watch, set a conservative interval and check the route before
resuming. Pause and investigate access refusals or errors.

```sh
docker compose --env-file "$monitor/monitor.env" -f "$stack" down
```

This leaves the private datastore in place. Stop the personal gateway when
finished. The UI port is available at preparation time and can be taken
before launch. If launch fails, bring the project down with the command
above before trying again. Use a fresh private directory after a failed
preparation or a port change. Existing files are never replaced.

### Prepare paused watches

Use the [trusted Desktop helper](#select-the-approved-port-through-desktop)
and the [same Linux Compose setup](#run-locally-with-compose). Start with a
fresh private directory in `monitor`. Skip the manual preparation command.
Publish the [ownership marker](#compare-one-page) on every page and supply
one to five distinct HTTPS URLs on the single approved host.

```python
reply = run_monitor("--compose-dir", monitor, "--changedetection", page,
                    "--also-page", second_page, "--owner-meta", marker)
reply.check_returncode()
setup = json.loads(reply.stdout)
print(setup["monitor_url"], setup["watches"])
```

Repeat `--also-page` for each additional URL. Each page gets one GET through
the verified port. The same static HTML, marker, refusal and redirect rules
as [a single page](#compare-one-page) apply. changedetection.io share imports
are excluded. The command checks Desktop before and after each GET and again
during export. If it fails, discard the setup. It never starts Docker.

Keep `datastore/workbench-pages.json` private. It contains the URLs, without
the marker or Desktop credentials. The checksum in `monitor.env` binds it to
`proxies.json`. Use the Compose commands above with this directory. On first
start the [0.71.3 store](https://github.com/dgtlmoon/changedetection.io/blob/0.71.3/changedetectionio/store/__init__.py)
creates paused HTTP watches using **Workbench personal**. On restart it checks
the existing list, HTTP backend and proxy selection without adding duplicates.
A mismatch stops startup. Use a fresh project for a different list or port.

Verify the expected pages and pause state in the UI. Recheck Desktop and
the port, review the interval and allowance, then resume only the intended
watches and release the global pause. Each launch restores the global pause.
The Compose process restricts Python socket connections to the selected
listener, which also prevents ordinary outbound notification connections.
Keep other egress blocked on the trusted host. The process guard cannot
isolate native code or prevent another program taking over a stopped port.
Later scheduled checks run independently of Desktop and the ownership marker.
Stop the monitor before changing the grant or restarting the listener.

### Run a bounded series

Use this option to check **one static HTTPS page you own** two to twelve
times and view its text history in changedetection.io. Leave the client UI
stopped until the command exits. Workbench runs in the foreground. The
first GET counts toward the limit. Each later GET waits for the previous
check to finish, then waits another 300 to 3600 seconds (`--reuse-seconds`,
default 300). Review the metered allowance for the full series first.

<!-- {% raw %} -->

Use the [Desktop helper](#select-the-approved-port-through-desktop), the
[ownership marker](#compare-one-page), a new empty private directory
`monitor` and the [Linux Compose setup](#run-locally-with-compose). Your
non-root account needs access to the trusted local Docker socket. Verify
the installed image and keep its approved full `sha256:` ID as `image_id`.
To see the local ID, run
`docker image inspect --format '{{.Id}}' dgtlmoon/changedetection.io:0.71.3`.

<!-- {% endraw %} -->

```python
reply = run_monitor("--compose-dir", monitor, "--changedetection", page,
                    "--owner-meta", marker, "--compose-worker", image_id,
                    "--confirm-periodic", "--checks", "3", "--reuse-seconds", "600")
reply.check_returncode()
series = json.loads(reply.stdout)
print(series["monitor_url"], series["checks"], series["changes"], series["paused"])
```

The example checks immediately and twice more at least ten minutes apart.
`changes` counts text changes after the first snapshot. A completed series
exits 0 even when the text changed. Start the [Compose UI](#run-locally-with-compose)
with this project's `monitor.env` and the same trusted image to inspect the
paused watch and compare versions. Leave both pauses enabled. Resuming the
client's own scheduler bypasses this series limit and Desktop checks.

Each GET uses the same verified personal port. Workbench rechecks Desktop,
the allowance, the listener and page ownership. It passes verified HTML on
stdin to a disposable, network-disabled changedetection.io processor. The
processor saves the initial text and changed versions through the client's
history API. Keep the project private and unmodified throughout the run.
The datastore contains the page URL, snapshot text and local API credentials.

A refusal, redirect, lost marker, changed route, exhausted allowance or
worker error stops the series with exit 1. No direct retry or exit change
follows. Previous snapshots can remain on disk. Investigate before starting
a new series with fresh approval and a new directory. Omitting all three
options `--checks`, `--confirm-periodic` and `--compose-worker` preserves
[paused preparation](#prepare-paused-watches) without launching a worker.

## Native changedetection.io

When host networking is unsuitable, use a native monitor sharing the same
loopback. Stop the monitor, set `datastore` to its existing private directory,
then export directly into that directory.

```sh
python -m proxy_workbench change-monitor --personal-port "$personal_port" \
  --confirm-personal --output "$datastore/proxies.json"
```

Start paused with the UI bound to loopback. Review the existing watches
before enabling any checks.

## Crawl4AI

This Linux command checks **one static HTML page you operate**. Workbench
sends the HTTPS GET through the personal listener. After validating the
response it passes the HTML on stdin to a disposable local container.
The [Crawl4AI 0.9.0 Markdown generator](https://github.com/unclecode/crawl4ai/blob/v0.9.0/crawl4ai/markdown_generation_strategy.py)
runs without a browser or API server. The worker has
[networking disabled](https://docs.podman.io/en/latest/markdown/podman-run.1.html),
no host mounts and no access to the gateway. No changedetection.io setup
is needed.

### Prepare the worker once

Use a trusted Linux host with local rootless Podman at `/usr/bin/podman`.
From the checkout root, build the [worker](../../integrations/crawl4ai/Containerfile)
as the same non-root user who will run the command. Building needs access
to the base image and Python packages. The monitor never pulls an image.
Test the local installation with synthetic text first.

```sh
/usr/bin/podman --remote=false build --http-proxy=false \
  -t localhost/workbench-crawl4ai:0.9.0 integrations/crawl4ai
printf '%s' '<html><body>Local probe</body></html>' | \
  /usr/bin/podman --remote=false run --rm -i --pull=never --network=none \
    --http-proxy=false --log-driver=none --read-only --cap-drop=all \
    --security-opt=no-new-privileges --timeout=45 localhost/workbench-crawl4ai:0.9.0
```

Expect one lowercase 64-character SHA-256 digest and a newline. Keep the
local image tag under your control. Stop if the probe fails.

### Compare one page

Publish a unique, public marker in the static HTML of your page, directly
inside an explicit `<head>…</head>`. Replace the example value below.
Use a simple head without templates or scripted insertion of the marker.

```html
<meta name="proxy-workbench-owner" content="replace-with-your-public-marker">
```

Use a lowercase ASCII hostname, HTTPS on its default port and a plain
absolute path. Credentials, IP literals, query strings, fragments and
redirects are refused. The URL and marker can appear in the local process
list, so keep secrets out of both. The marker is checked **after** the GET.
It confirms the page matches your setup and cannot prove legal ownership.

Set `personal_port` as in [Verify the listener](#verify-the-listener). Replace
both example hostnames independently with your own host, then set the marker.

```sh
page='https://status.example.com/health'
owner='status.example.com'
marker='replace-with-your-public-marker'
check_page() {
  python -m proxy_workbench change-monitor --personal-port "$personal_port" \
    --confirm-personal --crawl4ai "$page" --confirm-owner "$owner" \
    --owner-meta "$marker" "$@"
}
check_page
```

A successful first check returns `markdown_sha256` and `changed: null`.
Save that digest privately. Later, with the same page, image and listener,
paste the saved digest when prompted.

```sh
read -r baseline
check_page --baseline "$baseline"
```

`changed` is now true or false. It compares UTF-8 raw Markdown from the
SDK with citations disabled. Changes to markup or scripts alone may be
invisible. In this manual mode Workbench saves no page, Markdown, URL or baseline.
With `--personal-port`, `identity_verified: false` refers to the listener.

Only a complete HTTP 200 response with uncompressed UTF-8 `text/html`
up to 256 KiB within ten seconds is eligible. Errors stop the command with
a nonzero exit code. This includes redirects, a missing or mismatched
marker, detected verification forms, failed conversion and an unavailable
worker. Never treat errors as an unchanged page. Stop on service refusals
or rate limits. Each listed page gets at most one request, without
retries, direct fallback, linked resources or an automatic schedule.
`--reuse-seconds` is for changedetection.io only.

## Firecrawl

Use the [Firecrawl HTML-to-Markdown library](https://github.com/firecrawl/html-to-markdown/tree/1af9901a5d61)
locally on Linux. The worker uses the [converter and plugins from Firecrawl v2.10](https://github.com/firecrawl/firecrawl/tree/v2.10/apps/api/sharedLibs/go-html-to-md).
Workbench handles each HTTPS request through the checked personal port
and verifies the owner marker before sending HTML to the worker on stdin.
The worker runs with networking disabled. No API key, Firecrawl server,
browser or `PROXY_SERVER` setting is needed.

Build the [worker](../../integrations/firecrawl/Containerfile) once as the same
non-root user with local Podman. The build downloads a Go image and modules,
then checks a synthetic conversion. Probe the local image before use.

```sh
/usr/bin/podman --remote=false build --http-proxy=false \
  -t localhost/workbench-firecrawl:1af9901a5d61 integrations/firecrawl
printf '%s' '<html><body>Local probe</body></html>' | \
  /usr/bin/podman --remote=false run --rm -i --pull=never --network=none \
    --http-proxy=false --log-driver=none --read-only --cap-drop=all \
    --security-opt=no-new-privileges --timeout=45 localhost/workbench-firecrawl:1af9901a5d61
```

Expect `a868b380244f28d2f8b4493275467bd3ffd71488ff36e742bc64e458c568d5b6`.
Stop if the build or probe fails. Keep this local image tag under your control.

[Verify the listener](#verify-the-listener), publish the [same public ownership
marker](#compare-one-page) and set `page`, `owner` and `marker` for your service.
The same page restrictions, response limits and refusal rules apply. Skip
the Crawl4AI build and command.

```sh
check_firecrawl() {
  python -m proxy_workbench change-monitor --personal-port "$personal_port" \
    --confirm-personal --firecrawl "$page" --confirm-owner "$owner" \
    --owner-meta "$marker" "$@"
}
check_firecrawl
```

Save `markdown_sha256` when `changed` is null. For a later check, enter that
digest from the same page and worker. The digest covers the converter's raw
Markdown before any Firecrawl API post-processing. Start a fresh baseline
when switching converters.

```sh
read -r baseline
check_firecrawl --baseline "$baseline"
```

In manual mode, treat a nonzero exit as a failed check. For `firecrawl_unavailable`, check
the local image and Podman with the probe above. Workbench never pulls an
image or tries another converter or route.

## Compare with the last successful check

On the same trusted Linux host, prepare one worker and the page as above.
Create a dedicated directory **once** for this watch. Keep it outside the
checkout, owned by the account running the check, with mode `0700` and no
symlinks in its path.

```sh
mkdir -m 700 "$HOME/status-watch"
```

For each run, set the verified port, page, owner and public marker as in
[Compare one page](#compare-one-page). Run this command once from the checkout.
For Firecrawl, substitute `--firecrawl` for `--crawl4ai`. Omit `--baseline`.

```sh
python -m proxy_workbench change-monitor --personal-port "$personal_port" \
  --confirm-personal --crawl4ai "$page" --confirm-owner "$owner" \
  --owner-meta "$marker" --state-dir "$HOME/status-watch"
```

Saving history with `--state-dir` needs a POSIX directory lock. On Windows,
use a one-time check without that option. An unavailable lock returns
`state_unavailable` before the page is fetched.

Use the exit code and JSON together in CI. Only `--state-dir` uses exit code 3.

| Exit | JSON | Meaning |
| --- | --- | --- |
| 0 | `"changed": null` | First successful check in an empty directory. The baseline is ready. |
| 0 | `"changed": false` | Markdown matches the last successful check. |
| 3 | `"changed": true` | Markdown changed. The new fingerprint is already the baseline. |
| 1 or 2 | `"ok": false` on stderr | Check or arguments failed. Pause the job and investigate. |

Use a persistent local directory and treat an unexpected first check as loss
of the baseline. Workbench locks the directory for one run. An overlapping
run stops with `state_busy` before contacting the listener. The only saved
file, `markdown.sha256` (mode `0600`), contains the Markdown digest and a
checksum binding it to the URL, host, marker, converter, image tag and port.
Desktop checks also bind the record to the selected access ID and reported
byte limits. Switching between manual and Desktop modes needs a fresh directory.
Keep the file private. The checksum detects mistakes and cannot authenticate
the process on that port or the contents of an image under the same tag.
Use a new empty directory after changing the setup. Mismatched or damaged
records stop the check before gateway or page requests. Desktop mode
reads local approval first to identify the port and limits.

Workbench schedules nothing. Set a conservative interval in your own runner,
disable retries and pause on errors, especially refusals and rate limits.
The command never changes the route or repeats a refused request. A failed
fetch, conversion or replacement leaves the previous fingerprint in place.
Stop the job before restarting the gateway and verify its port again.

## Check several pages on one host

Use this mode for a small fixed set of pages you operate. Choose either
local converter and publish the same [public marker](#compare-one-page)
on each page. Verify the personal port and list the exact approved HTTPS
URLs. Add `--also-page` once for each additional URL, up to four times.
All pages must have the same hostname and use the default HTTPS port.
A different subdomain, a duplicate URL or a query string stops the run
before the first request. Use `--state-dir` with a fresh private directory for this set.
The single-digest `--baseline` option does not apply.

Create the directory once, then run the check with the same directory
each time. Replace the example host, paths and public marker.

```sh
mkdir -m 700 "$HOME/service-watch"
```

```sh
owner='status.example.com'
marker='replace-with-your-public-marker'
python -m proxy_workbench change-monitor --personal-port "$personal_port" \
  --confirm-personal --confirm-owner "$owner" --owner-meta "$marker" \
  --firecrawl 'https://status.example.com/health' \
  --also-page 'https://status.example.com/maintenance' \
  --also-page 'https://status.example.com/releases' \
  --state-dir "$HOME/service-watch"
```

For Crawl4AI, replace `--firecrawl` with `--crawl4ai`. From a trusted
[Desktop session](#select-the-approved-port-through-desktop), pass the
same page options to `run_monitor` with a separate private directory.

Workbench checks the list in order. It waits one second after each successful
conversion before checking the listener for the next page. Every GET uses
the original port. Desktop mode rechecks the original approval before each
GET, after the response and after conversion. The first failure stops the
run, including redirects, rate limits and marker mismatches. Remaining
pages are skipped and all previous fingerprints stay in place.

On success, `pages` contains one `markdown_sha256` and `changed` pair per
URL in command order. No URLs appear in the report. On the first run,
all change flags are null. Later, the top-level `changed` is true and the
command exits with code 3 if any page changed. Otherwise it returns false
and exits with code 0. Match the results to the command order, even after
reordering pages. The private `markdown.sha256` file holds one record per
URL, updated together after the entire set succeeds. Reordering preserves
the comparisons. Adding, removing or replacing a URL needs a new directory.

### Verify delivery with the real interval

In a disposable Linux ARM64 guest with Docker Compose and changedetection.io
0.71.3, the [real-interval test](../../tests/integrations/monitor/test_monitorserver215.py) ran the
normal Desktop-approved command with two checks, an unmodified 300-second
delay, and the same gateway port in `proxies.json`. The HTTPS service saw
both requests. The report contained one text change and ended paused.
A separate API check read the stored history.

To repeat on an isolated test machine with the images already loaded,
use a non-root account authorized to run Docker. Each line starts local
services and temporary HTTP fixtures. The last line requires at least
five minutes. Set `IMAGE_ID` to the reviewed local changedetection.io image
ID described under [Run a bounded series](#run-a-bounded-series).

```sh
PWB_MONITOR_SERVER_TEST=firecrawl python -m unittest tests.integrations.monitor.test_monitorserver215.Installed
PWB_MONITOR_SERVER_TEST=crawl4ai python -m unittest tests.integrations.monitor.test_monitorserver215.Installed
PWB_MONITOR_REAL_WAIT=1 PROXY_WORKBENCH_TEST_CHANGEDETECTION_IMAGE="$IMAGE_ID" python -m unittest tests.integrations.monitor.test_monitorserver215.RealInterval
```

### Two snapshots in one second

The offline changedetection.io worker can process the same text twice in
one second without adding a duplicate. For changed content in that same
second, the worker waits until the next timestamp before writing. A
backward or stalled clock still stops the write. This wait never repeats
a page request and does not change the configured checking interval.

## Verification scope

`python -m unittest tests.integrations.monitor.test_change_monitor138 tests.integrations.monitor.test_change_monitor162 tests.integrations.monitor.test_monitor175 tests.integrations.monitor.test_monitor182 tests.integrations.monitor.test_monitor_watch183 tests.network.test_change_monitor193 tests.integrations.monitor.test_monitor196 tests.integrations.monitor.test_monitor199`
checks file contents, permissions, refusal of unsafe destinations and CLI
preparation against a live loopback personal listener. The Crawl4AI tests
exercise an actual HTTPX CONNECT refusal on loopback, use synthetic responses
and substitute the worker and SDK interfaces. The Podman probe above is
the separate check for the installed SDK. The Firecrawl tests terminate a
real HTTPS tunnel on loopback with a temporary test CA, serve synthetic HTML
and substitute the Podman process. The image build and probe check the Go
converter separately. The state tests invoke the CLI repeatedly with a
synthetic page and worker, checking permissions, locking, refusal handling
and recovery after a failed atomic replacement.

The Desktop tests use the actual owner HTTP handler with synthetic access
selection, a non-forwarding loopback TLS service and a substitute worker.
They check both converters, rejection before CONNECT, changes after the GET
and conversion, private exports and preservation of the last good digest.
Page-set tests use the loopback HTTPS fixture with a substitute worker,
clock delay and Desktop approval. They check request order, independent
comparisons, changed ports, early refusal and atomic state updates.

In an isolated Linux ARM64 guest with Docker 28.5.2 and Compose 2.40.3,
[the CLI](../../tests/proxies/own/test_monitor_compose197.py) checked a synthetic HTTPS
service, connected a real personal listener and compared two different
versions of the page through that port. The installed Crawl4AI 0.9.0
converter and the compiled Firecrawl Go converter each detected the change.
Stopping the listener prevented a third read and kept the prior digest.
The test used temporary client credentials and a non-forwarding loopback
endpoint. The images were assembled from local inputs. See the [separate HTTP service run](#run-the-self-hosted-http-servers-with-compose).

A separate ARM64 Linux guest with only loopback ran Compose 2.40.3 and
changedetection.io 0.71.3. After `up --wait`, the monitor API confirmed the
pause and zero watches. The built-in HTTP client used the mounted proxy list
to fetch two different versions of a synthetic page through the Workbench
personal listener. A local fixture supplied the upstream address and handled
requests without forwarding. Both requests returned 200 and `down` removed
the container. Scheduled checks, notifications and external pages were
outside this test.

For the prepared-watch flow, the loopback-only ARM64 guest ran the CLI
against the Desktop HTTP fixture and two synthetic HTTPS pages. Two
successive Compose launches of 0.71.3 with the same datastore returned
exactly two watches via the local API, each paused and bound to
`workbench-personal` with `html_requests`. The global pause remained on
and the server observed only the two CLI marker checks.

For the [bounded series](#run-a-bounded-series),
`python -m unittest tests.integrations.monitor.test_desktopwatch208` checks consent, count,
intervals, Desktop refusal, listener loss, a changed marker and HTTP 429.
In a loopback-only Linux ARM64 guest the additional
[installed test](../../tests/integrations/monitor/test_desktopwatch208.py) used Docker 28.5.2,
Compose 2.40.3 and changedetection.io 0.71.3. It used a synthetic Desktop
selection, an actual Workbench personal listener and a local HTTPS fixture.
After admission, three GETs returned two distinct versions. The client's
API returned both expected text snapshots, one paused watch and a global
pause. Bringing up the UI added no tunnel. The test intercepted the two
300-second sleeps, so it did not measure elapsed scheduling time.

For [two trusted networks](#keep-one-port-across-two-trusted-networks),
`python -m unittest tests.integrations.monitor.test_changemonitor209` exercises the CLI with
a real Desktop listener, two loopback TLS peers and synthetic network
readings. It substitutes the Markdown converters, verifies both settings
and fingerprints across a switch and checks the settled byte totals. A
wrong port or access, an unknown network, a change during a check or
between checks and HTTP 429 each stop the run. The separate installed
test ran two two-check series in a loopback-only Linux ARM64 guest with
changedetection.io 0.71.3 and Docker Compose. Both used the same port,
separate paused datastores and the carried byte allowance. It intercepted
the 300-second waits.

The installed converter test ran a second isolated Linux guest with
the Firecrawl Go converter and Crawl4AI SDK under Compose. It detected
the changed test page with the same state directory and gateway port
after reassignment, retained the byte allowance and rejected the old
access ID. This covered the local conversion workers only.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
