---
layout: guide
lang: en
title: "Zoom and video meetings"
description: "Fix Zoom calls that freeze or fail to join, and pick a server suitable for video meetings."
entrance: open
order: 32
---

# Zoom and video meetings

[Русский](zoom.ru.md)

Zoom meetings freeze, drop audio, or fail to connect on your network.

## What to do

1. [Zoom's network guide](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) recommends bypassing web proxies for real-time audio and video because proxies add delay. If you agree to let Zoom see your IP address, you can exclude it using [One program through the VPN](one-program.md).
2. If your network blocks Zoom, open Proxy Workbench, choose **Internet**, press **Connect**, and turn on **Entire computer** ([Choose what goes through the VPN](whole-computer.md)) so Zoom's UDP media streams (ports 3478, 3479, and 8801 to 8810 per [Zoom Support](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)) go through the VPN.
3. To choose a nearby country, click the current country card near the top (before connecting, press **Country**) ([Choose a country](choose-country.md)).
4. Press **Speed and cleanliness** before the meeting to check speed and stability ([Check the speed and the address](check-connection.md)).
5. Join a quick test call to check your microphone and camera.

## On an Android phone

1. Open [Workbench VPN](phone-android.md), tap **What for: everything**, and choose **Calls**.
2. Tap **Connect**, then check UDP delay under **More** → **Games and calls** if sound lags.

Free public servers can slow down or disconnect mid-call. For work calls or long meetings, [your own server](own-server.md) is steadier.

## If it did not work

- Choppy audio or video. Pick a closer country, press **Another server** in a **Speed and cleanliness** check card (or **Try another server** inside the country list for a free server), and turn off HD video during the call.
- Zoom shows a network error. Confirm **Entire computer** is turned on. On work or school networks, strict firewalls may block UDP entirely.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
