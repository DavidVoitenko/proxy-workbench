---
layout: guide
lang: en
title: "A TV, a console or a router"
description: "Bring the VPN to a television, a PlayStation, a Switch, an Xbox, an Apple TV or the whole home."
entrance: open
order: 16
---

# A TV, a console or a router

[Русский](tv-console-router.ru.md)

A console or a TV cannot always install a VPN. A proxy is an address of your phone or computer that passes web traffic through the VPN. Your computer, your Android phone or your router can help. Find your device.

| Device | What helps | Does the computer have to stay on? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.md), [Nintendo Switch and Switch 2](nintendo-switch.md), a TV with a proxy setting | An address and port from an Android phone or computer | Yes (or a phone) |
| [An Android phone older than 8](#old-phone) | An address and port from a computer | Yes |
| [Android TV, Google TV, boxes, Fire TV](android-tv.md) | Our app right on the TV | No |
| [Xbox (Series X, Series S, One)](xbox.md) | One-button temporary Wi-Fi on Windows 11 24H2+, a Windows hotspot or Ethernet cable, a router, or a [wired Linux gateway](home-gateway.md) | Yes, or a router / Linux |
| [Apple TV (tvOS)](apple-tv.md) | A free App Store app (tvOS 17+), a [wired Linux gateway](home-gateway.md), a router, AirPlay mirroring or HDMI | No (app/router) / Linux |
| [TVs without Android (Samsung, LG)](tv-samsung-lg.md) | An HDMI cable, whole-screen mirroring, a router, or a [wired Linux gateway](home-gateway.md) (a proxy only on rare models) | Yes, or a router / Linux |
| Everything at home | A router and your own server, or a [wired Linux gateway](home-gateway.md) | No (router) / Linux |

Short guides by device: [PlayStation](playstation.md) · [Nintendo Switch](nintendo-switch.md) · [Xbox](xbox.md) · [Apple TV](apple-tv.md) · [Android TV, Fire TV, Apple TV, Samsung and LG](android-tv.md) · [VPN for the whole home](home-gateway.md) · [Which way fits my TV](tv-brands.md) · [Fire TV Stick](fire-tv.md) · [Samsung and LG](tv-samsung-lg.md).

## PlayStation, Nintendo Switch, a TV with a proxy setting (from a computer)

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). Press **Connect**.
2. Press **All ways and settings → Connect a phone, a TV, a console or a router**, then **TV and console** and **Console, or a TV with a proxy setting**.
3. Press **Show the address and the port**. The **Address** and **Port** appear on that page (usually port `8888`, `8080` or `3128`). On a public Wi-Fi without a password, the app asks first because strangers share that network.
4. On the console or TV, open the network settings, choose your home network, turn on the proxy server and type this address and port. Leave the name and the password empty.
5. Start the internet check on the console. It may fail the first time. The computer asks whether the device is yours: press **Yes, allow**.
6. Start the check on the console once more.

The computer shows **It works through this computer.** next to the device. Up to 8 devices can use it at once, and access stays saved on the same home network after a restart. Use **Remove** beside a device or **Turn off for all** to stop. The devices reach only the internet, never the computer itself or the rest of your home network.

The store, video and downloads then go through the computer. Online play mostly goes past a proxy: for that you need a router. When the computer is off, turn the proxy off on the console too, or it has no internet.

<a id="old-phone"></a>

## An Android phone older than 8

1. Follow steps 1 to 3 above on the computer to get the **Address** and **Port**.
2. On the phone, open **Settings → Wi-Fi** (or **Network & internet → Wi-Fi**). Tap and hold your home Wi-Fi network, or tap its settings icon, and choose **Modify network**.
3. Open **Advanced options**, set **Proxy** to **Manual**, enter the **Address** and **Port** from the computer, and tap **Save**.
4. Open a page in the browser on the phone. It may fail the first time. On the computer, press **Yes, allow**, then reload the page on the phone.

Some apps ignore the Wi-Fi proxy and go past the computer. When the computer is off or you leave home, set **Proxy** back to **None** in the same Wi-Fi settings, or the phone will have no internet on that network.

## From an Android phone

On an Android TV, Google TV or TV box, install Workbench VPN right on the TV. For a PlayStation, Switch, another TV with a proxy menu, or a tablet on the same Wi-Fi or on the phone hotspot, the phone can share its VPN ([why a regular hotspot skips the VPN](android-hotspot-vpn.md)):

1. Connect Workbench VPN on the phone through a server. Direct bypass mode cannot share.
2. On the main page tap **Give the VPN to a TV** (or open **More → Share the VPN**) and tap **Turn on sharing**. The **Address** and **Port** appear on the page (usually port `8899`).
3. On the TV, console or tablet, open the network settings, connect to the same Wi-Fi or hotspot, choose a manual proxy and enter that address and port. Leave login and password empty.
4. When the device connects, the phone asks whether it is yours. Tap **Yes, allow**. The device appears under **Allowed devices** and stays allowed only for this session.

With a proxy setting on a TV or console, the store, video and downloads go through the phone (TCP only), while online play and apps that ignore the device proxy go past it. Sharing stops automatically when the VPN or Wi-Fi drops, and you can tap **Disconnect** beside any allowed device or **Turn off sharing** at any time. Afterwards, turn the proxy off on the TV or console so it has internet again.

## Share the VPN with any device by QR code

1. On the Android phone with a working VPN connection through a server, open **Share the VPN** and turn on sharing. The phone shows a QR code and the local address and port.
2. On the other device, connect to the same Wi-Fi or the phone hotspot.
3. On a phone or a tablet, point the camera at the QR code. A page opens with the steps for this device and buttons that copy the address and the port. A computer, a TV or a console has no camera: type the address and the port from the screen of the phone.
   - **iPhone and iPad:** follow the steps for **Settings → Wi-Fi → i → Configure Proxy → Automatic** using the `/proxy.pac` address shown on the page, or set a manual proxy.
   - **Another Android phone:** download Workbench VPN directly from the first phone if needed, then tap **Connect through this phone** to add this phone as a server and connect. Calls and online games also work through the first phone when its current server carries UDP. Manual Wi-Fi proxy steps are also shown.
   - **Windows, macOS and Linux:** use the automatic setup script address (`/proxy.pac`) in system proxy settings, or set a manual proxy.
   - **ChromeOS, TV and console browsers:** enter the address and port manually and leave login and password empty.
4. When the other device actually uses the proxy, the first phone asks whether the device is yours. Opening the setup page or `/proxy.pac` does not trigger this question. Tap **Yes, allow** once for this session.

The `/proxy.pac` file sends public sites through the phone without falling back to a direct connection, and keeps only home network addresses direct. Through a proxy, browsers, video and downloads go through the phone, while most online games and some apps ignore a proxy and go past it. Another Android phone with Workbench VPN sends all apps through the first phone, including UDP calls and games when the server supports UDP. When sharing ends, turn the proxy off on the other device so it gets internet again.

## Apple TV, Samsung, LG or Xbox

- **Desktop gateway without a router (version 4.8.0):** under **All ways and settings → Connect a phone, a TV, a console or a router → TV and console → TV or console through this computer (no router)** you can pick a device found on your home network, choose your own server, type four big numbers (**IP address**, **Subnet mask**, **Gateway**, **DNS**) on the TV or console, watch **Last seen through the VPN**, and finish with **Put everything back** (then switch the TV back to Automatic). No real console or TV was tried yet. See [VPN for the whole home](home-gateway.md#without-linux-on-mac-or-windows).

- **Xbox (Series X|S, One):** there is no proxy setting. Use the **Share VPN over Wi-Fi** button in Proxy Workbench on Windows 11 24H2+ (under **TV and console**, run as administrator, manual DNS `1.1.1.1` / `1.0.0.1` on the console), a Windows mobile hotspot with **Entire computer**, an Ethernet cable with Windows internet connection sharing, or a router. See [Xbox](xbox.md).
- **Apple TV (tvOS):** consumer models have no manual proxy menu under Wi-Fi settings (only configuration profiles via MDM). See [Apple TV through a VPN](apple-tv.md) for free App Store apps (tvOS 17+), the Linux home gateway, AirPlay mirroring, HDMI or a router.
- **Samsung (Tizen) and LG (webOS):** consumer models usually have no proxy menu (only IP and DNS). Connect a computer with an HDMI cable and mirror the whole screen.
- The cast or AirPlay button inside a video player does not help: the TV loads the video itself, past the VPN. Mirror the whole screen instead (some paid services forbid mirroring).

## For experienced people: a router

The router needs [a server of your own](i-have-a-key.md). Free servers stop often, and then the whole home would be offline. Under **All ways and settings → Connect a phone, a TV, a console or a router → Router** the app makes a file for a router with WireGuard or OpenClash and says what to do with it.

## If it did not work

- **The phone or computer does not ask.** The console must be in the same home network. A guest network keeps devices apart. If the computer firewall asks about incoming connections, allow them.
- **It worked and stopped.** The router may have given the computer or phone another address, or phone sharing stopped. The page shows the current one: type it on the console again.
- **No internet after stopping.** Turn the proxy off in the network settings of the console or TV.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
