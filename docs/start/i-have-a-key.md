---
layout: guide
lang: en
title: "Connect your own server"
description: "Paste the link of your own server, open a WireGuard or OpenVPN file, or let links open by a click."
entrance: expert
order: 30
---

# Connect your own server

[Русский](i-have-a-key.ru.md)

You do not need this to begin: [one button](connect.md) finds free servers by itself. You bought a VPN? Then use the app of that VPN. This page is for people who run a server.

A server gives you a link that starts with `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `tt://` (TrustTunnel) or `wireguard://`. Some servers come as a file: `.conf` (WireGuard) or `.ovpn` (OpenVPN), see [below](#openvpn). A link that starts with `https://` can bring several servers at once. No server yet? [The app sets one up](own-server.md).

**The button you need: Check and connect**

## What to do

1. Copy the whole line, from the first letter to the last.
2. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Press **I have my own proxy** and paste the line. The field takes links of a server too, and the app says what it recognized.
4. Press **Check and connect**.
5. When you see **You are connected**, open the site that did not open before.

<img src="../assets/screenshots/open/own-server-added.webp" alt="The field with a pasted link and the button Check and connect" width="440">

**One thing to know.** The hosting company of your server sees where its traffic goes. The link opens your server: keep it to yourself.

<a id="openvpn"></a>
## You have a file: .ovpn or .conf

Work, a university, a VPN service or a home router often gives a file instead of a link.

1. On the page **Internet** press **I have a .conf or .ovpn file**.
2. Choose the file or drop it there. Are there `.crt`, `.key` or `.pem` files next to it? Choose all of them at once.
3. The program shows the address and the country of the server, never the keys. Does the VPN ask for a name and a password? Type them: whoever gave you the file knows them.
4. Press **Connect**, or **Add only** to keep the server for later. Does the file name several addresses? The program connects to the first one that answers.

On Android open the file in any app, or tap **More**, **My own server or proxy**, **Open a file**. In a terminal: `proxy-workbench unblock add --file office.ovpn`.

### What the program does not do with a .ovpn file

- It never starts programs that the file names (`up`, `down`, `plugin`). Such a file is refused. Some VPN services put these lines only into the file for Linux: take the one for Windows or Android.
- A whole virtual network (`dev tap`), one shared key without certificates, a way through another proxy and a one-time code at every sign-in do not work. The program says which of them it is.
- It sends your internet into this VPN, like any other server here, but not the inner network of your work. Addresses such as `10.0.0.5` or `192.168.1.5` and names that end in `.local`, `.lan` or `.internal` always go past the VPN. Other inner names open only if the file itself names their DNS server (`dhcp-option DNS`). Keep the client of your work for such pages.
- Does the file lead only into a closed network? Then ordinary sites do not open through it, and the program says that the server does not answer.
- It checks who signed the certificate of the server, but not the name in it. If anybody can get a certificate of that authority, the server counts as not checked, and you see that.

<a id="links"></a>
## Links that open by a click

Somebody sent you a server as a link in a chat, or it stands on a site? The program can open it, but only after you allow it:

1. Press **All ways and settings**, then **Open server links in this app**, and turn the switch on.
2. Click a link such as `vless://`, `trojan://`, `ss://`, `hysteria2://` or `tt://`. The program opens and shows the name, the country and the address of the server.
3. Choose **Add and connect**, **Add only** or **Do not add**. Before your answer nothing is saved and nothing connects.

Kinds of links that another program opens already stay with it, and the page names them. The entry is made only for your account of this computer, and it is gone when you turn the switch off. A portable copy writes nothing into the system, so there you paste links by hand. On Android the links of servers open without a switch.

## Several servers

- Paste as many as you like. The app takes the fastest and moves on when one fails.
- Your own servers always come before free ones.
- An `https://` link also shows how much traffic is left and when it ends, if the server sends that.
- Want to move them to a phone? See [Android](phone-android.md) and [iPhone](phone-iphone.md).

## If it did not work

- **The app does not recognize the line.** A part is missing. Copy it again.
- **It is a file or a picture with a square code.** On an Android phone, tap **More**, then **My own server or proxy** and **Scan a QR code**. On a computer open **Read a server QR code**. Select one PNG, JPEG or WebP image up to 8 MB and 16 megapixels or press **Use camera**. **Stop reading** closes the camera. Review the link in the field before continuing. A file whose name ends with `.pwopen` opens in the same place: on the phone tap **Open a file**, on the computer press **What else fits**, then **Open the file**.
- **No server answered.** The server is off or blocked here. Check it in the panel of the hosting company, or [set it up again](own-server.md).
- **The server refused you.** The link is out of date. Take a new one from the server.
- **You have a proxy with a login and password.** See [My own proxy](own-proxy.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
