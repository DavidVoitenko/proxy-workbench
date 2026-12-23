---
layout: guide
lang: en
title: "Open blocked sites on an Android phone"
description: "Install one app and press one button. You need no computer and no account."
entrance: open
order: 2
---

# Open blocked sites on an Android phone

[Русский](phone-android.ru.md)

The phone has its own free app, Workbench VPN. You need no computer and no account. It is made for phones with Android 10 or later.

> **The app is new.** The Android app was tested in an emulator with Android 10 and 14 and connected on one real phone. Nobody has tried it yet in a network with real blocking. It may not work on yours. You can delete it at any time.

**The button you need: Connect**

## What to do

1. On the phone, open the [download page](https://davidvoitenko.github.io/proxy-workbench/download.html) and tap the Android file. Its name ends with `.apk`. Take it only from there, never from a chat.
2. Open the downloaded file. Android asks whether your browser may install apps. Allow it and tap **Install**.
3. Open **Workbench VPN** and tap **Get started**, then **Connect**.
4. The app asks about free servers. Tap **Got it, connect**, or **Skip shared servers**.
5. Android warns that the app can monitor your traffic. It says so about every VPN app, because all traffic goes through it. The owner of a free server can see which sites you open. If that is fine for you, agree.
6. When you see **Connected**, open the site that did not open before.
7. Take the permission from step 2 back: in the phone settings, search for “unknown apps”, choose your browser and turn it off.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN on a phone: Connected, the country and the speed" width="260">

**One thing to know.** Free servers belong to strangers, and the owner can see which sites you open. Sites and video are fine, passwords and the bank are better without them. When the app uses a way without a server, your internet provider still sees which sites you open.

## What else the app can do

<p><img src="../assets/screenshots/open/android-countries.webp" alt="The page Countries: Fastest and the list, bars show how fast each country answers" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="The page My own proxy with the button Check and connect" width="260"></p>

- **Another country.** Tap **Countries** at the bottom and choose. At the start it is **Fastest**. [More about it](choose-country.md)
- **Is this server any good?** Tap **Speed and address**, then **Check**. [What the words mean](check-connection.md)
- **Keep the bank outside.** Tap **More**, then **Which apps use the VPN**, and turn the bank off in the list.
- **Your own proxy.** Tap **More**, then **My own proxy**. Paste the line from the seller and tap **Check and connect**. [More about it](own-proxy.md)
- **ChatGPT and other AI services.** Tap **More**, then **For AI services**. Choose the ones you need, and the app looks for a server that they accept. [More about it](ai-services.md)
- **Turn on by itself.** Tap **More**, then **Turn on automatically**. The page shows two steps in the Android settings.
- **Give the app to someone near you.** Tap **More**, then **Share the app**. The code needs internet on the other phone. Without internet use **Share over Wi-Fi** or **Send as a file**.
- **Always hide your address.** Tap **More**, then **Which sites use the VPN**, and turn on **Always hide my address**. Sites then open only through a server. If Android closes the app by itself, they see your address again. **Block connections without VPN** in the VPN settings of Android prevents that.
- **Get new versions.** The app updates itself. Sometimes Android asks you to confirm. Everything about it is under **More → Update**.
- **Free proxies for another app.** Tap **More**, then **Free proxies**. [More about it](find-free-proxies.md#on-an-android-phone)
- **Your language.** The app speaks 18 languages and follows the phone. **More → Language** changes only the app.

**What the app may do.** Camera: only to scan a code, and Android asks first. Install apps: only its own updates. It does not ask for contacts, location, files or messages.

## If it did not work

- **The phone warns about the file.** “Unknown developer” is usual for an app from outside the store. If the phone names a virus or calls the app harmful, stop and do not turn the protection off.
- **The file does not install.** In the settings, under **About phone**, look for Android 10 or later.
- **“Couldn’t connect yet”.** Tap **Try again**. If the button **Choose another network** is there, try that.
- **One site does not open.** Tap **More**, then **Help** and **A site does not open?** Type its address.
- **Another VPN is on.** Android allows only one. Turn the other one off.
- **Only a few sites open, such as banks.** Read [Only approved sites open](allowed-sites-only.md).
- **The app behaves strangely.** Please [tell us](it-does-not-work.md#ask-people). It helps to fix the app for others.

## For experienced people

- **Your own server.** The field in **More → My own proxy** takes its links too, such as `vless://…`. [Your own server](i-have-a-key.md)
- **Your servers from the computer.** On the computer, press **Connect a phone**, choose **Android** and point the camera at the code: it brings the app. Press **The app is installed**. Scan the next code, with your servers, in the app itself: **More → My own proxy → Scan a QR code**.
