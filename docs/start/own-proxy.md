---
layout: guide
lang: en
title: "Connect through my own proxy"
description: "Paste what the seller sent. The app checks the proxy on your sites and connects."
entrance: open
order: 10
---

# Connect through my own proxy

[Русский](own-proxy.ru.md)

You bought a proxy and want the computer or the phone to go online through it, as through a VPN. Nothing has to be rewritten: the app reads a line, a table, a letter with “Login: … Password: …” and a Telegram link.

**The button you need: Check and connect**

## On a computer

1. Copy everything the seller sent.
2. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Press **I have my own proxy** and paste what you copied into the box.
4. Press **Check and connect**. The app finds out the kind of the proxy, checks that sites open through it and connects.
5. When you see **You are connected**, look at the country. If the message of the seller named one and sites see another, the app says so.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="The message of the seller in the field, under it the button Check and connect" width="440">

## On a phone

- **Android:** in [Workbench VPN](phone-android.md), tap **More**, then **My own server or proxy**. Paste the line and tap **Check and connect**.
- **iPhone:** add the proxy on the computer, then [pass it on with a code](phone-iphone.md#3-with-my-own-proxy).

## One address or many

- **Several proxies.** Paste them all, one per line. The app uses the fastest and moves on when one fails. When none of yours answers, it asks before it takes a free server.
- **Always the same address.** Open **All ways and settings → For experienced people → My servers** and press **Use** next to one proxy. The app then stays with it.
- **A new address for every connection.** That is for programs, not for a browser: [One address for my program](one-address.md).
- **Check a long list on your site.** See [Check my own list](check-my-list.md).

**One thing to know.** The seller sees which sites you open. An ordinary proxy does not encrypt, so your internet provider and the owner of the Wi-Fi see them too.

## If it did not work

- **“Wrong login or password”.** Copy them again. Some sellers let you in only from an internet address that you have entered in your account on their site.
- **The proxy does not answer.** Check in your account that it is paid and switched on.
- **The app asks for the kind of the proxy.** Look in the seller’s message for HTTP, HTTPS or SOCKS5 and choose it.
- **SOCKS4.** The VPN cannot use this old kind. Ask the seller for SOCKS5.
- **A site refuses the address.** Many people use the same proxy. Ask for another address.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
