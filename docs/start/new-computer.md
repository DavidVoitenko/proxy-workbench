---
layout: guide
lang: en
title: "Move to a new computer"
description: "One file with a password takes your servers, proxies and settings along."
entrance: both
order: 4
---

# Move to a new computer

[Русский](new-computer.ru.md)

One file with a password takes your servers, subscriptions, proxies, settings and lists of sites along. The new computer will be set up like the old one. A protection that is already on there, such as **Always hide my address**, stays on.

**The button you need: Move to another computer**

## What to do

1. On the old computer, open Proxy Workbench and choose **Internet** on the left. Press **All ways and settings**, then **Move to another computer**.
2. Press **Make the file** and write the password down. The browser saves the file to the Downloads folder.
3. Bring the file to the new computer, for example on a USB stick.
4. On the new computer, [download Proxy Workbench](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download) if it is not installed yet. Open the same page (**Internet → All ways and settings → Move to another computer**) and press **Open a file from the old computer**. Choose the file, type the password and press **Check the file**.
5. Press **Yes, move everything**, then **Connect**. Delete the file from the stick.

**What stays behind.** Results of checks, access keys to hosting companies, invitations for people close to you, device codes for exiting through your home, Tor and other additional programs, and the file with an SSH key. Public servers are not copied either: the new computer finds fresh ones. If “My proxies” is locked with a password, unlock it first and make the file again. The page names the items that stay behind on your computer.

**One thing to know.** The file opens your servers. Never send it together with its password.

## If it did not work

- **There is no such button.** The app on the old computer is older. [Let it update](../program/auto-update.md), then look again.
- **The password is lost.** Make a new file on the old computer. It gets a new password.
- **The old computer no longer starts.** You can still reach its disk? Then copy [the folder with the data](../program/storage.md#move-to-another-computer).
- **You want to take the results of checks along too.** Copy the whole folder: [how to do it](../program/storage.md#move-to-another-computer).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
