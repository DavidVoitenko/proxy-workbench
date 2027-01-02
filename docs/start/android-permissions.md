---
layout: guide
lang: en
title: "What permissions does Workbench VPN need on Android?"
description: "Check why Android asks about VPN access, the camera, notifications and updates."
entrance: open
order: 2.1
---

# What permissions does Workbench VPN need on Android?

[Русский](android-permissions.ru.md)

Your phone says the app can monitor traffic, and you need to decide whether to allow it.

1. Check that the prompt followed a tap on **Connect** in [Workbench VPN](phone-android.md). Cancel if you did not start a connection.
2. Decide who you trust with the connection. VPN access lets the app route traffic. Someone running a server can see which sites you visit. [Who sees what](is-it-safe.md)
3. Match other requests to the list below. Review permissions in the phone settings using [Android’s instructions](https://support.google.com/android/answer/9431959).

## What the permissions do

| Permission | Purpose |
| --- | --- |
| Internet and network state | Connect to servers and detect network changes. |
| Foreground service and its special type for VPNs | Keep the connection running when you leave the app. |
| Notifications | Show connection status and VPN controls. |
| Start after a restart | Check the previous VPN state and reconnect or tell you the VPN is off. |
| Camera | Scan a QR code when you ask. You can paste a link instead. |
| Biometrics | Ask the system to verify you if you set up the app lock. |
| Nearby devices (only on Android 17 and newer) | Reach devices in your Wi-Fi: share the VPN with a TV or a console, hand the app or servers to another phone, take a text from a phone on a TV, and open the sign-in page of a hotel. Android gives it without a question. You can take it away in the app settings, and the VPN goes on without it. |
| Install packages and update without another prompt | Give Android a checked update of Workbench VPN itself. Android can install it automatically when allowed. |

To let you choose apps, the VPN asks Android which apps are installed. Their names stay on your phone. The [AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) permission list does not include microphone, contacts, messages, location or access to all files. Opening a file you choose gives access to that file. See [Privacy](../privacy.md) for what the app stores and contacts.

## Android 17: a page says that Android keeps the app away from your Wi-Fi

The permission “Nearby devices” is off. Press **Open the Android settings** on that page, then “Permissions”, “Nearby devices” and “Allow” there. If you do not hand anything over and do not share the VPN, leave it off: connecting, countries and checks work the same.

## If a prompt looks unfamiliar

Cancel and [check where the app came from](phone-android.md). Do not grant extra permissions at someone’s request in a chat. To get help, share just the prompt text without codes or personal details.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
