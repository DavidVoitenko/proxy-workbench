# Let a phone review its own subscription

The owner may give one activated device up to **five minutes** to view
its subscription expiry and measured gateway usage. The owner can separately
allow country selection, early revocation, pausing and resuming, or
stopping and starting one limited personal port.
All permissions are off by default. This feature reuses the existing HTTPS
sharing listener. It never opens an external listener, enables LAN sharing,
starts a tunnel or grants access to the desktop.

## On the owner's computer

1. Follow [Invite one device](../vpn/vpn-share-tls.md#invite-one-device). Keep
   Workbench open. The recipient must already have activated the HTTPS
   invitation from the intended phone. Local subscriptions, pending
   invitations and connectivity checks do not qualify.
2. In **Sources**, open **Phone access to one subscription**. Select
   **Refresh devices**. Match the last eight characters of the device
   code and its expiry against the subscription list in VPN setup.
3. Choose **Allow viewing only**, **Allow choosing a country**,
   **Allow viewing and early revocation**, **Allow pausing this device port**
   or **Allow stopping and starting this device port**. Review the
   selected device and confirm one permission. To change roles, withdraw
   the previous permission first.
4. Show the private QR directly to that phone. Do not send a screenshot
   or publish the code. The QR works once. The permission ends at the
   earlier of five minutes after issuance and the original grant expiry.
   Refreshing the phone page does not extend it.

To cancel the phone permission without ending the subscription, refresh
the list, choose **Withdraw phone permission** for that device and confirm.
This invalidates both an unused QR and a previously opened permission.
Hiding the QR only removes the displayed copy. If the QR is lost, cancel
the permission before issuing another. The desktop can still revoke the
subscription itself in VPN setup.

## Choose a country

1. On the computer, use an [activated, refreshable HTTPS subscription](../vpn/vpn-subscription.md#refresh-an-activated-device)
   in sing-box, Clash or Base64 format. Keep at least two countries in
   this device’s current selection. Each offered country requires a recent
   successful HTTPS check with [matching local country indexes](../vpn/vpn-personal.md#selection-by-observed-exit-country).
   Profiles with fixed site-to-country assignments cannot use this option.
2. In **Phone access to one subscription**, refresh devices. Check the
   device, current selection and available country codes. Choose **Allow
   choosing a country** and confirm. This also permits viewing expiry and
   usage. It grants no pause or revocation controls.
3. On the phone, scan the one-time QR, select **View my access**, review
   the current choice, tap a country and confirm. To undo, select
   **Owner’s selection** and confirm.
4. Refresh the existing remote subscription in the VPN app. Reconnect if
   your app requires it. Changing a choice does not modify a downloaded
   file, switch a running gateway or prove where the next connection exits.

The filter uses only members of the owner’s current selection for that
URL. The original maximum number of exits, ranking within the chosen
country, update interval, site rules, expiry and credential settings
still apply. Expiry or withdrawal of the phone permission leaves the
choice in place. The owner can issue a new QR to restore the previous
selection or save a different composition in **Device subscription updates**.

A change to the owner’s selection or country evidence can invalidate
an open page. Withdraw its permission, review the new options and issue
a fresh QR. If a selected exit loses its country confirmation, Workbench
withholds that profile. Check the original accesses in **My proxies**
before retrying. Workbench never substitutes a different country.

## Pause one limited personal port

1. On the computer, issue an HTTPS invitation for one checked personal
   access with a hard traffic allowance. After activation, select that
   device's grant when starting the [metered personal gateway](../gateway/listener-usage.md).
   Dedicate this port to the device. All software using this particular
   loopback port shares the effect of a pause.
2. Refresh the phone controls and choose **Allow pausing this device port**.
   The choice appears only for the matching live, limited listener. It
   includes usage viewing and excludes subscription revocation.
3. On the phone, scan the one-time QR, open the status page and confirm
   **Pause my device port**. Workbench cancels active transfers and pending
   handshakes and rejects new clients. It keeps the socket reserved and
   the original metering session open.
4. To continue, confirm **Resume my device port**. The listener rechecks
   the grant, vault identity, open metering session, allowed hours and
   remaining allowance. Existing destination rules, filters, provider limits,
   counters and deadlines still apply. The clock keeps running during a pause.
   Applications must reconnect after a successful resume.

The pause survives withdrawal or expiry of the phone's permission. On the
computer, refresh the device list and select **Resume this port locally**
to resume a still-eligible session. If the owner no longer wants phone
control, withdraw it before resuming. Stopping or replacing the listener
invalidates the permission. Neither device can use the resume command to
start a new listener, restore a revoked grant or replenish an allowance.

Only traffic through that one port is affected. Other ports, standalone
client profiles, subscription downloads and desktop settings are unchanged.

## Stop and start one limited personal port

1. Set up a dedicated [metered personal gateway](../gateway/listener-usage.md) as
   described under [Pause one limited personal port](#pause-one-limited-personal-port).
   Keep the private gateway session open. Withdraw any earlier phone
   permission for this device. If the port is paused, resume it locally.
2. On the computer, open **Phone access to one subscription**, refresh
   devices and check the device code and expiry. Choose **Allow stopping
   and starting this device port** and confirm. This permission includes
   viewing usage. It grants no pause, country or revocation controls.
3. On the phone, scan the one-time QR and select **View my access**.
   Check whether the device port is listening or stopped. **Refresh usage**
   also refreshes this status and the remaining bytes for this session.
   A listening port can still be subject to a traffic limit or destination
   restriction. The status does not test the upstream connection.
4. Confirm **Stop my device port** to disconnect clients and stop TCP
   listening. Workbench keeps the same loopback port number reserved
   without accepting connections. The metering session stays open and
   the time limit continues to run.
5. Confirm **Start my device port** to listen on the same port again.
   Workbench checks the grant, vault, hours, session and remaining limits.
   All existing destination rules, filters, counters and provider limits
   stay in force. Reconnect any applications that used this port.

The port stays stopped when the phone permission expires or is withdrawn.
On the computer, refresh devices and use **Start this port locally** if
still eligible. Withdraw the permission first to prevent further phone
actions. You can also authorize a fresh QR for the stopped port.

**Stop private gateway** in **My proxies** ends the entire session and
invalidates its phone controls. No phone permission can reopen a closed
session or switch to a replacement. If Workbench cannot reserve the
same port or confirm the result, check the device on the computer before
reconnecting. End an unusable session in **My proxies** to settle usage.

## On the phone

Use the same phone and private network address as for the original
activation. Verify the sender and stop at any certificate warning. Scan
the QR and select **View my access**. Use **Refresh usage** inside the
page to request current counters. Reloading the browser discards the
one-time link. **Clear this page** removes the local view and its temporary
permission from the page.

The expiry refers to the subscription. The shorter permission controls
only access to this page. Traffic represents the device's current
[metered Workbench gateway allowance](../gateway/listener-usage.md), including
reservations for unsettled usage. It does not include traffic through a
downloaded profile used elsewhere. Missing or unreliable counters are
shown as unavailable. The provider may count traffic differently.

If the owner allowed early revocation, select **Revoke my subscription**
and confirm the permanent action. This ends future downloads through
Workbench and invalidates the phone permission. A listener tied to the
grant checks revocation through its usual grant guard. Remove saved
profiles and copies yourself. Revocation cannot erase downloaded
credentials. Ask the owner to rotate exposed credentials if necessary.
If the response is interrupted, confirm the result with the owner before
requesting a replacement invitation.

## Security boundaries

- The authenticated desktop selects the grant. The phone cannot supply
  an account ID, change the scope, renew a grant, list devices, download
  a profile through these controls or execute a command.
- The phone uses the private HTTPS origin and the configured allowed
  client range. Workbench keeps an in-memory keyed tag of the activation
  address for each shared grant. A matching address is an additional
  restriction, not proof of hardware identity. Devices behind the same
  address can share that restriction. Keep the QR private.
- The page removes the QR fragment immediately. It sends its ticket only
  after a user action, via a same-origin POST. Each successful read replaces
  the previous proof. Proofs stay in page memory. The server stores only
  their digests and rejects replay, mismatched origins and stale grants.
- No permission survives listener shutdown. A new address, app restart,
  sleep or vault lock may require a new HTTPS invitation. Withdrawing
  permission stops further reads but cannot recall information already
  displayed on the phone.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
