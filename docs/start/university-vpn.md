---
layout: guide
lang: en
title: "University VPN and Proxy Workbench together"
description: "Keep your campus VPN on for study sites while Proxy Workbench opens other sites in the browser."
entrance: open
order: 38
---

# University VPN and Proxy Workbench together

[Русский](university-vpn.ru.md)

You need your university VPN open for campus portals and library journals, while also opening other sites through Proxy Workbench without the two VPNs breaking each other.

1. Check your university’s network rules first ([Can I use Proxy Workbench at work?](use-at-work.md)). Connect your university VPN as usual.
2. Open Proxy Workbench and go to **Internet → All ways and settings → Choose which sites go through the connection**.
3. Pick **Browser and most programs** and leave **Entire computer** turned off. That way Proxy Workbench uses the system proxy and leaves the university tunnel intact.
4. Choose **Everything except**, enter your university domains one per line (portal, mail, library) and press **Save**. Those sites go straight through your university VPN.
5. Return to **Internet** and press **Connect**. If you tried **Entire computer** and saw a conflict, press **Connect the browser only**. If a banner warns about another VPN, press **Name the work sites** to review your list.

Leave **Always hide my address** turned off while using site exceptions: when it is on, exceptions are ignored.

Never send university accounts, exams or internal resources through strangers’ free servers ([How safe is it?](is-it-safe.md)). On Windows and Linux you can also exclude a desktop app under **Programs without the VPN** ([One program through the VPN](one-program.md)); on macOS use the site list above.

## Your university gave you a .ovpn file

You can open it in Proxy Workbench itself, without a second program: **Internet → I have a .conf or .ovpn file** ([how it works](i-have-a-key.md#openvpn)). All sites then go through the university, and it sees their names.

Keep the program of the university when it asks for a one-time code at every sign-in, when the file leads only to its library and portal and not to the whole internet, or when you need pages that exist only inside its network. Ask the campus helpdesk whether another program is allowed.

## If it did not work

- **The campus portal asks to sign in again or refuses the address.** Add all university subdomains to **Everything except**, save, and reload the page.
- **Your university VPN blocks local proxy changes.** Ask your campus IT helpdesk. Do not try to override managed network policies.
- **Still conflicting.** Follow [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) or check [Connected, but nothing opens](connected-but-nothing-opens.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
