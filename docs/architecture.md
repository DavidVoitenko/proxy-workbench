# Where things are

One folder for one subject. This page says what is in each folder, which folder may use which, and where a new file goes.

## The repository

| Folder | What is in it |
| --- | --- |
| `proxy_workbench/` | The program in Python |
| `native/android-vpn/` | The Android application: pages in Java (`src/`), the engine in Go (`engine/`) |
| `native/` | Helpers for Windows, macOS and Linux |
| `frontend/` | Sources of the page. `frontend/build.py` puts them together in `proxy_workbench/ui/` |
| `tests/` | Tests of the program, in the same folders as the program |
| `integrations/` | Extensions for other programs: browsers, Home Assistant, n8n and others |
| `packaging/` | Builds, checks of builds and releases |
| `docs/`, `examples/` | Guides and ready files |

## Who may use whom

The folders of `proxy_workbench/` stand on four steps. A module may import from its own step and from the steps below it, never from above.

| Step | Folders | Role |
| ---: | --- | --- |
| 4 | `web`, `cli`, `desktop` | What a person sees: the page, the commands, the window and the tray |
| 3 | `reports`, `workspace`, `integrations` | What puts several subjects together |
| 2 | `proxies`, `gateway`, `vpn`, `unblock`, `network`, `sites`, `delivery` | The subjects themselves |
| 1 | `base` | What everything stands on |

An import inside a function may go up, for example when a command starts the page. The imports on load that broke this rule on the day of the move are listed in [known_imports.json](../packaging/layout/known_imports.json). A test lets the list become shorter, not longer.

## The folders of the program

<!-- folders: written by packaging/layout/move.py -->

| Folder | What is in it |
| --- | --- |
| `base/` | What everything stands on: paths, language, errors, files, TLS, secrets |
| `base/storage/` | The SQLite database: connections, schema, backups, retention |
| `proxies/sources/` | Where proxies come from: catalog, collection, import, blocklists |
| `proxies/checks/` | The check engine: probes, the pipeline, profiles, geography |
| `proxies/checks/geography/` | Where an address stands: databases of countries and regions |
| `proxies/jobs/` | The queue of checks, its runner, schedules and watchers |
| `proxies/results/` | Reading what was measured: quality, quick find, marks |
| `proxies/health/` | How services answer over time: outages, pauses, digests |
| `proxies/history/` | Old results: partitions, compression, archive, orphans |
| `proxies/own/` | The person's own proxies: checks, ports, schedules |
| `proxies/own/search/` | Private queues and saved selections of own proxies |
| `proxies/providers/` | Sellers of proxies: accounts, budgets, replacements |
| `proxies/export/` | Files, formats and events that leave the program |
| `gateway/` | The rotating proxy on this computer, group ports, metrics |
| `gateway/rotation/` | Pools, their limits and the automatic change of the exit |
| `gateway/allowlist/` | A list of allowed sites from what the ports have really used |
| `vpn/` | The pinned core, exits, policies, observations |
| `vpn/clients/` | Profiles for other clients, applications and encrypted nodes |
| `vpn/devices/` | Phones and other devices: Android over USB, kits |
| `vpn/linux/` | Linux services, firewall, NetworkManager |
| `vpn/policy/` | What goes through the VPN and what past it: rules and their review |
| `vpn/macos/` | The macOS service and routes of applications |
| `vpn/windows/` | Windows services, connections and routes of applications |
| `vpn/sharing/` | Private subscriptions: grants, invitations, usage |
| `vpn/ssh/` | The person's own SSH servers and local ports through them |
| `vpn/wireguard/` | WireGuard profiles, registration, local ports |
| `unblock/service/` | "Internet": one connection, its jobs and actions |
| `unblock/service/controls/` | What a person presses around a connection: a pause, the previous server, the last countries, back to the usual settings, how long it was |
| `unblock/service/one_site/` | One site: which server opens it, and whether it needs the VPN at all |
| `unblock/service/checkup/` | Is everything all right: a look at the computer and the network, a sign-in page, a break, programs and browsers past the VPN, hosts the program contacted, and local repairs |
| `unblock/service/incoming/` | Keys and files brought in from outside: clicked server links, OpenVPN and WireGuard files, and offline kits |
| `unblock/service/quality/` | How well a server carries the traffic: choosing for video, calls, games or AI, trial calls, and UDP packet loss |
| `unblock/connection/` | The running core, the whole-computer mode and [its lasting helper](development/whole-computer-helper.md), local ports |
| `unblock/nodes/` | Servers as data: links, formats, storage, profiles |
| `unblock/ways/` | Ways around a block: Tor, WARP, Psiphon, DNS, CDN, allowlists |
| `unblock/servers/` | The person's own server: installation, address, clouds |
| `unblock/sharing/` | Handing access over: a phone, a friend, another computer |
| `unblock/diagnosis/` | What this network blocks, and reports about it |
| `unblock/terminal/` | The command line of `proxy-workbench unblock` |
| `network/` | This computer's network: system proxy, trusted networks, modems, routers |
| `network/corporate/` | Corporate certificates, PAC files, Kerberos |
| `network/dns/` | Choice of DNS and the local DNS lab |
| `network/trusted/` | Trusted networks and modems, and the watch over them |
| `sites/` | Checks of the person's own sites: browser, integrity, IPv6, signatures |
| `sites/regions/` | How a site looks from regions: presets, redirects, HAR |
| `delivery/` | Signed files: kits without internet, wheels, proofs of releases |
| `delivery/catalog/` | The signed catalog of programs and their downloads |
| `reports/` | Explanations for people: doctor, evidence, drafts of issues |
| `workspace/` | The data folder as a whole: plan, move, transfer, upgrade |
| `integrations/` | Adapters for other programs |
| `integrations/dev/` | Developer tools: git, pip, npm, Docker |
| `integrations/gallery/` | The gallery of profiles and its signatures |
| `integrations/mcp/` | Model Context Protocol: clients and the status server |
| `integrations/monitor/` | changedetection.io, Firecrawl, Crawl4AI |
| `integrations/proxybroker/` | Compatibility with ProxyBroker 0.3.2 |
| `integrations/scrapoxy/` | Migration from Scrapoxy and its ports |
| `integrations/telegram/` | Proxies for Telegram |
| `desktop/` | The application on the computer: one instance, tray, login, sleep |
| `desktop/updates/` | How the application and portable copies update themselves |
| `web/` | The server of the page and what stands behind its panels |
| `web/api/` | The local HTTP API, version 1 and the older routes, keys, teams |
| `cli/` | Commands of `proxy-workbench` |

<!-- end of folders -->

Data of the program lies beside the code: `data/`, `ui/` (the page), `tray/` (pictures of the menu bar).

A folder does not repeat its name in the names of its files: the core of the VPN on Windows is `vpn/windows/core.py`. No folder has more than 40 modules.

## Where to start

| You want to change | Look at |
| --- | --- |
| The big button and the search for a way | `unblock/service/auto.py`, `unblock/service/steps.py` |
| One way around a block | `unblock/ways/` |
| How a proxy is checked | `proxies/checks/`, first `engine.py` and `proxies/checks/probes.py` |
| Where lists of proxies come from | `proxies/sources/catalog.py` |
| The rotating proxy on `127.0.0.1:8899` | `gateway/server.py` |
| An address of the local API | `web/api/v1_routes.py` |
| A panel of the page | `frontend/` for the look, `web/` for the answer |
| A command | `cli/parser.py` |
| The database | `base/storage/db.py` |

## A new file

Put it into the folder of its subject. Write `from .links import parse_link` inside a folder and `from proxy_workbench.base import paths` across folders. A test goes into the folder of the same name in `tests/`, helpers that several tests share are in `tests/support/`.

If your branch is older than the folders, merge `main` into it and run one command. It moves new files to their folders and corrects imports, paths and links:

```sh
python packaging/layout/move.py
```

A new module without a place is an error with its name. Give it a line in [layout.json](../packaging/layout/layout.json) or move it by hand. To carry over a patch instead of a branch:

```sh
git diff main...my-branch | python packaging/layout/patch.py | git apply --3way
```

## Names that stay

People have commands such as `python -m proxy_workbench.route_policy` in scripts and services. All names from the documentation still work, as commands and as imports. The list is in `proxy_workbench/_moved.py`. In code of the project use the present place.

A few files stay where they are, because installed versions look for them there:

* `proxy_workbench/desktop/host.py` starts the program at login. `base/storage/db.py` and `delivery/pipx_update.py` are read by `pipx-update` of earlier versions.
* `sources.json` and `source-catalog.json` are downloaded from this address by installed programs.
* `openapi.json`, `vpn-cores.json` and the JSON files of `unblock/` are checked by name when a portable copy updates itself.

The pinned VPN core of a build lies in `proxy_workbench/core/`. Git ignores that folder, so the first step is called `base/`, not `core/`.

## The Android application

The classes of `native/android-vpn/src/` are in packages below `org.proxyworkbench.vpn`:

| Folder | What is in it |
| --- | --- |
| `src/` | The parts that the manifest names, and what they keep. Android remembers them by name, so they never move |
| `src/screens/` | Pages: one class for each |
| `src/screens/keys/` | Pages about servers and keys: add, look, give, receive |
| `src/screens/settings/` | Pages with choices that stay |
| `src/ui/` | What pages are made of: colours, buttons, pictures |
| `src/state/` | What the app knows at this moment, and the words for it |
| `src/search/` | The search for a way that works, and what it remembers |
| `src/servers/` | Servers and keys: links, files, the encrypted store |
| `src/session/` | The running VPN: the core, routes, recovery |
| `src/check/` | Questions to the network: sites, speed, address, safety |
| `src/qr/` | QR codes: drawing, reading, a series of codes |
| `src/usb/` | A proxy for the computer on the cable |
| `src/update/` | New versions of the application |

`MainActivity`, the services, the receivers and the tile keep their full names. Android remembers them on every phone: the icon of the home screen, the button of the quick settings, the VPN that is always on. Tests that run without a phone are in `tests/unit/`, in the same packages. The engine in Go is one package of about 25 files and stays in one folder.
