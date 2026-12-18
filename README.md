# Proxy Workbench

**English** · [Русский](README.ru.md) · [User guide](docs/manual.en.md) · [All guides](docs/README.md) · [API](docs/api.md)

**Find the proxies that actually work for the site you need.** Proxy Workbench checks HTTP(S), SOCKS4 and SOCKS5 proxies against a service you choose, not only whether they respond, and keeps the ones that pass.

- **Check against your own site.** Paste a list, load public sources or connect a provider account, then see the latency and the outcome for every proxy.
- **Get results while it runs.** Working proxies appear before the check finishes, and an interrupted check continues where it stopped.
- **Use them right away.** Export the matching addresses or connect an application through the local gateway.
- **Bring your own proxies.** Import private lists or connect Webshare, Proxy-Cheap, Proxy-Seller, IPRoyal, Decodo or Oxylabs.
- **Automate it.** A local API, a Python CLI and Docker cover scripts and servers.

<img src="docs/assets/screenshots/results-dark.png" alt="Results showing latency and the outcome for each proxy" width="640">

## Download 3.2.0

Desktop apps for Mac with Apple Silicon and Windows x64. No Python required.

> **The 3.2.0 installers have no publisher signature.** Before opening a download, compare its SHA-256 with the value from a trusted source for the same release and filename, all 64 characters. Do not open the file if the checksum is missing or differs, or if a warning persists. A matching checksum does not verify the publisher. [What to do if your system warns you](docs/download-warnings.md#if-your-system-warns-about-a-download)
>
> Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
> macOS · `shasum -a 256 'FILE'`

- **Mac with an M-series chip (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.zip)
- **Windows x64** · [Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-setup.exe) · [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-portable.zip)
- [Linux and Python](docs/manual.en.md#install) · [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy_workbench-3.2.0-py3-none-any.whl) · [Full source archive](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-source.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/SHA256SUMS)

Updating from an earlier version? Back up your workspace first.

<details>
<summary>Known limitations of 3.2.0</summary>

- The Intel Mac app failed to start and is not part of this release.
- Some Windows and Linux checks failed during the release build.
- Native VPN applications, including [Android](native/android-vpn/README.md), need a separate build from source.

</details>

## Quick start with Python

To install from Git, use Python 3.11 or later, Git and pipx.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.2.0
proxy-workbench
```

Choose an authorized site, start a check and open **Results → Fresh**. Use only approved addresses and trusted exits.

## What's new in 3.2.0

Results arrive while sources are still being collected, a paused check of your own list can be resumed, and the API can pick stable addresses from saved history. Provider lists can be imported and refreshed, and failed checks can be diagnosed by comparing DNS and HTTPS. [Full changelog](CHANGELOG.md) · [Release page](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.2.0)

[First check and FAQ](docs/manual.en.md) · [Docker](docs/docker.md) · [Privacy](docs/privacy.md) · [Development status](docs/implementation.ru.md) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)
