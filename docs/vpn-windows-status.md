# Check the Windows personal tunnel after startup

After starting the Windows default-route TUN profile, open a regular terminal
on the same Windows computer and run

```powershell
proxy-workbench vpn-policy windows-status
```

The default check uses two fixed samples. For split routing, [supply only the selected addresses](#check-selected-ipv4-routes).
Use `-h` or `--help` for usage. It reads local Windows IP Helper data
without opening a connection, querying DNS, starting a tunnel or changing
network settings. The command never opens the profile or inspects process
arguments. Reports omit names, addresses, identifiers and raw system errors.

## Choose the launcher

Use the [administrator-installed Windows service](vpn-windows-service.md)
only with the Windows default-route export on a dedicated test host.
It offers start and stop controls in Desktop. The ordinary external
client option below remains available for both default and split routes.
Neither launcher provides an independent Workbench firewall block on
Windows. The route checks here work separately from service controls.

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
  The rules reject ordinary UDP and IPv6 entering the tunnel.
- For [selected destinations](vpn-devices.md#save-a-personal-split-tun-profile),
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
a VPN already configured in Windows, use [saved Windows VPNs](host-vpn.md#windows-desktop).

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
if the tunnel stops. Check ownership independently and [measure the traffic](vpn-leaks.md)
before relying on the connection.

| Exit | Meaning |
| --- | --- |
| 0 | The expected adapter was up and both route samples selected it consistently, or help was requested. |
| 1 | The adapter or either route failed to match, or a change was detected during the check. |
| 2 | An adapter or route observation was inconclusive, or the invocation was rejected. |

A completed check writes one JSON report to standard output. A rejected
invocation writes a JSON `error` to standard error with `invalid_arguments`
or `unsupported_platform`.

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

`dns` reports whether the adapter has a DNS server list (`listed` or
`no_server`). The check reads no server addresses. A list can change its
contents without changing this observation. `changed` means the list
indicator differed between reads, `unknown` means a read was inconclusive,
and `not_checked` means no stable adapter was available. DNS has no effect
on the exit code or `local_checks_match`. Windows and applications may
use different resolvers. The listing cannot demonstrate DNS interception.
