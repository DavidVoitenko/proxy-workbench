# Manual selection of personal exits

[Русский](vpn-personal.ru.md) · [Українська](vpn-personal.uk.md) · [Polski](vpn-personal.pl.md) · [Deutsch](vpn-personal.de.md) · [Français](vpn-personal.fr.md) · [Español](vpn-personal.es.md) · [Português](vpn-personal.pt.md) · [Italiano](vpn-personal.it.md) · [Türkçe](vpn-personal.tr.md) · [日本語](vpn-personal.ja.md) · [简体中文](vpn-personal.zh-CN.md)

`vpn_personal.PersonalPool` connects one open [personal desk](personal.md)
to the [private exit model](vpn-foundation.md). It works only with saved
personal checks. It does not import public results, probe an endpoint, start
a process or change a system setting.

## Review a subscription’s original exits

**Version 3.2.0.** Open **Sources → VPN setup** and
choose **Refresh**. Under each active subscription, look at the expiry
time of its oldest eligible check or the number of unavailable exits.
The device can request a smaller list, but every original entry must
still qualify when the server checks the grant. The [Android client’s update timer](vpn-subscription.md#refresh-a-remote-profile-in-sing-box-for-android)
does not run checks in Desktop. Extending the subscription lifetime
does not extend a measurement.

1. Choose **Review original exits** next to the device ID. Workbench reads
   the current grant again, checks the IDs, storage and revisions in
   **My proxies**, and preselects only those entries. It makes no request
   to a proxy or an external service.
2. Review the target and select **Check selected**. The ordinary manual
   check uses the target and traffic budget you chose. Start it only for
   a service you control. A changed revision cancels the request.
3. Refresh **VPN setup** after the check and read the new expiry. If an
   entry was removed, locked, replaced or is in use, correct that problem
   before reviewing again. The app does not substitute another entry.
   A revoked grant must be issued again.

The authenticated `status` response of `POST /api/personal/vpn-preview`
includes `exit_checks` for served grants. `unavailable` counts original
access revisions missing from the eligible list. When it is zero,
`earliest_expiry` is the earliest check deadline in Unix seconds. Otherwise
the deadline is null. The current age limit is 15 minutes. This is a
snapshot. Expiry, quota, credential, policy and connection checks still
apply to every delivery. Rechecking an entry never renews a grant or proves
that a device imported the updated file.

## Track check deadlines

Open **Sources → VPN setup → Track check deadlines** beside one active
device. Desktop rereads local state while that section is open and visible.
Closing it, changing tabs or closing Desktop ends this view. Opening or
closing it sends no proxy checks and changes no timer, approval or device
lifetime. Reopen it for a fresh view after a change.

The list follows the original grant order. Each line identifies an exit by
its ID suffix and revision, shows its current check expiry, then lists
matching personal timers by ID, interval and next attempt. An already
approved timer can cover just part of this device or include other entries.
Each exit counts once when at least one timer can attempt it **before**
both that check expires and the device grant ends. A paused or busy
timer, an unapproved network, a changed profile, a skipped member of a
partial retry and an attempt already in progress give no credit. Service
delays, the profile cooldown and the scheduler’s current wait apply.
A missing or ineligible check has no remaining window.

**Ordinary timers start at 15 minutes. A successful check must be less
than 15 minutes old.** A new ordinary timer cannot prevent the first
gap. For example, a check at 10:00 expires at 10:15. A timer created at
10:01 first becomes due at 10:16 or later. A successful manual check at
10:06 can move that exit’s deadline to 10:21. A due time only predicts a
start. Other work, power saving, traffic limits or a failed check can still
interrupt updates. Review all original exits before a planned download.

### Set up or restore a matching schedule

1. While all original checks qualify, select **Review schedules in My
   proxies**. The app opens **Schedules** for that device. For unavailable
   checks, use **Review original exits** first. System-store entries always
   require manual checks.
2. Review the existing timers. To add one, use a saved profile in the same
   store, or choose **Save check profile** to enter a target you control
   and save its rules. Set an interval at least as long as the profile
   cooldown, then choose **Create a schedule**. Check the target, device,
   interval and original revisions before confirming. This action always
   uses the complete original group in that store. Changing table checkboxes
   cannot change it. For mixed session and file entries, review each store
   separately.
3. After restarting Desktop, unlock the same encrypted file, check the
   entries and issue a new device link. The old link cannot be recovered.
   From the new device review, choose **Resume** on a matching saved plan.
   Only a verified plan with the exact file members can be resumed here.
   Review the wait, pending entries and any new network approval needed.
   Cancelling leaves the timer off. Session timers disappear on exit.
4. Use **Remove** to stop an exact timer. Manage wider plans and stale
   selections under ordinary **My proxies → Schedules**. These are
   independent [personal schedules](personal-schedule.md). Revoking or
   expiring a device link leaves ordinary timers running. Stopping a timer
   never extends device access or removes a service wait.

You can keep **Track check deadlines** open while changing schedules.
Desktop waits briefly for a simultaneous local read before checking your
request. It sends a confirmed change only once. If Desktop stays busy,
reopen **Schedules** to see which changes took effect before confirming
another action. If an original entry changed, review the entries again.

The Desktop owner endpoint uses `exit-schedules` for the local observation,
`exit-schedule-review` for the matching plans and `exit-schedule-start`
for one confirmed create or resume. It rechecks the live grant, delivery
revision, original access identities, storage and profile rules before
accepting a timer. It never uses a device URL to authorize a check.

### Recheck only during this link’s lifetime

**After 3.2.0, from source.** For a shorter interval, select **Review
schedules in My proxies** on an active device and choose **Check every
10 minutes for this link** beside an approved profile. The profile's own
cooldown must be at most ten minutes. The oldest eligible check in the
selected store and the link must both have more than a minute left.
Recheck the original entries first if necessary. Remove a matching
ordinary timer or saved plan before changing modes.

1. Check the target you own, device ID ending, original selections, storage
   and deadline. Attempts can consume metered traffic. Cancel to leave
   the schedule unchanged.
2. On confirmation, Desktop schedules the first attempt in one to ten
   minutes, aiming for two minutes before the earliest expiry when
   possible. The next interval starts when the previous run finishes.
   Quotas, profile cooldowns, other work, network restrictions, power
   saving and service waits can still delay a check. The timer never
   grants access to an expired or failed entry.
3. Choose **Remove** to end it early. If a check is still stopping,
   Desktop shows **Schedule removed** and waits for the check to finish
   before refreshing the available schedules. Requests already sent can
   still complete. The temporary timer cannot follow a renewed, revoked
   or replaced link or restart with Desktop. The scheduler checks the
   current authorization before starting more work. A lost approval or
   changed selection can leave a stopped timer to remove.

The schedule and its queue stay in memory, even with file storage.
Completed measurements and service waits follow the ordinary storage
rules. The device link's lifetime and traffic allowance stay unchanged.
A device cannot start a timer. The authenticated owner action
`exit-schedule-start` requires the extra `device_only: true` in the
reviewed plan with `interval_min: 10`. A regular create request still
requires at least fifteen minutes.

In the [Android refresh experiment](vpn-subscription.md#what-the-android-test-covered),
the owner timer rechecked two synthetic exits before the Android client
downloaded the new profile. Temporary contention when reading the local
status can trigger up to three more reads. The browser never repeats
an approval, save or client request in response to that signal.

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

## Selection by observed exit country

For an operation that needs a country for every approved exit, call
`exits, countries = pool.resolve_countries()`. Both lists follow the exact
approval order. The chooser includes `verified_country` only when the latest
successful HTTPS echo for this login and revision has an unambiguous time,
address family and matching country from [two local country indexes](purchase-history.md#cross-check-the-measured-exit-country).
The normal freshness limit applies. A provider label, the proxy's entry
address, a single local lookup or an earlier success cannot fill a gap.

The pool checks the entire selection before retrieving credentials. It
then verifies that the country, check time, profile and address family
are unchanged. If any observation is missing or changed, the operation
returns no exits and raises `country_unverified`. An otherwise valid
approval remains usable for ordinary operations. A revoked or expired
approval still invalidates the whole selection.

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
| `country_unverified` | Review the latest HTTPS exit checks and local country sources for all selected accounts |
| `approval_expired` | Discard the whole selection and obtain new approval |

## From import to a private configuration

1. Open **Sources → Add my proxies**. Paste four-field `ip:port:user:pass`
   lines, proxy URLs, a labeled provider message or a supported JSON document.
   See the [personal importer](personal-import.md) for table headings and
   the Proxy-Cheap and Proxy-Seller formats. A four-field line defaults to
   HTTP. In a URL, encode a literal `@` in the password as `%40`. In a JSON
   field or labeled message, `%40` remains three characters.
2. Review the counts and rejected lines. Choose storage and confirm the import.
   Two logins at the same host and port are separate accounts. Choose them
   by access ID and revision. The **My proxies** list displays addresses.
   The VPN chooser and format report omit hosts, usernames and passwords.
3. In **My proxies**, check the selected accounts against a target you have
   permission to use. This step makes network requests. Import alone grants
   no access to the VPN pool.
4. In the [VPN preview](vpn-preview.ru.md), select eligible accounts and
   confirm ownership. Check the configuration with the pinned core or review
   [device export compatibility](vpn-devices.md). The configuration and
   private provider include credentials. Device exports omit credentials
   by default and require separate confirmation to include them. Protect
   files that contain passwords. Exporting a profile leaves the host tunnel off.

For plain JSON, supply an array of records or put the array under the sole
top-level key `proxies`. Each record requires `protocol`, `host` and `port`.
Supply both `username` and `password` for authentication, or omit both.
Supported protocols are `http`, `https`, `socks5` and `socks5h`. Extra fields,
partial credentials and conflicting passwords for the same access reject the
whole document. These fictional examples illustrate the input shape.

```json
{
  "proxies": [
    {"protocol":"http","host":"edge.invalid","port":8080,"username":"demo-one","password":"example-1"},
    {"protocol":"socks5h","host":"relay.invalid","port":1080,"username":"demo-two","password":"example-2"}
  ]
}
```

## What the checks establish

- **Import and export.** Run `python -m unittest tests.test_vpn_personal_path131`
  from the checkout. The three tests import 13 synthetic accounts, including
  different logins at a shared endpoint. They substitute successful network
  measurements and exercise the real session store, history, selection,
  approval and renderers. They compare complete endpoint and credential
  tuples in the core configuration, private provider and Clash export,
  including TLS verification for HTTPS. They also check redaction.
- **Syntax.** In a separate check on macOS ARM64, SHA-256-verified Mihomo
  v1.19.35 accepted the three core configurations and three Clash exports
  through `-t` on standard input and rejected malformed JSON. The sandbox
  denied network access. No tunnel was started. This check is separate
  from the unit tests and cannot establish reachability.
- **Traffic.** Previously recorded [diskless Linux ARM64](vm-lab.md) runs
  exercised a real guest TUN with synthetic loopback responders and no
  network adapter. Rechecking the original serial captures with their run
  nonces reproduced the four results below. These were separate guest
  fixtures. None used a real provider account or a host tunnel.

| Guest experiment | Verified result |
| --- | --- |
| [HTTP CONNECT](vm-lab.md#repeat-the-offline-tun-experiment) | Three deliveries across provider replacement and configuration reload, with the same sampled PID and interface index. |
| [HTTPS](vm-lab.md#separate-https-exit-trust-experiment) | Delivery with the test CA, fatal TLS alert with a foreign issuer, then delivery after restoring the trusted certificate. |
| [SOCKS5](vm-lab.md#separate-guest-tun-exit-authorization-experiment) | Authenticated delivery, explicit password refusal with zero application bytes, then delivery with the valid credentials. |
| [SOCKS5h](vm-lab.md#separate-socks5h-domain-forwarding-experiment) | Three domain CONNECT frames, two deliveries and one host-unreachable refusal. The configured DNS upstream received zero queries. |

The core represents SOCKS5 and SOCKS5h with the same SOCKS5 provider type.
The domain test mapped a synthetic proxy hostname to guest loopback and
used the core's TUN DNS mapping for the destination. The receiving fixture
verified the exact destination name and port in each CONNECT. This covers
name forwarding in that setup. It cannot confirm how an external provider
resolves names or how an arbitrary device handles DNS.
