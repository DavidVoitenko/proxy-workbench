---
layout: guide
lang: en
title: "I have no key and no server"
description: "Open a blocked site for free, without a key, a server or an account."
entrance: open
order: 3
---

# I have no key and no server

[Русский](no-key.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need a version newer than 3.3.3.** The number is at the bottom of the app page. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, these buttons are not in the app yet.
<!-- {% endcomment %} -->

The app tries to open the site by itself, without a key and without anybody's server. It is free. It helps with some blocks and not with others, so you have to try.

**The button you need: Find a way**

## What to do

1. Open Proxy Workbench and choose **Open internet** on the left. The first time, click **Open blocked sites**. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
2. Click **I have no key**. A list of ways opens.
3. Click **Open a site without a server** and type the address of the site.
4. Click **Find a way**. The app tries several ways one after another. If one works, you see a message that starts with **On.** It contains numbers: you do not need them.
5. Under the message, click **Use for the browser and most programs**. The first time, the app fetches a missing part of its own, about 20 MB.
6. Wait for the words **Connected. You can open sites**, then open the site.

<!-- screenshot: ../assets/screenshots/open/no-key-found.png | alt: A way for the site is found, with the button Use for the browser and most programs -->

Need one more site? Repeat steps 3 to 5 for it. All other sites open directly, as before. When you finish, click **Disconnect**.

**What it does not hide.** Sites still see your IP address, and your provider sees where you go. An IP address is the number of your connection. It shows the provider and roughly the city, not your street.

*For the curious:* many blocks recognize a site by its name. The app sends the name in pieces, and some filters miss it.

## If it did not work

**“No way worked for this site”** means that you need somebody's server. Try these one by one.

- **Tor.** Free, private and slow. You need Tor Browser from [torproject.org](https://www.torproject.org/). Is that site blocked? Send the word `windows` or `osx` to gettor@torproject.org, and Tor's own robot replies with links. Then come back, open **Tor** in the same list and click **Turn on**. When it says that Tor is on, click the large **Connect** button at the top. Your provider may notice that you use Tor, but not which sites you open.
- **Free Cloudflare WARP key.** It is under **More** at the bottom of the page. Read the terms, tick the box, click **Get a key**, then **Connect**. Networks that block VPNs often block it too.
- **A friend or relative abroad.** They can [share their internet with you](help-relatives.md).
- **[Your own server](own-server.md).** It costs money, but nobody else uses it.
- **Public servers.** The last choice, because strangers run them. The owner sees which sites you open. Never enter passwords or open your bank through them.

If only banks and state services open, read [Only a few allowed sites open](allowed-sites-only.md).

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
