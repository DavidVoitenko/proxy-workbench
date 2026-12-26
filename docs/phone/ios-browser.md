---
layout: guide
lang: en
title: "Proxy Workbench browser for iPhone and iPad"
description: "Install the unsigned browser from a computer, renew its signature and open sites through a server inside the app."
entrance: open
order: 44
---

# Proxy Workbench browser for iPhone and iPad

[Русский](ios-browser.ru.md) · [A profile for the whole phone](https://proxyworkbench.com/iphone.html)

**Works inside this app.** Safari and other apps keep using their usual connection. Use a profile for the whole phone. The browser does not install a VPN profile or ask for permission to change your network.

## Install from a computer

You need iOS or iPadOS 17 or later, a Mac or Windows PC, a cable, a free Apple ID and either [AltStore Classic](https://altstore.io/) with AltServer or [Sideloadly](https://sideloadly.io/).

1. Get `WorkbenchBrowser-unsigned.ipa` from the project's release when available. Developers can also unzip the `ios-unsigned-build` artifact of a successful **iOS App CI** run. Check its SHA-256 against `SHA256SUMS.txt`. Choose the browser file. The separate `WorkbenchVPN-unsigned.ipa` needs special Apple permissions.
2. Connect your device to the computer, unlock it and confirm trust if prompted.
3. With **AltStore Classic**, install AltServer on the computer and use its menu to install AltStore on your device. Transfer the IPA to Files. Open **My Apps**, tap **+** and select the file while AltServer is running.
4. With **Sideloadly**, open the IPA on the computer, select the device, enter your Apple ID in the signing tool and start installation. Proxy Workbench never asks for your Apple ID.
5. If prompted, trust your developer profile under **Settings → General → VPN & Device Management** and enable **Developer Mode** under **Privacy & Security**. Follow the prompts to restart.

A free Apple ID gives the app a **7-day signature**. Refresh it before it expires. For AltStore, keep AltServer running with your computer reachable over USB or Wi-Fi and use **My Apps → Refresh All**. For Sideloadly, enable its automatic refresh or install again with the same account. If the signature expires, repeat the signing step on the computer.

Once the project publishes both files in a release, open **AltStore → Sources → +** and paste the address below. The CI artifact alone does not publish this source. You can also install a newer IPA with the same tool. Installing updates and renewing the signature are separate steps.

`https://github.com/DavidVoitenko/proxy-workbench/releases/latest/download/apps.json`

## Browse

- Tap **Connect** and choose whether to use public servers. With your permission the app loads the list directly. Its provider sees your IP address. To withdraw permission, turn off **More → Servers of other people**.
- Choose a country on the home screen. In **Browser**, enter a web address or a search. Searches go to DuckDuckGo through the selected server. Pages wait if the server is unavailable. Tap **Disconnect** to stop automatic retries.
- Tap the globe to set a country for the exact host in the address bar. Images and other parts of the page use the same server. If a site redirects you to another address, the first request there may use the previous server. **Use the main setting** clears the rule. A pinned server stays pinned, so a different country may be unavailable.
- Use the arrow to go back, **+** for a tab, the number to switch or close tabs, and the ribbon to save or remove a bookmark. The active tab determines the connection. Other tabs can reload when you return to them.
- The menu contains **Bookmarks**, **Private tab**, **Download** and **Block ads and trackers**. The filter starts off and covers a short list of ad networks. Switch it off in the same menu to reload without it.
- A private tab keeps site data and country choices in memory until you close that tab. Bookmarks you explicitly add and files you export stay saved. Downloads use a separate request through the server, up to 64 MiB. Links that require a login or redirect may fail.
- While paused, pages wait for the server. Use **Connect** to resume early. Web addresses that point back to this device cannot use the proxy. On public servers, the app also stops unencrypted traffic on common ports such as HTTP port 80. Try the HTTPS address.
- iOS may suspend the app in the background. When you return it checks the connection, tries another server if necessary and keeps the address. A reload can lose unsent text. Closing the app completely clears open tabs.

## Add your own server

Open **More → My own server or proxy**. Paste a link and tap **Check and connect**. The app pins that server. Tap the pin next to it to restore automatic selection.

For a QR code, tap the scanner icon. Point the camera at the code or tap **Choose from Photos**. For a list in a text file, tap **Open the file**. Scanning a code and opening a file add servers to your list. Pin the server you want and tap **Connect** on the home screen.

For a subscription link, tap the refresh arrow next to the saved subscription. Confirm the download if you agree to share your IP address with the provider. The app contacts them directly.

## What the server can see

Use HTTPS and avoid entering passwords on an unfamiliar server. The browser passes site names through a local SOCKS proxy and disables direct fallback. It asks WebKit to avoid DNS prefetching, disables common WebRTC interfaces in pages and frames, and denies website microphone and camera access. Some calls and video chats may fail.

These measures cannot guarantee that every iOS DNS lookup or WebRTC path is hidden. iOS may resolve the server's own name. The browser does not control system services. Its camera permission is for scanning a server QR code.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
