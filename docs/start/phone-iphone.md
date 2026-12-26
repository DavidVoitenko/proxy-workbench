---
layout: guide
lang: en
title: "Connect an iPhone: three ways"
description: "With free servers from your computer, without any app over the same Wi-Fi, or with your own proxy."
entrance: open
order: 3
---

# Connect an iPhone: three ways

[Русский](phone-iphone.ru.md)

This is how blocked sites open on an iPhone. We have no iPhone app of our own: your computer prepares everything, and the iPhone scans one code. Both must be in the same Wi-Fi.

No computer? [Set up a free VPN on an iPhone without a computer](iphone-without-computer.md). Not sure which way fits? [Answer three short questions](iphone.md).

**First on the computer:** open Proxy Workbench, choose **Internet**, press **All ways and settings**, then **Connect a phone, a TV, a console or a router** and **iPhone**. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | What you need | Works away from home |
| --- | --- | --- |
| [1. With free servers](#1-with-free-servers) | Nothing of your own | Yes, as long as the servers it has still live |
| [2. Without apps](#2-without-apps-over-this-wi-fi) | A computer that stays on | No |
| [3. With my own proxy](#3-with-my-own-proxy) | A proxy that you bought | Yes |

## 1. With free servers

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
2. Press **All ways and settings**, then **Connect a phone, a TV, a console or a router**, **iPhone** and **With my server**. You see a code.
3. On the iPhone, do steps 2 to 7 of the first way.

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
