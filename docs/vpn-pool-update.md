# Refreshing a supervised personal pool

Call `vpn_pool_update.refresh(pool, controller)` when the saved admission
state changes, including when a check reaches the freshness limit. Use one
[PersonalPool](vpn-personal.md) and one [Controller](vpn-controller.md) per
session. The supervisor serializes refreshes and handles shutdown. If calls
overlap on the same pool, the second call revokes consent and requires a
stop without sending another composition. A late successful reply to the
first call then also requires a stop. This prevents an older update from
overwriting a newer, narrower selection. Independent pools stay separate.
This function starts no worker, schedules no checks and changes no system
settings.

1. Obtain the owner's explicit selection with `pool.approve(..., confirm=True)`.
   Keep the same pool for the session. A new approval requires new confirmation.
2. On refresh the adapter retains only the original grants that still match
   the current revision, storage session, credential reference and admission
   checks. It preserves their order. A deleted, rotated, stale or disqualified
   access cannot rejoin automatically, even after another successful check.
3. The adapter resolves the retained grants under the desk lock and calls
   `controller.replace(exits)` once. The lock is released during that call
   so the desk can revoke consent. After a verified update it rechecks the
   approval and the resolved exits, including credentials. Only
   `UpdateStatus.APPLIED` signals success.

Use this operation before reading the chooser or resolving an invalidated
group directly. Those existing operations can revoke the entire approval.
Refresh never reconstructs consent from a chooser list, exit IDs or tags.

## Stop handling

A saved HTTP 403, 429, service error or inconclusive check on an approved
access requires a stop without substituting another exit. For ambiguous
`failed` and `timeout` results the desk must have recorded a definite access
failure at that check time for the adapter to remove just that member.
Traffic responses never trigger a retry or a route selection here.

On `PoolStopRequired` (a `VpnError` with code `pool_stop_required`), stop the
session and discard the private provider. The adapter revokes the approval.
This also covers an empty selection, loss of eligibility during the update,
a controller exception, an unknown result and even a verified rollback.
Rollback may have restored a revoked member. The adapter cannot withdraw
configuration already handed to a process.

On shutdown, sleep, network loss or vault lock the supervisor must revoke
consent with `pool.revoke()`, stop the session and discard its provider
without waiting for a refresh response. The adapter does not observe these
events itself. After wake or reconnection use a new session and fresh owner
confirmation. A late reply cannot confirm a replacement approval.

The offline tests in `tests/test_vpn_pool_update.py` and
`tests/test_vpn_pool_update_128.py` use a session-only desk,
synthetic check results and a recording controller. They exercise the consent
and stop decisions without starting the core or routing traffic.
