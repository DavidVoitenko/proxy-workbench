# Proxy Workbench

**English** · [Русский](README.ru.md) · [Download](#download-330) · [User guide](docs/manual.en.md) · [Roadmap](docs/next.md#en)

**Find out which proxies can reach your site and how fast it responds.** Import a list, choose a page you have permission to test and set the response you expect. Matching addresses appear as the check runs.

<img src="docs/assets/screenshots/results-dark.png" alt="Proxy results showing response times and outcomes" width="760">

## Quick start

1. Add your HTTP, HTTPS, SOCKS4 or SOCKS5 addresses in **Sources**. Keep password-protected accounts in **My proxies**.
2. Choose a site and start a check. Open a row in **Results → Fresh** to see how long the request took or why it failed.
3. Save the matches as TXT or CSV. To use them in an application, start the [local gateway](docs/manual.en.md#gateway) and copy its address into the app’s proxy settings.

## New in 3.3.0

- **One list for several sites.** Select up to eight searches in a private collection and keep the addresses that passed every check.
- **Provider comparisons.** Test the same sample across several services, compare the cost per successful request and save a report without proxy addresses.
- **Recovery after an interruption.** Resume a large list and see where a private HTTPS connection stopped.

## Download 3.3.0

Windows and Mac downloads include the runtime. Back up your workspace before updating. On Windows ARM64 the tray icon may be missing at login. Start the app directly.

> **The 3.3.0 installers have no publisher signature.** Before opening a download, compare its SHA-256 with the value from a trusted source for the same release and filename, all 64 characters. Do not open the file if the checksum is missing or differs, or if a warning persists. A matching checksum does not verify the publisher. [What to do if your system warns you](docs/download-warnings.md#if-your-system-warns-about-a-download)
>
> Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
> macOS · `shasum -a 256 'FILE'`

| System | Download |
| --- | --- |
| Windows x64 | [Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-windows-x64-setup.exe) · [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-macos-x86_64.zip) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy_workbench-3.3.0-py3-none-any.whl) · [Setup](docs/manual.en.md#install) |

[All downloads](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/SHA256SUMS) · [Source code](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-v3.3.0.tar.gz)

[All guides](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Privacy](docs/privacy.md) · [Changelog](CHANGELOG.md) · [MIT](LICENSE)
