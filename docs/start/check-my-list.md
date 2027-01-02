---
layout: guide
lang: en
title: "Check my own list of proxies"
description: "Paste your list and see which proxies open the site you need."
entrance: proxies
order: 21
---

# Check my own list of proxies

[Русский](check-my-list.ru.md)

You have a list of proxies and want to know which of them open the site you need.

**The button you need: Find**

## What to do

1. Open Proxy Workbench. If it asks what you would like to do on first start, choose **Find proxies**. Then choose **Sources** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Turn off **All public lists**. Now the app adds nothing from open lists.
3. Open **More settings**. Under **Add your own list**, paste your proxies, one per line. They look like `203.0.113.5:8080` or `socks5://203.0.113.5:1080`. You can also press **↑ Choose TXT file**.
4. Choose **Check** on the left.
5. Type the address of a site that you are allowed to check.
6. Press **Find**. The line below counts the proxies that work.
7. When the check finishes, press **Copy** to take them, or choose **Proxies** on the left to see how fast each one answers.

![The page Sources: the public lists in groups, each with a switch](../assets/screenshots/open/sources.webp)

## Proxies that forge sites

Some free proxies show a forged copy of a site in place of the real one, to read what you type. When you check an HTTPS site, the app looks for them by itself: it asks every working proxy for the certificates of two well-known sites (ordinary SOCKS4 proxies that do not accept site names cannot be checked this way and are marked as not compared). A proxy that shows false certificates goes to **Failed** with the reason “Forges websites: shows a false certificate”. Do not use it even for sites without a password.

## If it did not work

- **Your proxies have a login and a password.** This list does not take them. Use [My own proxy](own-proxy.md) to connect through them, or [My proxies](../proxies/personal.md) to check many.
- **The app stopped at 20.** On the **Check** page, open **More settings** and type in **Stop after finding** how many proxies your list has (up to 1,000). For more than 1,000, use the full form below it (**Find and check**).
- **Nothing was found.** Choose **Proxies** on the left, open **More settings** (in a narrow window: **Filters and export → More**) and choose **Failed** to see the reasons. If the lines have no protocol, open **More settings** in **Sources** and tick **Try HTTP, SOCKS4 and SOCKS5 for addresses without a protocol**.
- **There are addresses that are not yours.** The app remembers what it collected before. To check only your list, open **More settings** in **Sources**, create a new collection under **Collections and the scope of the check** and choose it in **Scope of the check**.
- **Not everything was checked in time.** This quick check stops after three minutes. For a long list, open **More settings** on the **Check** page, add the site under **Which services to check** and press **Find and check**. [The manual](../program/manual.en.md#check) explains it.
- **The names on the left are different.** **Advanced mode** is on. Press it at the top to go back to the simple view that this page describes.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
