---
layout: guide
lang: en
title: "Open blocked sites on an Android phone"
description: "Install one app and press one button. You need no computer, key or account to start."
entrance: open
order: 5
---

# Open blocked sites on an Android phone

[Русский](phone-android.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need Workbench VPN newer than 3.3.3.** Version 3.3.3 works only with your own Trojan/TLS server and has no such button. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, wait for the next one.
<!-- {% endcomment %} -->

The phone has its own app, Workbench VPN. You need no computer, key or account to start. It is made for phones with Android 10 or later.

**The button you need: Turn on**

## What to do

1. On the phone, open the [download page](https://davidvoitenko.github.io/proxy-workbench/download.html) and tap the Android file. Its name ends with `.apk`. Take it only from there, never from a chat.
2. Open the downloaded file. Android asks whether your browser may install apps. Allow it and tap **Install**.
3. Take that permission back: in the phone settings, search for “unknown apps”, choose your browser and turn it off. Then no site can offer you an app this way.
4. Open **Workbench VPN**, find the block **Open internet** and tap **Turn on**.
5. Android warns that the app will be able to monitor your traffic. It says so about every VPN. Agree. The app says **Bypass is on · no server**.
6. Open the site that did not open before.

<!-- screenshot: ../assets/screenshots/open/android-on.png | alt: Workbench VPN on a phone says: Bypass is on, no server -->

This way hides the name of the site from the filter. Your IP address, the number of your connection, stays the same. So some sites also need a key.

## Add a key, if a site still does not open

1. Copy [the key](i-have-a-key.md) on the phone.
2. Tap **Add links or a subscription**, then **Paste from the clipboard** and **Next**. The app shows what it found. It calls a key a “node”.
3. Tap **Add the nodes**, then **Turn on**. The app says **Connected**.

## If it did not work

- **The phone warns about the file.** “Unknown developer” is usual for an app from outside the store. If the phone names a virus or calls the app harmful, stop and do not turn the protection off.
- **The file does not install.** In the settings, under **About phone**, look for Android 10 or later. The version fits? Write the message down and [ask us](it-does-not-work.md).
- **You want to see what is blocked.** Turn the app off and tap **Test the bypass**. It tries YouTube, Discord and Instagram.
- **Another VPN is on.** Android allows only one. Turn the other one off.
- **A bank app refuses to work.** Tap **Turn off** while you use it.
- **Only banks and state services open.** Read [Only a few allowed sites open](allowed-sites-only.md).
- **It behaves strangely.** [Tell us what happened](it-does-not-work.md), please. It helps to fix the app for others.

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
