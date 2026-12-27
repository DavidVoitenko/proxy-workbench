# Limit simultaneous private checks and gateway connections by provider

Use a provider limit when several entries in **My proxies** share one
provider's connection allowance. Give the entries the same provider label.
Manual checks, [scheduled checks](personal-schedule.md) and clients of the
personal loopback gateway share one allowance for that provider in this desk.
The public gateway, public scans, provider synchronization and other instances
of Workbench have separate limits.

## Remember a limit

The default **This session** option keeps limits in memory. Closing a tab
leaves them in effect until the app exits. To reuse a limit after restart,
unlock your [encrypted file](../program/storage.md), select **Encrypted file** in
**Provider limits** and save. This option is available for provider names
already present in that file. A session-only entry cannot create a saved
limit for a provider missing from the file.

After restarting, unlock the same file. The next check applies saved limits
automatically, even without opening the limit editor. Locking the file hides
its settings and leaves only session limits active. If both stores set a
limit for the same provider, the smaller one applies across all matching
entries. For example, a saved limit of 2 and a session limit of 5 allow
two simultaneous checks, two gateway connections or one of each. Resetting
the session limit leaves the saved 2 in effect. To remove both, reset each
storage choice separately.

The saved table inside `personal.pwv` contains a digest of each normalized
label and an integer ceiling. It uses the existing encrypted file format.
No new plaintext settings file is created. Older encrypted files have no
saved limits until you explicitly save them. The system password store is
not a destination for these settings.

The desk runs at most eight private checks at once. For example, with
**Alpha** set to 2 and **Beta** to 1, two Alpha checks and one Beta check can
run together. Five slots are still available to other providers. A full
provider waits for its own slot without preventing other providers from
starting. A queued check opens no connection.

When a selected provider has a limit, eligible providers take turns, with
entries kept in selection order within each provider. Unlabelled entries
share the global ceiling. Manual checks also alternate providers when one
provider could fill all available slots. In that case, the last slot goes to
a different waiting provider if possible. Otherwise, without an applicable
limit, checks start in selection order. The existing cooldown, quarantine, local rules,
target backoff and request pacing still apply. Stopping a check cancels
active work and drops waiting entries without recording them as failures.
The setting never rotates credentials, changes the selection or retries
a refused request.

## Personal gateway

Open **Sources → My proxies** while a private gateway with a provider
limit is running. The counters show active gateway clients, checks using
the same limit, queued clients and timeouts. Use **Refresh** for a new
snapshot. A check skipped for lack of capacity or an expired credential
is listed separately from check failures.

The personal gateway uses the checked login selected at connection time.
The provider label identifies the allowance, regardless of the destination
site. With a limit of 1, an open tunnel keeps another gateway client and
checks of other logins from the same provider waiting. Checks for other
providers can still run. The existing ceiling of eight checks stays in force.

If gateway clients occupy or are waiting for all available slots for 15
seconds with no check running for that provider, the current run skips the
remaining checks of that provider together. The wait restarts after a check
gets a slot. A slow check already running for that provider does not count
toward this wait. The desk also rechecks the local calendar date before
opening the credential store and skips entries that expired in the queue.
Both cases preserve prior results and record no proxy failure. In the
personal list response, `progress.skipped` includes these entries and
`progress.total` excludes them. The counters `progress.gateway_wait_skipped`
and `progress.expired_skipped` appear when applicable. Scheduled runs
include these entries in their skipped count.

Clients wait in arrival order for up to 15 seconds within the existing
30-second handshake deadline. They count toward the listener's 24-client
ceiling. The per-proxy ceiling remains 16. With no provider limit, the
listener admits clients under those existing ceilings without queuing.
The listener reserves a slot before resolving the upstream or reading its
credentials and holds it through the relay. The normal expiry, local rules,
vault revision and traffic checks still apply. A queued client that disconnects
or times out releases its place. A queue timeout returns HTTP 502 or a SOCKS
failure without contacting the provider. Disconnecting the listener cancels
queued and active clients.

While waiting, closing the connection or shutting down its sending side
cancels a request, even if its body is still buffered. A large upload can
pause transport reads and hide a disconnect. The listener declines a queued
request in this state without buffering more data. Clients that need to
send a large body should wait for provider capacity before uploading.

Changes to limits or the unlocked file affect new admissions. Reducing the
limit leaves existing connections open and blocks new admissions until
capacity returns. Each check run refreshes the listener's allowance from
the current provider labels. A damaged saved setting blocks new connections
for affected providers while the damaged file and matching labels apply.

In responses to `POST /api/personal/connect` and `POST /api/personal/list`,
`listener.provider_queue` reports the effective `limit` (null when unset,
0 when blocked), admitted clients in `active`, active same-provider checks
in `checks`, waiting clients in `queued`, and whether the allowance is full
in `limited`. The `timed_out` counter covers queue timeouts since this
listener started. The counters contain no provider label, upstream address,
destination or credentials.

## Local API

Use the authenticated local GUI route `POST /api/personal/provider-limits`.
Read it with `{}` to get the current provider labels and queue. Replace
the session limits while idle with the following request.

```json
{"limits":{"Alpha":2,"Beta":1}}
```

Omitting `storage` is equivalent to `"storage":"session"`. Send
`{"limits":{}}` to clear session limits. For the unlocked encrypted file,
send `{"storage":"file","limits":{"Alpha":2}}` to replace its limits or
`{"storage":"file","limits":{}}` to clear them. Each replacement affects
only the chosen store, including any previously hidden limits in that store.

A response during a check might look like this.

```json
{
  "providers": ["Alpha", "Beta", "Gamma"],
  "limits": {"Alpha": 2, "Beta": 1},
  "global_limit": 8,
  "running": true,
  "active": {"Alpha": 2, "Beta": 1, "Gamma": 5},
  "queued": {"Alpha": 4, "Beta": 5, "Gamma": 4},
  "limited": ["Alpha", "Beta"]
}
```

- `providers` lists available labels across open stores. Unicode compatibility
  forms, capitalization, leading and trailing spaces and repeated whitespace
  do not split a provider into multiple allowances. Use the spelling returned
  by this route. Empty, unsafe and address-like labels are omitted.
- `active` and `queued` give nonzero check counts for visible labels. They omit
  unnamed entries. `limited` lists providers with waiting checks and a full
  allowance, including slots held by the personal gateway. Other queued
  entries may be waiting for the global ceiling.
- `limits` always shows the effective limits. While the file is unlocked,
  responses additionally include `file_unlocked: true`, `file_providers`,
  `file_limits`, `session_limits` and `file_limits_invalid`. Use the separate
  maps to edit each choice. Use `file_providers` for file saves. A name
  removed from the file and later restored matches its previous saved
  ceiling unless the settings have since been replaced.
- Supply at most 1,000 limits with integer values from 1 through 8.
  Unknown names, duplicate normalized names, extra fields, booleans and
  fractional values are rejected. A rejected replacement changes nothing.
  While checks or provider synchronization are running, writes return HTTP
  409 with `busy`. Reading the queue remains available.

## If saving or loading fails

A locked file refuses writes with `vault_locked`. A changed file or a failed
encrypted save can relock the file. Reopen it and check the last saved
values before retrying. No failed save falls back to another store.

If `file_limits_invalid` is true, the app blocks checks of file entries and
other entries sharing their provider names. Unrelated session checks remain
available. Explicitly reset the encrypted limits and enter them again.
An incompatible settings table may also refuse reset. In that case recover
a known good encrypted backup using the [storage guide](../program/storage.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
