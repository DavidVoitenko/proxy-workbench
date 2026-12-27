# Trusted networks, sleep and Wi-Fi login pages

`proxy_workbench.network.trusted.networks` decides whether the supervisor may enable
an **already approved** local profile on the current network, and whether it
may turn the VPN off. The policy tracker never applies a setting, changes a
route, starts a core, approves a profile or opens a socket. Each answer has
`"applied": false`.

On Linux, the owner can explicitly request an observation from NetworkManager.
On Windows and macOS, Desktop can read the current Wi-Fi association with consent.
Other inputs remain available as a file, a JSON line or a synthetic event.
The tracker itself makes no network requests. A separate, explicitly
started [USB diagnostic port](#run-a-private-https-port-per-usb-modem)
can carry an authenticated client's HTTPS traffic.

For the VPN on the page **Internet** there is a simpler choice without a policy file: [turn the VPN on in
unfamiliar networks](../vpn/internet-connection.md#turn-the-vpn-on-in-unfamiliar-networks). It has a list of its own,
kept in the same way, and it does not change the rules on this page.

## Desktop settings

With the optional VPN preview enabled, open **Sources → Trusted networks**.
The panel shows the current classification, the last reason for interrupting
subscription delivery and the saved rules. Each row gives its position,
network type, VPN recommendation and whether it is pinned to a profile.
The matching row is marked. Positions may change when you remove a rule.
Network names, addresses, hashes, local labels and profile IDs stay out of the
browser. The panel cannot start a tunnel, change routes or resume deliveries.
On Linux you can also [use a personal gateway on unfamiliar Wi-Fi](#return-on-unfamiliar-wi-fi-on-linux)
without adding the access point to your trusted networks.

### Pause a personal gateway when the network changes

1. In **Sources → Trusted networks**, start the appropriate watcher below.
   To use several networks, visit each one in this Desktop session before
   starting the gateway. Select **Refresh** on each connection and check
   its matching rule number. Only trusted connections reviewed while
   watching can appear in the selection. A rule pinned to a profile is
   ineligible because the gateway has no schedule profile.
2. In **Sources → My proxies**, start a [private gateway](listener-usage.md)
   with a device grant and a finite measured traffic limit. Find its local
   port number. A regular port or an unlimited grant is ineligible.
3. Return to **Trusted networks → Personal gateway**. The current network
   is required. Tick any additional networks where this port may remain
   available. Check the port and rule numbers in the confirmation for
   **Pause this port when I leave**. Consent lasts up to one hour.
4. To allow recovery after a network pause, separately select which of
   those networks may resume the port and confirm **Allow automatic
   return** before the first interruption. No return network is selected
   by default. For just one network, the two confirmations apply to that
   connection without checkboxes. **Refresh** shows the selections, pause
   status and remaining time.
5. **Withdraw consent and pause** interrupts the port and cancels automatic
   return. To change either selection, settle traffic and end the session
   with **Stop private gateway** in **My proxies**, then start a new one.

For example, select rules 1 and 2 for availability and only rule 1 for
return. If only the watcher reports a direct change between verified
connections 1 and 2, the port can stay available. A host interruption,
a gap in verification or a move to rule 3 pauses it, even
if rule 3 is trusted. Rule 2 cannot lift that pause. A fresh match for
rule 1 can. Without separate return consent the first interruption keeps
the port paused for the rest of the session.

Leaving the selected connections, a sign-in page, a failed reading, a reading over
30 seconds old or stopping observation interrupts existing connections
and rejects new traffic. This takes effect on detection. Regular polling
runs every ten seconds for live connections or every two seconds for a
local file. Host events and Linux return checks can prompt earlier reads.
The gateway also checks observation age at admission and during its regular
device checks. The loopback socket remains reserved during a network pause.

Each selection fixes the exact association and route when available.
Adding a trusted rule never expands either selection. Automatic return
requires a fresh match for a selected return connection. Windows can
[resume only the existing port](../vpn/vpn-wake.md#events-and-limits) after fresh,
consistent full-access signals. An observed portal or changed access point
requires manual review. On Mac a path signal alone cannot prove full access. The gateway rechecks the grant and keeps
the same port, traffic counters, filters and deadlines. A phone pause or
stop remains in effect. Forgetting any selected rule, withdrawing consent or the
hour ending permanently pauses admission for this session. Closing the
gateway ends the restriction. No consent transfers to a replacement port.

### Temporarily pause the port and automatic return

In **Trusted networks → Personal gateway**, use **Pause** after you have
authorized automatic return. Confirm the port number. This interrupts
traffic and suspends automatic return and exit switching. The observer
can keep running with the panel closed. Sleep, signing in to Wi-Fi and
returning to a selected network cannot lift this pause.

To continue, return to a network selected for **automatic return**. Check
the connection and use **Refresh**. If necessary restart the watcher or
confirm connectivity again on Mac or Windows. Select **Resume** and
confirm the port and return rules. Desktop rereads a live connection. A
file observer must supply a higher sequence number and a reading taken
after the pause. A changed review requires a fresh confirmation.

The gateway rechecks the device grant before accepting new connections.
The same port, return networks, assigned exits, remaining traffic and
original deadline still apply. A phone pause must be cleared separately.
**Withdraw consent and pause**, forgetting a selected rule or reaching
the deadline ends the option to resume. If Desktop detects that the policy file is
missing, unreadable, malformed or changed externally, it immediately
pauses the restricted port and cancels automatic return. Restoring the
file cannot restore consent. Stop the gateway, verify the rules and start a
new session to authorize return again.

### Returning after sleep or a lost route

When Desktop detects sleep, wake or a network change, it immediately
pauses a restricted port, even if the whole interruption fits between
watcher readings. This includes a change reported by the host between
two allowed connections. With **Allow automatic return** in effect, the
running watcher takes a new reading after wake or a network change.
You can leave the panel closed. Applications must reconnect to the same
local port once it resumes.

The host must no longer report a missing route, a login page or limited
access. On Linux, finish Wi-Fi sign-in yourself. Leave **Watch NetworkManager**
running. With automatic return already approved, Desktop rechecks the
connection without asking you to confirm sign-in. A portal on either
default IP family keeps the port paused even when the overall status
shows full access. If the full-access notification was missed during sleep,
Desktop can [reread NetworkManager's local status](../vpn/vpn-wake.md#events-and-limits).
The watcher still needs at least two matching readings of the approved connection,
with full access on every default family. A manual pause remains in effect.

On Linux, this check also protects a single exit. After a host interruption
or a gap detected by **Watch NetworkManager**, the first good reading
keeps the port paused. Desktop requests a second reading at least one
second later. It must match the same approved return connection and any
recorded route. A different connection, failed read, sign-in page or new
host event restarts verification. **Refresh** and repeated clicks on
**Read the current Linux network** cannot shorten the delay. Leave the
watcher running and check that the port is no longer paused before
reconnecting. Mixed Wi-Fi and Ethernet exits use the regular polling
interval described below.

When all exits use Wi-Fi, a second return attempt within ten seconds of
the first requires **three matching readings** of the latest connection
at least one second apart. For example, if Wi-Fi switches from home to work
and back while the port is paused, only the fresh readings at home count.
The port stays paused and the previous meter stays in place during these
checks. A repeated timestamp cannot confirm a reading.

The Linux watcher also checks for a new NetworkManager activation on the
same Wi-Fi access point. If Desktop missed the notification, a changed
activation, device, access point object, default IP families or service
owner still interrupts the port on the next reading. The previous
confirmation expires. Automatic return requires fresh matching readings
from the new activation. The saved trust rule stays unchanged.

A sign-in page or an unfamiliar access point interrupts active connections
even during a manual read. **Pause** cancels a pending return even if
Desktop has already started its next read. **Resume** starts verification
again with a fresh reading. Withdrawing consent or forgetting a selected
rule cancels return for the rest of the session.

On Mac and Windows, check the connection after a portal and confirm
**I am online without a sign-in page** again. A file observer needs both a higher sequence number
and a reading taken after the event. Waiting never extends the original
hour or resets the traffic allowance. [Device subscription links](../vpn/vpn-wake.md)
stay revoked even when the gateway resumes.

### Choose a private exit for each trusted network

For example, you can use your first checked proxy at home and a second one
at work, with the same local port in your application. Review both networks
with the watcher running as described above.

1. In **My proxies**, start the first checked proxy with its own finite
   measured device grant. In **Trusted networks → Personal gateway**, check
   the local port and confirm **Remember this exit**. Note its exit number.
   Stop the gateway in **My proxies**. Repeat for each additional exit,
   leaving the one for the current network running. Use grants with identical
   destination rules. Gateways with an asset cache cannot switch exits.
2. On the final port, select the current network and the other networks you
   want and confirm **Pause this port when I leave**. Leave the ordinary
   **Allow automatic return** action unused.
3. Under **Automatic return with a separate exit for each network**, choose
   the remembered exit number for each other network or choose **Pause at
   home** as described below. The current network keeps the running exit
   unless you mark it for a pause. Check each assignment in **Confirm exits
   and automatic return**. This authorizes return only on networks assigned
   an exit for the remainder of the original hour. For one exit without
   home pauses, use ordinary automatic return.

A network change interrupts existing connections, even if both networks
use the same exit. Switching exits settles the previous meter and rechecks
the exact saved proxy, check result, vault identity and grant. The gateway
keeps the port reserved during the switch and carries over its filters,
remaining byte ceiling and earliest deadline. Each exit also consumes its own
grant and any account and provider budgets. **Refresh** shows the active
exit number and assignments. Applications must reconnect after a change.

When **Watch NetworkManager** detects a switch between two Wi-Fi
networks with assigned exits, Desktop immediately interrupts clients.
It waits for the matching readings described above before switching
the meter or reopening the old exit, even if both networks are trusted.
A direct manual **Read the current Linux network** outside a pending
verification still checks the connection immediately.

When you assign exits to both Wi-Fi and Ethernet with **Watch NetworkManager**,
Desktop pauses the port when it detects a changed or missing connection.
It waits for two consecutive fresh readings of the same approved connection
before switching exits or resuming the previous one. Leave the watcher
running for the next poll (normally ten seconds). **Refresh** only shows
the status. **Read the current Linux network** takes another reading.

For example, if a dock briefly selects Ethernet and then falls back to
Wi-Fi, the first Ethernet reading cannot start a new meter. A missing
interface, failed read, different gateway, sign-in page or host interruption
restarts the check. Even if the panel already says **Trusted**, check the
port's pause status before reconnecting. If the route disappears during
verification of a new exit, the previous meter stays paused.

An unknown connection pauses the port. If the assigned exit cannot be
verified, traffic stops without trying another exit. An error opening the
new meter can close the port. Check the proxy and grant and start a fresh
session. A phone pause or stop prevents switching. Pair phone controls again
after switching exits. Stopping the gateway ends automatic switching.
Remembered numbers last only until Desktop closes and never authorize a new
session by themselves. This affects only the personal loopback port.
System VPN, routes and DNS settings stay unchanged.

### Pause at home and resume away

1. Review the trusted networks and remember at least one exit as above.
   Restrict the port to the networks you plan to use, including home.
   Until you confirm the assignments, the port can still serve traffic on
   all the selected networks. Keep applications disconnected during setup
   if you need the port to stay idle at home.
2. In the exit choices, select **Pause at home** for each home network.
   For the current network use the **Pause at home** checkbox beside its
   rule number. Assign a remembered exit to at least one other network.
3. Select **Confirm exits and automatic return** and review the port,
   rule numbers and assignments. If you are already home, confirming
   closes existing connections immediately. Otherwise the port closes
   connections and rejects new traffic when the watcher detects home.
   Check **Refresh** for the pause and the list of return networks.

For a two-network setup, assign **Pause at home** to rule 1 and exit 1 to
rule 2. Once the watcher detects home, the local port stays reserved but
rejects traffic. On returning to the second Wi-Fi, wait for the pause to
clear and reconnect to the same port. A different access point using the
same network name cannot resume traffic.

With two home networks, set rules 1 and 2 to **Pause at home** and rule 3 to exit 1.
Only a fresh verified match for rule 3 may resume this port using exit 1.
Unknown networks, sign-in pages and unselected trusted networks keep the
port paused. The original traffic and time limits and phone controls still
apply. Forgetting a selected home rule also cancels automatic return.
Stopping the gateway discards these assignments.

This setting only controls the personal loopback port. The gateway never
falls back to a direct connection. Desktop leaves the system proxy and
application network settings unchanged. Check each application's own
fallback settings if it must never connect directly.

### Return on unfamiliar Wi-Fi on Linux

Use this mode to keep one checked personal gateway available when
travelling and pause it at home. It controls the existing loopback port
for up to one hour. Applications must use that port. It does not start
a system VPN or protect applications that connect directly.

1. Select **Watch NetworkManager** and add your home Wi-Fi to the trusted
   list first. Every Wi-Fi name absent from this list counts as unfamiliar,
   including home if you have never saved it.
2. Connect to the unfamiliar Wi-Fi and complete any sign-in. Wait for
   NetworkManager to report full connectivity. Leave the network untrusted.
   In **My proxies**, start a [private gateway](listener-usage.md) with a
   finite measured device grant.
3. In **Trusted networks → Personal gateway**, check the port and confirm
   **Limit this port to the current access point**. Without a second
   confirmation the first interruption pauses it for the rest of the session.
4. Before leaving, choose **Only the original Wi-Fi access point** (the
   default) or **Any unfamiliar Wi-Fi network**. Confirm **Allow automatic
   return** and check the scope and port number in the prompt. The wider
   choice permits the same exit on other unfamiliar access points.
5. On a network change, existing clients disconnect. Wait for the
   [matching readings](#returning-after-sleep-or-a-lost-route), then
   reconnect to the same port. Use **Refresh** to check the remaining time
   and pause status. Traffic already used still counts.

Both choices pause on trusted networks, on an unfamiliar access point
using a trusted name, on Ethernet or mobile data, and during a sign-in
page. A failed or ambiguous read also pauses the port. No access point is
added to the policy. Only the gateway can use this permission. It does not
permit a schedule, subscription delivery or a change to the system VPN.
Editing the trusted list or withdrawing consent ends automatic return for
this session. This prevents forgetting a home rule from silently allowing
the gateway there. Stop the gateway before starting a new session.

In an isolated Debian ARM64 guest, a Desktop session with the wider
choice kept two simulated Wi-Fi networks untrusted. After two sleeps
during a portal pause and local test sign-in, the same port resumed,
served the second unfamiliar network, paused at home and resumed away.
The byte balance stayed unchanged during the pauses. Stopping the
gateway prevented another return. A separate run used three trusted
networks, two assigned exits and a home pause. The [offline checks](../../tests/network/trusted/test_roam323_wifi.py)
also cover the narrower choice and missed reconnection signals.

### Return on mobile data and pause at home on Linux

This option covers a **single mobile connection**. It pauses the personal
gateway everywhere else, including trusted home Wi-Fi. You do not need a
home rule. The mobile connection stays untrusted and still requires
protection. The exception cannot authorize a schedule or turn off a VPN.

1. Connect the Linux computer through its mobile modem. In **Sources →
   Trusted networks**, start **Watch NetworkManager**. Check that the
   current connection shows **Mobile data**. A phone hotspot seen as Wi-Fi
   follows the Wi-Fi rules instead.
2. In **My proxies**, start a private loopback gateway with a device grant
   and a finite measured traffic limit. Return to **Trusted networks** and
   select **Refresh**. Under **Personal gateway**, check the port and
   confirm **Use this port only on this mobile connection**.
3. Before leaving that connection, separately confirm **Allow automatic
   return on mobile data**. Your carrier may charge for traffic. Without
   this second confirmation the first interruption ends access for this
   session. Neither action creates a trusted rule.
4. Leave the watcher running. After it detects a different network, the
   port rejects traffic. Back on the original connection, wait for two
   matching online readings at least one second apart and a fresh grant
   check. Use **Refresh** to check the pause status, then reconnect your
   application to the same port. The traffic counter and original deadline
   still apply. The session lasts at most one hour.

**Pause**, **Resume** and **Withdraw consent and pause** apply as above.
To change the mobile connection or use different exits for trusted
networks, stop the gateway and start a new session.

### Check an active USB modem on Linux

Run these commands as an ordinary user on the Linux machine. The list
requires NetworkManager, ModemManager and `busctl`. Selecting a profile
also requires `ip`. No policy file is needed.

```sh
python -m proxy_workbench trusted-networks modems
python -m proxy_workbench trusted-networks modems --select 1
```

The first command lists connected USB modems with an activated GSM or
CDMA profile in NetworkManager. Each row gives its temporary `slot`, its
`kind` and whether NetworkManager marks it `primary`. Idle modems, saved
profiles and phone hotspots on Wi-Fi do not appear. Positions can change
when connections change. Read the list again before selecting a position.

The second command checks the selected profile against the current
primary route. It needs two consistent readings, full connectivity and
the single default route per active family described under
[Linux with NetworkManager](#linux-with-networkmanager). Selection lasts
for one check. It cannot change a route or start a connection.

To check the personal port too, first complete steps 1 and 2 under
[Return on mobile data](#return-on-mobile-data-and-pause-at-home-on-linux).
Leave the watcher running. A local launcher that owns this Desktop session
can pass its credentials through a private pipe, as in this Python example.

```python
import json
import subprocess
import sys

result = subprocess.run(
    [sys.executable, "-m", "proxy_workbench", "trusted-networks", "modems",
     "--select", str(slot), "--gateway", str(gateway_port)],
    input=json.dumps(dict(api_port=desktop_port, api_token=owner_token)),
    text=True, capture_output=True,
)
print(result.stdout)
```

Use the current Desktop API port and owner token from the launcher.
Keep the token out of command arguments, environment variables and logs.
Terminal input is refused. This check calls only Desktop on loopback.
It takes a fresh watcher reading, which can interrupt traffic or delivery
if the path changes. It never grants access or enables automatic return.

A result of `matched: true` means the selected primary path matched the
active restriction on that metered port at the time of the check. It does
not verify the destination or reserve traffic. Exit code 3 means the check
failed. For `mobile_profile_missing` or `mobile_not_primary`, review the
list again. For `mobile_limit_required`, check the port and its mobile
restriction. For `mobile_path_mismatch`, `mobile_path_unavailable` or
`mobile_port_paused`, keep applications disconnected and review Desktop.
A replacement modem cannot inherit consent for the same profile.
No phone number, subscriber identifier, APN, hardware or profile identifier,
network address or interface name appears in the report.

For an Android phone with its own mobile connection, see
[Verify a forward from the computer](../phone/personal-vpn-android.md#verify-a-forward-from-the-computer).
The `android-usb` command uses an existing local ADB forward. It does not
need a NetworkManager profile or change the computer's routes.

To use your own Android phone over USB, see
[Check with a temporary USB forward](../phone/personal-vpn-android.md#check-with-a-temporary-usb-forward).
This is a separate check for a phone running the Android app.

### Check several USB slots before starting ports

On Linux, review the current [USB list](#check-an-active-usb-modem-on-linux).
For your own active modems and one owned HTTPS service, run the following
command with a private input pipe. Supply only `host` and
`address` as described [below](#run-a-private-https-port-per-usb-modem).
No password is needed. List each slot once, including secondary links.

```sh
python -m proxy_workbench trusted-networks modems --preflight 1 2 --confirm-owned-service
```

The command checks each route twice against the pinned IPv4. It tries
the same device and source address binding as the port and closes the
socket immediately. It never listens, resolves a name, connects, activates
a modem or changes a route. It cannot verify Internet access or the public
exit address, or reserve a port. A later start always checks again.

The single JSON report has `state: preflight` and a `slots` array in request
order. Each row shows `slot`, `route`, `binding`, `matched` and `ready`.
`null` means that step was skipped. A failure gives a `reason` and the
other checks continue. For example, a missing route skips binding.
An ambiguous inventory can prevent verification of all slots. Exit code
0 and top-level `ready: true` require every slot to pass. On exit code 3
inspect the failed rows or the overall input error before starting ports.

Keep each successful row's opaque `review` private. To
compare a group again, add `--require-review` and include `reviews` in the
input, mapping each slot number as a string to its original value. Check
`matched` on each row. Missing or malformed values fail that slot. If a
slot now points to a different activation, device, route or service, it
fails with `mobile_path_mismatch` before binding. A comparison never
issues replacement reviews. Review the list again after a change.

### Run a private HTTPS port per USB modem

On Linux, first list the active USB slots as above. Use this separate
diagnostic only for your own modems and HTTPS service, with permission
to send traffic directly over the selected carrier. Data charges apply.
Check the slots again if connections have changed. A diagnostic can
select an active secondary modem. The primary-only Desktop inspection
and automatic return rules above stay unchanged.

#### Start reviewed ports together

After a successful [preflight](#check-several-usb-slots-before-starting-ports),
start the reviewed slots in one foreground process. Use a private input
pipe and close it after the JSON object. Interactive input is refused.
Keep the input and preflight output out of logs and command arguments.

```sh
python -m proxy_workbench trusted-networks modems --start-ports 1 2 --confirm-owned-service
```

Use the same exact lower-case ASCII hostname and pinned public IPv4 as in
preflight. The input below shows the structure. Replace all placeholders
privately. Generate each password separately with `secrets.token_urlsafe(32)`
in Python. Never reuse the Desktop token.

```json
{
  "host": "<approved hostname>",
  "address": "<approved public IPv4>",
  "ports": {
    "1": {"review": "<slot 1 review>", "token": "<first password>", "port": 0, "seconds": 120, "max_bytes": 1048576},
    "2": {"review": "<slot 2 review>", "token": "<second password>", "port": 0, "seconds": 90, "max_bytes": 524288}
  }
}
```

List each slot once. The keys under `ports` must match the requested
slots exactly. Each row needs its own preflight `review`. Verification is
mandatory even without `--require-review`. Choose distinct free ports from
1024 through 65535 or use 0 for automatic assignment. Each has an independent
lifetime of 1–900 seconds and a combined traffic allowance of 1–67,108,864
bytes. Configure these values only in the input for a group.

Workbench verifies every review and device binding, then reserves the
loopback ports. Before any port starts listening, it checks all selected
slots again. A replaced modem, a new activation or a changed route during
setup invalidates the group even if the interface name and address match.
A change of primary modem alone is fine. If any check or reservation fails,
Workbench releases the whole group and exits with code 3. Review the
current slots and repeat preflight after a change. Wait for a single JSON
line with `state: listening`,
`host: 127.0.0.1`, `username: workbench` and a `slots` array. Each row
shows the original `slot`, assigned `port`, `seconds` and `max_bytes`
in request order. Use the password you supplied for that slot.

By default, one port reaching its limit or losing its modem closes
only that port and its connections. A `stopped` line gives the original
slot as `selected`, plus `used_bytes` and `reason`. Other verified ports
keep running even if their positions change. If the system can no longer
identify any modem reliably, all affected ports close. The process exits
when the last port closes, with code 0 for normal expiry or exhaustion
and 3 for a lost path or other port failure. Ctrl+C or SIGTERM stops all
remaining ports with reason `signal` and exits with code 130 or 143,
respectively.

#### Share one data allowance across reviewed ports

If your modems share a data plan, add `"group_max_bytes": 786432` alongside
`"ports"` in the private JSON for `--start-ports`. Use a whole number from
1 through the sum of the rows' `max_bytes`. Omit it for independent limits
and the original output. Keep every row's own limit and deadline.

With the example above, if slot 2 uses its entire 524,288 bytes, slot 1
can use at most 262,144 bytes, including any it already used. No portion
is reserved for either slot. All clients share the allowance in both
directions, including the TLS handshake. A paused port keeps its usage.
Other ports can spend the balance while it waits, including when you use
[`--watch-profile`](../phone/usb-modems.md#review-and-start). When the balance
reaches zero, Workbench closes all
remaining ports and connections, including paused and idle ones. No new
clients can start. Ports stopped by the shared limit report
`group_traffic_limit`.

The `listening`, `paused`, `resumed` and per-slot `stopped` lines include
a `group_budget` object with `max_bytes`, `used_bytes` and `remaining_bytes`.
After the last port stops, a final `group_stopped` line gives those three
totals directly. Individual `used_bytes` values still refer to each slot.

The allowance covers forwarded bytes for **one run**. Another process
or restart has its own counter. Leave a margin for carrier overhead,
retransmissions, incoming data that never reaches the relay and other
traffic on the plan. Check your carrier balance before starting again.

#### Resume a reviewed port after a brief interruption

For `--start-ports` only, add `"resume_seconds": 15` to the individual
row under `ports` to allow automatic return for that slot. Choose an integer
from 1 through that row's `seconds`. Omit the field to keep the default
stop on loss. The `listening` row echoes the window only when enabled.

If a route check loses the approved path or cannot confirm it, Workbench
aborts that port's tunnels and reports `paused` with the original
`selected` slot, `port`, `reason`, `resume_seconds` and `used_bytes`.
The loopback port stays reserved and rejects new clients. Other verified
ports continue. Workbench checks again locally without dialing the service.

Return requires the same USB device, activation, profile, carrier, interface,
source address, route and manager identities as at startup, plus a fresh
successful socket binding. A new activation needs a new preflight and
start. On `resumed`, reconnect with the same port and credentials. Old
tunnels stay closed. Each interruption has its own window. The original
lifetime keeps running and all forwarded bytes still count.

If the window runs out, the port reports `stopped` with
`mobile_resume_timeout`. A failed binding stops it immediately with
`mobile_bind_unavailable`. Both count as failures for the group exit code.
Expiry, exhaustion and signals still stop a port during the wait.

#### Start a single port by position

The existing single-port command takes its limits on the command line.

```sh
python -m proxy_workbench trusted-networks modems --select 1 --diagnostic-port 0 --seconds 120 --max-bytes 1048576 --confirm-owned-service --require-review
```

Supply `host`, `address`, `token` and the slot's `review` directly in one
private JSON object on standard input. Omitting `--require-review` selects
by current position only and requires omitting `review`. The listening
line gives `selected`, `port` and limits directly.

#### Client and route checks

Only loopback TCP clients can use the port. Use HTTP CONNECT with Basic
user `workbench` and the temporary password. The proxy permits only the
approved name on port 443, dials only its pinned IPv4 without DNS, and
requires matching SNI in a single plaintext TLS ClientHello record.
Encrypted ClientHello and fragmented hellos are refused. Keep certificate
and hostname verification enabled in your HTTPS client. Use a dedicated
service endpoint. The proxy cannot examine encrypted HTTP hosts, paths or
responses, or attest to the public exit address. CONNECT success alone
does not verify HTTPS. The allowance counts forwarded bytes in both
directions including TLS, across up to four concurrent connections. It
does not cover carrier overhead, retransmissions or unread socket data.

The ordinary user must already have permission to bind a fresh socket
to the modem with `SO_BINDTODEVICE`. NetworkManager must report full IPv4
connectivity on the device. The system `ip` utility must return one
unicast route and preferred source for the exact destination with that
output interface. Workbench checks the device binding and source
address, including after connecting. It never changes routes, activates
a modem, manages SIMs, requests an address change or switches to another
interface. An unsupported binding fails with `mobile_bind_unavailable`.
Do not elevate privileges.

Each startup check requires two matching readings of the selected slot.
The port then follows the original USB device and activation, even if
another slot disappears.
It checks for changes before and after dialing, during forwarding and
periodically while idle. Checks pause forwarding. This is polling, so
changes can take time to detect. Loss of evidence or a changed activation,
operator, interface, address, route or daemon ends existing connections.
Unless [automatic return](#resume-a-reviewed-port-after-a-brief-interruption)
is enabled for that group slot, it also stops the port. Review the active
list before restarting manually. Workbench reports `stopped` on expiry
or exhaustion.
A refused start or lost binding returns exit code 3 and a fixed reason.
`applied: false` indicates that no system setting was changed.

#### Verified on two isolated PPP links

In a Debian ARM64 guest with no external network adapter, two emulated USB
GSM devices established distinct PPP links. NetworkManager and ModemManager
reported both active. Two ordinary user processes, without elevated
capabilities, opened separate local ports for the same test hostname and
IPv4. Each authenticated HTTPS request got HTTP 204 and a different server
marker. Both ports refused a different hostname. When one modem
disconnected its listener stopped with `mobile_path_mismatch`. A fresh
request on the other listener still reached its original server.
This test used emulated SIMs and local TLS services.

### Limit an existing personal schedule to one network

1. In **Sources → My proxies → Schedules**, check the position, interval
   and selection of an existing [personal schedule](../proxies/personal-schedule.md).
   Only confirmed schedules from this session are eligible.
2. Open **Sources → Trusted networks**, start the appropriate watcher below
   and verify that the current network matches the intended saved rule.
   On Mac or Windows confirm connectivity separately. For local snapshots
   enable the file watcher at startup.
3. Under **Personal schedules**, find the schedule by its position in
   **Schedules**, interval and selection count. Confirm **Only on this
   network** for that row. A pinned rule accepts only its matching profile.
   Check the rule number and remaining minutes with **Refresh**.
4. To keep the restriction active, confirm **Renew for one hour** on the
   original network. After the hour the schedule waits for fresh consent.
   To stop it permanently, remove it in **My proxies → Schedules**.
   Quitting Desktop discards all schedules and confirmations.

Each schedule can use one network in this session. Different schedules
can use different networks. Leaving the exact connection, a login page,
a failed reading, a snapshot over 30 seconds old or stopping observation
pauses the selected schedule and requests cancellation of its own running
check. Cancellation follows detection by the watcher and the scheduler's
worker check, which runs every two seconds. Manual checks and other
schedules keep their existing behavior.

Returning with a fresh matching observation lets the scheduler run due
checks under the existing interval, cooldown, power and service limits.
An interrupted run waits for its next interval. Changing the profile,
access revision or vault can permanently pause a plan. Forgetting the
associated rule invalidates the restriction even if the rule is recreated.
Remove that schedule and create a new one to change its network. A new
observation never grants consent or extends the hour. The restriction
does not control tunnels, subscriptions or system routes.

### Current Wi-Fi on Windows

1. Select **Read current Wi-Fi on Windows** and confirm. Windows may ask
   for location access. Declining leaves the network unknown. If you prefer,
   keep using an operator-provided file instead of enabling live observation.
2. Check independently whether the network requires sign-in. Choose
   **This network requires sign-in** to pause subscription recovery or
   **I am online without a sign-in page** to confirm internet access.
   Workbench reads the connection again and checks any saved rule.
   It sends no internet probe. An offline signal from the host takes priority.
3. To add a rule for a new network, verify your location, choose the VPN
   recommendation and confirm **Trust this network**. This checks the
   connection once more. A familiar network name with a different access
   point cannot match or extend a saved rule.

The Windows reader uses IP Helper to check local default routes. There must
be one Wi-Fi interface and at most one default per IP family. Native Wi-Fi
returns only the current association on that interface. Two readings of
the interface, gateway, SSID and BSSID must agree. Conflicting routes,
disconnection, missing or hidden identifiers, unavailable services and
non-Wi-Fi connections cannot establish trust. There is no search for other
networks or devices, no profile or password lookup and no snapshot file.
The browser receives no network identifiers. Confirmed rules store salted
digests. The reader never changes Windows settings or starts a tunnel.

**Watch Wi-Fi on Windows** reads immediately and every ten seconds.
Closing the panel keeps observation running. **Refresh** displays the latest
result. **Stop observing** ends automatic readings for this session. To opt
in at startup, set `PROXY_WORKBENCH_NETWORK_WATCH=windows` with the VPN
preview enabled. Unset the variable and restart to remove that choice.
The first accepted source stays selected until restart.

The connectivity confirmation lasts up to five minutes. Automatic readings
cannot extend it. A changed access point or route, failed reading, gap over
30 seconds, sleep, wake or changed delivery revision requires fresh review.
For an approved return on Windows, the same port may instead receive
temporary `port.native_return` permission after a second full-access signal
and a matching association. This does not renew general confirmation or
authorize subscriptions and schedules. A reported sign-in page still
requires a new confirmation after sign-in.

### Current Wi-Fi on macOS

1. Select **Read the current Wi-Fi on Mac** and confirm. Workbench uses
   SystemConfiguration to identify one active primary interface and
   CoreWLAN to read only its current Wi-Fi association. Two readings must
   agree. Workbench never scans nearby access points, opens a login page,
   requests a location permission or changes a system setting.
2. If macOS withholds the network name or access point identity, the network
   remains unknown. The same applies to a non-Wi-Fi primary interface,
   conflicting IPv4 and IPv6 primary services, or a changing connection.
   The panel offers no manual override for missing Wi-Fi identifiers.
3. An active interface alone cannot establish internet access. If a
   sign-in page is pending, choose **This network requires sign-in**.
   Subscription recovery pauses. After verifying access independently,
   choose **I am online without a sign-in page** and confirm. Workbench
   rereads the current association. A host offline indication takes
   precedence. No external probe is sent.
4. Only then can an existing trust rule match. To add a new rule choose
   the recommendation and confirm **Trust this network**. This performs
   another local read. A changed access point or expired review requires
   a new observation. Check your location independently before confirming.

The connectivity statement is held in memory for up to five minutes.
Repeated readings cannot extend it. Sleep, wake, a delivery revision
change, a changed primary connection or a lost observation invalidates
the previous review. A new measurement after wake is required. Automatic
observation also requires a fresh statement after a gap of over 30 seconds.
The browser receives no SSID, BSSID, MAC address or raw network settings.
The reader creates no snapshot file. Confirmed rules use the same salted
digests as the other adapters.

**Watch Wi-Fi on Mac** requests a reading now and every ten seconds.
**Stop observing** ends automatic readings for the session. Closing the
panel leaves an explicitly enabled watcher running. Use **Refresh** to
see its latest state. For an explicit startup choice use
`PROXY_WORKBENCH_NETWORK_WATCH=macos` with the VPN preview enabled.
Unset the variable to remove that startup choice. The first accepted
source remains selected until restart. A changed network or classification
can interrupt local subscriptions. No observation starts a tunnel.

### Linux with NetworkManager

1. As an ordinary desktop user, select **Read the current Linux network**
   and confirm. No snapshot file is needed. The app requests only the
   primary connection from the existing NetworkManager service using the
   system bus and `busctl`. A changed network or classification can interrupt
   local subscription delivery. **Refresh** only reloads the displayed state.
2. Verify your location independently. When the current connection is
   eligible, choose a recommendation and select **Trust this network**.
   Confirmation reads the connection again before saving anything. If the
   network, recommendation policy or delivery revision has changed, obtain
   a new review. A matching Wi-Fi name alone cannot authorize an access point.
3. Optionally select **Watch NetworkManager** and confirm. The panel reads
   the connection immediately and then every ten seconds. Closing the panel
   does not stop observation. **Stop observing** stops further automatic
   readings in this desktop session. The last observation expires normally.
   Use **Refresh** to see a later classification.

To opt into observation at startup, set
`PROXY_WORKBENCH_NETWORK_WATCH=networkmanager` before starting Desktop
with the VPN preview enabled. Unset the variable to remove this startup
choice. The first accepted source, file or NetworkManager, stays selected
until Desktop restarts. This keeps independent observation sequences apart.
Neither button nor startup setting makes an unfamiliar network trusted.

The reader takes two matching observations from one system bus and daemon
owner. It requires a single active device on the primary connection and an
IPv4 or IPv6 default on that connection. Wi-Fi must be in infrastructure
mode. Only the already associated access point supplies the SSID and BSSID.
The reader checks that the same point is still active after reading both
values. It uses the exact printable UTF-8 name, including case, punctuation
and spaces. A one-byte name is valid. An empty, all-space or undecodable
name cannot establish trust.
No list of nearby networks, profile settings or passwords is requested.
The reader never initiates a wireless scan or a connectivity probe.
Desktop keeps a fingerprint of the last Wi-Fi activation in memory to
detect reconnections. It contains no SSID or BSSID and is never saved
with the policy or sent to the browser.

For a mobile connection, Desktop checks the active NetworkManager
`gsm` or `cdma` profile, its modem and the serving network reported by
ModemManager on the system bus. GSM requires the operator code and APN.
CDMA requires a known serving system and network ID with CDMA 1x
registration. The system `ip` utility must show a single main-table default
route over the modem for each default IP family, with no competing default.
On a serial GSM modem the default route must use the active PPP data
interface (for example, `ppp0`). NetworkManager may list the modem itself
as `ttyACM0`. Two defaults on the same data interface still block return,
even if one has a higher metric.
An unreadable, inconsistent or ambiguous result cannot resume the port.

Only an in-memory fingerprint binds the port to this profile, modem,
serving network, data interface, default IP families and daemon instances.
A fresh activation of the same profile can match after an IP address
change. A different profile on the same modem cannot match, even with
the same operator and APN. Changing operators or restarting either daemon
also prevents automatic return. Desktop does not request the subscriber
identity (IMSI), phone number, credentials or profile name. The browser
receives no modem or profile identifiers. This check does not authenticate
the subscriber.

For Ethernet the reader also needs the system `ip` utility. It requests
the current gateway's existing neighbour entry on that interface, without
probing the gateway. A missing, stale or ambiguous entry cannot establish
trust. Both default families must agree on the gateway MAC when present.
The computer's own adapter MAC is never used as a network identity.

For a personal gateway or schedule on Linux Ethernet, the session also
remembers a fingerprint of the interface name and default gateway addresses.
If the gateway address changes but its MAC stays the same, the saved rule
may still show **Trusted** while the port or schedule pauses. Check its
own status. A return requires the original interface and gateway addresses,
a fresh neighbour entry and a matching rule. The port also needs the separate
automatic return consent. The fingerprint stays in memory. An ordinary
reconnection can match even when NetworkManager assigns a new activation ID.

Cached connectivity must be consistent. A reported captive portal pauses
delivery recovery; limited or unknown connectivity leaves a hold. Disabled
NetworkManager connectivity checking cannot establish full connectivity.
An unsupported primary connection, failed observation or changed daemon
cannot keep an old trusted decision active during observation. The watcher
skips reads during sleep. A new observation after wake is required.
Network identifiers are transient during a reading. The Linux reader writes
no snapshot file. The policy still holds only the salted digests described
below. A trusted classification does not establish that a network is safe.

### Operator-provided file

1. Have your own trusted local observer write a complete operator snapshot
   in the format below to `network-snapshot.json` in the Workbench data
   directory. Use a private, single-link regular file, mode `0600` on POSIX.
   Publish updates atomically with a new increasing sequence number and a
   current timestamp. The snapshot contains private network information.
   Do not share it. The panel accepts neither a file path nor identifiers
   from the browser.
2. Select **Read local snapshot** and confirm. **Refresh** only reloads
   the displayed state. A new accepted observation goes through
   `Preview.observe_network` and the existing [delivery guard](../vpn/vpn-wake.md).
   The first observation establishes a baseline. A changed network or
   classification can invalidate links and stop ongoing deliveries.
3. Before marking a network trusted, independently verify your location and
   the snapshot source. Choose the VPN recommendation and confirm **Trust
   this network**. This option requires a fresh, settled operator snapshot
   matching the tracker. If the file changed or the review expired, read a
   fresh snapshot and review it again. A name-only match cannot add another
   access point to a rule.
4. To withdraw trust, identify the matching row and confirm **Forget**.
   Removing the current rule leaves the tracker waiting for a new observation.
   Use the offline CLI to review operator labels if several rows look alike.

The private policy file is `trusted-networks.json` in the same data directory.
The first confirmed addition creates it. The desktop uses the same policy
format as the CLI. Stop the desktop before editing this file with the CLI.
An externally changed policy can require a restart.

### Optional snapshot watcher

Set `PROXY_WORKBENCH_NETWORK_WATCH=1` before starting the desktop to read the
fixed local snapshot file every two seconds. Without this setting, reading
requires a button press. Starting the watcher does not create a policy or
approve any network. Sample data cannot establish trust. The watcher skips
already accepted sequence numbers and older records. After a successful
observation, losing the file or receiving an unreadable snapshot can
invalidate the previous decision and interrupt deliveries. Publish a fresh
observation to recover. Unset the variable and restart to disable watching.

## Snapshots

```json
{"type": "snapshot", "seq": 41, "observed_at": 1800000000.0,
 "medium": "wifi", "name": "<SSID>", "anchors": ["<BSSID or gateway MAC>"],
 "captive": "no", "online": true}
```

| Field | Values |
| --- | --- |
| `type` | `snapshot` for operator data, `sample` for training or demonstration data |
| `seq` | Increases strictly for each observer. Restart the tracker when the observer restarts. |
| `observed_at` | Wall-clock seconds. Must be no more than 30 s old and no more than 5 s in the future. |
| `medium` | `wifi`, `ethernet`, `cellular`, `none`, `unknown` |
| `anchors` | Up to 8 unicast MAC addresses (`:` or `-`). These are the BSSID for Wi-Fi or the gateway MAC for Ethernet. Addresses that a protocol prescribes for a pair of routers (VRRP, CARP, HSRP, GLBP) or for the router of a virtual machine are refused, because they are the same in many places. |
| `captive` | `no`, `yes`, `unknown` |
| `online` | `true`, `false`, `null` |

Snapshots carry data only. Any control key (`command`, `action`, `trust`,
`enable`, `disable`, `approve`, `approved`, `apply`, `policy`, `profile`,
`label`, `vpn`, `confirm`) rejects the record with `data_cannot_command` and
places the tracker in `hold`. Unknown keys are rejected as well.

## Decisions

| Network | State | `vpn` | `may_enable` | `may_disable` |
| --- | --- | --- | --- | --- |
| Name **and** an anchor match a rule | `trusted` | `optional` or `blocked_only` | approved profile, or the rule's pinned profile | `optional` only |
| Unknown Wi-Fi/Ethernet, or only the name matches (`name_only_match`) | `protect` | `required` | approved profile | denied `untrusted_network` |
| Cellular | `protect` | `required` | approved profile | denied |
| Wi-Fi login page (`captive: yes`) | `paused` for 5 min, not extended by repeats | `unchanged` | denied `captive_portal` | denied |
| `captive: unknown`, offline, unknown medium, invalid data | `hold` | `unchanged` | denied | denied |

`hold` is the safe state. A new tracker starts in it (`no_snapshot`). It
returns after these events:

- **Sleep.** `note_sleep()` and `note_wake()` handle native signals. A wall
  clock that jumps at least 90 s ahead of the monotonic clock, the same gap as
  the desktop observer, counts as a wake (`woke_from_sleep`). Snapshots
  observed before the wake are ignored. After an explicit sleep signal,
  observations are ignored until an explicit wake signal arrives.
- **Clock rollback.** A wall clock that moves back by more than 2 s produces
  `clock_rollback`. Deliveries from the old timeline then appear
  future-dated and produce `clock_skew`.
- **Expiry.** A classification expires after 300 s (`state_expired`), and a
  login-page pause expires as `pause_expired`. Send a fresh snapshot.

Stale events change nothing (`stale_event`). This covers a repeated or lower
`seq`, an observation older than the last one or than 30 s, and anything
queued before a wake. For example, a delayed "home" snapshot that arrives
after the move to a café cannot permit turning the VPN off.

## Policy file

Names and anchors are stored only as HMAC-SHA256 digests with a random
per-file salt. An SSID can be guessed, so keep the file private. The CLI
writes it atomically with mode `0600`. A rule has a `label` (which must not
contain the network name), `medium` (`wifi` or `ethernet`), the digests,
`vpn` (`optional` or `blocked_only`) and an optional pinned `profile`.

Trust never expands automatically:

- A rule matches only if the name and at least one anchor match.
- A known name with a new access point is untrusted, and `with_network`
  refuses it with `name_already_trusted`. Forget the rule and add it again
  deliberately.
- Rules can be created only from settled operator snapshots that have an
  anchor and are online, not captive and not of the `sample` type.

Decisions, the status and the journal contain only codes, the operator label
and a `ref`. The `ref` is an HMAC with a key that exists only in the current
process. It correlates events within one tracker and changes for every
tracker.

## Supervisor interface

```python
from proxy_workbench import trusted_networks as tn

policy = tn.TrustPolicy.loads(policy_bytes)
tracker = tn.NetworkTracker(policy)            # one per observer
tracker.observe(snapshot_dict_or_json)         # on every network change
tracker.note_sleep(); tracker.note_wake()      # optional native signals
if tracker.may_enable(profile_id, approved=approved_ids):
    ...  # the supervisor's own, separately revalidated enable path
if not tracker.may_disable():
    ...  # keep the VPN on
```

`approved` is the set of profile IDs the owner has already approved. The
tracker only checks membership. Every failure is a `VpnError` with a fixed
code, and the tracker is thread-safe.

## Local CLI

For the current Linux connection the following commands use the same
read-only NetworkManager adapter. A policy created with `init` is required.
Choose an unrelated nickname for the rule. Never put an SSID, MAC address
or password in a label.

~~~sh
python -m proxy_workbench.trusted_networks check --policy trusted.json --network-manager
python -m proxy_workbench.trusted_networks trust --policy trusted.json --network-manager \
    --label office --vpn blocked_only --confirm-change
~~~

On Windows, use an existing policy or create one with `init`. Each command
below reads the current Wi-Fi twice. A plain check reports `hold` even for
a known network because association alone cannot confirm internet access.

~~~sh
python -m proxy_workbench.trusted_networks check --policy trusted.json --windows-wifi
python -m proxy_workbench.trusted_networks check --policy trusted.json --windows-wifi --connectivity portal
python -m proxy_workbench.trusted_networks check --policy trusted.json --windows-wifi --connectivity online
python -m proxy_workbench.trusted_networks trust --policy trusted.json --windows-wifi --connectivity online --label office --vpn blocked_only --confirm-change
~~~

`--connectivity` is a statement for this one Windows invocation. Choose
`portal` for a pending sign-in page. Use `online` only after independently
confirming internet access without a sign-in page. Adding a rule requires
both `online` and `--confirm-change`. Use unrelated labels and profile IDs.
No command carries a confirmation into a later call.

Choose only one of `--network-manager`, `--windows-wifi` and `--snapshot`.

The following commands use local files or the interactive protocol.

```sh
python -m proxy_workbench.trusted_networks init  --policy trusted.json
python -m proxy_workbench.trusted_networks trust --policy trusted.json --snapshot home.json \
    --label home [--vpn blocked_only] [--profile ID] --confirm-change
python -m proxy_workbench.trusted_networks show  --policy trusted.json
python -m proxy_workbench.trusted_networks check --policy trusted.json --snapshot now.json \
    --profile ID --approved ID
python -m proxy_workbench.trusted_networks forget --policy trusted.json --label home --confirm-change
python -m proxy_workbench.trusted_networks interactive --policy trusted.json [--mode operator] --approved ID
```

`check` fills in an omitted `seq` and `observed_at` with the current time.
This states that the file describes the network now. Its mode comes from the
snapshot `type`.

`interactive` reads one command per line and prints one JSON line with
`input` (`data` or `command`), `mode`, `outcome` and `reason`. Data enters
only through `event <json>`. A bare JSON line is rejected with
`data_requires_event`. Policy changes (`trust`, `forget`, `approve`) are not
available there. The commands are `enable <profile>`, `disable`, `sleep`,
`wake`, `status`, `journal`, `help` and `quit`.

The default `sample` mode accepts only `type: sample` events and uses a
virtual clock that starts at 0. `advance <s>` moves both clocks. `jump <s>`
moves only the wall clock: a positive value simulates sleep and a negative
value a rollback. In sample mode every request is denied with `sample_mode`,
and `would` shows the operator-mode outcome. Operator mode uses the real
clocks, accepts only `type: snapshot` and rejects `advance` and `jump`.

Exit codes: 0 means the command ran, so read the JSON for the decision. 2
means invalid arguments. 3 means an invalid, unreadable or refused input.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
