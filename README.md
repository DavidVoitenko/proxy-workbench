<div align="center">

<img src="docs/assets/social-preview.png" alt="Proxy Workbench — local proxy discovery and checking" width="100%">

# Proxy Workbench

### Find proxies that work for the sites you use

Collect addresses from public lists or your own files, check them against your services, and use the results in apps, exports, or scripts. Proxy Workbench runs locally with a browser interface, CLI, rotating proxy gateway, and API.

**Windows · macOS · Linux** &nbsp;|&nbsp; **HTTP(S) · SOCKS4 · SOCKS5** &nbsp;|&nbsp; **12 interface languages**

**English** · [Русский](README.ru.md)

**The 3.1.0 installers have no publisher signature.** Windows or macOS may show a warning. Before opening the file, run the command in the download folder, replacing `FILE` with its exact name.

Windows PowerShell · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS Terminal · `shasum -a 256 'FILE'`

Compare all 64 characters with the SHA-256 from a trusted source for the same release and filename. **Do not open the file** if the checksum is missing or differs, or if the warning persists. A match does not verify the publisher. [How to check a download](docs/download-warnings.md#if-your-system-warns-about-a-download)

[![CI](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=release)](https://github.com/DavidVoitenko/proxy-workbench/releases/latest)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-2ea44f)

[Download](https://github.com/DavidVoitenko/proxy-workbench/releases/latest) · [Website](https://davidvoitenko.github.io/proxy-workbench/) · [Quick start](#-quick-start) · [Interface](docs/guide.md#-the-eight-tabs) · [CLI](docs/guide.md#-command-line) · [API](docs/api.md)

<br>

<img src="docs/assets/demo.gif" alt="Proxy Workbench interface demo" width="100%">

<sub>Interface tour with synthetic example data. Actual proxy availability depends on the sources and your checks.</sub>

</div>

**Why check a downloaded list?** An address can respond and still return an error page or the wrong content. Proxy Workbench checks the status code, text or hash against your own services.

- Start checking while other lists load. Require a second successful response before accepting a match.
- Stream results from the [local API](docs/api.md), export TXT, CSV, JSON, PAC, Clash or sing-box files, or use the rotating gateway at `127.0.0.1:8899`.
- Compare sources and see how many addresses passed follow-up checks after 5, 15 and 60 minutes.

[Download the 3.1.0 installer](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.1.0) for Windows or macOS. With Python 3.11+, Git and pipx installed, you can start in one command.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.1.0 && proxy-workbench
```

The development build can serve [group metrics](docs/group-metrics.md) on loopback and apply a [reviewed domain list](docs/domain-blocklist.md) to a private gateway session.

Filter [saved reference checks](docs/integrity.md) and compare [purchase reports](docs/purchase-history.md) with a second local network database in the development build.

The development build adds a [shared traffic limit](docs/provider-budget.md) for personal accounts with one provider. Enable [traffic saving](docs/media-budget.md) at gateway startup to block selected media hosts without decrypting HTTPS.

In the development build, [My proxies](docs/provider-limits.md) shares a provider’s connection limit between checks and the private gateway. [Review upcoming expirations](docs/purchase-history.md) or save [an offline HTML report](docs/pool-report.md) without addresses or credentials.

## 🚀 Quick start

Select a site you are authorized to test and start a check. Open **Results → Fresh**, review the responses and copy the matching addresses. Use trusted proxies for the local gateway.

The 3.1.0 installers are unsigned. [Check SHA-256 before opening a download](docs/download-warnings.md#if-your-system-warns-about-a-download).

[Windows](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-windows-x64-setup.exe) · [macOS Apple Silicon](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-arm64.dmg) · [macOS Intel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-x86_64.dmg) · [Linux and Python](docs/guide.md#-quick-start)

**In development after 3.1.0** — [private accounts, Webshare, Proxy-Cheap and Proxy-Seller](docs/personal.md), [scheduled checks](docs/personal-schedule.md), [provider comparisons](docs/provider-report.md) and [group ports](docs/group-ports.md) with [traffic limits](docs/traffic-budget.md). [VPN setup preview](docs/vpn-foundation.md) checks personal profiles without routing device traffic. In this checkout, [filter results by network](docs/network-facts.md), [inspect a saved attempt](docs/check-explanation.md) or [monitor a group](docs/group-metrics.md). [Stable results and automatic pauses](docs/result-stability.md). [Group by verified site](docs/group-ports.md) · [Review a purchase](docs/purchase-history.md).

To measure [checking during collection](docs/run-overlap.md), run `python packaging/benchmark_run_overlap.py` from this checkout. The comparison uses local fixtures. [Provider limits](docs/provider-limits.md) apply to manual and scheduled personal checks.

[User guide](docs/guide.md) · [All documentation](docs/README.md) · [Privacy](docs/privacy.md) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)
