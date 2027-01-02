---
layout: guide
lang: en
title: "One page from many countries"
description: "Check where a page opens, compare prices and get a message when something changes."
entrance: proxies
order: 24
---

# One page from many countries

[Русский](page-from-countries.ru.md)

1. [Find working proxies](../start/find-free-proxies.md). Open **Proxies** and press **One page from many countries** above the list. In the advanced mode the section is called **Results**. The tool is also under **Tools**.
2. Paste a public HTTP or HTTPS link. Leave out personal data and private links. This computer looks up the site address. A proxy can see where you connect. With HTTP it can also read and change the page.
3. Pick up to 20 countries and press **Compare**. The first ten with the most working proxies are selected. **Refresh list** picks up new results. Use **CSV** or **JSON** to save the table.

When fewer than ten countries are known, the app asks Cloudflare (`1.1.1.1`) through the proxies themselves in which country sites see them. Only the country code is kept, for up to two hours and in memory only.

## Read the table

Each row shows the outcome, the time in milliseconds with all attempts, the price, the title and language of the page and the time of the check. If the page only asks you to prove that you are human or to sign in, or if the proxy itself has answered, the row says so and shows no price. A failure says only what happened on this route.

The app takes up to three fresh proxies per country from the current public results, one at a time in each country. It uses the recorded exit country when known, otherwise the proxy country. A shop may see another location. The usual certificate check runs first and rejects proxies found to forge sites. HTTPS also checks the site's certificate.

Only the initial HTML is read, up to 512 KiB per response, with up to three safe redirects. No scripts run.

A wrong price is worse than none, so the app does not guess:

- First it reads the data that shops publish for search engines: JSON-LD, microdata and Open Graph. Only the product of the page counts. Similar products and old, recommended, member and monthly prices are left out.
- Without such data it takes an amount from the text only if it stands there alone with its currency and the page names no other amount. The row then says **from the text of the page**. Look at the page itself before you rely on it.
- **Several prices, not clear which one** stands for sizes with different prices or for an old and a new price side by side.
- **No price found** often means that the price appears only after the page runs a script. "From 9.99", "10–20", a monthly payment or "free delivery over 50" is not taken for a price.

There is no currency conversion. A displayed price does not guarantee you can buy there. Taxes, delivery and your account can affect the final total. In CSV and JSON the field `price_note` says `text` or `several` and is empty otherwise.

For a browser check of your own site after scripts run, use [region-run](region-report.md).

## Watch and get messages

Tick **Watch this page every hour while the app runs** before pressing **Compare**. Watching checks only basic page availability and price — when this box is ticked, the ads/search and response-speed options below are not used. Choose desktop notifications, Telegram or a local webhook. Keep the app running. The existing job worker repeats the check at most once an hour, when available. It skips missed hours. If the proxies expire, the line of the page says so. Run a new proxy search, and the checks go on.

Up to ten links and their last 90 checks each are saved in the local workbench database. **History** shows the newest check first, marks changes and lists failed notifications. **Stop watching** removes the watch and history.

You get a message only about the page itself: it has begun or stopped to open, or its price has changed, appeared or disappeared. The first answer of the site is the starting point. A change counts when two answers in a row show it, so a message usually comes an hour after the first sign. This way one unusual proxy raises no alarm. If other countries show the same new price later that day, there is no second message.

There is no message when this computer is offline or the proxies have expired or failed. Such checks stand in the history, and many hours without any answer take only one place there. If a site blocks a country by not answering at all, the history says **No reply in time** or **Connection failed**, because that looks the same as a broken proxy.

Desktop notifications need system permission. For the other channels set these environment variables privately before starting the app. Do not put credentials in the link or command.

- For Telegram use `PROXY_WORKBENCH_TELEGRAM_BOT` for the bot token and `PROXY_WORKBENCH_TELEGRAM_CHAT` for the numeric chat ID. Start a chat with the bot first.
- Set `PROXY_WORKBENCH_PAGE_WEBHOOK` to a receiver on this computer, for example `http://127.0.0.1:8080/changes`. It receives a JSON POST with `event` set to `page_changed`, page number `id`, Unix time `at` and changed country codes in `countries`.

Notifications identify the saved page by number. They leave out the link, page text, prices and proxy addresses.

## Ads, search and human checks

Tick **Compare ads, human checks and search results** before pressing **Compare** to inspect the static page side-by-side across countries:

- Each row marks whether the site asked you to prove that you are human (`human_check`), and names the protection service when the headers or markup show it.
- The **Ads** column counts visible ad blocks, sponsored links and known ad-network `<script>`/`<iframe>` tags in the initial HTML (up to 50 total) and shows one short plain-text sample. Scripts do not run, so ads loaded dynamically by scripts are not counted.
- If you enter a **Search query (optional)** (with DuckDuckGo, Bing or Google) or a **Custom search link (optional)** (if it includes `{q}`, also enter a **Search query (optional)**), the app opens that search through the same countries. Up to 5 results and 5 ads are read from static HTML; the **Search** column shows your site's position (if found among those results) or the number of parsed results, plus ad count and the first result's host, or a human-check badge.
- The app reads `/robots.txt` through the proxy before each check, obeys `Disallow`, honors short `Crawl-delay` pauses and stops on `429` (`Retry-After`).

## Site speed from each country

Tick **Measure response speed (median, minus proxy delay)** to measure how fast the site answers from each country without blaming the proxy itself:

- The app sends up to three requests (1 to 5 in CLI/API) to the site through the working proxy and measures the time until the response headers arrive.
- It then sends the same number of requests to a control address (`1.1.1.1`) through the same proxy.
- The table shows the median adjusted time (`total - proxy`), with the raw total and proxy delay below it. If the proxy delay was higher than the total, the table shows `0 ms` with the note **proxy delay was higher**. In the desktop app, ticking this option also checks `/robots.txt` and runs the extended comparison table.

## For site owners: VPN visitors and check loops

Paste your link and pick countries above, expand **For site owners: do VPN visitors see the site or a check loop?**, and press **Check for VPN visitors**:

- **Opens cleanly** means the page returned normal content without a challenge or block.
- **One-time check** means the first response asked for verification, and one polite follow-up request with the returned cookies opened the page.
- **Endless check loop** means the site redirected in a loop or kept asking for verification on the second request.
- **Blocked** means the site returned a hard block (`403`, `451`, or VPN/proxy block text).
- **Too many requests (429)** stops without sending a second request.

The check never tries to solve or bypass a CAPTCHA. By default every request goes through the selected proxies and respects `/robots.txt`. Direct comparison from your own connection is **off** until you tick **Also check directly from this connection (sends one request past proxies)**. If the direct response asks for a check, the app sends one follow-up direct request (up to 2 direct requests in total).

## Check your address in blacklists (DNSBL)

Expand **Check my address in blacklists (DNSBL)** and press **Check blacklists**. Nothing runs until you press the button, and nothing is written to disk.

- Leave the field empty to check the public address currently visible to sites, or enter a public IPv4 or IPv6 address.
- The app checks DroneBL (`dnsbl.dronebl.org`), SpamCop (`bl.spamcop.net`), blocklist.de (`bl.blocklist.de`), Spamhaus ZEN (`zen.spamhaus.org`) and the Tor Project exit list (`dnsel.torproject.org`). For IPv4, an address is marked clean when at least 2 of the 4 abuse lists answer clean and none list it. For IPv6 only DroneBL applies; the other lists cover IPv4 only.
- Before calling an address clean, the app asks each list for its test address (`127.0.0.2`) so a silent or blocked list never looks clean.
- Spamhaus PBL (`127.0.0.10` / `127.0.0.11`) is marked separately as a dynamic-address policy range, because it is normal for home connections that do not send mail directly.
- Each list explains what a listing means, and shows removal instructions when the address is listed or in a policy range (with general next steps below).

## Terminal and local API

~~~sh
proxy-workbench page-from-countries --list
proxy-workbench page-from-countries --url https://shop.example/item --country FR --country JP --format csv
proxy-workbench page-from-countries --url https://shop.example/item --ads --search "example shop" --search-engine duckduckgo
proxy-workbench page-from-countries --url https://shop.example/item --speed --samples 3
proxy-workbench page-from-countries --url https://shop.example/item --owner-vpn --direct
proxy-workbench page-from-countries --blacklist
proxy-workbench page-from-countries --blacklist --ip 198.51.100.1
proxy-workbench page-from-countries --url https://shop.example/item --watch --notify desktop --notify telegram
proxy-workbench page-from-countries --history 1
proxy-workbench page-from-countries --stop 1
~~~

Replace the example address and number. The default output is JSON. Use the same `--data` folder as the running app. A command alone does not start a timer. Pass `--no-robots` only when testing your own site; it applies to `--ads`/`--search`, `--speed`, and `--owner-vpn` (basic checks and `--watch` do not read `/robots.txt`). `--blacklist` does not use `--url`, `--country`, or `--format csv`.

Send a JSON POST to `/api/page-from-countries` on the local desktop port, with the same session or `X-Workbench-Token` header as the other desktop actions. Keep it private. Use `{"action":"list"}` for countries and watches. For one check send

~~~json
{"action":"check","url":"https://shop.example/item","countries":["FR","JP"]}
~~~

Omit `countries` for the default selection. The reply contains `rows` and `csv`. Additional actions:

- `"action":"compare"` with optional `search_query`, `search_engine` (`duckduckgo`, `bing`, `google`), `search_url`, `measure_speed` (boolean), `samples` (1 to 5), `respect_robots` (boolean, default `true`).
- `"action":"speed"` with optional `samples` (1 to 5) and `respect_robots`.
- `"action":"owner_vpn"` with optional `compare_direct` (boolean, default `false`) and `respect_robots`.
- `"action":"blacklist"` with optional `ip` (public IPv4 or IPv6, empty for current visible address).
- For a watch use `"action":"watch"` and optionally `"channels":["desktop","telegram","webhook"]`. Read it with `{"action":"history","id":1}` or remove it with `{"action":"stop","id":1}`.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
