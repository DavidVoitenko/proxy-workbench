# Device grants for a private subscription

`proxy_workbench.vpn.sharing.grants` issues, renews and revokes a token for each of
the owner's devices. Each token is bound to selected personal accesses and
their exact revisions. The module serves no requests and opens no sockets.
The application's HTTP adapter calls it for every subscription request.

## Storage

The grants are kept in a dedicated SQLite file,
`<data>/vpn-grants/grants.sqlite3`. This file is separate from the shared
database. Opening an older v1 file for writing adds a private device name
table without rebuilding the grants or journal. A read-only open leaves the
file untouched. On POSIX the directory has mode `0700` and the file `0600`.
A symbolic link, hard link, foreign owner or broader mode stops the
call with `unsafe_path` or `unsafe_permissions`. On Windows, Python 3.11 and
later use [private storage](../phone/device-usage.md#windows-private-storage) on a
fixed local drive with persistent ACLs. Existing ACLs are never rewritten.

The store never writes a token. It keeps a SHA-256 verifier with a domain
prefix. Each write runs in its own `BEGIN IMMEDIATE` transaction on a fresh
connection. As a result, a revocation from another thread or process, or from
an earlier run, applies to the next request.

The first grant with destination rules upgrades the file to v2 in the
same transaction as the issue. Existing grants, device names, tokens and
journal entries survive. Upgrade all readers and writers before using this
feature. Older versions refuse to open a v2 store. A restricted token has
a distinct verifier format so a v1 process already running cannot match it.

## Application interface

```python
from proxy_workbench import vpn_grants
from proxy_workbench.vpn_exits import VpnError

store = vpn_grants.GrantStore(data_dir)

# Owner action: rows are {'id', 'revision', 'storage'} from the personal pool.
issued = store.issue(selection, available=pool.candidates(), ttl=30 * vpn_grants.DAY, confirm=True)
token = issued.take()          # show once to the owner; a second take() raises token_taken

# Every subscription request.
try:
    grant = store.authorize(token, available=pool.candidates())
    pool.approve(grant.rows(), confirm=True)
    exits = pool.resolve()
except VpnError:
    ...                         # answer uniformly; do not echo the token or the URL

store.status()                  # JSON-safe: grants, active count, limit, clock_rollback
store.renew(grant_id, available=pool.candidates(), ttl=7 * vpn_grants.DAY)
store.revoke(grant_id)          # idempotent
store.revoke_all()
store.journal(50)               # newest first
store.activity()                # per-grant summary, read-only (see below)
```

The value of `token` is `pwg_` followed by 43 URL-safe characters, which
encode 256 random bits. `IssuedGrant` and `Authorization` hide private values
in `repr`. `IssuedGrant` and `GrantStore` cannot be pickled.

## Destination rules

Pass the document from `route_policy.Policy.document()` to `issue()` as
`destination_policy`. A missing policy or `None` leaves destinations
unrestricted. An empty rule list blocks all destinations. The store
validates and copies the document at issue time. Renewal preserves the
rules. Revoke and issue a new grant to change them.

```python
from proxy_workbench import route_policy

policy = route_policy.Policy({
    "schema": 1,
    "rules": [{"match": "service.example.test", "action": "allow"}],
})
issued = store.issue(selection, available=pool.candidates(), confirm=True,
                     destination_policy=policy.document())
```

The authorized request can read `grant.destination_restricted` and
`grant.destination_policy()` to get its own copy of the rules. This
snapshot does not check for subsequent revocation. For a live lookup use
`store.destination_policy(grant_id)`. It returns a fresh `Policy` or
`None` for an unrestricted active grant. Missing, inactive or damaged
grants raise `VpnError`. A caller must refuse the operation on an error
or if it cannot enforce the policy for the selected destination.

The private grant row holds the rules and a grant-specific checksum.
The checksum detects missing or changed data, including a policy copied
from another row. It cannot protect against someone who can rewrite the
whole database. Public grant records add only `destination_restricted: true`
when restricted. Status, activity, device labels and the journal never
include the policy document.

## Rules

- **Binding.** If a bound access has a different revision or storage,
  `authorize()` and `renew()` mark the grant `stale` for good. Restoring the
  old revision does not reactivate it. If an access is missing from the
  candidates, the request is refused, but the grant stays active.
- **Lifetime.** `ttl` must be between 60 seconds and 90 days. The default is
  30 days. A renewal sets the expiry to the current time plus `ttl`. Expired,
  revoked and stale grants cannot be renewed. Issue a new grant instead.
  Inactive grants are removed after 30 days. At most 32 grants can be active
  at once (`too_many_grants`).
- **Clock.** The store saves the latest time seen during a write. If the
  clock moves back by up to 5 seconds, the store uses that saved time for
  expiry and usage, even after a restart. A larger rollback blocks both
  new authorizations and delivery of profiles already in preparation. For
  an otherwise active grant, `authorize()` raises `VpnError('denied')` and logs
  `denied_unavailable` without counting a use or changing the expiry.
  `issue()` and `renew()` fail with `clock_rollback`. You can still revoke
  grants. Correct the clock or wait for it to catch up. If the saved time
  is too far ahead, `reset_clock(confirm=True)` revokes every grant and
  then accepts the current time.
- **Refusals.** `authorize()` raises `VpnError('denied')` for every refusal.
  The reason appears only in the journal. The adapter must rate-limit
  repeated failures.
- **Journal.** Each entry contains only a time, an opaque grant ID, a code
  from `vpn_grants.EVENTS` and a repeat count. Entries never contain a token,
  URL, address, access ID or name. Consecutive repeats are combined into one
  entry, and the journal keeps at most 256 entries.

## Manage several devices in Desktop

With VPN preview enabled, open **Sources → Manage device access**.
The list covers only active links served by this Desktop session.
Use **Refresh devices** after issuing a link in VPN setup. Match the last
eight characters of the device ID with the corresponding entry in VPN
setup. The panel omits private names, profile contents, subscription URLs,
credentials and destination names.

1. Select individual devices, all listed devices, or links expiring within
   the next 24 hours. The last option selects devices from the current
   list. A newly issued link cannot be added silently during confirmation.
2. Choose **Shorten access** or **Revoke access** and a journal reason.
   To shorten several links, choose a single UTC deadline at least one
   minute away and earlier than every selected expiry. To extend access,
   use the individual renewal control in VPN setup. Renewal still checks
   access eligibility and ownership.
3. Choose **Preview changes**. Review each device ID, previous deadline
   and proposed result. Editing the selection, operation, reason or deadline
   discards this preview. Nothing is written until you explicitly confirm.
4. Confirm within two minutes. The server checks the selected grant records,
   current subscription session, invitation states and delivery revision
   again. Changes to the reviewed grants, a session interruption or another
   preview can invalidate confirmation. Request a fresh preview if needed.

The grant changes and their journal entries commit together. The results
show the effect on each device, followed by an updated list of active links.
If the reply is lost, review the refreshed list before submitting another
change. Revocation cancels the device's outstanding invitation and prevents
future profile downloads. It cannot remove a downloaded profile or recall a
reply already sent. Neither operation changes saved logins or traffic limits.

## Set hours and a time allowance for one private port

### Desktop schedule and automatic alerts

With VPN preview enabled, open **Sources → Device hours and usage alerts**.
Match the last eight characters of the device ID with the entry in **VPN
setup**. This card reads active single-access grants in the local workspace,
including those with no schedule yet. It does not show names, addresses,
subscription links, destination lists or login details.

1. Choose **Edit schedule** for one device. Select the days on which the
   window opens, the IANA time zone, opening and closing times and the total
   minutes allowed per window. For a full calendar day, start at 00:00 and
   select **Close at the end of the day**.
2. Select **Preview schedule** to compare the current and proposed settings.
   To remove the time restriction, use **Preview removal** instead.
3. Confirm the change within two minutes. Editing any field clears the
   review. A changed grant or schedule requires a fresh preview.
   Stop and reopen an affected personal port to use the new terms.

The CLI and Desktop use the same persistent grant records. Reopening the
workspace reads saved schedules and measured balances for grants that
remain active. A revoked or expired grant stays inactive. A replacement
grant has a new ID and does not inherit the previous device's schedule.
No listener starts automatically.

While Desktop is visible, the card refreshes about every ten seconds when
open and every thirty seconds when collapsed. On returning to the window
it reads the current balances again. An in-app notification and a notice
above the card identify each device that has reached a time or traffic
limit. Unchanged alerts are not repeated on every poll. No operating-system
notification permission is required. With Desktop closed there are no
background notifications.

For an open dedicated port the traffic figure comes from the ceiling pinned
to that exact session. It already accounts for earlier charges. Otherwise
the current measured period includes deductions for unfinished sessions and
overlaps. An unsettled session without a matching live meter is reported as
unavailable. The time balance accounts for the window end, the remaining
minute allowance and earlier grant or device-policy expiry. A missing
measured policy is shown separately. Use [device usage](../phone/device-usage.md)
to configure the byte limit. Removing a schedule leaves that limit intact.

### Command line

The `hours` command applies to a [dedicated personal listener](../gateway/listener-usage.md)
bound to one active device grant and one approved personal access. Use the
grant ID from the local owner's activity report. A subscription URL or token
is never required. Configure a measured device policy before opening the
port. The time limit and the existing byte limit apply together.

For example, allow the port to stay open for up to 90 minutes per window
from Monday through Friday. Each window opens at 20:00 in Kyiv and closes
at 01:00 the following day. Friday's window therefore includes Saturday
until 01:00. The closing instant is excluded.

```sh
python -m proxy_workbench vpn-grants --data "$DATA" hours --id "$GRANT" \
  --timezone Europe/Kyiv --days weekdays --window 20:00-01:00 --minutes 90
```

The command previews the old and proposed settings, the current or next
opening and closing times in Unix seconds, and a `confirmation` value.
Review the change, then repeat the command within two minutes.

```sh
python -m proxy_workbench vpn-grants --data "$DATA" hours --id "$GRANT" \
  --timezone Europe/Kyiv --days weekdays --window 20:00-01:00 --minutes 90 \
  --confirm "$CONFIRMATION"
```

A change replaces the entire schedule. Supply an IANA time zone and at
least one of `--window` or `--minutes`. Choose `all` (default), `weekdays`,
`weekend` or a comma-separated list such as `mon,wed,fri`. The time range
defaults to `00:00-24:00` and the allowance defaults to 1440 minutes.
The cap accepts 1 through 1440 minutes. On a clock change, a missing local
boundary moves to the transition. A repeated opening uses its first
occurrence and a repeated closing uses its last occurrence. The actual
elapsed time still counts against one allowance for the opening day.

To see the current policy and time remaining, omit the change options.
To remove it, preview `--clear` and confirm that separate preview.

```sh
python -m proxy_workbench vpn-grants --data "$DATA" hours --id "$GRANT"
python -m proxy_workbench vpn-grants --data "$DATA" hours --id "$GRANT" --clear
python -m proxy_workbench vpn-grants --data "$DATA" hours --id "$GRANT" --clear \
  --confirm "$CLEAR_CONFIRMATION"
```

The confirmation is bound to the grant record, its private binding, the
current schedule revision and the proposed change. Obtain a fresh preview
after a change or an expired confirmation. The first saved schedule upgrades
the private grant file to schema 3. Older applications cannot enforce the
restriction and refuse that schema. All processes sharing this file need the
updated version.

The application can also supply `listener_hours` when issuing a grant from
the live personal pool. Use exactly one access and the normalized form
`{"timezone":"Europe/Kyiv","days":["mon","wed","fri"],"window":"20:00-01:00","minutes":90}`.
The grant and schedule are saved in one transaction. The journal stores
only the fixed `hours_set` or `hours_cleared` event and grant ID with the
usual time and count.

### What counts

The entire interval from session admission until settlement counts,
including idle time. Reopening the port uses the balance after earlier
local gateway sessions started during this window. A partial final second
is charged as a whole second. An interrupted session counts through its
recorded end. An open session blocks another start. Disconnect when done
to settle the counters. The time balance is separate from traffic limits
and cannot guarantee that the port will accept a connection.

At the earlier of the time allowance or window end, an independent local
timer closes the port and interrupts active transfers, including existing
tunnels. It does not wait for a database read or an interface refresh.
Changing or clearing a policy invalidates an existing listener at the next
grant check. Stop the old listener in **My proxies** and start a new one
to use the updated terms. No port opens automatically.

The rule covers every application using that dedicated port. It cannot
identify the physical device. Other listeners, profile downloads, saved
profiles and direct connections outside Workbench remain outside the
schedule. No operating-system policy or profile is changed.

## Device names for the local owner

Give a grant an optional nickname to help identify the right device before
revoking access. The local interface can read names separately from reports.

```python
grant_id = issued.grant['id']
store.set_label(grant_id, 'Family tablet', confirm=True)
names = store.labels()          # {grant_id: 'Family tablet'}
store.set_label(grant_id, '', confirm=True)
```

- `set_label()` requires explicit confirmation and returns `None`. It accepts
  the ID of any retained grant. A missing grant raises `unknown_grant`.
  Renaming a device never changes the token, selection, lifetime or state.
- Choose up to 40 characters, including at least one letter. Unicode letters,
  decimal digits, spaces, hyphens and parentheses are allowed. Outer spaces
  are trimmed. Only the empty string clears a name. Address and URL syntax,
  control characters, common credential markers and long token-like strings
  raise `invalid_label`. Use a nickname you can safely display. A short
  password can look like an ordinary name.
- `labels()` returns a fresh mapping of IDs to nonempty names. Two devices
  may have the same nickname. Use the ID for all actions. On an older file
  without names a read-only store returns `{}`.
- Names stay in the private SQLite file and the local owner's view. They are
  omitted from `status()`, `activity()`, the journal and CLI output. Revoked,
  stale and expired grants keep their names until the owner clears them or
  the store removes the grant during retention cleanup.

## Device activity

`store.activity(quiet_after=3 * vpn_grants.DAY)` summarises each stored grant
for the owner, for example to show that a relative's device has not fetched
its profile for three days. The call only reads the store and writes nothing,
not even the journal. The result is JSON-safe and holds no token, verifier,
access ID, revision, storage, address or profile content.

For each grant the report gives:

- `state` (`active`, `expired`, `revoked`, `stale`), `expired`,
  `created_at`, `expires_at`, `ended_at` and `renewals`.
- `uses` and `last_success_at`: the total of successful requests and the time
  of the last one. They are kept with the grant and are exact regardless of
  the journal size.
- `idle_for`: seconds since the last success, or since issue if the device
  never succeeded. `quiet` is true for an active grant idle for at least
  `quiet_after` seconds (60 seconds to 90 days, otherwise `invalid_threshold`).
- `denials`: refusal counts by reason (`revoked`, `expired`, `stale`,
  `unavailable`, and `access_changed` for the request or renewal that found
  a changed access and made the grant stale), plus `denied`,
  `last_denied_at` and `last_denial`.
- `history_complete`: true when the journal still holds the grant's `issued`
  entry. Otherwise older refusals have been dropped from the bounded journal,
  and `denials` covers only the retained window.

Requests with an unknown or malformed token cannot be tied to a grant. They
are counted in `unknown_denials` and `last_unknown_denial_at`. The `window`
object describes the journal: `since` (time of the oldest entry), `entries`,
`limit` and `truncated`, which is true once older entries have been dropped.
`clock_rollback` has the same meaning as in `status()`. All times are whole
seconds of the store's effective clock. Grants removed after the 30-day
retention no longer appear in the report.

## Devices that may need attention

~~~sh
proxy-workbench vpn-grants --data DATA attention --days 3
~~~

`--days` accepts a whole number from 1 to 90 and defaults to 3.
The command opens an existing grant store read-only. It never creates
a missing store, updates the clock or writes a journal event.

The report counts completed profile writes recorded by `record_delivery`.
A successful authorization or a denied request cannot reset the age.
A completed HTTP write does not prove that the receiving client applied
the profile. Each active grant counts once. Revoked, stale and expired
grants are omitted. A replacement grant starts its own history even if
the owner reuses the device name. Renewing a grant keeps its history.

| `category` | `days_without_download` | `needs_attention` |
| --- | --- | --- |
| `ok` | Whole days since the last recorded delivery | False |
| `inactive` | Whole days since delivery, at least the threshold | True |
| `never` | Whole days since issue, with complete history and no delivery | True once the threshold is reached |
| `unknown` | Null because a delivery time cannot be established | False |

A day means 86,400 seconds. When the journal no longer covers issuance,
`history_complete` is false. A retained delivery still supplies an exact
latest time. Without it, an incomplete journal gives `unknown`.

In Python, call `device_attention.report(data, days=3)` and join
`devices` to the local view by `grant_id`. The report contains only
opaque grant IDs, categories, ages, flags and aggregate metadata.
`active` gives the number of active grants, `counts` groups them by
category and `attention` counts those at or beyond the threshold with
known history. `at` is the store's effective time in Unix seconds.
The report omits names, paths, tokens, access details and addresses.

The CLI returns code 0 on success. A missing store, unavailable clock,
clock rollback or invalid threshold returns code 1 and a fixed JSON
error. Invalid command syntax returns code 2.

## Maintenance commands

```sh
python -m proxy_workbench.vpn_grants --data DATA status
python -m proxy_workbench.vpn_grants --data DATA activity
python -m proxy_workbench.vpn_grants --data DATA attention --days 3
python -m proxy_workbench.vpn_grants --data DATA journal
python -m proxy_workbench.vpn_grants --data DATA revoke grt_…
python -m proxy_workbench.vpn_grants --data DATA revoke-all
```

These commands do not accept or print a token. Issuing a grant is possible
only through the application API, because it requires the owner's current
selection.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
