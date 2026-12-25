# Pin device destinations to personal exits

Use this offline renderer after the owner has selected and approved the
personal exits for each country. The caller must check the current country
observation, eligibility and access revision for every exit before export.
An exit ID alone cannot establish location or ownership. The renderer does
no country lookup and sends no traffic.

## Choose countries in VPN setup

[Инструкция на русском](country-routes.ru.md)

Select one fresh personal access for each country with a **Verified exit
country** label. This requires two local country indexes to agree on the
same IP from the latest successful HTTPS check. A provider’s advertised
country is insufficient. Choose Clash or sing-box, then **Assign sites by
exit country**. Put one two-letter country code and exact domain on each
line. For example, enter `DE shop.invalid` and `NL news.invalid` on separate
lines. These example domains are fictional.

Confirm the edited list before saving. One country is sufficient for a
file. A country-routed subscription requires at least two, so it cannot
be mistaken for a single-access port grant. Every selected country must
be used. A changed or unverifiable mapping prevents delivery and renewal.
When restoring, re-enter exactly the original pairs in their original
order. A country swap between the original access IDs also invalidates
the old binding. Saved client files remain editable outside Workbench.
The measurements describe the last check, without guaranteeing future
location or system routing.

## Render a private profile

Pass the current [approved exits](../development/vpn-foundation.md) and an ordered list of
`(domain, exit.id)` pairs. In this example the caller has chosen two exits
and assigned three synthetic destinations.

```python
from proxy_workbench.vpn_country_routes import render

first, second = pool.resolve()
routes = [
    ("reports.invalid", first.id),
    ("media.invalid", second.id),
    ("payments.invalid", first.id),
]
profile = render("clash", [first, second], routes)
private_bytes = profile.to_bytes()
```

Choose `clash` for JSON compatible with YAML or `sing-box` for a JSON
fragment with rule actions. Both use the same [device export](../vpn/vpn-devices.md)
rules for HTTPS certificate verification and credentials. Only the two
explicit boolean arguments `include_credentials=True, confirm=True` include
readable logins and passwords. The profile always contains private destinations,
proxy addresses and exit tags. Keep the bytes out of status reports and logs.

## What the rules enforce

1. Reject UDP first, including UDP to a listed destination.
2. Match each complete DNS name in the supplied order. A match routes to
   the exact `exit-<id>` tag. The same exit can serve multiple destinations.
3. Reject unmatched traffic, including unlisted subdomains and IP-only
   destinations. There is no selector, direct route or backup exit.

Supply 1–30 distinct owner-approved exits. Each must appear in at least
one route. All 1–256 routes must reference a supplied exit. Use exact ASCII
names with at least two labels. Names are lowercased and one final dot is
removed. Use valid ASCII IDNA labels for international names. Duplicate
normalized names, wildcards, URLs, ports, IP literals, CIDR ranges and
unknown exit IDs refuse the whole profile. Never retry a refusal with
an unrestricted export.

The receiving client must preserve the rules and provide the original
destination name. Importing the profile cannot establish UDP capability,
DNS isolation, actual egress country or protection of the operating system.
These exports do not install a tunnel, change DNS settings or configure
automatic downloads. Replace a profile when an approval or country
observation changes.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
