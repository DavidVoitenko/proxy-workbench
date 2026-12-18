# Check the Linux personal tunnel after startup

After starting the [Linux TUN service pair](vpn-linux-tun.md), run this
command **as the ordinary user whose traffic you want to check**, on the
same host and in the same network namespace as that user's applications.

```sh
proxy-workbench vpn-policy linux-status
```

The check requires Linux, access to the system manager through `systemctl`,
and iproute2 with JSON output. The command accepts no targets, unit names
or paths. Use `-h` or `--help` for usage. It queries systemd, checks for `pwbtun0`
and asks the kernel to select a route to one fixed documentation address per
family with `ip route get`. It sends no test traffic, performs no DNS lookup
and changes no services, routes or firewall rules.

On a [dedicated home gateway](vpn-linux-tun.md#use-a-dedicated-home-gateway)
run `proxy-workbench vpn-policy linux-status --home`. The report adds
`home_unit` and requires that unit to be active for `ready`. Add
`--verify-firewall` to require a recent matching snapshot too. Test a real
client separately. The command does not check the client's routes or DNS.
To operate the sharing service independently, use [the installed tunnel
panel](vpn-linux-tun.md#control-home-sharing-in-desktop). The panel shows
the host route and sharing service separately. The CLI with `--home`
combines them into one `ready` value.

A successful default check looks like this.

```json
{
  "ready": true,
  "core": "running",
  "guard_unit": "active",
  "interface": "present",
  "ipv4": "tun",
  "ipv6": "tun",
  "firewall_verified": false,
  "recovery": {
    "outcome": "unknown",
    "timeline": [],
    "leak_evidence": "unknown"
  }
}
```

**`guard_unit: active` means systemd remembers the oneshot guard as active
after it exited.** Rules could have changed since then. Without `--verify-firewall`,
`firewall_verified` is always false and `ready` covers only services, the
interface and two routes. Each lookup covers one destination for this user.
It cannot establish that traffic reaches the exit, DNS works or other traffic
stays inside the tunnel.

## Read the recovery timeline

Every `linux-status` invocation includes `recovery`. The latest outcome and
the timeline concern the current local service run. Neither changes
`ready`, `firewall_verified` or the exit code. A working route can coexist
with unavailable history. An empty list means there is no usable incident
to display. It cannot establish uninterrupted service.

For example, after NetworkManager reported a captive portal the supervisor
observed a three-second gap and completed its checks on the same uplink.

```json
{
  "outcome": "recovered",
  "timeline": [
    {
      "cause": "portal",
      "start_ms": 2000,
      "duration_ms": 3000,
      "outcome": "recovered",
      "uplink_changed": false,
      "guard_check": "matched_at_recovery"
    }
  ],
  "leak_evidence": "unknown"
}
```

Read the entries from oldest to newest. `cause` identifies the first
observation. `reason`, when present, explains what prevented recovery.

| Observation | Meaning |
| --- | --- |
| `core_crash`, `core_exit` | The core ended unexpectedly with an error or signal, or exited cleanly while supervised. |
| `network_change`, `network_unavailable` | The uplink identity changed, or the required route or connectivity reading was unavailable. An interrupted check can produce the latter. |
| `portal`, `wake`, `route_loss` | NetworkManager explicitly reported a portal, the supervisor detected a wake, or a home TUN route check failed. |
| `guard_error`, `guard_mismatch` | A guard check failed or the installed live table differed from the reviewed one. Inspect locally before restarting. |
| `expired`, `exhausted`, `start_limit` | The recovery deadline passed, the supervisor used its attempts, or systemd refused a further restart. |
| `manual_stop` | Desktop queued a confirmed stop for this invocation under the checking user's account and the service is stopped. A direct console stop can remain `unknown`. |

A `recovered` interval ends at successful local route recovery. A
`blocked` entry records a failed prerequisite or limit. A confirmed
manual stop gives `stopped`. With an open gap or incomplete evidence,
the outcome can be `unknown`. A missing start or duration is `null`.
The timings measure local observations. They cannot measure the exact
duration of an application outage.

- With [network recovery](vpn-linux-tun.md#recover-after-a-network-change),
  the supervisor sends a bounded history to systemd. A running supervisor
  normally needs no journal access for this report. `start_ms` counts from
  the initial supervisor start marker. `duration_ms` runs from observing
  the stopped core to successful replacement checks, using the Linux boot
  clock including suspend between markers. `uplink_changed` compares
  the recovered link with the previous one.
- For plain systemd restarts, the command matches the restart count with
  adjacent stop and route-ready records. Times are relative to the first
  route-ready marker in this run. The journal's monotonic clock excludes
  time in suspend. Incomplete or inconsistent sequences cannot supply a
  recovery measurement.
- The fallback reads at most 64 matching records from the current boot
  with `journalctl`. It rechecks the service invocation and omits journal
  messages, invocation IDs, network names and addresses from the result.
  Missing permissions, discarded unit state or older installations can
  leave the history unknown. Keep using the ordinary user. To update the
  markers, review and reinstall the [generated service pair](vpn-linux-tun.md#prepare-a-reviewed-linux-service-pair)
  including the new supervisor when enabled.

**Protection during a gap remains unproven.** `matched_at_recovery`
records a supervisor check of the rules during recovery. A present-day
administrator snapshot has its own fields below. Neither observes traffic
throughout the interval. `leak_evidence` stays `unknown` because this command
does no traffic capture. Use [independent observations](vpn-leaks.md) to
investigate leaks. The [offline timeline tests](../tests/test_linux225.py)
exercise the generated supervisor and CLI with simulated local replies.

## Verify a recent firewall snapshot

The optional check uses the administrator's reviewed installation as its
trust anchor. During [installation](vpn-linux-tun.md#administrator-installation),
compare the hashes of both rules files and `guard.sha256` with the original
review. Keep all three root-owned, mode 0600. The administrator also reviews and
installs the standalone [snapshot script](../proxy_workbench/vpn_linux_firewall.py)
in `/etc/proxy-workbench/vpn_linux_firewall.py`, root-owned, mode 0600.
Use the same release as the status command. Do not execute code from an
operator-writable checkout as root.

1. From a separate **local administrator console**, with the guard started,
   run this in the network namespace of the applications being checked.
   Use the root-owned `/run` directory. The receipt must be a regular,
   root-owned file readable by the operator, with no other writers.
   The redirection replaces the previous receipt even if the check fails.

   ```sh
   (umask 022; /usr/bin/python3 -I -S -B /etc/proxy-workbench/vpn_linux_firewall.py > /run/proxy-workbench-firewall.json)
   ```

   The script checks the hashes, the exact enable/remove pair and the table
   name derived from the service UID, IPv4 address and TCP port. It reads
   that table with `/usr/sbin/nft -n list table inet …`. The table must
   contain one output filter at priority zero, with a default drop policy
   covering IPv4 and IPv6. Only loopback, `pwbtun0` and that UID's TCP
   connections to the exact IPv4 endpoint are allowed. A final drop rule is
   required. Extra rules, a dormant table or an unfamiliar rendering fail
   verification. The script ignores the changing packet and byte counts.

   Exit 0 records a match. Exit 1 records a mismatch. Exit 2 leaves no
   usable receipt, for example if the table is missing or the installed
   files differ from their pins. The script sends no probes and changes
   no rules. The receipt omits the address, UID, table name and raw rules.

2. Within **30 seconds** of capture, run this as the **ordinary user**
   in the same network and user namespaces.

   ```sh
   proxy-workbench vpn-policy linux-status --verify-firewall
   ```

   A successful check includes these fields alongside the service and route
   observations.

   ```json
   {
     "ready": true,
     "firewall_source": "admin_snapshot",
     "firewall_result": "matched",
     "firewall_age_ms": 1200,
     "firewall_verified": true
   }
   ```

**`firewall_verified` applies only to the table at capture time.** It does
not establish that the rules remain in force now. Check `firewall_age_ms` and
obtain a new receipt after any rule change. The operator reads only the fixed
receipt and checks its ownership, the boot, namespaces, guard invocation and
installed file metadata. A changed binding or out-of-window timestamp yields
`stale`. An inaccessible or malformed receipt yields `unknown`. Neither can
pass. `mismatch` means the administrator observed a different table. Check
the installation and compare the actual rules from the local console before
resuming traffic. A matching snapshot can coexist with a failed core or a
missing route. In that case `ready` stays false.

The snapshot covers the dedicated table, including input and forwarding
rules in the home variant. It cannot certify other firewall components,
current forwarding settings, DNS or exit connectivity, protect
against a privileged local process, or distinguish applications sharing
the core UID. Keep that UID dedicated to the service.

In a disposable Debian ARM64 guest without an external network adapter, the
administrator script and operator check matched the installed table. An extra
drop rule produced `mismatch` and `ready: false`. The [offline tests](../tests/test_linux_firewall194.py)
also cover extra permissions, changed endpoints and stale receipts.

## Exit codes and troubleshooting

| Exit | Meaning |
| --- | --- |
| 0 | All requested checks matched, or help was requested. |
| 1 | At least one check found a mismatch and all results were available. |
| 2 | A check returned `unknown` or `stale`, or the command rejected the arguments, platform or user. |

Snapshots go to standard output as one JSON object. A rejected invocation
writes only `invalid_arguments`, `unsupported_platform` or
`ordinary_user_required` in a JSON `error` field on standard error. Raw
command output, process IDs, interface names, addresses and paths stay out of
the report. For `unknown`, check tool availability and local read permissions.
Each external command has a three-second timeout.

- **`core: running`** requires the active running service with a main PID.
  **`interface: missing`** can still occur if the core lacks permission to
  open `/dev/net/tun`. If it persists after startup, check the device and
  the service's access to it against the installation guide.
- **`transition`** covers startup, shutdown and reload. Wait for the operation
  to finish and check again. **`restarting`** covers a pending automatic
  restart or a changed main PID when the command rechecks the units before
  reporting success. Repeated restarts or **`failed`** call for local
  inspection of the affected service's journal and configuration. Keep logs
  private. A snapshot can become stale immediately.
- **`stopped`** means inactive. **`missing`** on a unit means systemd could
  not find it. For **`unavailable`**, check that the unit loads and is not
  masked. **`no_process`** means an active core has no main PID.
  **`unexpected`** means an active unit differs from the expected service
  type or process state. Compare the installed units with the templates.
- **`ipv4` and `ipv6`** each require **`tun`**. **`other`** indicates a
  different interface or route type. **`no_route`** indicates an unreachable
  destination or a dead or down route. Check the affected family's route
  and policy rules. Even a single missing family prevents success.
- **Active guard with a stopped or failed core** can leave ordinary traffic
  blocked. A running core without an active guard also fails the check.
  Pause applications that depend on protection while investigating.

## Return to ordinary routing from the local console

Use the machine's local console because remote access may drop. Close
applications that must stay inside the tunnel. With administrator privileges,
stop the core first and confirm it is stopped before proceeding.

```sh
systemctl stop proxy-workbench-tun.service
```

The guard may still block traffic. Only when the owner accepts ordinary
routing and possible direct connections, stop the guard separately.

```sh
systemctl stop proxy-workbench-guard.service
```

If rules were applied manually, follow the [manual removal procedure](vpn-linux-tun.md)
with the matching `remove.nft`. Preserve unrelated firewall rules. Confirm
local routing and firewall state separately. The status command is expected
to report a mismatch once the service pair is stopped.
