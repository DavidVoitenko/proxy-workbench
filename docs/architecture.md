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
<!-- end of folders -->

Data of the program lies beside the code: `data/`, `ui/` (the page), `tray/` (pictures of the menu bar).

A folder does not repeat its name in the names of its files: the core of the VPN on Windows is `vpn/windows/core.py`. No folder has more than 40 modules.

## Where to start

| You want to change | Look at |
| --- | --- |
| The big button and the search for a way | `unblock/service/auto.py`, `unblock/service/steps.py` |
| One way around a block | `unblock/ways/` |
| How a proxy is checked | `proxies/checks/`, first `engine.py` and `probes.py` |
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

* `proxy_workbench/desktop.py` starts the program at login. `db.py` and `pipx_update.py` are read by `pipx-update` of earlier versions.
* `sources.json` and `source-catalog.json` are downloaded from this address by installed programs.
* `openapi.json`, `vpn-cores.json` and the JSON files of `unblock/` are checked by name when a portable copy updates itself.

The pinned VPN core of a build lies in `proxy_workbench/core/`. Git ignores that folder, so the first step is called `base/`, not `core/`.

## The Android application

The classes of `native/android-vpn/src/` are in packages below `org.proxyworkbench.vpn`:

| Folder | What is in it |
| --- | --- |
| `src/` | The parts that the manifest names. Android remembers them by name, so they never move |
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
