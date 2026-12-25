# Personal access expiry reminders

Open **Sources → Access expiry reminders → Review reminders**. The banner
above the current page shows only the count of entries due for review.
Choose **Review reminders** there to go directly to the same panel.
All reminders stay inside Workbench. No provider, payment service, browser
notification service, email account or webhook is contacted.

## Choose when to be reminded

1. Set **Days including today** to a value from 1 through 366. The Desktop
   default is 4, so a warning starts three calendar days before expiry.
   Existing preferences keep their saved value. A value of 1 shows today's
   deadlines. The panel also includes
   entries that expired up to seven days ago so a missed deadline stays
   visible when you return.
2. Select **Show a reminder banner** and choose **Save settings**. The
   banner is on by default. Turning it off leaves manual review available.
3. Choose **Refresh** to refresh the list on demand. While the app is visible,
   the banner also refreshes on changes to personal records or vault state,
   at the next UTC day boundary and at least every 15 minutes. A focused
   control keeps its current list until you refresh or leave it.

Dates are calendar dates in UTC. The panel uses the saved **Paid through**
date. Missing and malformed dates produce no individual reminder. Pending
deletions and mismatched access revisions are excluded. Review a provider's
own billing terms before paying or cancelling. An expiry date is separate
from the [purchase report's evidence about connection quality](purchase-history.md#before-renewal).

## Review an entry

**Due for review** lists the earliest dates first. The number beside a store
is the position in this reminder list. Use **Open entry** to select and
focus the exact record in **My proxies**, even when two logins share an
address. The link rechecks the storage, entry ID, access revision and date.
If the record changed, refresh instead of relying on its old position.

- **Edit expiry date** opens the normal details editor at the date field.
  Confirm the new date with the provider independently and choose
  **Save changes**. This only records the date. If the access is in use,
  finish the current check or stop its private gateway before editing.
- **Snooze** postpones a reminder by 1, 3 or 7 UTC days. For an upcoming
  deadline, it returns no later than the expiry date. On or after expiry,
  the snooze ends by the last day of the seven-day overdue window. The
  **Snoozed** view shows the actual return date.
- **Mark this date handled** moves the warning to **Handled** for this
  access and expiry date. A new date has its own reminder when it enters
  the configured window. Password rotation alone does not reset a handled
  billing date.
- **Show again** removes a snooze or handled mark immediately. If a date
  is outside the configured window, widen the window to review it.

For example, with the default four-date window, an access expiring on May 12
appears on May 9. A seven-day snooze on May 10 brings the reminder back on
May 12. Changing the saved date to June 12 makes it eligible again on June 9.

## Storage and privacy

Open session and file stores take part. A locked encrypted file stays
locked. An existing system index can be opened read-only for a reminder
without requesting a vault password. The panel never fetches credentials.
The existing **My proxies** interface shows the selected entry's ordinary
metadata only when the owner opens it.

The workspace's private `renewal-panel.json` stores the banner preference,
window length and bounded reminder marks for persistent stores. Each mark
uses a digest of the storage type, opaque record ID and paid-through date.
It records the disposition and a UTC day for snooze or cleanup. This file
is outside the encrypted vault and can reveal reminder activity. It
contains no raw entry ID, proxy address, provider, note or credential.
Session-only marks stay in memory. An invalid settings file is not silently
replaced. Keep the data directory private.

## Local desktop interface

The authenticated owner sends JSON to `POST /api/renewal-panel`. Each
action accepts only its own fields. Pages contain at most 50 records.

| Action | Body |
| --- | --- |
| Read banner count and settings | `{"action":"status"}` |
| Read a reminder page | `{"action":"list","view":"active","offset":0}` |
| Set the reminder window and banner | `{"action":"settings","days":7,"enabled":true}` |
| Open one record | `{"action":"open","key":"<current reminder key>"}` |
| Snooze for one day | `{"action":"snooze","key":"<current reminder key>","days":1}` |
| Mark a date handled | `{"action":"dismiss","key":"<current reminder key>"}` |
| Undo a snooze or handled mark | `{"action":"restore","key":"<current reminder key>"}` |

The other page views are `snoozed` and `hidden`. Only `open` returns the
record identifier for navigation. Use a fresh page after a date, revision,
disposition or UTC day changes. The owner endpoint never changes the
subscription or modifies the underlying access.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
