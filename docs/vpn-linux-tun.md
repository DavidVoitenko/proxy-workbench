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
with strict routing. TCP over IPv4 uses the selected HTTPS exit. Inside the
tunnel, IPv6 and non-DNS UDP including QUIC are rejected. Port 53 is
intercepted for DNS. A synthetic address can be returned locally. Actual
[resolver requests](https://wiki.metacubex.one/en/config/dns/) use DNS over
HTTPS through the same exit. No direct fallback, public listener or management
port is configured. A client outside Workbench can override these settings.
A saved profile alone does not prevent direct connections after a crash.

## Prepare a reviewed Linux service pair

Use Linux with nftables, a functioning TUN device, systemd 254 or later,
Python 3, iproute2 and GNU coreutils. Select a dedicated non-root service
account with equal numeric UID and GID. Do not use a normal login account
or share that UID with other applications. The guard allows that UID to
connect to the exit outside the tunnel. It cannot distinguish other processes
running as that UID.

Run this example as the profile owner in a local private directory with
mode 0700. Set `TUN_UID` to the dedicated service UID and select the target
architecture (`arm64` or `amd64`). Choose a new output directory.

```sh
umask 077
chmod 600 personal-default-tun.yaml
set -- vpn-policy linux-guard --profile ./personal-default-tun.yaml \
  --output ./linux-rules --core-uid "${TUN_UID:?}" --systemd arm64 --confirm-owner
proxy-workbench "$@"
```

Check the displayed UID, architecture, table, hashes and scope. Supply
the exact confirmation from this preview to write the files.

```sh
proxy-workbench "$@" --confirm "${CONFIRMATION:?}"
```

The preview writes nothing. The second command rechecks the input and creates
the complete directory without replacing an earlier one. Neither runs nftables.
The report and configuration hashes are private. The generated pair contains
no login or password. It does contain the exit address. Protect the whole
directory. Omitting `--systemd` produces only `enable.nft` and `remove.nft`
for administrators managing the lifecycle separately.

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

Grant the service account read/write access to `/dev/net/tun` under the
machine's device policy. An openable device and the capabilities of the
[systemd service](https://man7.org/linux/man-pages/man5/systemd.exec.5.html)
are both necessary. Do not change global device permissions or give
the desktop application capabilities. The unit checks the two hashes,
runs the core's syntax check, then waits for both route lookups to
select `pwbtun0`. Keep other VPNs off and that interface name free.

Check the installed files and service definitions from the local administrator
console. Stop if validation fails. Keep the reviewed files unchanged until
both units have stopped.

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
This is not a forwarded-traffic policy. The rules have no generic exception
for established connections. Another firewall can still block these paths.
If the table already exists, creation fails instead of replacing it.

## Operate the installed services

Run [the status command](vpn-linux-status.md) as an ordinary user.
`ready` covers the two units, the interface and two route lookups.
By default `firewall_verified` remains false. To compare the actual rules,
[verify an administrator snapshot](vpn-linux-status.md#verify-a-recent-firewall-snapshot)
with `--verify-firewall`. This checks one instant. Independently validate
connectivity to your own service before relying on the route.

To operate the installed pair from Desktop, start the local Linux Desktop
with `PROXY_WORKBENCH_HOST_VPN=1`. Open **Sources → VPN setup → Installed
Linux tunnel**. If the panel is hidden, enable VPN setup for the session
first. The administrator must have authorized this user to control the two
specific units. The app does not change policy or request elevation.
Leave management to the local administrator if that permission is absent.
Desktop uses the installed profile, independent of the current selection
in the export form. Review each action and refresh stale status before retrying.

- **Start installed tunnel** starts the guard before the core. A known VPN
  interface conflict or a network hold prevents a new start.
- **Stop tunnel and keep protection** leaves the guard in place, blocking
  ordinary traffic. Closing Desktop does not stop these system services.
- **Remove traffic block** is a separate confirmation available once the
  tunnel is down. It permits ordinary routing again.

[Restart delays](https://man7.org/linux/man-pages/man5/systemd.service.5.html)
start at one second, then two, four and eight seconds. The unit limits
starts to five in 120 seconds. Check failures from the local console.
If the desktop command times out, refresh status before taking further action.

## Local recovery

As administrator, stop the core first. Verify that it is down. Stop the
guard separately only if direct traffic is acceptable.

```sh
systemctl stop proxy-workbench-tun.service
systemctl status proxy-workbench-tun.service
```

```sh
systemctl stop proxy-workbench-guard.service
```

If the guard remains after a failed stop, inspect the exact table from
the preview and verify the removal file against the original hash.
Only for that same table, use `nft -f /etc/proxy-workbench/remove.nft`.
Do not flush unrelated rules. Inspect routes and the firewall again.
These units do not enable startup on boot. A reboot or externally removed
table can permit direct traffic. The guard does not protect against a
privileged local process or a compromised service account.

## Verification scope

The real service pair ran on Debian ARM64 with systemd 257 in a disposable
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
session. It did not cover physical network changes or reboot persistence.

[Browser tests](../tests/test_linux_controls193.py) used a substitute
service manager for the buttons. The [profile export](../tests/test_default_tun193.py)
used a real pinned syntax check in Chrome on macOS. No host routing
changes were made. Linux AMD64, other distributions and public networks
were not exercised in this test.
