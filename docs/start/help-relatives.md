---
layout: guide
lang: en
title: "Share your internet with someone close"
description: "You live where sites open freely. Let a relative go online through your computer."
entrance: expert
order: 33
---

# Share your internet with someone close

[Русский](help-relatives.ru.md)

For experienced people. You live where sites open freely, and somebody close to you does not. They go online through your home computer while it is on, the app is running and sharing is switched on. It is free. The app checks at the start whether your provider lets others reach your computer. If not, you and your guest can still find each other [through a meeting point](../vpn/access-for-others.md#share-without-an-open-port).

> **Everything your guest does online will look as if you did it.** Your provider sees which sites the guest opens. Share only with people you trust, and check that your provider allows it.

**The button you need: Start sharing**

## What to do

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **All ways and settings**, then **Share internet with someone close** under **With other people**. The button is also inside **Share the app**.
3. Look at the three numbers: 2000 MB per day, 30 days, one person. You can leave them as they are.
4. Press **See what will change**. The app shows which ports it will open on this computer.
5. Tick **I trust these people and understand the risk** and press **Start sharing**.
6. Windows or macOS asks whether to allow incoming connections. Agree.
7. Press **Copy invitation** and send it to this person only, by something that surely works there, for example email.

<img src="../assets/screenshots/open/help-sharing.webp" alt="Sharing is on, with the buttons Copy invitation and Stop sharing" width="440">

Never post the invitation in a group chat: anyone who has it can use your internet. Do not let your computer sleep. To end it, press **Stop sharing**.

## What the other person does

1. Choose **Internet** on the left and press **All ways and settings**, then **For experienced people** and **Internet from somebody close**.
2. Paste the whole invitation and press **Add**.
3. Go back to the first page and press **Connect**.

On an Android phone, tap **More**, then **My own server or proxy**, and paste it there. On an iPhone, take the [third way](phone-iphone.md#3-with-my-own-proxy). They do not have the app and cannot download it? [Pass it on without internet](without-internet.md).

## If it did not work

- **“Your provider does not let others connect to this computer.”** Many providers put several homes behind one address. Try to [share without an open port](../vpn/access-for-others.md#share-without-an-open-port), or rent [your own server](own-server.md) and send them a link to it.
- **It worked and then stopped.** Did your computer or the app restart? Open the same place, press **See what will change**, tick the box and press **Start sharing** again. The old invitation usually stays valid. If that does not help, the internet address of your home has probably changed: press **Copy invitation** and send it again.
- **It is slow.** Every page passes through your connection twice, in and out.
- **You both live where sites are blocked.** Sharing will not help. If you have a server that works, [pass it on](without-internet.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
