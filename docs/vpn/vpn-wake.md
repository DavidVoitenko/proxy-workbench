# Local subscriptions after sleep or a network change

With [VPN preview](../development/vpn-preview.ru.md) enabled, a desktop sleep, wake or network
change ends all current [local device subscriptions](vpn-subscription.md).
Locking the file vault from the interface also ends them, including links
made from in-memory entries. The listener closes. A client cannot reuse its
old link after wake or unlock.

If you separately enabled [automatic return for a personal gateway](../gateway/trusted-networks.md#returning-after-sleep-or-a-lost-route),
Desktop can resume that same metered port after a fresh network check.
Even a short sleep pauses the restricted port. This permission lasts only
for the approved session and networks. It cannot issue replacement links,
start a system tunnel or clear a Wi-Fi sign-in requirement.

On Mac, leave Desktop and its menu bar helper running. With **Watch Wi-Fi
on Mac** enabled, Desktop rereads the current association after wake or a
network change even if the browser is closed. After checking access and
completing any sign-in, open **Trusted networks** and confirm **I am online
without a sign-in page** again. The same port can resume only on an approved
return connection, with its remaining time and traffic allowance. If you
use the [snapshot watcher](../gateway/trusted-networks.md#optional-snapshot-watcher)
instead, it can supply the fresh confirmation without a tab. It needs a
higher sequence number and a new observation taken after the interruption.

On Windows, enable **Watch Wi-Fi on Windows** in **Trusted networks**.
After you separately allow automatic return, you can close the browser.
Desktop waits for Windows to report full internet access and an available
route. It rereads both the current Wi-Fi connection and the system
connectivity hint before allowing the same port to resume. The selected
network, access point, interface and gateways must still match. Desktop
checks the original grant and remaining allowance again. **Stop observing**
ends automatic readings and roaming monitoring.

If you or Windows reported a sign-in page, the port stays paused even
after a full-access report or another sleep. Complete sign-in, wait for
full access and confirm **I am online without a sign-in page** on the
approved connection. Also confirm again after observing an unexpected
access point or route. An unknown or missing hint cannot authorize
automatic return. The Windows hint applies only to the existing port.
It cannot confirm connectivity for a schedule, subscription or new port.

On Linux, leave Desktop and the NetworkManager watcher running. You can
close the browser. Complete any Wi-Fi sign-in yourself. With **Allow
automatic return** already confirmed, you do not need to approve the port
again after sign-in. Desktop waits for full access, a local route and a
fresh match to a selected return network. An unfamiliar access point or a
portal on either default IP family keeps the port paused. Applications can
reconnect to the same port with the remaining allowance. If the network
changes during a grant check, Desktop discards that approval and checks again.

To replace a subscription, wait for wake, unlock the vault if needed and open **Sources →
VPN setup**. Leave the panel visible. It checks Desktop's local network
state every 2.5 seconds and checks sooner when the browser reports a change
or the tab becomes visible again. After network recovery or Wi-Fi sign-in,
the panel tells you when the network no longer blocks review. A new
interruption clears the old link and selection. You can also use **Refresh**.

If a [trusted networks](../gateway/trusted-networks.md) observer is attached, it needs
a fresh observation after wake. On Mac and Windows, confirm internet access
in **Trusted networks** after completing Wi-Fi sign-in. A browser online
event alone cannot clear a login requirement. The panel sends no external
probe and cannot establish whether a proxy works.

On supported Windows and Linux systems, **VPN setup** also reports a
required sign-in or limited access when there are no interrupted subscriptions.
For a sign-in prompt, use the system network menu. For limited access,
check the connection or switch networks. Desktop never opens a sign-in
page or sends network details. Wait for Windows or NetworkManager to
confirm full internet access. If you have no interrupted setup, select
your entries and confirm a new subscription.

Choose **Review interrupted subscriptions**. Check any missing or
unavailable entries, select only those you trust, confirm and choose
**Create replacement link**. A replacement keeps the original format
and cannot increase the previously approved duration or add credentials
to a profile issued without them. The original owner must explicitly
approve readable credentials again. **Forget this setup** removes the
interrupted description without deleting the personal entries.
Replace the link in your local client. Previously downloaded files and
credentials stay on the client. A response already being sent can finish
before the listener closes.

The same rule applies across all open windows. Once the host signals a
change, the subscription server refuses requests even if another window is
still creating a link and the listener has yet to close. The server checks
again after preparing the profile. If interrupted before the final check,
it returns an empty HTTP 404 and records no completed delivery. A stale
issue request in one window cannot invalidate a new subscription
confirmed in another after the transition.

The [installed Linux tunnel](../development/vpn-linux-tun.md#recover-after-a-network-change)
has a separate administrator option for bounded recovery. It never
reissues local subscription links and cannot sign in to a Wi-Fi portal.

With recovery enabled, the supervisor also reads the kernel's successful
suspend count from `/sys/power/suspend_stats/success` when available. This
lets it detect a return from suspend-to-idle even when the network stays
the same and both clocks advance during sleep. If the count is unavailable,
it still checks the clock difference and the uplink. A sleep without a
change in either could then go unnoticed.

On detecting a wake, the supervisor stops the previous core, keeps the
guard active and waits for two matching network readings. The existing
three-attempt and 120-second limits still apply. To update an older
installation, have the administrator regenerate, review and install the
complete service set, including the updated checksums.

## Events and limits

Desktop monitors the network while the app runs, even with the browser
closed and the rotating gateway off. Every five seconds it checks which
local addresses the system would use for IPv4 and IPv6. This sends no
packets. If both routes disappear, Desktop revokes active links and
reports `network_offline` for recovery. Returning to the same address still
requires a new review. A local route alone cannot clear an offline or
connection-required report from the system. Neither signal proves
internet access.

The macOS menu bar helper reports system sleep and wake, including short
sleeps. Turning off the display alone leaves delivery unchanged. A wake
without an earlier sleep event also revokes links. A network change or
vault lock during sleep cannot resume delivery.

- The first NWPath report establishes a baseline. Later changes revoke
  links, including a switch between Wi-Fi and Ethernet with the same local
  address. Desktop checks local routes on wake and on a positive path
  report. Neither proves that a Wi-Fi sign-in page has cleared. An
  unrecognized path report blocks recovery until a valid report arrives.
- CoreWLAN can report a change of network, access point, Wi-Fi power or
  link even when the interface and address stay the same. Each such event
  interrupts delivery, as does a reported loss of the CoreWLAN connection.
  These events can include a secondary Wi-Fi adapter. The helper sends only
  a change signal. Reading the current Wi-Fi identity still requires your
  separate consent. A reading started before the change cannot approve a return.
- If a notification is unavailable, the other notifications and periodic
  checks continue. These cases were tested with simulated Mac events and
  loopback clients. Physical sleep and Wi-Fi roaming remain unverified.

On Windows, Desktop listens for [system sleep and resume](https://learn.microsoft.com/en-us/windows/win32/api/powerbase/nf-powerbase-powerregistersuspendresumenotification)
without a tray or browser. A short sleep or an automatic wake without a
recorded sleep ends delivery. A second notification that the user is
present does not invalidate a new review. Turning off the screen alone
has no effect.

Windows also reports IPv4 and IPv6 [route](https://learn.microsoft.com/en-us/windows/win32/api/netioapi/nf-netioapi-notifyroutechange2)
and [interface](https://learn.microsoft.com/en-us/windows/win32/api/netioapi/nf-netioapi-notifyipinterfacechange)
changes. Even the first change ends delivery if the local addresses stay
the same. Desktop groups bursts into at most four reports per second.
Changes to a secondary route or adapter can also require a new review.
Desktop does not read Wi-Fi names or save interface identifiers for these
events.

When Native Wi-Fi is available, Desktop also listens for connection,
disconnection and adapter changes. After an opted-in Windows Wi-Fi watcher
successfully reads the current connection, Desktop requests roaming
notifications too. A switch reported by either source interrupts delivery
even when the IP address and interface stay the same. A change on a secondary
adapter can also interrupt delivery. Desktop reads only the notification
source and event code. Scans and signal strength changes have no effect.
A change during a Wi-Fi reading invalidates the reading even if the device
has already returned to the original access point.

If Windows denies roaming notifications, connection events and the opted-in
watcher's regular readings continue. A brief roam between readings can then
go unnoticed. If another Windows notification is unavailable, the remaining
notifications and five-second checks continue. Tests used simulated Windows
notifications and loopback clients. Physical sleep and Wi-Fi roaming on
Windows remain unverified.

On Windows 10 version 2004 and later, Desktop reads the system's
[aggregate connectivity hint](https://learn.microsoft.com/en-us/windows/win32/api/netioapi/nf-netioapi-getnetworkconnectivityhint)
at startup, on wake and on route, interface or Wi-Fi changes. It also listens for
[connectivity notifications](https://learn.microsoft.com/en-us/windows/win32/api/netioapi/nf-netioapi-notifynetworkconnectivityhintchange)
and rereads the hint every five seconds, even if registration fails. These
are local API calls. Desktop sends no test requests and reads no network
names. Windows can perform its own connectivity checks independently.

- Only the system's [constrained internet hint](https://learn.microsoft.com/en-us/windows/win32/api/nldef/ne-nldef-nl_network_connectivity_level_hint)
  triggers a sign-in prompt. Local access alone means limited connectivity.
  The hint cannot identify Wi-Fi or detect every portal.
- Missing, hidden, unknown or unrecognized connectivity levels and read
  errors pause delivery with `network_unsettled`. A restriction revokes
  current links even if a full-access notification follows immediately.
- The first full-access hint at wake or a Wi-Fi change may describe the
  previous connection. Desktop keeps the pause in place until it reads
  full access again after another connectivity notification or the next
  five-second check. A route change alone cannot shorten this wait.
- A new restriction, Wi-Fi change, power event or route notification
  invalidates the port's previous connectivity check as soon as the
  callback arrives. An unfinished grant check cannot reuse that reading.
  The network trust API reports `port.native_return` when Windows supplies
  a current check for this port. The separate network tracker can still
  report `captive_unknown` until you confirm access yourself.
- New and replacement links, invitations and renewals require a fresh
  full-access reading and an available local route. A wake or browser
  event alone cannot lift a pause. Review and consent are still required.
- Older systems without the hint API retain route and interface monitoring.
  A short interruption between reads can be missed if notifications are
  unavailable. Portal handling was tested with simulated Windows APIs
  and a loopback server, without a physical Windows network.

On Linux, Desktop also listens on the local system D-Bus when its Python
runtime has PyGObject with Gio and GLib. This works without the tray or a
browser. It uses whichever services are already running and starts neither.

- logind reports sleep and wake through `PrepareForSleep`, including sleeps
  shorter than the polling interval. The screen turning off alone has no
  effect.
- NetworkManager supplies its current primary connection and cached
  connectivity. A change to the primary connection, its devices, state,
  default routes or IP configuration interrupts delivery even if the local
  addresses stay the same. Switching Wi-Fi access points also interrupts
  delivery, including on a secondary wireless adapter. Desktop groups
  recovery reports during bursts but pauses immediately on another change.
  It checks the current local route on wake and on a positive system report.
  Desktop does not request a connectivity check or save device identifiers.
- A change in IPv4 or IPv6 connectivity on a device also interrupts
  delivery, even when the overall status stays the same. This can include
  a secondary adapter. Only the opted-in NetworkManager watcher identifies
  the primary network and checks each default IP family for port return.
- If the full-access notification was missed during sleep, Desktop can
  recover while waiting for full access. It rereads three cached properties
  on the local bus at most once every five seconds while awake. Connectivity
  checking must be enabled, the primary connection must still match and
  NetworkManager must report full access. A new power or network event
  invalidates an unfinished read. No request goes to the sign-in page.
- After a portal or limited-access report, Desktop blocks new and replacement
  links, invitations and renewals until it receives full connectivity on a
  valid primary connection. An unknown result, a local address, waking up
  or a browser online event cannot end the pause. A system with connectivity
  checks disabled from startup can still issue links if it has never
  reported a portal or limited access during this run. Once NetworkManager
  has reported full access, an unknown result or disabled checks pause
  delivery until the next valid full reading. Full access never restores
  an old link or supplies consent.
- If Desktop loses contact with a service it was monitoring, including
  through a bus disconnect, it immediately revokes current links and blocks
  recovery with `network_offline` (or `network_unsettled` if waiting for
  full access). Desktop retries a disconnected bus every five seconds.
  Recovery needs the missing services back and no other blockers.
  You still need to review and approve a new link.

If the bindings, bus or a service are unavailable at launch, the clock and
address checks continue. Linux tests cover simulated services, a local
subscription server and a real guest suspend described below.

Coverage depends on which notifications the host receives. Without a native
notification, polling can miss an outage between samples or a switch that
keeps the same addresses. It detects large clock gaps, but clocks that
include sleep may show no gap. A standalone web
interface without the desktop observer cannot provide the same power
notifications. No system tunnel, route, DNS, firewall or
[trusted-network policy](../gateway/trusted-networks.md) is changed. A trusted network
never grants automatic approval.

When an attached tracker receives observations through `Preview.observe_network`,
the first snapshot establishes the baseline. A subsequent change of network
identity or tracker state interrupts local delivery and invalidates pending
confirmations, even when both networks are online. A repeated snapshot of
the same network and state or an ignored old event does not rotate the
revision. The recovery report omits the tracker's private reference and label.

In a separate Linux ARM64 guest without an external adapter, two virtual
Ethernet profiles were switched and restored through NetworkManager. With
the address poll interval set to 90 seconds, the system bus delivered
each change and the Desktop HTTP endpoint reported a new delivery revision.
This test did not exercise physical sleep or a radio network.

In a second isolated Linux ARM64 guest, logind suspended the guest to idle
for about six seconds. Its RTC woke it. Desktop received both
`PrepareForSleep` signals over the system bus, changed the delivery revision
and cleared the sleep indicator. The original NetworkManager Ethernet
profile and activation stayed in place. The installed supervisor replaced
the TUN under the same guard without a second start request. During the
pause, nftables dropped direct TCP and UDP probes over IPv4 and IPv6.
Packet capture on the virtual uplink showed no direct application traffic.
An IPv4 TCP echo through the approved local HTTPS proxy succeeded both
before sleep and after recovery. Physical laptop sleep and Wi-Fi roaming
remain unverified.

## Preview API

The authenticated `status` action at `/api/personal/vpn-preview` includes
`delivery.reason`, `delivery.sleeping` and `delivery.revision`. The reason
records the last interruption (`sleep`, `wake`, `network` or `vault-lock`).
The reason and revision are null before the first event.

The **`wake-status`** action accepts only the action name. It returns
`delivery` and `network_blockers`. The latter also appears in `status` when
there are interrupted subscriptions or a Windows or Linux connectivity pause.
During that pause, `delivery.network_state` reports `captive_portal`,
`network_limited` or `network_unsettled`. A confirmed issue request with
the current revision returns that same code until the pause ends.
Check `delivery.sleeping` separately.
An empty list means no network blocker was reported. Entries, vaults and
grants still require review. The visible panel coalesces repeated browser
signals and checks one response at a time. Hidden or closed panels stop
polling. These reads never request a review or replace a confirmation
from another window.

After an event, send the revision shown with the reviewed selection as
`delivery_revision` on `issue`, `renew`, `export`, `check` and `readiness`.
Each action still needs `confirm: true` and its normal checks. An obsolete
or missing revision, or an attempt during sleep, returns `preview_expired`.
Refresh the panel and ask for confirmation again. Never retry a previous
decision with a new revision. Revocation needs no revision.

## Recovering an interrupted setup after wake

When sleep, wake, a network change or a vault lock closes an active local
subscription, the preview keeps only an in-memory, secret-free description of
the interrupted setup (`entry_id`, truncated grant label, device name,
selected `(id, revision, storage)` keys, format, duration, credential flag,
interruption reason, expiry and non-secret owner/access proofs). It never
stores or returns passwords, proxy URLs, old tokens, old subscription links,
or network identifiers.

Use the recovery actions on `/api/personal/vpn-preview`:

1. **`restore-status`** (read-only): re-checks sleep state, host network
   connectivity and any attached `NetworkTracker`, vault lock state, owner
   identity, personal access eligibility (existence, revision, check age,
   quarantine, denylist, rotation), grant-store limits/clock state, and
   format compatibility. Each resumable entry receives a fresh single-use
   `restore_revision` token and lists any `missing` entries or `blockers`.
   A new review replaces the previous confirmation for each reviewed entry.
   The Desktop panel includes its `delivery_revision` on this action so a
   delayed request from before an interruption cannot replace a newer review.
   This field is optional for older clients.
   Only entries in this review's `resumable_selection` can be confirmed.
   If a missing entry has since become available, request a new review
   before adding it. Expanding the selection consumes the confirmation
   and returns `selection_changed` for a previously unavailable entry.
2. **`restore-issue`**: requires `entry_id`, `delivery_revision`, the
   single-use `restore_revision`, an explicitly confirmed `selection` subset,
   `format`, `minutes`, `confirm: true`, and `confirm_credentials: true`
   whenever `include_credentials` is `true`. Issues a **brand-new** local
   loopback subscription (`reused_token: false`) and never revives the old
   token or URL. `can_enable_tunnel`, `tunnel`, `routes_changed` and
   `auto_activated` remain `false`.
3. **`restore-discard`**: requires `confirm: true` (and optional `entry_id`)
   to clear saved recovery descriptions, including while asleep.

Recovery is refused on sleep, network loss (`network_offline`,
`captive_portal`, `network_limited`, `network_unsettled`), locked vault (`vault_locked`),
owner or vault swap (`owner_changed`), expired record (`record_expired`),
clock rollback (`clock_rollback`), changed accesses (`selection_changed`),
stale or reused confirmation (`confirmation_stale`), or a new lifecycle event
arriving mid-publication (`preview_expired`).
