---
layout: guide
lang: en
title: "VPN Gate and free public servers"
description: "Proxy Workbench does not include VPN Gate relays, and how to connect to our own free server list instead."
entrance: open
order: 42
---

# VPN Gate and free public servers

[Русский](vpn-gate.ru.md)

You are looking for free volunteer servers like [VPN Gate](https://www.vpngate.net/) (the University of Tsukuba project) or trying to open a VPN Gate `.ovpn` file in Proxy Workbench.

Proxy Workbench does **not** include VPN Gate servers and cannot open `.ovpn`, SoftEther, L2TP/IPsec or MS-SSTP profiles. Instead, it uses its own catalog of free public servers (VLESS, VMess, Shadowsocks, Trojan, Hysteria2 and others), refreshed every 3 hours on the [live servers page](https://proxyworkbench.com/servers.html).

1. Open Proxy Workbench, go to **Internet** and press **Connect**. Allow free servers once with **Got it, connect**.
2. Need Japan or another country? Press **Country** (on Android: **Countries**), type the country name or `JP`, and select it ([Choose a country](choose-country.md)).
3. To see which countries are answering right now, check the [servers page](https://proxyworkbench.com/servers.html).
4. If you specifically need VPN Gate’s SoftEther, OpenVPN or L2TP/IPsec relays, download them directly from [vpngate.net](https://www.vpngate.net/) and use a client that supports those protocols.

Both VPN Gate volunteer relays and our free public servers are run by strangers who can see which sites you open. Never use them for passwords or online banking ([How safe is it?](is-it-safe.md)).

## If it did not work

- **A `.ovpn` file is refused.** Proxy Workbench does not support OpenVPN or SoftEther. Use our built-in free servers, or open VPN Gate configs in its recommended client.
- **No working server in the country you want.** Press **Search for more** (on Android: **Keep looking**), or pick a nearby country that answers now.
- **You need a steady server every day.** Free public servers come and go; consider [your own server](own-server.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
