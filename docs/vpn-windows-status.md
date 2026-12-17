# Check the Windows personal tunnel after startup

After starting the Windows personal TUN profile, open a regular terminal
on the same Windows computer and run

```powershell
proxy-workbench vpn-policy windows-status
```

The check takes no paths, credentials, adapter names or destinations.
Use `-h` or `--help` for usage. It reads local Windows IP Helper data
without opening a connection, querying DNS, starting a tunnel or changing
network settings. The command never opens the profile or inspects process
arguments. Reports omit names, addresses, identifiers and raw system errors.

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
