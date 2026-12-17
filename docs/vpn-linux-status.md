# Check the Linux personal tunnel after startup

After starting the [Linux TUN service pair](vpn-linux-tun.md), run this
command **as the ordinary user whose traffic you want to check**, on the
same host and in the same network namespace as that user's applications.

```sh
proxy-workbench vpn-policy linux-status
```

The check requires Linux, access to the system manager through `systemctl`,
and iproute2 with JSON output. It accepts no targets, unit names or options
except `-h` or `--help` for usage. It queries systemd, checks for `pwbtun0`
and asks the kernel to select a route to one fixed documentation address per
family with `ip route get`. It sends no test traffic, performs no DNS lookup
and changes no services, routes or firewall rules.

A successful snapshot looks like this.

```json
{
  "ready": true,
  "core": "running",
  "guard_unit": "active",
  "interface": "present",
  "ipv4": "tun",
  "ipv6": "tun",
  "firewall_verified": false
}
```

**`guard_unit: active` means systemd remembers the oneshot guard as active
after it exited.** Rules could have changed since then. This check never reads
nftables, so `firewall_verified` is always false, including on success. A route
lookup covers only that destination for this user. It cannot establish that
traffic reaches the exit, DNS works or other traffic stays inside the tunnel.

## Exit codes and troubleshooting

| Exit | Meaning |
| --- | --- |
| 0 | All five local checks matched, or help was requested. |
| 1 | At least one check found a mismatch and all results were available. |
| 2 | A check returned `unknown`, or the command rejected the arguments, platform or user. |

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
sudo systemctl stop proxy-workbench-tun.service
```

The guard may still block traffic. Only when the owner accepts ordinary
routing and possible direct connections, stop the guard separately.

```sh
sudo systemctl stop proxy-workbench-guard.service
```

If rules were applied manually, follow the [manual removal procedure](vpn-linux-tun.md)
with the matching `remove.nft`. Preserve unrelated firewall rules. Confirm
local routing and firewall state separately. The status command is expected
to report a mismatch once the service pair is stopped.
