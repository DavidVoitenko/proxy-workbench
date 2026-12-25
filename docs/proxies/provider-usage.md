# Measure personal gateway usage by provider

To check a provider bill, select a provider, its storage and the completed
billing interval. The local meter counts the bytes forwarded by the
[personal gateway](personal.md) in both directions. It makes no requests to
a provider, a target or a billing service.

## Compare an invoice in the desktop app

In **Sources**, choose **Check provider usage**. Select the store and the
provider label used when the connection started. Enter both UTC boundaries
and the exact number of bytes from the provider. A session ending this
second can be included from the next second onwards. Refresh the form to
set the end to the current time.

A positive difference means that the invoice counts more bytes. A negative
difference means the local meter counts more. The failed subset is already
included in the total. If the available history starts later, select the
displayed start time only if you have an invoice for the shorter interval.
The report withholds comparison for incomplete coverage. The optional JSON
download omits the label, addresses and credentials.

## Read the local summary

Send an authenticated `POST /api/personal/provider-usage` or call
`PersonalDesk.handle('provider-usage', body)`. Use exactly four fields.

```json
{"provider":"Alpha West","storage":"file","start":1700000000,"end":1700086400}
```

- Choose `session`, `system` or `file`. Unlock the encrypted file first.
  Each request covers one store. A session store starts empty on app restart.
- Supply the provider label **as it was when the port opened**. You can
  enter it manually after renaming or deleting an account. Case, extra
  spaces and Unicode compatibility forms use the same matching rules as
  [provider limits](provider-limits.md). All matching logins in that store
  contribute. Use distinct labels for separately billed accounts.
- Supply integer UTC Unix seconds. The start is inclusive and the end
  exclusive. The end must be no later than the current time.

For example, one successful request and one failed request could give this
summary.

```json
{
  "schema": "provider-usage/1",
  "storage": "file",
  "start": 1700000000,
  "end": 1700086400,
  "observed_from": 1699999900,
  "state": "complete",
  "sessions": 1,
  "requests": 2,
  "errors": 1,
  "uploaded_bytes": 400,
  "downloaded_bytes": 1100,
  "gateway_bytes": 1500,
  "failed_bytes": 350,
  "reasons": []
}
```

`gateway_bytes` equals uploads plus downloads. The 350 bytes spent on the
failed request are **already included**. `errors` follows the
[gateway meter](../gateway/gateway-stats.md), including HTTP 4xx and 5xx responses.
A failure before forwarding can cost zero measured bytes. Transfers stopped
by a local budget or shutdown contribute their forwarded bytes to the
directional totals. They are separate from errors. HTTPS tunnels remain
opaque. Negotiation, TCP overhead, retransmissions and independent proxy
checks are outside this meter.

## Decide whether the period is comparable

A session runs from opening the listener to stopping it. Each summary
includes only verified sessions fully inside the requested interval.
The final second of a session is included, so choose an end at least one
second after the stop timestamp. The meter never prorates a session that
crosses a billing boundary.

- `complete` means the retained local records cover the requested period for
  this label and storage. Confirm that these logins and dates match the bill.
  Copy `start`, `end`, `uploaded_bytes`, `downloaded_bytes` and `failed_bytes`
  to the corresponding `usage` in [provider audit](provider-audit.md), and add
  the provider's independently obtained `billed_bytes`.
- `partial` gives the subtotal from whole verified sessions only. Do not
  present it as a complete invoice comparison.
- `no_data` means there is no session evidence for this interval. Zero
  counters in this case cannot establish zero expenditure.

| Reason | Meaning |
| --- | --- |
| `no_sessions` | No verified whole session contributed. |
| `history_start` | The requested start predates the first retained session for this label. Use `observed_from` only if you can also obtain a bill for that shorter interval. |
| `session_overlap` | A session crossed a boundary. Choose an interval containing the whole session or use independent counters. |
| `unfinished_session` | A listener is active or its final settlement is missing. Stop an active listener and query again. After a crash the exact amount remains unknown. |
| `unverified_session` | The clock or counters could not substantiate usage. |

The response omits provider names, sites, account IDs, addresses, headers
and credentials. `observed_from` is the earliest retained session start for
the chosen label, or null if unknown. Invalid input returns `invalid_request`
or `invalid_providers`. A locked file returns `vault_locked`. An unreadable
usage table returns `unavailable`.

## Storage and recovery

A labelled listener records an unfinished marker before accepting traffic.
A successful stop settles its aggregate once, in the same private database
transaction as the account traffic counter. Retrying shutdown cannot append
the same session again. Traffic reservations and historical lifetime totals
supply no dates or direction split, so they never enter the subtotal.

The store retains up to 4,096 completed sessions across providers plus
unfinished markers. A marker without a proven end prevents a claim of
complete coverage for overlapping or later intervals. No per-request log
is persisted. The usage table contains a digest of the normalized label,
session times, counts and a verification flag. A label digest can be guessed
from known names. Use `file` for encryption of the entire private index.
The system store protects credentials in the password store and keeps
metadata in the local private index. Neither mode writes usage into the
main results database. Accounts without a valid provider label still have
their normal gateway and byte limits but contribute no provider sessions.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
