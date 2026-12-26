---
layout: guide
lang: en
title: "Built-in iPhone VPN: what it can and cannot do"
description: "Why iPhone Settings supports your own IKEv2 server but not VLESS, WireGuard or open server lists."
entrance: open
order: 14.9
---

# Built-in iPhone VPN: what it can and cannot do

[Русский](iphone-built-in-vpn.ru.md)

You want a VPN on your iPhone using only Apple's built-in **Settings → VPN** or a `.mobileconfig` profile, without installing any app from the App Store.

- **What it can do:** connect to your own IKEv2 server (for example strongSwan) added by hand or via a `.mobileconfig` profile, with modern encryption (such as AES-256-GCM and SHA2-256), username and password (EAP), certificate or shared secret, MOBIKE and On-Demand rules. iPhone also accepts a `.mobileconfig` profile for encrypted DNS (`proxy-workbench unblock share --dns`), though DNS alone is not a VPN.
- **What it cannot do:** Apple's built-in client does not support `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` or `WireGuard`. Open server lists cannot connect through built-in VPN settings. This method requires a server that supports IKEv2. IKEv2 also has no traffic disguise and is easily blocked on networks that filter VPN protocols.

## Transfer the profile with a QR code

1. Connect the iPhone and computer to the same home network. In Proxy Workbench open **Phone and other devices → iPhone and Apple TV → Built-in VPN**.
2. If an IKEv2 server is already set up in the app, select your device. Otherwise choose your existing XML `.mobileconfig` file up to 256 KB. Profiles can contain passwords and certificates. Use only a file from your own server.
3. Press **Show QR code** and keep the code private. Within five minutes use the camera to open it in Safari. If the browser warns about the certificate, compare the address and SHA-256 fingerprint with the computer screen. Cancel if they differ or you cannot check them. The link closes after the first download.
4. Allow the download, open Settings → Profile Downloaded and check the server address, certificates and on-demand rules. Install the profile within eight minutes and switch on VPN. The computer can now be off.

Press **Cancel download** to withdraw the link. To remove an installed profile open Settings → General → VPN & Device Management, select the profile and tap Remove Profile.

## If you prefer manual setup

1. If you already run your own IKEv2 server, open **Settings → General → VPN & Device Management → VPN → Add VPN Configuration**, choose IKEv2, enter Server, Remote ID, Local ID and your login or certificate, then turn it on.
2. If your IKEv2 server gives you a `.mobileconfig` file, open it in **Safari** (other browsers only save the file), tap **Allow**, and within 8 minutes open **Settings → Profile Downloaded → Install** ([Apple](https://support.apple.com/102400)).
3. To use our open server list or a VLESS, Trojan, Shadowsocks or WireGuard key on iPhone without a computer, install one free App Store app instead: see [Your iPhone: one way that fits](iphone.md) and [Five free apps for iPhone](iphone-apps.md).
4. If you cannot install apps and have a computer on the same Wi-Fi, use the one-line Wi-Fi proxy or encrypted DNS profile: see [Encrypted DNS and Wi-Fi proxy](iphone-dns-proxy.md).

## If it did not work

- **Built-in IKEv2 stays on Connecting or drops.** The network may block IKEv2 (UDP 500/4500), or the server uses older ciphers dropped by newer iOS versions. Switch to a disguised protocol in [Hiddify or Karing](iphone.md).
- **The downloaded `.mobileconfig` disappeared.** Install it within 8 minutes in **Settings → Profile Downloaded**. Remove old profiles in **Settings → General → VPN & Device Management**.
- **Not sure which option fits your iPhone.** Answer three short questions in [Your iPhone: one way that fits](iphone.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
