---
layout: guide
lang: en
title: "Share your internet with someone close"
description: "You live where sites open freely. Let a relative go online through your computer."
entrance: open
order: 7
---

# Share your internet with someone close

[Русский](help-relatives.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need a version newer than 3.3.3.** The number is at the bottom of the app page. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, these buttons are not in the app yet.
<!-- {% endcomment %} -->

You live where sites open freely, and a relative does not. The relative goes online through your home computer while it is on. It is free. It works only if your provider lets others reach your computer: the app checks that when you start.

> **Everything your guest does online will look as if you did it.** Your provider sees which sites the guest opens. Share only with people you trust, and check that your provider allows it.

**The button you need: Start sharing**

## What to do

1. On your computer, open Proxy Workbench and choose **Open internet** on the left. The first time, click **Open blocked sites**. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
2. Click **Phone and other people**, then **Help someone close: share your internet**. You see a warning and three numbers: 2000 MB per day, 30 days, one person. You can leave them as they are.
3. Click **See what will change**. The app shows which ports it will open on this computer.
4. Tick **I trust these people and understand the risk**.
5. Click **Start sharing**. If Windows or macOS asks whether to allow incoming connections, agree.
6. Click **Copy invitation**. Send it to this person only, by something that surely works there, for example email. Never post it in a group chat: anyone who has it can use your internet.

<!-- screenshot: ../assets/screenshots/open/help-sharing.png | alt: Sharing is on, with the buttons Copy invitation and Stop sharing -->

## What your relative does

1. In **Open internet**, click **Ways without your own key**, then **An invitation from someone close**.
2. Paste the whole invitation, click **Add** and then **Connect**.

On a phone, the invitation is an ordinary key: see [Android](phone-android.md) or [iPhone](phone-iphone.md). Does the relative not have the app and cannot download it? [Pass it on without the internet](without-internet.md).

Do not let your computer sleep. To end it, click **Stop sharing**.

## If it did not work

- **“Your provider does not let others connect to this computer.”** Many providers put several homes behind one address. Rent [your own server](own-server.md) and send your relative a key to it.
- **It worked and then stopped.** The internet address of your home has probably changed. Click **Copy invitation** next to the name of the guest and send it again.
- **It is slow.** Every page passes through your connection twice, in and out.
- **You both live where sites are blocked.** Sharing will not help. If you have a key that works, [pass it on](without-internet.md).

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
