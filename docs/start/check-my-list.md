---
layout: guide
lang: en
title: "Check my own list of proxies"
description: "Paste your list and see which proxies open the site you need."
entrance: proxies
order: 13
---

# Check my own list of proxies

[Русский](check-my-list.ru.md)

You have a list of proxies and want to know which of them open the site you need.

**The button you need: Find and check**

## What to do

1. Open Proxy Workbench and choose **Sources** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
2. Untick **Load proxies from sources**. Now the app adds nothing from open lists.
3. Under **Add your own list**, paste your proxies, one per line. They look like `203.0.113.5:8080` or `socks5://203.0.113.5:1080`. You can also click **↑ Choose TXT file**.
4. Choose **Scan** on the left and click **Quick start**, if it is not open yet.
5. In **What do you need?**, choose **My website** and type the address of a site that you are allowed to check.
6. In **Stop after finding**, type how many proxies your list has. Otherwise the app stops at 20.
7. Click **Find and check**. The line below counts the proxies that work.
8. Click **Copy** to take them, or **Results** to see the speed of each one.

![The Sources page: open lists on the left, your own list on the right](../assets/screenshots/sources-dark.png)

## If it did not work

- **Your proxies have a login and a password.** This list does not accept them. Use [My proxies](../personal.md) instead.
- **Nothing was found.** Open **Results** and choose **Failed** to see the reasons. If the lines have no protocol, tick **Try HTTP, SOCKS4 and SOCKS5 for addresses without a protocol** in **Sources**.
- **There are addresses that are not yours.** The app remembers what it collected before.
- **Not everything was checked in time.** This quick check stops after three minutes. For a long list, use the full form on the **Scan** page. [The manual](../manual.en.md#check) explains it.

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
