# Replace a lost or retired device

Use **Sources → Replace a lost or retired device** with VPN preview enabled
and [private HTTPS invitations](../vpn/vpn-share-tls.md) configured. This action
replaces one active subscription served by the current Desktop session.
Recovery of an expired or previously revoked link is intentionally excluded.

1. Stop the selected device's personal port and let Workbench settle its
   traffic. Keep the original account and vault available.
2. Select the subscription by the last eight characters of its grant ID,
   format and expiry. Compare these with **VPN setup**. Choose **Review
   replacement**.
3. Review the retained accesses, destination and country restrictions,
   absolute expiry, time allowance and traffic remaining. If you accept
   the terms, check the approval box and select **Revoke and issue
   invitation**. Confirm the selected device within two minutes.
4. On the new device, use the displayed invitation once. Only share it
   privately with the intended recipient. It expires after at most ten
   minutes and never outlives the replacement grant. If it expires unused,
   the old link remains revoked. Review the current devices before issuing
   another invitation.

Revocation prevents future downloads from Workbench. **A profile already
imported onto the lost device can still work independently.** Revoke access
at the provider and rotate exposed login details when necessary. Workbench
cannot erase an imported file, recall a completed download, or prevent
direct traffic outside its [dedicated personal port](../gateway/listener-usage.md).

## What transfers

The new device receives a fresh grant ID and subscription token. The owner
sees only the one-time invitation. The selected account revisions, vault
identities, profile format, approved destination rules and any exact country
assignments are revalidated. The replacement ends no later than the previous
grant or its device policy, whichever expires first. The operation never
adds credentials, access to another account, or phone-control permissions.
Private device labels are not copied.

| Existing restriction | Replacement |
| --- | --- |
| Finite measured byte allowance | Unused bytes from the current accounting period become a single total balance. It does not refill at the next day or month. |
| Unlimited measured allowance | The measured policy keeps its original expiry without adding a byte cap. |
| No measured device policy | No device allowance is created. Existing per-login and provider limits still apply. |
| Personal port schedule | The same time zone, opening weekdays and hours. Time already charged in the current window reduces the transferable cap, rounded down to whole minutes. This stricter cap also applies in later windows. |
| Destination or country rules | The same reviewed rules and assignments, with fresh eligibility checks. |

The old grant and any old device policy are revoked in one transaction
with creation of their replacements. Old usage records remain on the
original grant. Only the unused allowance moves. The sole invitation can
be redeemed only after the transaction commits. A preparation failure
rolls the changes back. Once committed, a later delivery error cannot
reactivate the previous token. If Desktop loses the response, check the
active subscriptions before repeating the operation.

## Refusals

An unclaimed invitation, a profile issued with credential sharing enabled,
an open or unfinished session, unverified counters, a period overlap,
unsupported accounting sources, an exhausted allowance or a changed access
can all prevent replacement. The grant and accounting files must be on the
same local filesystem and use SQLite disk rollback journals. Workbench
does not change journal modes to force a transfer. If it cannot establish
the original restrictions, it refuses the replacement. Use the existing
owner revocation control separately when a lost link needs immediate
revocation.

## Desktop requests

Use the authenticated local `POST /api/device-replacement` route. The
subscription and invitation listeners do not expose this operation.

| Action | Required fields in addition to `action` |
| --- | --- |
| `status` | None. Returns readiness and active subscription IDs, formats and expiries. |
| `preview` | `id`. Returns the reviewed terms and a short-lived `review` value. |
| `apply` | The same `id`, the one-time `review`, `confirm: true` and `confirm_share: true`. |

An error response contains only `ok: false` and a fixed `code`. Do not log
request bodies, review values or the successful response containing the
invitation. A changed grant, access revision, budget or delivery context
requires fresh review.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
