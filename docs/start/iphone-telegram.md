---
layout: guide
lang: en
title: "Free VPN on iPhone via Telegram Mini App"
description: "How our one-tap iPhone page works in Safari and inside Telegram, why Safari opens before the VPN app, and what to do if Telegram is blocked."
entrance: open
order: 14.8
---

# Free VPN on iPhone via Telegram Mini App

[Русский](iphone-telegram.ru.md)

Telegram cannot turn on a VPN on an iPhone by itself: Apple allows that only for installed apps. A Telegram Mini App cannot even launch another app directly, because Telegram only lets it open normal `http` and `https` links.

Our [iPhone VPN page](https://proxyworkbench.com/iphone.html) works both directly in Safari and as a Telegram Mini App without a server or a bot backend.

## How to connect

1. Open the [iPhone VPN page](https://proxyworkbench.com/iphone.html) (or open it from the project bot inside Telegram once published).
2. Choose **Karing**, **Hiddify** or **Happ**, and install it from the App Store if you do not have it yet.
3. Choose a country (avoid your own country) or keep **All countries**.
4. Tap **Add to Karing** (or your chosen app).
   - In **Safari**, the browser asks to open the app right away.
   - In **Telegram**, Safari opens first with one button. Tap **Open** there, then confirm in the prompt.
5. Confirm adding the subscription in the app and press connect. The first time, iPhone asks to allow the VPN configuration: tap **Allow** and enter your passcode.

For full step-by-step screenshots and troubleshooting for each app, see [A free VPN on an iPhone without a computer](iphone-without-computer.md), the [five free apps table](iphone-apps.md) and the [iPhone way picker](iphone.md).

## Safety and privacy

- **Strangers run free servers** and see which sites you open. Do not enter passwords or open your bank through them.
- **Other people make the apps.** Verify the developer name in the App Store (Supernova Nebula LLC for Karing, Holistic Resilience for Hiddify, Flyfrog LLC for Happ).
- **Nothing is read from Telegram.** Our page loads no external script from `telegram.org`. When opened inside Telegram, it removes Telegram launch data (name, account ID and language) from the page address immediately, never reads it and sends nothing to the project. GitHub sees your IP address when loading the page and server list, like any website.

## Telegram does not open?

A Mini App cannot load when Telegram itself is blocked. Open the [iPhone VPN page](https://proxyworkbench.com/iphone.html) directly in Safari, or see [Working free proxy for Telegram](free-telegram-proxy.md) for free SOCKS5 proxies and the desktop local bridge.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
