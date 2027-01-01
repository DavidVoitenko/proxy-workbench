# Checking your own WireGuard config before import



[Русский](wireguard-profile.ru.md)



By default, this command checks a single WireGuard client file on your computer without writing anything to disk. Neither the check nor the separate export mode accesses the network, resolves hostnames, or starts a tunnel. The report does not confirm that the VPN is turned on, working, or safe.



```sh

python -m proxy_workbench.wireguard_profile --conf /local/wg-home.conf

python -m proxy_workbench.wireguard_profile --stdin < /local/wg-home.conf

```



The command prints JSON. Exit code 0 means the file can be imported (`code: importable`). Exit code 1 means rejection (`code: rejected`), and exit code 2 means an argument error. The report contains no keys, addresses, hostnames, comments, or file path. Reasons only list the code, line number, and standard parameter name.



## What is accepted



\- Exactly one `[Interface]` section and exactly one `[Peer]` section using exact `wg-quick` spelling.

\- `[Interface]` allows `PrivateKey`, `Address`, `DNS`, `MTU`, and `ListenPort`. `[Peer]` allows `PublicKey`, `PresharedKey`, `Endpoint`, `AllowedIPs`, and `PersistentKeepalive`. Required fields are `PrivateKey`, `Address`, `PublicKey`, `Endpoint`, and `AllowedIPs`.

\- Keys must be 44 base64 characters containing exactly 32 bytes. An all-zero key is rejected. If the peer's `PublicKey` matches the client's own public key, import is rejected. A `PresharedKey` matching either key is also rejected.

\- `Endpoint` is written as `IPv4:port`, `[IPv6]:port`, or `hostname:port`. `Address`, `DNS`, and `AllowedIPs` lists are comma-separated. `DNS` also accepts search domains.

\- A UTF-8 file up to 16 KiB and no longer than 256 lines. CRLF line endings, a BOM, and `#` comments are allowed.



## Why import is rejected



| Code | Reason |

| --- | --- |

| `script_hook_forbidden` | Contains `PreUp`, `PostUp`, `PreDown`, or `PostDown`. Commands from the config are never executed or copied. |

| `obfuscation_extension_forbidden` | Contains AmneziaWG obfuscation parameters (`Jc`, `Jmin`, `Jmax`, `S1`â€“`S4`, `H1`â€“`H4`, `I1`â€“`I5`, `J1`â€“`J3`, `Itime`). |

| `unsupported_key`, `unsupported_section`, `unknown_key` | `Table`, `FwMark`, `SaveConfig`, foreign sections (such as `[Socks5]`), or unknown parameters. |

| `duplicate_key`, `noncanonical_key`, `noncanonical_section`, `duplicate_section`, `multiple_peers`, `duplicate_value` | Duplicates or spelling variants that different programs might parse differently. |

| `key_malformed`, `peer_is_self`, `preshared_key_reused` | A key is malformed or misused. |

| `address_invalid`, `dns_invalid`, `endpoint_invalid`, `allowed_ips_invalid`, `number_out_of_range`, `empty_value`, `empty_list_item` | A value cannot be parsed unambiguously or is out of range. |

| `control_character`, `conf_not_utf8`, `conf_too_large`, `conf_too_many_lines`, `conf_empty` | Hidden control characters, text-direction characters, invalid encoding, or file too large. |

| `local_conf_required`, `conf_not_found`, `conf_unreadable`, `conf_changed` | The path does not point to a regular file, points to a symlink, or changed while being read. |



All detected reasons are included in the report, not just the first one.



## Summary



\- `route.scope` is `limited`, `full`, `full_ipv4_only`, or `full_ipv6_only`. `route.limited` is `true` when `AllowedIPs` does not cover the entire address range for either IPv4 or IPv6. The `includes_private_ranges` flag shows whether the route captures private ranges: LAN, CGNAT, and ULA.

\- `dns` reports whether DNS is set, how many IPv4 and IPv6 servers and search domains it contains. `servers_inside_tunnel` shows whether the servers fall inside `AllowedIPs`.

\- `ipv6` reports whether the client has an IPv6 address and whether IPv6 is routed into the tunnel.

\- `peer` reports the `Endpoint` type, whether `PresharedKey` is present, and the `PersistentKeepalive` value.



Warnings do not block import, but point out ambiguous rules:



| Code | Meaning |

| --- | --- |

| `allowed_ip_host_bits` | A network includes host bits (`10.0.0.9/24`). WireGuard will silently round it. |

| `overlapping_allowed_ips` | One network in `AllowedIPs` is contained inside another. |

| `split_default_route` | The full range is covered in halves (`0.0.0.0/1` and `128.0.0.0/1`) instead of `/0`. |

| `endpoint_inside_allowed_ips` | The server address falls inside a tunnel route without `/0`. A routing loop is possible. |

| `dns_not_set`, `dns_outside_tunnel` | DNS is not set for a full route, or DNS servers lie outside the tunnel. |

| `ipv6_not_routed`, `ipv6_address_without_route`, `ipv6_route_without_address` | IPv4 is fully routed into the tunnel while IPv6 is not, or IPv6 addresses do not match the routes. |

| `mtu_below_ipv6_minimum` | MTU is below 1280 while IPv6 is in use. |

| `file_accessible_by_others` | The file containing the private key is accessible to the group or others. The owner can run `chmod 600`. |



## Dedicated port for an application



To send traffic from a single program through your own profile without changing system-wide routes, use [wireguard-port](../gateway/wireguard-port.md). The command is available via the CLI from the Python package or app on Linux and macOS. Install the pinned Mihomo core. Check the configuration and choose the exact address of your service within `AllowedIPs`.



```sh

proxy-workbench wireguard-port --data ./data --conf ./private/home.conf \\

&#x20; --allow files.example.test=10.77.33.2:443 --seconds 600

```



Review the parameters, repeat the command with `--confirm REVIEW` from the response, and enter a new temporary password. Use address `127.0.0.1`, the port from the response, and username `workbench`. In SOCKS5 mode, pass the hostname to the service through the proxy. Do not enter the WireGuard key as the password. Stop with Ctrl+C.



Only TCP to the selected IPv4 addresses is supported. The profile's DNS settings are not applied. Port readiness does not confirm delivery. You can [specify several files or ports of stopped groups](../gateway/wireguard-port.md#use-several-profiles-or-existing-group-ports). To keep a single port, set a [schedule](../gateway/wireguard-port.md#switch-profiles-on-one-port) with a separate `--at HH:MM` in UTC for each file. When the profile switches, reconnect clients with long-lived connections. The timer is not extended.



## Temporary WireGuard in Desktop Linux



Before launching Desktop, set `PROXY_WORKBENCH_HOST_VPN=1` in the process environment. Open the owner's local interface on `127.0.0.1` and turn off LAN access to the gateway. You will need the [registration modules](#temporary-networkmanager-profile-in-linux), and for control also `nmcli`, `busctl` with JSON, and NetworkManager with `VersionId`.



1\. Open **Gateway â†’ Temporary WireGuard**. Enter the full path to your `.conf` file with permissions `0400` or `0600`. Do not paste the file contents. Choose **Review registration**. The local Desktop process reads the file. The window receives the UUID, route summary, DNS, and warnings.

2\. Check the summary and, if you agree, press **Register profile**. NetworkManager receives the keys and creates an in-memory profile for your account without auto-connect. Save the UUID. If the profile version is unavailable, manage it in system settings.

3\. Choose **Preview connect**. Check the UUID and confirm **Connect VPN**. System routes and DNS may change. **Refresh VPN status** shows the state reported by NetworkManager. Handshake and traffic delivery are not verified.

4\. After reopening the window in the same Linux session, enter the UUID and refresh the status. For a connection started by Workbench, choose **Preview disconnect** and confirm **Disconnect VPN**. Status checks and disconnecting do not require re-reading the file. Closing the window leaves the VPN on. After disconnecting, the profile may remain in NetworkManager.



Every change requires a separate confirmation within 60 seconds. On a sleep or wake signal from Desktop, a new preview is required. A new preview or status check in this panel cancels the previous confirmation, including in another tab. To cancel, close the dialog with Escape. If a response is lost, check the UUID in NetworkManager before retrying. After a connection is replaced or the profile version changes, Workbench will not stop it based on a UUID match alone.



## Temporary NetworkManager profile in Linux



Use `--register-nm` if you want to register your own profile for the current user without an intermediate `.nmconnection` file. You need Linux, local NetworkManager, the system D-Bus, and the PyGObject, Gio, GLib, and NM 1.0 modules with `keyfile_read` support available to this Python. Standard user permissions to add your own profile are required. The command does not ask for an administrator password. If the modules are missing, exporting to a private file remains available.



1\. Choose your local `.conf` file with permissions `0400` or `0600`. Review the printed summary, especially default routes and DNS settings.



&#x20;  \~\~\~sh

&#x20;  proxy-workbench wireguard-profile --conf ./private/client.conf --register-nm

&#x20;  \~\~\~



2\. If the summary matches the chosen config, pass the `register_preview` value via `--confirm`. The code is valid for five minutes and bound to the user, UUID, source file, and profile contents.



&#x20;  \~\~\~sh

&#x20;  proxy-workbench wireguard-profile --conf ./private/client.conf \\

&#x20;    --register-nm --confirm "$REGISTER_PREVIEW"

&#x20;  \~\~\~



3\. On `profile_registered`, check the UUID with `proxy-workbench host-vpn status --uuid "$PROFILE_UUID"`. Registration passes the keys to the local NetworkManager. Workbench does not request activation and does not enable auto-connect. If needed, [connect the temporary profile](#connecting-and-stopping-a-temporary-profile). After disconnecting, the profile may remain in NetworkManager memory. To remove it, use system settings after checking the UUID.



Profile creation relies on [AddConnection2](https://networkmanager.dev/docs/api/latest/gdbus-org.freedesktop.NetworkManager.Settings.html) with the `in-memory` and `block-autoconnect` flags. The profile is restricted to the current account. Field parsing support depends on the installed version of [libnm](https://networkmanager.dev/docs/libnm/latest/libnm-nm-keyfile.html). The app does not write keys to logs or a separate file. When applied, a receipt for the used confirmation stays in the user's session directory. If NetworkManager reports a stable `VersionId`, the receipt with permissions `0600` stores the registration identifiers and a random value for confirmations. It contains no WireGuard keys or addresses.



If `registration_unconfirmed` is returned, the state is unknown. Check the profile list in NetworkManager by the returned UUID before retrying. There is no automatic retry or profile deletion. On `nm_dns_not_preserved` or `nm_profile_mismatch`, config parsing did not preserve the required values. Do not disable restrictions just to import it. This feature does not create a Workbench gateway exit from WireGuard keys and does not confirm traffic flow through the VPN.



## Connecting and stopping a temporary profile



Use the `uuid` from a `profile_registered` response with `service_available: true` in the same Linux session. To connect, use the same Python with the registration modules. You need `nmcli`, `busctl` with JSON support, and standard user permissions to manage the network. The command does not elevate privileges. When `service_available: false` or an old empty receipt is present, Workbench cannot tie the registration to a profile version. Manage such a profile through system settings. The general `host-vpn connect` command only accepts saved profiles.



**Connecting changes your computer's network settings.** Check the routes and DNS in the registration summary. Traffic from other apps may also enter the tunnel. The preview shows the UUID, action, and initial state. Verify them and substitute the `service_preview` value into `CONNECT_PREVIEW`.



\~\~\~sh

proxy-workbench wireguard-profile --connect-nm "$PROFILE_UUID"

proxy-workbench wireguard-profile --connect-nm "$PROFILE_UUID" --confirm "$CONNECT_PREVIEW"

proxy-workbench host-vpn status --uuid "$PROFILE_UUID"

\~\~\~



A `connected` response means NetworkManager confirmed `activated` for the new connection. Workbench does not verify peer handshake, external IP, or DNS resolution. If the profile is already active, another NetworkManager-managed tunnel is active, or the interface name is busy, the command refuses to connect. It does not disconnect other connections.



During startup, NetworkManager may increment the `VersionId` of a temporary profile (for example, in version 1.52.1). Workbench accepts an increment of one only during its own confirmed startup. All public settings must match except the last-connected timestamp, which must fall within the startup window. Workbench also checks the temporary status of the profile and the new connection object. The new version is saved in the private receipt, and previous confirmations become invalid. Workbench does not read keys back. Do not edit or switch the profile via other apps while the command is running.



To stop it, obtain a **new** `service_preview` and substitute it into `DISCONNECT_PREVIEW`. Neither command needs to re-read the `.conf` file. Each confirmation is single-use, valid for five minutes, and bound to the action, registration, and state. For stopping, the exact connection object created by Workbench is also verified.



\~\~\~sh

proxy-workbench wireguard-profile --disconnect-nm "$PROFILE_UUID"

proxy-workbench wireguard-profile --disconnect-nm "$PROFILE_UUID" --confirm "$DISCONNECT_PREVIEW"

\~\~\~



A `disconnected` response confirms that this specific connection ended. The temporary profile stays in NetworkManager until removed or until its lifetime ends. Empty receipts of used confirmations remain in the user's session directory.



\- On `not_owned`, `invalid_receipt`, `state_changed`, or `manager_changed`, check the UUID and current state in system settings. A UUID match alone is not enough after profile changes, a lost receipt, a service restart, or a replaced connection.

\- If Workbench received the new connection ID but could not save the receipt or confirm startup, it attempts to stop only that connection. An `activation_rolled_back` response confirms the stop.

\- On `outcome_unknown`, `rollback_unconfirmed`, `disconnect_pending`, or command interruption, immediately check the state in NetworkManager. The connection may remain active. Without a confirmed ID, Workbench will not guess it from the UUID.



### What has been tested on Linux



On local build `405146a8` via the Desktop HTTP interface in isolated Linux ARM64 with NetworkManager 1.52.1, registration under UID 1000, rejection of a reused confirmation, connect, status, and disconnect were tested. Two test peers exchanged UDP datagrams over WireGuard. After disconnecting, the route, interface, and receipt were removed. The temporary profile was removed at the end of the test by a separate harness command. The VM had no external network adapter. Chrome buttons were tested separately with a mocked system bus.



In an isolated ARM64 system with NetworkManager 1.52.1, an unprivileged user registered and started a temporary profile via the CLI. Two owned test peers in separate network namespaces of one VM completed the WireGuard handshake and exchanged datagrams. Delivery was verified by interfaces and SHA-256 of the request and response. After disconnecting, the route, network interface, and activation receipt disappeared. The temporary profile itself was removed separately by the harness.



## Private file for Linux NetworkManager



The `--export-nm` mode prepares a local file with auto-connect disabled. Workbench does not call NetworkManager, does not register the connection, and does not change the computer's interfaces, DNS, or routes. Registration and connection remain separate actions by the owner.



Export is available to an unprivileged Linux or macOS user. You need your own regular `.conf` file with permissions `0400` or `0600` and no extra hard links. Prepare an existing private folder with permissions `0700` outside NetworkManager directories. Paths must not contain symlinks or parent-directory traversal. Specify a new filename ending in `.nmconnection` and the owner login on the target Linux machine (in the example, `alex`). Reading the config from stdin is not supported for export.



### Preview without writing



\~\~\~sh

proxy-workbench wireguard-profile --conf ./private/client.conf \\

&#x20; --export-nm ./private/client.nmconnection --nm-user alex

\~\~\~



Review the `summary` and `warnings` sections. The `uuid` field contains the future connection identifier; save it for manual import. Keys, addresses, hostname, and file paths are omitted from the response. `export_preview` is valid for five minutes and bound to this config, recipient, UUID, filename, and folder state. Changes to the folder may require a new preview.



### Write after confirmation



Substitute the received confirmation code into `EXPORT_PREVIEW` and repeat the original arguments.



\~\~\~sh

proxy-workbench wireguard-profile --conf ./private/client.conf \\

&#x20; --export-nm ./private/client.nmconnection --nm-user alex \\

&#x20; --confirm "$EXPORT_PREVIEW"

\~\~\~



On success, the response contains `code: keyfile_written`, `written: true`, `registered: false`, and `activated: false`. Existing files are never overwritten. Confirmation creates an empty hidden marker `.pwb-wg-used-<UUID>` with no keys, preventing reuse of the code even if the output file is deleted. After a write failure, request a new preview. The marker can be deleted after the code expires.



**The file contains the private key and, if specified, the preshared key in plaintext.** Permissions `0600` restrict access to it. Do not print its contents to a terminal, attach it to reports, or store it in a shared folder. Transfer it only by a secure method.



Export copies only parsed values from allowed fields. Comments and commands are not copied. Networks with nonzero host bits, IPv6 with MTU below 1280, and address families that have DNS or a route without an interface address must be fixed before export. Check whether `AllowedIPs` covers all traffic. The file preserves peer routes for later explicit activation.



Hand the file to the target Linux administrator for standard registration in NetworkManager without activation. Verify that the issued UUID, access restriction to the specified user, and `autoconnect=false` are preserved. Until registered, the preview UUID does not represent an installed connection. For a later `host-vpn connect`, use the UUID of the registered profile and confirm connecting separately.



## For developers



`parse(data)` returns `WireGuardProfile`. Keys, addresses, DNS, server address, and routes are excluded from `repr`. `audit(data)` and `audit_file(path)` return the report described above. Errors raise `WireGuardProfileError` with `code` and `reasons` fields. The interface is documented in the module header of `proxy_workbench/vpn/wireguard/profile.py`.



Did it not work? Ask AI or write to the project on [Telegram](https://t.me/david1799) or on [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

