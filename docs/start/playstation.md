---
layout: guide
lang: en
title: "PlayStation: PS5 and PS4 through a VPN"
description: "Enter the address and port from an Android phone or computer in PlayStation network settings."
entrance: open
order: 17
---

# PlayStation: PS5 and PS4 through a VPN

[Русский](playstation.ru.md)

You cannot install a VPN app on PlayStation, but you can set a proxy ([Sony guide](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). PlayStation does not support IPv6-only networks.

**What you need:** a PS5 or PS4, and an Android phone or computer on the same home network (not guest Wi-Fi).

**The button you need: Share the VPN** (Android)

## From an Android phone

1. Connect **Workbench VPN** on the phone through a server (direct bypass cannot share; [install guide](phone-android.md)).
2. Open **More → Share the VPN** and tap **Turn on sharing**. Your **Address** and **Port** appear (usually `8899`).
3. Connect the PlayStation to the same Wi-Fi, phone hotspot, or home router by LAN cable.
4. Open the proxy fields:
   - PS5: Settings → Network → Settings → Set Up Internet Connection. Highlight your network, press Options on the controller, choose Advanced Settings, then Proxy Server.
   - PS4: Settings → Network → Set Up Internet Connection → Custom (leave IP, DHCP, DNS and MTU on Automatic until Proxy Server appears).
5. Set Proxy Server to Use and fill the exact fields: Address (from **Address** on the phone) and Port Number (from **Port**). There are no login fields. Select Done.
6. Run Test Internet Connection. Tap **Yes, allow** on the phone, then run the test again on PlayStation.

**How to see that it works:** the test passes, the console appears under **Allowed devices**, and the store opens in the VPN country.

## From a computer

1. Open Proxy Workbench on the computer and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). Press **Connect** through a server (in direct mode without a server or for selected sites only, just ports `80`, `443` and `5222` pass through).
2. Press **All ways and settings → Connect a phone, a TV, a console or a router**, then **TV and console**, **Console, or a TV with a proxy setting**, and **Show the address and the port**. The **Address** and **Port** appear on that page (usually port `8888`, `8080` or `3128`). On a public or shared network (without a password, a company/university or large network, or one Windows treats as Public), the app asks first.
3. Enter that address and port on PS5 or PS4 in the same Proxy Server menu and choose Use.
4. Run Test Internet Connection on PlayStation. Press **Yes, allow** on the computer, then repeat Test Internet Connection on the console.

**How to see that it works:** the computer shows **It works through this computer.** under the steps (and **goes through this computer** next to the console address in the list), and the PlayStation test passes.

On Windows 11 24H2 or later, you can also share the VPN itself over a temporary Wi-Fi network without a proxy setting: run Proxy Workbench as administrator, connect through a server with **Entire computer** and **Always hide my address**, turn off exceptions for apps, press **Share VPN over Wi-Fi** under **TV and console**, join the shown network on PlayStation (the password disappears when you leave this page), and set manual DNS to `1.1.1.1` and `1.0.0.1`. This also carries UDP (online play and voice chat) and blocks direct internet if the VPN drops. To stop, press **Turn off Wi-Fi sharing and restore settings**.

## What goes through and how to switch back

- PlayStation Store, video apps and game downloads go through the VPN (TCP only).
- Online play mostly uses UDP and goes past a proxy. For online play use [four numbers from a computer](tv-through-computer.md) instead of a proxy, [your own server](i-have-a-key.md) on a router, the temporary Wi-Fi network on Windows 11 24H2+ (described above), or [VPN for the whole home](home-gateway.md) on a wired Linux computer with your own server (free servers fit the store, video and downloads, not online play with friends). See [a TV, a console or a router](tv-console-router.md).
- On the Android phone, approval lasts only for this session. If the VPN or Wi-Fi drops, sharing stops automatically. Tap **Disconnect** beside the device or **Turn off sharing** to end it.
- On the computer, access stays saved on the same home network after a restart (up to 8 devices at once). Use **Remove** beside the device or **Turn off for all** to end it.
- When sharing stops or the computer is off, the PlayStation has no internet. Open the same Proxy Server menu and set it back to Do Not Use.

## If it did not work

- **The phone or computer does not ask.** The console must be on the same home network, not on guest Wi-Fi. Allow incoming connections if the computer firewall asks about them.
- **It worked and stopped.** The router may have given the phone or computer a new address, or phone sharing stopped. Check the screen again and enter the current address and port on the console.
- **The store opens, online play does not.** Game traffic over UDP goes past a proxy. Online play needs a router with your own server, the temporary Wi-Fi network on Windows 11 24H2+, or [VPN for the whole home](home-gateway.md) on a wired Linux computer with your own server.
- **No internet after turning sharing off.** Set Proxy Server back to Do Not Use on the PlayStation.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
