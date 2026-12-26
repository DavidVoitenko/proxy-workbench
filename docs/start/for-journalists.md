---
layout: guide
lang: en
title: "A note for journalists"
description: "What a VPN protects, what it does not hide, and when you should use Tor Browser instead."
entrance: open
order: 4.3
---

# A note for journalists

[Русский](for-journalists.ru.md)

You work with sensitive sources or blocked sites and need to know what a VPN protects, what it exposes, and when you need Tor.

1. Know the limits of any VPN. A VPN moves trust from your internet provider to the server owner. Never use strangers’ free servers for sources, drafts, accounts or passwords ([How safe is it?](is-it-safe.md)). Your provider may still detect a VPN, and any site you sign in to still knows your account.
2. Use your own server or two hops for daily work. Prefer [your own server](own-server.md). When no single server should see both your address and your sites, select **Double** or **Sealed** protection (**Internet → All ways and settings → Protection: usual, sealed or double** on desktop; **More → Protection** on Android; see [Double protection](../vpn/double-protection.md)) and turn on **Entire computer** with kill switch ([Choose what goes through VPN](whole-computer.md)).
3. Use Tor Browser to protect an identity or source. A normal browser exposes cookies and fingerprints even over a VPN or the app’s **Through Tor** route. Download official [Tor Browser](https://www.torproject.org/download/) and read the [Tor Browser Manual](https://tb-manual.torproject.org/). Proxy Workbench can also use **Through Tor** with bridges when faster ways fail ([Tor and WARP](../vpn/tor-and-warp.md)), though a network may still notice Tor.
4. Lower phone visibility when a VPN icon creates risk. On Android, open **More → An app that does not stand out** for a neutral icon and name (Calculator, Notes, Weather or Clock), app lock, or **Erase everything**. Android still shows the real name in system settings and the VPN icon in the status bar while connected.
5. Share the app offline when downloads are blocked. Follow the steps for local Wi-Fi or an encrypted `.pwopen` file on a USB stick ([Pass the app on without internet](without-internet.md)).

## If something went wrong

Stop sending sensitive data. Avoid posting sensitive details publicly on GitHub, because posts and stars are visible beside your account name. If you entered credentials on a stranger’s server or saw a [certificate warning](certificate-error.md), follow the recovery steps in [How safe is it?](is-it-safe.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
