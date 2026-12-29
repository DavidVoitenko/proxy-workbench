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

Open the [Mini App](https://t.me/ProxyWorkbenchBot?startapp), or send `/start` and tap **iPhone**. The command `/iphone` opens the card directly. If Telegram is unavailable, open the [iPhone page](https://proxyworkbench.com/iphone.html) in Safari.

## Free VPN in three steps

1. Tap **1. Install the app**. Install the free **sing-box** app from the App Store.
2. Return to Telegram and tap **2. Add our VPN**. If the page stays inside Telegram, open the browser menu and choose **Open in Safari**. Tap **Add to sing-box**, allow Safari to open the app and confirm the import. In sing-box, tap **Import**, then **Create**.
3. The first time, tap **Install Network Extension** in sing-box, then **Allow**, and enter your iPhone passcode. Select the new profile and tap ▶︎. The app switches servers automatically. Use the same switch to turn off the VPN.

In the Mini App, tap the step numbers to mark them as done. The green button opens the next step. Turn on the VPN in sing-box.

**Need a specific country?** Before step 2, tap **Choose a country** or send `/country`. Countries with the shortest response times at the last check appear first. The number beside each country counts responding servers. Type a name or country code. Select the country, then tap **Add our VPN**. To clear your choice, select **All countries**. In the Mini App, tap a star to save a favorite on this device. Tap again to remove it.

The bot shows how many servers responded and how long ago they were checked. It uses the UTC time of the check. The [profile](iphone-auto-switch.md) contains a selection of servers. If the list is over a day old, refresh it. If a country disappears, choose another or try again later.

**No country in mind?** Tap **Fastest countries** on the first card or send `/fast`. You see the five countries whose servers answered our last check the fastest, with the time in milliseconds. Tap one and add its profile. On another network the order may differ.

**Setting up another phone?** Tap QR on the iPhone card. On the second phone, scan the code with the Camera app, or in sing-box choose **New Profile** → **Scan QR Code**. You can also add the address in the caption as a remote profile. The file is `iphone.json` for all countries or `servers/CC.json` for one country.

**Can’t connect?** Tap **Can’t connect?** or send `/help`. The bot asks one short question at a time. Answer **Yes** or **No**, and it says what to try next. If the VPN or the proxy keeps Telegram working for you, turn it back on after the first question. See the [guide](it-does-not-work.md) or try [other iPhone apps](iphone-without-computer.md).

Use `/check` to compare addresses. Tap the first row before connecting, turn on VPN in sing-box and check the second row. A change of address alone does not prove a VPN is on. The command `/proxy` offers a proxy for Telegram only. Confirm in Telegram. To turn it off, open Telegram’s proxy settings.

**Tell a friend** opens the chat picker. The card contains just a public link to the bot. You choose the recipient and confirm before sending. For other devices use `/android` and `/desktop`.

**A TV, a console or a router?** Tap the button of the same name on the first card or send `/tv`. Choose your device, and its guide opens: Android TV, Fire TV, Apple TV, Samsung and LG, PlayStation, Xbox, Nintendo Switch, Steam Deck, a router or the whole home. Not sure about your TV? Tap **Another TV**.

**Another language?** The bot starts in the language of your Telegram. To change it, tap the button with the globe on the first card or send `/language` and choose one of 24. The cards, the menu button and the Mini App opened from this chat switch together. Choose the language of your Telegram to follow it again.

**Where is the channel?** News and new versions are in the Telegram channel [@ProxyWorkbench](https://t.me/ProxyWorkbench). It is not the bot: the bot sets things up, the channel only posts news. Tap **Channel news** on the first screen of the bot (next to **Website**) or beside **Tell a friend** after **It works**. In the Mini App, open **Help** and find **Find us online**. The command `/links` shows the channel, the [website](https://proxyworkbench.com/), GitHub, YouTube, TikTok and Instagram. A link opens only when you tap it.

## Use a server from someone you know

The owner of a private bot gives you a separate one-time invitation. In a private chat, type `/start`, a space and that code. Copy the server link from the reply. In Karing choose **Add Profile** and **Import From Clipboard**, or scan the QR code in the app from another screen. This link already contains the key. Keep it private and do not paste it on a website.

The bot runs while the owner's computer is on, for up to eight hours. Send `/stop` to give up access. This stops further replies with servers. Only the server owner can cancel a key you already received. To run your own bot, see the [owner setup](../../packaging/community/telegram-bot.md).

## Privacy and help

- Strangers run the free servers. They can see which sites you open. Avoid passwords and banking through them.
- This bot runs on Telegram’s servers. It uses your chat number and language to reply and keeps a request counter for one minute. After you tap **It works**, the chat menu remembers that so it does not ask for a star again. If you choose a language, the menu button of your chat remembers it too. The bot keeps no chat log and no list of users.
- The Mini App loads the Telegram Web App script from `telegram.org` and reads server lists from GitHub, which sees your IP address. Cloudflare sees it only when you tap **Check**. Results stay only in the open window’s memory. The bot never asks for your phone number, password or sign-in code.
- If Telegram does not open, use [Safari](https://proxyworkbench.com/iphone.html) or the [free Telegram proxy guide](free-telegram-proxy.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
