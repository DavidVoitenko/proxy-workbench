---
layout: guide
lang: en
title: "Open blocked sites with one button"
description: "Press Connect. The app finds a way that works by itself, for free and without an account."
entrance: open
order: 1
---

# Open blocked sites with one button

[Русский](connect.ru.md)

This is a free VPN for your computer. You press one button, and the app looks for a way that works. You need no account and no settings.

**The button you need: Connect**

## What to do

1. Open Proxy Workbench and choose **Open internet** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download). You see a large round button.
2. Press **Connect**. The first time, the app asks about free servers.
3. Press **Got it, connect**. You prefer to go without them? Press **Only without other people’s servers**: the app then has fewer ways to try.
4. Wait, usually less than a minute. You see **Looking for a server** and the steps of the search. The first time, the app also downloads a missing part of its own, about 20 MB.
5. When you see **You are connected**, open the site that did not open before.
6. Finished? Press **Disconnect**.

![The app is connected: the large round button, the country and the speed](../assets/screenshots/open/connected.png)

**One thing to know.** Free servers belong to strangers, and the owner can see which sites you open. Sites and video are fine, passwords and the bank are better without them.

## If it did not work

- **“Not yet”.** The internet works, but this network has closed everything the app found. Press **Try again**.
- **It did not help.** Connect to another Wi-Fi or to the hotspot of a phone, then press **Connect**.
- **Nothing helps.** Press **Ask somebody close to share**. A person who lives where sites open can [share the internet with you](help-relatives.md).
- **The missing part does not download.** Press the button again: the download goes on from where it stopped.
- **One site still does not open.** Press **A site does not open?** and [type its address](site-does-not-open.md).
- **One program does not go through the VPN.** Turn on [**Entire computer**](whole-computer.md).
- **The bank refuses to work.** Press **Disconnect** while you use it, or [let the bank go past the VPN](whole-computer.md#only-some-sites).
- **The internet is gone after a crash.** Start the app again. [More about this](it-does-not-work.md#the-internet-is-gone-completely)

## What else you can do here

- **Choose a country.** Press **Country**. At the start it is **The fastest one**.
- **Do nothing when a server dies.** The app moves to the next one by itself.
- **Close the page.** The connection stays. The menu next to the clock shows it and can disconnect.
- **Restart the computer.** If you were connected, the app connects again when it starts.
- **Name the sites that must open.** Press **All ways and settings**, then **Set which sites must open**. The app connects only through a server that opens all of them, up to eight.
- **Hide your address every time.** Some ways open a site without a server, and then the site sees your own address. Tick **Always hide my address**, and the app skips them.
- **Use Tor.** Install Tor Browser from [torproject.org](https://www.torproject.org/). In **All ways and settings**, open **Tor** and press **Turn on**, then press **Connect**. Tor is slow, and your provider may see that you use it, but not which sites you open.
- **Use Cloudflare WARP.** It is in **All ways and settings** too. It is free, and you accept the terms of Cloudflare.
