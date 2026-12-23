---
layout: guide
lang: en
title: "It does not work: what now"
description: "Find the message the app shows you and see what to press."
entrance: both
order: 16
---

# It does not work: what now

[Русский](it-does-not-work.ru.md)

Start with the big line at the top of **Open internet**. It says what is going on. There is no **Open internet** on the left? That section exists only in versions newer than 3.3.3. Your number is at the bottom of the app page.

**The button you need: Check all**

## What the line says

| You see | What to do |
| --- | --- |
| **Not connected** | Click the large green button. |
| **Connecting…** for several minutes | Click the large button to stop. Then go to the steps below. |
| **Connected. You can open sites** | Reload the page of the site. Still closed? Go to step 3. |
| **Connection lost. Reconnecting…** | Wait a minute. The app is choosing another key. |
| **Internet is paused** | The keys do not answer, and the box **Stay offline if the connection drops** is ticked. Click **Disconnect** to get the internet back. It then works without a key: your provider sees again which sites you open. |
| **Could not get the state** | Restart the app: find its icon near the clock (on a Mac, at the top of the screen), choose **Quit** and open the app again. |

## What to do

1. Click **Keys and settings**, then **My keys** and **Check all**. A key that works shows a number, for example **84 ms**.
2. All of them say **Does not work**? Ask for a new key or choose [a way without one](no-key.md).
3. Click **Why does this site not open?**, type the address and click **Find out**. You see the reason and a button that can help.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: The list of keys after a check, with times and the mark Does not work -->

## The internet is gone completely

Take a photo of this part now: without the internet you cannot open it.

1. Start Proxy Workbench. If you see **Restore the settings**, click it. If not, click **Disconnect**.
2. The app does not start? Turn the proxy off by hand.
   - **Windows:** open **Settings → Network & internet → Proxy**. Under **Manual proxy setup**, turn off **Use a proxy server**. On Windows 11, first click the button next to it and finish with **Save**.
   - **Mac:** open **System Settings → Network**, choose your connection, then **Details → Proxies**. Turn off **Web proxy (HTTP)** and **Secure web proxy (HTTPS)** and click **OK**.

## If it did not work

- **The system does not let you open the app.** See [how to open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
- **Too few proxies.** See [Find free proxies that work](find-free-proxies.md).
- **You want to ask people.** Turn on **Advanced mode**, open **How it works** and click **Report a problem**. Describe what you did, click **Copy report** and post it in the [project discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions). You need a free GitHub account, and that site is in English. You can write in English or Russian. Everyone can read it, so never post your keys, passwords or server addresses.

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
