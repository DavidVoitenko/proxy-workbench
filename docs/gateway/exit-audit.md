# Audit exit repetition and session stability

## Measure one private access

Use a dedicated local HTTP CONNECT port bound to **one** of your own
provider accesses. For a sticky check, configure that access with a fixed
provider session first. Workbench never changes credentials or chooses a
different port. A group with multiple members measures the group as a whole,
so it cannot establish a provider's session duration.

Your HTTPS echo service must return the public address it sees, as plain
text or a JSON object with an `ip` field. Disable response caching there.
Use the exact hostname of a server you control. The URL cannot contain
credentials, a query or a fragment. You can optionally supply a local
CA file using `--cafile` and a DB-IP country CSV or CSV.GZ using
`--country-db`. Without a country file, countries remain unknown.

Preview the number of requests and the time between the first and last
without opening a connection.

```sh
python -m proxy_workbench exit-sample --port 8899 \
  --echo-url https://echo.example.test/ip --sticky-seconds 600
```

Add `--confirm-owner` with that exact hostname for a measurement. These
examples use a placeholder hostname. The service sees the requests and
the provider may charge for traffic.

```sh
python -m proxy_workbench exit-sample --port 8899 \
  --echo-url https://echo.example.test/ip --confirm-owner echo.example.test \
  --samples 10 --country-db countries.csv --output repetition.json

python -m proxy_workbench exit-sample --port 8899 \
  --echo-url https://echo.example.test/ip --confirm-owner echo.example.test \
  --sticky-seconds 600 --output session.json --share support.json
```

- Choose either 1–181 samples or a sticky duration from 20 to 3,600
  seconds in steps of 20. The 600-second test includes both endpoints,
  giving 31 measurements. Each request opens a new connection through the
  same port on `127.0.0.1` with TLS hostname verification.
- The first error stops the series. Redirects, refusals, TLS errors,
  malformed addresses and missed intervals never trigger retries or
  direct connections. A late wake-up stops the schedule. The report
  retains earlier measurements and identifies the cause in
  `sample.stop_code`.
- Both reports include `sample.changes`. Each entry gives the address
  family, the time bounds of the change in Unix seconds and two ordinal
  numbers assigned within this run. These numbers convey repetition
  without disclosing an address. The times refer to request starts.
  Changes between observations can go unnoticed. IPv4 and IPv6 are
  evaluated separately.
- Exit code 0 means the series completed and any requested session was
  confirmed at the observation points. Code 1 means an incomplete series,
  a changed session or insufficient evidence. Code 2 indicates invalid
  inputs or a file error. Ctrl+C returns 130. Reports are written once
  at the end. Nothing is mailed to the provider.

## Analyze a saved log offline

Compare your own saved log of exit observations with what a provider
promised: how long a sticky session keeps its exit and how often exits
repeat. The command reads two local files, makes no connections, sends no
checks to a proxy and never rotates or selects addresses. Unknown intervals
are never counted as confirmed.

## Run the offline command

```sh
python -m proxy_workbench.exit_audit --log exit-log.json --terms exit-terms.json \
  --since 1700000000 --until 1700086400 --output exit-audit.json --share exit-share.json
```

`--since` and `--until` select the period in Unix seconds UTC, both
inclusive. By default the period starts at the earliest observation or
declared session and ends now. Omit `--output` to print the report to
standard output. `--share` writes an additional aggregate for the provider.
As with [the purchase audit](../proxies/provider-audit.md), each output must be a new
local file; URLs, network shares, symbolic links, duplicate JSON fields,
logs over 32 MiB and more than 200,000 observations are refused. Invalid
input returns code 2 with `{"error": "<code>"}` on standard error.

## Log

```json
{
  "schema": "exit-log/1",
  "observations": [
    {"at": 1700000000, "session": "s1", "ip": "203.0.113.10", "country": "DE"},
    {"at": 1700000020, "session": "s1", "ip": "2001:db8::10"},
    {"at": 1700000040, "session": "s1"},
    {"at": 1700000060, "ip": "198.51.100.7"}
  ]
}
```

- `at` is an integer Unix second, not in the future.
- `session` is your label of a sticky session. Without it the observation is
  a rotating sample.
- Give either `ip` or an opaque `exit_id` (with optional `family` `ipv4` or
  `ipv6`), for example `{"at": 1700000060, "exit_id": "e-17", "family":
  "ipv4"}`. One log must use one kind. An IPv4-mapped IPv6 address equals its
  IPv4 address; an IPv6 zone is ignored.
- An observation without `ip` and `exit_id` is a recorded check that produced
  no exit. It is an unknown point.
- `country` is an optional ISO 3166 alpha-2 code as recorded by you.

Addresses, exit IDs and session labels stay in memory and nothing is logged.
Reports and errors contain counts, times and one-based session positions only: declared
sessions in the order of the terms, then others in order of first
observation.

## Terms

```json
{
  "schema": "exit-terms/1",
  "max_gap_seconds": 30,
  "sticky_seconds": 600,
  "pool_size": 1000000,
  "country": "DE",
  "sessions": [{"session": "s1", "start": 1700000000, "sticky_seconds": 600}]
}
```

`max_gap_seconds` is required: two observations further apart do not
confirm that the exit was kept between them. `sticky_seconds` is the
promised hold. A declared session uses its own `start`; any other session
starts at its first observation in the period. Without any promise a session
gets `no_claim`. `pool_size` and `country` are optional claims.

## How a session is judged

The promise window is `[start, start + sticky_seconds]`, cut to the period.
Each address family is a separate stream, so alternating IPv4 and IPv6 is
not a change. Switches are counted in `family_switches`.

- Two consecutive observations of one family with the same exit confirm the
  interval between them only if they are at most `max_gap_seconds` apart
  and no unknown point lies between them.
- A different exit is a certain change somewhere in `(from_at, to_at]`,
  even across a gap. `after_seconds_min` and `after_seconds_max` bound it
  from the session start.
- `changed`: a change certainly before the promised end. A change seen
  exactly at the end is not a breach. Observations after the end are
  counted in `outside_window` and not judged.
- `held`: every observed family is confirmed for the whole window, with
  observations on both edges. A window cut by the period is never `held`.
- `not_contradicted`: no change was seen, but part of the window is
  unknown. `coverage` shows the confirmed share; the overall `coverage`
  sums all sessions with a promise.
- `no_observations`: no exit inside the window.

## Where the log is incomplete

Each family stream also reports `confirmed_share` (its `covered_seconds`
over the promise) and `unconfirmed`: for every reason the number of
intervals and their seconds, plus the `longest` interval with its reason and
bounds. Confirmed seconds and all unconfirmed seconds of a family add up to
the promised window. A pair further apart than `max_gap_seconds` is always
unconfirmed, however stable the exit looks; it is never a hold.

| Reason | Unconfirmed part |
| --- | --- |
| `outside_period` | window cut by `--since` or `--until` |
| `before_first_observation` | from the window start to the first exit of the family |
| `max_gap_exceeded` | between two equal exits further apart than `max_gap_seconds` |
| `unknown_result` | between two equal exits with a failed check (no exit) in between |
| `exit_changed` | between two different exits; the change lies somewhere inside |
| `after_last_observation` | from the last exit of the family to the window end |

A pair gets the first matching reason of `exit_changed`, `max_gap_exceeded`,
`unknown_result`. Each session has `longest_unconfirmed` with its `family`;
a session without any exit gives `family: null` and the reason
`no_exit_observed` or `outside_period`. Ties go to the earliest interval.
For a session without a promise the window is its first to last observation
and `confirmed_share` is `null`.

The top-level `unconfirmed` sums sessions with a promise: how many are not
fully confirmed (`sessions_incomplete`), the interval counts per reason over
all families, and the `longest` interval with its `session_index`. Seconds
are not summed there because family streams overlap in time. These totals
also appear in the share file; they hold only times, counts and positions.

## Repetition and pool

An assignment is every sessionless observation and every new exit within a
session stream, so a held sticky session does not inflate repeats. The
report gives unique exits, repeated assignments, the share of the most
frequent exit and how many exits were seen once, twice, 3–5, 6–10 or 11+
times. With `pool_size` it adds the number of unique exits expected from the
same number of uniform draws from the claimed pool. Real pools are not
uniform, so this is a comparison point, not proof. `exceeds_claimed` marks
more unique exits than the claimed pool.

`countries` counts observations by recorded country, those without one,
exits recorded in several countries and, with a claimed `country`,
mismatches.

## Sharing with the provider

`exit-audit-share/1` repeats the period, terms, counts, coverage, verdict
totals, unconfirmed totals and repetition, and lists changed sessions with their start, promise
and change bounds. It has no per-observation data. Without addresses the
provider cannot match exits; the times allow a search in their own logs.
Review it before sending; nothing is sent automatically. The result is a
measurement of your own log, not a refund decision.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
