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
2. Does the network want a sign-in? The app says so itself. Press **Open the sign-in page**.

<!-- screenshot: ../assets/screenshots/open/hotel-sign-in.webp | alt: Proxy Workbench on a computer: “Not yet”, this network first asks you to sign in, and the button “Open the sign-in page” -->

3. Sign in: a room number, a code or a button that you agree. On a computer a separate window opens for that.

<!-- screenshot: ../assets/screenshots/open/hotel-window.webp | alt: The separate window with the sign-in page of an imaginary hotel: the field “Room number” and the button “Sign in” -->

<!-- screenshot: ../assets/screenshots/open/android-hotel-sign-in.webp | alt: Workbench VPN on Android: the sign-in page of an imaginary hotel below the line “Only this page goes past the VPN” -->

4. Wait a few seconds. The window closes by itself, and the app goes on connecting.
5. For future trips on a computer, open **All ways and settings → Choose which sites go through the connection → Unfamiliar networks**, mark your home Wi-Fi with **This network is mine**, and tick **Turn the VPN on in networks I have not marked as mine**. The first seconds in a new network still go without the VPN.

On a computer only the sign-in page of this network opens past the VPN, and the address that shows whether the network lets you out. This window opens nothing for your other programs. It works with Chrome, Chromium or Edge, saves nothing and closes after ten minutes at the latest. Does the page need other sites? The app names them, and you decide whether to open them.

Do you hide your address? The app asks first: the network and the check site see the address of this computer. Does the **Entire computer** go through the VPN, and it cannot connect? Press **Disconnect**, sign in and connect again ([Everything about the connection](../vpn/connection-control.md)).

On public Wi-Fi, never enter passwords or open banking through strangers’ free servers ([How safe is it?](is-it-safe.md)).

## If it did not work

- **The sign-in page does not open, or you cannot sign in there.** Press **Disconnect**, open any site in your usual browser, sign in and press **Connect** again. Do the same when the page wants you to sign in with Google.
- **There is no Chrome, Chromium or Edge.** If you do not hide your address, the page opens in your usual browser. Otherwise press **Disconnect** and sign in there yourself.
- **Still no connection after signing in.** Wait a moment and press **Try again**, or check whether the hotel Wi-Fi blocks VPN ports ([Connected, but nothing opens](connected-but-nothing-opens.md)).
- **The app never asks to resume.** Keep Proxy Workbench open while signing in. If it still sits idle, press **Connect** manually.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
