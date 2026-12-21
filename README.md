# Proxy Workbench

**English** · [Русский](README.ru.md) · [Download](#download-333) · [User guide](docs/manual.en.md) · [Feature map · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-personal.md) · [Roadmap](docs/next.md#en)

**Which proxies on your list can actually open your site?**

Import a list and choose a page you have permission to test. See response times and failure reasons as results come in. Export the matches as TXT or CSV, or give your app one local gateway address.

**[Try the demo](https://davidvoitenko.github.io/proxy-workbench/demo.html)　·　[Download 3.3.3](#download-333)　·　[Set up Android VPN](docs/personal-vpn-android.md)**

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Proxy Workbench results table showing live response times and check outcomes" width="900"></a>

*Select the screenshot to explore the interface with sample data.*

## Download 3.3.3

Windows and Mac downloads include Python. Back up your workspace before updating.

> **The 3.3.3 Mac and Windows builds have no publisher signature.** Before opening a download, compare its SHA-256 with the value from a trusted source for the same release and filename, all 64 characters. **Do not open the file** if the checksum is missing or differs, or if a warning persists. A matching checksum does not verify the publisher. [What to do if your system warns you](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>How to check SHA-256</summary>

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

</details>

| System | Download |
| --- | --- |
| Windows x64 | [Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip) |
| Android 10+ · ARM64 · Workbench VPN | [APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk.sha256) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Setup](docs/manual.en.md#install) |

[All downloads](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS) · [Source code](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz)

## Quick start

1. Add your HTTP, HTTPS, SOCKS4 or SOCKS5 addresses in **Sources**. Store password-protected entries in **My proxies**.
2. Set the site and expected response, then start a check. Open a row in **Results → Fresh** to see each attempt.
3. Export the matches or start the [local gateway](docs/manual.en.md#gateway) and enter its address in your app.

## Use it from AI agents, n8n and scripts

- **MCP server for AI agents.** 18 tools: pool and gateway status, job progress, and, with your explicit opt-in, a private check or one approved run. Read-only by default, with per-agent request budgets. It talks only to a Proxy Workbench running on `127.0.0.1`.
  Client setup, tools and limits: [MCP guide](docs/mcp-status.md)
- **n8n community nodes.** Install `n8n-nodes-proxy-workbench` in self-hosted n8n (Settings → Community nodes): gateway monitor, trigger, checks and run status. [n8n guide](docs/n8n.md)
- **Any app or script.** Point it at the rotating gateway `127.0.0.1:8899` (HTTP and SOCKS5 on one port), or use the [local API](docs/api.md) and [Docker image](docs/docker.md).

<!-- mcp-name: io.github.DavidVoitenko/proxy-workbench -->

## New in 3.3.3

- **VPN for Android.** Select your own Trojan/TLS servers in Desktop and transfer them to your phone in one file. Desktop encrypts the list by default. [Set up Workbench VPN](docs/personal-vpn-android.md)
- **Keep your gateway port.** Switch networks on Windows without changing the proxy settings in each app.
- **Windows controls via Alt+Tab.** If the tray icon is missing on Windows 11 ARM64, switch to the Proxy Workbench window to open the interface, start or pause the gateway, or quit.

## Feature map

Of 196 requests, **129 have been verified** and **24 are implemented and awaiting verification**. Select a count to see the specific features, tested environments and remaining work. The interactive map is in Russian.

| Area | [Verified](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [Needs testing](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [Started](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [Not started](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [Deferred](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [Out of scope](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Core features](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | [54](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=verified) | [7](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=review) | [2](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=partial) | 0 | 0 | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=limited) |
| [Extensions](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | [22](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=verified) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=review) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=partial) | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=open) | 0 | [3](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=limited) |
| [VPN and related tools](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | [53](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=verified) | [13](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=review) | [8](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=partial) | 0 | [5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=deferred) | [19](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=limited) |
| **[All 196 requests](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **[129](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified)** | **[24](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review)** | **[14](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial)** | **[1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open)** | **[5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred)** | **[23](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited)** |

**VPN and devices.** Workbench VPN for Android 10+ ARM64 requires your own servers. No servers are included. System-wide tunnels on desktop require separate services. [Personal connections](docs/vpn-personal.md) · [Device profiles](docs/vpn-devices.md) · [31 VPN requests · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Contributing

New here? Pick a [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). Each one lists the files involved and how to check the result. Questions and ideas are welcome in [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), in English or Russian. The steps are in [CONTRIBUTING.md](CONTRIBUTING.md).

Thanks to everyone who has helped:

[![Contributors](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

[All guides](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Privacy](docs/privacy.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)
