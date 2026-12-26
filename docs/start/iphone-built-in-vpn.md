---
layout: guide
lang: en
title: "Built-in VPN on iPhone without the App Store"
description: "Install a VPN Gate profile in Safari, switch servers by hand or remove the profile. Learn when to use your own IKEv2 server."
entrance: open
order: 14.9
---

# Built-in VPN on iPhone without the App Store

[Русский](iphone-built-in-vpn.ru.md)

If you can install an app, try the [automatic profile](iphone-auto-switch.md) first. It can switch servers when one stops working. If you have a trusted IKEv2 server, you can add it directly in Settings. The following option needs neither an app nor a developer account.

## Before you connect

The volunteers who run [VPN Gate](https://www.vpngate.net/en/) servers are strangers. They can see site addresses and unencrypted traffic. VPN Gate [keeps connection logs for at least three months](https://www.vpngate.net/en/about_abuse.aspx). L2TP/IPsec uses older encryption and a public shared key. Avoid sending passwords or banking details over this connection.

This profile asks the phone to send traffic through the selected VPN. If the connection drops, traffic may go outside the VPN. The phone does not switch servers or refresh this list automatically.

## Install and choose a server

1. In **Safari**, open [Without apps or the App Store](https://proxyworkbench.com/iphone.html#builtin). Expand the section and tap “Show last check”. Check the date and countries. If the profile is unavailable, see manual setup below.
2. Tap “Download VPN profile”. If Safari saves `iphone-builtin.mobileconfig`, open it in Downloads. Tap **Allow**. Within [8 minutes](https://support.apple.com/102400), open **Settings → Profile Downloaded**.
3. The profile is unsigned. Check that “Proxy Workbench · VPN Gate” lists only VPN connections, with no certificates or device management. Tap **Install** and confirm with your iPhone passcode.
4. Open **Settings → General → VPN & Device Management → VPN**. Choose VPN Gate 01 and turn VPN on. To switch manually, turn it off, select another entry and reconnect. The letters show the exit country during the check.

To disconnect, turn VPN off. To remove all entries from this profile, go to **Settings → General → VPN & Device Management**, select “Proxy Workbench · VPN Gate” and tap **Remove Profile**.

## If it did not work

- **No profile or an old date.** The checker uses the [VPN Gate list](https://www.vpngate.net/api/iphone/). It keeps the previous profile if fewer than three servers pass both checks a minute apart. A working server can go offline later.
- **Set up one connection manually.** On [VPN Gate](https://www.vpngate.net/en/), find a public server marked L2TP/IPsec and check the operator’s terms. In the VPN list, tap “Add VPN Configuration”, choose L2TP and enter the server address. The [public account, password and shared secret](https://www.vpngate.net/en/howto_l2tp.aspx) are all `vpn`. Choose whether to send all traffic and save.
- **No connection.** Some networks block L2TP/IPsec or IKEv2. Try a different server, the [Wi-Fi proxy](iphone-dns-proxy.md) or an [iPhone app](iphone.md). VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC and WireGuard need an app. Encrypted DNS alone does not provide a VPN.

## What iOS supports

[Apple lists](https://support.apple.com/guide/platform-support/sup7e57396ba/web) L2TP, IPsec and IKEv2. For iOS 17 through 27, the [Apple profile schema](https://github.com/apple/device-management/blob/release/mdm/profiles/com.apple.vpn.managed.yaml) allows multiple VPN entries in one profile. Individual phone versions can differ.

With L2TP the phone negotiates encryption. The checker uses AES-128 or AES-256 with SHA-1. The profile does not select a cipher or enable Connect On Demand. For automatic connections, use a compatible IKEv2 profile from a trusted server. With your own IKEv2 server you can also enter its address, remote ID and account in “Add VPN Configuration”. For current systems choose AES and SHA-2. Apple dropped DES, 3DES and SHA-1 for IKEv2 in iOS 26.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
