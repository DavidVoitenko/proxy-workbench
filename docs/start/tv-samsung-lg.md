---
layout: guide
lang: en
title: "Samsung and LG TVs through a VPN"
description: "No VPN app of ours installs on Tizen or webOS. Use a home gateway, or a computer or phone beside the TV."
entrance: open
order: 20.3
---

# Samsung and LG TVs through a VPN

[Русский](tv-samsung-lg.ru.md)

Samsung TVs run Tizen and LG TVs run webOS. Our app cannot be installed on them. Their network settings let you type the address, mask, gateway and DNS ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), but they have no menu for an HTTP proxy, so an address and port from our program cannot be entered.

## Through an ordinary computer

While a computer with Windows or macOS is on, the TV can go online through its VPN. The program shows four numbers, and you type them into the same fields as below. Step by step: [any TV or console through a computer](tv-through-computer.md).

## Through the home gateway

**What you need:** a Linux computer that is always on and connected to the router by cable. [Set up the gateway](home-gateway.md) first; it shows the four numbers for the TV. Menu names depend on the model and language.

1. On your TV, open manual network settings:
   - Samsung: Settings → General (or Connection) → Network → Network Status → IP Settings. Set IP setting and DNS setting to Enter manually.
   - LG with webOS 6 or newer: All Settings → General → Network, choose the wired or Wi-Fi connection, then Edit (for Wi-Fi: Advanced Wi-Fi Settings). Turn off Set Automatically. On older models start from All Settings → Network or Connection.
2. Type the IP address, subnet mask, gateway and DNS from the gateway and connect.
3. To go back, set everything to automatic again.

Also [check IPv6](home-gateway.md#check-ipv6) in the router, or part of the traffic goes past the VPN.

<a id="through-a-windows-computer"></a>

## Through a Windows computer

The TV joins the computer's own Wi-Fi.

On Windows 11 24H2 or later, Proxy Workbench can start a temporary Wi-Fi network with the VPN in one button:

1. Close Proxy Workbench and run it as administrator.
2. Choose **Internet** (on the first start, pick **Open blocked sites**), press **Connect** and connect through a server (not Tor).
3. Open **All ways and settings** and turn on **Entire computer**. Wait for **All browsers and apps**.
4. Open **All ways and settings → Choose which sites go through the connection**, keep **Everything** selected, turn on **Always hide my address**, turn off **Open sites without a server when that is enough** under **More settings** (if it was on), remove any app or site exceptions, and press **Save**.
5. Open **All ways and settings → Connect a phone, a TV, a console or a router → TV and console** and press **Share VPN over Wi-Fi**.
6. On the TV, join the shown Wi-Fi network with the shown password before leaving that page (the network name and password disappear when you leave). Set manual DNS to `1.1.1.1` and `1.0.0.1` (if the TV requires manual IP settings to change DNS, copy the IP address, subnet mask and gateway it received automatically).
7. When finished, press **Turn off Wi-Fi sharing and restore settings** and switch the TV back to automatic network settings.

On older Windows versions, you can try the built-in mobile hotspot manually:

1. In Proxy Workbench choose **Internet**, press **Connect**, open **All ways and settings** and turn on **Entire computer**. Press **Yes** when Windows asks and wait for **All browsers and apps**.
2. In Windows open Settings → Network & internet → Mobile hotspot and turn it on.
3. On the TV connect to that Wi-Fi network.

Some Windows versions share the ordinary connection past the VPN. If the TV still shows your usual country, use **Share VPN over Wi-Fi** on Windows 11 24H2+, the gateway, or a [cable from the computer](xbox.md#ethernet-cable-from-a-windows-computer).

## Show the screen of a computer or phone

The video then plays on your device, through its VPN, and the TV only shows the picture.

- An HDMI cable from a computer works most simply.
- Without a cable: from Windows press [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display), from a Mac use [screen mirroring](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac), from a phone use [Samsung mirroring](https://www.samsung.com/us/support/answer/ANS10001896/) or [LG mirroring](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809). Not every model supports each of them.
- Mirror the whole screen. The cast button inside a video makes the TV load the video itself, past the VPN.
- Samsung advises turning the VPN off if mirroring reports a VPN setting error. In that case use the cable. Some paid services do not allow mirroring.

A phone hotspot does not help: our phone app shares the VPN by address and port, and these TVs have nowhere to type them.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
