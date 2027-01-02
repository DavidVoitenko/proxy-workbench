---
layout: guide
lang: en
title: "Use Safari on a Mac through Proxy Workbench"
description: "Route Safari through Proxy Workbench using macOS system proxy settings, without a browser extension."
entrance: open
order: 41
---

# Use Safari on a Mac through Proxy Workbench

[Русский](safari-mac.ru.md)

You browse in Safari on a Mac and want it to go through Proxy Workbench, because our browser extension works in Chrome and Firefox rather than Safari.

Need the app? [Install it on your Mac](mac.md).

1. Open Proxy Workbench on your Mac, choose **Internet** on the left and press **Connect**.
2. Wait for **You are connected** or **On, without a server**. In the default **Browser and most programs** mode, Proxy Workbench sets the macOS HTTP and HTTPS proxy on your active network service, and Safari uses it automatically ([Apple proxy settings](https://support.apple.com/guide/mac-help/mchlp2591/mac)). You set nothing by hand. In **System Settings → Network → Details → Proxies** it looks like this:

   <img src="../assets/screenshots/open/safari-proxy-on.webp" alt="The page Proxies of the macOS settings: Web proxy (HTTP) and Secure web proxy (HTTPS) are on, the server is 127.0.0.1, the port 17890" width="440">

3. If macOS asks for your administrator password to change network proxy settings, confirm it in the system window.
4. Open Safari and check which address sites see ([Check the speed and the address](check-connection.md)). When the app shows **On, without a server**, sites still see your own address.
5. When finished, press **Disconnect** in the app or from the Mac menu bar next to the clock. Proxy Workbench restores the previous macOS proxy settings. If no proxy was set before, all switches on that page are off again:

   <img src="../assets/screenshots/open/safari-proxy-off.webp" alt="The same page after Disconnect: every proxy is off" width="440">


Do not enter passwords or open banking through strangers’ free servers ([How safe is it?](is-it-safe.md)).

## If it did not work

- **Safari ignores the proxy or shows your old country.** Check [iCloud Private Relay](https://support.apple.com/en-us/102602) in **System Settings → Apple Account → iCloud → Private Relay** and pause it while using Proxy Workbench, or turn on [**Entire computer**](whole-computer.md).
- **You want to check what macOS applied.** In Safari open **Safari → Settings → Advanced** and press **Change Settings** in the row **Proxies** ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)). The page from step 2 opens.

  <img src="../assets/screenshots/open/safari-settings.webp" alt="The last rows of the tab Advanced in the settings of Safari, with the button Change Settings in the row Proxies" width="440">

- **Another VPN is already on.** Disconnect it or follow [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing).
- **No internet after a crash.** Reopen Proxy Workbench so it restores settings, or see [Fix internet after a VPN](fix-internet.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
