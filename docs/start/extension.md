---
layout: guide
lang: en
title: "Browser extension with one button"
description: "Load the extension in Chrome, Edge, Brave, Opera or Firefox to route only this browser through checked free proxies, your own proxy or the local gateway."
entrance: open
order: 12
---

# Browser extension with one button

[Русский](extension.ru.md)

The extension is for a computer where nothing can be installed. It changes the address for this browser only and needs no administrator rights.

**The button you need: Connect**

## Download the archive

- For Chrome, Edge, Brave and Opera: [proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- For Firefox 109 or newer: [proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip)

The stores of the browsers do not have the extension yet, so you load it by hand. You need no Python and no other program. If the download does not start, take the same files [from GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## Install in Chrome, Edge, Brave and Opera

1. Unpack the archive into a folder that will stay in its place, for example in your documents. The browser reads the extension from there, so do not delete or move the folder.
2. Open the extensions page: `chrome://extensions`, `edge://extensions`, `brave://extensions` or `opera://extensions`.
3. Turn on **Developer mode**.
4. Click **Load unpacked** and select the folder containing `manifest.json`.
5. Pin Proxy Workbench to the toolbar.

A new version does not come by itself. Download the archive again, replace the files in the same folder and click the round arrow on the card of the extension.

### Other desktop browsers

| Browser | What you need |
| --- | --- |
| Edge | Chrome archive, developer mode at `edge://extensions`. |
| Opera | Chrome archive, `opera://extensions`. Check access to the sites you need. Built-in VPN or proxy tools can block proxy control. |
| Brave | Chrome archive, `brave://extensions`. Check which extension controls the proxy. |
| Yandex Browser | Try the Chrome archive at `browser://extensions` if loading a folder is available. |
| Vivaldi | Chrome archive, `vivaldi://extensions`. |
| Safari | Neither archive fits. Safari needs a separate build with a different way to control networking and Apple signing. |

Chrome variants need Manifest V3 and permission to control the proxy. Password login needs Chrome 108 or a compatible browser with `webRequestAuthProvider`. Keep browser and administrator protections in place if they prevent this.

## Install in Firefox

1. Unpack the archive into a folder.
2. Open `about:debugging#/runtime/this-firefox`.
3. Click **Load Temporary Add-on** and choose `manifest.json` from that folder.

Firefox keeps an add-on loaded this way only until you close the browser. After every start load `manifest.json` again. It stays like this until the extension is in the store.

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

**All sites** is the default. Localhost, private addresses and entries in **Bypass proxy** go directly. Domain rules include subdomains.

**When you select a site, list or tab, other traffic goes directly without this proxy’s protection.** Images and videos may use other domains. The connection check still uses the proxy. In Chrome this includes all HTTPS requests to `www.gstatic.com` because the browser hides the page path.

1. Open a regular web page and click the extension icon. Select **Only this site** to route the displayed domain in every tab. In Chrome, `activeTab` lets the extension read the current page address when you open the popup.
2. In Firefox, **Only this tab** follows navigation in that tab. Other tabs and requests without a tab ID go directly.
3. Review your choice, click **Connect** and reload the page. Click a selection again before connecting to cancel it. **Disconnect** restores the previous browser settings. Closing a selected tab also disconnects the proxy.
4. For a saved list, open **Settings → Listed sites only**. Pick **Video**, **AI**, **Social media** or individual services. Add your own domains one per line and click **Save**. Changes take effect on the next connection. To return to normal, select **All sites** and review the exceptions.

## Move rules from SwitchyOmega or ZeroOmega

1. In the old extension choose "Import/Export -> Make backup". Keep this file private.
2. In Proxy Workbench choose **Settings → Import rules** and select a `.bak` file (schema 2 JSON) or a UTF-8 or Base64 AutoProxy list. Limits are 1 MiB, 256 profiles and 4096 rules including the existing list.
3. Review the proposed mode, proxy domains and exceptions. Skipped entries show line numbers or profile and rule numbers such as `#2/3`. Simple domains, including `*.example.org`, `||example.org^` and exceptions like `@@||example.org^`, are supported. Domains from different profiles all use the one selected proxy. Paths, complex patterns, servers, passwords, subscriptions and scripts stay out of the import.
4. Click **Add to list**, review the fields and click **Save**. Adding proxy domains selects **Listed sites only**. Existing entries stay in place. **Cancel** in the preview leaves everything unchanged. After saving, remove the added lines and restore the old mode to undo the change.

## Use a Workbench proxy in Omega

Back up Omega first. In the desktop app check the address and port of your running HTTP gateway. In SwitchyOmega or ZeroOmega create a "Proxy" profile, enter HTTP, `127.0.0.1` and that port, apply the changes and select the profile. Only one extension should control the proxy.

For ZeroOmega you can [download a gateway profile](../gateway/omega-profile.md#download-from-desktop) under "Gateway -> Developer tools -> ZeroOmega". Choose to keep existing settings, review the changes and load the new file with "Import/Export -> Restore from file". Restoring replaces settings. To go back, restore the original backup and select the previous profile.

## Proxy passwords in Chrome

Under **My proxy**, select HTTP and enter the host, port, login and password. Click **Allow proxy login**. Access to all sites lets the browser report proxy login requests for any destination. The extension responds only to the selected proxy host and port, once per request. Check your details if refused. Chrome does not support this login method for SOCKS5.

The browser profile stores these details. To keep the password in the desktop app, use **Gateway** with a private local port that needs no password. Keep that port closed to other devices.

## What sites can see

Open **What sites can see** for the browser time zone and languages. The extension leaves them unchanged. **Check IP and WebRTC** contacts `api64.ipify.org`. The service sees the IP of the extension page request. In site, list or tab mode this request may go directly, so the selected page may show a different address.

The WebRTC check looks for local addresses without an external server. The browser may show a `.local` name or hide addresses. An empty result does not guarantee protection. **Limit WebRTC while connected** controls the browser setting for all tabs. Clear the checkbox to remove the extension’s restriction.

## What to know

- **This browser only.** It does not change the whole computer and is not a system VPN. Other programs go directly.
- **Strangers' servers.** Free proxies belong to strangers. The owner sees which sites you open. Do not enter passwords or open your bank through them.
- **HTTPS only.** Only `https://` and `wss://` go through a free proxy. Plain `http://` pages on selected sites are blocked.
- **WebRTC.** With the checkbox selected, the extension sets `webRTCIPHandlingPolicy` to `disable_non_proxied_udp` when the browser allows it. If a browser policy blocks this setting, WebRTC can still show your real address.
- **Country labels.** Plain `proxies.txt` has no country tag per line. When metadata lists only per-country counts, the extension says so honestly.
- **Local storage.** Settings and rules stay in the browser. Lists and checks use external services.

## If it did not work

- **Developer mode cannot be turned on.** Whoever manages this computer has forbidden it, and the extension cannot be loaded there.
- **No working proxy found.** The extension tried up to 12 addresses and turned the proxy off. Try another country, click **Refresh list**, or try again later.
- **Could not load the proxy list from GitHub or its mirrors.** This network blocks GitHub and its mirrors. Use **My proxy** or **Gateway**.
- **A proxy died while in use.** For free proxies, the extension tries the next candidate and updates the badge (`...` while searching, `ON` when connected, `X` on failure). Your own proxy and the local gateway never fall back to a stranger's server.
- **Your bank or a local site fails.** Add its domain to **Bypass proxy** and click **Save**.
- **Your own proxy with a password fails.** Check the login and password and click **Allow proxy login**.
- **You need a VPN for the whole computer.** Use the desktop Proxy Workbench app: [Open blocked sites with one button](connect.md).

## Build it yourself

The archives are made from the folder [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser). If you want to build them yourself, take the source code and run this command with Python 3.11 or newer. If the archive lacks the new buttons, build from the current sources.

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
