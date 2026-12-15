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

## Local API

Use the authenticated local route `POST /api/personal/provider-budget` or
`PersonalDesk.handle('provider-budget', body)`. Send just `{"storage":"session"}` to list
available provider labels in that store. The response has only `storage`
and `providers`. Unlock an encrypted store first. Send `provider` and `storage`
together to read the current setting.

```json
{"provider":"Alpha West","storage":"file"}
```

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
