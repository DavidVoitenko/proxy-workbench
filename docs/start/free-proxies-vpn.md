---
layout: guide
lang: en
title: "A free VPN through free proxies"
description: "The app finds free proxies, checks them on your sites and connects through one that works."
entrance: open
order: 11
---

# A free VPN through free proxies

[Русский](free-proxies-vpn.ru.md)

The button **Connect** already tries free proxies when you allow strangers’ servers and nothing better is found. Use this page when you want exactly them, for example for one site.

**The button you need: Find and connect**

## What to do

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **All ways and settings**, then **Free ways: without a server, Telegram**.
3. Open **Free proxies found and checked by the app**.
4. Type the site you need, or leave the field empty.
5. Tick **I understand the risk and will not enter passwords** and press **Find and connect**. The app reads open lists and counts: **Checking which ones work**.
6. When you see **You are connected**, open the site.

<img src="../assets/screenshots/open/free-proxies.webp" alt="The app counts free proxies that have been checked" width="440">

## What the app checks

- That the site you named really opens through the proxy.
- That nobody swaps the certificate of this site at that moment. A proxy that is caught doing so is dropped.
- That the proxy still works. When it dies, the app takes the next one, and it tells you when few are left.

## What the owner of a proxy sees

Strangers run these proxies. The owner sees your address and which sites you open. What you read and write on a site with `https://` stays closed to them. Usually your internet provider also sees which sites you open, because the connection to a free proxy is rarely encrypted.

**When not to use it:** for the bank, mail, work and anything with a password. Take [your own proxy](own-proxy.md) for that.

## If it did not work

- **No proxies were found.** Leave the field for the site empty and press the button again.
- **It is slow.** That is usual for free proxies. Open **Free proxies found and checked by the app** again and press **Find and connect** (when fewer than 3 checked proxies are left, the **Find more free proxies** button appears right on the **Internet** page).
- **It worked and stopped.** Free proxies live for hours, not months. Search again.
- **You need the addresses themselves.** See [Find free proxies that work](find-free-proxies.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
