---
layout: guide
lang: en
title: "Any TV or console through a computer with a VPN"
description: "PlayStation, Xbox, Switch, Apple TV, Samsung and LG go online through the VPN of your Mac or Windows computer. Type four numbers, leave the router alone."
entrance: open
order: 16.2
---

# Any TV or console through a computer with a VPN

[Русский](tv-through-computer.ru.md)

A TV or a console goes online through the VPN of your computer. Nothing is installed on it, and the router stays as it was. You type four numbers into its network settings. This also works where no proxy can be set: Xbox, Apple TV, Samsung, LG.

**What you need:** a computer with Windows or macOS in the same home network, by cable or Wi-Fi. While it sleeps or is off, the TV has no internet.

## Connect

1. Open Proxy Workbench and choose **Internet** on the left. No program yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md).
2. Press **All ways and settings** and turn on **Entire computer**. Wait until it is connected.
3. There open **Connect a phone, a TV, a console or a router**, then **TV and console** and **Any TV or console through this computer**.
4. Leave **Everything: games, voice, video and sites**. Turn the TV or the console on and press **Find devices at home**. Tick your device. If it is not in the list, enter the address from its network settings.
5. Press **Connect**. Four numbers appear: **IP address**, **Subnet mask**, **Gateway** and **DNS**.
6. Type them into the device (the places are below) and start its internet check.

**How to tell that it works:** the program shows **Works. Last seen through the VPN** with a time. It changes only when the device has received an answer through the VPN.

## Where to type the numbers

- **PS5:** Settings → Network → Settings → Set Up Internet Connection. Highlight your network, press Options and open Advanced Settings. IP Address Settings: Manual. DNS Settings: Manual. Proxy Server: Do Not Use.
- **PS4:** Settings → Network → Set Up Internet Connection → Custom. IP Address Settings: Manual. MTU Settings: Automatic. Proxy Server: Do Not Use.
- **Xbox:** Settings → General → Network settings → Advanced settings. IP settings: Manual, then DNS settings: Manual.
- **Nintendo Switch:** System Settings → Internet → Internet Settings → your network → Change Settings. IP Address Settings: Manual. DNS Settings: Manual.
- **Samsung:** Settings → General (or Connection) → Network → Network Status → IP Settings. IP setting and DNS setting: Enter manually.
- **LG:** All Settings → General → Network, then the wired connection or the Wi-Fi with its advanced settings, Edit. Turn off Set Automatically. On older models begin with All Settings → Network or Connection.
- **Apple TV:** Settings → Network → your network. Configure IP: Manual. Configure DNS: Manual.

Where a secondary DNS is asked for, leave it empty or enter the same number. On other models look for the words “manual” or “static IP” in the network settings.

## Put it back

1. In the program press **Put everything back**. The computer stops letting the device through, and its own network settings are as before.
2. On the TV or the console set IP address and DNS back to **Automatic**. Without this it has no internet.

## Good to know

- **The VPN breaks.** The internet on the device closes at once and comes back together with the VPN. The device does not go past the VPN through this computer.
- **Who is let through.** Only the devices that you have ticked, up to eight. Others in your network get nothing, even with the same numbers.
- **The rules are those of the computer.** If only chosen sites go through the VPN there, the same is true for the TV.
- **Free public servers.** They belong to strangers, who see which sites and games the device opens. The program asks for your consent first. For online games [your own server](i-have-a-key.md) is better: free ones often do not pass UDP.
- **IPv6.** If your router gives it out, the device can go online past the VPN that way. The program notices it and asks you to turn IPv6 off in the router.
- **Hidden address and double protection are stronger.** While **Always hide my address**, double protection, Tor or a chain is on, no device is connected.
- **Foreign networks.** In a hotel, a café or a large office network the program refuses. If Windows treats your home network as public, choose “Private” in its settings.
- **Virtual machines on Windows.** While a device is connected, they reach the internet but not other devices at home.

## Only sites and video

The second choice on the same card works without the VPN for the whole computer. It needs your own server: VLESS or Trojan with TLS or Reality, or WireGuard. Pages and video over HTTP and HTTPS go through it. Online games, voice and sites with a hidden name (ECH) do not work this way. Ports 53, 80 and 443 on the computer must be free; if another program holds one, the card names it. If the computer asks about incoming connections, allow them.

On Linux there is the [home gateway](home-gateway.md) for this.

## If it does not work

- **The device is not in the list.** Turn it on, open any screen that uses the internet and search again. A guest Wi-Fi often keeps devices apart.
- **It worked and stopped after a restart of the computer.** Open the card and press **Connect**: your device is ticked already. The numbers stay the same unless the address of the computer has changed. To keep that address, reserve it in the router.
- **It speaks about sharing the internet.** Sharing is already on, or a virtual machine uses it. Turn it off and try again.
- **The console reports a strict NAT.** This depends on the VPN server. Try another one that supports UDP.

Each version is checked on Windows and macOS with a second device on a virtual network card: sites, UDP, DNS, a break of the VPN and the return of the settings. Menus differ between models, so the words on your screen may be others.

Still stuck? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
