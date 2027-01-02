---
layout: guide
lang: en
title: "A proxy for developer tools"
description: "One command turns the local proxy on for git, npm, pip, Docker, VS Code, Codex, Claude Code and others, and one takes it back."
---

# A proxy for developer tools

[По-русски](developer-tools.ru.md)

One command turns the proxy of Proxy Workbench on for your developer tools. One command takes it back.

First start the proxy: connect the VPN in the program, or start the [gateway](../gateway/launch-local.md) without a password.
The commands below find it by themselves. A connected VPN is taken first; otherwise the gateway on `PROXY_WORKBENCH_GATEWAY_PORT` (default `8899`) is checked. `--vpn` or `--port N` chooses one of the two.
`proxy-workbench` is the command of the Python package. In a folder with the source write `python -m proxy_workbench`.

```sh
proxy-workbench tools list          # which tools are on this computer
proxy-workbench tools on            # show every change, ask, then write
proxy-workbench tools on git npm    # only these
proxy-workbench tools status        # is the port running, what is set
proxy-workbench tools off           # give back what was there
proxy-workbench tools run -- claude # one program, no file is changed
```

`--yes` answers the question for scripts. `--data FOLDER` names another data folder; give the same one to `off`.

## What `on` does

- Only installed tools. Each file is named before it changes, and you are asked first.
- A proxy setting of your own is replaced only after it is announced. The old value is kept in the data folder, folder `tools`.
- The rest of the file stays as it was: comments, order, line ends, access rights.
- A broken file, a link instead of a file, or a value with a name and password is left alone.
- So is a tool whose settings were moved with `GIT_CONFIG_GLOBAL`, `NPM_CONFIG_USERCONFIG`, `PIP_CONFIG_FILE`, `GRADLE_USER_HOME`, `CARGO_HOME`, `DOCKER_CONFIG`, `VSCODE_PORTABLE` or a custom `XDG_CONFIG_HOME`.
- No password is written anywhere: the local address needs none. If your gateway asks for one, keep it, [open a second local port](../gateway/group-ports.md) without a password for these tools, and unset `PROXY_WORKBENCH_GATEWAY_TOKEN` in this terminal.

**The proxy must be running.** While these settings are on and the port is closed, the tools cannot go online. `tools status` says so. `tools off` always works, without network.

`off` removes only what is still ours. If you changed or removed our line yourself, it stays as you left it, and the value from before is printed.

## Tool by tool

| Tool | What to do | How to check | Documentation |
| --- | --- | --- | --- |
| git | `tools on git` writes `http.proxy` into `~/.gitconfig` | `git config --global --get http.proxy` | [git config](https://git-scm.com/docs/git-config#Documentation/git-config.txt-httpproxy) |
| npm | `tools on npm` writes `proxy` and `https-proxy` into `~/.npmrc` | `npm config get https-proxy` | [npm config](https://docs.npmjs.com/cli/using-npm/config#https-proxy) |
| pip | `tools on pip` writes `proxy` into `pip.conf` (`pip.ini` on Windows) | `pip config list` | [pip](https://pip.pypa.io/en/stable/user_guide/#using-a-proxy-server) |
| Docker | `tools on docker` writes `proxies` into `~/.docker/config.json` (see below) | `docker run --rm alpine sh -c 'env \| grep -i _proxy'` | [Docker client](https://docs.docker.com/engine/cli/proxy/) |
| VS Code | `tools on vscode` writes `http.proxy` into the user `settings.json` | open the settings and search for `proxy` | [VS Code](https://code.visualstudio.com/docs/setup/network) |
| Cargo | `tools on cargo` writes `[http] proxy` into `~/.cargo/config.toml` | open the file | [Cargo](https://doc.rust-lang.org/cargo/reference/config.html#httpproxy) |
| Gradle | `tools on gradle` writes into `~/.gradle/gradle.properties` | open the file | [Gradle](https://docs.gradle.org/current/userguide/networking.html) |
| Claude Code | `tools run -- claude` | `/status`, row Proxy | [Claude Code](https://code.claude.com/docs/en/network-config) |
| Codex | `tools run -- codex` | ask it to do something with the proxy on | its [variables page](https://learn.chatgpt.com/docs/config-file/environment-variables) does not name proxy variables |
| Gemini CLI | `tools run -- gemini` | ask it to do something | [Gemini CLI](https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/enterprise.md#controlling-network-access-via-proxy) |
| OpenCode | `tools run -- opencode` | ask it to do something | [OpenCode](https://opencode.ai/docs/network/) |
| Cursor | close it, then `tools run -- cursor` | use a feature that needs the network | we found no proxy setting in its [documentation](https://cursor.com/docs) that we could confirm |
| Ollama | `tools run -- ollama serve` | `ollama pull` of a model | [Ollama FAQ](https://docs.ollama.com/faq) |

A tool that keeps running in the background reads the settings when it starts. Close it fully and start it again.

VS Code: with `http.proxy` the editor itself uses the address. Extensions and command line tools may ignore it. Other VS Code profiles and Snap or Flatpak editions keep their settings elsewhere and are not changed.

## The file for the terminal

curl, wget, Go, uv, pnpm, Yarn, Maven and the AI tools read environment variables. `tools on` writes them into `proxy.sh`, `proxy.fish` and `proxy.ps1` in the data folder, and prints the line that loads each one:

```sh
. "/path/to/tools/proxy.sh"        # sh, bash, zsh
source "/path/to/tools/proxy.fish" # fish
. "C:\path\to\tools\proxy.ps1"     # PowerShell
```

The file is not loaded by itself and no shell profile is changed. It affects the terminal where you load it and replaces the same variables there. After `tools off`, close that terminal. PowerShell may refuse to run scripts, see [execution policies](https://learn.microsoft.com/powershell/module/microsoft.powershell.core/about/about_execution_policies).

Names for `tools on`: `curl wget go uv pnpm yarn maven powershell codex claude gemini opencode cursor env`. They share the same terminal files. If they are in use, run `tools off env` before choosing other names.

More about the variables: [curl](https://everything.curl.dev/usingcurl/proxies/env.html), [wget](https://www.gnu.org/software/wget/manual/html_node/Proxies.html), [Go](https://pkg.go.dev/net/http#ProxyFromEnvironment), [uv](https://docs.astral.sh/uv/reference/environment/), [pnpm](https://pnpm.io/npmrc), [Yarn](https://yarnpkg.com/configuration/yarnrc#httpProxy), [Node](https://nodejs.org/api/cli.html#node_use_env_proxy1), [Maven](https://maven.apache.org/configure.html).

## One program, once

```sh
proxy-workbench tools run -- codex
proxy-workbench tools run -- git clone https://github.com/owner/project
```

The program gets your environment (except `PROXY_WORKBENCH_*` variables ending in `_TOKEN`, `_KEY`, `_PASSWORD` or `_SECRET`), with `HTTP_PROXY`, `HTTPS_PROXY` and `ALL_PROXY` set to the local proxy and `NO_PROXY` set to `localhost,127.0.0.1,::1` plus your own entries. No file is changed. A program may ignore these variables and connect directly.

On Windows, tools installed as `.cmd` or `.bat` files (npm and many AI tools) start too, unless an argument contains `& | < > ^ % !`, a quote or a line break.

## Docker

Docker has two settings.

1. **The client** (`~/.docker/config.json`): new builds and containers get proxy variables. Running containers do not change. Inside a container `127.0.0.1` is the container itself, so on macOS and Windows with Docker Desktop we write [`host.docker.internal`](https://docs.docker.com/desktop/features/networking/), Docker's name for your computer. On Linux a plain `tools on` leaves Docker out; `tools on docker` writes `127.0.0.1`, which works only with `--network host`.
2. **The daemon** downloads images (`docker pull`). `tools run -- docker pull` does not change that. In Docker Desktop use [Settings, Resources, Proxies](https://docs.docker.com/desktop/settings-and-maintenance/settings/). On a Linux server follow [the daemon guide](https://docs.docker.com/engine/daemon/proxy/). Run `proxy-workbench tools docker` to print the ready systemd drop-in, Compose snippets (including [compose.container-via-vpn.yml](../../examples/docker-vpn/compose.container-via-vpn.yml)) and exact undo commands. We never change system files and never ask for administrator rights.

## Ollama

Models are downloaded by the Ollama server, so `run -- ollama pull` alone changes nothing. Stop the running server and start `tools run -- ollama serve`. It sets `HTTPS_PROXY` only: [Ollama advises against `HTTP_PROXY`](https://docs.ollama.com/faq).

## See also

- [See which hosts an AI tool connects to (`tools run --watch`)](watch-ai-traffic.md)
- [PowerShell, Mac terminal, WinHTTP and Excel (`tools scope`, `tools winhttp`)](shells-winhttp-excel.md)
- [Playwright, Selenium and Scrapy through the local address](browsers-and-scrapers.md)
- [When a work proxy asks for a Windows account (`tools check-proxy`)](windows-proxy-407.md)
- [Route an Android emulator through Proxy Workbench (`tools emulator`)](android-emulator.md)
- [Free proxy list by URL without an API key](free-proxy-list-api.md)

## If it did not work

- **Nothing goes online.** Run `tools status`. Start the VPN or the gateway, or run `tools off`.
- **"Another port is saved".** Run `tools off`, then `tools on` again.
- **A file is named as not understood.** It is left as it was. Fix the file or set this tool by hand.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
