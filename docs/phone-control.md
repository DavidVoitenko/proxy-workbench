# Let a phone review its own subscription

The owner may give one activated device up to **five minutes** to view
its subscription expiry and measured gateway usage. A separate choice
also lets that device permanently revoke its own subscription. Both
permissions are off by default. This feature reuses the existing HTTPS
sharing listener. It never opens a listener, enables LAN sharing, starts
a tunnel or grants access to the desktop.

## On the owner's computer

1. Follow [Invite one device](vpn-share-tls.md#invite-one-device). Keep
   Workbench open. The recipient must already have activated the HTTPS
   invitation from the intended phone. Local subscriptions, pending
   invitations and connectivity checks do not qualify.
2. In **Sources**, open **Phone access to one subscription**. Select
   **Refresh devices**. Match the last eight characters of the device
   code and its expiry against the subscription list in VPN setup.
3. Choose **Allow viewing only** unless the recipient should be able to
   end this subscription. To permit early revocation, choose **Allow
   viewing and early revocation** instead. Review the selected device
   and confirm the permission.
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

## On the phone

Use the same phone and private network address as for the original
activation. Verify the sender and stop at any certificate warning. Scan
the QR and select **View my access**. Use **Refresh usage** inside the
page to request current counters. Reloading the browser discards the
one-time link. **Clear this page** removes the local view and its temporary
permission from the page.

The expiry refers to the subscription. The shorter permission controls
only access to this page. Traffic represents the device's current
[metered Workbench gateway allowance](listener-usage.md), including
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
