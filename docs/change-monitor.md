# Monitor your own pages with changedetection.io

Use a dedicated **personal gateway** for an authorized monitoring job on a
trusted machine. Workbench keeps the upstream password. The exported
[changedetection.io proxy list](https://github.com/dgtlmoon/changedetection.io/wiki/Proxy-configuration)
contains one fixed HTTP loopback endpoint. It contains no upstream addresses,
credentials, watched pages or direct fallback. A monitor still needs to
select that entry for each watch.

## Verify the listener

In [My proxies](personal.md), start the personal gateway for one checked
account. Copy its current port. Keep Workbench open. Do not select the
main gateway, a group port or a shared LAN endpoint. Run the following in a
POSIX shell from the Workbench checkout and enter the port when prompted.

```sh
umask 077
read -r personal_port
python -m proxy_workbench change-monitor --personal-port "$personal_port" --confirm-personal
```

With no output option, this checks readiness only. Each invocation makes
one direct, unauthenticated `GET /status` request to the selected port on
`127.0.0.1`. It expects one available route, the default binding, no published
generation and an empty upstream list. This check never contacts a watched
site. The optional `--reuse-seconds` accepts 60 to 86400 seconds, default 300.

**Check the port yourself in Workbench.** A local program can imitate status
counters, so the result reports `identity_verified: false`. Any process in the
same network namespace can use the listener while it is running. Stop the
monitor before closing or restarting the listener.

## Run locally with Compose

Use **native Docker Engine on Linux** on a trusted machine. The
[Compose example](../integrations/changedetection/compose.yaml) uses
[host networking](https://docs.docker.com/engine/network/drivers/host/)
to reach the same loopback listener. This also exposes host network services
to the container. A default bridged container has its own loopback. Keep the
Workbench gateway bound to `127.0.0.1`. Run the monitor as a non-root user.

Have the trusted [0.71.3 release](https://github.com/dgtlmoon/changedetection.io/releases/tag/0.71.3)
image available locally as `dgtlmoon/changedetection.io:0.71.3`. The template
disables pulls and version checks. Use a clean shell, since exported variables
take precedence over the generated settings.

```sh
unset MONITOR_UID MONITOR_GID MONITOR_DATA MONITOR_PROXIES MONITOR_UI_PORT COMPOSE_PROJECT_NAME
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
tokens and page history in the datastore. The command never starts Docker.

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

## Reuse the same listener

For a **native Crawl4AI worker** on this machine, adapt the
[per-run proxy configuration](https://docs.crawl4ai.com/advanced/proxy-security/).
Pass the verified URL through `ProxyConfig` and keep the page selection in your
own application.

```python
from crawl4ai import CrawlerRunConfig, ProxyConfig
from proxy_workbench.change_monitor import prepare

def monitoring_config(personal_port):
    address = prepare(personal_port, confirmed=True)["url"]
    return CrawlerRunConfig(proxy_config=ProxyConfig(server=address))
```

Use the result as the `config` argument for the single approved request.

For **self-hosted Firecrawl** workers that already share the same loopback
namespace, supply the [proxy server setting](https://github.com/firecrawl/firecrawl/blob/main/apps/api/.env.example)
to the API and Playwright processes that use it. Keep their listeners private.
The [upstream Compose file](https://github.com/firecrawl/firecrawl/blob/main/docker-compose.yaml)
shows which services consume this setting. Its default bridge cannot use the
host's loopback address.

```sh
python -m proxy_workbench change-monitor --personal-port "$personal_port" --confirm-personal &&
  export PROXY_SERVER="http://127.0.0.1:$personal_port"
```

Use a dedicated shell and clear `PROXY_SERVER` after launching those processes.
No proxy username or password is required.

## Verification scope

`python -m unittest tests.test_change_monitor138 tests.test_change_monitor162`
checks file contents, permissions, refusal of unsafe destinations and CLI
preparation against a live loopback personal listener.

A separate ARM64 Linux guest with only loopback ran Compose 2.40.3 and
changedetection.io 0.71.3. After `up --wait`, the monitor API confirmed the
pause and zero watches. The built-in HTTP client used the mounted proxy list
to fetch two different versions of a synthetic page through the Workbench
personal listener. A local fixture supplied the upstream address and handled
requests without forwarding. Both requests returned 200 and `down` removed
the container. Scheduled checks, notifications and external pages were
outside this test.
