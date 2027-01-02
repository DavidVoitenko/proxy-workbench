---
layout: guide
lang: en
title: "VPN Gate and free public servers"
description: "How to open a .ovpn file of VPN Gate in Proxy Workbench, and how to connect with one button to our own list of free servers."
entrance: open
order: 42
---

# VPN Gate and free public servers

[Русский](vpn-gate.ru.md)

You are looking for free volunteer servers like [VPN Gate](https://www.vpngate.net/) (the University of Tsukuba project) or trying to open a VPN Gate `.ovpn` file in Proxy Workbench.

Proxy Workbench opens a `.ovpn` file, also one of VPN Gate. It has **no** list of VPN Gate servers, and SoftEther, L2TP/IPsec and MS-SSTP do not work in it. For every day its own catalog of free public servers (VLESS, VMess, Shadowsocks, Trojan, Hysteria2 and others) is easier: one button, and the list is refreshed every 3 hours on the [live servers page](https://proxyworkbench.com/servers.html).

1. Open Proxy Workbench, go to **Internet** and press **Connect**. Allow free servers once with **Got it, connect**.
2. Need Japan or another country? Press **Country** (on Android: **Countries**), type the country name or `JP`, and select it ([Choose a country](choose-country.md)).
3. To see which countries are answering right now, check the [servers page](https://proxyworkbench.com/servers.html).
4. You want a server of VPN Gate itself? Download its OpenVPN file (`.ovpn`) from [vpngate.net](https://www.vpngate.net/). In the program press **I have a .conf or .ovpn file** on the page **Internet** and choose it. On Android open the file, or tap **More**, **My own server or proxy**, **Open a file**. If the program asks for a name and a password, VPN Gate uses `vpn` for both.

Both VPN Gate volunteer relays and our free public servers are run by strangers who can see which sites you open. Never use them for passwords or online banking ([How safe is it?](is-it-safe.md)).

## If it did not work

- **A `.ovpn` file is refused.** The program says why: [what it cannot do with such files](i-have-a-key.md#openvpn).
- **The file is added, but the server does not answer.** Volunteers switch their computers off. Take another line of VPN Gate or press **Connect** for our own list.
- **No working server in the country you want.** Press **Search for more** (on Android: **Keep looking**), or pick a nearby country that answers now.
- **You need a steady server every day.** Free public servers come and go; consider [your own server](own-server.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
