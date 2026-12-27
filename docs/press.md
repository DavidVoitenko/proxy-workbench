# Proxy Workbench press sheet

## In one sentence

Proxy Workbench is a free, open-source app for finding and testing public VPN servers and proxies or connecting through your own server.

## How it works

On a computer or Android device, choose your own server or allow the app to search public lists. It tests connections from your network. On a computer you can also find proxies that can open a particular website.

[On iPhone](https://proxyworkbench.com/iphone.html), you can get started without a computer. Proxy Workbench has no app of its own in the App Store. Install the free sing-box app, add our profile for one country or all countries and turn on the VPN in sing-box. The app can switch servers if one stops responding.

Another option uses the [built-in iOS VPN](https://proxyworkbench.com/iphone.html#builtin) with an unsigned VPN Gate profile. You choose the server and update the list manually. If the connection drops, traffic may go outside the VPN.

## Key facts

| Field | Value |
| --- | --- |
| Name | Proxy Workbench (desktop) and Workbench VPN (Android) |
| Repository | [github.com/DavidVoitenko/proxy-workbench](https://github.com/DavidVoitenko/proxy-workbench) |
| Website and guides | [proxyworkbench.com](https://proxyworkbench.com/) |
| Browser demo (no install, sample data) | [proxyworkbench.com/try.html](https://proxyworkbench.com/try.html) |
| Platforms | Windows x64, macOS (Apple Silicon and Intel), Linux (x86_64 and ARM64), Android 10+ (ARM64, ARMv7, x86_64), Android TV and Google TV, Docker, Python 3.11+ |
| Browsers | The [extension](start/extension.md) changes proxy settings only in the browser. Choose a country per site with free proxies in Chrome, Edge and Firefox, or per tab in Firefox |
| Languages | 24 in the desktop app, Android app and browser extension |
| Privacy | No project account required. The app sends no usage analytics or automatic crash reports to the project. [Details](privacy.md) |
| Releases | [Latest release](https://github.com/DavidVoitenko/proxy-workbench/releases/latest) · [What changed](https://github.com/DavidVoitenko/proxy-workbench/blob/main/CHANGELOG.md) |

## How to report the results

The [server page](https://proxyworkbench.com/servers.html) shows when the checks ran and how many servers responded in each country. Include the time of the check when quoting figures. A server that responds on one network may be unreachable on another.

Other people operate the free servers and proxies in public lists. We’re not responsible for those servers. Operators may see the sites you visit and read or change unencrypted traffic. Use a connection you trust for passwords and banking.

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
- **Report where it works for you:** [Network report form](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)
- **Detailed network notes:** [GitHub Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions)
- **Videos:** [YouTube](https://www.youtube.com/@ProxyWorkbench) · [TikTok](https://www.tiktok.com/@proxyworkbench) · [Instagram](https://www.instagram.com/proxyworkbench/)

## Story ideas

- How to [choose an iPhone profile](start/iphone-auto-switch.md) and check which country websites see.
- How to [compare gaming latency](vpn/game-mode.md) with and without a VPN, and when a direct check needs your consent.
- How to [compare a page across countries](proxies/page-from-countries.md) and interpret the results.
