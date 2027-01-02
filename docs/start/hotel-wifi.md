---
layout: guide
lang: en
title: "Hotel, café or airport Wi-Fi"
description: "Get through the Wi-Fi sign-in page first, then let Proxy Workbench connect by itself."
entrance: open
order: 36
---

# Hotel, café or airport Wi-Fi

[Русский](hotel-wifi.ru.md)

Hotel, café or airport Wi-Fi asks you to sign in on its own page, and a VPN can block that page or stall while connecting.

1. Join the hotel or café Wi-Fi, then open Proxy Workbench. On a computer go to **Internet → Connect**; on Android tap **Connect**.
2. When the app says the network asks you to sign in first, press **Open the sign-in page** (on a computer or Android). Only the check address and the Wi-Fi sign-in page go past the VPN; everything else stays closed. On a computer, a temporary browser profile stays open for up to 10 minutes and leaves no history behind.
3. Complete the sign-in (room number, access code or accept button).

<!-- screenshot: ../assets/screenshots/open/hotel-sign-in.webp | alt: Proxy Workbench sign-in card next to a temporary browser window showing a sample hotel Wi-Fi sign-in page -->

<!-- screenshot: ../assets/screenshots/open/android-hotel-sign-in.webp | alt: Workbench VPN on Android showing a sample hotel Wi-Fi sign-in page with a notice that other apps stay protected -->

4. Wait a few seconds. Once the check succeeds, the sign-in window closes itself and Proxy Workbench continues connecting by itself. On a computer, if no supported browser is installed, the app shows the local loopback port for the sign-in proxy.
5. For future trips on a computer, open **All ways and settings → Choose which sites go through the connection → Unfamiliar networks**, mark your home Wi-Fi with **This network is mine**, and tick **Turn the VPN on in networks I have not marked as mine**. The first seconds in a new network still go without the VPN.

If **Always hide my address**, **Double** protection or Tor is on, the internet stays closed until connected. Pressing **Open the sign-in page** asks for consent first (because the hotspot sees that single request), or press **Disconnect**, sign in on the Wi-Fi page, then press **Connect** again ([Everything about the connection](../vpn/connection-control.md)).

On public Wi-Fi, never enter passwords or open banking through strangers’ free servers ([How safe is it?](is-it-safe.md)).

## If it did not work

- **The sign-in page does not open.** Press **Disconnect**, open a plain site in your browser to trigger the login screen, finish signing in, then press **Connect** again.
- **Still no connection after signing in.** Wait a moment and press **Try again**, or check whether the hotel Wi-Fi blocks VPN ports ([Connected, but nothing opens](connected-but-nothing-opens.md)).
- **The app never asks to resume.** Keep Proxy Workbench open while signing in. If it still sits idle, press **Connect** manually.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
