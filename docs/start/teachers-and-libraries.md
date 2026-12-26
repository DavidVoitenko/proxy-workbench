---
layout: guide
lang: en
title: "A note for teachers and librarians"
description: "Set up Proxy Workbench on a shared computer without admin rights and explain safe use to visitors."
entrance: open
order: 4.9
---

# A note for teachers and librarians

[Русский](teachers-and-libraries.ru.md)

You look after shared computers in a school or library and want to set up the app cleanly without admin rights and explain safe use to people.

1. **Check local rules first.** Open-source licenses allow free use without registration or ads ([Can I use Proxy Workbench at work?](use-at-work.md), [No account, no ads](no-account-no-ads.md)), but ask your IT administrator before changing network settings on managed machines.
2. **Use a portable copy without admin rights.** Unpack the Windows portable ZIP kit into a writable user folder or run the Linux AppImage; neither installs a system service ([Portable mode](../program/portable.md)). Verify the SHA-256 sum first ([Download warnings](../program/download-warnings.md)).
3. **Reset cleanly between visitors.** Do not save personal keys or logins on a shared machine. Disconnect and quit the app (`--quit` for portable builds) after a session. To remove the main database and reports while keeping settings, run `clear-data --yes` ([Privacy](../privacy.md)). You can turn off daily update checks with `PROXY_WORKBENCH_UPDATES=off`.
4. **Share three simple rules.** Free servers belong to strangers, so use them only for open reading and never for passwords, email or banking ([How safe is it?](is-it-safe.md)). Close any page that shows a [certificate error](certificate-error.md). Press **Disconnect** when finished ([Turn off or remove any VPN](turn-off-vpn.md)).
5. **Help visitors start safely on their own devices.** Show the built-in browser demo without network requests, or pass verified files offline ([Pass the app on without internet](without-internet.md)).

## If it did not work

Check folder write permissions and antivirus quarantine if a file disappears ([Download warnings](../program/download-warnings.md)). If the network only lets a few sites through, see [Only allowed sites open](allowed-sites-only.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
