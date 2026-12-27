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

Tick **Watch this page** before pressing **Compare**. Choose desktop notifications, Telegram or a local webhook. Keep the app running. The existing job worker repeats the check at most once an hour, when available. It skips missed hours. If the proxies expire, the line of the page says so. Run a new proxy search, and the checks go on.

Up to ten links and their last 90 checks each are saved in the local workbench database. **History** shows the newest check first, marks changes and lists failed notifications. **Stop watching** removes the watch and history.

You get a message only about the page itself: it has begun or stopped to open, or its price has changed, appeared or disappeared. The first answer of the site is the starting point. A change counts when two answers in a row show it, so a message usually comes an hour after the first sign. This way one unusual proxy raises no alarm. If other countries show the same new price later that day, there is no second message.

There is no message when this computer is offline or the proxies have expired or failed. Such checks stand in the history, and many hours without any answer take only one place there. If a site blocks a country by not answering at all, the history says **Connection failed**, because that looks the same as a broken proxy.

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
