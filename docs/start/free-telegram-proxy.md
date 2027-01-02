---
layout: guide
lang: en
title: "Working free proxy for Telegram"
description: "Open a checked SOCKS5 or MTProto proxy in Telegram, use a local bridge on a computer or connect to a VPN."
entrance: open
order: 7.5
---

# Working free proxy for Telegram

[Русский](free-telegram-proxy.ru.md)

## Open a proxy in Telegram

1. Go to [Free proxies for Telegram](https://proxyworkbench.com/telegram-proxy.html). Check the time shown for the list.
2. Press **Open in Telegram** and confirm **Connect Proxy** in the app. If the app does not open, try **Open via t.me**.
3. To save backups when at least two proxies are listed, use **Add one at a time** instead. Each press opens one of up to three fastest proxies in the app. Confirm it in Telegram and return to the page for the next one. Only one proxy is active at a time.

The proxy owner can see your IP address and when you connect. Telegram encrypts your messages, so the owner cannot read them. Never share your login code.

If an MTProto proxy has a promoted channel, you’ll see it in your chat list. The checker can’t tell before login. You can switch proxies or turn the proxy off.

## If messages stop arriving

Choose a saved backup in Telegram’s proxy settings. Or return to the page, press **Next**, open the new address and confirm again. If none responds, refresh the page to check for a newer list or, on a computer, try the local bridge below.

## Turn off or remove a proxy

On a phone, go to **Settings → Data and Storage → Proxy Settings**. In Telegram Desktop, go to **Settings → Advanced → Connection Type**.

Turn off **Use Proxy** or select **Disable proxy**. To remove a saved address, open its menu and choose **Delete**. Other apps keep their settings.

## How we check the list

The checker on GitHub sends Telegram’s initial request through each SOCKS5 or MTProto proxy twice, at least 10 seconds apart. The page shows up to 20 addresses and the slower of the two replies for each. Your network may give different results. This check stops before login and does not test calls or verify the server’s identity.

The public lists come from [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) and [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)).

## Local bridge on a computer (no third-party server)

Best for messages on a computer without sending traffic through strangers:

1. Open Proxy Workbench and choose **Internet** on the left (on the first launch, choose **Open blocked sites**).
2. Open **All ways and settings → Free ways: without a server, Telegram → Telegram**.
3. Press **Turn on for Telegram**. When the button changes to **Open in Telegram**, press it again.
4. In Telegram, press **Connect Proxy** (`127.0.0.1`). Keep Proxy Workbench running while you chat.

This mode connects to Telegram directly without a third-party server, so your provider can see you connect to Telegram and Telegram can see your IP address.

Full steps and how to turn it off later: [Bring Telegram back](telegram.md).

## Other ways to find SOCKS5 proxies

These lists use web checks. You still need to try the proxy in Telegram.

- **From the live page:** open [servers.html](https://proxyworkbench.com/servers.html#links-proxies) and open `proxies/socks5.txt` (updated about every 3 hours by GitHub checks; use the **mirror** link if GitHub does not open). Take a `host:port` address from the file and enter it in Telegram proxy settings.
- **In the computer app:** choose **Check → More settings**, select **Telegram web page** under **What do you need?**, and press **Find**. Press **Copy** for a list of working addresses, or open **Gateway**, turn it on (`127.0.0.1:8899`), open **More settings** and press **Open in Telegram Desktop** (then enter the **Login** and **Password** shown on the **Gateway** page, because the local gateway requires them). See [Find free proxies](find-free-proxies.md) and [One address for my program](one-address.md).
- **On an Android phone:** in **Workbench VPN**, open **More → Free proxies**, select **SOCKS5** and tap **Find proxies**. Tap a working proxy, choose **Copy the address** and paste it in Telegram proxy settings.

## Honestly about free proxies for Telegram

- **Voice and video calls:** checking **Telegram web page** tests only the public web page, not calls. Most free SOCKS5 proxies and the local gateway do not carry UDP. For calls, connect with one button and turn on [**Entire computer**](whole-computer.md) (or use **Workbench VPN** on Android with a server that passes UDP).
- **Short lifetime:** free proxies stop working quickly. Recheck them right before use.
- **Safety:** strangers run free proxies. Proxy Workbench never asks for your Telegram login code or password ([Telegram FAQ](https://telegram.org/faq)). Telegram encrypts your messages itself, as usual.
- **Your own proxies:** if you have your own SOCKS5 or MTProto list, see [Transfer personal SOCKS5 and MTProto settings](../gateway/telegram-profile.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
