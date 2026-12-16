# Proxy Workbench

**English** · [Русский](README.ru.md) · [User guide](docs/manual.en.md) · [API](docs/api.md) · [Development status](docs/implementation.ru.md)

Check your HTTP(S) and SOCKS proxies against a service you use. Export matching addresses or connect an application through the local gateway.

<img src="docs/assets/screenshots/results-dark.png" alt="Results showing latency and the outcome for each proxy" width="640">

**The 3.1.0 installers have no publisher signature.** Before opening a download, [compare its SHA-256](docs/download-warnings.md#if-your-system-warns-about-a-download) with a trusted value for the exact file. If the value is missing or different, keep the file closed.

[Windows](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-windows-x64-setup.exe) · [macOS Apple Silicon](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-arm64.dmg) · [macOS Intel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-x86_64.dmg) · [Linux and Python](docs/manual.en.md#install)

For newer releases that include an attested `SHA256SUMS`, use a trusted installation with an authenticated GitHub CLI and run [`proxy-workbench verify-release vVERSION FILE`](docs/signing.md#verify-the-build-origin). This does not cover 3.1.0.

## 🚀 Quick start

With Python 3.11+, Git and pipx, install and start the stable version.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.1.0
proxy-workbench
```

Choose an authorized site, start a check and open **Results → Fresh**. Use only approved addresses and trusted exits.

[First check and FAQ](docs/manual.en.md) · [All guides](docs/README.md) · [Docker](docs/docker.md) · [Changelog](CHANGELOG.md) · [MIT](LICENSE)

The [3.2.0b2 preview](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/preview-3.2.0b2) is a separate install. Newer features in the working tree are unreleased.
