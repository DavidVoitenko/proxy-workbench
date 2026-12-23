---
layout: guide
lang: en
title: "Open blocked sites with one button"
description: "Press Connect. The app looks for a way that works, for free and without an account."
entrance: open
order: 1
---

# Open blocked sites with one button

[Русский](connect.ru.md)

This is a free VPN for your computer. You press one button, and the app looks for a way that works. You need no account and no settings.

**The button you need: Connect**

## What to do

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download). You see a large round button.
2. Press **Connect**. The first time, the app asks about free servers.
3. Press **Got it, connect**. You prefer to go without them? Press **Only without other people’s servers**: the app then has fewer ways to try.
4. Wait, usually less than a minute. You see **Looking for a server** and the steps of the search. The first time, the app also downloads Mihomo, the open-source program that carries the VPN, about 20 MB.
5. When you see **You are connected** or **On, without a server**, open the site that did not open before.
6. Finished? Press **Disconnect**.

![The app is connected: the large round button, the country and the speed](../assets/screenshots/open/connected.webp)

**One thing to know.** Free servers belong to strangers, and the owner can see which sites you open. Sites and video are fine, passwords and the bank are better without them. When the app uses a free proxy or a way without a server, your internet provider still sees which sites you open.

## If it did not work

- **“Not yet”.** The internet works, but this network has closed everything the app found. Press **Try again**.
- **It did not help.** Leave the app open and connect to another Wi-Fi or to the hotspot of a phone. For half an hour the app then searches again by itself. Nothing happens? Press **Try again**.
- **“This network wants a sign-in or a payment first.”** Open any site in the browser and do that. The search goes on by itself.
- **Nothing helps.** Try again later or in another network: free servers come and go. If you have bought a proxy, [connect through it](own-proxy.md).
- **The missing part does not download.** Press the button again: the download goes on from where it stopped.
- **One site still does not open.** Press **A site does not open?** and [type its address](site-does-not-open.md).
- **One program does not go through the VPN.** Turn on [**Entire computer**](whole-computer.md).
- **The bank refuses to work.** Press **Disconnect** while you use it, or [let the bank go past the VPN](whole-computer.md#only-some-sites).
- **The internet is gone after a crash.** Start the app again. [More about this](it-does-not-work.md#the-internet-is-gone-completely)

## What else you can do here

- **Choose a country.** Press **Country**. At the start it is **The fastest one**. While you are connected, press the card with the name of the country.
- **Do nothing when a server dies.** The app moves to the next one by itself. If you have allowed free servers, it can be a server of a stranger even when you began with your own proxy.
- **Close the page.** The connection stays. To disconnect, open Proxy Workbench again. On a Mac, the menu next to the clock can do it too.
- **Restart the computer.** Tick **Connect when the computer starts** in **All ways and settings → Choose which sites go through the connection**, and the app starts and connects again. With **Entire computer** on, press **Connect** yourself: the system asks for permission each time.
- **Name the sites that must open.** Press **All ways and settings**, then **Set which sites must open** and **Which sites must open?** Type up to eight and press **Save**. The app connects only through a way that opens all of them.
- **Hide your address every time.** Some ways open a site without a server, and then the site sees your own address. Press **All ways and settings**, then **Choose which sites go through the connection**, tick **Always hide my address** and press **Save**. The app then skips these ways. Calls in the browser and some programs can still go past the VPN: turn on [**Entire computer**](whole-computer.md) too.

## For experienced people

- **Tor.** Install Tor Browser from [torproject.org](https://www.torproject.org/). Press **All ways and settings**, then **For experienced people** and **Tor**. Press **Turn on**, go back to the first page and press **Connect**. Tor is slow, and your provider may see that you use it, but not which sites you open.
- **Cloudflare WARP.** Press **All ways and settings**, then **For experienced people** and **Cloudflare WARP**. Tick **I accept the Cloudflare terms** and press **Get a key**.
- **More.** [Connect your own server](i-have-a-key.md) or [share your internet](help-relatives.md).
