# Public proxy quarantine

The local quarantine report reads saved public observations. It never tests
an address, resolves a login, changes the published list or contacts a site.
A missing entry means the local evidence does not establish an active pause.
It does not certify that the proxy works.

## What counts

The report uses the last seven days, including the start of the window and
the review instant. It matches the collection, profile and revision, network,
endpoint and public access revision. It uses only credential-free records.
A later confirmed success clears the preceding failure streak.

A direct connection refusal or proxy authentication rejection can count once
per completed measurement. Additional targets and retries in the same
measurement do not add failures. A profile that stops as soon as success
becomes impossible can still give a conclusive refusal. The saved attempts
must reach the profile's exact stopping point in order, and all must show
proxy failures. An interruption, timeout, DNS error, TLS error, service
refusal, rate limit or ambiguous outcome supplies no such evidence.

Repeated entries at one timestamp count once. A tied success and failure
cannot establish an order. The report withholds a decision for that
ambiguous streak.

## Pause duration

The pause starts at the last confirmed proxy failure. An inconclusive
measurement does not extend it.

| Consecutive confirmed failures | Pause |
| --- | --- |
| 1–2 | None |
| 3 | 15 minutes |
| 4 | 30 minutes |
| 5 | 1 hour |
| 6 | 2 hours |
| 7 | 4 hours |
| 8 or more | 6 hours |

The deadline is exclusive. A new review can also shorten the pause when
older failures leave the seven-day window. This is separate from the
[public stability rating](result-stability.md), the running private
gateway's connection cooldown and [personal check schedules](personal-schedule.md).

## Local reader

`public_quarantine.deferred_until(conn, *, collection_id, profile_id,
profile_revision, network_id, config, now)` returns a mapping from canonical
proxy addresses to active Unix deadlines. Pass the original HTTP check
configuration with its targets in measurement order. Use the same
measurement network as the run. Keep this mapping local.

The reader streams a single SQLite query. It evaluates at most 4,096
candidate observations and 48 MiB per address, with a 512 KiB limit on
one observation. A limit reached before a decision excludes that address
from the report and logs an aggregate warning without identifiers. Other
addresses remain eligible for review. A database without the observation
schema produces an empty report and a warning.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
