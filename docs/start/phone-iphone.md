---
layout: guide
lang: en
title: "Connect an iPhone: three ways"
description: "Use sing-box, connect to your own IKEv2 server or set up home Wi-Fi in one profile."
entrance: open
order: 3
---

# Connect an iPhone: three ways

[Русский](phone-iphone.ru.md)

In Proxy Workbench, **iPhone and Apple TV** lets you set up an iPhone or iPad. For sing-box you only need internet access. To transfer a private profile, connect both devices to the same home network. No paid Apple Developer membership is needed.

No computer? [Set up a free VPN on an iPhone without a computer](iphone-without-computer.md). Not sure which way fits? [Answer three short questions](iphone.md).

**First on the computer:** open Proxy Workbench, choose **Internet**, press **All ways and settings**, then **Connect a phone, a TV, a console or a router** and **iPhone and Apple TV**. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | What you need | Works away from home |
| --- | --- | --- |
| [sing-box](#1-with-free-servers) | A free app | Yes, the list updates over the internet |
| [Built-in VPN](iphone-built-in-vpn.md) | Your IKEv2 server | Yes |
| [Home Wi-Fi](#2-without-apps-over-this-wi-fi) | A computer that stays on | No |
| [With my own proxy](#3-with-my-own-proxy) | A proxy that you bought | Yes |

## 1. With free servers

Choose sing-box. Install the [free app](https://apps.apple.com/app/sing-box-mt/id6785326793), open it, tap **Install Network Extension**, then **Allow**, and enter your iPhone passcode. Then choose **New Profile** → **Scan QR Code**, scan the code on the computer and tap **Create**. Auto Update is already on. Tap ▶︎ to start the VPN. The iPhone Camera app can read this code too. If the scanner is unavailable, [add the profile from the phone](iphone-auto-switch.md). The [profile switches servers automatically](iphone-auto-switch.md) and updates even away from the computer.

On a Mac running macOS 13 or later, install [sing-box for macOS](https://sing-box.sagernet.org/en/docs/clients/apple/). Press **Copy link** in Proxy Workbench. Create a Remote profile in sing-box, paste the link, save and turn on VPN. You can transfer the profile to [Apple TV](apple-tv.md) from an iPhone or iPad.

If you have [your own IKEv2 server](iphone-built-in-vpn.md), choose **Built-in VPN**. Once you install the profile, you can connect without a computer or an extra app. [Set up a quick start with Shortcuts](iphone-auto-vpn.md).

### A list from this computer for another app

1. On the computer, choose **With free servers** and press **Find servers and show the code**. The computer looks for free servers, checks them and shows a code.
2. Point the camera of the iPhone at the code and open the page. Safari warns that the connection is not private. That is expected, because the page is on your own computer: tap **Show Details**, then **visit this website**.
3. The page fills itself in. Only if it asks for a code, type the one that the computer shows and tap **Receive**.
4. Tap **Install** with the name of the application and get it from the App Store.
5. Come back to the page and tap **Add to** with the same name.
6. In that application, turn the connection on. The iPhone asks about a VPN configuration: tap **Allow**.
7. Open the site that did not open before.

<img src="../assets/screenshots/open/phone-qr.webp" alt="The computer shows a code for the iPhone" width="440">

The list on the phone renews itself while the computer is on and both are in the same Wi-Fi. Away from home the phone keeps the last list, and free servers die quickly.

Strangers run these servers and see which sites you open. Do not type passwords or open your bank through them.

## 2. Without apps, over this Wi-Fi

### Install one profile

1. Connect the computer through a server for all sites. Use this method only on your own network. Join the same home Wi-Fi on the iPhone or iPad. Choose **Home Wi-Fi** in the window.
2. Enter the exact network name and WPA2 or WPA3 password. Press **Show QR code**. The profile includes the password. Proxy Workbench does not save it on the computer.
3. Use the camera to open the code in Safari. Keep the code private as it gives access to the password. The link allows one download within five minutes. If Safari warns about the certificate, compare the address and SHA-256 fingerprint with the computer screen. Cancel if they differ or you cannot check them.
4. Allow the download. Within eight minutes go to Settings → Profile Downloaded, check the network name and tap Install. In Wi-Fi settings check that Configure Proxy says Automatic. Open a site in Safari. To see the device list on the computer, close and reopen **Phone and other devices**.

When the computer is off, sites in Safari normally wait or show an error. You can tick the box to allow direct access if the proxy fails (unavailable while stay-offline protection, double or sealed protection, or Tor is on). Sites can then see your address. This permission stays on the device even if you change protection on the computer later. To revoke it, install a new profile with the box cleared. Apps that ignore the system proxy still connect directly. Use VPN for those apps.

Press **Cancel download** to withdraw the link before download. To undo the setup after installation, remove the profile under Settings → General → VPN & Device Management. You may need to rejoin Wi-Fi. **Stop sharing with all devices** on the computer ends sharing but leaves the installed profile in place. If the computer or phone changes address, get a new code.

### Set up manually with direct access on failure

1. On the computer, press **Connect** and wait for **You are connected**.
2. Choose **Without apps, over this Wi-Fi**. You see a code.
3. Scan it with the iPhone and tap **Copy the address** on the page.
4. On the iPhone, open **Settings → Wi-Fi** and tap the “i” next to your network.
5. At the very bottom, open **Configure Proxy**, choose **Automatic**, paste the address into **URL** and tap **Save**.
6. Go back to the page and tap **Check**.

This works for Safari and most apps. Calls, games, mail and some messengers go past the computer. Telegram has its own button on the same page. This works until you turn it off on the computer, for up to eight devices at once: press **One more phone** for the next one. If the computer is off or has had no connection for about a minute and a half, the iPhone does not tell you: it goes online directly, and sites see your own address. When the connection is back, the same address works again. You need a new code and a new address only if the router has given the computer another one.

**When you are done,** choose **Off** in the same place. Otherwise, once the computer is off, sites open slowly, do not open at all, or open directly and see your own address.

## 3. With my own proxy

1. On the computer, [add your proxy](own-proxy.md) and connect.
2. Press **All ways and settings**, then **Connect a phone, a TV, a console or a router**, **iPhone and Apple TV** and **With my server**. You see a code.
3. On the iPhone, do steps 2 to 7 under the list from this computer.

After that the phone works without the computer. The code gives access to your proxy, so do not show it to strangers. A link of [your own server](i-have-a-key.md) goes to the phone in the same way.

## If it did not work

- **The page does not open on the phone.** Check that the phone is in the same Wi-Fi. A guest network often keeps devices apart.
- **The App Store does not have the application.** The selection depends on the country of your account. Press **Choose another app** on the computer.
- **The application wants money at once.** Compare the name of the developer with the one on the page: there are look-alikes. Some honest ones cost money too, so choose another.
- **The phone is connected, but sites do not open.** Show the code again and pass on a fresh list, or take the second way.
- **Your own proxy does not fit.** The computer says so and names the reason. Press **Choose another app**.
- **You have no computer.** Use the [guide for setting up a free VPN without a computer](iphone-without-computer.md). For the third way with your own proxy, the computer of somebody near you is enough once.

Other people make these applications, and this project does not control them.

See also: [encrypted DNS in one file and Wi-Fi proxy](iphone-dns-proxy.md) · [five free apps without a computer](iphone-apps.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
