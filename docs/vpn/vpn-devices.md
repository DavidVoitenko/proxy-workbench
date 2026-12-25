# Export approved exits to a personal device

This local Python module prepares a private sing-box JSON fragment, Clash profile or
a list of personal proxy URIs in UTF-8 or Base64. It writes no files and starts no process, listener or
subscription. The target device needs its own client configuration.

## Approval and integration

Use the [personal exit contract](../development/vpn-foundation.md). Resolve the selected
personal accesses again for each export. The calling adapter must check
ownership, the current access revision and eligibility before handing over
the pool. A previous successful check, an imported link and a stored password
do not grant approval. Discard resolved exits after use.

The module accepts a list or tuple of 1–1,000 distinct `Exit` objects with
`Trust.OWN`. One missing approval, raw URI, duplicate exit ID or invalid
member rejects the entire selection. An empty list produces no file.

```python
from proxy_workbench import vpn_devices
from proxy_workbench.vpn_exits import VpnError

# exits is the current selection returned by the trusted personal adapter.
try:
    report = vpn_devices.compatibility(exits, version=client_version)
    config = vpn_devices.render_sing_box(exits, version=client_version)
    links = vpn_devices.render_links(exits)
except VpnError as error:
    report = {"code": error.code}
```

Only the report and fixed error codes belong in status messages. Both
renderers return `vpn_core.PrivateConfig`. Its `to_bytes()` contains private
addresses even with credentials omitted. Pass the bytes directly to the
owner's private destination. Never log the payload or serialize the object
as a status response.

Both formats omit usernames and passwords by default. If
`credentials_required` is true, the owner must supply them on the receiving
device or explicitly opt in and confirm the plaintext export. Pass the two
separate boolean decisions as `include_credentials` and `confirm` to the
chosen renderer. Only two true values include credentials. Percent encoding
in a URI is reversible. Protect a file containing these bytes like a password.

## Additional device formats

`render_clash` produces JSON compatible with YAML. The document has a manual selector, local-only access, an explicit UDP refusal and no external controller or listener. A sandboxed external core accepted four synthetic variants on macOS. This tests syntax only.

`render_base64` encodes the output of `render_links`. It protects no secrets. The same two credential confirmations apply to all four formats. A file without credentials cannot authenticate by itself if the provider requires a password.

## Restrict a device profile to exact destinations

For Clash or sing-box, pass a reviewed [route policy](../gateway/route-policy.md) as
a schema 1 dictionary. The example uses reserved test names.

```python
from proxy_workbench import route_policy, vpn_devices

policy = route_policy.Policy({
    "schema": 1,
    "rules": [
        {"match": "blocked.invalid", "action": "block"},
        {"match": "allowed.invalid", "action": "allow"},
    ],
}).document()
clash = vpn_devices.render_clash(exits, destination_policy=policy)
sing = vpn_devices.render_sing_box(exits, destination_policy=policy)
```

Both profiles reject UDP first. They then test the destination name against
the rules in order. The first matching rule either rejects the request or
routes it through the manual `Personal` selector. The final rule rejects
everything else, including IP-only requests and unlisted subdomains. An
empty rule list therefore rejects every destination. Omitting the argument
or passing `None` preserves the usual unrestricted destination selection.

Use only full ASCII DNS names, including valid ASCII IDNA labels. Wildcards,
IP literals, CIDR ranges, direct routes, unsupported actions or extra fields
reject the whole policy with `invalid_policy`. Links and Base64 cannot
carry these rules. Never substitute them for a restricted profile.

The policy adds no DNS resolver and changes no credentials or TLS settings.
It depends on a client that receives the original name and honors the
generated rules. The generic `compatibility` preview checks ordinary exports.
It cannot prove that a client loaded the restricted profile. The profile
itself contains the destination names and must stay private.

## Formats and compatibility

| Personal input | URI scheme | sing-box outbound |
| --- | --- | --- |
| HTTP | `http` | `http` |
| HTTPS | `https` | `http` with TLS enabled, server name set and certificate verification required |
| SOCKS5 | `socks5` | `socks`, version `5` |
| SOCKS5H | `socks5h` | `socks`, version `5` |

URIs retain the original scheme and bracket IPv6 addresses. Each line
represents one access in exit ID order. Distinct logins at the same endpoint
can produce identical lines when credentials are omitted. The sing-box
fragment uses a manual `Personal` selector with the first sorted exit as
default. Without a destination policy, its final route selects that group.
A rule rejects UDP. There is
no direct outbound, automatic test URL, inbound or DNS configuration.

`sing_box_structure` reports the local `exportsvc` version and routing checks.
With no version supplied, the check uses the project's minimum rule-action
schema. A supplied version must pass the existing version gate and support
rule actions. An incompatible target stops JSON export. The URI list remains
independent of sing-box.

An `ok` structure result provides no evidence about installation or traffic.
Client import, DNS handling, UDP and IPv6 forwarding remain `unknown`.
In particular the JSON version field alone cannot guarantee remote DNS for
SOCKS5H. No client binary or device was exercised in these offline tests.

## Transfer preview before export

`compatibility` can also show, before any file leaves the desk, which
accesses of the selected group each format would carry and why others would
be skipped. Pass the same credential decision the export will use:

```python
report = vpn_devices.compatibility(
    pool.resolve(),                  # fresh, approved selection
    include_credentials=include,     # bool, same as the planned export
    confirm=confirm_credentials,     # bool, both true to include passwords
    version=client_version,          # optional, sing-box only
    recheck=pool.resolve,            # optional, refuses a stale approval
)
```

Without `include_credentials` the function returns the earlier static
`device_compatibility` summary. With a boolean it returns
`operation: "device_transfer"` and a `formats` object keyed by `links`,
`sing-box`, `clash` and `base64`. Each entry has:

| Field | Meaning |
| --- | --- |
| `export` | `ready` or `refused`. A refused format produces no file. |
| `refusal` | `null` or a fixed code: `incompatible_target`, `invalid_exit`, `render_failed`, `render_mismatch`, `incomplete_export` |
| `included` / `skipped` | Accesses the file would contain / leave out |
| `credentials_omitted` | Included accesses that need a password entered on the device |
| `identical` | Included rows indistinguishable from an earlier one, for example two logins on one endpoint without credentials |
| `reasons` | Skip code → count |
| `positions` | Outcome code → zero-based positions in the caller's selection (`ready`, `credentials_omitted` or a skip code) |

The transfer report also contains a top-level `transport` object.
`proxy_hostnames` lists the zero-based positions of proxies whose server
address is a name. The receiving client must resolve that name regardless
of how it handles destination names. `socks5h` lists the positions that
requested remote destination name resolution. Both lists use caller order.

`transport.socks5h_marker` describes each format separately. URI and Base64
lists retain the scheme (`retained`). The generated Clash and sing-box
profiles represent both SOCKS variants as SOCKS5 (`not_encoded`). The
local mihomo provider uses the same mapping as Clash. If preserving the
explicit scheme matters, choose a URI-based format and check the receiving
client's behavior. `not_requested` means no selected input used SOCKS5H.
`refused` means the format failed its export check.

Even a retained scheme cannot verify where any query runs. The report
keeps `proxy_dns`, `http_connect` and `tls_handshake` at `unknown`.
An HTTPS entry specifies TLS to the proxy and certificate verification.
It cannot prove a successful TLS handshake or CONNECT request.

Every access is rendered alone and the group is rendered once by the real
renderer. The bytes are parsed back and compared with the expected scheme,
endpoint, TLS verification and, when included, the login and password. A
lost password, disabled certificate check, missing member or empty file
counts as `render_mismatch`. The group check also verifies the ordered
association between selector tags and endpoints, the manual selector and
the final route. A swapped tag fails even if the same addresses are present. The existing policy stays: one skipped access
refuses the whole format and never yields a partial or empty file.

The report contains only counts, positions and fixed codes. It has no
addresses, logins, passwords, exit IDs or links. `device_tested` is always
`false`. `ready` means the generator produced a matching file. It is no
evidence that a device imports it or that traffic works. Client import,
DNS, UDP and IPv6 remain `unknown`.

A missing approval, raw URI, duplicate, or an `Exit` whose entry or source
was replaced after approval rejects the whole group with the same codes as
the renderers. These renderers now refuse such substituted objects too.
`recheck` runs after the report. If it raises or returns a different group
(other order, rotated password, fewer members), the call fails with
`approval_expired` and returns no report. The function opens no connection
and starts no process.

## UDP for games and calls

Select the intended exits and device format in the VPN panel. The warning
updates when the selection or format changes. Saving a profile, creating a
local subscription and confirming a replacement link show the warning
even if you skipped **Check export formats**.

| Format | UDP behavior in the file |
| --- | --- |
| Clash and sing-box | The generated rules reject UDP. Games and calls that require it may fail even when an exit passed an independent UDP test. |
| Links and Base64 | The file contains proxy URIs without routing rules. Whether UDP works depends on the receiving device. |

In a transfer report, `transport.udp_policy` maps each format to `blocked`,
`unspecified` or `refused`. A missing reject rule in a structured profile
fails the format check. `transport.udp_checks` contains one result per
selected exit in caller order. A trusted integration can attach an
independent measurement to the exact approved exit with
`Exit.confirmed(udp=True)` or `Exit.confirmed(udp=False)`. Those results
appear as `passed` or `failed`. A changed measurement on recheck invalidates
the report. Entries without such evidence are `untested`, including SOCKS5
and SOCKS5h entries with successful TCP checks.

### Measuring one approved SOCKS exit

The UDP panel separates your own notes from a live measurement. The
ordinary format preview sends no test packets. An explicit measurement
requires an eligible personal SOCKS5 or SOCKS5h entry, an echo server
you control and a fresh confirmation. It does not start a system tunnel
or change the local TCP gateway.

1. On your server and on the computer running Workbench, set
   `PROXY_WORKBENCH_UDP_ECHO` to the server's own public IPv4 address
   followed by a colon and port 1024–65535. The address must be assigned
   to the server. Set `PROXY_WORKBENCH_UDP_ECHO_KEY` on both sides to
   the same 32 random bytes encoded as 64 hexadecimal digits. Use a
   private environment and keep the key out of command lines and files
   you share. The machines' clocks must agree within 30 seconds.
2. With the package available on the echo server, run
   `python -m proxy_workbench.vpn_udp --serve-once`. This is a separate
   server action. The responder waits up to 120 seconds for one packet,
   verifies its size, timestamp and HMAC, answers only a valid request
   with a different authenticated response and exits. It cannot relay
   traffic. A malformed packet consumes this attempt too.
3. In **VPN setup**, select one exit and confirm ownership. Leave the
   application, country and destination restrictions off for the probe.
   Open **Your UDP results** and choose **Check UDP once**. Confirm that
   the configured service is yours and authorized. The SOCKS connection
   uses the selected account's normal authentication. SOCKS5
   username/password authentication does not encrypt the credentials.
4. Repeat with a fresh responder for each additional exit. The panel
   permits one attempt every three seconds. The exchange has an
   eight-second budget. A new measurement replaces any previous pass.

The client uses a pinned public IPv4 proxy address. It requests UDP
ASSOCIATE and accepts only that same relay IP or an unspecified IPv4
address interpreted as the same peer. Ports below 1024 are refused.
One connected UDP socket sends at most one fixed-size marker to that
relay. There is no direct retry. A pass requires the exact unfragmented
return frame for the configured echo address, port and fresh challenge.
An explicit unsupported-command response counts as failed. Timeouts,
different relay hosts, invalid replies and other inconclusive attempts
produce no usable measurement. A pass covers that exchange only.

### Keeping a manual note

Select one eligible SOCKS exit and choose **Save UDP template**. Keep
`schema`, `binding` and `revision` unchanged. Set `result` to `passed` or
`failed`. Use whole Unix seconds for `measured_at` and `expires_at`.
The measurement must postdate creation or rotation of the current
access. It cannot be in the future. Expiry must be later than now and
within 15 minutes of both the measurement and the saved personal check.
Choose the edited local JSON file (maximum 4096 bytes), confirm its
origin and select **Import UDP result**. Each template is single-use.
Saving a new template replaces the previous binding for that entry.

The panel labels imported results as owner-reported. They never change
the measured count, authorize a UDP export or override a failed probe.
Both kinds of result stay in memory and are tied to the exact access,
revision, storage session and saved check. Rechecking, rotating the
account, locking the vault, a delivery interruption, expiry or restart
can require a new measurement. Changing the echo settings also invalidates
live results. No credentials, relay address or echo key enter the report.

### Separate measured exports

Every selected exit must have a current measured pass. If any result
is missing, expired or failed, Workbench refuses the complete export.
The usual profiles, subscriptions and router downloads retain their
existing UDP restrictions.

- **Save measured SOCKS links** produces a URI list. This option requires
  no site, country or application restrictions. Links retain their
  original scheme but cannot enforce destination rules or enable UDP in
  the receiving client.
- **Save UDP-only Clash profile** requires an explicit list of exact
  allowed domain names. The dedicated file enables UDP on the selected
  SOCKS exits and rejects TCP, IPv6 destinations and unmatched traffic.
  It does not accept country assignments or application restrictions.
  The receiving client must support these rules and supply destination
  names to its rule engine. There is no direct route in the profile.

After measuring, confirm ownership again. For a UDP-only profile, enable
destination restrictions, add at least one exact allowed name and check
the list before confirming the save. Changing the ordinary format selector
does not enable UDP. Use the separate save buttons under **Your UDP results**.

All measured exports use the proxy IPv4 address that answered the check
and the original SOCKS control port. If you entered a hostname, the file
will keep using that address even if the name later changes. Repeat the
measurement and replace the saved file if your provider moves. The ordinary
format preview and ordinary exports keep the hostname. The check cannot
guarantee that the receiving client will negotiate the same UDP relay.

Workbench verifies the selection again after preparing the file. A changed
login or password, a newer personal check, or a local denylist rule blocking
the measured proxy, relay or echo service invalidates the result. If two
names now identify the same SOCKS account and address, select only one.
Saving makes no new DNS lookup or probe. The report omits the measured IP
and credentials. Keep the saved file private.

The separate credentials checkbox starts off. Including passwords
requires an additional plaintext warning. Files are static. A later
expiry or revocation cannot recall copies already saved. The device-level
`udp` field stays `unknown` because the receiving device, its DNS handling
and compatibility with particular games or calls have not been measured.

### Limit a UDP profile to one application port

Use this option when your application uses a numeric IPv4 address on the
same server as your own UDP echo service. The application must listen on
a different port in the range 1024–65535. You must own both services.

1. In VPN setup, select exactly one personal SOCKS5 or SOCKS5h account.
   Run the [live measurement](#measuring-one-approved-socks-exit). A manual
   note cannot enable this export.
2. Keep domain, country and application rule options off for this separate
   profile. Enter the echo server's IPv4 address followed by a colon and the
   application port. Choose **Save Clash for one UDP service** and review the
   exact address. If the proxy requires a login, approve the separate option
   to include plaintext credentials. Store the file privately.
3. Load `udp-service.yaml` in your own compatible client. It contains one
   measured proxy and permits only UDP to the reviewed IPv4 and port. The
   client supplies its own local ingress unless you explicitly add the
   loopback input described below. TCP, IPv6 and unmatched traffic
   are rejected. Saving checks the measurement and local denylist again
   without sending a packet to the application. Test the application before use.

In an isolated Linux ARM64 guest, a real signed echo through a local
Mihomo SOCKS5 server authorized a profile. A second Mihomo 1.19.35 process
loaded that file with a local SOCKS listener. It delivered 50 synthetic
RTP packets and received all 50 replies. The service saw the UDP socket
owned by the approved relay and received nothing at the adjacent test port.
The prior TCP check was seeded.

### Send UDP from an application without SOCKS support

For one application with a configurable peer, use the same measured
service as above. Enter an unused local port between 49152 and 65535
in **Optional local UDP port** before saving. Check the displayed
loopback address and destination, then approve the additional listener.
Leaving the field blank keeps the previous profile without a listener.

- Use this only on a trusted single-user computer. While Mihomo has the
  profile loaded, any local application can send packets to this port
  without a password. UDP itself does not encrypt media or authenticate
  the sender. Protect any credentials in the profile.
- Load the saved file in Mihomo in rule mode. Confirm that the
  [UDP listener](https://wiki.metacubex.one/en/config/inbound/listeners/tunnel/)
  opened on `127.0.0.1` at the selected port and belongs to your client.
  If the port is occupied, stop and choose another one. Set the application's
  UDP destination to that loopback address and port. The remote service is
  fixed by the export. Do not send a SOCKS handshake to the UDP input.
- This setting carries one UDP stream to one service. It does not configure
  signaling, discovery, a second media port or a system VPN. Unload the
  profile to close the listener. Closing Workbench cannot recall an export.

In an isolated ARM64 Linux guest without a network adapter, the client
loaded the unmodified Desktop export. A signed echo through an
authenticated SOCKS5 relay preceded the download. Baresip 1.1.0 made a
two-second SIP call to a local test peer. Signaling stayed on loopback.
The media went through Mihomo 1.19.35 and the approved relay to the
service. Baresip sent and received 90 PCMU packets with zero reported
errors. After relay shutdown, a further packet did not reach the service.
The check used generated audio and a seeded TCP result. No messaging
account, microphone or hardware phone was involved.

### Use two personal HTTPS proxies in order

Use **Sources → VPN setup → Two private HTTPS proxies** to export a
Mihomo profile for one HTTPS service you operate. Enable the
[VPN preview](../development/vpn-preview.ru.md#как-открыть-панель) first. Your service
must use TCP 443. Each proxy must have its own public IPv4 address and a
certificate trusted by the client for that IP. The first must permit a
connection to the second, and the second must permit the service.

1. In **My proxies**, check both personal HTTPS proxies against the same
   HTTPS service. Make that the most recent successful check on both.
   The two individual checks do not prove that the entire route works.
2. In **VPN setup**, select the two accounts in the intended order. Leave
   separate site, country, application and traffic budget options off.
   Enter the exact service hostname without a scheme, port or path.
   Local names and protected categories are excluded.
3. Review the first and second rows. Use **Reverse order** if needed.
   Confirm trust after editing. Choose **Review route**, review the
   destination and confirm ownership. For accounts with a login, approve
   a separate warning about plaintext credentials. Cancel to leave
   credentials out of downloads. The review expires after two minutes.
4. Save `private-route.yaml` in a private folder. Import it into an
   independently verified Mihomo client. Use rule mode and your own local
   ingress. The profile does not start a system tunnel or open a listener.
   Do not merge it with other route rules. Delete obsolete copies when
   access changes. Revocation in Desktop cannot recall a static file.

The [Mihomo dialer-proxy field](https://wiki.metacubex.one/en/config/proxies/#dialer-proxy)
on the second entry names the first entry. The profile rejects UDP, IPv6
destinations and unmatched traffic. There is no direct or alternate
outbound in its rules. The client can retry a failed connection through
the same route. Consider this when budgeting connections. The TCP port
rule does not inspect application data. Your client must still validate
the destination's TLS certificate.

**Verification scope.** In an isolated Linux ARM64 guest with no external
network adapter, Mihomo 1.19.35 used an export from the owner API. The
test added a loopback HTTP ingress. Each of two TLS proxies authenticated
its own test login in the requested order. A separate HTTPS service
returned a fresh marker and received no proxy authorization header.
Another domain and port were refused. Stopping either proxy prevented
delivery. The prior successful account checks were seeded. The
[Desktop tests](../../tests/vpn/test_vpn_two_hop185.py) cover order reversal,
private download, expired reviews, restrictions and stale access.
No external provider, mobile client or system VPN was used.

## Save a personal split TUN profile

For Windows, follow the [Windows profile and route checks](../development/vpn-windows-status.md#export-a-personal-profile).
For macOS, use the [Mac profile](../development/vpn-macos-service.md). The unprefixed name below is the Linux export.

In Desktop, go to **Sources → Show VPN setup for this session** and
confirm the reload. Save any edits first. The panel remains available
until Desktop exits. A launch with `PROXY_WORKBENCH_VPN_PREVIEW=0`
keeps it disabled. With `PROXY_WORKBENCH_VPN_PREVIEW=1` the panel
is already available. Neither action starts a tunnel.

1. [Install the verified core](../development/vpn-preview.ru.md#как-открыть-панель)
   in the same data directory. Check one personal proxy with a public
   IPv4 address. Open **VPN setup**, choose the account and expand
   **Personal split TUN profile**. Leave application rules, country
   routes, domain restrictions and invitation budgets off.
2. Enter a single DNS address to capture, the public IPv4 address of
   your DNS over TLS server, and up to 256 distinct public IPv4 addresses
   you control, one per line. Use a different address for each purpose.
   The server needs a trusted certificate covering its IP address.
3. Confirm trust after editing. Choose **Check and save TUN profile**.
   Workbench checks the file with the locally pinned Mihomo binary.
   Confirm the addresses, then separately approve any credentials.
   The review is single use and expires in two minutes. If your access
   or network changes, start again with a fresh check.
4. Save `personal-split-tun.yaml` in a private folder. The file may
   contain plaintext login details. It has no controller or local proxy
   listener. Workbench does not install it or alter system routes.

A compatible external client must route the selected destinations into
the TUN. Only TCP to those destinations is forwarded through the personal
proxy. UDP/53 to the selected DNS IP is intercepted. DNS goes **directly**
to the configured TLS resolver. Other UDP and TCP/53 entering TUN are
rejected. Unselected destinations stay outside TUN. A syntax check cannot
verify the client's routes or prevent traffic after the client exits.
In the [isolated IPv6 experiment](../development/vm-lab.md#check-the-ipv6-destination-in-a-disposable-guest)
the guest needed an explicit /128 route. Check the effective routes
before relying on the profile.

## Open a password-protected personal port

Open **Sources → VPN setup** for this session and select one checked
personal proxy with credentials. Leave application and destination rules
and invitation limits off. Confirm trust and choose **Open password-protected
port**.

If a regular **My proxies** gateway is open, a second prompt asks to
disconnect it. Cancel to leave it running. Confirm to close the old port
and its connections, settle their usage and open the protected port.
Approval applies only to the gateway you reviewed. If another window
replaced it, refresh **VPN setup** and review again. If the new port fails
to start, the app leaves the stopped gateway off.

Stop a gateway with its own filters, cache, DNS, UDP or device settings
in its original panel first. VPN setup cannot replace those settings.
Only one personal gateway can run at a time.

The app selects a temporary port on `127.0.0.1` and generates a new password.
Use the address shown, user name `workbench` and **Show temporary password**
in the opening tab. Both HTTP and SOCKS5 require authentication. Enter the
temporary password in the client's proxy settings. The gateway uses
the saved upstream login for the next hop and keeps the proxy password
local. The same local password protects status and metrics. The gateway
applies the existing provider and traffic limits. A confirmed transfer can
consume the provider allowance.

The visible password is hidden after 30 seconds. Reloading the page
discards it. Reopen VPN setup to close the original port and create
another with a new password. Closing the tab alone does not stop the
listener. Sleep, network interruption, vault lock and Desktop shutdown
stop it. A stale close command cannot stop a later session.

Opening this port does not start the external core, TUN, UDP or LAN
sharing. In a separate supervised core session, the mixed HTTP/SOCKS5
port and the control API bind to distinct temporary ports on
`127.0.0.1`. Each launch generates a fresh proxy password and a separate
API secret. Supervised TUN omits the mixed port. Exported TUN files
include neither listener.

For existing integrations that require an unauthenticated local port,
use the separate **My proxies** workflow and confirm the connection.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
