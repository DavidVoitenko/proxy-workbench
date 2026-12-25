# Share a traffic budget across personal logins

Use a provider budget when several personal logins draw on the same
allowance. Give them the same provider label in **My proxies** and choose
one storage location. No provider budget is enabled by default.

The personal gateway counts forwarded bytes in both directions from the
moment the budget is enabled. It counts HTTP headers and bodies, opaque
tunnel traffic and bytes on failed requests. It excludes upstream
negotiation, network overhead and other applications. See
[gateway counters](../gateway/gateway-stats.md) and [provider usage](provider-usage.md)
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
- The existing [cumulative account budget](../gateway/traffic-budget.md) still applies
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

## Estimate one quota across stores

Open **Sources → My proxies → Shared quota across stores** when the same
plan pays for logins in different stores. This is a one-time estimate.
Each gateway still enforces its own saved limits. It cannot stop another
store when their combined usage reaches the amount entered here.

1. Unlock the encrypted file first if needed. Select 2–128 logins from at
   least two stores. Match the storage, provider label and `personal-`
   suffix against your records. No login is preselected. Matching labels
   do not establish that the plans match. Only use logins sharing one
   traffic allowance, counting uploads and downloads in the same way.
2. Enter the start and next reset of the **current** period in UTC,
   up to 366 days. The calendar month is prefilled. Use one period for
   every login and for the figures you enter. Stop active transfers and
   allow the last second of a completed session to pass.
3. Enter the **total plan limit** in decimal GB. Choose **Remaining** and
   enter the current balance once, or choose **Usage outside selection**
   and enter all usage during this period outside the selected journals.
   Include other apps, unselected logins and earlier usage such as a
   previous app session. Enter zero only if you know it was zero.
   Both fields accept a dot or comma and up to nine fractional digits.
4. Choose **Usage forecast**. Check the timestamp, each login's verified
   bytes, combined gateway traffic, remaining quota, estimated daily use,
   demand at reset, excess and estimated time of exhaustion. Change the
   selection or period to clear the reading. **Refresh** starts a new
   selection. Closing the panel discards the inputs and results.

For example, if the allowance is 6 GB and two selected logins used 1 and
2 GB, a remaining balance of 2 GB means 4 GB used in total. The 1 GB
difference is outside the measured subtotal. It may include differences
in metering or delayed updates. Entering 1 GB of outside usage instead
gives the same result. At the midpoint of the period, continuing at this
pace would require 8 GB by reset, 2 GB above the limit.

### What the estimate can establish

The gateway records label-bound, whole sessions. The panel omits
unlabelled, removed and locally expired entries, locked stores and
unresolved managed connections. A readable System index needs no keychain
lookup. This panel never checks a password, contacts a provider, saves
a group or verifies the provider's plan, billing dates or payment.

The local subtotal uses verified uploads plus downloads from the start
through the last complete second. Failed bytes are already included.
Lifetime traffic is used only to check the retained journal. The estimate
does not add saved gateway balances, reservations, provider snapshots or
invoice imports. They can cover different periods or repeat the same
usage. Open, unverified, unassigned or boundary-crossing sessions, changed
bindings, missing sessions and lifetime mismatches prevent a combined
estimate. A dash means unknown. The panel also withholds the total if
selected sessions appear to be copies or the entered balance implies less
usage than was measured. Check the journals and the provider's readings.
Matching times can also occur by coincidence. Always exclude restored
copies yourself.

The rate is total usage, including the amount outside the selection,
divided by elapsed seconds in the period. Estimated demand assumes this
same rate through reset. The estimated limit date appears only for a
future crossing before reset. A zero balance is already exhausted.
This estimate cannot predict a change in demand or access expiry.

### Authenticated combined quota requests

Use the local owner route `POST /api/provider-ledger`. First send
`{"action":"combined-options"}`. The `combined-quota/1` response contains
`issued_at`, `expires_at`, `unavailable` stores and `accounts`. Use the
returned `issued_at` and exactly the selected `storage` and `key` pairs.
For example, replace the illustrative keys and times below with current
values. Times are Unix seconds and byte amounts are nonnegative integers
up to 9,007,199,254,740,991.

```json
{
  "action": "combined-forecast",
  "issued_at": 1781568000,
  "accounts": [
    {"storage": "session", "key": "11111111111111111111111111111111"},
    {"storage": "system", "key": "22222222222222222222222222222222"}
  ],
  "start": 1780272000,
  "reset_at": 1782864000,
  "limit_bytes": 6000000000,
  "remaining_bytes": 2000000000
}
```

Replace `remaining_bytes` with `external_bytes` for the other input mode.
The response includes `as_of`, per-login `accounts`, `totals`, `forecast`
and `reasons`. Unavailable totals and forecasts are null. Refresh after
ten minutes, a desk restart, a file relock or any change to a selected
login. Do not reuse a previous outside amount with a new selection.

## Review account readiness and set warnings

Open **Sources → Account readiness and quota alerts** before checking
personal entries or starting the gateway. Choose a storage location.
Each provider shows its shared allowance once. Expand a login to see its
own daily or monthly allowance, cumulative login limit, recorded access
expiry and the first and last measurements. **Open shared budget** and
**Open this account** go to the corresponding controls. Opening a report
or a budget never changes your proxy selection, starts a check or makes a
payment.

The report uses the private gateway ledger over the last 1–90 rolling
days. It counts only verified whole sessions. A missing day, unfinished
session, truncated window or unverified counter prevents a rate estimate.
Unattributed sessions count toward the shared provider usage and prevent
an unsupported projection for individual logins. A low remaining balance
can still be reported directly from a meter without an estimated date.
The predicted time assumes unchanged demand. Eligibility for a check and
actual connectivity depend on separate rules. A gateway quota does not
meter private checks. The cumulative limit reflects the saved setting,
even if you override its enforcement for one connection.

Warnings are optional and off by default. Choose a remaining percentage
from 1 to 99, a lead time from 1 to 744 hours and the history length.
The defaults are 15 percent, 24 hours and 7 days. Save and confirm for
the selected store. A warning appears when the remaining percentage is at
or below the threshold or the estimated exhaustion time falls within the
lead time. Exhausted limits and unconfirmed balances also receive attention.
Access expiry is shown for context and does not generate another renewal
notice. These are local warnings in **Sources**, without remote or OS
notifications. The visible page refreshes counts every minute and on local
account or provider changes. The counts omit locked encrypted stores.

Choose **Mute until reset** on an individual warning to suppress just that
meter until the next UTC budget window. For a cumulative limit there is
no date reset, so the mute applies to the current limit amount. Use
**Restore warning** to undo it earlier. Muting does not replenish or
disable a cap. Review the report to see muted meters. Session preferences
end when Workbench closes. System and encrypted-file preferences and mutes
are saved in their corresponding private indexes.

### Plan one gateway session

In **Account readiness and quota alerts**, choose the store and find
**Plan one gateway session**. Select the provider and enter the combined
upload and download volume for one session. Use decimal GB, a dot or
comma, and up to nine fractional digits. The range is 0.000000001 to
9007199.254740991 GB. Each edit recalculates from the open report,
without a request, reservation, charge or change to your limits.

Match each `personal-` suffix to the login in the report. The first
limit is the smallest confirmed remaining amount among the shared
provider window, that login’s window and its saved cumulative limit.
All ties are shown. Each row compares the whole planned session with
that amount. An exact fit leaves zero. **Do not add rows together.**
For example, with 2 GB shared and 1 GB left on a login, a 1.2 GB
session is short by 0.2 GB on that login. Every other row still uses
the same 2 GB shared figure.

The comparison uses current local counters even when there is too little
history to estimate future demand. It cannot verify the provider’s
balance, payment or access. No local limit means there is no measured
ceiling to compare with. An expired login, an unresolved reservation
or an uncertain balance prevents a fit result. This also applies to an
active gateway on the login or on any login using the same shared cap.
Refresh after it stops. A missing expiry date does not verify access.

Refresh after any usage or change. Desktop clears results on detected
account, provider or private port changes, after ten minutes, or at the
next local or UTC midnight, whichever comes first. Refreshing, switching
stores and closing the panel discard the entered amount. The existing
warning count continues to refresh independently.

### Local warning actions

Use the authenticated **POST** route `/api/provider-ledger`. The original
ledger requests without an `action` field are unchanged.

| Action | Additional fields | Result |
| --- | --- | --- |
| `quota-alerts` | None | Active warning counts by storage, without labels or login IDs |
| `quota-watch` | `storage` | The current `provider-quota-watch/1` report with settings, groups, accounts and meters |
| `quota-settings` | `storage`, boolean `enabled`, integers `percent`, `hours`, `days`, `confirm: true` | Saved preferences and refreshed report |
| `quota-snooze` | `storage`, current meter `window_id`, boolean `snooze`, `confirm: true` | Updated mute and refreshed report |

Use `session`, `system` or an unlocked `file`. Times are Unix seconds.
The short window identifier ties a mute to the selected store's meter
and period. A stale window requires refreshing the report. In the watch
report, `running` identifies an active login. When a cumulative limit,
hold or counter exceeds the exact integer range of Desktop, that meter
is `unconfirmed` and its limit, used and remaining byte fields are null.
The planned volume stays in the browser.

## Forecast usage before reset

Select the provider and store, enter **History in days** from 1 to 90
(default 7), then choose **Usage forecast**. This reads saved data only.
All logins with the same normalized provider label in this store contribute
to one shared budget. Use **Traffic by account** to see separate logins,
including multiple accounts with the same provider label.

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

## Traffic by account

Open **Sources → Traffic by account**. Pick a store and a provider label,
then select a window of 1–90 days. You can enter a previous provider label
to see historical sessions after a rename. Expand a login for measured
uploads, downloads, the failed subset, first and last measured seconds,
current allowances, local expiry and estimated demand. The report uses a
rolling window ending at the current second. A session ending this second
can contribute from the next second onwards.

The `personal-` suffix corresponds to the entry name in personal exports.
The short account code distinguishes separate logins and follows a managed
row through a provider credential rotation. A removed row stays in the
retained history as an archived account. Reimporting the same address or
giving another login the same label does not transfer its history. Where
available, the source column shows the adapter and the local connection
code recorded at session start. It never needs a password or API key.

The gateway records the login, revision and source alongside the session
marker before accepting traffic. The existing provider report still counts
all whole, verified, finished sessions. Rows without a reliable login link,
including older sessions, appear separately in **Traffic without an account
link**. They never enter a login subtotal, even when only one login remains.
Failed traffic is already part of measured traffic. Unfinished markers and
sessions crossing the window boundaries prevent a claim of full coverage.
Lifetime usage comes from the existing per-entry meter. Its undated bytes
are never assigned to the selected window. A per-login projection requires
complete measured days and no unattributed sessions in the selected window.

Choose **Edit limit and expiry** for a stopped login. Enable a separate
daily or monthly UTC budget, enter decimal GB and optionally specify the
last local date of access. Zero blocks transfers. Disable the separate
budget to remove that cap. Confirm the login, amount, period and expiry
before saving. This changes only the selected entry and its login budget.
The expiry uses the existing **My proxies** field and renewal notices.
An expiry date is not evidence that an invoice was paid.

The gateway applies the smaller remaining balance on every forwarded
write. Shared and login budgets keep their own periods and rollover
reservations. The pre-existing lifetime and device ceilings also apply
when enabled. Turning off lifetime enforcement at connection time cannot
disable a periodic cap. An unresolved hold remains a conservative charge,
separate from observed bytes. Editing an allowance preserves the charge
from its unexpired window. The account ID and both meter bindings are
local to the chosen storage.

### Authenticated account report

Send `POST /api/provider-ledger` with `{"storage":"session"}` to list
current provider labels, including expired logins. Use `system` or an
unlocked `file` for the other stores. To read a label, send the following.

```json
{"storage":"session","provider":"Alpha West","days":7}
```

The `provider-ledger/1` response includes `accounts`, `archived`,
`unassigned`, `total`, `shared_budget` and UTC timestamps. A row provides
the opaque `account_id`, current `revision` and settings `version` for an
edit. Include those three unchanged fields with the original read request,
`period` (`day` or `month`), integer `limit_bytes` (or null to disable),
`expires` (YYYY-MM-DD or an empty string), and `confirm: true`. A stale
revision or version requires reloading the account before an edit.
No endpoint address, login name, credential reference, request path or
remote billing data is included.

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
[traffic saver](../gateway/media-budget.md) rejects matches before charging either cap.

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

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
