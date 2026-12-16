# Device subscriptions

The default endpoint is local. For a separate, explicitly enabled HTTPS
listener and one-time QR invitation see [Private network sharing](vpn-share-tls.md).
It does not expose the desktop or control API.

`proxy_workbench.vpn_subscription.Subscriptions` delivers one owner-approved
profile to a client running on the same computer. It combines
[device grants](vpn-grants.md), the [personal pool](vpn-personal.md) and the
[device exports](vpn-devices.md). This first version listens only on
`127.0.0.1`. It does not serve the LAN, resolve names or change routes.

## Application interface

```python
from proxy_workbench.vpn_subscription import Subscriptions
from proxy_workbench.vpn_exits import VpnError

subs = Subscriptions(desk)            # opens no socket and creates no file

# Owner action. The selection rows come from PersonalPool.candidates().
answer = subs.issue(selection, kind='sing-box', ttl=7 * 86400, confirm=True)
answer['grant']                       # public grant: id, state, expires_at, selection, uses...
answer['url']                         # http://127.0.0.1:<port>/sub/<token>, shown once

grant_id = answer['grant']['id']
# Ask for fresh consent to keep this profile and its credential policy.
status = subs.renew(grant_id, ttl=7 * 86400, confirm=True)
subs.revoke(grant_id)                 # public summary, idempotent
subs.status()                         # listening, port, closed, store, rate_limited, served
subs.close()                          # stop and revoke this session's grants
```

- Choose `sing-box` for JSON, `clash` for a YAML-compatible JSON document, `links` for a UTF-8 URI list or `base64` for the encoded list. Base64 provides no confidentiality.
- Every flag must be a real `bool`. Passwords are included only when both
  `include_credentials=True` and `confirm_credentials=True`. Otherwise the
  call fails with `confirmation_required`.
- `issue()` renders the profile once before it creates a grant. A selection
  that cannot be delivered fails without a token and without a listener.
- The URL is the only copy of the token. Show it to the owner once and do not
  store, log or put it in `status()`. The store keeps only a verifier.

## Renewing an existing link

Use the public grant ID from `status()['served']` and obtain a fresh
confirmation for that grant. The URL, selected accounts, format and decision
to include credentials stay the same. The result is the ordinary `status()`
response. The URL cannot be displayed again. If it has been lost, revoke the
grant and issue another one.

The new expiry is the current time plus `ttl` seconds, which can shorten the
remaining lifetime. The [grant store](vpn-grants.md) accepts 60 seconds to
90 days. Renewal increases `renewals` without counting a device request.
It only works for an active grant served by this instance.

Renewal rechecks the entire selection, including ownership, availability,
recent successful checks, revisions and vault identity. It makes no network
probe. The store checks expiry and revocation again when writing the new
deadline. An expired, revoked or stale grant needs a new issue. If the store
is temporarily busy, retry with fresh consent while the grant is still
active. A device GET refused during that outage ends the link permanently.

## Shorten or revoke selected device links

Use the local `vpn-grants` CLI with the owner's existing data directory.
The `activity` command lists grant IDs and Unix expiry times without device
names or subscription URLs. A grant ID identifies one issued link. Two
links using the same login have separate IDs.

```sh
python -m proxy_workbench vpn-grants --data "$DATA" activity
python -m proxy_workbench vpn-grants --data "$DATA" revoke-batch \
  --id "$FIRST_ID" --id "$SECOND_ID" --reason retired
```

The second command opens the grant database read-only and shows a preview.
Review the selected IDs, existing `expires_at` values, use counts and reason.
To commit exactly that selection, copy the preview's `confirmation` digest
and repeat the command with `--confirm`.

```sh
python -m proxy_workbench vpn-grants --data "$DATA" revoke-batch \
  --id "$FIRST_ID" --id "$SECOND_ID" --reason retired --confirm "$CONFIRMATION"
```

To select **all active grants expiring in the next 24 hours**, use a time
window in place of IDs. A window accepts 1 through 2160 whole hours.
Already expired, stale or revoked grants are excluded. The selection covers
the whole local grant store, including links from previous sessions.

```sh
python -m proxy_workbench vpn-grants --data "$DATA" revoke-batch \
  --expires-within-hours 24 --reason expiry
```

To shorten one or more active links, set a UTC deadline in
`YYYY-MM-DDTHH:MM:SSZ` form. It must remain at least 60 seconds ahead
and earlier than every selected expiry at confirmation time. The preview
shows the new `until` and previous `expires_at` values as Unix seconds.
The link, approval, destination rules and renewal count stay unchanged.
Use the existing owner renewal flow to extend access.

```sh
python -m proxy_workbench vpn-grants --data "$DATA" shorten \
  --id "$FIRST_ID" --until "$UTC_DEADLINE" --reason owner
```

Both operations accept `owner`, `lost`, `retired` or `expiry` as a fixed
reason. Only the grant ID and event code, such as `revoked_lost` or
`shortened_owner`, accompany the journal time and count. An empty preview
returns a null confirmation. A changed selection, renewal, authorization
or expiry can invalidate a preview. On `plan_changed`, request a new
preview and review the differences. Confirmation reads the grant records
again under the same write transaction as the changes and journal entries.
The batch commits in full or leaves every grant unchanged.

These commands change future access through Workbench. A downloaded copy
of a profile can survive revocation. Neither operation modifies the saved
personal logins or the provider's paid period. For measured traffic limits
use [device usage](device-usage.md) with the same grant ID.

## What the server does

- It starts with the first successful `issue()` on a port chosen by the
  kernel. All grants of the session share this port.
- It accepts only `GET /sub/<token>` with exactly `Host: 127.0.0.1:<port>`,
  no `Origin` and no query. Other requests get a bodiless `403`, `404` or
  `405`. There are no CORS headers or redirects. Responses carry
  `Cache-Control: no-store`.
- Each request rechecks revocation, expiry and the access revisions in the
  grant store, then approves and resolves the pool again. After rendering,
  the server checks the same grant and the selected access identities once
  more, including the encrypted vault's unlock session. If the owner rotated
  a password, reopened the vault, or revoked the grant during preparation,
  or if the grant expired, the server discards the profile and returns an
  empty `404`. It never runs a check, a provider sync or any outbound connection.
- For a repeated GET, each active grant can reuse one encrypted profile
  up to 256 KiB. The server derives the encryption key from the token
  presented on that request. It keeps neither the key nor the plaintext
  in this cache. A match requires the same resolved endpoints, credentials
  (including passwords), format and destination rules. The server checks
  restricted profiles against the approved rules and exits on every hit.
  Country-based profiles always render again. Renewal clears the saved
  profile and runs the normal validation. Revoking the grant or stopping
  the server discards its encrypted copy.
- `status()['served']` lists this instance's tokens with active grant records.
  It excludes expired and externally revoked grants. A grant's `uses` counts
  successful authorizations. A later refusal or a broken client connection
  can prevent delivery after authorization.
- After 20 refused requests within 60 seconds, every request gets `429` until
  the window passes. A valid token is also refused during that time.
- Nothing is logged. The grant journal has only codes and grant IDs.

## Limit a device to approved sites

In **VPN setup**, choose **Clash** or **sing-box** and enable **Limit
this device to specific sites**. Add one exact DNS name per line under
**Allowed sites**. List subdomains separately. Confirm trust after each
edit. The formats check refuses links and Base64 for this selection.
Both supported formats reject unlisted destinations and UDP. The desktop
also checks the selected endpoints, credentials and rule order before
issuing, renewing or serving the file.

The local issue and export operations accept an optional policy object.

~~~json
{"destination_policy":{"schema":1,"rules":[{"match":"portal.example.test","action":"allow"}]}}
~~~

Omitting the field leaves the profile unrestricted by this feature.
An empty rules array refuses all destinations. Duplicate names are
invalid. A replacement after an interruption requires the original list
in the original order and a new confirmation. Grant status exposes only
`destination_restricted: true` for restricted grants. The grant store
itself retains the rules privately and upgrades to schema 2 on first use.
Keep the same application version across processes sharing this store.

Downloaded files can be edited. For enforcement by Workbench itself,
[assign the grant to a personal listener](listener-usage.md). A listener
accepts one current access. Traffic outside Workbench is outside this
control. See the [Russian instructions and request examples](device-rules.md).

## Paid term and remaining local traffic

A successful refresh can return two optional numeric headers. The server
recalculates them on every GET from the exact selected accesses and the
current grant. It checks access identity and revocation again before sending
the response. Refused requests never receive these headers.

**`subscription-userinfo`** can include either or both of the following.

- `expire` gives the first instant after the earliest paid-through date in
  **My proxies**, in Unix seconds. A date includes the whole local calendar
  day. The field is omitted if any selected date is missing or cannot be
  converted. The device link has its own lifetime. Renewing a link does not
  extend paid access. The link can expire before the paid period ends.
- `upload`, `download` and `total` give measured bytes in each direction and
  the configured byte limit for [this device grant](device-usage.md). These
  three fields appear together only for an active measured policy with a
  positive limit and complete, verified sessions in its current accounting
  period. Unfinished sessions, overlapping periods, guest tests, missing
  readings and unverified counts cannot supply these fields. A new grant
  never inherits another device's meter.

**`X-PWB-Gateway-Remaining-Bytes`** gives a separate snapshot of the
[personal gateway allowance](traffic-budget.md). Each selected login's
positive limit uses decimal MB minus bytes already charged in both
directions. The server adds the balances and applies any
[shared provider ceiling](provider-budget.md) once per provider and store.
For example, balances of 2 MB and 3 MB under one remaining provider
allowance of 4 MB give `4000000`. A login with no individual limit can
still have a finite shared allowance. An unbounded group, unresolved
reservation or invalid counter makes the aggregate unavailable. In that
case the server omits this header. Zero means a known exhausted balance.

The individual balances are not transferable between exits. A subscription
client connecting directly to the exported proxies can bypass the local
gateway. These headers cannot establish a provider bill or enforce a cap on
that client's traffic. Some clients ignore custom headers.

## Check two devices using the same endpoint

Issue a separate single-access grant for each saved login. Assign the
[measured listener](listener-usage.md) to the matching grant and give
each grant its own byte limit. After disconnect, request each local
subscription again. Only that grant’s settled transfers appear in its
directional counters. Each paid date follows the selected access, while
a provider budget can cap several accesses together.

The loopback test exercises two logins, separate paid terms, successful and
refused transfers, repeat reads and individual revocation. A grant identifies
the owner’s assignment of a listener. It does not identify a physical phone
or track traffic sent outside Workbench.

## When a subscription ends

The grant is revoked and the token is forgotten when the token is refused for
any reason. Causes include revocation, expiry, a rotated password, a locked
vault, a deleted access, a check older than the pool limit and a store error.
Unlocking or re-checking afterwards does not restore it. Issue a new one.

Tokens are kept in memory only. `close()` and a closed desk revoke the
grants of the session. After a crash the grants stay active in the store until
they expire or are revoked, but a new `Subscriptions` never serves an earlier
token.

An in-process `revoke()` or `close()` can cancel a profile during preparation.
The server rechecks the local token, selected accesses and grant at the point
of delivery. A cancelled request gets an empty `404` and no delivery event.
If the HTTP reply has already been committed, revocation waits for the write
to finish or hit the socket timeout (five seconds per write). Vault
operations do not wait on the network write. Already committed replies cannot
be recalled. Concurrent `close()` calls wait for the same listener to stop.
Revoking an individual grant leaves the shared listener available until the
owner closes the session.

Sleep and wake close the preview listener and revoke its grants even if the
network tracker cannot read its clock. A failed transition blocks delivery
until a successful retry. Old links stay revoked.

## Limits

- Ordinary issues use plain HTTP on loopback. Only grants activated through a separate HTTPS invitation are served to a trusted local network. A copy already imported into a client can survive link revocation.
- The response includes `profile-update-interval: 1` and a static `profile-title`. The optional usage headers above contain no labels, credentials or endpoint addresses. Access can expire before a client refreshes. The server checks authorization on every read.
