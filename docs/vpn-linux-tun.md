# Use a personal HTTPS proxy for the Linux default route

**Use a local console.** Applying the guard changes local output for every user
in the network namespace. It can disconnect SSH and block DHCP, local network
services and internet access even when the tunnel fails to start. Do not apply
it over a remote-only connection. Keep a second local administrator console and
a trusted copy of the removal rules available.

This is an opt-in workflow in the current checkout. The profile, two systemd
units and firewall rules must be reviewed and installed by the administrator.
Desktop does not install services, grant permissions or ask for a root password.
Do not start the Workbench interface as root.

## Save the default route profile

1. Open **Sources → Show VPN setup for this session** and confirm the reload.
   Install the [verified core](vpn-preview.ru.md#как-открыть-панель) for the
   computer running Desktop. Check an HTTPS proxy you own. Its public IPv4
   address must match its trusted TLS certificate.
2. Open **VPN setup → Personal TUN for the default route**. Select one fresh
   HTTPS access. Leave application, country, destination and invitation
   settings off. Supply a different public IPv4 for your trusted DNS over
   HTTPS endpoint. It must accept `/dns-query` and have a certificate for
   that IP. No hostname lookup is needed to reach either server.
3. Confirm trust and choose **Check and save default route profile**.
   Review the broader routing scope. Approve exporting credentials separately
   if prompted. Changes to the selected record, saved measurement, resolver,
   installed core or network approval require a new review. A review expires
   in two minutes. The previous [split route](vpn-devices.md#save-a-personal-split-tun-profile)
   confirmation cannot authorize the default route.
4. Save `personal-default-tun.yaml` in a private folder. The JSON file is
   valid YAML. It contains the access in plaintext. Keep the exact bytes
   and restrict file access to your account. Once exported, a profile is
   independent of Desktop. Revoke compromised credentials at the provider.

The profile uses [Mihomo TUN](https://wiki.metacubex.one/en/config/inbound/tun/)
with strict routing. TCP over IPv4 uses the selected HTTPS exit. By default
IPv6 is blocked. Non-DNS UDP including QUIC is rejected in both modes. Port 53 is
intercepted for DNS. A synthetic address can be returned locally. Actual
[resolver requests](https://wiki.metacubex.one/en/config/dns/) use DNS over
HTTPS through the same exit. No direct fallback, public listener or management
port is configured. A client outside Workbench can override these settings.
A saved profile alone does not prevent direct connections after a crash.

### Allow IPv6 TCP with a measured personal exit

**After 3.2.0, from source.** Keep IPv6 blocked unless your own HTTPS
proxy can reach your IPv6 service. The address of the proxy and your
DNS over HTTPS resolver must still be two different public IPv4 addresses.

1. In **My proxies**, check this access against your own HTTPS IP echo.
   Use an IPv6 literal or [bind a fixed IPv6 address to the domain](personal-history.md#use-a-fixed-ipv6-address-for-your-https-domain).
   Enable exit lookup. The server must return its caller's public IPv6
   address. A separate site result and an unrelated echo are insufficient.
2. In **VPN setup**, choose only this account. Its **latest** successful
   check must show both IPv6 destination and IPv6 exit on that access
   revision, be unambiguous and less than 15 minutes old. Reopen the panel
   to refresh the list after checking.
3. Open **Personal TUN for the default route**. Select the destination
   platform, enter your resolver, then select **Allow IPv6 TCP through this
   HTTPS proxy**. Confirm trust and check the profile. Read the IPv6 scope
   before confirming the download. The credentials prompt remains separate.
   A changed selection or measurement requires another review.
4. For this export only, add `--confirm-ipv6` to **both** the preview and
   confirmation of `vpn-policy linux-guard` below. The profile name is
   unchanged. The command checks the exact file and does not repeat the
   measurement. The home forwarding mode remains IPv4-only.

This option allows TCP to global IPv6 destinations in `2000::/3` through
the selected HTTPS proxy. Other IPv6 literals are rejected. The profile
uses [Mihomo's synthetic IPv6 range](https://wiki.metacubex.one/en/config/dns/#fake-ip-range6)
for names. A synthetic AAAA answer alone cannot prove which address
family the proxy uses for a name. Check the peer seen by your service.
The [route rules](https://wiki.metacubex.one/en/config/rules/) contain
no direct fallback. The guard still permits the core to reach only the
approved IPv4 proxy over TCP outside the tunnel. A static export cannot
observe later changes to your access or measurements.

## Prepare a reviewed Linux service pair

Use Linux with nftables, a functioning TUN device, systemd 254 or later,
Python 3, iproute2 and GNU coreutils. Select a dedicated non-root service
account with equal numeric UID and GID. Do not use a normal login account
or share that UID with other applications. The guard allows that UID to
connect to the exit outside the tunnel. It cannot distinguish other processes
running as that UID.

Run this example as the profile owner in a local private directory with
mode 0700. Set `TUN_UID` to the dedicated service UID and select the target
architecture (`arm64`, `amd64` or [`amd64-compatible`](#older-x86-64-linux-hosts)).
Choose a new output directory.

```sh
umask 077
chmod 600 personal-default-tun.yaml
set -- vpn-policy linux-guard --profile ./personal-default-tun.yaml \
  --output ./linux-rules --core-uid "${TUN_UID:?}" --systemd arm64 --confirm-owner
proxy-workbench "$@"
```

By default both units start manually. For an **always-on guard**, read
[the boot requirements](#enable-the-guard-at-boot) first. If you have local
console access and accept losing network access for all users on every boot,
add both options to the preview and write commands. In the shell above run
the following before copying any confirmation.

```sh
set -- "$@" --always-on --confirm-network-loss
proxy-workbench "$@"
```

For optional [recovery after a network change](#recover-after-a-network-change),
read the conditions below and add both recovery flags before reviewing
the final preview. For a NetworkManager host you can also
[pause on a captive portal](#pause-on-a-captive-portal).
This is separate from boot protection.

Check the displayed UID, architecture, table, hashes and scope. For boot
protection also check `always_on`, `network_managers` and the warning.
Switching modes invalidates the previous confirmation. Supply
the exact confirmation from this preview to write the files.

```sh
proxy-workbench "$@" --confirm "${CONFIRMATION:?}"
```

The preview writes nothing. The second command rechecks the input and creates
the complete directory without replacing an earlier one. Neither runs nftables.
The report and configuration hashes are private. The generated pair contains
no login or password. It does contain the exit address. Protect the whole
directory. Use either `--systemd` or its alias `--arch` once. Omitting both
produces only `enable.nft` and `remove.nft` for administrators managing
the lifecycle separately.

### Older x86-64 Linux hosts

**After 3.2.0, from source.** If the destination uses an older x86-64
CPU without the standard build's x86-64-v3 features, request the
x86-64-v1 build explicitly. Replace `--systemd arm64` in the example
above with `--arch amd64-compatible` for both preview and confirmation.
The destination can differ from the computer preparing the files.
Use `arm64` on ARM. There is no automatic switch between builds.

1. Check `systemd: amd64-compatible` and `service_binary` in the preview.
   Verify the separately obtained archive against `archive_sha256` and
   the decompressed executable against `sha256` and `size`. These values
   come from `compatible → linux-amd64-compatible` in the
   [core manifest](../proxy_workbench/vpn-cores.json). The digest under
   `sha256["core.sha256"]` covers the checksum file itself.
2. Confirm that preview and follow [administrator installation](#administrator-installation).
   The compatible unit requires x86-64 and uses `/usr/bin/grep` to check
   for its exact digest in `core.sha256` before verifying all listed files. Recovery
   rechecks the same installation and checksums before restarting.
   To change builds, stop the tunnel, prepare a fresh pair with a new
   confirmation and install the matching set. Keep the guard procedure
   unchanged. Desktop's **Start installed tunnel** uses that system unit.
   `vpn --inventory` describes the separate core in your user account.
3. On the destination, run the following as an ordinary user.

   ```sh
   proxy-workbench vpn-policy linux-status --arch amd64-compatible
   ```

   Look for `service_binary.result` equal to `matched`, `platform` equal
   to `linux-amd64` and `cpu` equal to `compatible`. This checks the
   architecture, protected path, permissions and exact bytes of the
   installed file against the current Workbench manifest. It cannot
   identify a previously launched process or prove CPU feature support.
   A stopped tunnel still reports `ready: false`. A different host or
   binary fails the check. Without `--arch`, status skips this file check.

The [recovery wait](vpn-linux-status.md) accepts the same `--arch` option.
It checks the executable on both candidate success readings and reports
`service_binary_failed` if either fails. A timeout before the routes and
guard recover may produce no executable report. The [offline tests](../tests/vpn/test_linuxcpu184.py)
simulate systemd, the recovery supervisor and Desktop actions without
changing host routes.

## Recover after a network change

Use this option only if you authorize the **running** service to reconnect
through a different uplink using the same profile. This applies to every
manual start of this installed pair, including starts from Desktop. It
requires the separate output guard. It works with manual or boot protection.
For a dedicated gateway use the [same-uplink procedure](#restore-active-home-sharing)
below. For a host alone add both flags to the preview and write commands.

```sh
set -- "$@" --resume-on-network-change --confirm-resume
proxy-workbench "$@"
```

Check `resume_on_network_change`, `recovery_warning`, the limits and the
hash of `resume.py`. Use the new confirmation. Install the complete pair
including the extra file below. To remove this permission, stop the tunnel
and replace the pair with a reviewed version generated without both flags.

- Start manually with a single active IPv4 default route in the main
  table over an Ethernet-style link with carrier. If there is an IPv6
  default in the main table, it must be the only one and use that same
  interface. Split defaults, a missing address for a routed family or
  conflicting interface names or indices block startup and pause recovery.
- The supervisor checks the local routes and interface addresses every
  second. After startup, it also checks where the kernel would send IPv4
  and IPv6 traffic to the same test destinations used by `ready.py`.
  These lookups send no packets. If either route stops using `pwbtun0`
  or cannot be read, the supervisor stops the old core under the guard
  and starts recovery, even when Mihomo is still running and the Wi-Fi
  connection is unchanged. Look for `route_loss` in the recovery timeline
  from `proxy-workbench vpn-policy linux-status`.
  The supervisor checks both routes again after the last uplink reading
  before reporting recovery.
- The supervisor tracks the interface name and index, each default gateway
  and the preferred source address (`prefsrc`) for each routed family.
  Without a preferred source it compares the set of usable global-scope
  addresses on that interface. A single address remains the same source
  when the route stops naming it. The comparison ignores lease timers,
  route metrics, address order, link-local addresses and the values of
  temporary IPv6 addresses. If the preferred source is temporary, the
  supervisor compares the stable IPv6 addresses instead. Tentative,
  duplicate and deprecated addresses cannot establish a usable source.
  An interrupted address read also resets the stability check.
  Regenerate, review and install the complete pair to update an older
  supervisor. The supervisor compares the boot and awake clocks and,
  when available, the kernel's count of successful suspends. Without the
  counter, a sleep that adds less than one second to the clock difference
  may go unnoticed. On the first observed loss or change the supervisor stops
  the old core while the guard stays active. It waits for the new route
  to settle before starting another core.
- After two matching uplink observations the service checks the same
  systemd invocations, installed files, checksums and live numeric nftables
  rules. It starts a fresh core under the same service UID, then checks
  both TUN routes with `ready.py`. The supervisor remains the unit's main
  process. Stopping the unit also ends recovery. No timer starts a stopped
  tunnel after a reboot or after an operator stop.
- If the machine sleeps during the initial checks, review the connection
  and start the service again. During recovery a detected sleep invalidates
  earlier observations, even on the same network. If a replacement is
  already being checked, the supervisor stops it and waits for two fresh
  matching observations. That launch still counts as an attempt, and an
  interrupted check cannot reset the recovery window. When the supervisor
  detects a wake before polling the network, it stops the old core before
  waiting for route or NetworkManager replies.
- Each manual start permits **three replacement attempts total**, including
  core crashes. A new attempt must begin within **120 seconds** of the
  last healthy observation, including suspended time. A stale session,
  changed files, a mismatched guard or exhausted attempts require local
  review. The separate guard keeps its own lifecycle. If it was removed
  externally, do not assume there is any protection.
- Check `journalctl -u proxy-workbench-tun.service` for
  `TUN recovered after uplink change` and run
  `proxy-workbench vpn-policy linux-status`. A ready route does not
  establish exit connectivity. Test your own service separately. This
  option does not sign in to Wi-Fi portals, configure addressing, detect
  every VPN or add firewall exceptions. A brief interruption between
  observations on an otherwise unchanged link may go undetected.

### Pause on a captive portal

On a host with NetworkManager, add the following **after** the two recovery
flags above and before confirming the plan. This mode requires
`/usr/bin/busctl`, enabled connectivity checks and one active Ethernet or
Wi-Fi device on the primary connection. It is unavailable with home sharing.

```sh
set -- "$@" --pause-on-portal
proxy-workbench "$@"
```

Check `pause_on_portal`, `portal_source`, `portal_direct_access: false`
and `portal_warning`. Use the new confirmation to write and install the
complete set. Without this option, route recovery alone cannot detect
a portal on an unchanged uplink.

The supervisor reads cached NetworkManager status over the system bus.
A manual start requires full connectivity globally and on the main IPv4
device, including IPv6 if the connection carries its default route.
NetworkManager and the main table must agree on IPv6 default routing.
A portal, limited access, disabled checks, missing data or a mismatched
device stops the running core at the first such observation. A failed
main-route read or NetworkManager timeout also pauses the core and
resets the count of matching observations. At initial startup these
failures block the start. Look for `TUN paused` in the tunnel journal.
A new connection activation also invalidates the old core even if the
gateway and interface are unchanged.

With `--pause-on-portal`, roaming to another access point can also
trigger recovery within a single Wi-Fi network. The supervisor compares
NetworkManager's active access point before and after reading connectivity.
It pauses if the association is missing or changes during a reading.
The comparison uses neither the network name nor the MAC address. A roam that reverses
between observations may go undetected. If upgrading an installed pair,
review and install the newly generated files to update `resume.py`.

Recovery requires two matching full observations on the same activation,
device and, for Wi-Fi, access point. The supervisor rechecks the service,
guard and connectivity before and after launching the replacement. It
checks the service, guard and running core again after the last
NetworkManager read, before reporting recovery. The
same three-attempt and 120-second limits apply, including Wi-Fi roaming.
The supervisor never visits a login page,
triggers a connectivity probe, submits credentials or opens a direct
firewall path. **The guard can block NetworkManager's own checks and
portal access.** If the cache cannot return to full, the service stays
blocked and recovery expires. Use a known working network, verify local
status and start manually after review. Cached status can lag changes
and does not prove that the exit is reachable.

## Use a dedicated home gateway

**Use an isolated Ethernet segment on a dedicated Linux machine with a
local administrator console.** These rules drop all other forwarding on
the gateway. They can interrupt other users, SSH, DHCP and container
networking. Do not use a router serving other networks or a remote-only
machine. Prepare the recovery steps offline first.

1. Prepare the personal default-route profile and service account as above.
   Give the dedicated LAN interface one static private IPv4 address with a
   prefix between `/24` and `/30`. Bring the link up. Each approved client
   must have a direct return route on this link. Start with global and
   per-interface IPv4 forwarding off. Leave `pwbtun0` free.
2. Adapt the preview below. Repeat `--home-client` for up to 16 of your own
   devices. Use a distinct fixed host address on this subnet and the device's
   lower-case unicast MAC. IP and MAC addresses can be imitated. Keep
   untrusted devices off the segment. Choose the correct CPU architecture.

```sh
set -- vpn-policy linux-guard --profile ./personal-default-tun.yaml \
  --output ./home-rules --core-uid "${TUN_UID:?}" --systemd arm64 \
  --confirm-owner --always-on --confirm-network-loss \
  --home-link homewan0 --home-address 192.168.65.1/24 \
  --home-client 192.168.65.10@02:05:04:03:02:01 --confirm-home
proxy-workbench "$@"
```

3. Check the gateway, LAN, device count, file hashes and boot policy.
   Use only the new approval from this preview. Run
   `proxy-workbench "$@" --confirm "${CONFIRMATION:?}"`. The command writes
   ten files in a new private directory, eleven with recovery enabled.
   It does not configure the machine.
   The files contain local network identifiers. Keep them private.
4. Complete [administrator installation](#administrator-installation),
   including the three home files and their checksum, **before** starting
   any service. [Enable the guard at boot](#enable-the-guard-at-boot).
   Start the tunnel as usual. It requests the home service. Check
   `proxy-workbench vpn-policy linux-status --home` separately. A working
   host tunnel alone does not establish a working gateway.
5. On each approved client set the fixed address, prefix and gateway
   (here `192.168.65.1`). Choose a public IPv4 DNS destination you trust
   for the tunnel to intercept. The LAN address does not serve DNS or DHCP.
   Keep other routes, Wi-Fi, mobile data and alternative IPv6 connectivity
   off during verification. Test DNS and your own HTTPS service from the
   client, including with the tunnel stopped. A different uplink on the
   client is outside this guard's control.

The service checks the live table and link before changing
[per-interface forwarding](https://docs.kernel.org/networking/ip-sysctl.html)
on the LAN and TUN. It leaves global forwarding off. Only approved IPv4
TCP and UDP port 53 traffic can pass between the two links. The rules
reject local and reserved destinations except the profile's synthetic DNS
range. The LAN cannot reach host services. There is no NAT or proxy listener.
IPv6, QUIC and other UDP traffic cannot be forwarded. The service is bound
to both the guard and tunnel. A failure to start it can leave the host
tunnel active with no client access.

### Restore active home sharing

To let a running gateway recover after a short outage, start with the home
preview above. Keep the same approved devices. Add all three flags **before**
confirming the new plan.

```sh
set -- "$@" --resume-on-network-change --confirm-resume --confirm-home-resume
proxy-workbench "$@"
```

Check `home_resume`, `same_uplink_only`, the device count and the file hashes.
Repeat the command with `--confirm` and the new digest. Install the entire
reviewed set including `resume.py` and the updated home helper and pins.
Use the normal manual start. Keep one IPv4 address per Ethernet link,
separate LAN and uplink subnets and one on-link IPv4 default gateway.
Use a trusted, fixed network. The checks cannot authenticate a network
that reuses the same addresses and interface identifiers.

The supervisor watches both TUN routes and the same main-table defaults
and addresses as for [host recovery](#recover-after-a-network-change). On loss
it closes LAN forwarding first, then TUN forwarding and stops the old core.
The nftables guard stays in place. Recovery requires the original uplink
name, index, MAC, IPv4 address, prefix and gateway, the same IPv6 default
and stable sources if present, plus the same LAN interface and address.
The [attempt and time limits](#recover-after-a-network-change) apply.
Changing uplinks requires a fresh manual start after local review.

The supervisor checks the installed set, live firewall, new TUN routes,
direct return path for every client and the running home service invocation.
It enables forwarding on the new TUN first and the LAN last. Stopping
sharing during the outage leaves it off when the host recovers. No system
unit is started by the supervisor. If a suspend is detected while restoring
sharing, the supervisor keeps forwarding off or closes it again before
retrying. If the service account cannot update
per-interface forwarding, keep the guard and review the local service log.
Do not enable global forwarding to compensate.

Check `journalctl -u proxy-workbench-tun.service` for `Home forwarding recovered`.
Run `proxy-workbench vpn-policy linux-status --home` and repeat the client
checks above. The home unit can remain active while forwarding is suspended.
Unit status alone cannot establish client access.

## Administrator installation

Review each file in a private staging directory under administrator control.
Never load a unit or firewall file from a user-writable location. Recompute
hashes after copying and compare with the separately recorded review.
Use the exact Linux executable from the project's
[core pins](../proxy_workbench/vpn-cores.json). The executable is distributed
separately. Do not substitute the Desktop host's binary.

Install regular files in the locations below. The directories and every
parent must be root-owned and protected against modification by other users.
Allow directory traversal for the service and for local status checks.
Use the service's dedicated group wherever the table specifies **service**.

| File | Destination | Owner and mode |
| --- | --- | --- |
| Linux Mihomo executable | `/usr/local/libexec/proxy-workbench/mihomo` | root, 0755 |
| `personal-default-tun.yaml` | `/etc/proxy-workbench/` | root, service group, 0640 |
| `core.sha256`, `ready.py` | `/etc/proxy-workbench/` | root, service group, 0640 |
| `guard.sha256`, `enable.nft`, `remove.nft` | `/etc/proxy-workbench/` | root, 0600 |
| `proxy-workbench-guard.service`, `proxy-workbench-tun.service` | `/etc/systemd/system/` | root, 0644 |
| Network recovery only · `resume.py` | `/etc/proxy-workbench/` | root, service group, 0640 |
| Home only · `home-ready.py`, `home.sha256` | `/etc/proxy-workbench/` | root, 0600 |
| Home only · `proxy-workbench-home.service` | `/etc/systemd/system/` | root, 0644 |

Grant the service account read/write access to `/dev/net/tun` under the
machine's device policy. An openable device and the capabilities of the
[systemd service](https://man7.org/linux/man-pages/man5/systemd.exec.5.html)
are both necessary. Do not change global device permissions or give
the desktop application capabilities. The unit verifies the pinned files,
runs the core's syntax check, then waits for both route lookups to
select `pwbtun0`. Keep other VPNs off and that interface name free.

Check the installed files and service definitions from the local administrator
console. Stop if validation fails. Keep the reviewed files unchanged until
all installed units have stopped. For the home gateway, first run
`sha256sum --strict -c /etc/proxy-workbench/home.sha256` and check
the result before proceeding.

```sh
sha256sum --strict -c /etc/proxy-workbench/core.sha256
sha256sum --strict -c /etc/proxy-workbench/guard.sha256
nft -c -f /etc/proxy-workbench/enable.nft
systemctl daemon-reload
systemctl start proxy-workbench-tun.service
```

The [nftables](https://netfilter.org/projects/nftables/manpage.html) table
uses a drop policy for local output. It allows loopback, the named TUN
interface and TCP from the service UID to the exact exit IP and port.
The default pair leaves forwarding alone. The home variant also restricts LAN input and forwarding. The rules have no generic exception
for established connections. Another firewall can still block these paths.
If the table already exists, creation fails instead of replacing it.

## Enable the guard at boot

**This can leave the computer offline after every restart.** Use the
`--always-on` pair only on a machine with local storage and a local
administrator console. Verify that the uplink can work with the strict
output rules, for example with static addressing. A DHCP lease may fail
to renew. Keep the [recovery steps](#local-recovery) available offline.

Check which service configures each uplink. Use this mode only with
`systemd-networkd.service`, `NetworkManager.service` or `networking.service`.
The guard runs before [network-pre.target](https://man7.org/linux/man-pages/man7/systemd.special.7.html)
and those services. Enabling it adds [required dependencies](https://man7.org/linux/man-pages/man5/systemd.unit.5.html)
to all three, even on a system with just one installed. If the hash check
or rule load fails at startup, systemd blocks the listed managers from
starting. A manual start on an already connected system cannot undo earlier
traffic. This mode cannot cover networking in the initramfs, independent
interface scripts, a different manager or a later firewall reset.

First test the installed pair locally as above. Set `REVIEWED_TABLE`
to the exact table name from the preview. From the administrator console,
stop only the tunnel and compare the remaining rules with `enable.nft`.
Continue only if they match. Enable **only the guard** for future boots.

```sh
systemctl stop proxy-workbench-tun.service
systemctl is-active proxy-workbench-guard.service
nft -n list table inet "${REVIEWED_TABLE:?}"
```

```sh
systemctl enable proxy-workbench-guard.service
systemctl is-enabled proxy-workbench-guard.service
```

Check that the actual manager lists `proxy-workbench-guard.service` in
both `Requires` and `After` with `systemctl show -p Requires -p After`
followed by its service name. Stop and investigate any missing dependency.
On the next local boot check the unit and the exact table name recorded
in the preview before starting the tunnel.

```sh
systemctl is-active proxy-workbench-guard.service
nft -n list table inet "${REVIEWED_TABLE:?}"
systemctl start proxy-workbench-tun.service
```

The tunnel still starts manually. Output stays restricted while the
tunnel is stopped, if its startup fails or if the core exhausts its retries.
Enabling the guard does not continuously monitor or repair the table.

## Show the installed tunnel panel

**After 3.2.0, from source.** In local Desktop, choose **Sources → Show
VPN setup for this session** if needed, then **VPN setup → Show installed
tunnel panel**. Approve the browser prompt and the separate system dialog
within 60 seconds. On Linux this requires [Zenity](https://manpages.debian.org/trixie/zenity/zenity.1.en.html)
at `/usr/bin/zenity` in a graphical session. Cancel is the default.
Windows uses its own dialog. On macOS only status checks are available.

This shows the panel for all local tabs of this Desktop instance until
you quit. Reload other tabs to see it. No listener or tunnel starts.
Service commands require their own checks and approvals. No setting is
saved and the other system VPN, WireGuard and Tailscale tools stay off.

The button is unavailable in portable copies and standalone browser
servers. An explicit `PROXY_WORKBENCH_HOST_VPN=0` disables this opt-in.
If your launch environment already sets `PROXY_WORKBENCH_HOST_VPN=1`,
the installed panel is already available with the other host controls.
If a prompt expires or the computer sleeps, review again.

## Operate the installed services

Run [the status command](vpn-linux-status.md) as an ordinary user.
`ready` covers the two units, the interface and two route lookups.
By default `firewall_verified` remains false. To compare the actual rules,
[verify an administrator snapshot](vpn-linux-status.md#verify-a-recent-firewall-snapshot)
with `--verify-firewall`. This checks one instant. Independently validate
connectivity to your own service before relying on the route.

Open the installed pair from **Sources → VPN setup → Installed Linux
tunnel**. If the panel is hidden, enable VPN setup for this session and
[show the installed tunnel panel](#show-the-installed-tunnel-panel). The administrator must have authorized this user to control the two
specific units. Controlling home sharing separately also needs permission
to start and stop `proxy-workbench-home.service`. The app does not change
policy or request elevation.
With boot protection enabled, reserve guard stop permission for the local
administrator. Leave any action without permission to that administrator.
Desktop uses the installed profile, independent of the current selection
in the export form. Review each action and refresh stale status before retrying.

- **Start installed tunnel** starts the guard before the core. A known VPN
  interface conflict or a network hold prevents a new start.
- **Stop tunnel and keep protection** leaves the guard in place, blocking
  ordinary traffic. Closing Desktop does not stop these system services.
- **Remove traffic block** is a separate confirmation available once the
  tunnel is down. With manual units this permits ordinary routing again.
  **With boot protection enabled, use local recovery instead.** Desktop
  withholds the removal action if startup is enabled, another service
  depends on the guard or systemd cannot confirm the dependency state.
  A previous confirmation expires when these dependencies change.

Without network recovery, [restart delays](https://man7.org/linux/man-pages/man5/systemd.service.5.html)
start at one second, then two, four and eight seconds. The unit limits
starts to five in 120 seconds. Check failures from the local console.
If the desktop command times out, refresh status before taking further action.

When systemd refuses the next restart, `vpn-policy linux-status` reports
`core=failed` with `ready=false`. The guard has a separate status.
Check the journal, the dedicated table and the installed profile from
the local console. After correcting the cause, an administrator can clear
the start limit for the tunnel alone with
`systemctl reset-failed proxy-workbench-tun.service`. This leaves the
guard running. Choose **Start installed tunnel** again and verify the exit
before resuming work. For a gateway, check sharing on the client too.

### Control home sharing in Desktop

With the [dedicated gateway](#use-a-dedicated-home-gateway) installed,
open **Sources → VPN setup → Installed Linux tunnel** and refresh the
status. The panel checks the third service and its links to the guard and
tunnel. A normal host-only installation has no sharing buttons.

1. Choose **Start installed tunnel**. Check the warning about sharing
   with the administrator's approved devices. A start can restore sharing
   even if it was previously stopped.
2. Check both the host route and home gateway messages. If the host
   tunnel works but sharing is stopped, choose **Start sharing over the
   tunnel** and confirm. A failed home service needs local review. A
   network hold prevents a new start.
3. Choose **Stop sharing and keep the tunnel** to disconnect LAN clients
   while keeping the host's route and guard. This only stops the current
   service. A tunnel restart can reactivate it. To withdraw approval
   permanently, the administrator must replace the installed configuration
   from the local console.
4. To stop both, choose **Stop tunnel and keep protection**. Desktop
   cannot remove the guard while the home service is bound to it. Follow
   [local recovery](#local-recovery) for that last step.

Changing the units, installed files, routes or network state can expire
a pending confirmation. Refresh and review the current scope before
retrying. A service may refuse the operation if your account lacks the
specific systemd permission. No passwords or LAN client addresses are
sent to the panel. An active unit alone cannot confirm client connectivity.

## Local recovery

For a home gateway first disconnect clients, stop
`proxy-workbench-home.service` locally with `systemctl stop` and verify
that the LAN and TUN forwarding flags have returned to zero. If an
interface is missing or a check fails, keep the guard and investigate
from the local console. Desktop keeps **Remove traffic block** unavailable
while the home unit depends on the guard, even after disabling boot startup.

As administrator, stop the core. Verify that it is down. Stop the
guard separately only if direct traffic is acceptable.

```sh
systemctl stop proxy-workbench-tun.service
systemctl status proxy-workbench-tun.service
```

If you enabled boot protection, disable it **before** stopping the
guard. This removes the boot and manager dependencies while the current
rules stay in place. Skip this step for the default manual pair.

```sh
systemctl disable proxy-workbench-guard.service
systemctl is-enabled proxy-workbench-guard.service
```

Expect `disabled` and a nonzero exit from the last command. Confirm that
the manager no longer requires the guard. If the manager is down after
a failed boot, start that machine's usual manager from the local console
once the guard has been released.

```sh
systemctl stop proxy-workbench-guard.service
```

If the guard remains after a failed stop, inspect the exact table from
the preview and verify the removal file against the original hash.
Only for that same table, use `nft -f /etc/proxy-workbench/remove.nft`.
Do not flush unrelated rules. Inspect routes and the firewall again.
After disabling startup, the pair can be used manually. A reboot without
the enabled guard or an externally removed table can permit direct traffic.
The guard does not protect against a privileged local process or a
compromised service account.

## Verification scope

### A measured IPv6 exit and route recovery

In an isolated Debian ARM64 guest with no external network adapter, the
personal check connected through an authenticated HTTPS proxy to an
IPv6 echo with its own TLS certificate. The echo returned the IPv6 peer
it received. The Desktop owner API then verified and exported the
default-route profile. Its bytes matched the file used by the installed
systemd service with Mihomo 1.19.35.

An application with no proxy setting sent TCP over IPv4, over a literal
IPv6 address and to a name using a synthetic AAAA answer. The controlled
proxy logged the corresponding CONNECT targets. The IPv6 service verified
the upstream IPv6 peer and returned a unique marker for each request.
The DNS TXT check reached the approved DoH endpoint through the same
proxy. After deliberately taking down the guest tunnel, the supervisor
recreated it. All three TCP paths and the DNS check worked again.

The control run kept IPv6 disabled. Before and after recovery, the IPv6
literal was rejected and the AAAA answer was empty. Both runs included
attempts to reach a private IPv6 address and to send UDP on ports 443
and 4455. The virtual uplink capture saw no unexpected outbound traffic
and reported no dropped packets. Both runs ended with a normal Desktop
stop. These observations cover the isolated guest, synthetic credentials
and simulated Wi-Fi only.

The [Desktop and handoff tests](../tests/vpn/test_tun_ipv6_171.py) also
cover mismatched families, expired consent, changed measurements and
the generated profiles for each target system. They do not operate the
host's network or establish live macOS or Windows routing.

[Network recovery tests](../tests/vpn/linux/test_linuxresume202.py) run the CLI
and its generated supervisor with synthetic links, unit states, rule
counters, file metadata and route-check results. They exercise replacement,
rejection of stale sessions, operator stops and bounded retries. These
tests do not change host routes or exercise a physical network.
[Portal recovery tests](../tests/project/test_vpsroute211.py) exercise the
generated supervisor with simulated system bus replies, including a
portal that returns during recovery. They do not run NetworkManager or
sign in to a portal. [Wake tests](../tests/vpn/linux/test_wake321.py) simulate sleep
during route, portal and home forwarding checks, a core exit and a local
stop during the final observation.

The manual service pair ran on Debian ARM64 with systemd 257 in a disposable
Linux guest without an external network adapter. A veth link connected
two isolated namespaces. The test used a dedicated UID for the core and
a separate, authorized operator for the three actions. The Desktop control
backend requested each action through systemd. The separate unauthorized
account could read status but could not stop the tunnel.

The guest received application markers through an authenticated HTTPS exit
by IPv4 address and by a synthetic DNS name. A DNS TXT query reached the
test resolver over HTTPS through that exit. After a forced core exit,
the nftables counters increased on both TCP and UDP probes, the guard
remained and systemd restarted the core. A fresh request then succeeded.
The virtual uplink capture found no application traffic outside the
selected exit. The two stop actions restored both routes and removed
the dedicated table. The test checked one crash and recovery in a running
session. It did not cover physical network changes.

A separate cold boot into `multi-user.target` on Debian ARM64 with systemd
257 loaded the opt-in guard before `network-pre.target` and before any
virtual uplink existed. The core stayed off until manually started. Five
blocked probes were counted during a forced outage. After the tunnel stopped,
Desktop withheld release until startup was disabled. The guard remained
active through disablement. Stopping it separately restored both routes.
In a second disposable guest, a deliberately changed rules file failed
verification and prevented a dependent test `networking.service` from
starting. This used systemd with a stand-in service and no physical NIC.
Real network managers, early network boot and other firewalls still need
host-specific review. [Offline tests](../tests/vpn/test_guard197.py) also
check consent and confirmation binding.

In a separate run, a guest LAN client reached an HTTPS exit by address
and name. A client with a different address and a request for a local
service were denied. The allowed path stopped while the core was down
and recovered after restart. A unique query reached the test DNS server
through the exit. A real [QUIC client](https://aioquic.readthedocs.io/en/latest/asyncio.html)
sent its initial packet into the TUN before and after the crash. Neither
attempt reached the uplink. The same test service completed the handshake
and echoed data after guard removal. The links were virtual.
[Gateway tests](../tests/vpn/linux/test_home_gateway198.py) cover the preview,
selection, installed status and recovery constraints.

[Browser tests](../tests/vpn/test_linux_controls193.py) used a substitute
service manager for the buttons. The [profile export](../tests/vpn/test_default_tun193.py)
used a real pinned syntax check in Chrome on macOS. No host routing
changes were made. Linux AMD64, other distributions and public networks
were not exercised in this test.

### Recovery on Debian x86-64

Two x86-64 guests ran Linux 6.12.117, systemd 257.13 and the verified
Linux amd64 build of Mihomo 1.19.35 under QEMU. The guests had no external
network adapter. Each had a virtual Ethernet pair with a controlled proxy,
resolver and test endpoints in a separate network namespace. The service
and guard files were generated from `9a086bda` with boot protection and
recovery enabled. The installed files matched their recorded SHA-256 values.
The first guest used the IPv6 profile also checked against the Desktop
export in a separate guest. The second kept IPv6 disabled.

In both boots systemd marked the guard active before `network-pre.target`.
The core started only on a separate local command. The first interruption
killed the core process. The second took the tunnel interface down.
After each interruption the same supervisor started a new core, the guard
kept its original invocation and both TUN routes returned. The following
observations held initially and after both recoveries.

| Check | IPv6 TCP enabled | Default profile |
| --- | --- | --- |
| IPv4 TCP to the test service | Proxy returned the unique marker | Same |
| IPv6 TCP by literal address and by name | Both reached the test service through the proxy | IPv6 rejected, no AAAA answer |
| DNS TXT to a new name | The approved DoH endpoint received the nonce | Same |
| UDP probes on 443 and 4455 | No packet observed on the virtual uplink | Same |
| Capture totals over all three stages | 405 packets, zero capture drops | 253 packets, zero capture drops |

Neither capture contained an unexpected outbound packet. Before the core
started and after it stopped, direct TCP attempts on both families were
blocked. Stopping the tunnel left the guard active until its separate
local stop. The test did not cover a physical ISP, real credentials or
a Windows or macOS tunnel.

#### Retest on x86-64 without AVX2

In a separate Debian 13.8 guest, QEMU exposed a Nehalem CPU with
SSE4.2 and no AVX or AVX2. At `34ae2844` the generated Linux service
files selected the [compatible core](#older-x86-64-linux-hosts).
The installed service file matched the executable digest from the
release manifest. The guest had no external network adapter.

With IPv6 TCP enabled, the active supervisor replaced the core twice,
first after a process kill and then after the TUN interface went down.
The original guard stayed active. The same IPv4 and IPv6 TCP checks
and fresh DoH queries passed at all three stages. Direct TCP was blocked
before startup and after shutdown. The virtual uplink capture counted
399 packets, no capture drops and no unexpected outbound packet. These
observations are limited to that guest and its synthetic test network.

### Five consecutive core crashes on a protected gateway

The [crash probe](../packaging/vm_lab/kill_switch.py) ran in a diskless
Debian ARM64 guest with systemd 257. The gateway used boot protection,
home sharing and systemd restarts, with network recovery disabled. A
second ARM64 guest supplied the LAN client. A virtual Ethernet pair
connected the gateway to a separate namespace hosting the authenticated
HTTPS exit and the echo service. Neither guest had a path to the host
network or the internet.

Five SIGKILLs terminated five successive Mihomo processes in under two
minutes. The first four replacements became active after 1.19, 2.19,
4.20 and 8.23 seconds. After each restart, the gateway and the client
could reach the echo service through the exit. After the fifth crash,
systemd refused the next start. The ordinary user's status command
reported a failed core, a missing TUN and an active guard. The probe
verified the live rules separately with administrator privileges.

During each outage, after the final failure and after an operator stop,
both IP families had a route to the virtual uplink. Each round added
14 drops to the output counter. Probes covered TCP, UDP on ports 53,
443 and 3478, another UID using the exit address and port, and the core
UID using the wrong port. Loopback still worked. The LAN client could
not connect. The uplink capture across the crash cycle and operator
recovery recorded 165 outgoing IP packets, all TCP to the approved
exit port, with zero capture drops.

Clearing the tunnel's start limit allowed the operator to start it
through the Desktop controller. Stopping it through the same controller
left the original guard active. The direct QUIC echo succeeded after
separate administrator removal of the guard.

To repeat this destructive test, use only a disposable two-guest
fixture with the same closed links. Inside the prepared gateway, call
`kill_switch.exercise(operate, echo, client)` once both clients have
a working tunnel. The fixture provides the authorized Desktop action,
a fresh marker round trip to the specified test IP, and an independent
LAN check accepting `ok` or `deny`. Check the final
`CRASH_STOP_PROTECTED` record before releasing the guard for the direct
control. The [offline checks](../tests/project/test_killtest215.py) cover the
generated units and capture filter. They do not boot the guests.

### Recovery after an uplink disappears

In a disposable Debian ARM64 guest with systemd 257, the authorized
non-root operator started the installed pair. Removing its virtual
Ethernet interface dropped the route. The guard stayed active and a
direct TCP connection failed. With a replacement interface and default
route, a new TUN came up in the same service invocation. IPv4 and IPv6
route checks passed. The test service received the fresh request from
the configured HTTPS exit. Forcing the core to exit triggered another
successful recovery. A manual stop during the next outage prevented the
tunnel from restarting when the link returned. The uplink capture found
no unexpected application packets. The guard was removed separately from
the local console after the test.

The [supervisor tests](../tests/vpn/linux/test_linuxresume202.py) simulate short and
long suspension on an unchanged link, altered files, a changed firewall,
loss of the guard and retry exhaustion. A real laptop suspend, physical
Wi-Fi and captive-portal sign-in were outside this guest.

### Captive portal and monitoring failures

In a disposable Debian ARM64 guest with systemd 257 and NetworkManager
1.52.1, the operator started the installed pair once through the Desktop
controller. NetworkManager made periodic HTTP checks against a local test
endpoint reached over loopback. Returning a login page in place of its
expected response produced `portal` on the same virtual Ethernet link.
The TUN disappeared and returned automatically when the response returned
to normal. A NetworkManager timeout caused a second pause and recovery.

For the third pause, the route reader became temporarily unavailable.
With the portal still present after the reader returned, changing to a
replacement interface kept the tunnel paused. Full connectivity restored
the TUN on that interface. All three recoveries kept the original supervisor
and guard, created a new TUN, passed both route checks and delivered a
fresh TCP request through the test HTTPS exit. Direct TCP failed during
the pauses. The capture on both uplinks found no unexpected IP traffic.

The [route detection tests](../tests/project/test_wake216.py) exercise the
generated supervisor offline, including an interrupted final check and
the outage deadline. The guest had both IPv4 and IPv6 routes. With no
IPv6 default in a separate run, the TUN failed its dual-route readiness
check. The local HTTP fixture does not establish access to a public
connectivity server through the guard or test a physical Wi-Fi login.

### Wi-Fi roaming with an active Linux tunnel

A separate isolated Debian ARM64 guest ran NetworkManager 1.52.1,
wpa_supplicant, three hostapd access points and a station on simulated
`mac80211_hwsim` radios. NetworkManager configured both default routes
from static profiles and checked a loopback HTTP endpoint over IPv4 and
IPv6. After one Desktop controller start, the station roamed between two
access points with the same SSID, gateway and connection activation,
switched to another SSID, then returned while the endpoint reported a
portal. Direct TCP failed during the portal pause. Recovery finished
automatically after both connectivity checks returned to full.

All three transitions kept the same supervisor and guard, launched a
new Mihomo process, created a fresh TUN and passed both route checks.
Each delivered a new IPv4 TCP request through the test HTTPS exit.
During repeated IPv4 and IPv6 probes to TCP port 443 and UDP ports 53
and 443, the station capture recorded no unexpected outbound IP traffic
and no capture drops. The [offline tests](../tests/project/test_tunwifi216.py)
also cover a change during a connectivity reading and a missing association.
The guest had no external network. This test did not cover physical radios,
DHCP, public connectivity checks or signing in to a portal.

### DHCP, sleep and portal sign-in in one session

In another isolated Debian ARM64 guest the Desktop controller started
the protected tunnel once. The Wi-Fi station roamed within one activation,
then the guest entered `s2idle` and woke on an RTC alarm. The simulated
access points shared the sleeping guest, so the lab restarted hostapd
on the access points at wake. NetworkManager reconnected the station
automatically. The DHCP server rejected the old lease and supplied a
different IPv4 address with the same gateway. Switching to another SSID
then changed both the address and gateway and triggered a portal pause.

A local HTTP client submitted the test portal's form. An invalid voucher
kept the tunnel paused. After the server accepted a valid voucher and
NetworkManager reported full connectivity on both families, the tunnel
returned automatically. All three recoveries kept the original guard
and supervisor, replaced the core and TUN, and delivered fresh IPv4 TCP
traffic through the test HTTPS exit. Direct TCP failed during the pause.
The station capture showed no unexpected outgoing IP packets and no
capture loss during repeated IPv4 and IPv6 TCP and UDP probes.

The lab ran the login form and connectivity checks over guest loopback.
Workbench did not submit the form or permit a direct connection to an
external portal. Physical radios and public sign-in services were outside
this test. The [lease tests](../tests/project/test_handoff217.py) isolate a source
change without sleep or a new connection, including a change during the
last check before restart.

### Route loss and a second sleep during a portal pause

In an isolated Debian ARM64 guest the non-root Desktop operator started
the tunnel once. Taking the TUN link down left Mihomo running and the
physical Wi-Fi unchanged. The supervisor detected route loss, replaced
the core and restored both routes. During a portal pause the guest
entered `s2idle` twice, woke on RTC alarms and received a new DHCP lease.
The access points shared the sleeping guest and the lab restarted them
on each wake. Direct TCP failed during both pauses. An invalid test
voucher left the portal active. After a local test client completed
sign-in, the tunnel returned automatically. Switching to another Wi-Fi
triggered the third recovery.

The supervisor and guard stayed in the same service invocations and each
new TUN delivered a fresh request through the guest's HTTPS test exit.
The station capture showed no unexpected outgoing IP packets and no
capture loss. A Desktop stop held across later Wi-Fi changes. This test
used simulated radios and a loopback login service with no external
network. The [offline checks](../tests/vpn/linux/test_roam323.py) also exercise
loss of one route, sleep and manual stop during the final checks.

### Address changes without a new activation

In a diskless Debian ARM64 guest with no external network, NetworkManager
1.52.1 reapplied the active Wi-Fi profile on a simulated radio. The
station switched from DHCP to a static address, dropping `prefsrc` from
the IPv4 default. It then changed only the IPv4 address and finally only
the IPv6 address. Both default routes stayed identical across the last
two changes. The test disabled IPv6 duplicate address detection on the
isolated station during these changes to separate them from tentative
address handling.

All three recoveries kept the original activation, access point, supervisor
and guard. Each replaced Mihomo and the TUN, passed both route checks and
delivered a fresh IPv4 TCP request through the local HTTPS exit. Adding
and removing a kernel-generated temporary IPv6 address left the same TUN
running. The station capture showed no unexpected outgoing IP packets
or capture loss during IPv4 and IPv6 probes to TCP port 443 and UDP
ports 53 and 443. This tests blocking on those ports, without establishing
a QUIC session or using a public service. The [offline tests](../tests/project/test_vpnguard219.py)
also exercise interrupted reads, changing interface identity, inconsistent
IPv6 defaults and a change during the last check before launch.

### Home recovery after route loss

In a separate run with two isolated ARM64 Linux guests, removing the main
IPv4 default route stopped the TUN and blocked the approved client. Returning
the same route restored DNS and TCP through a fresh TUN under the same
supervisor. The unlisted client address and LAN access to the gateway
remained blocked. Stopping sharing through the Desktop controller during
a second outage let only the host reconnect. The virtual uplink capture
found no unexpected application packets. This test used systemd 257,
a virtual Ethernet link and a local HTTPS proxy. It did not exercise a
physical network, a public exit or real suspend.
[Offline tests](../tests/project/test_linuxresume207.py) also cover route loss
inside the TUN, changed links, service replacement, altered firewall rules
and failure while enabling the LAN.

### Home gateway with a separate router client

Two diskless ARM64 Linux guests used separate kernels and a private
Ethernet link over a Unix datagram socket pair. Neither had a bridge or
NAT to the host. The gateway ran Debian with systemd 257, the reviewed
three-unit installation and the pinned Mihomo core. The test exit,
HTTPS origin and resolver were in a separate namespace behind the
gateway. All example addresses were confined to the lab.

The other guest used the OpenWrt 25.12.6 armsr/armv8 root filesystem in
a chroot. Its own `ip` configured `192.168.65.10/24` with the gateway
`192.168.65.1`. Its `wget` verified the local test CA and requested the
origin by IPv4 address and DNS name. Each request carried a fresh random
marker. The service echoed the marker and the source it observed.
All eight HTTPS responses identified the configured exit. The router
needed no Workbench, tunnel client or proxy setting.

| Action | Observed outcome |
| --- | --- |
| Before startup | The approved client could not reach the service. |
| Start the tunnel through the Desktop controller | Both HTTPS requests succeeded. An unlisted IP and connections to the gateway host were denied. |
| Stop sharing | Client access stopped. The host retained its tunnel and could still reach the service. |
| Start sharing again | Both HTTPS requests succeeded without restarting the core. |
| Bring the client link down and back up | Access failed while down and both requests succeeded after the link and route returned. |
| Force a core exit | Client access stopped during the outage. Both requests succeeded after systemd restarted the core. |
| Stop the tunnel | The client lost access. The guard remained until separate local administrator recovery. |

The non-root operator used the same Desktop controller as the buttons.
A separate account failed to stop sharing. Chrome covered the
[interactive decisions](../tests/vpn/test_home_controls200.py) with a stand-in
service manager. A virtual link and the OpenWrt user space do not test
a physical router, switch, television, Wi-Fi or vendor firmware.

To repeat on your dedicated LAN, use a test HTTPS endpoint you control
that returns the peer IP and a fresh marker. Verify each result against
the known exit and its server log. Test the numeric address only if the
certificate covers that IP too. Keep certificate verification enabled.
Disconnect every alternative path before testing a stop. If a client
can still reach the endpoint with sharing stopped, disconnect that
client and review its routes before continuing.
