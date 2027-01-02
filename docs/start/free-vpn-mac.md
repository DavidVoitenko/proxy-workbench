---
layout: guide
lang: en
title: "Free VPN for Mac without registration"
description: "Use Proxy Workbench on macOS (Apple Silicon and Intel) with no account or ads, including Safari and whole-Mac mode."
entrance: open
order: 62
---

# Free VPN for Mac without registration

[Русский](free-vpn-mac.ru.md)

Proxy Workbench is a free, open-source VPN for macOS (Apple Silicon and Intel) with no account, no ads and no registration. By default it sets the macOS system proxy so Safari and other browsers work right away, and restores your settings when you disconnect.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.html">Download Proxy Workbench</a></p>

## How to connect on a Mac

1. Download the `.dmg` file for your Mac from the [download page](https://proxyworkbench.com/download.html) and check its SHA-256 checksum first. (Or run `curl -fsSL https://proxyworkbench.com/install.sh | sh` in Terminal: the script downloads the `.zip` archive, checks its SHA-256 checksum itself, and installs the app into `~/Applications`.)
2. If you downloaded the `.dmg`, open it and drag Proxy Workbench into **Applications**.
3. Start the app. If macOS says it could not verify the app, click **Done**, open **System Settings → Privacy & Security → Security** and click **Open Anyway** ([details](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Choose **Internet** on the left and press **Connect**. Confirm your macOS administrator password if the system asks to change proxy settings.
5. Wait for **You are connected** or **On, without a server**. Disconnect from the app or from the menu bar icon next to the clock.

Free servers are run by strangers: do not open online banking, passwords or work documents through them ([How safe is it?](is-it-safe.md)). For programs that ignore the system proxy, turn on [**Entire computer**](whole-computer.md).

## Why does macOS say it could not verify the app?

The Mac build does not have a paid Apple Developer signature yet, so Gatekeeper warns even for genuine files. That message does not mean malware was found. Verify the SHA-256 checksum on the download page before using **Open Anyway**.

## Does it work with Safari?

Yes. In the default **Browser and most programs** mode, Proxy Workbench updates the macOS HTTP and HTTPS proxy settings, so Safari uses the connection without any browser extension ([Safari on Mac guide](safari-mac.md)).

## Can I pick individual apps to go through the VPN on a Mac?

It depends on your macOS version. If your Mac does not tell the app which program opened a connection (for example, on macOS 27), **Choose a program** is hidden and the **Programs** section asks you to list sites instead. Use **Everything except** or **Only sites from my list** under **Choose which sites go through the connection** ([details](whole-computer.md#only-some-sites)).

## If it did not work

- **Safari still shows your old country.** Pause iCloud Private Relay in macOS settings or turn on [**Entire computer**](whole-computer.md) ([Safari guide](safari-mac.md)).
- **The Open Anyway button is missing.** Launch the app once first so macOS records the attempt; the button appears for about an hour.
- **There is no Done button.** You have macOS 14 or earlier. Click **Cancel**, hold Control and click the app in **Applications**, choose **Open** and then **Open** again.
- **Another VPN is active.** Disconnect the other VPN first, or see [Connected, but nothing opens](connected-but-nothing-opens.md).
- **No internet after a crash.** Reopen Proxy Workbench to restore proxy settings, or follow [Fix internet after a VPN](fix-internet.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
