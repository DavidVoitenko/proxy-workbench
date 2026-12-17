# Prepare a personal TUN profile for macOS

This checkout supports profile generation, an offline check with the
installed core, and preparation of files for an administrator. The Mac
service requires a separately signed helper. No signed helper ships with
this checkout. A successful export is not proof of a running VPN.

## Select the target system

Open **Sources → Show VPN setup for this session**, then **VPN setup**.
Select one recently checked personal proxy. Choose **macOS** in the
profile's target selector before confirming trust. Linux remains the
default for existing exports. Changing platforms clears your approval.

- **Personal split TUN profile** captures only the listed routes and
  the chosen DNS address. The client does not select a system resolver.
  See [the split profile](vpn-devices.md#save-a-personal-split-tun-profile).
- **Personal TUN for the default route** requires one personal HTTPS
  proxy and a separate public DNS over HTTPS endpoint with a certificate
  covering its IP. Use the same input requirements as the
  [Linux default route](vpn-linux-tun.md#save-the-default-route-profile).
  DNS uses `/dns-query` through the selected exit.

Both Mac profiles leave the device name unset. The [pinned core](https://github.com/MetaCubeX/mihomo/blob/v1.19.35/listener/sing_tun/server.go)
chooses an available `utun` name at startup. The default route requests
[native DNS configuration](https://wiki.metacubex.one/en/config/inbound/tun/).
Split routing disables this change. Local resolvers, application-specific
DNS and routing outside TUN need independent verification.

The check uses the installed executable with `-t` and sends the generated
document on standard input. No tunnel starts. Confirm the scope, then
approve credentials separately if present. Protect the downloaded file.
The exported profile can contain plaintext credentials and is independent
of future changes in Desktop.

## Prepare the administrator handoff

For the default route only, on a Mac with the pinned core installed in
the selected Workbench data folder, work as a regular user inside an
owner-only directory. The downloaded file is JSON in a YAML-compatible
format. Use the exact bytes from the Mac export.

```sh
umask 077
chmod 600 macos-personal-default-tun.yaml
set -- vpn-policy macos-service --profile ./macos-personal-default-tun.yaml \
  --data "${DATA:?}" --output ./mac-service --confirm-owner
proxy-workbench "$@"
```

Check the version and hashes before proceeding. The preview creates
nothing. Use the returned `confirmation` to write the two files.

```sh
proxy-workbench "$@" --confirm "${CONFIRMATION:?}"
```

The new private directory contains `org.proxyworkbench.personal-tun.plist`
and `default.sha256`. It does not contain another copy of the account,
the profile, the helper or the executable. A change to the profile, output
path or active core invalidates the plan. The command does not register a
daemon or request elevation.

## Administrator checks

Review the original profile, checksum and property list together.
The job uses the [fixed installation layout](vpn-helper.md#macos-launchd-service).
The administrator supplies a trusted, Developer ID Application signed
helper and verifies the intended publisher independently. The runtime
checks the certificate class without pinning a specific Team ID.
The reviewed profile must be installed as `default.json` with its exact
digest. The administrator owns all files, including the system property
list in `/Library/LaunchDaemons`. Do not load a property list from a
user-writable directory.

The job has no automatic startup, restart or firewall rule. Direct
traffic may resume after it stops. Before trusting the connection, verify
[the service and route status](vpn-macos-status.md) and check the real
DNS and traffic path with your own observer. Stop the service before any
file change. No automatic update or live revocation of this copy is provided.

## Verification scope

On macOS ARM64, Chrome exported a test account after explicit consent.
Mihomo 1.19.35 accepted the profile with its syntax check. The CLI
generated both files and Apple's `plutil -lint` accepted the property list.
The signed system job, network changes, ownership of a live utun, DNS
behavior and cleanup on a physical Mac have not been verified.
