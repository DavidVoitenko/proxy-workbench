<!-- Generated. Edit packaging/readme/en.yml and run python packaging/readme/build.py -->

<img src="docs/assets/icon.png" alt="" width="96" height="96">

# Proxy Workbench

**One free app for two jobs: open sites that are blocked where you live, and find proxies that really work.** It runs on your computer, finds a server or proxy that answers and sends your browser and other programs through it. Open source, no account.

**English** · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md)

<table>
<tr>

<td width="50%" valign="top">

### Open blocked sites

News, messengers or other services do not open on your network.

**1.** In **Open internet**, paste a key and press **Add a key**. A key is a line like `vless://…` from a VPN service, a friend or your own server.

**2.** Press **Connect** (the first time, **Download and connect**) and wait for **Connected**.

**3.** No key? Press **I have no key** and choose another way.

**[Download →](#download)**

</td>

<td width="50%" valign="top">

### Find working proxies

A proxy passes your requests to a site from another address. For tests, scripts and home servers.

**1.** Open **Scan → Quick start** and choose a goal, or enter a site you may test.

**2.** Press **Find and check**. The app tests addresses from public lists for up to three minutes.

**3.** Press **Copy**, or give your program one address from **Rotating Gateway**.

**[Try the demo →](https://davidvoitenko.github.io/proxy-workbench/demo.html)**

</td>

</tr>
</table>

**[Download 4.0.0](#download)** · [User guide](docs/manual.en.md) · [All guides](docs/README.md) · [Website](https://davidvoitenko.github.io/proxy-workbench/)

## What it can do

### Open blocked sites

- **[Keys and subscriptions](docs/start/i-have-a-key.md).** VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, WireGuard. The app takes the fastest and switches when one fails.
- **Your choice of sites.** You decide what goes through the key: everything, only the sites you list, or everything except them, such as your bank.
- **[No key](docs/start/no-key.md).** Open some sites directly, bring back [Telegram](docs/start/telegram.md) messages, or use Cloudflare WARP, public servers or Tor (with Tor Browser installed).
- **[Why a site does not open](docs/start/site-does-not-open.md).** The likely reason and what can help, also where [only allowed sites open](docs/start/allowed-sites-only.md).
- **[Your own server](docs/start/own-server.md).** Rent one with Debian or Ubuntu. The app shows every change, then sets it up.
- **Phone and family.** [Android](docs/start/phone-android.md), [iPhone](docs/start/phone-iphone.md), [the app on a USB stick](docs/start/without-internet.md) and [your internet for a relative](docs/start/help-relatives.md), if your provider lets others connect to you.
- **[It does not work?](docs/start/it-does-not-work.md)** Find your message and what to press.

### Find working proxies

- **[Collect](docs/start/find-free-proxies.md).** 112 public lists are on from the start. Add [your own list](docs/start/check-my-list.md) and paid proxies.
- **Check.** Response time, country and the reason for every failure, from real requests to sites you may test. On a schedule too, on a computer or a NAS.
- **[Use](docs/start/one-address.md).** One address, `127.0.0.1:8899`, takes HTTP and SOCKS5 and changes proxies for you. Export to TXT, CSV or JSON.
- **[Automate](docs/start/api-mcp-n8n.md).** Scripts, AI agents and n8n.

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Proxy Workbench results table with the response time and check result of every proxy" width="900"></a>

*Results of a proxy check. Select the screenshot to explore the interface with sample data.*

<a id="download"></a>

## Download 4.0.0

Nothing else to install on Windows and Mac. The first connection to blocked sites downloads one component from GitHub, about 20 MB. Updating? [Save a copy of your data](docs/storage.md#copy-a-workspace-in-desktop) first.

> **The 4.0.0 Mac and Windows builds have no publisher signature.** Windows and macOS will warn you about that. First check that nobody replaced the file: its SHA-256, a fingerprint of 64 characters, must match its line in [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Do not open the file** if the checksum is missing or differs. A matching checksum does not verify the publisher. [What to do if your system warns you](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>How to check SHA-256</summary>

Put the name of the file instead of `FILE`.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

</details>

Take the first file in your row. **About This Mac** in the Apple menu names the chip or processor.

| System | Download |
| --- | --- |
| Windows (x64, almost any PC) | [Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| Mac, Apple chip (M1 and newer) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| Mac, Intel processor | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| Android 10+ (ARM64, most phones) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |
| Linux | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Linux, Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Setup](docs/manual.en.md#install) |

[All downloads](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Source code](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

## What it does not promise

- No method opens every network. Where only allowed sites open, it depends on the server address, region and operator.
- The project runs no servers and sells no keys. Strangers run public servers and free proxies: never enter passwords or open your bank through them.
- This is not anonymity. A server owner sees which sites you visit, and a hosting company usually knows who rents the server.
- A passed check covers that site at that moment.
- Laws on VPNs and blocked sites differ between countries and change. Find out what applies to you first.
- Not everything has been tested on real networks, and the Android app never on real phones. Results so far, in Russian: [proxies](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel).

## Privacy

No account, usage analytics or automatic crash reports. Keys and results stay on your computer.<br>
The sites, servers and proxies you connect to see your requests. [Details](docs/privacy.md)

## For developers

- **[API](docs/api.md).** Start checks and read results over local HTTP.
- **[MCP](docs/mcp-status.md).** A local server for AI agents, read-only by default.
- **[n8n](docs/n8n.md).** Community nodes `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Checker, API and gateway for a server or NAS.
- **[Command line](docs/guide.md).** `proxy-workbench --help` from the Python package, `proxy-workbench-cli --help` on Windows if you add it to PATH during setup.

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Contributing

New here? Pick a [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). Each one lists the files involved and how to check the result. Questions and ideas are welcome in [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), in English or Russian. The steps are in [CONTRIBUTING.md](CONTRIBUTING.md).

Thanks to everyone who has helped:

[![Contributors](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## License

[MIT](LICENSE). The Android app has its own license, [GPL-3.0](native/android-vpn/LICENSE).

[Changelog](CHANGELOG.md) · [Plans](docs/next.md#en)

<!-- mcp-name: io.github.DavidVoitenko/proxy-workbench -->
