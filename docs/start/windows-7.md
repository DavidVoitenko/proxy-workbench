---
layout: guide
lang: en
title: "Windows 7: share a VPN from a newer computer"
description: "Send a Windows 7 PC’s browser traffic through Proxy Workbench running on a newer computer at home."
entrance: open
order: 40
---

# Windows 7: share a VPN from a newer computer

[Русский](windows-7.ru.md)

Proxy Workbench does not run on Windows 7, so an older Windows 7 computer can instead borrow the VPN of a newer computer on the same home network.

1. On a newer Windows, macOS or Linux computer on the same home network, open Proxy Workbench, go to **Internet** and press **Connect**. If it asks about free servers the first time, press **Got it, connect** and wait until it connects.
2. Open **All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Console, or a TV with a proxy setting**, then press **Show the address and the port**. Note the **Address** and **Port** (usually `8888`, `8080` or `3128`).
3. Connect the Windows 7 PC to the same home router (Wi-Fi or cable, not a guest network).
4. On Windows 7, open **Control Panel → Network and Internet → Internet Options → Connections → LAN settings**.
5. Tick “Use a proxy server for your LAN”, type the **Address** and **Port** from the newer computer, tick “Bypass proxy server for local addresses”, and click **OK** twice.
6. Open a web page on Windows 7 (the first request will fail until allowed), press **Yes, allow** on the newer computer (if you closed that screen, open **Phone and other devices** with **A device asks for access**), and reload the page.

[Microsoft ended security updates for Windows 7](https://learn.microsoft.com/en-us/lifecycle/products/windows-7) in January 2020. Do not use Windows 7 for online banking, email or sensitive accounts, and do not send logins through strangers’ free servers ([How safe is it?](is-it-safe.md)).

Some programs ignore Windows LAN proxy settings. In Firefox, select “Use system proxy settings” or enter the same address and port. When the newer computer is turned off, disconnects or stops sharing, untick “Use a proxy server for your LAN” on Windows 7 so it can reach the internet again.

## If it did not work

- **You do not see “All ways and settings”.** You may have turned on **Simple view**; press **Full view** on **Internet**.
- **The newer computer warns that the network may be public.** Only on your own home network, press **Share here anyway**.
- **The newer computer does not ask to allow.** Make sure both PCs share the same non-guest network. If the newer PC’s firewall asks about incoming connections, allow them.
- **It worked and stopped after a restart.** Your router may have given the newer computer a new address. Check the page and update the address on Windows 7.
- **No internet after stopping.** Untick “Use a proxy server for your LAN” in Windows 7 “LAN settings”.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
