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

If you can install an app, try the [automatic profile](iphone-auto-switch.md) first. It can switch servers when one stops working. You can also use [your own IKEv2 server](iphone-own-server.md). The VPN Gate option below needs neither an app nor a developer account.

## Transfer your own IKEv2 profile with a QR code

1. Connect the iPhone and computer to the same home network. In Proxy Workbench open **Internet → All ways and settings → Connect a phone, a TV, a console or a router** (this opens **Phone and other devices**), then choose **iPhone and Apple TV → Built-in VPN**.
2. If an IKEv2 server is already set up in the app, select your device from **Device** (iPhone, iPad or Mac entries appear here). Otherwise choose **Choose a file** if shown and pick your existing XML `.mobileconfig` file up to 256 KB. Profiles can contain passwords and certificates. Use only a file from your own server.
3. Press **Show QR code** and keep the code private. Within five minutes use the camera to open it in Safari. If the browser warns about the certificate, compare the address and SHA-256 fingerprint with the computer screen. Cancel if they differ or you cannot check them. The link closes after the first download attempt.
4. Allow the download, open Settings → Profile Downloaded and check the server address, certificates and any on-demand rules (profiles from the app's device list do not enable auto-connect). Install the profile within eight minutes and switch on VPN. The computer can now be off.

Press **Cancel download** to withdraw the link. To remove an installed profile open Settings → General → VPN & Device Management, select the profile and tap Remove Profile.

## Before connecting to VPN Gate

The volunteers who run [VPN Gate](https://www.vpngate.net/en/) servers are strangers. They can see site addresses and unencrypted traffic. VPN Gate [keeps connection logs for at least three months](https://www.vpngate.net/en/about_abuse.aspx). L2TP/IPsec uses older encryption and a public shared key. Avoid sending passwords or banking details over this connection.

When you turn this VPN on, the profile asks the phone to send all traffic through the selected server. If the connection drops, traffic may go outside the VPN. The phone does not switch servers or refresh this list automatically.

## Install and choose a server

1. In **Safari**, open [Without apps or the App Store](https://proxyworkbench.com/iphone.html#builtin). Expand the section and tap “Show last check”. Check the date and countries. If the profile is unavailable, see manual setup below.
2. Tap “Download VPN profile”. If Safari saves `iphone-builtin.mobileconfig`, open it in Downloads. Tap **Allow**. Within [8 minutes](https://support.apple.com/102400), open **Settings → Profile Downloaded**.
3. The profile is unsigned. Check that “Proxy Workbench · VPN Gate” lists only VPN connections, with no certificates or device management. Tap **Install** and confirm with your iPhone passcode.
4. Open **Settings → General → VPN & Device Management → VPN**. Choose VPN Gate 01 and turn VPN on. To switch manually, turn it off, select another entry and reconnect. The letters show the exit country during the check.

To disconnect, turn VPN off. To remove all entries from this profile, go to **Settings → General → VPN & Device Management**, select “Proxy Workbench · VPN Gate” and tap **Remove Profile**.

## If it did not work

- **No profile or an old date.** The checker uses the [VPN Gate list](https://www.vpngate.net/api/iphone/) and skips servers marked as academic, restricted, commercial, private or “do not use”. It checks the exit address, country, website response and speed twice, with a minute between rounds. If fewer than three servers pass, the previous profile stays available. A server can go offline later. To update the list on your phone, download and install the new profile.
- **Set up one connection manually.** On [VPN Gate](https://www.vpngate.net/en/), find a public server marked L2TP/IPsec and check the operator’s terms. In the VPN list, tap “Add VPN Configuration”, choose L2TP and enter the server address. The [public account, password and shared secret](https://www.vpngate.net/en/howto_l2tp.aspx) are all `vpn`. Choose whether to send all traffic and save.
- **No connection.** Some networks block L2TP/IPsec or IKEv2. Try a different server, the [Wi-Fi proxy](iphone-dns-proxy.md) or an [iPhone app](iphone.md). VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC and WireGuard need an app. Encrypted DNS alone does not provide a VPN.

## What iOS supports

[Apple lists](https://support.apple.com/guide/platform-support/sup7e57396ba/web) L2TP, IPsec and IKEv2. For iOS 17 through 27, the [Apple profile schema](https://github.com/apple/device-management/blob/release/mdm/profiles/com.apple.vpn.managed.yaml) allows multiple VPN entries (`com.apple.vpn.managed`) in one manually installed profile. A check on Linux cannot guarantee that your iPhone will connect.

For L2TP over IPsec, [Apple documents](https://support.apple.com/guide/deployment/depae3d361d0/web) an MS-CHAPv2 password and a shared secret. The phone negotiates encryption with the server. The L2TP profile cannot select a cipher. The checker uses AES-128 or AES-256 with SHA-1. Apple does not explicitly confirm Connect On Demand for this L2TP setup. Connect manually.

For automatic connections, use a compatible IKEv2 profile from a trusted server. For manual setup, choose IKEv2 under “Add VPN Configuration” and enter the server address, remote ID and account. Use AES and SHA-2 on current systems. Starting with iOS 26, Apple removed DES, 3DES and SHA-1 from the IKEv2 profile settings.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
