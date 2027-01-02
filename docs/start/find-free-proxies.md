---
layout: guide
lang: en
title: "Find free proxies that work"
description: "Collect free proxies from open lists and keep only those that open the site you need."
entrance: proxies
order: 20
---

# Find free proxies that work

[Русский](find-free-proxies.ru.md)

A proxy is somebody else’s computer that passes your requests on. The site then sees its address instead of yours. Open lists hold thousands of free proxies, and most of them are dead. The app tests them until it has enough that work.

The app begins with a list that was checked a few hours ago, and takes other open lists when that one is missing. Either way it tests every proxy once more on your own device.

> **You just want blocked sites to open?** Then [press one button](connect.md) instead: that is easier and faster.

This works on a computer and [on an Android phone](#on-an-android-phone).

**The button you need: Find**

## What to do

1. Open Proxy Workbench and choose **Check** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Type the site that the proxies must open, or leave the field empty. Check only sites that you are allowed to check.
3. Press **Find**. The line below counts: **Found 7 / 20**. The search takes up to three minutes.
4. Press **Copy**. The addresses that work are now on your clipboard, one per line.
5. Paste one of the addresses, or the whole list if your program takes lists, into its proxy settings. Or let the app switch between them: [One address for my program](one-address.md).

![The app has found proxies that work](../assets/screenshots/open/quick-start-found.webp)

## From the country table

- **In the app.** Open **Internet → Countries** and press the proxies icon beside a country or **Proxies of this country** on the country page. **Proxies** opens with that country already selected. No search starts automatically: if the list is empty, the app offers a **Start search** button.
- **On the website.** On the [proxies by country](https://proxyworkbench.com/proxies-country.html) page, the **Proxies of this country** button on a card copies that country's ready addresses in one click, one per line. Click the country name to open its full list and protocol filter.

## On an Android phone

1. In [Workbench VPN](phone-android.md), tap **More**, then **Free proxies**.
2. Tap **Find proxies**. The first ones usually come within ten seconds. The search ends at 30 proxies or after four minutes, or when you leave the page.
3. You need a certain country or only **HTTP** or **SOCKS5**? Choose it above the list.
4. Tap a proxy to copy its address or to connect through it. **Copy all** takes the whole list.

**One thing to know.** Strangers run free proxies: never type passwords or open your bank through them.

## If it did not work

- **Few or none were found.** Open **More settings**, empty the **Countries** field, tick **All enabled sources** and press **Find** again.
- **They do not open Telegram or YouTube.** Open **More settings**, choose that in **What do you need?** and search again.
- **They are slow, or sites take you for a robot.** Tick **Only fast** or **Only clean** under **Find** and search again. The search then takes longer.
- **“Service unavailable.”** The site itself does not answer or asks you to wait. Check its address and try later.
- **They worked an hour ago and no longer do.** That is normal for free proxies. Check again right before you use them.
- **You want to know why a proxy failed.** Choose **Proxies** on the left, open **More settings** and choose **Failed**.
- **The home internet is slow during the search.** Many connections at once load a small router. The app slows down when the router refuses them. Wait until the search ends.
- **The names on the left are different.** **Advanced mode** is on. Press it at the top to go back to the simple view that this page describes.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
