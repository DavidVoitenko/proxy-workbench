# Pin device destinations to personal exits

Use this offline renderer after the owner has selected and approved the
personal exits for each country. The caller must check the current country
observation, eligibility and access revision for every exit before export.
An exit ID alone cannot establish location or ownership. The renderer does
no country lookup and sends no traffic.

## Render a private profile

Pass the current [approved exits](vpn-foundation.md) and an ordered list of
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
fragment with rule actions. Both use the same [device export](vpn-devices.md)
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
