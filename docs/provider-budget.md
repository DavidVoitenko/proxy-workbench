# Share a traffic budget across personal logins

Use a provider budget when several personal logins draw on the same
allowance. Give them the same provider label in **My proxies** and choose
one storage location. No provider budget is enabled by default.

The personal gateway counts forwarded bytes in both directions from the
moment the budget is enabled. It counts HTTP headers and bodies, opaque
tunnel traffic and bytes on failed requests. It excludes upstream
negotiation, network overhead and other applications. See
[gateway counters](gateway-stats.md) and [provider usage](provider-usage.md)
for the measurement boundaries. Allow headroom if the provider bills more
traffic or the billing period is already underway.

## Scope and limits

- A provider label shares one allowance **within one store**. Capitalization,
  Unicode compatibility characters and repeated spaces follow the
  [provider concurrency limits](provider-limits.md) rules. Changing accounts,
  rotating credentials, deleting an entry or reimporting a label does not
  replenish the allowance. A different label or storage selects a separate
  allowance. Unlabelled accounts cannot share a provider limit.
- `session` is temporary and resets when the app exits. `system` persists
  budget metadata in the private SQLite index. `file` stores it inside the
  encrypted personal file and requires that file to be unlocked. The
  settings use a digest of the normalized label. A digest alone does not
  hide a guessable label. No credentials or destination names enter the
  budget table.
- The allowance covers this desk's personal gateway. Private checks, provider
  synchronization, other app instances, group ports and the public gateway
  are outside it.
- Daily periods reset at midnight UTC. Monthly periods reset at midnight UTC
  on the first day of each calendar month. Switching periods or changing a
  limit carries forward the charge from the unexpired window. Disabling and
  reenabling during the same window retains that charge. Traffic while
  disabled is outside the provider budget.
- The existing [cumulative account budget](traffic-budget.md) still applies
  when enabled. The smaller remaining allowance limits each write, across
  all simultaneous connections. The account charge survives a provider
  period reset. Setting `hard_limit: false` on a connection only affects the
  account's own limit. Connection concurrency limits remain independent.

## From Sources

Open **My proxies → Provider traffic budget** in Sources. Choose a store and
an active provider, select the UTC billing period and enter a decimal GB
amount. You can use a dot or comma and up to nine fractional digits.
A limit of 0 blocks traffic. Use **Disable traffic budget** to remove a cap.
Review the label, store and value before confirming. Stop a running private
gateway for that provider before editing. Refresh to see the latest usage.

## Forecast usage before reset

Select the provider and store, enter **History in days** from 1 to 90
(default 7), then choose **Usage forecast**. This reads saved data only.
All logins with the same normalized provider label in this store contribute
to one budget. The session history has no per-login byte split. Use distinct
labels for separately billed accounts.

The panel shows the verified byte subtotal, completed sessions, days with
measurements, first opening time and last measured second. The window
ends at the most recent UTC midnight. Today's charges are reflected in
the current balance and are excluded from the historical daily average.
The account summary uses locally recorded expiry dates, including expired
entries and entries without a usable date. The nearest date uses the same
inclusive local calendar as **My proxies**. A recorded expiry cannot confirm
payment, remaining provider credit or the provider's actual billing cycle.

The estimate requires complete local coverage and at least one verified
session ending on each selected UTC day. A session crossing midnight counts
once, on the day of its last measured second. A session crossing either
outer boundary is excluded. No traffic is imputed to missing days.
If coverage is incomplete, inspect the displayed reasons and try a shorter
window with complete records. An unsettled reservation or an inconsistent
clock also prevents a projection against the cap.

The forecast assumes the same average demand until the saved UTC reset.
It adds the projected future bytes to the current charge, using the exact
historical total divided by the number of seconds in the window. An
estimated limit time appears only for a future crossing before reset.
Demand above the cap indicates traffic the gateway would need to refuse.
The hard cap remains in force. Actual usage can differ, especially if
an earlier cap already constrained the measured traffic.

If estimated demand exceeds a positive limit and the gateway is stopped,
**Fill in estimated limit** copies the projected total and saved period
into the form. Review your provider's actual allowance first. Only **Save
traffic budget** and the existing confirmation change the local cap.
No action here buys traffic or changes the provider account.

## Local API

Use the authenticated local route `POST /api/personal/provider-budget` or
`PersonalDesk.handle('provider-budget', body)`. Send just `{"storage":"session"}` to list
available provider labels in that store. The response has only `storage`
and `providers`. Unlock an encrypted store first. Send `provider` and `storage`
together to read the current setting.

```json
{"provider":"Alpha West","storage":"file"}
```

For an optional forecast, add `forecast_days` to this read request.

```json
{"provider":"Alpha West","storage":"file","forecast_days":7}
```

The integer range is 1–90. Requests without this field keep the original
response. A forecast request adds `forecast` with schema
`provider-budget-forecast/1`, UTC Unix times, coverage counts and reasons,
account expiry counts, `payment_status: "unknown"`, and the estimates
`daily_bytes`, `projected_bytes`, `excess_bytes` and `exhaust_at`.
Unavailable values are null. The state is `insufficient`, `no_limit`,
`within_limit`, `at_risk` or `exhausted`. The forecast request cannot
include edits. It contains no account IDs, addresses or credentials.

To set or replace one allowance, use an existing provider in that store and
confirm explicitly. The period is `day` or `month`. The limit is a whole
number of bytes from zero through 9,007,199,254,740,991. Zero blocks new
transfers. One decimal GB is 1,000,000,000 bytes.

```json
{"provider":"Alpha West","storage":"file","period":"month","limit_bytes":1000000000,"confirm":true}
```

To turn off the allowance, omit the period and explicitly submit null.

```json
{"provider":"Alpha West","storage":"file","limit_bytes":null,"confirm":true}
```

Changes require the affected listener to be disconnected and the desk to be
idle. The response includes `storage`, `running`, `enabled` and `budget`.
An unset or disabled budget is null. An enabled one has `period`,
`period_start`, `reset_at`, `limit_bytes`, `used_bytes`, `remaining_bytes`,
`exhausted` and `unconfirmed`. Dates are Unix seconds. A connected
listener also shows `listener.provider_budget` alongside any account
`listener.budget`. The gateway traffic snapshot shows the tighter budget.

While the account panel is visible and a shared budget is active, it reads
`POST /api/personal/listener-status` every 2.5 seconds with an empty JSON
object. The authenticated response contains only `listener` (or `null` when
stopped). This avoids reloading account history for each refresh. The
[traffic saver](media-budget.md) rejects matches before charging either cap.

## Exhaustion and recovery

At the limit the listener cuts off transfers before sending excess bytes.
New HTTP and CONNECT requests receive HTTP 429 and SOCKS5 connections
receive failure code 2. Starting another login with the same exhausted
allowance returns `budget_exhausted`. The gateway never selects another
account to retry the request.

The manager reserves the full provider balance before opening the listener.
It reserves a new period before forwarding its first bytes, including over
an existing tunnel. If the private index is busy during rollover or a save
fails, the affected transfer stops. A later request can try again. A clock
correction back into an earlier charged period blocks reuse of that allowance.

A clean disconnect settles the observed charge and releases unused capacity.
After a crash or a failed final save, the next instance treats the unresolved
reservation as spent and reports `unconfirmed: true` while it applies.
This is a precautionary charge. The usage report never adds it to measured
traffic. For example, raising a 1 GB allowance to 1.1 GB after a crash makes
only 100 MB available for the rest of the period. Restoring an older copy of
the private store can also restore earlier counters.
