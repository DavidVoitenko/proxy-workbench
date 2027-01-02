---
layout: guide
lang: en
title: "Move from another VPN app"
description: "Bring compatible server links, subscriptions and site exceptions into Proxy Workbench."
entrance: both
order: 4.5
---

# Move from another VPN app

[Русский](move-from-another-app.ru.md)

You are switching to Proxy Workbench from another VPN or proxy app and want to bring your servers and site lists along without breaking your connection.

**What transfers:** links (`vless://`, `vmess://`, `ss://` including Outline, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, `vpn://` from AmneziaVPN), `https://` subscriptions, Clash/Mihomo YAML, sing-box JSON, Xray/V2Ray JSON, SIP008 JSON, WireGuard/AmneziaWG `.conf`, Base64 lists and `.pwopen`.

**What does not transfer:** IKEv2, SoftEther, and closed paid-VPN apps that only sign in with email and password. If a provider offers a WireGuard `.conf` or an OpenVPN `.ovpn` file in its account panel, [open that file](i-have-a-key.md#openvpn) instead.

1. In your old app (such as Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard or AmneziaVPN), copy your server links or subscription URL, or export the config file. Keep keys private.
2. Disconnect and close the old VPN app so the two apps do not interfere ([How to turn off or remove any VPN](turn-off-vpn.md)).
3. Open Proxy Workbench, go to **Internet** and press **I have my own proxy**.
4. Paste your links or `https://` subscription, or press **What else fits → Open the file** to load a `.conf`, YAML or JSON file. On Android open **More → My own server or proxy**, then paste, **Scan a QR code** or **Open a file**.
5. Press **Check and connect**. If you had direct-site exceptions (such as your bank), add them under **All ways and settings → Choose which sites go through the connection → Everything except** ([Choose what goes through the VPN](whole-computer.md)).

## If it did not work

- **The app does not recognize the file.** IKEv2 and SoftEther configs are not supported by our engine. Check if your provider gives a VLESS, Shadowsocks, WireGuard or OpenVPN export. With an `.ovpn` file the program says [what it cannot do](i-have-a-key.md#openvpn).
- **No server answers.** Make sure the old VPN is fully turned off and that your key has not expired ([Connect your own server](i-have-a-key.md)).
- **Moving Proxy Workbench itself to another computer.** Use [Move to a new computer](new-computer.md) instead.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
