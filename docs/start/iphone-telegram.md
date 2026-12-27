---
layout: guide
lang: en
title: "VPN on iPhone through Telegram"
description: "Get a profile or QR code from a bot, open the setup page in Safari, or add a server shared by someone you know."
entrance: open
order: 14.8
---

# VPN on iPhone through Telegram

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[Русский](iphone-telegram.ru.md)

You can start on the [iPhone page](https://proxyworkbench.com/iphone.html) in Safari without Telegram. The same page opens from a Mini App menu. Use a bot only if you know who runs it. You do not need to send your phone number, a Telegram sign-in code or a password.

## Free VPN in three steps

Open our bot [@ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot) and send `/start` or tap **VPN on iPhone**. A bot with only a Mini App has no chat replies. Open the page with the menu button.

1. Tap **1. Install the app**. Install the free **sing-box** app from the App Store.
2. Come back to the chat and tap **2. Add our VPN**. If the page stays inside Telegram, open the browser menu and choose **Open in Safari**. Tap **Add to sing-box**, allow Safari to open the app and confirm that you want to add the profile.
3. Select the new profile in sing-box and turn on VPN. When iPhone asks to add a VPN configuration, tap **Allow**. The app switches servers automatically. Use the same switch to turn off the VPN.

**Need a specific country?** Before step 2, tap **Choose a country**. Countries with the most servers that responded come first. Tap a name, then **Add our VPN**. Check the country in Safari before adding the profile. To clear your choice, tap **Choose a country → All countries**.

The bot shows how many servers responded across the whole list and how long ago they were checked. It uses the UTC time of the check. The [profile](iphone-auto-switch.md) contains a selection of those servers. If the list is over a day old or no time appears, check the list again in Safari. If your country is missing, choose another or try again later.

**Setting up another phone?** Tap **Show a QR code for another phone**. On the second phone, scan it in a VPN app or add the address in the caption as a remote profile. The file is `iphone.json` for all countries or `servers/CC.json` for one country. On the same iPhone, just tap **Add our VPN**.

**Can’t connect?** Refresh the profile in sing-box, try another country or switch from Wi-Fi to mobile data. Tap **Can’t connect?** for tips and the [guide](it-does-not-work.md). If sing-box is missing from the App Store, see [other iPhone apps](iphone-without-computer.md).

**Tell a friend** opens Telegram’s chat picker. You choose where to send the link. It includes only the public iPhone page, without an invitation code or your selected country.

The public bot accepts `/iphone`, `/android`, `/desktop`, `/country`, `/proxy` and `/help`.

## Use a server from someone you know

The owner of a private bot gives you a separate one-time invitation. In a private chat, type `/start`, a space and that code. Copy the server link from the reply. In Karing choose **Add Profile** and **Import From Clipboard**, or scan the QR code in the app from another screen. This link already contains the key. Keep it private and do not paste it on a website.

The bot runs while the owner's computer is on, for up to eight hours. Send `/stop` to give up access. This stops further replies with servers. Only the server owner can cancel a key you already received. To run your own bot, see the [owner setup](../../packaging/community/telegram-bot.md).

## Privacy and help

- Strangers run the free servers. They can see which sites you open. Avoid passwords and banking through them.
- Telegram handles the chat, including codes and links. A public Worker also processes requests at Cloudflare. The bot uses the chat number to reply and the language to choose the text. It keeps temporary limits and access checks in memory, without a chat log.
- The Mini App page discards Telegram launch data. GitHub sees your IP address when you load the page or list. Other developers make the VPN apps.
- If Telegram does not open, use [Safari](https://proxyworkbench.com/iphone.html) or the [free Telegram proxy guide](free-telegram-proxy.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
