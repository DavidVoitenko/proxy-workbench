# Proxy Workbench press sheet

Facts, verified numbers, images, licensing, and contact details for writers, bloggers, reviewers, and directory editors.

## One-line description

Proxy Workbench is a free, open-source app that finds free VPN servers and free proxies in public lists, tests them from your own device and keeps the ones that work.

## Three-line description

People post free servers and proxies in public lists, but most of them never answer. Proxy Workbench tests them from your own computer or phone and keeps the ones that work now.
Someone who needs a blocked site presses one button and gets a VPN. Someone who needs proxies for a program types a site and copies the proxies that open it. Your own servers and proxies work too.
It runs on Windows, macOS, Linux and Android, an iPhone connects without a computer through the free sing-box app. There is no account and no usage statistics, and the code is open.

## Key facts

| Field | Value |
| --- | --- |
| Name | Proxy Workbench (desktop) and Workbench VPN (Android) |
| Repository | [github.com/DavidVoitenko/proxy-workbench](https://github.com/DavidVoitenko/proxy-workbench) |
| Website and guides | [proxyworkbench.com](https://proxyworkbench.com/) |
| Browser demo (no install, sample data) | [proxyworkbench.com/try.html](https://proxyworkbench.com/try.html) |
| Platforms | Windows x64, macOS (Apple Silicon and Intel), Linux (x86_64 and ARM64), Android 10+ (ARM64, ARMv7, x86_64, Android TV and Google TV), Docker, Python 3.11+ |
| iPhone | No computer needed: [our profile](https://proxyworkbench.com/iphone.html) in the free sing-box app, or the built-in VPN. No app of our own in the App Store |
| Telegram bot | [@ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot): sets up a VPN on an iPhone, Android or computer step by step and gives proxies for Telegram |
| Telegram channel | [@ProxyWorkbench](https://t.me/ProxyWorkbench): new versions and news |
| Videos | [YouTube](https://www.youtube.com/@ProxyWorkbench) · [TikTok](https://www.tiktok.com/@proxyworkbench) · [Instagram](https://www.instagram.com/proxyworkbench/) |
| Stack | Desktop: Python + local browser UI + SQLite + Mihomo core. Android: Java + Go/Mihomo engine |
| Account and analytics | No account, no usage statistics, no crash reports ([Privacy](privacy.md)) |
| Own servers | None. The app is free, runs no servers of its own and sells no keys |
| First commit | 24 September 2026 |
| Languages | 24 on the desktop, on Android, on the website and in the browser extension |
| Current version | 4.6.0 (details in [CHANGELOG.md](https://github.com/DavidVoitenko/proxy-workbench/blob/main/CHANGELOG.md)) |

### Important limits to state plainly

- Free servers and proxies belong to strangers. The owner sees which sites you open and can read unencrypted pages. Keep passwords and banking away from them.
- Windows and macOS installers currently have no publisher signature. Users compare the SHA-256 checksum against `SHA256SUMS` on GitHub Releases before opening a file. The Android APK is signed with the project key.
- A check from GitHub Actions filters dead addresses, but reachability depends on each user's own network and changes every hour. The app still checks every server locally before connecting.

## Verified numbers

Always include the date and note that public servers change every hour.

### Catalog and test suite

| Metric | Number | Source |
| --- | --- | --- |
| Enabled public proxy lists | 113 (163 total in catalog) | `proxy_workbench/source-catalog.json` |
| Public VPN server lists | 23 whole lists plus 45 per-country files | `proxy_workbench/unblock/public_sources.json` |
| Automated tests | 22,000+ on Windows, macOS, and Linux | GitHub Actions workflow `ci.yml` |

### Three-hour GitHub Actions robot (23 December 2026)

Workflow `.github/workflows/fresh-servers.yml` runs on `ubuntu-latest` about every 3 hours (it looks twice an hour whether the list is older than 2 hours 45 minutes) and writes `fresh.txt`, `proxies.txt`, and `fresh.json` to the single-commit orphan branch `servers`.

| Run (UTC) | Asked | Opened a page | Real exit country (no WARP) | Published | Countries |
| --- | --- | --- | --- | --- | --- |
| VPN servers, 12:26:27 UTC | 8,193 | 5,462 (66.7%) | 5,345 (65.2%) | 1,282 | 56 |
| VPN servers, 13:15:03 UTC | 8,230 | 5,446 (66.2%) | 5,318 (64.6%) | 1,308 | 54 |
| HTTP/SOCKS5 proxies, 13:22:29 UTC | 10,000 | 186 (1.86%, HTTPS twice) | 153 (1.53%) | 149 (109 HTTP, 40 SOCKS5) | 47 |

- **49-minute churn (12:26 UTC to 13:15 UTC):** 819 servers stayed in both published snapshots, 463 left, and 489 new ones entered. `KZ` (1) and `TH` (1) dropped out; `BG` moved 28 to 38, `IN` 13 to 23, `TR` 36 to 29.
- **Protocol mix (13:15 UTC):** Shadowsocks (`ss`) 499, VLESS 424, VMess 234, Hysteria 2 87, Trojan 64.
- **Country balance:** 18 countries hit the per-country cap of 40 servers; rare countries kept all working servers (for example `IS` 2, `LV` 2, `LU` 3, `AE` 3).
- **Proxy top countries (13:22 UTC):** ID 18, US 17, JP 8, BD 7, MX 7, CN 6, SG 6, VE 6, IN 5, PH 5.

### Earlier single-connection sample (22 December 2026)

Measured on one home connection:

- From 129 public lists (639,767 unique addresses), a random sample of 20,122 addresses yielded 83 working HTTPS proxies (0.4%) and 651 untrusted certificates.
- Overlap signal: addresses listed in 12+ lists worked 63 of 4,746 times; addresses in 1 list only worked 3 of 3,849 times.
- Pacing effect: without a connection-rate cap, a home router dropped live proxies (89 of 191 found vs 187 of 191 with the cap).
- Claimed vs real country on VPN lists: across 16 country-sorted lists, 180 of 445 opened a page and 114 of 445 came out in the claimed country. On an exit-checked list (`Au1rxx/free-vpn-subscriptions`), 287 of 392 opened a page and 286 of 392 matched the country.

## Pictures to use

Please label screenshots marked "sample data" accordingly.

| Preview | Asset | Description |
| --- | --- | --- |
| <img src="assets/icon.png" alt="Proxy Workbench icon" width="72"> | [PNG 256×256](assets/icon.png) | App icon |
| <img src="assets/social-preview.png" alt="Proxy Workbench social card" width="140"> | [PNG 1280×640](assets/social-preview.png) | Social card |
| <img src="assets/screenshots/open/connected.webp" alt="Desktop connected screen" width="140"> | [WebP](assets/screenshots/open/connected.webp) · [RU](assets/screenshots/open/connected.ru.webp) | Desktop connected screen (sample data) |
| <img src="assets/screenshots/open/android-on.webp" alt="Android connected screen" width="72"> | [WebP](assets/screenshots/open/android-on.webp) · [RU](assets/screenshots/open/android-on.ru.webp) | Android connected screen (sample data) |
| <img src="assets/screenshots/open/android-countries.webp" alt="Android countries list" width="72"> | [WebP](assets/screenshots/open/android-countries.webp) · [RU](assets/screenshots/open/android-countries.ru.webp) | Android countries list (sample data) |
| <img src="assets/screenshots/open/quick-start-found.webp" alt="Working free proxies found" width="140"> | [WebP](assets/screenshots/open/quick-start-found.webp) · [RU](assets/screenshots/open/quick-start-found.ru.webp) | Working free proxies found (sample data) |
| <img src="assets/screenshots/open/gateway.webp" alt="Local rotating proxy gateway" width="140"> | [WebP](assets/screenshots/open/gateway.webp) · [RU](assets/screenshots/open/gateway.ru.webp) | Local rotating proxy gateway screen (sample data) |

## Licence

- Desktop application and browser extension: [AGPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE). Versions up to and including 4.0.0 stay under MIT: [COPYRIGHT.md](https://github.com/DavidVoitenko/proxy-workbench/blob/main/COPYRIGHT.md)
- Android application as a whole (includes Mihomo engine): [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE)
- Bundled third-party components and licences: [THIRD_PARTY_NOTICES.md](https://github.com/DavidVoitenko/proxy-workbench/blob/main/THIRD_PARTY_NOTICES.md)

## Contact

For the press and partnerships, write to the maintainer on Telegram: [@david1799](https://t.me/david1799). Everything else goes through GitHub, where posts are visible to everyone next to your GitHub username:

- **General questions:** [GitHub Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions)
- **Bug reports and feature requests:** [GitHub Issues](https://github.com/DavidVoitenko/proxy-workbench/issues)
- **Security vulnerabilities (private):** [GitHub Security Advisories](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new)
- **Tell where it works for you (4 choices, auto-counted):** [Network report form](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)
- **Detailed network notes:** [GitHub Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions)
- **New versions and news:** [Telegram channel @ProxyWorkbench](https://t.me/ProxyWorkbench)
- **Step-by-step setup:** [Telegram bot @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)
- **Videos:** [YouTube](https://www.youtube.com/@ProxyWorkbench) · [TikTok](https://www.tiktok.com/@proxyworkbench) · [Instagram](https://www.instagram.com/proxyworkbench/)

## Write about us

Five concrete story angles with verifiable data in the repository:

- **64.6% vs 1.53% in the same hour:** Why free VPN server links answered over forty times more often than free HTTP/SOCKS5 proxies on the same GitHub Actions runner (`fresh-servers.yml`).
- **49-minute churn in open lists:** Tracking how 463 servers left and 489 arrived in less than an hour, and how a single-commit orphan branch keeps repository history small.
- **Why a flag in a server title is only a claim:** Measuring 16 country-sorted lists (114 of 445 matched) against exit-checked lists (286 of 392 matched) and verifying exit country behind the engine itself.
- **How a home router makes live proxies look dead:** Why aggressive concurrency dropped 191 live proxies down to 89 found, and how adaptive pacing brought it back to 187.
- **Honest UX for third-party servers:** Explaining risks directly before consent, blocking unencrypted traffic on free servers, keeping passwords and banking off them, and letting one button handle both a personal server and a fallback.
