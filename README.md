# Proxy Workbench

**English** · [Русский](README.ru.md) · [User guide](docs/manual.en.md) · [API](docs/api.md) · [Development status](docs/implementation.ru.md)

Check your HTTP(S) and SOCKS proxies against a service you use. Export matching addresses or connect an application through the local gateway.

<img src="docs/assets/screenshots/results-dark.png" alt="Results showing latency and the outcome for each proxy" width="640">

**The 3.1.0 installers have no publisher signature.** [Check SHA-256 before opening a download](docs/download-warnings.md#if-your-system-warns-about-a-download). Use a **trusted source** for the same release and filename. Compare all 64 characters. **Do not open the file** if the checksum is missing or differs. A checksum alone does not verify the publisher.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

[3.1.0 checksums for all 20 files](docs/checksums-v3.1.0.txt) · [Check a complete download folder](docs/signing.md#release-310)

[Windows](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-windows-x64-setup.exe) · [macOS Apple Silicon](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-arm64.dmg) · [macOS Intel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-x86_64.dmg) · [Linux and Python](docs/manual.en.md#install)

For newer releases that include an attested `SHA256SUMS`, use a trusted installation with an authenticated GitHub CLI and run [`proxy-workbench verify-release vVERSION FILE`](docs/signing.md#verify-the-build-origin). This does not cover 3.1.0.

For a complete tag build, [save evidence online and check it offline](docs/signing.md#repeat-the-check-offline) with `proxy-workbench verify-release save` and `proxy-workbench verify-release check`. Keep the proof SHA-256 and reviewed commit separately. To verify one file from a complete proof, use `verify-release check vVERSION --file FILE` with the same proof, digest and commit. Keep `SHA256SUMS` beside that file. The output covers only these two files. Repeat `--file` to check several assets together.

## 🚀 Quick start

With Python 3.11+, Git and pipx, install and start the stable version.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.1.0
proxy-workbench
```

Choose an authorized site, start a check and open **Results → Fresh**. Use only approved addresses and trusted exits.

[First check and FAQ](docs/manual.en.md) · [All guides](docs/README.md) · [Docker](docs/docker.md) · [Changelog](CHANGELOG.md) · [Privacy](docs/privacy.md) · [MIT](LICENSE)

**[Try 3.2.0b7](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/preview-3.2.0b7)** in a separate Python 3.11+ environment and a new data directory. Download the wheel or portable source ZIP and check `SHA256SUMS`. [Preview instructions](docs/manual.en.md#install) cover the new features. The native VPN projects are separate source builds.
