---
layout: guide
lang: en
title: "Prepare before a trip"
description: "Save the app, a server reserve and offline files while your usual internet still works."
entrance: open
order: 35
---

# Prepare before a trip

[Русский](before-a-trip.ru.md)

You are leaving on a trip where the download page or usual servers may be blocked, so you want the app and working servers ready before you go.

1. Update Proxy Workbench on your computer and Android phone while you still have normal internet. Save the installer on a USB stick or phone from the [download page](https://proxyworkbench.com/download.html) and [compare its checksum](../program/download-warnings.md).
2. Open **Internet → Country** (on Android: **Countries**), check a couple of countries you may need, and tap the star on working servers so the app tries them first ([Choose a country](choose-country.md)).
3. Build a reserve on normal Wi-Fi: open **All ways and settings → Find out why a site does not open** and press **Prepare** (on Android: in the closed networks section tap **Prepare**). The app saves working servers ahead of time ([Only approved sites open](allowed-sites-only.md)).
4. If you have your own server, add it under **I have my own proxy** and confirm that it connects ([Connect your own server](i-have-a-key.md)). Free servers come and go and are not safe for passwords or banking.
5. Make an offline `.pwopen` backup file under **All ways and settings → Share the app → GitHub does not open? → Give it without internet → Make a file**, and write the password separately on paper ([Pass the app on without internet](without-internet.md)).
6. If you want automatic protection on cafés and hotel Wi-Fi, open **All ways and settings → Unfamiliar networks** and turn on **Turn the VPN on in networks I have not marked as mine**. Before travelling, check local rules ([Is a VPN legal where you live?](is-vpn-legal.md)).

Proxy Workbench does not yet build a one-click travel pack for a chosen country, so these steps gather the same parts manually.

## If it did not work

- **The reserve is empty or outdated.** Run **Prepare** again on normal Wi-Fi before leaving, and allow free servers once if you plan to use them.
- **The download page does not open after arrival.** Install from your USB stick or `.pwopen` file, or share the app from a second device over Wi-Fi ([Pass the app on without internet](without-internet.md)).
- **Your destination restricts VPN use.** Check local laws first and keep the app off where required ([Is a VPN legal where you live?](is-vpn-legal.md)).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
