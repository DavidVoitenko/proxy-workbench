# Check the installed personal tunnel on macOS

After an administrator starts the Workbench launch daemon, run the following
on that Mac as your ordinary user, without `sudo`.

```sh
proxy-workbench vpn-policy macos-status
```

This command checks the system daemon for the personal TUN. For VPN profiles
already in macOS System Settings, use the [host VPN commands](../gateway/host-vpn.md).
The basic check takes no arguments. To [prepare commands for an installed
job](vpn-macos-service.md#control-an-installed-job), use the separate
`installed` subcommand. Use `-h` or `--help` for usage.

For an [IPv6 TCP export](vpn-macos-service.md#choose-the-ipv6-policy),
prepare a profile comparison with the administrator as follows.

```sh
proxy-workbench vpn-policy macos-status installed status \
  --profile ./macos-personal-default-tun.yaml --confirm-ipv6 --team-id "${TEAM_ID:?}"
```

Omit `--confirm-ipv6` for the default profile that rejects IPv6. The
preview checks your private copy and prepares a command for the
administrator to verify the installed digest. It cannot verify the
protected file itself. Both profiles can show `"ipv6": "utun"` in the
basic check because both capture IPv6. Verify the actual destination
and exit separately before relying on IPv6 TCP.

## Follow an administrator command in Desktop

For an installed, signed Mac build, launch Desktop as an ordinary user.
In **Sources**, choose **Show VPN setup for this session** if needed,
then [show the installed tunnel panel](vpn-linux-tun.md#show-the-installed-tunnel-panel)
and open **VPN setup → Installed macOS tunnel**. An existing launch
configuration with `PROXY_WORKBENCH_HOST_VPN=1` still works. Opening this section starts no check. Choose one option and
confirm the local reads.

- **Check installed service** shows one snapshot of signatures, launchd,
  the core process, IPv4, IPv6 and the first DNS resolver.
- **Check after administrator start** waits for the loaded job to be running
  with the expected root process and both sample routes on the same utun.
- **Check after administrator stop** waits for the loaded job to be stopped
  without a PID and both samples to select another interface type or have
  no route. A different VPN can keep a utun selected. A missing route can
  mean the computer is still offline. Check PF separately.

Choose the latter two options only after the administrator has run the
[reviewed command](vpn-macos-service.md#control-an-installed-job). Desktop
does not accept commands, paths or profiles here. It cannot confirm which
command ran. Each wait lasts up to 30 seconds and needs two consecutive
matching readings. They include the installed programs, job run count,
process identity when running, actual route interfaces, DNS summary and
Desktop network state. A transition or changed route breaks the match.
**Cancel**, closing the panel or hiding the tab ends observation. A timeout
or cancellation cannot undo the administrator’s action. Check again with
**Check installed service** before considering another command.

Desktop checks the running app and the installed copy in
`/Applications/Proxy Workbench.app` against the same Developer ID team as
the helper. It checks the fixed launch daemon path, type and arguments.
A change of program or unexpected installation requires administrator
review. For an unreadable result, check the ordinary account’s read access,
system tools and signed files. Never grant access to the protected profile.
An unsigned build can still use the basic CLI check above.

The ordinary account can only see metadata for the optional
[pairing record](vpn-macos-service.md#pair-the-helper-with-signed-desktop).
If the marker is absent when pairing was expected, stop and investigate.
Only the administrator can verify the record and installed profile.
Matching readings cannot establish interface ownership, DNS operation,
PF state, traffic protection or successful recovery. Verify those separately.
The Desktop workflow was tested with simulated OS responses and a local
browser. A live signed installation remains unverified.

## Read the result

The command prints one JSON object. Here is a simulated result in which the
service and both routes match the expected local observations.

```json
{
  "local_checks_match": true,
  "service": "running",
  "core": "matched",
  "ipv4": "utun",
  "ipv6": "utun",
  "shared_utun": true,
  "dns": "other",
  "ownership_verified": false,
  "protection_verified": false,
  "hint": "verify_ownership_and_traffic_separately"
}
```

**Another VPN could own the selected interface even in this example.**
The check cannot associate the interface with the process. It cannot
establish that traffic reaches an exit, that DNS works, that a firewall is
active or that no traffic escapes. Both verification fields always stay
false. Keep sensitive applications paused until you have independently
checked the tunnel and [measured the traffic](../vpn/vpn-leaks.md).

| Exit | Meaning |
| --- | --- |
| 0 | The service, process and two route checks matched, or help was requested. |
| 1 | At least one of those checks found a mismatch or a transition. |
| 2 | A required observation is unknown, or the invocation was rejected. |

A rejected invocation writes a JSON `error` on standard error with
`invalid_arguments`, `unsupported_platform` or `ordinary_user_required`.
All reports omit raw tool output, addresses, interface names, process IDs
and local paths. The command uses fixed system tools with a two-second
timeout and a 64 KiB output limit per invocation. It sends no test traffic,
performs no DNS query and changes no service or network setting.

## Follow the hint

- **`review_installation`**. Ask the administrator to check the system job
  `org.proxyworkbench.personal-tun`. A `missing` job was absent from the
  system domain and a `stopped` job was loaded but inactive. An `unexpected`
  service has the wrong program or arguments. The expected program is
  `/Library/PrivilegedHelperTools/ProxyWorkbench/vpn-helper` with the single
  argument `macos-service`. The helper replaces itself with `mihomo` in the
  same directory. The process check expects that full path and root ownership
  for the job's PID. It compares the command reported by `ps` without
  inspecting arguments or verifying the binary on disk. A process mismatch
  gives `core` the value `unexpected`. Without a valid running job, the
  process check reports `not_checked`.
- **`retry_after_transition`**. Wait for startup or shutdown to complete and
  run the command again. The check compares the launchd PID and available
  run count, plus the process start time, before and after the network
  observations. A change produces `changed` and prevents a match. The
  readings are sequential and can become stale immediately.
- **`review_both_routes`**. The kernel selects a route for one fixed
  documentation address in each family using `route -n get`. Both must
  select the same numbered `utun` for `shared_utun` to be true. Different
  tunnels can produce two individual `utun` results. A different interface
  type gives `other`, an absent route gives `no_route`, and a down, rejecting
  or blackhole route gives `blocked`. Check for competing VPNs and routes
  with the administrator. The two samples do not cover every destination.
- **`check_local_tools`**. A required read returned `unknown`. Check local
  access to `launchctl`, `ps` and `route`. Timeouts, oversized output and
  unfamiliar output formats can also prevent a result. In particular,
  `launchctl print` is diagnostic text that macOS can change between releases.
- **`verify_ownership_and_traffic_separately`**. The observations matched.
  Verify which tunnel is carrying traffic and repeat your independent checks
  after a network change.

## Interpret DNS separately

The `dns` field describes the first resolver in the general section of
`scutil --dns`. It has no effect on the exit code or `local_checks_match`.
The personal profile uses native DNS mode and intercepts UDP and TCP on
port 53 for DNS over HTTPS through the personal exit. The system resolver
listing alone cannot show whether interception occurred.

- `same_utun` and `other` compare the resolver's reported interface with
  the common route interface. Either can appear without working DNS.
- `scoped` means the resolver lists an interface but there is no shared
  route interface to compare. `unscoped` means no interface was listed.
- `no_server` means no first nameserver was listed. `unknown` means the
  configuration could not be read or recognized.

Other resolvers and individual applications may use different paths.
Checks here use synthetic tool responses. Live daemon behavior and DNS
interception on a Mac still need separate verification.
