# Per-device traffic accounting, limits and renewals

`proxy_workbench.vpn.sharing.usage` keeps a local, isolated record of measured traffic,
period budgets and access terms per explicit device alias (`grt_...` from
[device grants](../vpn/vpn-grants.md) or `dev_...`). It pairs with
`proxy_workbench.vpn.sharing.meter` to accept verified `start`, `sample` and `end`
readings from a local gateway listener or another explicit device meter.

## Measurement boundaries

- **Explicit binding only.** Traffic is attributed strictly to an explicit
  device alias and a stable session identifier (`ses_...`). The meter never
  assigns traffic to a device by IP address or by proportional sharing.
- **Guest lab telemetry is separate.** Verified reports from the disposable
  offline Linux guest lab (`packaging/vm_lab`) are stored strictly under
  `guest_telemetry` (`is_provider_bill: false`, `is_host_vpn: false`) and are
  never mixed into measured gateway/adapter totals.
- **Not a provider bill.** Local counters and guest lab measurements never
  replace an independent provider invoice (`is_provider_bill` is always
  `false`).
- **No prorating across boundaries.** Each recorded segment is included in a
  period only when it lies wholly inside `[start, end)`. Segments crossing a
  UTC midnight or billing month boundary are reported in `overlap_bytes` with
  state `partial` (`period_boundary_overlap`) and conservatively deducted from
  the active period's remaining allowance.

## Storage and privacy

- Usage policies, session states, segments and a bounded 256-entry journal are
  stored in `<data>/vpn-device-usage/device_usage.sqlite3`. POSIX directory and
  file modes are `0700` and `0600`. Symbolic links, hard links, foreign owners
  and broader permissions are refused.
- For `grt_...` aliases, `<data>/vpn-grants/grants.sqlite3` is inspected
  read-only via `GrantStore.status()` to enforce grant revocation, expiry and
  stale state. Owner nicknames (`labels()`), tokens, addresses, URLs and
  credentials never appear in device usage storage or reports.
- A high-water clock (`clock_high`) prevents clock rollbacks from reviving
  expired terms or reopening spent periods. Use `reset_clock(confirm=True)`
  after fixing an erroneous future clock; active devices are suspended until
  reviewed.

### Windows private storage

On Windows with Python 3.11 or later, keep the workspace on a fixed local
drive with persistent access control lists (ACLs), such as NTFS. New grant
and usage directories and databases grant access only to the current account
at creation. SQLite journals inherit the private directory permissions.
No administrator rights are needed.

Workbench checks ownership and permissions again when opening a store.
It accepts existing private directories created by Python with access for
the owner, SYSTEM and local Administrators. It leaves existing ACLs unchanged.
Network drives, junctions and other reparse points are refused. If the drive
cannot enforce ACLs, the operation fails with `private_storage_unavailable`.
For `unsafe_permissions`, check the owner and sharing on the affected store
before retrying with the account that created it. Keep the existing databases
to preserve grant history, usage limits and unsettled sessions.

## Restart, counter reset and duplicate protection

- **Idempotent sessions.** Re-settling a `settled` session raises
  `session_already_settled`. Reusing a `session_id` raises `duplicate_session`
  (or `session_binding_mismatch` if bound to another device or meter).
  Repeated `sample` calls with the same `sample_id` are ignored without
  charging twice.
- **Counter resets.** If a meter restarts mid-session (`counter_reset=True` or
  a lower cumulative counter than the previous sample), previously accumulated
  bytes are preserved and subsequent deltas start cleanly from the reset
  counter.
- **Unfinished and interrupted sessions.** Sessions still `open` after an
  unclean exit or marked `incomplete` keep the period state as `partial`
  (`unfinished_session` / `incomplete_session`) and conservatively reduce
  `remaining_bytes` by their recorded bytes.
- **Renewals preserve usage.** Extending a device term via `renew` updates
  `expires_at` and increments `renewals` without clearing traffic already
  spent in the current period.

## Command line (`device-usage`)

All commands accept `--data DATA` and optional `--json`:

```sh
# Configure a monthly 100 MB limit with a 30-day term
proxy-workbench device-usage --data DATA set-limit \
  --device grt_0123456789abcdef01234567 --limit-bytes 100000000 --period month --ttl 2592000 --confirm

# Summarize a UTC calendar month or custom UTC range
proxy-workbench device-usage --data DATA --json summary --month 2026-01
proxy-workbench device-usage --data DATA --json summary --device dev_tablet01 --start 1767225600 --end 1769904000

# Check whether a device currently has both valid term and remaining budget
proxy-workbench device-usage --data DATA --json check --device grt_0123456789abcdef01234567

# Extend term (preserves current-period usage) or revoke/suspend
proxy-workbench device-usage --data DATA renew --device grt_0123456789abcdef01234567 --ttl 604800 --confirm
proxy-workbench device-usage --data DATA revoke --device grt_0123456789abcdef01234567 --confirm

# Import a verified offline VM lab console report separately from measured usage
proxy-workbench device-usage --data DATA import-vm-lab \
  --device dev_lab01 --session ses_lab_01 --file vm-report.json --started-at 1768478400 --ended-at 1768478410 --confirm

# Inspect sessions and recent journal events
proxy-workbench device-usage --data DATA --json sessions --state open
proxy-workbench device-usage --data DATA --json journal --limit 50
```

## Adapter interface (`device_meter`)

```python
from proxy_workbench import device_meter, device_usage

store = device_usage.DeviceUsageStore(data_dir)
meter = device_meter.PersonalGatewayMeter(listener, store, device_id, "ses_gw_01")
meter.start()
meter.sample(sample_id="tick-1")
meter.end()
```

For non-gateway meters, instantiate `DeviceSessionMeter(store, device_id, session_id)`
and feed `MeterReading(bytes_up, bytes_down, failed_bytes=..., requests=..., errors=..., counter_reset=...)`
to `start()`, `sample()` and `end()`.

## Listener admission and history

When budget checks are enabled, registering a measured session checks
the remaining balance and claims the device in the same SQLite write
transaction. A second measured session for that device cannot start
until the first one closes. Missing grant storage and a backward grant
clock prevent access. A listing limit never removes billing records.
The ledger retains old session identities to reject replay, so its
on-disk size can grow with use. Current-period totals include measured
traffic and conservative allowances for incomplete and overlapping data.


## Checking the same grant in a local subscription

Use the public grant ID of a [single-access subscription](../vpn/vpn-subscription.md)
when setting the measured policy. Choose that grant when starting the
[private gateway](../gateway/listener-usage.md). The selector omits grants with an open
session or an exhausted allowance. Admission checks the current balance again.

While the gateway is open, `listener-status` shows the live remaining device
balance. A subscription GET omits the directional counters until the session
has settled. Disconnect to record the final totals, including bytes forwarded
on failed requests. For a complete measured period and a positive device
limit, the next successful GET includes `upload`, `download` and `total`
in `subscription-userinfo`. Downloading the profile does not charge the meter.
The separate gateway allowance can cover the same bytes across several devices.
Do not add those two counters together.

A lost acknowledgement after a successful settlement can cause
`device_usage_unavailable`. Retry disconnect. The listener accepts a previous
settlement only when the device, local gateway session, meter, final counters
and verification flag all match. A discrepancy still blocks reopening.

Exhausting the device budget stops further transfers on that metered gateway.
The owner can still read the final counters through an active subscription.
Revoking the subscription grant ends profile delivery. Reading or renewing
a profile does not reset device traffic, and a new grant has a separate meter.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
