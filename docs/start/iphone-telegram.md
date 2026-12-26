---
layout: guide
lang: en
title: "VPN on iPhone through Telegram"
description: "Get a profile or QR code from a bot, open the setup page in Safari, or add a server shared by someone you know."
entrance: open
order: 14.8
---

# VPN on iPhone through Telegram

[Русский](iphone-telegram.ru.md)

You can start on the [iPhone page](https://proxyworkbench.com/iphone.html) in Safari without Telegram. The same page opens from a Mini App menu. Use a bot only if you know who runs it. You do not need to send your phone number, a Telegram sign-in code or a password.

## Get the public list

1. In a private chat with a bot that offers the public list, send `/start` or tap **VPN on iPhone**. A bot with only a Mini App has no chat replies. Use its menu button instead.
2. Check the time in UTC and the number of servers that answered at the last check. Some may already be offline. Tap **Change the country** to get a new profile for one country.
3. Tap **Safari**. If the page stays inside Telegram, open the browser menu and choose **Open in Safari**. Telegram can open the web page, but the VPN app needs Safari to open its own link.
4. Install **sing-box**, **Karing** or **Hiddify** from the App Store. On the page, check the selected country, tap **Add** for your app and confirm. In the app, connect and allow iPhone to add the VPN configuration.

You can also scan the QR code from another screen in your VPN app or paste the address as a remote profile. The [profile](iphone-auto-switch.md) uses `iphone.json` for all countries and `servers/CC.json` for one country. The profile holds a selection of the servers counted in the list. If the time is missing or the list is old, check the page again before connecting.

Use `/iphone`, `/android`, `/desktop`, `/country`, `/proxy` or `/help` for the six buttons. See [iPhone without a computer](iphone-without-computer.md) for more steps.

## Use a server from someone you know

The owner of a private bot gives you a separate one-time invitation. In a private chat, type `/start`, a space and that code. Copy the server link from the reply. In Karing choose **Add Profile** and **Import From Clipboard**, or scan the QR code in the app from another screen. This link already contains the key. Keep it private and do not paste it on a website.

The bot runs while the owner's computer is on, for up to eight hours. Send `/stop` to give up access. This stops further replies with servers. Only the server owner can cancel a key you already received. To run your own bot, see the [owner setup](../../packaging/community/telegram-bot.md).

## Privacy and help

- Strangers run the free servers. They can see which sites you open. Avoid passwords and banking through them.
- Telegram handles the chat, including codes and links. A public Worker also processes requests at Cloudflare. The bot uses the chat number to reply and the language to choose the text. It keeps temporary limits and access checks in memory, without a chat log.
- The Mini App page discards Telegram launch data. GitHub sees your IP address when you load the page or list. Other developers make the VPN apps.
- If Telegram does not open, use [Safari](https://proxyworkbench.com/iphone.html) or the [free Telegram proxy guide](free-telegram-proxy.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
