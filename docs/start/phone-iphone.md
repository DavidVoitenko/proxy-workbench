---
layout: guide
lang: en
title: "Connect an iPhone"
description: "Move a key from your computer to an iPhone by scanning one code."
entrance: open
order: 6
---

# Connect an iPhone

[Русский](phone-iphone.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need a version newer than 3.3.3.** The number is at the bottom of the app page. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, these buttons are not in the app yet.
<!-- {% endcomment %} -->

**An iPhone cannot be connected without [a key](i-have-a-key.md).** Proxy Workbench has no iPhone app of its own. Your computer shows a code, and an app from the App Store reads it. After that the phone works without the computer.

**The button you need: Show QR code**

## What to do

1. On the iPhone, install one app from [the list below](#which-app-to-install). Compare the name of the developer: there are look-alikes.
2. On the computer, open Proxy Workbench. Choose **Open internet**, then **Phone and other people** and **Connect a phone**.
3. In **App on the phone**, choose the same app from the iPhone list. In **Key**, choose your key.
4. Click **Show QR code**. A black and white square appears.
5. Open the app on the phone, tap the plus sign and choose to scan a code. Point the camera at the square.
6. Turn the connection on in that app. The iPhone asks whether it may add a VPN configuration. Allow it.
7. Open the site that did not open before.

<!-- screenshot: ../assets/screenshots/open/phone-qr.png | alt: The computer shows a QR code with a key for the phone -->

## Which app to install

- **Hiddify Proxy & VPN**, developer Holistic Resilience. Free, scans the code.
- **Happ - Proxy Utility**, developer Flyfrog LLC. Free, scans the code.
- **Streisand**, developer ARCADIA ODYSSEY INC. Free, scans the code.
- **Shadowrocket**, developer Shadow Launch Technology Limited. $2.99, scans the code. In the Russian App Store too.
- **Karing**, developer Supernova Nebula LLC. Free, you paste the key. In the Russian App Store too.

This is what the American and the Russian App Store showed on 22 December 2026. The price is the American one.

> The code is your key. Do not show it to strangers and do not post a picture of it. Other people make these apps, and this project does not control them.

## If it did not work

- **There is no code.** The computer shows none for Karing. Send the key to yourself, for example by email, and copy it on the iPhone. In Karing, open the settings, add a configuration, paste the key, go back and connect.
- **You have no computer.** Copy the key on the iPhone and paste it into one of these apps the same way.
- **The App Store does not have this app.** Take another one from the list.
- **A free app wants money at once.** It is probably the wrong one. Compare the developer.
- **“Keys this app does not support.”** Choose another app or another key.
- **The phone connects, but sites do not open.** Try another key. If only banks and state services open, read [Only a few allowed sites open](allowed-sites-only.md).

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
