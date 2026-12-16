<div align="center">

<img src="docs/assets/social-preview.png" alt="Proxy Workbench — local proxy discovery and checking" width="100%">

# Proxy Workbench

**3.2.0b2 preview.** Install the wheel from the [GitHub pre-release](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/preview-3.2.0b2) in a fresh Python 3.11+ environment. Use a separate data folder. Start with [private lists](docs/personal-import.md), [run forecasts](docs/api.md#estimate-remaining-work) or [HTTPS invitations](docs/vpn-share-tls.md). Try [stored checks](docs/api.md#checking-only-an-existing-collection), [n8n](docs/n8n.md) or the opt-in [system proxy](docs/system-proxy.md). System-wide VPN setup is still experimental. The stable installers below remain at 3.1.0.

### Find proxies that work for the sites you use

Collect addresses from public lists or your own files, check them against your services, and use the results in apps, exports, or scripts. Proxy Workbench runs locally with a browser interface, CLI, rotating proxy gateway, and API.

**Windows · macOS · Linux** &nbsp;|&nbsp; **HTTP(S) · SOCKS4 · SOCKS5** &nbsp;|&nbsp; **12 interface languages**

**English** · [Русский](README.ru.md)

[Unreleased changes](CHANGELOG.md#unreleased) · [Requirements](docs/implementation.ru.md) · [Continue private checks](docs/personal.md#continue-an-interrupted-manual-check) · [Usage by account](docs/provider-budget.md#traffic-by-account) · [VPN on Linux and macOS](docs/host-vpn.md)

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
- [Poll unchanged pages efficiently](docs/api.md#poll-results-without-downloading-an-unchanged-page), stream results from the [local API](docs/api.md), export TXT, CSV, JSON, PAC, Clash or sing-box files, or use the rotating gateway at `127.0.0.1:8899`.
- [Check file integrity](docs/integrity.md), [connect your browser](docs/browser-extension.md) or [test a client on an unstable connection](docs/network-lab.md).
- [Share selected public lists](docs/team-access.md), [limit a device listener](docs/listener-usage.md) or [compare provider bills](docs/provider-cost.md).
- Compare sources and see how many addresses passed follow-up checks after 5, 15 and 60 minutes.

[Download the 3.1.0 installer](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.1.0) for Windows or macOS. With Python 3.11+, Git and pipx installed, you can start in one command.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.1.0 && proxy-workbench
```

**Development build only.** In Sources, [preview and confirm an HTTPS comparison](docs/provider-trial-ui.md) for equal samples from 2–5 of your providers. Live checks may incur traffic charges. Estimate cost per success and export an anonymized report for just that trial. You can also review [saved results for a shared period](docs/provider-report.md) and [seven-day outcomes by subnet and ASN](docs/network-overlap.md) offline.

[Gateway budgets](docs/provider-budget.md) · [Media controls](docs/media-budget.md) · [Blocklists](docs/domain-blocklist.md) · [Group metrics](docs/group-metrics.md) · [Purchase review](docs/purchase-history.md) · [Response integrity](docs/integrity.md) · [Pool report](docs/pool-report.md) · [Connection limits](docs/provider-limits.md)

## 🚀 Quick start

Select a site you are authorized to test and start a check. Open **Results → Fresh**, review the responses and copy the matching addresses. Use trusted proxies for the local gateway.

The 3.1.0 installers are unsigned. [Check SHA-256 before opening a download](docs/download-warnings.md#if-your-system-warns-about-a-download).

[Windows](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-windows-x64-setup.exe) · [macOS Apple Silicon](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-arm64.dmg) · [macOS Intel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/proxy-workbench-3.1.0-macos-x86_64.dmg) · [Linux and Python](docs/guide.md#-quick-start)

### In development after 3.1.0

- [Assign sites to verified exit countries](docs/country-routes.md) and [monitor approved pool changes](docs/vpn-pool-update.md).
- [Give each device its own allowed sites and subscription](docs/vpn-subscription.md#limit-a-device-to-approved-sites).
- [Import a private JSON list](docs/personal-import.md#private-json-without-a-provider-account), [fetch an authorized page through a group](docs/owner-fetch.md) or [preview cleanup of archived observations](docs/retention-year.md).
- [Sign your own HTTPS client requests](docs/web-bot-auth.md), [save a printable check report](docs/check-explanation.md) or [verify a portable source folder](docs/portable.md).

- [Download a text and JavaScript test kit for your site](docs/integrity.md) or [compare unique exits and save a private HTML report](docs/provider-trial-ui.md).
- [Launch a browser through a local gateway](docs/launch-local.md), [check how clients send destinations](docs/gateway-stats.md) or [compare local DNS servers](docs/dns-lab.md).

- [Review purchases and upcoming renewals](docs/purchase-history.md), [measure exit stability](docs/exit-audit.md), [schedule site and redirect checks across 2–20 countries](docs/region-report.md) or [verify a local certificate chain](docs/corporate-chain.md).
- [Set up a new workspace](docs/workspace-plan.md), [move an existing one in an encrypted file](docs/workspace-transfer.md), or [check a JavaScript page you own in Chrome](docs/browser-check.md).

- [Add checks from JSON](docs/check-bundle.md), [inspect exit regions](docs/exit-regions.md) or [test recovery from a network interruption](docs/network-lab.md) locally.
- [Set up a workspace from YAML](docs/workspace-plan.md), [list live group widget URLs](docs/dashboard-widgets.md) or [save private export patterns](docs/export-templates.md).
- [Cache and replay public HTTP files offline](docs/http-asset-cache.md) on one private gateway. Only fresh assets from listed sites qualify. HTTPS is excluded.

- [Connect your own proxies](docs/personal.md) from Webshare, Proxy-Cheap or Proxy-Seller, [schedule checks](docs/personal-schedule.md) and [export private history](docs/research-report.md).
- [Filter results by network](docs/network-facts.md), [inspect attempts](docs/check-explanation.md) or [compare regional redirects from saved HAR files](docs/redirect-report.md) without revisiting the sites.
- [Import local profile bundles](docs/gallery-bundle.md) after review, [merge encrypted views](docs/settings-transfer.md) or [create stopped groups with destination rules](docs/group-plan.md). [Group ports](docs/group-ports.md) support [traffic limits](docs/traffic-budget.md).

[VPN setup preview](docs/vpn-foundation.md) checks personal profiles without routing device traffic. [Stable results and automatic pauses](docs/result-stability.md) · [Compact an offline database copy](docs/orphans.md#compact-free-pages-into-a-new-file)

To measure [checking during collection](docs/run-overlap.md), run `python packaging/benchmark_run_overlap.py` from this checkout. The comparison uses local fixtures. [Provider limits](docs/provider-limits.md) apply to manual and scheduled personal checks.

[User guide](docs/guide.md) · [All documentation](docs/README.md) · [Privacy](docs/privacy.md) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)
