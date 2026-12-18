# Proxy Workbench

**English** · [Русский](README.ru.md) · [User guide](docs/manual.en.md) · [API](docs/api.md) · [Development status](docs/implementation.ru.md)

Check your HTTP(S) and SOCKS proxies against a service you use. Export matching addresses or connect an application through the local gateway.

## Release 3.2.0

**The 3.2.0 installers have no publisher signature.** [Check SHA-256 before opening a download](docs/download-warnings.md#if-your-system-warns-about-a-download). Use a **trusted source** for the same release and filename. Compare all 64 characters. **Do not open the file** if the checksum is missing or differs, or if the warning persists. A checksum alone does not verify the publisher.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

- **Mac with an M-series chip (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.zip)
- **Windows x64** · [Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-setup.exe) · [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-portable.zip)
- [Linux and Python](docs/manual.en.md#install) · [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy_workbench-3.2.0-py3-none-any.whl) · [Full source archive](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-source.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/SHA256SUMS)

Back up your workspace before installing. Some Windows and Linux checks failed. The Intel Mac app failed to start and is omitted from this release.

<img src="docs/assets/screenshots/results-dark.png" alt="Results showing latency and the outcome for each proxy" width="640">

## 🚀 Quick start

To install from Git, use Python 3.11 or later, Git and pipx.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.2.0
proxy-workbench
```

Choose an authorized site, start a check and open **Results → Fresh**. Use only approved addresses and trusted exits.

[First check and FAQ](docs/manual.en.md) · [All guides](docs/README.md) · [Docker](docs/docker.md) · [Changelog](CHANGELOG.md) · [Privacy](docs/privacy.md) · [MIT](LICENSE)

**[Version 3.2.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.2.0)** returns early results faster and resumes interrupted checks. The [122 accepted requirements](docs/confirmed-3.2.0.ru.md) list their verification scope. Native VPN applications, including [Android](native/android-vpn/README.md), require separate builds from source.
