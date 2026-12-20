# Proxy Workbench

**English** · [Русский](README.ru.md) · [Download](#download-333) · [User guide](docs/manual.en.md) · [Feature map · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-personal.md) · [Roadmap](docs/next.md#en)

**Find out which proxies can reach your site and how fast it responds.** Import a list, choose a page you have permission to test and set the response you expect. Matching addresses appear as the check runs.

<img src="docs/assets/screenshots/results-dark.png" alt="Proxy results showing response times and outcomes" width="760">

## Download 3.3.3

Windows and Mac downloads include the runtime. Back up your workspace before updating. On Windows 11 ARM64 the tray icon may be missing at login. Press **Alt+Tab** to select the Proxy Workbench window or launch the app again.

> **The 3.3.3 Mac and Windows builds have no publisher signature.** Before opening a download, compare its SHA-256 with the value from a trusted source for the same release and filename, all 64 characters. Do not open the file if the checksum is missing or differs, or if a warning persists. A matching checksum does not verify the publisher. [What to do if your system warns you](docs/download-warnings.md#if-your-system-warns-about-a-download)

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

1. Add your HTTP, HTTPS, SOCKS4 or SOCKS5 addresses in **Sources**. Keep password-protected accounts in **My proxies**.
2. Choose a site and start a check. Open a row in **Results → Fresh** to see how long the request took or why it failed.
3. Save the matches as TXT or CSV. To use them in an application, start the [local gateway](docs/manual.en.md#gateway) and copy its address into the app’s proxy settings.

## What’s available

Every feature comes from a public list of planned features. 129 of them are ready and tested, and 24 more already work but are still being tested. Click any number to see the features behind it.

| Area | [Verified](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [Needs testing](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [Started](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [Not started](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [Deferred](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [Out of scope](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Core features](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | 54 | 7 | 2 | 0 | 0 | 1 |
| [Extensions](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | 22 | 4 | 4 | 1 | 0 | 3 |
| [VPN and related tools](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | 53 | 13 | 8 | 0 | 5 | 19 |
| **[All 196 requests](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **129** | **24** | **14** | **1** | **5** | **23** |

**VPN and devices.** Use your own servers to connect an app or prepare a profile for a phone or router. System tunnels require separate services. [Personal connections](docs/vpn-personal.md) · [Device profiles](docs/vpn-devices.md) · [31 VPN requests · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## New in 3.3.3

- **Workbench VPN for Android.** Use your own Trojan/TLS servers and a protected pool from Desktop.
- **Windows local port switching.** Fixed switching the local port on Windows.

### Searching and comparing lists

- **One list for several sites.** Select up to eight searches in a private collection and keep the addresses that passed every check.
- **Provider comparisons.** Test the same sample across several services, compare the cost per successful request and save a report without proxy addresses.
- **Recovery after an interruption.** Resume a large list and see where a private HTTPS connection stopped.

[All guides](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Privacy](docs/privacy.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)
