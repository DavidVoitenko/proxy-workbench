# Proxy Workbench panel in Home Assistant

[Русский](home-assistant.ru.md)

[The local app](../../integrations/home-assistant/proxy_workbench) shows the number of fresh results, the shortfall below the configured minimum, and the queue load in the Home Assistant sidebar. It is read-only. Running checks, issuing addresses, and managing jobs are not available from the panel.

## Snapshot from LXC

In a [standard Proxmox installation](../gateway/proxmox.md#снимок-для-home-assistant), the API listens only inside the guest. In this case, use a local snapshot. You need Home Assistant with Supervisor on amd64 or aarch64.

1. Complete step 1 of the installation below. In the settings, keep only `port` and `minimum`. Remove the `workbench_ipv4` field completely if it is already filled in. The port is not used when reading a file.
2. Copy the exported `snapshot.json` to `app_configs/local_proxy_workbench/snapshot.json`. Start the add-on and enable **Show in sidebar**. Open **Proxy Workbench** as an administrator.
3. Verify the snapshot timestamp in UTC and the counters. The panel re-reads the file every 30 seconds while the tab is open. For new data, replace the file manually with a fresh export. One hour after the export time, the panel hides the numbers. The timestamp at the bottom of the page refers to the page refresh.

In this mode, the key, HTTPS, and job monitoring are not used. The snapshot is unsigned. Transfer it only from your own trusted guest. When an IPv4 address is specified, the panel uses HTTPS exclusively, even if the connection is unavailable.

## What you need for live data

- Home Assistant with Supervisor and support for local apps on `amd64` or `aarch64`.
- An **internal HTTPS Workbench service** already reachable from the container. The certificate must include its private IPv4 address in the IP SAN field. The service must accept that address in the Host header. A plain HTTP server on `127.0.0.1` of another computer is not suitable. The app does not change Workbench network settings.
- A dedicated [Workbench API](api.md) key with the `read.status` permission. On a network address, Workbench requires a key even for status checks. Do not use an administrative key or a gateway password.

## Local app package

If you already have a ZIP from a trusted source, proceed to installation. To build the package yourself, run the following in the Workbench source root on a computer with Python 3.11 or newer:

```sh
python3 integrations/home-assistant/package.py
```

For both profiles, the packager converts CRLF line endings to LF inside the ZIP. The source files remain unchanged.

The settings, key, and certificate files must be regular files. If a file
is replaced or modified while being read, the panel aborts loading.
Finish writing and restart. On Windows, reading local files with CRLF is
supported when preparing and validating the configuration. The add-on
itself runs inside the Home Assistant container.

The command creates `proxy_workbench-0.5.2.zip` in the current directory and prints its SHA-256 checksum for verification after transfer. To use another existing directory, pass `--output-dir DIR`. An existing file with the same name is not overwritten. The ZIP contains a single `proxy_workbench` folder with the manifest, container build sources, instructions, license, and translations. Key files, snapshots, and local settings are not included in the package. Access to the Core API is disabled by default.

## Installation

1. Unpack the ZIP on your computer and copy the entire `proxy_workbench` folder into `local_apps/proxy_workbench` (or use `integrations/home-assistant/proxy_workbench` from source; check that `config.yaml`, `Dockerfile`, `panel.py`, and `translations/` sit inside it with no extra nesting). In **Settings → Apps → Install app**, check for updates, select **Proxy Workbench** under local apps, and install it. Supervisor builds the image on the device and needs access to the container registry, the Python base image, and the Docker CLI image with Buildx. See [the official installation guide](https://contributors.home-assistant.io/apps/first-app/).
2. Configure the app: set `workbench_ipv4` without a scheme or port (only 10/8, 172.16/12, or 192.168/16, excluding the Supervisor address), the HTTPS `port`, and the desired `minimum`. Place a `workbench.key` file containing a single key line with no `Bearer` prefix in [the app configuration directory](https://contributors.home-assistant.io/apps/guides/options/) `app_configs/local_proxy_workbench` (and optionally the public `workbench-ca.pem` of your private CA, never its private key). Restrict access to the directory and backups. Other apps with access to all configurations can read these files.

   ```yaml
   workbench_ipv4: "192.168.10.8"
   port: 8765
   minimum: 5
   ```

3. Save the settings, start the app, and enable showing it in the sidebar. After replacing the key, certificate, or address, restart the app. When switching servers, make sure the key belongs to that server.

## Panel labels

The panel text is in Russian. This guide uses English names for these labels:

| In this guide | On the panel |
| --- | --- |
| Setup check | Проверка установки |
| Check API again | Проверить API снова |
| Not yet | Пока нет |
| Available now | Доступно сейчас (in snapshot mode: `Доступно на момент снимка`) |
| Shortfall | Не хватает (in snapshot mode: `Не хватало`) |
| Queue slots used / Capacity | Занято мест в очереди / Вместимость (`Очередь` with `Нет данных` appears only on a queue read error) |
| Selected jobs and personal pool | Выбранные задания и личный пул |
| Needs refill | Нужно пополнить |

## Updating an installed app

1. Save a backup of the app together with its configuration. Note the version and active profile. When updating the events profile, choose the package built with `--events`.
2. Stop the add-on. Move the old `proxy_workbench` folder outside the local apps directory. Put the new folder from the ZIP in its place. Keep the same folder name and leave `app_configs/local_proxy_workbench` unchanged. You do not need to uninstall the app.
3. Check for updates in the app store. On the **Proxy Workbench** card, verify the new version number, select update, and wait for the build to finish. If the version number is unchanged and you need to rebuild the same sources, use the rebuild action in the app menu. If the build fails, check the log and the availability of the base image.
4. Start the add-on and reopen it from the sidebar. Check **Setup check**, the minimum, and the data from the selected source. To roll back, restore the previous directory and the backup.

## Setup check

Open **Proxy Workbench** as an administrator and look at **Setup check** at the bottom. After changing settings, restart the add-on. After replacing a snapshot, refreshing the page is enough. No extra permissions or browser access to Workbench are required for this check.

| Indicator | What to check |
| --- | --- |
| Panel (`Панель`: `Работает`) | The app's internal HTTP server is responding. The data source status is shown separately. |
| Settings (`Настройки HTTPS` / `Настройки снимка`: `Приняты`) | The app read its parameters on startup. For HTTPS, it also loaded the key and the trusted certificate store. If this check fails, the `Настройки` row shows the file or parameter hint; fix it and restart the app. |
| API (`API`: `Доступен`) | A service status response was received. Even with this response, a publication may still be missing. On denial, check `read.status`; on a TLS error, check the certificate and IP SAN. |
| Watch / Jobs / Personal pool (`Наблюдение`, `Задания`, `Личный пул`) | Three separate rows. Wait for the first background poll. Job and pool requests are checked independently. If one fails, check the corresponding permission, IDs, and key scope. Combined monitoring counters are only available after both requests succeed. |
| Snapshot (`Снимок`: `Актуален`) | The export timestamp is less than an hour old. For an expired file, export it again. On a read error, check the format and the clocks on both devices. |
| Events (`События`) | Disabled by default. "Allowed by app" means events were requested, the events profile is installed, and the Supervisor token is available. Delivery to Core and rule triggering are not confirmed by this. Real delivery errors are shown separately. |

The image includes a Docker `HEALTHCHECK`. Every 30 seconds, the command `python3 -I -B /opt/proxy_workbench/panel.py --healthcheck` inside the container requests `GET http://127.0.0.1:8099/healthz`. A `200` response with the single line `ok` exits with code 0; a failure exits with 1. The check does not read settings or snapshot files, does not poll the API, and does not send events. Data source errors leave the panel available for diagnostics.

## Reconnecting

When the Workbench status request fails, the panel hides the previous summary numbers. It shows the time of the last successful API response since the add-on started, or "Not yet". Check the **API** row. If you changed the key or certificate, restart the add-on. For an ordinary connection interruption, bringing the HTTPS service back on the same address and port is enough.

Leave the tab open for an automatic retry after 30 seconds, or click **Check API again**. The first retry after an error can bypass the 10-second cache. Repeated clicks reuse the shared result. After a successful response, fresh numbers or the publication status itself will return. Job and pool monitoring continues its own polling. There is no fallback to a snapshot on failure.

The link works within the current Ingress session. If Ingress itself fails, reopen the add-on from the sidebar. Do not save or share the session URL. The panel verifies the direct Supervisor connection address. If `X-Ingress-Path` is provided, the app validates its format and accepts the page path either with or without that prefix. Spoofing `X-Forwarded-For` does not grant access.

## How to read the indicators

The panel refreshes every 30 seconds. In live HTTPS mode, the overall service summary is served from cache for 10 seconds after a request. In snapshot mode, `snapshot.json` is re-read on each page load. On each page load, the jobs and personal pool block shows the result of the latest background poll without this delay. The timestamp at the bottom is the time the summary was retrieved in UTC. It is not the proxy check time.

- **Available now** comes from `GET /v1/health`. Zero with a healthy publication means there are no fresh entries. A missing or corrupted publication is indicated separately. On error, the old number is not substituted.
- **Shortfall** is the difference between the minimum and the number of fresh entries, when positive. The panel does not check actual website reachability.
- **Queue slots used / Capacity** from `GET /v1/queue` applies to the entire service. Paused jobs occupy slots. When the breakdown is available, **Queued** (`Ожидают`), **Running** (`Выполняются`), and **Paused** (`На паузе`) are shown too; if not, only the depth and capacity appear. A failure to read the queue shows **Queue** (`Очередь`: `Нет данных`) and does not hide a healthy pool summary.

Only fixed labels and validated numbers are sent to the browser. The panel does not forward browser headers to Workbench and does not expose the service address, proxies, generation names, key, or error text. Requests to the service use fixed paths. Redirects are not followed. On an HTTPS error, check the certificate and IP SAN. On an API denial, check the key and the allowed server address.

## Monitoring your jobs and personal pool

By default, a summary of the whole service is shown. Enable separate monitoring if you want to see which of your jobs are still running and how many members a specific pool is short of. This requires working [Workbench API](api.md) routes and a key with the `read.status`, `jobs.read`, and `pools.read` permissions. Restrict the key to the needed collections and pool. Do not pass it to automations.

1. Copy [the example settings](../../integrations/home-assistant/watch.example.json) to `app_configs/local_proxy_workbench/watch.json`. Replace the example IDs with your own.
2. In `jobs`, list from 1 to 50 distinct IDs of the form `job-` followed by 16 lowercase hexadecimal digits. In `pool`, specify the ID of one existing pool in a private collection. The pool and jobs are chosen independently. The add-on does not automatically determine which job refills that pool.
3. Choose `stale_seconds` from 90 to 3600 seconds. The default threshold is 180 seconds. Leave `events` as `false` if the panel alone is enough.
4. Restart the app. To resume monitoring after a Home Assistant reboot, enable start on boot for the app.

After startup, the add-on performs the first poll and then waits 60 seconds after each cycle. An open tab is not required. The **Selected jobs and personal pool** block shows the date and time of the last complete request in UTC.

- `GET /v1/jobs/progress?ids=…` returns aggregate counters for visible jobs. Entries with denied access or a missing record are counted as unavailable. The processed items count includes failed and blocked checks. Paused, queued (including newly created jobs), running, and succeeded jobs are shown separately. The problem outcomes group includes partial, cancelled, failed, and timed-out jobs.
- `GET /v1/pools/{id}/status` provides the pool target `desired` and the number of serving members `served`. **Needs refill** shows `shortfall`, which is the positive difference between these values or zero. This is an independent indicator. It is not derived from the number of completed checks or the `minimum` threshold of the public publication. A public pool is rejected.
- If one of the requests is unavailable, old counters are hidden on the next page refresh. Once access is restored, they return on the first page refresh after a successful poll. Once the threshold elapses after the last complete request, the panel marks the data as stale. If no successful read has occurred yet, the date remains unknown. This is the age of the poll, not the age of individual measurements.

Inside the app's private `/data` directory, a single atomically replaced file stores the timestamp, summary numbers, the last confirmed notification state, and a checksum. Job names, their IDs, addresses, and keys are never written to this file. After a restart, the date and notification state are restored only if the monitoring settings, service, and key match. A corrupted record is ignored. Counters reappear once new data is received. Delete `watch.json` from the configuration and restart the app to stop polling.

## Automation on problems

A standard installation does not request access to Home Assistant Core. Sending events requires a separate administrator decision. The installation option below grants the app access to the Core API. Use it only in a trusted installation.

1. Run `python3 integrations/home-assistant/package.py --events` and use `proxy_workbench-events-0.5.3.zip` when installing or updating. In it, [the events manifest](../../integrations/home-assistant/config-events.yaml.example) is already saved as `config.yaml`. Both `homeassistant_api` and start on boot are enabled. The slug matches the base variant, so keep only one profile in the local apps directory.
2. Create an automation in Home Assistant, open the YAML editor, paste [the ready-made rule](../../integrations/home-assistant/automation.yaml) in full, and save. It describes a single automation.
3. Set `"events": true` in `watch.json` and restart the app. Neither the target address nor the Workbench key is placed into the rule.

The add-on sends the `proxy_workbench_attention` event to the internal Core API through Supervisor. The event contains `state`, `sampled_at` in Unix seconds or `null`, and numeric counters only on a complete poll. External webhooks are not used.

| State | Rule action |
| --- | --- |
| `attention` | Shows the pool shortfall and the number of stopped, paused, or unavailable jobs |
| `unavailable` | Suggests checking access and monitoring settings |
| `stale` | Warns that the last complete summary is stale |
| `ok` | Clears the previous notification |

The first healthy poll does not trigger a notification. After that, an event is sent on state transitions. A failed send is retried on the next poll if the problem persists. The rule updates a single local notification. It does not refill the pool or modify jobs. A stopped app cannot report that it has stopped. To disable sending, set `events` back to `false` and restart the app. To remove Core API access, switch back to the base manifest.

## Disabling and rolling back

To switch back to snapshots, remove the IPv4 parameter, save the settings, and restart the add-on. For live data, restore the address and HTTPS settings. To disable the panel completely, turn off the event automation, start on boot, and sidebar display, then stop the app. To roll back to a previous version, keep a backup of the app with its configuration and the previous source directory before updating. Restore the directory and restore the app from the backup. When removing permanently, revoke the dedicated Workbench key if one was used.

## What is tested

Run from the project root in an environment with the test dependencies installed.

```sh
python -m unittest tests.proxies.export.test_home_assistant135 tests.proxies.export.test_home_assistant153 tests.project.test_ha_setup184 tests.workspace.test_homeassistant201
```

The check starts the app and the Workbench HTTPS API on loopback with a temporary database, certificates, and a read key scoped to a collection and pool. Over HTTP, it verifies publication updates, pausing a job, changing the pool target, stopping the API, restarting the app during an outage, and reconnecting. To speed up the test, the pause between polls is shortened and the overall summary is refreshed forcibly. A local receiver verifies the `attention` → `unavailable` → `ok` event requests. In addition, it checks that no secrets appear in the output, snapshot replacement and expiration, and refusal to fall back to a snapshot when HTTPS configuration fails.

The setup test checks the `/healthz` response and failure when the panel is stopped, denial of page access over loopback, configuration errors, separate job and pool read results, and event statuses.

The package test runs packaging for both profiles, verifies the ZIP contents, and unpacks the base app in place of previous sources in test directories. An HTTP server is started from the unpacked code with preserved settings. A local HTTP proxy reproduces Ingress path forwarding. It verifies rejection of spoofed addresses and prefixes, loss of the HTTPS API, and retrying from the panel after the API returns.

### Verification with Supervisor

[A separate test](../../tests/project/test_supervisor215.py) passed in a disposable Linux ARM64 VM with no external network adapter. It ran components of [Supervisor 2026.12.4](https://github.com/home-assistant/supervisor/releases/tag/2026.12.4) from the official image, Docker 28.5.2, and Buildx. The Python image was served by a local Docker Registry. The VM used an empty data directory and its own Docker instance. For this check, free-space, internet-access, and Supervisor/plugin update checks were disabled. Leave them enabled on a production installation.

- The local store discovered the unpacked package. Through the Supervisor REST API, version 0.5.2 was installed, the minimum was set to 9, the panel was started, and an update to the 0.5.3 events profile was performed. Both images were built from the ZIP with the standard Dockerfile. Both containers reached `healthy` status. During updates and shutdown, the process exited with code 0.
- In both profiles, `/ingress/panels` returned an active panel for administrators only. The display setting was configured inside Supervisor. Without a session, Ingress returned 401; for a regular user, 403; for the owner, 200. The page retained the minimum of 9 and a shortfall of 7 with two available entries from the snapshot. The `/config` directory was mounted read-only, and no host ports were published.
- The users and snapshot are synthetic. The VM did not boot Home Assistant OS or Core. On your device, look at login, the sidebar toggle, and opening the panel in the sidebar menu, as well as event delivery and automation execution.

To reproduce, you need a separate lab with the specified versions and an internal `hassio` network. Pass the test into a clean Supervisor container as `/cases/test_supervisor215.py`, both ZIPs as `/cases/app.zip` and `/cases/events.zip`, along with the standard data, socket, and Docker directories of that VM. Inside the container, run `PWB_SUPERVISOR_LAB=1 python3 -B /cases/test_supervisor215.py` instead of the standard Supervisor process. The test controls Docker and installs both profiles. Do not attach the Docker socket or data of a production system to it. During normal test runs outside the lab, this check is skipped.

[Ingress](https://contributors.home-assistant.io/apps/guides/ingress/) uses port 8099 only inside the container. The panel is accessible only through Supervisor and is declared for administrators. From `127.0.0.1`, only `GET /healthz` is additionally accessible. [The app configuration](https://contributors.home-assistant.io/apps/reference/configuration/) publishes no host ports and does not request Supervisor control.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
