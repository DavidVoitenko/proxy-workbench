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

**The button you need: Find and check**

## What to do

1. Open Proxy Workbench and choose **Sources** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
2. Untick **Load proxies from sources**. Now the app adds nothing from open lists.
3. Under **Add your own list**, paste your proxies, one per line. They look like `203.0.113.5:8080` or `socks5://203.0.113.5:1080`. You can also press **↑ Choose TXT file**.
4. Choose **Scan** on the left and press **Quick start**, if it is not open yet.
5. In **What do you need?**, choose **My website** and type the address of a site that you are allowed to check.
6. Press **Find and check**. The line below counts the proxies that work.
7. Press **Copy** to take them, or open **Results** to see the speed of each one.

![The Sources page: open lists on the left, your own list on the right](../assets/screenshots/sources-dark.png)

## If it did not work

- **Your proxies have a login and a password.** This list does not take them. Use [My own proxy](own-proxy.md) to connect through them, or [My proxies](../personal.md) to check many.
- **The app stopped at 20.** In **Stop after finding**, type how many proxies your list has.
- **Nothing was found.** Open **Results** and choose **Failed** to see the reasons. If the lines have no protocol, tick **Try HTTP, SOCKS4 and SOCKS5 for addresses without a protocol** in **Sources**.
- **There are addresses that are not yours.** The app remembers what it collected before.
- **Not everything was checked in time.** This quick check stops after three minutes. For a long list, use the full form on the **Scan** page. [The manual](../manual.en.md#check) explains it.
