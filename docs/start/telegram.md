---
layout: guide
lang: en
title: "Bring Telegram back on a computer"
description: "Turn on Telegram messages without a key or a server while the app is running."
entrance: open
order: 4
---

# Bring Telegram back on a computer

[Русский](telegram.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need a version newer than 3.3.3.** The number is at the bottom of the app page. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, these buttons are not in the app yet.
<!-- {% endcomment %} -->

You need no key and no server. The app carries Telegram through the address that its own website uses, so no stranger's server stands in between. Telegram encrypts your messages itself, as always. This way is for messages. For calls you need [a key](i-have-a-key.md).

**The button you need: Turn on for Telegram**

## What to do

1. Open Proxy Workbench and choose **Open internet** on the left. The first time, click **Open blocked sites**. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
2. Click **Ways without your own key**, then **Telegram**.
3. Click **Turn on for Telegram**. The button changes to **Open in Telegram**.
4. Click **Open in Telegram**. If the browser asks whether to open Telegram, agree.
5. Telegram shows a small window about a proxy server with the address `127.0.0.1`. That is your own computer. Click **Connect Proxy**. In a few seconds your chats start to update.

<!-- screenshot: ../assets/screenshots/open/telegram-on.png | alt: Telegram is on, with the button Open in Telegram -->

Proxy Workbench never asks for a code or a password of your Telegram account.

Keep the app running while you use Telegram. You may close its page in the browser: it keeps working until you choose **Quit** in its menu near the clock. This works for Telegram on this computer only. For a phone, see [Android](phone-android.md) or [iPhone](phone-iphone.md).

## When you no longer need it

In Telegram, open **Settings → Advanced → Connection type** and choose **Disable proxy**. If you delete Proxy Workbench and forget this step, Telegram keeps looking for it and does not connect.

## If it did not work

- **Telegram keeps connecting.** In the app, click **Turn off**, then **Turn on for Telegram** and **Open in Telegram** again.
- **Telegram stopped after you closed the app.** Start the app again, or turn the proxy off as described above.
- **Nothing helps.** Your network may block the Telegram website too. Then you need [a key](i-have-a-key.md) or [another way without one](no-key.md).

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
