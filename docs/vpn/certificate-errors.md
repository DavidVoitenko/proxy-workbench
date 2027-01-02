---
layout: guide
lang: en
title: "Certificate errors: interception, work network or wrong clock"
description: "How to tell a replaced certificate from a work or antivirus check or an incorrect device clock, what to do safely, and how to open OONI measurements."
entrance: both
order: 6.7
---

# Certificate errors: interception, work network or wrong clock

[Русский](certificate-errors.ru.md)

A browser or Proxy Workbench can warn that a site certificate is invalid. Do not bypass the warning or install an unknown certificate until you know why it happened.

To check a site in Proxy Workbench, open **Internet** → **All ways and settings** → **Find out why a site does not open**, enter **Site address**, press **Find out**, and open **Details** for the full certificate message. To check an active VPN connection, open **Internet** → **All ways and settings** → **Speed and cleanliness** → **Check any VPN** and look at the **Certificates** row and the note below it.

## How to tell the causes apart

| Result | What it usually means | What to do |
| --- | --- | --- |
| **Wrong clock** (`clock`) | Several independent checked destinations fail the date check and none of them pass. | Check your device date, time and time zone. Turn on automatic time and run the check again. |
| **Site dates** (`dates`) | A certificate has expired or is not valid yet, while another checked destination passed or only one failed by date. | Check your clock once. If it is correct, tell the site owner and wait for a fix. |
| **Local trust** (`local_trust`) | Public root certificates reject the certificate, but your device trust store accepts it. A work network, school proxy or antivirus may inspect HTTPS traffic. | Confirm with your administrator or antivirus settings who issued the certificate. Do not enter passwords until confirmed. |
| **Wrong address** (`mismatch`) | The certificate belongs to a different domain name. This can be a site mistake or an attempt to impersonate the site. | Close the page, check the spelling of the address and try again on a network you trust. |
| **Possible replacement** (`replacement`) | More than one independent site shows an untrusted certificate, or interception was confirmed with high confidence. | Do not enter passwords or personal data, do not install a certificate and do not ignore the warning. Switch to a trusted network or use a verified VPN connection. |
| **Unknown issuer** (`untrusted`) | The issuer could not be verified on one site. This alone does not prove interception. | Keep the warning in place and contact the site owner. |

**Check any VPN** can also show **Passed normal checks** (`verified`) or **Could not finish certificate check** (`unknown`).

## What Proxy Workbench does

- During site checks and the active VPN check, Proxy Workbench compares certificates against independent HTTPS destinations and never installs or disables certificates for you.
- In **A site does not open?**, the certificate explanation appears inside **Details**; in **Check any VPN**, it appears directly under the result table.
- When a pure clock, date or address mismatch problem happens without a block page, the app does not suggest bypassing censorship.
- If a block page is also detected, bypass advice stays available so you know why the site failed.

## Open measurements in OONI

When a site check finds a problem (`code != ok`), **A site does not open?** shows a clickable link to public [OONI](https://ooni.org/) measurements for that domain below the result (and the diagnostic output includes `ooni_url`).

- Proxy Workbench never sends requests to OONI automatically.
- The link opens only when you click or open it yourself in a browser. Only then does `explorer.ooni.org` see that domain.
- Single-label names, names with underscores, IP literals and local or reserved suffixes (such as `.local`, `.internal`, `.localhost`, `.onion`, `.test`, `.example` or `.invalid`) never get an OONI link.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
