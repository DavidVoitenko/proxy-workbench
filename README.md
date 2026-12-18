# Proxy Workbench

**English** · [Русский](README.ru.md) · [User guide](docs/manual.en.md) · [API](docs/api.md) · [Development status](docs/implementation.ru.md)

Check your HTTP(S) and SOCKS proxies against a service you use. Export matching addresses or connect an application through the local gateway.

<img src="docs/assets/screenshots/results-dark.png" alt="Results showing latency and the outcome for each proxy" width="640">

**The 3.2.0 installers have no publisher signature.** [Check SHA-256 before opening a download](docs/download-warnings.md#if-your-system-warns-about-a-download). Use a **trusted source** for the same release and filename. Compare all 64 characters. **Do not open the file** if the checksum is missing or differs. A checksum alone does not verify the publisher.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

[3.2.0 checksums](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/SHA256SUMS) · [Verify the build origin](docs/signing.md#verify-the-build-origin) · [3.1.0 archive](docs/checksums-v3.1.0.txt)

[Windows](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-setup.exe) · [macOS Apple Silicon](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.dmg) · [macOS Intel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-x86_64.dmg) · [Linux and Python](docs/manual.en.md#install)

Use a trusted installation with an authenticated GitHub CLI to run [`proxy-workbench verify-release v3.2.0 FILE`](docs/signing.md#verify-the-build-origin). Version 3.1.0 has a separate checksum list.

For a complete tag build, [save evidence online and check it offline](docs/signing.md#repeat-the-check-offline) with `proxy-workbench verify-release save` and `proxy-workbench verify-release check`. Keep the proof SHA-256 and reviewed commit separately. To verify one file from a complete proof, use `verify-release check vVERSION --file FILE` with the same proof, digest and commit. Keep `SHA256SUMS` beside that file. The output covers only these two files. Repeat `--file` to check several assets together.

## 🚀 Quick start

With Python 3.11+, Git and pipx, install and start the stable version.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.2.0
proxy-workbench
```

Choose an authorized site, start a check and open **Results → Fresh**. Use only approved addresses and trusted exits.

[First check and FAQ](docs/manual.en.md) · [All guides](docs/README.md) · [Docker](docs/docker.md) · [Changelog](CHANGELOG.md) · [Privacy](docs/privacy.md) · [MIT](LICENSE)

**[Version 3.2.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.2.0)** returns early results faster and resumes interrupted checks. The [122 accepted requirements](docs/confirmed-3.2.0.ru.md) list their verification scope. Native VPN applications, including [Android](native/android-vpn/README.md), require separate builds from source.
