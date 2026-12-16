# Monitor your own pages with changedetection.io

Use a dedicated **personal gateway** for an authorized monitoring job on a
trusted machine. Workbench keeps the upstream password. The exported
[changedetection.io proxy list](https://github.com/dgtlmoon/changedetection.io/wiki/Proxy-configuration)
contains one fixed HTTP loopback endpoint. It contains no upstream addresses,
credentials, watched pages or direct fallback. A monitor still needs to
select that entry for each watch.

## Verify the listener and create the file

1. In [My proxies](personal.md), start the personal gateway for one checked
   account. Copy its current port. Keep Workbench open. Do not select the
   main gateway, a group port or a shared LAN endpoint.
2. Use a fresh private directory. The following commands run from the
   Workbench checkout in a POSIX shell. Enter the port from the first step.

```sh
umask 077
read -r personal_port
monitor="$(mktemp -d "$HOME/monitor.XXXXXXXX")"
mkdir "$monitor/datastore"
export MONITOR_DATA="$monitor/datastore"
export MONITOR_PROXIES="$monitor/proxies.json"
export MONITOR_UID="$(id -u)" MONITOR_GID="$(id -g)"

python -m proxy_workbench change-monitor --personal-port "$personal_port" \
  --confirm-personal --output "$MONITOR_PROXIES" --reuse-seconds 300
```

Omit `--output` to check only. The command makes one direct, unauthenticated
`GET /status` request to the selected port on `127.0.0.1`. It expects one
available route, the default binding, no published generation and an empty
upstream list. The listener must not request authentication. The check never
contacts a watched site. The proxy reuse interval accepts 60 to 86400 seconds.

**Check the port yourself in Workbench.** A local program can imitate status
counters, so the result reports `identity_verified: false`. Any process in the
same network namespace can use the listener while it is running. Stop the
monitor before closing or restarting the listener. If the port changes, use
a new private output directory and update `MONITOR_PROXIES` before recreating
the monitor. Existing files are never replaced.

## Run locally

For a native changedetection.io installation, create the file as
`proxies.json` in its datastore while the monitor is stopped. Start paused
with the UI bound to loopback. Review the existing watches before enabling
any checks.

For **native Docker Engine on Linux**, the [Compose example](../integrations/changedetection/compose.yaml)
uses [host networking](https://docs.docker.com/engine/network/drivers/host/)
so the monitor can reach the same loopback listener. This also exposes host
network services to that container. Use a trusted local image on a trusted
machine as a non-root user. A default bridged container has its own loopback.
Use native processes when the monitor cannot share the host loopback safely.
Keep the Workbench gateway bound to `127.0.0.1`.

The example expects the [0.71.3 release](https://github.com/dgtlmoon/changedetection.io/releases/tag/0.71.3)
image to be present locally. It disables image pulls and version checks, mounts
the proxy file read-only and uses a separate writable datastore. It initializes
a new store with [demonstration watches disabled](https://github.com/dgtlmoon/changedetection.io/blob/0.71.3/changedetectionio/store/__init__.py)
and starts [paused on loopback](https://github.com/dgtlmoon/changedetection.io/blob/0.71.3/changedetectionio/__init__.py).

```sh
stack=integrations/changedetection/compose.yaml
docker compose -f "$stack" config --quiet
docker compose -f "$stack" up -d monitor
```

Open [the local monitor](http://127.0.0.1:5050). While paused, add only a
page you own, choose the HTTP requests backend and select **Workbench personal**
for that watch. Set a conservative check interval. Confirm the selected route
before resuming. Pause and investigate access refusals or errors.

```sh
docker compose -f "$stack" down
```

This leaves the private datastore in place. Stop the personal gateway in
Workbench when finished.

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

`python -m unittest tests.test_change_monitor138` checks the exported structure,
local status validation, credential isolation and exclusive publication with
synthetic inputs. Compose configuration was rendered offline. No container,
third-party worker or real monitoring job was started.
