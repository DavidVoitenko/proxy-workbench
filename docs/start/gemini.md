---
layout: guide
lang: en
title: "Gemini is unavailable even with a VPN"
description: "Check the server address, browser cookies, and Google account country step by step."
entrance: open
order: 28
---

# Gemini is unavailable even with a VPN

[Русский](gemini.ru.md)

Google Gemini says it is not supported in your country or refuses to open even when your VPN is connected.

## What to check step by step

1. On a computer, open **All ways and settings**, then **For AI services: ChatGPT, Claude, Gemini**, tick Gemini, and press **Find a way and connect** ([ChatGPT and other AI services](ai-services.md)). On Android, open **More** → **For AI services** and pick Gemini.
2. Check the country websites see on the [connection check page](https://proxyworkbench.com/vpn-check.html) and compare it with Google's [supported Gemini countries](https://support.google.com/gemini/answer/13594961).
3. Open `gemini.google.com` in a fresh private window (or clear cookies for `google.com` and `gemini.google.com`) so cached region data does not linger.
4. Check your Google account country, age requirement, and payments profile. Google checks account association and work, school, or Family Link rules, not only your IP address. If you moved permanently and the listed country is wrong, review [Google's country association form](https://policies.google.com/country-association-form).
5. If you use the Gemini mobile app, note that its supported country list can differ from the web app and depends on your Google Play country as well.

Free public servers are frequently blocked by Google or flagged for verification. Do not enter your Google password through servers run by strangers ([How safe is it?](is-it-safe.md)); for regular sign-in, use [your own server](own-server.md) or [your own proxy](own-proxy.md).

## If it did not work

- **The server is refused.** Try **Another server** or select a different country in **For AI services**.
- **Work, school, or managed account.** An administrator may disable Gemini regardless of your location or VPN.
- **Google asks to prove you are human.** Complete the check yourself in the browser. Proxy Workbench never solves it for you.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
