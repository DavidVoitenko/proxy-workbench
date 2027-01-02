---
layout: guide
lang: en
title: "One program through the VPN"
description: "Lead one program past the VPN, or only one program through it."
entrance: open
order: 9
---

# One program through the VPN

[Русский](one-program.ru.md)

A game or a bank program refuses to work with the VPN? Let it go online directly. Or the other way round: only one program needs the VPN.

## One program without the VPN, on a computer

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **All ways and settings**, then **Choose which sites go through the connection**.
3. Under **Programs**, leave **These programs without the VPN** selected, press **Choose a program** and choose its file. It is saved at once. There is room for 50 programs.
4. The program starts another one, such as a game from a launcher? Add that one too.

Sites see your own address in these programs. The list waits while **Always hide my address**, double protection, sealed protection or Tor is on. On a Mac with macOS 27 the button is not there: this Mac does not tell programs apart. Choose **Everything except**, write down the sites instead and press **Save**.

## Only one program through the VPN, on a computer

If the program has a proxy setting:

1. In the same place, choose **Only programs that I set up myself** and press **Save**.
2. Press **Connect** and open **Details**. Select and copy the **Local address** (it is also shown in the status note).
3. In the settings of your program, find the proxy and enter this address.

The browser and all other programs then go online as before.

If the program has no proxy setting (on Windows, Linux or macOS before macOS 27), under **Programs** choose **Only these programs through the VPN**, add the program with **Choose a program**, and turn on **Whole computer, every program (VPN)**, then press **Save**.

## On an Android phone

1. In [Workbench VPN](phone-android.md), tap **More**, then **Which apps use the VPN**.
2. Leave **All except the chosen ones** selected and turn off the apps that should stay outside. Or choose **Only the chosen ones** to send only the selected apps through the VPN. There is room for 50 apps.
3. Go back to save. If the VPN is already connected, tap **Reconnect now**.

## If it did not work

- **The program still goes through the VPN.** Close it and start it again. On Linux choose the program itself, usually in `/usr/lib` or `/opt`. Snap, Flatpak and AppImage do not work this way.
- **The row says “not found”.** An update has moved the program. Press **Remove** on the row and choose it again.
- **The program has no field for a proxy.** Turn on [**Entire computer**](whole-computer.md) (**Whole computer, every program (VPN)**) and use **Only these programs through the VPN** or **These programs without the VPN**.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
