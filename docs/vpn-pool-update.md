# Refreshing a supervised personal pool

## Watching a running session

Use one `vpn_pool_update.PoolSupervisor` for one manually approved
[PersonalPool](vpn-personal.md) and its already running
[Controller](vpn-controller.md). The caller owns the core and its private
provider file. Its `stop_session()` callback must stop that core and discard
the file, including on startup failure.

```python
watch = PoolSupervisor(pool, controller, stop_session=stop_session, interval=1.0)
try:
    watch.start()
    # Notify the worker after committing a change to the saved checks.
    watch.changed()
    # Keep the watch alive for the lifetime of this session.
    run_session()
finally:
    watch.close()
```

- `start()` runs once, after `pool.approve(..., confirm=True)`. It calls
  `controller.verify_provider(exits)` and revalidates the grants. The
  controller compares the full private provider file with the approved
  entries, including passwords. It checks the pinned file revision before
  and after a single provider read and verifies the IDs loaded by the core.
  A password change can leave those IDs unchanged. Startup never rewrites
  or reloads the file. A mismatch or missing approval raises `PoolStopRequired`.
  Test controllers must implement the same check and return exactly `True`
  on success. A list of IDs alone cannot confirm the approved credentials.
- `changed()` wakes one worker. A timer also checks freshness, local rules
  and eligibility every `interval` seconds. It starts no network checks.
  When the approved membership is unchanged, it makes no provider write.
  A verified reduction uses the same checks as a single refresh below.
  A new approval, even with the same rows, ends this watch.
- `status()` returns only `state` (`idle`, `starting`, `running`, `stopped`),
  `reason` (empty, `closed` or `pool_stop_required`), `members` and `updates`.
  Updates count verified reductions. Stopped watches report zero members.
- `close()` requests shutdown exactly once. The callback can run on the
  calling thread or the worker. It must be thread-safe. A pending vault
  prompt or controller call does not delay this signal. The watch revokes
  approval when the desk lock is available and ignores any late success.
  An exception from the callback leaves the reason `pool_stop_required`.
  The caller must independently verify that the process stopped.

## Single refresh

For a caller that owns its own scheduling, call
`vpn_pool_update.refresh(pool, controller)` when the saved admission
state changes, including when a check reaches the freshness limit. Use one
[PersonalPool](vpn-personal.md) and one [Controller](vpn-controller.md) per
session. Do not mix direct refresh calls with a running watch. If calls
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

The offline tests in `tests/test_vpn_pool_update.py`,
`tests/test_vpn_pool_update_128.py` and `tests/test_vpn_pool_supervisor134.py` use a session-only desk,
synthetic check results and a recording controller. They exercise the consent
and stop decisions without starting the core or routing traffic.
