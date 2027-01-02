---
layout: guide
lang: en
title: "Can I use Proxy Workbench at work?"
description: "Commercial and internal use is allowed under AGPL-3.0 and GPL-3.0. What the license means in plain words and what to ask your IT admin."
entrance: open
order: 4.8
---

# Can I use Proxy Workbench at work?

[Русский](use-at-work.ru.md)

Yes. The open-source licenses of Proxy Workbench allow free use in a company, including for commercial and internal work. Before installing it on a work computer or running it on a company network, ask your IT administrator. This page is not legal advice.

## AGPL-3.0 and GPL-3.0 in plain words

- **Computer program, Python package and container:** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **Android app:** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (the Mihomo engine is built into it).
- **Internal and commercial use:** allowed free of charge. Running copies inside one organization is not distribution ([GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **Changes kept inside the company:** you do not have to publish them if nobody outside your organization gets the modified copy or accesses it over a network.
- **Changes shared outside or over a network:** if you pass a changed copy to others, or under AGPL-3.0 let outside users use a modified version over a network, you must give them the changed source code under the same license ([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **There is no warranty.** More: [Licences](../program/licences.md).

## Work computer and company data

1. **Ask your IT administrator first.** Company policies often restrict installing apps, changing proxy/DNS settings or bypassing the corporate firewall.
2. **Never send work data through strangers’ servers.** Free public servers and proxies belong to unknown people who see site names and unencrypted traffic ([How safe is it?](is-it-safe.md)). For work tasks, use only approved company proxies or [your own server](own-server.md).
3. **For security review.** Every destination host and local file is documented in the [Technical privacy reference](../privacy-technical.md). Automatic update checks can be turned off with `PROXY_WORKBENCH_UPDATES=off`.
4. **Read the licenses inside the app.** On a computer open **About the project → Licenses** (or turn on **Advanced mode** and open **How it works → Licenses → Show licenses**). On Android open **More → Help → Licenses**.

Check local rules as well: [Is a VPN legal where you live?](is-vpn-legal.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
