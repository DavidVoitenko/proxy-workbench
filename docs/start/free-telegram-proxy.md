---
layout: guide
lang: en
title: "Working free proxy for Telegram"
description: "Get Telegram working with a local bridge without strangers' servers, fresh free SOCKS5 proxies checked every 3 hours, or one-button VPN."
entrance: open
order: 7.5
---

# Working free proxy for Telegram

[Русский](free-telegram-proxy.ru.md)

You have three ways in Proxy Workbench: a local bridge on a computer with no third-party server, checked free SOCKS5 proxies from the [servers page](https://proxyworkbench.com/servers.html#links-proxies) or the app, or the full one-button VPN.

**The button you need: Turn on for Telegram**

## 1. Local bridge on a computer (no third-party server)

Best for messages on a computer without sending traffic through strangers:

1. Open Proxy Workbench and choose **Internet**.
2. Open **All ways and settings → Free ways: without a server, Telegram → Telegram**.
3. Press **Turn on for Telegram**, then **Open in Telegram**.
4. In Telegram, press **Connect Proxy** (`127.0.0.1`). Keep Proxy Workbench running while you chat.

Full steps and how to turn it off later: [Bring Telegram back](telegram.md).

## 2. Checked free SOCKS5 proxies

- **From the live page:** open [servers.html](https://proxyworkbench.com/servers.html#links-proxies) and copy `proxies/socks5.txt` (updated every 3 hours by GitHub checks; use the **mirror** link if GitHub does not open). Paste an address into Telegram proxy settings.
- **In the computer app:** choose **Check → More settings**, select **Telegram web page** under **What do you need?**, and press **Find**. Press **Copy** for a list of working addresses, or turn on **Gateway** (`127.0.0.1:8899`) and press **Open in Telegram Desktop**. See [Find free proxies](find-free-proxies.md) and [One address for my program](one-address.md).
- **On an Android phone:** in **Workbench VPN**, open **More → Free proxies → Find proxies**, filter by **SOCKS5**, copy an address and paste it in Telegram proxy settings.

## Honestly about free proxies for Telegram

- **Voice and video calls:** checking **Telegram web page** tests only the public web page, not calls. Most free SOCKS5 proxies and the local gateway do not carry UDP. For calls, connect with one button and turn on [**Entire computer**](whole-computer.md) (or use **Workbench VPN** on Android with a server that passes UDP).
- **Short lifetime:** free proxies stop working quickly. Recheck them right before use.
- **Safety:** strangers run free proxies. Proxy Workbench never asks for your Telegram login code or password ([Telegram FAQ](https://telegram.org/faq)). Telegram encrypts your messages itself, as usual.
- **Your own proxies:** if you have your own SOCKS5 or MTProto list, see [Transfer personal SOCKS5 and MTProto settings](../gateway/telegram-profile.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
