# Watch the same GSM profile and SIM on Linux

Desktop can check active USB GSM connections locally. The CLI can also
run short-lived diagnostic ports. Workbench observes existing connections.
It never reconnects a modem, manages a SIM, changes routes or requests
an address change.

Start with [the active USB list](trusted-networks.md#check-an-active-usb-modem-on-linux).
Use only your own modems and HTTPS service with permission to spend the
data allowance. Use an ordinary Linux account. Each link needs full IPv4
connectivity and permission to bind a socket to its device. Check the
[client and route requirements](trusted-networks.md#client-and-route-checks).

## Observe in Desktop

1. In Sources choose **Show VPN setup for this session** and confirm.
   Open **Trusted networks → USB modems on Linux**. You can leave the
   primary-network watcher off.
2. Choose **List active USB connections**. This reads the active connections
   from NetworkManager and ModemManager. It shows USB slot numbers and marks
   the primary connection. If you cannot identify your own links by slot,
   leave them unchecked. Refresh the list if it changes or after five minutes.
3. Enter the lowercase hostname of your own HTTPS service and its known
   public IPv4 address. Choose one to four GSM links. Set the observation
   duration (1–900 seconds) and the wait after each interruption (1 second
   through the duration) separately for each. The defaults are 120 and 30.
4. Choose **Check and observe**. Review the service, slots and limits.
   Confirm only if you own them and allow the local SIM check.

**Locally ready** means the route to that IPv4 address and the socket
binding were verified. Desktop validates the name locally. It makes no
DNS lookup or connection to the service, opens no listening port and
sends no test traffic. It cannot verify DNS, TLS or service availability.

Each slot runs independently. After a successful check Desktop checks
again about two seconds later. The row shows the remaining time and
interruption count. **Interrupted** starts a countdown while Desktop
waits for the original USB path, route, SIM, profile **and activation**.
Only a fresh check and binding can confirm their return. Slot numbers
stay as originally selected even if the active list changes. The original
duration keeps running. A different SIM, profile or activation, a failed
binding or an expired window ends observation for that slot.

Closing the panel leaves observation running. Reopen it and choose **Stop
observing** inside **USB modems on Linux** to end all remaining checks.
A local read already in progress may finish. Wait for it to finish before
listing again. Exiting Desktop ends the session. No service address, SIM
or device identifiers are written to the report or saved on disk.

## Review and start

Use the CLI option `--watch-profile` if NetworkManager may create a new
activation after an outage. Each diagnostic port serves one approved
HTTPS endpoint through its own modem.

Pass one private JSON object on standard input to each command and close
the pipe. Terminal input is refused. Keep passwords and reviews out of
command arguments, environment variables, logs and shared files.

```sh
python -m proxy_workbench trusted-networks modems --preflight 1 2 --watch-profile --confirm-owned-service
```

Supply `{"host":"<approved hostname>","address":"<approved public IPv4>"}`.
This local check binds sockets without connecting. Require `ready: true`
and `watch_profile: true`. Keep the private `review` from each slot.
To check those reviews again, add `--require-review` and include
`"reviews":{"1":"<first review>","2":"<second review>"}` in the input.
Changed activations require fresh preflight before starting.

```sh
python -m proxy_workbench trusted-networks modems --start-ports 1 2 --watch-profile --confirm-owned-service
```

Use the same destination. Generate each password independently with
Python's `secrets.token_urlsafe(32)`. Choose a free port from 1024 through
65535 or use 0 for automatic assignment.

```json
{
  "host": "<approved hostname>",
  "address": "<approved public IPv4>",
  "ports": {
    "1": {"review": "<first review>", "token": "<first password>", "port": 0, "seconds": 120, "max_bytes": 1048576, "resume_seconds": 30},
    "2": {"review": "<second review>", "token": "<second password>", "port": 0, "seconds": 90, "max_bytes": 524288, "resume_seconds": 20}
  }
}
```

Every slot needs a review from this mode and a `resume_seconds` window
from 1 through its `seconds`. Allow time for NetworkManager to restore
connectivity and for repeated checks. Lifetime is 1–900 seconds and
combined tunnel traffic is 1–67,108,864 bytes per port. If any initial
review, binding or reservation fails, the whole group stays closed.
Wait for `listening` with `watch_profile: true` and the assigned ports.
Use HTTP CONNECT to `127.0.0.1` with Basic username `workbench` and the
corresponding password. Keep certificate and hostname validation enabled.

## Follow one session

Read the JSON lines continuously. `selected` identifies the original slot
even when the active list changes.

- **paused** closes established tunnels and incomplete handshakes. The
  number stays reserved and refuses clients. Other verified ports continue.
  A missing PPP gateway can cause `mobile_path_mismatch` even while the
  profile stays active. The port waits for the exact route to return.
  `mobile_activation_changed` means the activation changed between checks.
- **resumed** permits fresh connections with the same port and password.
  `reactivated` is true if NetworkManager created a new activation. Each
  outage has its own recovery window. The original lifetime runs through
  every outage and `used_bytes` includes all earlier traffic in both directions.
- **stopped** releases that port. `expired` and `traffic_limit` are normal
  endings. `mobile_resume_timeout` means the original path was not verified
  in time. `mobile_bind_unavailable` means socket binding failed. Check the
  device and repeat review before starting a new session.
- Ctrl+C or SIGTERM closes all remaining ports and exits with 130 or 143.
  Otherwise the group exits after its last port with 0 for normal completion
  or 3 for a failure. No watcher or permission survives process exit.

## What must match

Desktop observation and `--watch-profile` read the active SIM object and its ICCID locally through
ModemManager. It expects 19 or 20 decimal digits beginning with 89.
A missing or invalid value gives `mobile_sim_unavailable`. During a session
the port waits within its window for valid evidence. A different SIM object
or identifier gives `mobile_sim_mismatch` and stops the port. The reader
uses NetworkManager's `VersionId` for the settings revision. It requests
no profile settings, credentials, IMSI or phone number. Workbench keeps
fingerprints in memory and omits the identifiers from its reports.

The system bus and both managers, USB path, device, modem, profile UUID,
settings object and revision, carrier, APN and interface name must match.
A confirmed change gives `mobile_profile_mismatch`. The source IPv4,
gateway, route table and destination must also match before resuming.
Only a new activation can use a new kernel interface index. Workbench
rechecks after binding and never falls back to another modem. Checks are
periodic and depend on the local managers. They cannot establish a public
exit address or detect every change between readings.

Without `--watch-profile`, the existing
[short interruption option](trusted-networks.md#resume-a-reviewed-port-after-a-brief-interruption)
continues to require the original activation. Reviews from the two modes
are separate. The single-port diagnostic is unchanged.
