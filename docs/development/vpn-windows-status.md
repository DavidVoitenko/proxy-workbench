# Check the Windows personal tunnel after startup

After starting the Windows default-route TUN profile, open a regular terminal
on the same Windows computer and run

```powershell
proxy-workbench vpn-policy windows-status
```

The default check uses two fixed samples. To include DNS, proxy and local
return paths, [compare your Windows export](#compare-your-windows-export).
For split routing, [supply only the selected addresses](#check-selected-ipv4-routes).
Use `-h` or `--help` for usage. It reads local Windows IP Helper data
without opening a connection, querying DNS, starting a tunnel or changing
network settings. Only the explicit profile comparison opens a file.
No mode inspects process arguments. Reports omit names, addresses,
identifiers and raw system errors.

## Choose the launcher

Use the [administrator-installed Windows service](vpn-windows-service.md)
only with the Windows default-route export on a dedicated test host.
It offers start and stop controls in Desktop. The ordinary external
client option below remains available for both default and split routes.
The service requires separate approval for its [persistent WFP blocks](vpn-windows-service.md#persistent-network-guard).
The external client does not install these rules. This check neither
changes firewall rules nor verifies their enforcement.

## Export a personal profile

In Desktop, choose **Sources → Show VPN setup for this session**. Save any
pending edits first. After the reload, choose a recently checked personal
proxy with a public IPv4 address. [Install the pinned core](vpn-distribution.md)
in this profile. On Windows the [version and syntax check](vpn-foundation.md#preflight-and-status)
requires Python 3.13 or later and a private local folder with ACL support.

Select **Windows** as the export platform. An identified Windows host
preselects it. A change of platform clears consent.

- For the default route, choose an HTTPS proxy with a trusted certificate
  and a distinct public IPv4 for your DNS over HTTPS server at `/dns-query`.
  The server certificate must cover that IP. The file
  `windows-personal-default-tun.yaml` requests strict routing and DNS
  interception on `pwbtun0`. It routes IPv4 TCP through the personal exit.
  By default the rules reject ordinary UDP and IPv6 entering the tunnel.
- To include IPv6 TCP, select one personal HTTPS proxy with a recent
  successful HTTPS check that observed both the IPv6 target and IPv6 exit
  for that same access. Choose the IPv6 TCP option for the default route
  and confirm it separately when saving. The filename stays the same.
  The profile enables IPv6 DNS answers and routes TCP to `2000::/3` through
  the same proxy. It rejects other IPv6 destinations, ordinary UDP and
  unhandled port 53 traffic. The proxy and DoH server still use IPv4
  addresses. Changing the saved file cannot substitute for the check.
- For [selected destinations](../vpn/vpn-devices.md#save-a-personal-split-tun-profile),
  provide the DNS address to capture, the public IPv4 of your DNS over TLS
  resolver and 1–256 distinct public IPv4 service addresses. Save
  `windows-personal-split-tun.yaml`. The client leaves system DNS unchanged.
  The TLS resolver is reached directly. Other destinations stay outside TUN.

Confirm trust and choose the check and save action. Review the addresses
and approve any credentials separately. Each approval expires after two
minutes and works for one exact file. Keep the download private as it may
contain a plaintext password. Workbench checks the syntax without installing
a driver or changing routes. Start the profile separately in a compatible
Windows client. Closing that client can restore direct traffic. To operate
a VPN already configured in Windows, use [saved Windows VPNs](../gateway/host-vpn.md#windows-desktop).

## Read routes in Desktop

Open **VPN setup** on the Windows computer. Choose **Check Windows routes
for IPv4 and IPv6** for a default route. For a split profile, enter only
the public IPv4 service addresses, one per line, then choose **Check
selected IPv4 addresses**. Confirm the local read each time. This works
without an installed core or a saved proxy. The panel shows the adapter
state, whether a DNS server is listed and either the two route choices or
the number of matches. It never asserts that traffic is protected.

The controls depend on the Windows host. Selecting Windows as the export
target on another system cannot inspect the Windows device remotely.

## Compare your Windows export

Use a regular, non-elevated terminal after startup or a network switch.
Source installations need Python 3.13 or later for this mode.
Supply the absolute path to the exact file you approved on a fixed local
drive. Use `--confirm-owner` only if you control the export and its exit.
Keep credentials out of the filename and command line.

```powershell
proxy-workbench vpn-policy windows-status --profile "C:\Private\windows-personal-default-tun.yaml" --confirm-owner
```

For the IPv6 TCP export only, append `--confirm-ipv6` to this command.
Do not pass it for a profile that rejects IPv6, a split check or the
default check without a file. The choice must match the export exactly.

This CLI mode accepts only an original Windows default-route export
(up to 64 KiB). It reconstructs the expected file for the chosen mode
and checks every byte, including strict routing, DNS interception and
the ordered IPv6 and proxy rules. A mismatched mode, edit, split profile,
link or inaccessible file fails before route inspection. The command
cannot establish that the client loaded this file or that the proxy
can still reach IPv6 destinations.

The report adds the following checks. Each destination is checked twice
between adapter reads. All rows must match for exit code 0.

| Field | Expected local observation | What to review on a mismatch |
| --- | --- | --- |
| `interface`, `ipv4`, `ipv6` | Active TUN and both sample routes selecting it | Competing routes or missing IPv6 capture. Both modes require IPv6 capture. |
| `proxy` | `other` on a stable, active, non-loopback interface | `review_proxy_route` warns of a possible loop if the proxy itself selects TUN, or loss of the outside path. |
| `loopback4`, `loopback6` | `loopback` for both local return paths | For `review_loopback`, check whether another interface captures localhost. |
| `dns`, `dns_routes` | `listed` on TUN and `adapter` for every DNS server listed on active interfaces | For `review_dns_routes`, check for missing TUN DNS or competing resolver paths. |
| `doh` | `adapter` for the export's resolver address | Check for a direct route exception to the resolver. |

The DNS comparison processes at most 64 server entries in memory, including
IPv6 scope identifiers. Incomplete or ambiguous replies give exit code 2.
A different list between reads, a replaced uplink reusing the same index
or a changed route calls for another check after the network settles.
If the connection drops, look for `no_route`, `inactive` or `missing`.
The command takes one snapshot per run and does not block traffic.

These are conservative checks of Windows' ordinary route choices. The
export sends DoH through the personal proxy. The local lookup for its
resolver tests what a separate, unbound connection would do. Process
bindings or firewall rules can override those choices. A warning alone
does not establish a leak, and a match cannot prove interception, proxy
reachability, loop prevention or a working kill switch.

## Check selected IPv4 routes

Use the same service addresses as the split export, one per line. Supply
just those addresses, never the configuration or its secrets. From PowerShell
in a source installation run

```powershell
Get-Content .\addresses.txt | proxy-workbench vpn-policy windows-status --split-stdin
```

With a packaged CLI replace `proxy-workbench` with `.\proxy-workbench-cli.exe`.
The command rejects duplicate, private or malformed addresses, names,
ports, more than 256 entries and input over 8192 characters. It compares
two local route selections per address against one stable adapter.
`checked` counts supplied addresses and `matched` counts consistent
selections of that adapter. The report omits the addresses and their order.
Exit code 0 requires every selection to match on an active interface.
`review_split_routes` means at least one route failed to match. The
default IPv4 and IPv6 sample results below do not apply to a split profile.

## Read the result

This simulated report shows a match for the two sample destinations.

```json
{
  "local_checks_match": true,
  "interface": "up",
  "ipv4": "adapter",
  "ipv6": "adapter",
  "dns": "listed",
  "ownership_verified": false,
  "protection_verified": false,
  "hint": "verify_ownership_and_traffic_separately"
}
```

**Another program could use the same adapter name.** Both verification
fields always stay false. A match cannot establish which process owns the
adapter, whether traffic reaches the exit, whether DNS works or what happens
if the tunnel stops. Check ownership independently and [measure the traffic](../vpn/vpn-leaks.md)
before relying on the connection.

| Exit | Meaning |
| --- | --- |
| 0 | All checks required by the chosen mode matched, or help was requested. |
| 1 | An expected local observation failed to match, or a change was detected during the check. |
| 2 | An adapter or route observation was inconclusive, or the invocation was rejected. |

A completed check writes one JSON report to standard output. A rejected
invocation writes a JSON `error` to standard error with `invalid_arguments`,
`unsupported_platform`, `invalid_targets` or `invalid_profile`. For
`invalid_profile`, check the original file, the absolute path and the
IPv6 choice. Run the command as an ordinary user.

The Desktop view presents the same signals. A route mismatch on a
split profile is expected for an address outside its approved selection.

## Follow the hint

- **`review_adapter`**. Confirm that the Windows profile has started and
  its adapter is named `pwbtun0`. The interface is `missing` if no matching
  adapter was listed or `inactive` if it was present but out of service.
- **`review_both_routes`**. Look for competing VPNs or routes and check
  which IP families the adapter supports. For each family, `adapter` means
  the chosen interface index matched the profile adapter's index.
  `other` means a different index was selected and `no_route` means no
  route was available. A selected route is `uncompared` when the expected
  adapter was missing, could not be identified or changed.
- **`retry_after_transition`**. Wait for startup, shutdown or a network
  switch to finish and run the check again. A `changed` result indicates
  different adapter identities, states, indexes or route selections across
  the two reads.
- **`check_ip_helper`**. A required observation is `unknown`. Retry after
  the network settles. Check access to Windows IP Helper and look for
  ambiguous adapter names. Unrecognized or incomplete system replies and
  an adapter listing over 4 MiB also prevent a match.
- **`verify_ownership_and_traffic_separately`**. The local observations
  matched. Repeat independent checks after a network change.

Windows chooses the outbound interface for one fixed documentation address
per family (`192.0.2.1` and `2001:db8::1`) through `GetBestInterfaceEx`.
The command repeats both lookups between two `GetAdaptersAddresses` reads.
The observations are sequential. They may miss a brief change, a route
change that keeps the same interface or different paths for other destinations.

## Interpret DNS separately

For Desktop and CLI checks without `--profile`, `dns` reports whether the adapter
has a DNS server list (`listed` or
`no_server`). The check reads no server addresses. A list can change its
contents without changing this observation. `changed` means the list
indicator differed between reads, `unknown` means a read was inconclusive,
and `not_checked` means no stable adapter was available. DNS has no effect
on the exit code or `local_checks_match`. Windows and applications may
use different resolvers. The listing cannot demonstrate DNS interception.
