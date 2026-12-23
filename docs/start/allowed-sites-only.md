---
layout: guide
lang: en
title: "Only approved sites open"
description: "Find out whether your network lets only some sites through, and what you can still try."
entrance: open
order: 10
---

# Only approved sites open

[Русский](allowed-sites-only.ru.md)

Some networks open only sites from an approved list, for example banks, government sites and a few large companies of your country. Everything else stays silent, and so do ordinary servers. This happens most often in mobile networks.

**Nobody can promise a way out of such a network, and neither can this app.** It depends on the operator and the region and can change within a day.

In our laboratory, not in a real network, the phone got out of such a network in about 12 seconds, as long as its reserve held a living server at an approved address. When everything but a few sites is closed for you, nobody gets out. [How we test this](https://github.com/DavidVoitenko/proxy-workbench/blob/main/packaging/closed_networks/README.md)

**The button you need: Check whether only allowed sites open here**

## On an Android phone

Our app [Workbench VPN](phone-android.md) checks the network of the phone itself. You need no computer.

1. Turn off Wi-Fi and any other VPN: now the phone uses the mobile internet.
2. Open the app and tap **More**, then **Help** and **A site does not open?**
3. Open **More details** and tap **Check whether only allowed sites open here**.
4. Read the answer.
   - **“This network has no allowed list.”** Tap **Home** and **Connect**: the button is enough.
   - **“Only approved sites open in this network now.”** Go on with step 5.
   - **No clear answer.** Test by hand: if your bank opens, but `wikipedia.org` and `github.com` do not, go on with step 5.
5. Connect to another network, for example home Wi-Fi, and tap **Connect**.
6. No other network? Tap **Connect** right here. The app tries the servers it saved in advance.

**Prepare in advance.** Allow free servers once with **Got it, connect** and open the app now and then on Wi-Fi. Once a day it renews its reserve of up to 100 live servers, if there are lists for such a network.

## On a computer

1. On the phone, turn off Wi-Fi and any VPN, then turn on the hotspot (on an iPhone, **Personal Hotspot**). Connect the computer to it: now it uses the mobile internet.
2. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
3. Press **A site does not open?**
4. Press **Check whether only allowed sites open here** and read the answer.
   - **“This network has no allowed list.”** [One button](connect.md) is enough.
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
