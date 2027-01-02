# Privacy and responsible use

## In short

- **What we collect: nothing.** The project has no servers, no accounts, no usage statistics, and no automatic crash reports.
- **Who sees what.** The owner of a free server or proxy sees which sites you open and can read or change pages without HTTPS. Direct network checks see your own IP address.
- **What is stored on your device.** Settings, history, saved links, and proxies stay in your local data folder (`proxies.sqlite3` and `personal.sqlite3`). Saved links and proxies are stored without encryption unless you use the optional encrypted file.
- **Whom the program contacts.** Once a day it checks GitHub for a new version. If you allow free servers, it reads public lists and checks which ones answer. When you press **Connect**, it checks your network first and opens a few well-known sites.
- **Full technical list.** Every host, optional provider integration, CLI flag, and local file is listed unchanged in the [Technical privacy reference](privacy-technical.md).
- **Live list since start.** See the exact host names the app itself contacted in the current run at **Internet → All ways and settings → What the program contacted** ([guide](program/what-it-asks.md)).

**Proxy Workbench sends no usage analytics or automatic crash reports to the project.** You do not need a project account. Network checks still contact other people’s servers. Their operators may keep logs.

## Before your first check

- Test availability and response times only on services and proxies you have permission to use. Respect site rules, rate limits and local laws. Do not bypass access controls or disrupt other users.
- A public proxy sees your IP and destination. It can read or change plain HTTP traffic. Keep passwords, payment details, cookies and API keys out of test URLs, headers and traffic through public proxies. A passing check proves neither safety nor anonymity.
- For an offline tour, use the built-in demo. To stop repeat checks, disable schedules and watch mode. Closing a browser tab can leave a job running.

## What connects and how to opt out

| Action | Destination and controls |
| --- | --- |
| Updates | Once a day the app asks `api.github.com` (or `github.com`) for a new release and downloads files from GitHub. Turn it off in **Auto-update** behind the gear or with `PROXY_WORKBENCH_UPDATES=off`. If you turned on **Backup download places**, `raw.githubusercontent.com`, `cdn.jsdelivr.net`, `proxyworkbench.com` and your own address see the request too when GitHub does not respond or does not give the file. On Android your own address is asked at every check. |
| Links to GitHub | Discussions, releases and report forms open `github.com` in your browser. Nothing is posted until you submit it. |
| Block ads and trackers | Only after you switch it on: downloads the public list from `adguardteam.github.io`, again once every 7 days while connected. |
| Collect and check proxies | List hosts from your selected sources see your IP. Disable downloads or pass `--no-sources` to check local files only. Checks target `https://example.com/` by default; use `--no-gateway` to leave the local gateway off. |
| One page from many countries | Only after **Compare**, and hourly for a page that you watch: this computer looks up the name of the site, and public proxies open the page. If you choose Telegram for messages, the number of the page and the country codes go to `api.telegram.org`. **Stop watching** ends it. |
| Direct diagnostics | Only when you run `diagnose control`: resolves `example.com`, checks `1.1.1.1:443` and probes the targets you pass. |
| Manual source updates | Uses `raw.githubusercontent.com` or your `PROXY_WORKBENCH_SOURCES_URL`. Country and network databases come from `download.db-ip.com`. |

Bundled destinations come from [source-catalog.json](../proxy_workbench/source-catalog.json), [sources.json](../proxy_workbench/sources.json), and [service_sets.json](../proxy_workbench/data/service_sets.json). For every provider API, DNSBL, speed test, anonymity judge, and full host list, see the [Technical privacy reference](privacy-technical.md).

## What stays on the device

- One file for the next login on Linux, only while the system proxy is on: `~/.config/autostart/proxy-workbench-restore-proxy.desktop`, with the paths of the app and its data folder. It gives your previous proxy back after a power cut and goes when you disconnect ([details](start/free-vpn-linux.md)).
- Main database: `proxies.sqlite3` (addresses, profiles, jobs and observations).
- Personal proxies: `personal.sqlite3` (addresses and metadata; passwords go to the OS vault) or the optional encrypted `personal.pwv`.
- Gateway password: `gateway-password.json` (readable only by your account; excluded from exports).
- One line for the next sign-in on Windows, only while the system proxy is on: `ProxyWorkbenchReturnProxy` in the key `RunOnce` of your account, with the paths of the app and its data folder. It gives your previous proxy back after a power cut and goes when you disconnect ([details](start/fix-internet.md)).
- One-time star prompt counter: `project-sign.json` (deleted after the single prompt; never sent).
- Helper for the whole computer, only if you allowed it: a copy of the app in a folder of the administrator, and a note with the number of your account, the version and a checksum. No servers, sites or keys. **Ask me every time again** or **Remove everything from this computer** [takes it away](start/whole-computer.md).
- Browser: your choice of language, theme and view, and the page [“Proxy Workbench is closed”](program/everyday-help.md) that a bookmark shows. There is nothing about you in it.
- Cleanup: `clear-data --yes` removes the main database, runtime reports and exports while keeping settings, denylist, personal entries, annotations, backups and browser storage.

For every optional file, cache, HAR review, local listener, and diagnostic artifact, see the [Technical privacy reference](privacy-technical.md).

## Browser extension

This part is about the [extension for browsers](start/extension.md) from a browser store or from our archive.

- **What we collect: nothing.** The extension has no account, analytics, identifiers or crash reports and sends nothing to the project.
- **What stays in your browser.** Proxy source, country, site list, exceptions, theme, language and the accepted warning. If you enter your own proxy, its address, login and password stay there too. The browser does not encrypt them separately, so anyone who can open your browser profile can read them. Removing the extension deletes all of it.
- **What the extension reads.** When you open its window, it reads the address of the current tab to offer **Only this site**. It does not read or change pages and keeps no history.
- **What goes through a proxy.** After you click **Connect**, the browser sends its traffic through the proxy that you chose. The owner of the proxy sees your IP address and which sites you open. Strangers run the free proxies, and the extension asks you to confirm this before the first one. Through them it sends only HTTPS and WSS.
- **Your own proxy.** The login and password go only to that proxy.
- **What the extension contacts.** It reads the public proxy list from `raw.githubusercontent.com` or, if that does not answer, from `raw.githack.com` and `cdn.jsdelivr.net`. It opens `www.gstatic.com` through the proxy to check that it works. **Check IP and WebRTC** asks `api64.ipify.org` for your address and shows it only to you. These services see the address of the request.
- **How to stop.** Click **Disconnect** and the previous browser settings return.

The extension uses data only to route this browser through the proxy that you chose. We do not sell data, do not pass it to others for any other purpose and do not use it for advertising or credit decisions. The use of information received from browser interfaces complies with the Chrome Web Store User Data Policy, including the Limited Use requirements.

Questions: `contact@proxyworkbench.com`.

## Open internet

Each address is contacted only after you press the matching button, except for updates, server lists on the phone, the daily reserve check, and features you turn on to start automatically.

- **Free servers and proxies** are run by strangers. Their owners see which sites you open and can read or change pages without HTTPS.
- **Sealed and Double protection** keep sites hidden from the first server (and your address hidden from the second server or Cloudflare WARP).
- **Android app** stores recent crash notes locally for 14 days without sites, servers or addresses, and sends nothing to the project.
- **What happened** in the Android app is a list without sites, addresses or names of servers and networks. It is written on the phone only if you turn on **Keep for 7 days**. **Traffic** keeps sums for 62 days. Nothing of it is sent.
- **Live servers page** shows charts from our own checks on GitHub every three hours (`history.json`: up to 90 days, under 200 KB) and from voluntary public GitHub reports once at least five people stand behind a number. The app itself sends nothing about its users and counts nobody.
- **Exit through your home while travelling.** After **Check my home network** the app asks the router and `stun.cloudflare.com` for the address of your home. While the exit is on, it repeats this question from time to time to notice a new address. If you choose a [meeting point](start/home-exit.md) instead of an open port, the app also asks `stun.nextcloud.com` and keeps the home registered at `realm.hy2.io` or at your own meeting point. They learn the address of your home, and your devices ask the same servers when they connect.
- **Home computer from another city and Minecraft with a friend.** After **Create invitation** or **Open again** the app does the same while the access is open. The guest sees the address of your home, and your computer sees the address of the guest.
- **Helping others get online.** The button **Open the Snowflake site** opens `snowflake.torproject.org` in the browser. The app itself never contacts this site.
- **Is everything all right?** on a computer starts only when you press a button, and it does not ask the network while you are connected. Without a connection the app opens `example.com`, asks for one random name below `github.io` and compares the time with `www.wikipedia.org`, `www.gstatic.com` and `1.1.1.1`: they see your address. If you hide your address, this needs a separate yes. The report stays with you until you send it yourself.
- **Sign-in to hotel Wi-Fi.** The separate window lets out the sign-in page of this network, `example.com` and, where that one is closed, `connectivitycheck.gstatic.com`. Other sites open in it only after you press a button.
- **The check of a break** tries for ten seconds to get past the VPN to `1.1.1.1` and `2606:4700:4700::1111` and to ask for random names below `github.io`. If the protection lets that through, Cloudflare and the name service of your network see your address.
- **Programs past the VPN** reads the open connections of your account on the computer itself. Nothing is sent to anybody or saved.
- **VPN check** starts only when you press a button. The browser asks `www.cloudflare.com` (`/cdn-cgi/trace`) for your visible address and country and may also use `1.1.1.1` or `2606:4700:4700::1111`. It contacts `stun.cloudflare.com` for WebRTC. **Check deeper** adds a DNS check through `bash.ws` and six temporary names. These services see the address used for the request. The page does not store the result.
- **iPhone and iPad**. On `iphone.html` you can add our profile to the free sing-box app or install an unsigned VPN Gate profile in Settings. We are not responsible for the servers. The page loads no `telegram.org` script and never reads your Telegram name or phone number. Choosing a country or a profile with controls loads a list from `raw.githubusercontent.com` or `cdn.jsdelivr.net`. **Show last check** retrieves check details and the VPN Gate file from GitHub.
- **Home Screen shortcut** (`my.html`) opens a web page. The sing-box app starts the VPN, optionally through a shortcut you set up. On either page, **Check VPN** contacts `www.cloudflare.com`. Saving an offline copy keeps the page, profile selection, country, check time and public server counts on this device. Turn the option off to remove the copy.
- **The bot @ProxyWorkbenchBot** runs on Telegram’s servers (`tgcloud.ai`). It keeps no chat log and no user database. It keeps your profile number for one minute to limit request rate. To avoid asking for a GitHub star twice, the bot marks it in the chat menu button. The Mini App loads the Telegram Web App script (`telegram.org`), reads server and proxy lists from GitHub (`raw.githubusercontent.com`), saves favorite countries only on your device (`pw.favorites`), and contacts Cloudflare (`www.cloudflare.com`) only when you press **Check**.
- **Telegram proxies**. The page loads the list from GitHub. You confirm each address in Telegram. The proxy owner sees your IP address and connection time.
- **Operator reports** are never sent automatically; you read the whole text first. A GitHub form is public; a file or QR code is not. Accepted public reports feed the open operator map (`networks.html`), built weekly on GitHub with groups under 5 hidden.

See the complete host-by-host table for desktop, Android, Tor, WARP, browser extension, own server, and non-contacted code names in the [Technical privacy reference](privacy-technical.md).
