# Device grants for a private subscription

`proxy_workbench.vpn_grants` issues, renews and revokes a token for each of
the owner's devices. Each token is bound to selected personal accesses and
their exact revisions. The module serves no requests and opens no sockets.
The application's HTTP adapter calls it for every subscription request.

## Storage

The grants are kept in a dedicated SQLite file,
`<data>/vpn-grants/grants.sqlite3`. This file is separate from the shared
database and has no migrations. The directory has mode `0700` and the file
`0600`. A symbolic link, hard link, foreign owner or broader mode stops the
call with `unsafe_path` or `unsafe_permissions`. On Windows, Python 3.13 or
later is required.

The store never writes a token. It keeps a SHA-256 verifier with a domain
prefix. Each call runs in its own `BEGIN IMMEDIATE` transaction on a fresh
connection. As a result, a revocation from another thread or process, or from
an earlier run, applies to the next request.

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
```

The value of `token` is `pwg_` followed by 43 URL-safe characters, which
encode 256 random bits. `IssuedGrant` and `Authorization` hide private values
in `repr`. `IssuedGrant` and `GrantStore` cannot be pickled.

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
- **Clock.** The store keeps the latest time it has observed. Expiry is
  checked against this saved value, so moving the clock back cannot reactivate
  a grant, including after a restart. If the clock moves back by more than
  5 seconds, `issue()` and `renew()` fail with `clock_rollback`. To recover
  from a clock that was set too far ahead, call `reset_clock(confirm=True)`.
  It revokes every grant and then accepts the current time.
- **Refusals.** `authorize()` raises `VpnError('denied')` for every refusal.
  The reason appears only in the journal. The adapter must rate-limit
  repeated failures.
- **Journal.** Each entry contains only a time, an opaque grant ID, a code
  from `vpn_grants.EVENTS` and a repeat count. Entries never contain a token,
  URL, address, access ID or name. Consecutive repeats are combined into one
  entry, and the journal keeps at most 256 entries.

## Maintenance commands

```
python -m proxy_workbench.vpn_grants --data DATA status
python -m proxy_workbench.vpn_grants --data DATA journal
python -m proxy_workbench.vpn_grants --data DATA revoke grt_…
python -m proxy_workbench.vpn_grants --data DATA revoke-all
```

These commands do not accept or print a token. Issuing a grant is possible
only through the application API, because it requires the owner's current
selection.
