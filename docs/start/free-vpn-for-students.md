---
layout: guide
lang: en
title: "Free VPN for students on personal devices"
description: "Open public study resources on your own laptop or phone without an account or bank card, while respecting campus network rules."
entrance: open
order: 68
---

# Free VPN for students on personal devices

[Русский](free-vpn-for-students.ru.md)

Proxy Workbench is free, open source and asks for no account or bank card, so students can use it on personal laptops and phones where local rules allow it. On managed school or university computers, follow campus policy and ask IT to review blocked study sites instead of bypassing filters.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.html">Download Proxy Workbench</a></p>

## How to use it safely for study

1. Check your school or university network rules first ([At work](use-at-work.md), [Teachers and librarians](teachers-and-libraries.md)).
2. For journals and research papers, try official access first: your library proxy, [eduroam](https://eduroam.org/), [OpenAthens](https://www.openathens.net/), or legal open-access copies via [Unpaywall](https://unpaywall.org/).
3. On your own personal device, download Proxy Workbench from the [download page](https://proxyworkbench.com/download.html) (or load the [browser extension](extension.md) if you only need a browser).
4. If you also run a university VPN, open **All ways and settings**, keep **Entire computer** turned off, and put campus portals and library domains under **Choose which sites go through the connection → Everything except** ([University VPN guide](university-vpn.md)).
5. Press **Connect** for public reference pages, and press **Disconnect** before signing into exams, campus portals, email or banking.

Never enter passwords, exam logins or personal documents through strangers’ free servers ([How safe is it?](is-it-safe.md)). For accounts and daily coursework, [your own server](own-server.md) is steadier and private to you.

## Can I use it together with a university VPN?

Yes, in the default **Browser and most programs** mode (not only the browser: programs that follow the system proxy also use it). Leave **Entire computer** off, add all university domains under **All ways and settings → Choose which sites go through the connection → Everything except**, press **Save**, and keep **Always hide my address** off, because turning it on ignores site exceptions ([step-by-step guide](university-vpn.md)).

## What if a study site is blocked on a university computer?

Do not bypass filters on a managed school or university machine. Send the exact URL and course name to your IT helpdesk or librarian using the ready request template in [A site is blocked on a school or university network](school-or-university-block.md).

## Is it safe to take exams or sign in to campus portals through free servers?

No. Free servers belong to strangers who can see your IP address and the names of the sites you visit. Always disconnect or put campus domains in **Everything except** before signing in.

## If it did not work

- **The campus portal refuses the connection.** Add every university subdomain to **Everything except**, save, and reload the page.
- **A managed laptop blocks installation or proxy settings.** Ask campus IT instead of overriding device policies.
- **Campus Wi-Fi asks for sign-in.** Open any regular page in the browser and sign in first; the app continues searching afterwards. If **Always hide my address** is on, the internet stays closed: press **Disconnect**, sign in, and connect again.
- **The network allows only approved sites.** Check what still works in [Only approved sites open](allowed-sites-only.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
