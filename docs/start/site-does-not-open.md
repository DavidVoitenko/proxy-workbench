---
layout: guide
lang: en
title: "A site or messenger does not open"
description: "Type the address, find out what gets in the way and get one button that can help."
entrance: open
order: 1
---

# A site or messenger does not open

[Русский](site-does-not-open.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need a version newer than 3.3.3.** The number is at the bottom of the app page. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, these buttons are not in the app yet.
<!-- {% endcomment %} -->

Type the address. The app finds out what gets in the way and offers one button that can help. This page is for a computer. On a phone, start with [Android](phone-android.md) or [iPhone](phone-iphone.md).

**The button you need: Find out**

## What to do

1. Open Proxy Workbench. It appears as a page in your browser. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
2. On the left, choose **Open internet**. The first time, the app asks what you would like to do: click **Open blocked sites**.
3. Click **Why does this site not open?** A box for the address appears.
4. In **Site address**, type the site, for example `example.org`. For a messenger, type its website: `whatsapp.com`, `signal.org` or `discord.com`. Telegram has [its own button](telegram.md).
5. Click **Find out**. After a short wait you see the reason in plain words and a green button under it.
6. Click that green button and follow the message next to it.
7. Reload the page of the site.

<!-- screenshot: ../assets/screenshots/open/why-result.png | alt: The reason why a site does not open and a green button that can help -->

## Which button you may see

- **Open a site without a server.** The app looks for a free way around the block. When it says that the way is on, click **Use for the browser and most programs**.
- **Add a key.** This site opens only through a server in another country. [I have a key](i-have-a-key.md) · [I have no key](no-key.md)
- **Open through the connection.** You already have a key, and the app will use it.
- **Change IP address.** The network is fine. The site itself refuses you.

## If it did not work

- **“The site opens from here.”** Your network does not block it. Reload the page or turn off browser extensions.
- **The website opens, but the messenger does not.** A messenger also uses other addresses. [Connect with a key](i-have-a-key.md).
- **“This is a guess.”** Some checks got no answer. Wait a minute and click **Find out** again.
- **Only banks and state services open.** Read [Only a few allowed sites open](allowed-sites-only.md).
- **There is no “Open internet” on the left.** It exists only in versions newer than 3.3.3. Your number is at the bottom of the app page. New versions appear in the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases).
- **Something else.** Read [It does not work: what now](it-does-not-work.md).

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
