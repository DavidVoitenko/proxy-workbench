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

If you work with sensitive sources or blocked sites, first decide who must not see your address and which sites you open. A VPN protects only part of this, and sometimes you need Tor Browser instead.

1. Know the limits of any VPN. A VPN moves trust from your internet provider to the server owner. Never use strangers’ free servers for sources, drafts, accounts or passwords ([How safe is it?](is-it-safe.md)). Your provider may still detect a VPN, and any site you sign in to still knows your account.
2. For daily work, prefer [your own server](own-server.md). When no single server should see both your address and your sites, select **Double** or **Sealed** protection (**Internet → All ways and settings → Protection: usual, sealed or double** on desktop, **More → Protection** on Android, see [Double protection](../vpn/double-protection.md)). On desktop, do all of this before you press **Connect** for the first time: turn on **Entire computer** under **All ways and settings**, tick **Always hide my address** in **Choose which sites go through the connection** and press **Save**. Then a break closes the internet and nothing goes past the VPN ([Choose what goes through VPN](whole-computer.md)). After a restart of the computer or the app there is no protection until you connect again.
3. If you need to protect your identity, learn what Tor Browser can and cannot hide. Sites may recognize a regular browser by its cookies and settings even over a VPN or Tor. Download [Tor Browser](https://www.torproject.org/download/) and read the [Tor Browser Manual](https://tb-manual.torproject.org/). On desktop, Proxy Workbench can also use **Through Tor** with bridges when faster ways fail (on Android, Tor is under **More → For experienced people → Through Tor** where available, see [Tor and WARP](../vpn/tor-and-warp.md)), though a network may still notice Tor.
4. Lower phone visibility when a VPN icon creates risk. On Android, open **More → An app that does not stand out** for a neutral icon and name (Calculator, Notes, Weather or Clock), app lock, or **Erase everything**. Android still shows the real name in system settings and in the Quick Settings tile and widget pickers, and the VPN icon in the status bar while connected.
5. Share the app offline when downloads are blocked. Follow the steps for local Wi-Fi, a signed `.pwpack` file, or a USB stick with the installer and a password-protected `.pwopen` file for servers (only the servers inside `.pwopen` are encrypted, not installer files) ([Pass the app on without internet](without-internet.md)).

## If something went wrong

Stop sending sensitive data. Avoid posting sensitive details publicly on GitHub, because posts and stars are visible beside your account name. If you entered credentials on a stranger’s server or saw a [certificate warning](certificate-error.md), follow the recovery steps in [How safe is it?](is-it-safe.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
