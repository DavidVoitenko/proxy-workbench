---
layout: guide
lang: en
title: "A TV, a console or a router"
description: "Bring the VPN to a television, a PlayStation, a Switch, an Xbox or the whole home."
entrance: open
order: 18
---

# A TV, a console or a router

[Русский](tv-console-router.ru.md)

A console or a TV cannot always install a VPN. Your computer, your Android phone or your router can help. Find your device.

| Device | What helps | Does the computer have to stay on? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.md), [Nintendo Switch and Switch 2](nintendo-switch.md), a TV with a proxy setting | An address from an Android phone or computer | Yes (or a phone) |
| [Android TV, Google TV, boxes, Fire TV](android-tv.md) | Our app right on the TV | No |
| [Xbox](xbox.md), [TVs without Android (Samsung, LG)](android-tv.md#tvs-without-android-samsung-lg-and-others) | A Windows hotspot, a cable from the computer, or a router | Yes, or a router |
| Everything at home | A router and your own server | No |

Short guides by device: [PlayStation](playstation.md) · [Nintendo Switch](nintendo-switch.md) · [Xbox](xbox.md) · [Android TV, Samsung and LG](android-tv.md).

## PlayStation, Nintendo Switch, a TV with a proxy setting

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). Press **Connect**.
2. Press **Phone and other devices**, then **TV and console** and **Console, or a TV with a proxy setting**.
3. Press **Show the address and the port**.
4. On the console, open the network settings, choose your home network, turn on the proxy server and type this address and port. Leave the name and the password empty.
5. Start the internet check on the console. The computer asks whether the device is yours: press **Yes, allow**.
6. Start the check on the console once more.

The store, video and downloads then go through the computer. Online play mostly goes past it: for that you need a router. When the computer is off, turn the proxy off on the console too, or it has no internet.

## From an Android phone

On an Android TV or TV box, install Workbench VPN right on the TV. For a PlayStation, Switch, another TV or a tablet on the same Wi-Fi or on the phone hotspot, the phone can share its VPN:

1. Connect Workbench VPN on the phone through a server. Direct bypass mode cannot share.
2. Open **Share the VPN with a TV** and turn on sharing. The page shows a local address and port.
3. On the TV, console or tablet, open the network settings, connect to the same Wi-Fi or hotspot, choose a manual proxy and enter that address and port. Leave login and password empty.
4. When the device connects, the phone asks whether it is yours. Tap **Yes, allow**. The device stays allowed only for this session.

The store, video and downloads go through the phone. Online play and apps that ignore the device proxy go past it. Sharing stops automatically when the VPN or Wi-Fi drops, and you can disconnect any allowed device at any time. Afterwards, turn the proxy off on the TV or console so it has internet again.

## Another TV or an Xbox

- Connect the computer to the TV with an HDMI cable and open the video on the computer.
- The cast button in a video does not help: the TV then loads the video itself, past the VPN. Mirror the whole screen instead.
- An Xbox has no proxy setting. Only a router helps it.

## For experienced people: a router

The router needs [a server of your own](i-have-a-key.md). Free servers stop often, and then the whole home would be offline. Under **Phone and other devices → Router** the app makes a file for a router with WireGuard or OpenClash and says what to do with it.

## If it did not work

- **The computer does not ask.** The console must be in the same home network. A guest network keeps devices apart. If the computer asks about incoming connections, allow them.
- **It worked and stopped.** The router has given the computer another address. The page shows the new one: type it on the console.

Something does not work? Ask an AI or [write to the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
