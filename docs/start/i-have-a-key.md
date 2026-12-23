---
layout: guide
lang: en
title: "I have a key: connect"
description: "Paste the key you were given, press one button and open blocked sites."
entrance: open
order: 2
---

# I have a key: connect

[Русский](i-have-a-key.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need a version newer than 3.3.3.** The number is at the bottom of the app page. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, these buttons are not in the app yet.
<!-- {% endcomment %} -->

A key is a line of text that lets your computer use a server in another country. Blocked sites then open through that server. You get a key from a VPN service, a friend or [your own server](own-server.md).

**The button you need: Connect**

## What to do

1. Open Proxy Workbench and choose **Open internet** on the left. The first time, click **Open blocked sites**. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
2. Copy the whole key, from the first letter to the last. It starts with `vless://`, `ss://`, `trojan://` or something similar.
3. Paste it into the large box and click **Add a key**. A large green button appears. A proxy works too, in the very words of the seller: `address:port:login:password`, a table or lines such as “Login: …”.
4. Click that button. It says **Connect**. The first time it says **Download and connect**: the app fetches a missing part of its own, about 20 MB. That is normal.
5. Wait for the words **Connected. You can open sites**.
6. Open the site that did not open before.

<!-- screenshot: ../assets/screenshots/open/key-connected.png | alt: The app says: Connected. You can open sites -->

**Finished? Always click Disconnect.** While you are connected, the app changes the network settings of the computer. If the internet is gone after a crash or a power cut, start the app: it puts the settings back. If you see **Restore the settings**, click it. Take a photo of this paragraph: without the internet you cannot open it. Did you close the app without disconnecting? It connects again by itself at the next start.

> The owner of the server can see which sites you open. Use keys only from people and services you trust.
>
> This project does not sell or send out keys. Nobody needs a code from an SMS or the password of your bank to give you a key. Whoever asks for them is a scammer.

## If it did not work

- **You were given a link that starts with `https://`.** If it was given to you as a key, it is a subscription: paste it the same way, it brings several keys at once. The address of an ordinary site does not fit here.
- **“This does not look like a key.”** Part of the line is missing. Copy it again.
- **“No key answered.”** The server is off or blocked. Ask for another key or [find out what the network blocks](site-does-not-open.md).
- **“The connection component did not download.”** It comes from GitHub or from a copy at SourceForge, and your network may block both. Try another network, for example the mobile internet of your phone.
- **The Mac asks for your password.** Some Macs do so before their network settings change. The window belongs to the system, and the app does not see the password.
- **A bank or a state service refuses to open.** Click **Disconnect** while you use it. To avoid that next time, open **Keys and settings**, then **Which sites go through the connection**. Choose **Everything except**, type the site and click **Save**.
- **One program still does not open anything.** The word “Connected” is about browsers and most programs. Some ignore the settings of the computer and go online past the key, as before. Open **Details** and enter the **Local address** from there in the proxy settings of that program.

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
