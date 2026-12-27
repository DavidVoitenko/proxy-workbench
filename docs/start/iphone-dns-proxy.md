---
layout: guide
lang: en
title: "Encrypted DNS in one file and a one-line Wi-Fi proxy"
description: "What Proxy Workbench already offers for an iPhone with no app: an encrypted DNS profile and a one-line automatic Wi-Fi proxy."
entrance: open
order: 14.6
---

# Encrypted DNS in one file and a one-line Wi-Fi proxy

[Русский](iphone-dns-proxy.ru.md)

Both options already exist in Proxy Workbench and work through a computer on the same Wi-Fi: the encrypted DNS profile is served from the terminal, and the one-line Wi-Fi proxy is right inside the Desktop app. Neither replaces a full VPN outside your home Wi-Fi.

## Encrypted DNS in one file (iOS 14 and newer)

A `.mobileconfig` profile encrypts DNS lookups through Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) or AdGuard (`adguard`). It is not a VPN: it only hides DNS queries from simple blocks and does not change your IP address ([Proxy, VPN, Tor or DNS](vpn-proxy-tor-dns.md)).

1. In a terminal on the computer, run:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   You can replace `cloudflare` with `google`, `quad9` or `adguard`.
2. Scan the QR code with the iPhone camera on the same Wi-Fi and open the page in **Safari** (other browsers will not install the profile). The warning about your computer's certificate is expected: continue only if the address matches.
3. Tap **Download the setting** and **Allow**.
4. Within 8 minutes, open **Settings → Profile Downloaded** and tap **Install** ([Apple](https://support.apple.com/102400)).

To remove the profile later, open **Settings → General → VPN & Device Management** and tap **Remove Profile** ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). There is no Desktop button or direct `.mobileconfig` download on the website yet: it works from the terminal only for now. More details: [Connect phones from the computer](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## One-line proxy in Wi-Fi

This sends Safari and most iPhone apps through your computer's Proxy Workbench connection with no app installed on the iPhone ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

1. On the computer, open **Internet**, press **Connect** and wait for **You are connected**.
2. Press **All ways and settings → Connect a phone, a TV, a console or a router → iPhone → Without apps, over this Wi-Fi**. (Terminal: `proxy-workbench unblock share --wifi`.)
3. Scan the QR code on the iPhone and tap **Copy the address**.
4. Open **Settings → Wi-Fi**, tap the “i” next to your network, open **Configure Proxy** at the bottom, choose **Automatic**, paste the address into **URL** and tap **Save**.
5. Go back to the phone page and tap **Check**.

**Limits:** it works only while the computer stays on in the same Wi-Fi (there is no remote one-line proxy without a computer nearby). Calls, games, mail and some messengers go past the computer. When you finish, set **Configure Proxy** back to **Off**, otherwise sites stall while the computer is off. More details: [Connect an iPhone: three ways](phone-iphone.md#2-without-apps-over-this-wi-fi).

If your computer uses free servers, strangers run them and see which sites you open. Do not type passwords or open your bank through them.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
