---
layout: guide
lang: en
title: "Free VPN for Android without registration"
description: "Install Workbench VPN on Android 8 or newer with no account, no ads and minimal permissions, directly from an APK."
entrance: open
order: 63
---

# Free VPN for Android without registration

[Русский](free-vpn-android.ru.md)

**Workbench VPN** is a free, open-source app (GPL-3.0) for Android 8 or newer phones and tablets. It asks for no account, shows no ads, needs no computer and lets you connect with one tap.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.html">Download Proxy Workbench</a></p>

## How to install and connect on Android

1. On your phone, open the [download page](https://proxyworkbench.com/download.html#android) and download the main `.apk` file (`ARM64`, which fits almost every modern phone). For older devices or some TV boxes, open the expandable section below the main button and take `ARMv7`.
2. Open the file. Allow your browser to install apps when Android asks, then tap **Install**.
3. Launch **Workbench VPN**, tap **Get started**, then **Connect**. Read the note on free servers and pick **Got it, connect** or **Without strangers’ servers**.
4. Confirm the Android VPN prompt (and notifications on Android 13 or newer so connection status and controls can appear). Once you see **Connected**, open the site or app you need.
5. Afterwards, open Android settings, search for “unknown apps”, and turn off install permission for your browser.

Full guide with **Countries**, **What for** (Video, Calls, Games, AI), **Sealed** and **Double** protection, and **Share the VPN**: [Android phone guide](phone-android.md). Free servers belong to strangers: avoid banking and passwords through them ([How safe is it?](is-it-safe.md)).

## Why is the app an APK instead of Google Play?

The app is published on GitHub Releases as a signed APK with SHA-256 checksums, without a store account or ads. Always download it only from the project’s download page, never from chats. If Android requires developer verification for unverified apps, you can also [install by USB cable](phone-android.md#by-cable).

## Which Android version and permissions does it need?

It needs Android 8 or newer. It asks for VPN permission, notifications on Android 13 or newer (to show connection status and controls), camera only when you scan a QR code, phone lock only if you turn on the app lock, and permission to install its own updates. It never asks for contacts, location, microphone, messages or access to all files ([permissions explained](android-permissions.md)).

## How do I keep my banking app outside the VPN?

Open **More → Which apps use the VPN**, turn off your banking app in the list, and go back (if already connected, confirm reconnecting so the change takes effect). You can also search apps by name and keep Android Auto, SMS/RCS or Wi-Fi calls outside the VPN.

## If it did not work

- **Samsung blocks the install.** Turn off **Auto Blocker** in **Settings → Security and privacy** during installation, then turn it back on.
- **“There was a problem parsing the package.”** Check **Settings → About phone**: Android 8 or newer is required. Older phones can use a VPN shared from a computer ([details](tv-console-router.md)).
- **“App not installed as app isn’t compatible with your phone.”** Try the `ARMv7` APK from the download page (or `x86-64` for a Chromebook or emulator).
- **Another VPN is running.** Android allows only one VPN at a time. Disconnect the other app first.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
