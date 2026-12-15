# Local subscriptions after sleep or a network change

With [VPN preview](vpn-preview.ru.md) enabled, a desktop sleep, wake or network
change ends all current [local device subscriptions](vpn-subscription.md).
Locking the file vault from the interface also ends them, including links
made from in-memory entries. The listener closes. A client cannot reuse its
old link after wake or unlock.

To resume, wait for wake, unlock the vault if needed, and refresh the VPN
panel. Select the entries again, confirm trust, and create a new subscription.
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

## Events and limits

The desktop host uses its existing platform observer. The initial native
network report establishes a baseline. Later reported changes revoke links
even when the rotating gateway is off. A wake without an earlier sleep event
also revokes links. A network change or vault lock during sleep cannot
resume delivery.

Coverage depends on which notifications the host receives. The macOS tray
helper forwards native events. Polling can detect address changes and large
clock gaps, but clocks that include sleep may show no gap. A standalone web
interface without the desktop observer cannot provide the same power
notifications. No system tunnel, route, DNS, firewall or
[trusted-network policy](trusted-networks.md) is changed. A trusted network
never grants automatic approval.

## Preview API

The authenticated `status` action at `/api/personal/vpn-preview` includes
`delivery.reason`, `delivery.sleeping` and `delivery.revision`. The reason
records the last interruption (`sleep`, `wake`, `network` or `vault-lock`).
The reason and revision are null before the first event.

After an event, send the revision shown with the reviewed selection as
`delivery_revision` on `issue`, `renew`, `export`, `check` and `readiness`.
Each action still needs `confirm: true` and its normal checks. An obsolete
or missing revision, or an attempt during sleep, returns `preview_expired`.
Refresh the panel and ask for confirmation again. Never retry a previous
decision with a new revision. Revocation needs no revision.
