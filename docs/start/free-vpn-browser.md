---
layout: guide
lang: en
title: "Free VPN extension for Chrome, Edge and Firefox"
description: "Load the open-source browser extension without installing desktop software or needing admin rights in Chrome, Edge, Brave, Opera or Firefox."
entrance: open
order: 66
---

# Free VPN extension for Chrome, Edge and Firefox

[Русский](free-vpn-browser.ru.md)

The Proxy Workbench browser extension routes only this browser through checked free proxies, your own proxy or the local gateway. It is free, open source, requires no account and works without installing desktop software or administrator rights.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.html">Download Proxy Workbench</a></p>

## How to load the browser extension

1. Download the ZIP archive for your browser from the [extension guide](extension.md#download-the-archive) (Chrome/Edge/Brave/Opera/Vivaldi/Yandex, or Firefox 109+) and unpack it into a folder you will keep (do not delete or move this folder, because the browser reads the extension from it).
2. **Chrome, Edge, Brave, Opera:** open `chrome://extensions` (or `edge://extensions`, `brave://extensions`, `opera://extensions`), turn on **Developer mode**, click **Load unpacked** and choose the folder with `manifest.json`.
3. **Firefox:** open `about:debugging#/runtime/this-firefox`, click **Load Temporary Add-on** and pick `manifest.json` (Firefox removes temporary add-ons when closed, so reload after restart).
4. Click the extension icon. **Free checked** is selected by default (or switch to **My proxy** / **Gateway**). For free proxies, leave **Fastest** or click **Refresh list** to pick a **Country**, then press **Connect**.
5. The first time you use free proxies, read the warning and click **Got it, connect**. Wait until the badge shows **ON**, and press **Disconnect** when finished.

Free proxies belong to strangers and carry `https://` and `wss://` only (plain `http://` is blocked on selected sites). Never enter passwords or open banking through them ([How safe is it?](is-it-safe.md)). You can also choose **Only this site**, **Only this tab** (Firefox), **Limit WebRTC while connected**, and under **Settings** — **Listed sites only** and **Bypass proxy** ([full guide](extension.md)).

## Does the browser extension protect other programs on my computer?

No. A browser extension is a proxy for that one browser only, not a whole-device VPN. Other browsers and desktop apps go directly. For the whole computer, install the desktop app ([Connect guide](connect.md), [Entire computer](whole-computer.md)).

## Why is it not in the Chrome Web Store or Firefox Add-ons yet?

The extension is not published in browser stores yet, so you load it manually from the official ZIP archive. Updates do not arrive automatically: download the new archive, replace the files in the same folder and reload the extension card.

## What about Safari on a Mac?

Neither archive works in Safari because Safari requires a separate native extension and Apple signing. Install the Mac desktop app instead; Safari uses its system proxy automatically ([Safari on Mac guide](safari-mac.md)).

## If it did not work

- **Developer mode cannot be turned on.** A company or school policy blocks manual extensions on this browser.
- **No working proxy found (up to 12 tries).** Pick another country, click **Refresh list**, or try again later.
- **Your bank or a local site fails.** Open **Settings**, add its domain to **Bypass proxy**, click **Save**, and reconnect.
- **GitHub and mirrors are blocked.** Use **My proxy** or the local **Gateway** mode instead.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
