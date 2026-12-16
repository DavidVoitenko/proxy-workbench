# Manual selection of personal exits

`vpn_personal.PersonalPool` connects one open [personal desk](personal.md)
to the [private exit model](vpn-foundation.md). It works only with saved
personal checks. It does not import public results, probe an endpoint, start
a process or change a system setting.

## Integration

Keep one pool per desk. Call its synchronous methods from the local application.
They share the desk lock with imports, edits and vault transitions.

1. Call `pool.candidates()` for the chooser. Each row has `id`,
   `revision`, `storage`, `provider`, `country`, `latency_ms` and `checked_at`.
   When available, `exit_quality` contains only the network type and the
   local denylist result from the [latest private observation](personal-history.md).
   These can change on the next connection. They never authorize a selection.
   The ID is an opaque personal access ID. The timestamp is Unix seconds.
   Country and latency can be null. A provider label can be blank. Keep
   credentials out of this user-entered label. The chooser suppresses
   address-like and token-like syntax. It never fetches a password to
   populate the list.
2. Ask the owner to select 1–30 distinct records and confirm ownership.
   Call `pool.approve(selection, confirm=confirmed)`, passing only `id`,
   `revision` and `storage` for each record. Only the boolean `True` confirms.
   The result is a detached copy of these three fields per record in selection
   order. Every approval attempt clears the previous selection. Provider
   names, countries, tags and import flags cannot grant consent.
3. Immediately before a private core operation, call `pool.resolve()`.
   Use the resulting list of `Exit` objects only for that operation.
   These objects can contain credentials. Never return them to the browser,
   save them as application state or write them to diagnostics. The pool
   retains only opaque approval information in memory.
4. Call `pool.revoke()` on cancellation, lock and shutdown. A new pool starts
   empty. The supervisor must stop any active process and discard materialized
   configurations when access is revoked. This adapter cannot withdraw a
   configuration already given to another process.

## Eligibility and invalidation

Each unlock of an encrypted file gets a new in-memory identity. A device grant from the previous unlock no longer works, even if a restored backup repeats the same record, revision and timestamp. Confirm the new selection before issuing another grant. This check uses no password or password-derived value.

An access must have a successful latest check less than 900 seconds old
(the application admission default), with no future timestamp, expiration,
quarantine, exhausted traffic limit or local denylist match. Local clock
time is rechecked after credential retrieval. The adapter checks only
recorded usage. Accounting for subsequent transfers belongs to the caller.

Approval binds the access revision, endpoint and credential reference to the
open storage session. Rotation, deletion, reopening the encrypted file,
a failed check, unavailable credentials or a duplicate exit invalidate the
whole group on revalidation. There is no substitute exit. A vault can become
unavailable between observations. For example, an OS keychain may first
report a lock when asked for a credential. The caller must handle this as
a refusal and relay lock events to `revoke()` immediately.

Only fixed `VpnError.code` values cross this boundary.

| Code | Action |
| --- | --- |
| `confirmation_required` | Obtain explicit confirmation for the selection |
| `invalid_selection` | Refresh the chooser and review the exact records |
| `unavailable` | Check the personal desk and local rules before retrying |
| `approval_required` | Select and approve the pool |
| `approval_expired` | Discard the whole selection and obtain new approval |

## From import to a private configuration

Use the [personal importer](personal-import.md) for four-field
`ip:port:user:pass` lines, proxy URLs, labeled messages and supported JSON
records. A missing scheme means HTTP. URL credentials use percent encoding.
In a separate JSON password field or a labeled message, `%40` is literal.
Two logins at the same host and port are separate accounts. Select them by
access ID and revision, never by the display address alone.

The private core configuration and provider file include the credentials
needed by each selected account. A device export requires separate consent
to include credentials. Neither the VPN chooser nor the format report
contains the proxy hostname, login or password. Keep exported files private.

The core represents both SOCKS5 and SOCKS5h as SOCKS5. The
[isolated SOCKS5h experiment](vm-lab.md#separate-socks5h-domain-forwarding-experiment)
checks domain forwarding with an explicit TUN DNS mapping. A valid import or
a successful configuration render alone cannot establish where DNS runs.
