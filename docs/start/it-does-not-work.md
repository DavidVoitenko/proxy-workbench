---
layout: guide
lang: en
title: "It does not work: what now"
description: "Find the message the app shows you and see what to press."
entrance: both
order: 30
---

# It does not work: what now

[Русский](it-does-not-work.ru.md)

Choose **Internet** on the left and look at the big line. It says what is going on. There is no **Internet** on the left? Download version 4.0.0 or later from the [download page](https://davidvoitenko.github.io/proxy-workbench/download.html).

**The button you need: Try again**

## What the line says

| You see | What to do |
| --- | --- |
| **Not connected** | Press the large round button. |
| **Looking for a server** for more than three minutes | Press the button to stop, then press it again. |
| **You are connected** or **On, without a server**, but a site stays closed | Reload the page. Still closed? Press **All ways and settings**, then **Find out why a site does not open**, and [type its address](site-does-not-open.md). |
| **Weak connection** | Wait a minute. The app is choosing another server. |
| **Not yet** | Press **Try again**, then try another Wi-Fi or the hotspot of a phone. |
| **No internet** | Check the Wi-Fi or the cable. The app cannot help without any internet. |

## Your own proxy does not answer

1. Press **All ways and settings**, then **For experienced people** and **My servers**.
2. Press **Check all**. A proxy or a server that works shows a number, for example **84 ms**.
3. All of them say **Does not work**? Ask the seller for another proxy, or remove them and press **Connect**: the app looks for free servers.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: The list of servers after a check, with times and the mark Does not work -->

## The internet is gone completely

Take a photo of this part now: without the internet you cannot open it.

1. Start Proxy Workbench and choose **Internet**. Does it say that the network settings of the computer are not back? Press **Details**, then **Restore the settings**. If the large button says **Disconnect**, press it.
2. The app does not start? Turn the proxy off by hand.
   - **Windows:** open **Settings → Network & internet → Proxy**. Under **Manual proxy setup**, turn off **Use a proxy server**. On Windows 11, first press the button next to it and finish with **Save**.
   - **Mac:** open **System Settings → Network**, choose your connection, then **Details → Proxies**. Turn off **Web proxy (HTTP)** and **Secure web proxy (HTTPS)** and press **OK**.

## Ask people

1. Turn on **Advanced mode**, open **How it works** and press **Report a problem**.
2. Describe what you did and press **Copy report**.
3. Post it in the [project discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions). You can write in any language. You need a free GitHub account, and that site is in English.

Everyone can read it, so never post your links, passwords or server addresses.

## If it did not work

- **The system does not let you open the app.** See [how to open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Too few proxies.** See [Find free proxies that work](find-free-proxies.md).
- **The app on the phone does not work.** See [Android](phone-android.md#if-it-did-not-work) or [iPhone](phone-iphone.md#if-it-did-not-work).

Something does not work? Ask an AI or [write to the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
