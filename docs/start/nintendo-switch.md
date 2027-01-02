---
layout: guide
lang: en
title: "Nintendo Switch and Switch 2 through a VPN"
description: "Enter the address and port from an Android phone or computer in Switch network settings."
entrance: open
order: 18
---

# Nintendo Switch and Switch 2 through a VPN

[Русский](nintendo-switch.ru.md)

You cannot install a VPN app on Nintendo Switch or Switch 2, but the network settings include a manual proxy. A proxy is an address of your phone or computer that sends the console's web traffic through the VPN.

**What you need:** a Nintendo Switch or Switch 2, and an Android phone or computer on the same home Wi-Fi or phone hotspot (or wired to the same router). A guest Wi-Fi separates devices and will not work.

**The button you need: Share the VPN** (Android)

## From an Android phone

1. Connect **Workbench VPN** on the phone through a server. Direct bypass mode cannot share. How to install the app: [Android](phone-android.md).
2. On the main page tap **Give the VPN to a TV** (when the phone hotspot is on, the button is **Share the VPN**; or open **More → Share the VPN**) and tap **Turn on sharing**. Keep this page open: the **Address** and **Port** appear right on the screen above the steps (the port is usually `8899`).
3. Connect the Switch or Switch 2 to the same Wi-Fi, to the phone hotspot, or with a LAN cable to the same router.
4. Open proxy settings ([Nintendo guide](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)): HOME Menu → System Settings → Internet → Internet Settings. For Wi-Fi pick your network under Registered Networks; on Switch 2 with LAN through the dock pick Wired Connection under Saved Networks. Choose Change Settings → Proxy Settings → On.
5. Enter the phone address into Server and the port into Port. Keep Auto-Authentication set to Off (leave login and password empty). Select Save, then **OK**.
6. Connect to the network or start Test Connection. The phone asks whether the device is yours: tap **Yes, allow**. Run Test Connection on the console again.

**How to see that it works:** Test Connection succeeds, the console address appears under **Allowed devices** on the phone, and Nintendo eShop or video opens in the VPN country.

## From a computer

1. Open Proxy Workbench on the computer and choose **Open blocked sites** (or **Internet** on the left). No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). Press **Connect**.
2. Press **All ways and settings → Connect a phone, a TV, a console or a router**, then **TV and console**, **Console, or a TV with a proxy setting**, and **Show the address and the port**. The **Address** and **Port** appear on that page (usually port `8888`, `8080` or `3128`). On an open Wi-Fi without a password, a large or work network, or a Windows network marked as Public, the app warns first; confirm with **Share here anyway** (on Windows, switch a home network to Private in system settings if the firewall blocks the console).
3. Enter that address and port on the Switch or Switch 2 under Proxy Settings, keep Auto-Authentication Off, and select Save, then **OK**.
4. Run Test Connection on the console. Press **Yes, allow** on the computer, then repeat Test Connection.

**How to see that it works:** the computer shows **It works through this computer.** (and **goes through this computer** next to the console address in the list below), and Test Connection passes.

For online play and voice type [four numbers from a computer](tv-through-computer.md) into the Switch instead of a proxy: this way carries UDP too.

On Windows 11 24H2 or later, you can also share the VPN itself over a temporary Wi-Fi network without a proxy setting: run Proxy Workbench as administrator, connect through a server with **Entire computer**, **Always hide my address** and no app exceptions, press **Share VPN over Wi-Fi** under **TV and console**, keep the page open while you join that network on Switch or Switch 2 (the password disappears when you leave it), and set manual DNS to `1.1.1.1` and `1.0.0.1`. This also carries UDP (online play and voice chat) and blocks direct internet if the VPN drops. To stop, press **Turn off Wi-Fi sharing and restore settings**.

## What goes through and how to switch back

- Nintendo eShop, updates, downloads and video go through the VPN (TCP only).
- Online play mostly uses UDP and goes past a proxy. For online play you need a router with [your own server](i-have-a-key.md), or the temporary Wi-Fi network on Windows 11 24H2+ (described above). See [a TV, a console or a router](tv-console-router.md).
- On the Android phone, approval lasts only for this session. If the VPN or Wi-Fi drops, sharing stops automatically. Tap **Disconnect** beside the device or **Turn off sharing** to end it.
- On the computer, access stays saved on the same home network after a restart (up to 8 devices at once). Use **Remove** beside the device or **Turn off for all** to end it.
- When sharing stops or the computer is off, the console has no internet. Set Proxy Settings back to Off and select Save.

## If it did not work

- **The phone or computer does not ask.** The console must be on the same home network, not on guest Wi-Fi. Allow incoming connections if the computer firewall asks about them.
- **It worked and stopped.** The router may have given the phone or computer a new address, or phone sharing stopped. Check the screen again and enter the current address and port.
- **eShop opens, online play does not.** Game traffic over UDP goes past a proxy. Online play needs a router with your own server, or the temporary Wi-Fi network on Windows 11 24H2+.
- **No internet after turning sharing off.** Set Proxy Settings back to Off on the Switch or Switch 2 and save.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
