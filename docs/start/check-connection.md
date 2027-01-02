---
layout: guide
lang: en
title: "Check the speed and the address"
description: "One button shows how fast the server is, how sites see its address and whether anything goes past the VPN."
entrance: open
order: 13
---

# Check the speed and the address

[Русский](check-connection.ru.md)

You are connected and want to know whether the server is any good? One button answers three questions: is it fast, do sites like its address, and does anything go past the VPN.

**The buttons you need: Speed and cleanliness** and **What opens and what is wrong with a site**

## Check the connection in this browser

Open [Check VPN](https://proxyworkbench.com/vpn-check.html). **Run deeper check** is optional. It checks DNS via bash.ws, WebRTC via Cloudflare STUN and your visible address via Cloudflare. Those services see the address used for the test. Close the page to finish. A browser result cannot confirm how another app connects.

On the computer, **Country checked** means the app checked the address seen by sites. **Country by the list** and **Country by the name or address** are hints. Look at the time of the check. **Not checked yet** means there is no measurement.

## On a computer

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). Press **Connect**.
2. Press **Speed and cleanliness**. Three cards fill one after the other, usually within half a minute.
3. A card is bad? Press **Another server** in it. The app moves to the next one and checks again.
4. Does one site not open, or is it slow? Press **What opens and what is wrong with a site** on the same page. It shows which sites open now, who is to blame and which server helps. [More](../vpn/site-fit.md).

<img src="../assets/screenshots/open/speed-check.webp" alt="Three cards: speed, clean address, leaks" width="440">

## On an Android phone

1. In [Workbench VPN](phone-android.md), wait for **Connected**, then tap **More** and **Speed and cleanliness**. The card with the traffic on the main page opens the same page.
2. Tap **Check**. It takes about half a minute and up to 25 MB. On mobile data the app asks first.
3. A bad result? Tap **Another server** to switch to another server at once (when only one server is available, the button is **Open countries**).

## What the words mean

- **Speed.** The best word is enough for 4K video, **Good** for HD video, **Slow** only for sites and messages.
- **Clean address.** Is the address of the server on black lists, and do sites take it for a VPN? With a free server they often do: ChatGPT and shops may then ask you to prove that you are not a robot. On black lists? Take another server.
- **Leaks.** Can sites see your own address past the VPN? **There is a leak**: connect again. It stays? Take another server.
- **Could not find out, not clear, not checked.** That is not a fault of the server: a service was silent, or two services disagree. Try again later.

**One thing to know.** A clean address does not make a stranger honest: no passwords and no bank through free servers. The app asks outside services about the address of the server. Which ones, says the page [Privacy](../privacy.md).

## If it did not work

- **Everything is slow, whatever server you take.** Disconnect and check once more. The app then measures your ordinary internet.
- **A site refuses you although the address is clean.** It may refuse every address of a data centre. [Your own proxy](own-proxy.md) with a home address helps more often.
- **Calls in the browser.** The check on the phone cannot see leaks inside a browser. The check on the computer looks only at the browser in which you open it.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
