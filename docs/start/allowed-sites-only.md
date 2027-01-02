---
layout: guide
lang: en
title: "Only approved sites open"
description: "Find out whether your network lets only some sites through, and what you can still try."
entrance: both
order: 3
---

# Only approved sites open

[Русский](allowed-sites-only.ru.md)

Some networks open only sites from an approved list, for example banks, government sites and a few large companies of your country. Everything else stays silent, and so do ordinary servers. This happens most often in mobile networks.

**Nobody can promise a way out of such a network, and neither can this app.** It depends on the operator and the region and can change within a day.

When everything but a few sites is closed for you, nobody gets out.

**The button you need: Check whether only allowed sites open here**

## On an Android phone

Our app [Workbench VPN](phone-android.md) checks the network of the phone itself. You need no computer.

1. Turn off Wi-Fi and any other VPN: now the phone uses the mobile internet.
2. Open the app and tap **More**, then **Closed networks**.
3. Tap **Check now**.
4. Read the answer. It stays on the main page as well.
   - **“Ordinary network.”** Tap **Home** and **Connect**: the button is enough.
   - **“Only approved sites open here.”** Go on with step 5.
   - **No clear answer.** Test by hand: if your bank opens, but `wikipedia.org` and `github.com` do not, go on with step 5.
5. Connect to another network, for example home Wi-Fi, and tap **Connect**.
6. No other network? Tap **Connect** right here. The app tries the servers it saved in advance.

**Prepare in advance.** The same page shows how many servers are in the reserve and when it was renewed. The button **Get ready** collects it at once: do this in an ordinary network. The app also renews it by itself: allow free servers once (**Allow** when tapping **Get ready**, or **Got it, connect** on first connect) and open the app now and then on Wi-Fi. While the app is on screen or its VPN is running, it renews its reserve of up to 100 live servers once a day on Wi-Fi, if there are lists for such a network (on mobile data, it checks up to 60 servers at most once every three days, outside roaming).

## On a computer

1. On the phone, turn off Wi-Fi and any VPN, then turn on the hotspot (on an iPhone, **Personal Hotspot**). Connect the computer to it: now it uses the mobile internet.
2. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Press **All ways and settings**, then **Find out why a site does not open**.
4. Press **Check whether only allowed sites open here** and read the answer.
   - **“Other sites open too. This network has no allowed list.”** [One button](connect.md) is enough.
   - **“Only sites from an allowed list open on this network now.”** Go on with step 5.
   - **No clear answer.** So far the app knows the approved sites of three countries. Elsewhere, test by hand: if your bank opens, but `wikipedia.org` and `github.com` do not, go on with step 5.
5. Connect to another network, for example home Wi-Fi, and press **Connect**. Home internet often has no such list.
6. No other network? Press **Connect** right here. The app tries the servers it saved in advance.

<img src="../assets/screenshots/open/allowed-check.webp" alt="The answer to the check for a list of allowed sites" width="440">

An iPhone and no computer at hand? If your bank opens on the phone, but `wikipedia.org` and `github.com` do not, it looks like such a list.

## Prepare while the internet is still open

In such a network nothing can be downloaded any more, so the app on the computer saves servers beforehand.

1. Press **Connect** once and allow free servers with **Got it, connect**.
2. Let the app run now and then. Once a day it renews its reserve of up to 200 live servers and keeps it on your computer.
3. Give the reserve to someone close as well: [pass the app on without internet](without-internet.md).

While the network is open, nobody can say which of these servers will get through once it closes. Some do, sometimes none.

## The last way: your own entry server

You rent two servers, one abroad and one inside the country. It costs money, and every address that does not get through costs money too. The hosting company inside the country knows who rents the server and may have to tell the authorities. The rules differ from country to country: find out yours first. [How it works](own-entry-server.md)

## If it did not work

- **The check gives no clear answer.** In most countries that is usual so far: test by hand as described above. Otherwise wait a few minutes and try again, the limits come and go.
- **It worked yesterday.** The list changes. Try the other network once more.
- **You only need to call or write.** Ordinary phone calls and SMS do not need the internet.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
