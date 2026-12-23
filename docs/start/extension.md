---
layout: guide
lang: en
title: "Browser extension with one button"
description: "Load the extension in Chrome, Edge, Brave, Opera or Firefox to route only this browser through checked free proxies, your own proxy or the local gateway."
entrance: open
order: 3.5
---

# Browser extension with one button

[Русский](extension.ru.md)

The extension is for a computer where nothing can be installed. It changes the address for this browser only and needs no administrator rights.

**The button you need: Connect**

## Build the archive

Build the reproducible ZIP files from source:

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

This creates archives for Chrome and Firefox in `dist/extension`, `.sha256` sidecars, and unpacked folders `chrome` and `firefox`. Verify the checksum before loading.

## Install in Chrome, Edge, Brave and Opera

1. Unzip `proxy-workbench-extension-chrome-*.zip` into a folder (or use `dist/extension/chrome`).
2. Open the extensions page: `chrome://extensions`, `edge://extensions`, `brave://extensions` or `opera://extensions`.
3. Turn on **Developer mode**.
4. Click **Load unpacked** and select the folder containing `manifest.json`.
5. Pin Proxy Workbench to the toolbar.

## Install in Firefox

1. Unzip `proxy-workbench-extension-firefox-*.zip` into a folder (or use `dist/extension/firefox`).
2. Open `about:debugging#/runtime/this-firefox`.
3. Click **Load Temporary Add-on** and choose `manifest.json` from that folder.

Until the extension is published in the stores, Firefox forgets temporary add-ons after every restart. Load `manifest.json` again after reopening Firefox.

## How to use it

1. Click the extension icon and pick a source:
   - **Free checked**: HTTP and SOCKS5 proxies checked every three hours by GitHub Actions for this project, with mirror fallbacks.
   - **My proxy**: host, port, and optional login and password. For a proxy with a login, click **Allow proxy login**.
   - **Gateway**: Proxy Workbench running on this computer (`127.0.0.1:8899` by default).
2. For free proxies, choose **Country** (starts at **Fastest**) and click **Connect**.
3. Before the first free proxy, the extension shows a warning. Read it and click **Got it, connect**.
4. The extension checks candidates in order, up to 12 addresses with a 6 s limit each, and shows progress: **Checking proxy 3 of 12**.
5. When the badge shows **ON**, open your site. When you finish, click **Disconnect**.

## Which sites go through the proxy

Open **Settings** inside the popup:

- **All sites** or **Listed sites only** (with quick buttons for YouTube, Instagram, X, ChatGPT, Discord, Spotify, plus a box for your own domains).
- **Bypass proxy**: domains such as banks that must go directly. `localhost` and private IP ranges always go directly.

## What to know

- **This browser only.** It does not change the whole computer and is not a system VPN. Other programs go directly.
- **Strangers' servers.** Free proxies belong to strangers. The owner sees which sites you open. Do not enter passwords or open your bank through them.
- **HTTPS only.** Only `https://` and `wss://` go through a free proxy. Plain `http://` pages are stopped instead of sent in the clear.
- **WebRTC.** While connected, the extension sets `webRTCIPHandlingPolicy` to `disable_non_proxied_udp` when the browser allows it. If a browser policy blocks this setting, WebRTC can still show your real address.
- **Country labels.** Plain `proxies.txt` has no country tag per line. When metadata lists only per-country counts, the extension says so honestly.
- **Nothing collected.** Nothing is collected or sent anywhere. Settings stay inside this browser.

## If it did not work

- **No working proxy found.** The extension tried up to 12 addresses and turned the proxy off. Try another country, click **Refresh list**, or try again later.
- **Could not load the proxy list from GitHub or its mirrors.** This network blocks GitHub and its mirrors. Use **My proxy** or **Gateway**.
- **A proxy died while in use.** For free proxies, the extension tries the next candidate and updates the badge (`...` while searching, `ON` when connected, `X` on failure). Your own proxy and the local gateway never fall back to a stranger's server.
- **Your bank or a local site fails.** Add its domain to **Bypass proxy** and click **Save**.
- **Your own proxy with a password fails.** Check the login and password and click **Allow proxy login**.
- **You need a VPN for the whole computer.** Use the desktop Proxy Workbench app: [Open blocked sites with one button](connect.md).

Something does not work? Ask an AI or [write to the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
