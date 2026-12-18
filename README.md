# Proxy Workbench

**English** · [Русский](README.ru.md) · [User guide](docs/manual.en.md) · [API](docs/api.md) · [Development status](docs/implementation.ru.md)

Check your HTTP(S) and SOCKS proxies against a service you use. Export matching addresses or connect an application through the local gateway.

<img src="docs/assets/screenshots/results-dark.png" alt="Results showing latency and the outcome for each proxy" width="640">

**The 3.2.0 installers have no publisher signature.** [Check SHA-256 before opening a download](docs/download-warnings.md#if-your-system-warns-about-a-download). Use a **trusted source** for the same release and filename. Compare all 64 characters. **Do not open the file** if the checksum is missing or differs. A checksum alone does not verify the publisher.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

[3.2.0 checksums](https://github.com/DavidVoitenko/proxy-workbench/releases/download/preview-3.2.0/SHA256SUMS) · [Stable 3.1.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.1.0) · [3.1.0 checksums](docs/checksums-v3.1.0.txt)

[Windows x64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/preview-3.2.0/proxy-workbench-3.2.0-windows-x64-setup.exe) · [macOS Apple Silicon](https://github.com/DavidVoitenko/proxy-workbench/releases/download/preview-3.2.0/proxy-workbench-3.2.0-macos-arm64.zip) · [Linux and Python](docs/manual.en.md#install)

**3.2.0 is a prerelease.** Some Windows and Linux checks failed. The Intel Mac app failed to start and is omitted. Back up your workspace before installing. See the [release notes and downloads](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/preview-3.2.0).

Use SHA-256 to check these downloads. [Origin verification](docs/signing.md#verify-the-build-origin) requires an attested release.

## 🚀 Quick start

With Python 3.11+, Git and pipx, install and start the stable version.
Install the prerelease using Python 3.11+, Git and pipx.
```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@preview-3.2.0
proxy-workbench --data ./preview-data
```

Choose an authorized site, start a check and open **Results → Fresh**. Use only approved addresses and trusted exits.

[First check and FAQ](docs/manual.en.md) · [All guides](docs/README.md) · [Docker](docs/docker.md) · [Changelog](CHANGELOG.md) · [Privacy](docs/privacy.md) · [MIT](LICENSE)

**[Version 3.2.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/preview-3.2.0)** returns early results faster and resumes interrupted checks. The [122 accepted requirements](docs/confirmed-3.2.0.ru.md) list their verification scope. Native VPN applications, including [Android](native/android-vpn/README.md), require separate builds from source.
