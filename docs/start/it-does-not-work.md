---
layout: guide
lang: en
title: "It does not work: what now"
description: "Find the message the app shows you and see what to press."
entrance: both
order: 1
---

# It does not work: what now

[Русский](it-does-not-work.ru.md)

**iPhone / iPad**. Check the selected profile and the VPN switch in sing-box. If the shortcut fails, start VPN there. Refresh the server list, try another country and check again. [How the controls work](iphone-auto-switch.md) · [Without apps or the App Store](iphone-built-in-vpn.md)

On a computer, choose **Internet** on the left and look at the big line: it says what is going on. On an Android phone, begin with [Is everything all right](#is-everything-all-right). There is no **Internet** on the left? Download version 4.0.0 or later from the [download page](https://proxyworkbench.com/download.html).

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
3. All of them say **Does not work**? Ask the seller for another proxy. Or remove them, go back to **Internet** and press **Connect**: the app looks for free servers.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: The list of servers after a check, with times and the mark Does not work -->

## The internet is gone completely

Take a photo of this part now: without the internet you cannot open it.

1. Start Proxy Workbench and choose **Internet**. Does it say that the network settings of the computer are not back? Press **Details**, then **Restore the settings**. If the large button says **Disconnect**, press it.
2. The app does not start? Turn the proxy off by hand.
   - **Windows:** open **Settings → Network & internet → Proxy** and find **Manual proxy setup**. On Windows 11, press the button beside **Use a proxy server**, turn the switch off and press **Save**. On Windows 10, turn off **Use a proxy server**.
   - **Mac:** open **System Settings → Network**, choose your connection, then **Details → Proxies**. Turn off **Web proxy (HTTP)** and **Secure web proxy (HTTPS)** and press **OK**.

## Is everything all right

In the Android app, open **More**, then **Help**, and tap the first row **Is everything all right**. The same row also appears after a failed connection under **Other ways**.

1. Tap **Check**.
2. Wait a few seconds. The app checks the internet, the settings of the phone, the lists of servers and the VPN, and says what to repair first.
3. Each row shows a status and, where the app can help, one button. At the bottom is one short line saying what to do first.
4. If you want to write to the project, tap **Copy report**. The text has no addresses, names of networks, sites or apps.

When you keep your address hidden or use double protection, the direct network check is skipped unless you agree to it.

## Ask people

1. On a computer, press **It did not work? Write to us** on the error card, in the connection check or in **How it works**. On an Android phone, tap **It did not work? Write to us** on the **Couldn’t connect yet** card or in **More**.
2. Write what you wanted to open and what happened. Leave out passwords, keys and private addresses. Read the ready text below your note.
3. Choose **Copy and open Telegram** (no GitHub account needed) or **Copy and open GitHub**, then paste the text into the chat or a new discussion. If both are blocked right now, choose **Only copy** and send it later. Nothing is sent by the app itself.

## If it did not work

- **The system does not let you open the app.** See [how to open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Connected, but nothing opens.** [Five reasons in order](connected-but-nothing-opens.md).
- **Another VPN gets in the way.** [Turn it off or remove it](turn-off-vpn.md).
- **Charged for a VPN?** [How to cancel](cancel-vpn-subscription.md).
- **Too few proxies.** See [Find free proxies that work](find-free-proxies.md).
- **The app on the phone does not work.** See [Android](phone-android.md#if-it-did-not-work) or [iPhone](phone-iphone.md#if-it-did-not-work).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
