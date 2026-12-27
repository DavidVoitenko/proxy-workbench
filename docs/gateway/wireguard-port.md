# Use a private WireGuard profile for one application

`wireguard-port` runs an authenticated HTTP and SOCKS5 listener on
`127.0.0.1` for each selected WireGuard file. Give the port to the
application that needs it. The command uses [Mihomo's userspace WireGuard
outbound](https://wiki.metacubex.one/en/config/proxies/wg/). It creates
no system tunnel, default route, DNS server, control port or LAN listener.
Other applications keep their usual network settings.

## Open one port in Desktop

1. Start Desktop normally on macOS or Linux as an ordinary user. In
   **Gateway → Private WireGuard port**, leave **Profile selection** on
   **One profile** or [set a daily schedule](#schedule-profiles-in-desktop).
   Enter the full path to your private `.conf` file, one authorized service such as `10.77.33.2:443` or
   `files.example.test=10.77.33.2:443`, and a lifetime of 1–86,400 seconds.
   Follow the profile requirements below and
   [install the pinned Mihomo core](../development/vpn-distribution.md) in the Desktop
   data directory first. Turn off gateway LAN access before starting.
   The standalone browser GUI and remote API cannot open this port.
2. Select **Review port**. Check the file, the exact service, core version
   and lifetime. **Open port** confirms this selection within one minute.
   Changing the file or settings requires another review. The port is
   allocated automatically on `127.0.0.1`. No system profile is registered.
3. When the port appears, select **Show temporary password**. In the
   application that needs the service, use HTTP or SOCKS5 with the displayed
   port, username `workbench` and this password. For a pinned name, send
   the name through the proxy. The listening status does not verify delivery.
4. Disconnect the application before selecting **Close port** or quitting
   Desktop. Closing the tab leaves the port running until its deadline.
   **Check port** lets you find and stop it again. The password is available
   only in the opening tab until reload. To get a new password, close and
   reopen the port.

## Schedule profiles in Desktop

1. Under **Profile selection**, choose **Daily schedule** with two to eight
   profiles. Enter the full path to each private `.conf` and a UTC start
   time in `HH:MM` or `HH:MM:SS` format. Use different client keys. Enter
   times in strictly increasing order. For example, with starts at `08:00`
   and `18:30`, profile 2 covers midnight through 07:59:59 UTC.
2. Enter one TCP service allowed by every profile and one lifetime for
   the whole schedule. Select **Review port**. Check each file and its
   start time, tick each row, and select **Open port** within one minute.
   Use this mode only if you trust other processes on your account. The
   [local control socket](#switch-profiles-on-one-port) has no separate
   password.
3. Desktop selects the profile due at launch. **Check port** shows the
   current profile number in review order. The panel updates automatically
   after a verified change. The port, account and temporary password stay
   the same. Reconnect long-lived clients to move existing connections.
   Opening another tab or checking the status cannot recover the password.
4. The schedule stops when the lifetime ends, when Desktop exits or loses
   ownership, or if any file changes or the selector cannot be verified.
   Stop using the port if Desktop reports an error. Verify that the previous
   process has stopped before reviewing another launch.

## Use the command line

Run the CLI as an ordinary user. For Windows, follow the
[one-profile instructions](#open-one-port-on-windows) below.
On Linux or macOS you can use the Python
package, a source checkout or the standalone executable. Replace
`proxy-workbench` below with the path to the executable. On macOS, use
`"/Applications/Proxy Workbench.app/Contents/MacOS/Proxy Workbench"`.
On Linux, use the [portable image](../program/portable.md) with its own data directory.
The standalone executable also runs the supervisor. First
[install the pinned external core](../development/vpn-distribution.md) in the data
directory. Workbench never downloads a core during a port launch.

## Open one port on Windows

Use a regular, non-elevated PowerShell session on Windows 10 or later
with 64-bit Python 3.13 or later (AMD64 or ARM64). Use the installed Python
package or a source checkout. This Windows path is CLI-only. It accepts
one personal profile, one exact IPv4 TCP service and one local port.
Multiple services, multiple profiles, schedules, saved group ports and the
Desktop panel are unavailable here.

1. [Install the pinned Mihomo core](../development/vpn-distribution.md) first. Use absolute
   paths on a fixed local drive. Keep the data and temporary folders private.
   Avoid links, junctions and network drives. The regular, single-link
   `.conf` must belong to you. Its Windows permissions may contain only
   simple allow entries for you, SYSTEM and local Administrators. Inherited
   permissions count. For `private_conf_required`, check the owner and
   permissions in the file's **Properties → Security → Advanced**.
2. Use a numeric IPv4 peer. Choose one authorized TCP service inside
   `AllowedIPs`. Use either an exact IP and port or a name pinned to that IP.
   Substitute your paths and service in this preview.

```powershell
$portArgs = @(
    'wireguard-port', '--data', 'C:\Users\Me\Workbench',
    '--conf', 'C:\Users\Me\Private\home.conf',
    '--allow', '10.77.33.2:443', '--port', '8181', '--seconds', '600'
)
py -3.13 -m proxy_workbench @portArgs
```

3. Review the arguments and preview. Within five minutes, replace `REVIEW`
   with the returned `confirm` value and enter a new temporary password at
   the hidden prompt. Follow [Run and stop](#run-and-stop) for password
   requirements, client settings and shutdown.

```powershell
py -3.13 -m proxy_workbench @portArgs --confirm REVIEW
```

Workbench locks and verifies a temporary copy of the pinned binary.
The configuration check and the listener each run in a separate
[Windows job](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
limited to one process. Workbench assigns the job at process creation and
checks membership before writing secrets to the pipe. Closing the job
terminates its process, including when Windows closes the CLI's handles
on exit. A job limits process lifetime and count. It provides no network
firewall. The reviewed rules permit the selected service via WireGuard
and reject other destinations.

Before reporting `listening`, Workbench checks the live process handle,
TCP listener and both ends of each local SOCKS5 authentication check.
It tries an incorrect password and the temporary password without sending
a CONNECT request. During use it rechecks the listener, profile and file
permissions. A TCP snapshot cannot exclude changes between checks.
For `job_unavailable`, `not_owned`, `listener_unverified` or
`auth_unconfirmed`, stop using the port. The CLI refuses to continue
without these checks. If cleanup is unconfirmed, check that the temporary
core has stopped before another launch.

## Review a profile

1. On Linux and macOS, keep one personal WireGuard client file in a
   private folder, with permissions `0400` or `0600`. Use a regular
   `.conf` file with a single link. Review it with [wireguard-profile](../vpn/wireguard-profile.md). Never
   put the key material on the command line.
2. Choose the exact TCP services that application may contact. Use
   `IP:PORT` for an address or `HOST=IP:PORT` for a lowercase ASCII name
   pinned to an address. Each address must fall inside the peer's
   `AllowedIPs`. A named rule does not grant separate numeric access.
   To allow both forms, specify both. Use only destinations and peers
   you control or have permission to use.
3. Preview the launch. Substitute your own paths and service. The preview
   reads the profile and verifies the core without opening a port.

```sh
proxy-workbench wireguard-port --data ./data --conf ./private/home.conf \
  --allow files.example.test=10.77.33.2:443 --port 8181 --seconds 600
```

The JSON result shows the requested ports, lifetime, number of destinations,
whether the profile's DNS settings will be ignored, and a five-minute
`confirm` value. No endpoint names or WireGuard keys appear in the report.
Review the arguments you supplied. Keep the confirmation private.

## Run and stop

Repeat the exact command and replace `REVIEW` with that confirmation.

```sh
proxy-workbench wireguard-port --data ./data --conf ./private/home.conf \
  --allow files.example.test=10.77.33.2:443 --port 8181 --seconds 600 \
  --confirm REVIEW
```

Enter a new random password in the hidden prompt. Use 20 to 128 ASCII
letters, digits, hyphens or underscores. Do not reuse the VPN credentials.
For automation, `--password-stdin` reads one line from a private pipe
that is then closed. No passphrase belongs in an argument, log or shell
history. All ports in a single launch use that temporary password.

Wait for `state: listening`. Configure your client with host `127.0.0.1`,
the returned port, username `workbench` and the temporary password.
Use HTTP proxy mode for HTTP or HTTPS, or SOCKS5 with names sent to the
proxy. Keep TLS certificate verification enabled. A client that resolves
names on its own can use the computer's DNS. Check with an authorized
service. Listening alone proves neither a handshake nor delivery.
The command makes no automatic request to the destination.

The default lifetime is one hour. Select 1–86,400 seconds. Stop your
client first, then press Ctrl+C in Workbench. A changed profile or
a stopped core ends the whole launch. On Linux and macOS a supervisor watches
each core and also stops it if its owner pipe closes. Never rely on a previously
copied address after the listener stops. Another process can reuse a
released port.

## Use several profiles or existing group ports

On Linux and macOS, repeat `--conf` up to eight times. Use different
client private keys.
Omit `--port` to allocate all ports automatically, or supply one port per
file in the same order. Zero requests an automatic port. All members
must allow all the requested services. If a member fails to start,
Workbench closes the members it already opened.

To reuse the port of a saved group, exit Desktop first. Replace each
`--port` with `--group GROUP_ID` in the preview and confirmation. Take
the 16-character ID from the group settings in the same data directory.
Use a dedicated, stopped group with no usage limit, reservation, pool
selection, tag, country, target, protocol or latency filter. If the
group has a destination policy, it must permit each numeric address
and any assigned name. The command verifies the group configuration at
confirmation and watches it while running. Any change stops the launch.
The command leaves the saved group file untouched. It never uses the
group's normal proxy pool as a fallback.

## Switch profiles on one port

On Linux and macOS, you can schedule two to eight reviewed files.
Pair each file with one `--at HH:MM` or `--at HH:MM:SS` time in strictly increasing UTC order.
Use one port (or one stopped group) for the entire schedule. The last
profile carries over midnight until the next start. The command chooses
the active profile immediately. The lifetime still ends after `--seconds`
(up to 86,400) and a new launch requires confirmation.

```sh
proxy-workbench wireguard-port --data ./data \
  --conf ./private/day.conf --at 08:00 \
  --conf ./private/night.conf --at 18:30 \
  --port 8181 --allow files.example.test=10.77.33.2:443 --seconds 3600
```

Check `starts_utc`, the one-based `current` file number and all destinations
in the command you entered. Repeat the command with `--confirm REVIEW` from
that preview, then enter a new port password. A `switched` event identifies
the newly selected file. Reconnect long-lived clients if they must move
immediately. A selection does not prove that the service is reachable.
If the program cannot verify the selection, it stops the launch.

Only scheduled runs use a [local Unix control socket](https://wiki.metacubex.one/en/config/general/)
in a private directory. The supervisor checks the running process and the
[profile selection](https://wiki.metacubex.one/en/api/). The socket has
no separate password. Use this mode only on an account whose other
processes you trust. No TCP control port is opened.

## Limits and failure handling

- Only TCP and IPv4 destinations are supported. Windows accepts one
  exact destination. Linux and macOS accept up to 64. No direct or
  wildcard route is generated.
  The WireGuard peer endpoint must be a numeric IPv4 address. A profile
  needs exactly one IPv4 interface address and no fixed `ListenPort`.
  IPv6, UDP relay, search domains and the profile's DNS settings are not
  applied. UDP is still used for the WireGuard transport itself.
- The process reads the current verified binary, checks a private copy
  and passes configuration over stdin. Credentials are absent from
  command arguments and Workbench logs. The original file stays private
  on disk. A temporary copy of the binary can remain after a forced exit.
- A changed file, port, scope, group configuration or binary requires
  a fresh preview. For `listener_unverified`, check whether the login
  can inspect its own sockets through `/proc` on Linux or
  `/usr/sbin/lsof` on macOS. For `cleanup_unconfirmed`, stop using the
  port and verify the child has exited before attempting another start.
- This controls applications configured to use the listener. It cannot
  stop independent connections by another program, enforce a system
  firewall or force a client to reopen existing connections.

## Verification scope

[Windows CLI tests](../../tests/vpn/wireguard/test_wireguard_port_windows195.py) use
synthetic profiles, simulated Windows APIs and a real loopback SOCKS5
server. Native Windows launch, forced termination and WireGuard delivery
through a Windows core remain unverified.

A disposable Linux ARM64 guest had one loopback adapter. A kernel
WireGuard peer in a separate network namespace received an HTTP request
by address, one by pinned name, and a SOCKS5 connection through the
saved group port. An unauthenticated request received 407. After the
peer disappeared, a local test server at the same destination received
no direct connection. The client had no new kernel tunnel or default
route. The port closed on normal exit and forced CLI termination. A
second exercise started two ports and changed one configuration file.
Both listeners stopped. With the Linux ARM64 AppImage in extraction mode,
the same three requests reached the peer. The listener closed on timeout
and when the outer AppImage process was killed. Editing either file
stopped both ports. These checks used an isolated guest with no external
network adapter.

On macOS ARM64 the Python CLI and the bundled application both reached a
non-forwarding WireGuard peer over loopback. HTTP by numeric address and
pinned name and SOCKS5 returned the expected local marker. The listener
refused unauthenticated access and closed on exit. A second run with two
peers received distinct markers before and after the scheduled change on
the same port. External access was denied during both runs. These are
per-application checks. They do not establish device-wide VPN coverage.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
