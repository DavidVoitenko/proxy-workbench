---
layout: guide
lang: en
title: "One page from different countries"
description: "Check where a page opens, compare prices and get a message when something changes."
entrance: proxies
order: 24
---

# One page from different countries

[Русский](page-from-countries.ru.md)

1. [Find working proxies](../start/find-free-proxies.md). Open **Tools → One page from different countries**. You can also find it under **Proxies → Reports and comparisons**.
2. Paste a public HTTP or HTTPS link. Leave out personal data and private links. This computer looks up the site address. A proxy can see where you connect. With HTTP it can also read and change the page.
3. Pick up to 20 countries and press **Compare**. The first ten with the most working proxies are selected. **Refresh list** picks up new results. Use **CSV** or **JSON** to save the table.

## Read the table

Each row shows the outcome, elapsed milliseconds including retries, title, language, price and check time. A human check, sign-in or a proxy error can hide the real page. If detected, the row explains the problem and shows no price. A failure says only what happened on this route.

The app takes up to three fresh proxies per country from the current public results, one at a time in each country. It uses the recorded exit country when known, otherwise the proxy country. A shop may see another location. The usual certificate check runs first and rejects proxies found to forge sites. HTTPS also checks the site's certificate.

Only the initial HTML is read, up to 512 KiB per response, with up to three safe redirects. No scripts run. The app looks for a price with a currency in JSON-LD, microdata and Open Graph, then for a single clear amount in the text. **No price found** can mean the price appears only after the page runs a script. There is no currency conversion. A displayed price does not guarantee you can buy there. Taxes, delivery and your account can affect the final total.

For a browser check of your own site after scripts run, use [region-run](region-report.md).

## Watch and get messages

Tick **Watch this page** before pressing **Compare**. Choose desktop notifications, Telegram or a local webhook. Keep the app running. The existing job worker repeats the check at most once an hour, when available. It skips missed hours. If the proxies expire, run a new proxy search.

Up to ten links and their last 90 checks each are saved in the local workbench database. **History** shows the newest check first, marks changes and lists failed notifications. **Stop watching** removes the watch and history. The first check sets the starting point. A later change in availability or the displayed price, including a price appearing or disappearing, triggers one notice per selected channel.

Desktop notifications need system permission. For the other channels set these environment variables privately before starting the app. Do not put credentials in the link or command.

- For Telegram use `PROXY_WORKBENCH_TELEGRAM_BOT` for the bot token and `PROXY_WORKBENCH_TELEGRAM_CHAT` for the numeric chat ID. Start a chat with the bot first.
- Set `PROXY_WORKBENCH_PAGE_WEBHOOK` to a receiver on this computer, for example `http://127.0.0.1:8080/changes`. It receives a JSON POST with `event` set to `page_changed`, page number `id`, Unix time `at` and changed country codes in `countries`.

Notifications identify the saved page by number. They leave out the link, page text, prices and proxy addresses.

## Terminal and local API

~~~sh
proxy-workbench page-from-countries --list
proxy-workbench page-from-countries --url https://shop.example/item --country FR --country JP --format csv
proxy-workbench page-from-countries --url https://shop.example/item --watch --notify desktop --notify telegram
proxy-workbench page-from-countries --history 1
proxy-workbench page-from-countries --stop 1
~~~

Replace the example address and number. The default output is JSON. Use the same `--data` folder as the running app. A command alone does not start a timer.

Send a JSON POST to `/api/page-from-countries` on the local desktop port, with the same session or `X-Workbench-Token` header as the other desktop actions. Keep it private. Use `{"action":"list"}` for countries and watches. For one check send

~~~json
{"action":"check","url":"https://shop.example/item","countries":["FR","JP"]}
~~~

Omit `countries` for the default selection. The reply contains `rows` and `csv`. For a watch use `"action":"watch"` and optionally `"channels":["desktop","telegram","webhook"]`. Read it with `{"action":"history","id":1}` or remove it with `{"action":"stop","id":1}`.
