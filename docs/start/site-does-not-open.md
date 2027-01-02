---
layout: guide
lang: en
title: "A site or messenger does not open"
description: "Type the address, find out what gets in the way and get one button that can help."
entrance: both
order: 2
---

# A site or messenger does not open

[Русский](site-does-not-open.ru.md)

Type the address. The app finds out what gets in the way and offers one button that can help.

**The button you need: Find out why a site does not open**

## What to do

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). On an Android phone, open [Workbench VPN](phone-android.md), tap **More**, then **A site does not open?** Type the site and tap **Check**: the app says what to do.
2. Press **All ways and settings**, then **Find out why a site does not open**.
3. Type the site, for example `example.org`. For a messenger, type its website: `whatsapp.com`, `signal.org` or `discord.com`. Telegram has [its own button](telegram.md).
4. Press **Find out**. After a short wait you see the reason in plain words, for example **Your network blocks this site**.
5. Press the large green button under it, for example **Open through a server**.
6. Reload the page of the site.

<img src="../assets/screenshots/open/why-result.webp" alt="The reason why a site does not open and a green button that can help" width="440">

## Which button you may see

- **Open through a server.** The site is blocked here. The app connects and opens it.
- **Open a site without a server**, under **Other ways**. The app looks for a free way around the block, without a server in between. The site then sees your own address.
- **Change IP address**, or **Ways without my own server** if you have none. The network is fine. The site itself refuses you, and another address may help.

**One thing to know.** On a computer, to check a site the app asks it directly, so your network sees this question like any other visit (if your address is set to stay hidden, the app asks you first). On Android, if your server already carries that site, the check goes through it; otherwise the phone asks directly and confirms first if your address should stay hidden or a server is connected.

## If it did not work

- **“The site opens from here.”** Your network does not block it. Reload the page or turn off browser extensions.
- **The website opens, but the messenger does not.** A messenger also uses other addresses. Press [**Connect**](connect.md).
- **“This is a guess.”** Some checks got no answer. Wait a minute and press **Find out** again.
- **Only a few sites open, such as banks.** Read [Only approved sites open](allowed-sites-only.md).
- **An AI service refuses you.** See [ChatGPT and other AI services](ai-services.md).
- **Something else.** Read [It does not work: what now](it-does-not-work.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
