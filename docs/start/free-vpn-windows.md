---
layout: guide
lang: en
title: "Free VPN for Windows without registration"
description: "Install Proxy Workbench on Windows 10 or 11 with no account or ads, verify the file, and connect in one button."
entrance: open
order: 61
---

# Free VPN for Windows without registration

[Русский](free-vpn-windows.ru.md)

Proxy Workbench is a free, open-source VPN for Windows 10 and 11 (64-bit) with no account, no ads and no documents. Press **Connect**, and the app looks for a working server or proxy while keeping your browser settings easy to restore.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.html">Download Proxy Workbench</a></p>

## How to connect on Windows

1. Download the Windows installer (or portable archive) from the [download page](https://proxyworkbench.com/download.html) and compare its SHA-256 checksum before opening it. You can also use PowerShell: `irm https://proxyworkbench.com/install.ps1 | iex` ([one-command details](connect.md#one-command)).
2. Run the file. If Windows shows “Windows protected your PC”, click **More info** and **Run anyway** ([why it warns](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Open Proxy Workbench, choose **Internet** on the left and press **Connect**.
4. Read the first-time notice about free servers: strangers run them and see which sites you open. Press **Got it, connect**, or **Only without other people’s servers** to skip them.
5. Wait for **You are connected** or **On, without a server**. For apps outside the browser, turn on [**Entire computer**](whole-computer.md). Press **Disconnect** when finished.

Free servers belong to strangers: fine for public pages and video, not for passwords, banking or work documents ([How safe is it?](is-it-safe.md)). The source code is open under AGPL-3.0-only.

## Why does Windows SmartScreen warn about the installer?

The Windows build does not have a paid publisher signature yet, so SmartScreen shows “Unknown publisher” even for the real file. Check the SHA-256 checksum on the download page first, and never disable Smart App Control or antivirus warnings.

## Does it work on Windows 7 or with Smart App Control?

Proxy Workbench does not run on Windows 7; an older PC can instead borrow a connection from a newer computer on the same home network ([Windows 7 guide](windows-7.md)). Smart App Control blocks unsigned apps, so keep it on and use another computer or an [Android phone](phone-android.md).

## Can I route only one Windows program through the VPN?

Yes. Under **All ways and settings → Choose which sites go through the connection → Programs**, choose **Only these programs through the VPN**, add the program and turn on **Whole computer, every program (VPN)** ([details](one-program.md)).

## If it did not work

- **The antivirus removes `mihomo-`.** That is the open-source network helper bundled with the app. Follow [the exact steps](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) rather than turning off the antivirus.
- **Only the browser uses the VPN.** Turn on [**Entire computer**](whole-computer.md) and confirm the Windows permission dialog.
- **No internet after a crash.** Reopen Proxy Workbench so it restores your proxy settings, or read [Fix internet after a VPN](fix-internet.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
