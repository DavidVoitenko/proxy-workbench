# Review static provider entries for replacement

Use this offline review before deciding whether to contact a provider.
Choose the system store or [review a copy of your encrypted file](#review-an-encrypted-copy)
in the CLI. The offline planner never looks up proxy or provider credentials,
performs a check, submits a request, purchases anything, changes
provider settings or selects a new address. A manual decision updates only the
local decision history. Estimates, balance checks, submissions, job searches
and online status checks contact Webshare. Only **Replace this IP permanently** in the
[Desktop queue](#work-through-a-webshare-queue-in-desktop) or
[`--webshare-submit` in the CLI](#submit-one-included-webshare-replacement)
can replace an address.

## Review an encrypted copy

For example, to check which of your fixed proxies have enough saved evidence
for manual review, put two files in a private local folder.

1. Prepare [`review.json`](#prepare-a-private-policy) from the unlocked
   **Encrypted file** list. Select the affected entries and separate control
   proxies from that same file. Use only profiles of services you own.
   For a standalone copy review, count all slots already used for this period
   in `prior_used`, including any spent through the system store. Mark existing
   requests in `already_submitted`. For Webshare you can instead
   [check the copy against System](#check-a-webshare-copy-against-system).
2. Lock the file after the checks finish. Copy the encrypted `personal.pwv`
   from your Workbench data directory into the folder as `review.pwv`.
   Use a regular local copy. Links are rejected.
3. In a terminal in that folder, run

```sh
python -m proxy_workbench provider-replacement --file-copy ./review.pwv --confirm-owner --policy review.json --dry-run
```

`--confirm-owner` authorizes opening your own copy for this review.
Enter the **file passphrase** at the hidden prompt. Keep it out of the
command and JSON. If the terminal cannot hide input, the command stops.
The file format seals the index and credentials together. Workbench
authenticates and decrypts that block in memory, skips the credential
section without parsing it and reads the index in memory only.

Match each `item` to its position in `static`, starting at 1. For example,
if three entries qualify and two slots remain, the first two show
`review` and the third shows `limit_reached`. A `missing_control` result
means the saved checks cannot distinguish this failure from a wider
outage. See the [evidence rules](#run-the-preview) and optional
[ranking](#prepare-a-batch-of-proposals). For stale checks or a revision
conflict, verify the original entries and checks, then update both files.

The private report has `storage=file`, `dry_run=true` and
`provider_changes=0`. It omits addresses, access and profile IDs, service
names and any approval or review revision. It includes counts and times.
No check, order, quota reservation, decision or provider request runs here.
The copy stays unchanged. All decision, queue and online commands below
require a separate system-store review.

### Check a Webshare copy against System

Use this optional offline review only when you have independently confirmed
that both connections use **the same Webshare account and plan** you own
and share one allowance. Workbench stores separate random connection references.
It cannot prove account ownership or verify live billing from these files.
If you are unsure, stop here.

1. Use the ordinary Webshare connection in each store. Check both saved lists
   and their last successful sync times. Both must be within 15 minutes.
   Workbench compares the entire managed list, including unselected entries.
   At least two distinct direct IPs, the Webshare row IDs and the exact
   endpoints must match. Dedicated and other adapters are unsupported.
2. Start with the [private policy](#prepare-a-private-policy) for the encrypted
   copy. Keep the exact UTC dates and limit from the System review. Change
   `schema` to `provider-replacement-file-quota/1` and **replace** `prior_used`
   with `external_used`. Count only usage outside the System log. In
   `already_submitted`, include only those external entries, using their file
   IDs. For example, with one System submission and no external usage, set
   `"external_used": 0` and `"already_submitted": []`. Save as `quota.json`.
   A standalone review rejects this policy to avoid missing the System usage.
3. Lock and copy the encrypted file as above. Close Workbench and other
   writers to the original System directory. Pass that directory to
   `--system-quota`. Confirm ownership and the shared account separately.

```sh
python -m proxy_workbench provider-replacement --file-copy ./review.pwv --confirm-owner \
  --policy quota.json --dry-run --system-quota ./data --confirm-same-account
```

At the hidden prompt, enter the file passphrase. The CLI reads the two
indexes in memory. It never uses the OS vault, contacts Webshare or writes
to either store. Use an intact local `personal.sqlite3` up to 64 MiB with
no links, WAL, shared memory or journal files. Never remove sidecars to
make the check pass.

The report adds `system_quota.submitted` and `system_quota.external_used`.
Their sum is `used`. A limit of two and one logged request with no external
usage leaves one slot. `account_confirmed_by_owner` records your assertion.
Only checks from the copy determine eligibility. A recorded submission
excludes that IP even in later periods. Only current submissions use this
period's slots. Pending, unknown and failed submissions keep their local
reservations. A job and its underlying submission consume one slot together.

`system_quota_unverified` gives no balance or proposals. Check the account,
sync times, full lists, dates and usage. The log needs at least one current
submission, complete account and inventory records for submissions, and
an identifiable address for each external slot. A reconnect, an overlapping
period, a conflicting saved balance or a duplicate request can block the
review. A current `kept` decision has no stored account binding and also
blocks it. If you cannot establish a match, use a separate
[standalone copy policy](#review-an-encrypted-copy) with all usage included
only after verifying your actual allowance independently.

## Review in Desktop

1. Open **Sources → My proxies → Review replacements**. This uses the
   existing private list. Only system-store entries are available. If there
   is no choice, check [Providers](provider-adapters.md) and make sure you
   have saved checks for your service and a separate control proxy.
2. Select your provider. Mark each fixed entry covered by your agreement
   **Static**. Choose **Static · submitted outside this log** for requests
   you made separately and have yet to record here. Pick **Control** for
   independent entries on different IPs. Leave other entries at **Skip**.
   Select only profiles of services you own. The origin and short profile
   ID match the ones in the seven-day history. Note the numbers beside your
   final selection. They identify the profiles in the
   [report after matching](#read-checks-after-matching).
3. Enter the first day and the **excluded** end date of the current UTC
   period, the replacement limit and the number already used outside this
   log. Include the marked external requests in that number. Keep decisions
   already logged here out of both external counts and marks.
4. For Webshare, leave **Minimum TCP refusal span in hours** blank to
   review entries in list order, or [rank the longest series](#rank-webshare-proposals-in-desktop).
   Choose **Review saved checks**. Compare the failure counts and times with
   the [eligibility criteria](#run-the-preview). The remaining allowance
   is the local balance before any proposed decisions. A preview reserves
   no slots. Keeping one entry can move another into the review.
5. On a confirmed row, choose **Keep for this period** to exclude it until
   the period ends. Use **Record an existing request** only after you
   submitted it separately. Confirm the displayed address. Both decisions
   are final. The latter uses one slot and excludes that address permanently.
6. Review the updated list and balance. Choose **Review saved checks** again
   to read the latest decisions. Editing the policy clears the preview.
   If a decision fails or the reply is lost, review again before retrying.
   Reopen the panel after the private list changes.

The form lives only in this panel. Changing provider or closing the panel
clears unsaved choices. A saved Webshare queue and an approved
[offline review schedule](#schedule-offline-reviews-in-desktop) survive a restart.
For past requests open [Request history](#follow-up-in-desktop).
The Desktop and CLI use the same local log and revision checks. Desktop
shows private addresses from **My proxies** so you can identify the rows.
The local replacement request uses entry IDs and revisions, profile IDs and
policy values. The Webshare option adds a decimal plan ID, the selected row,
the review revision and explicit approval for a dry run. The local request
takes no file, path, address or credential. The preview identifies rows by
position. Recording a submitted request also shows a short local code that
you can match to its history row.

### Rank Webshare proposals in Desktop

Enter a whole number from 1 to 127 in **Minimum TCP refusal span in hours**.
For example, enter `2` and choose **Review saved checks**. The first table
shows up to the remaining number of replacements, starting with the longest
observed series of refused TCP connections spanning at least two hours.
Ties favor more distinct failure times, then list order. A timeout, an
active service pause or a conflicting control can rule out a proposal.
Desktop uses the [same evidence and ranking as the CLI](#prepare-a-batch-of-proposals).

Compare **Duration** with the first and last failure times in UTC. The span
between saved observations cannot establish continuous downtime.
**Other entries** shows the rest, including any earlier decisions. Check
the result and reason together. For example, an entry can have sustained
refusals but no slot left. With a zero balance, all entries appear here.

Review each proposed address separately. A local decision updates the
ranking. An [estimate](#estimate-one-replacement-in-desktop) still needs
separate approval for one address. After an estimate, choose **Review saved
checks** again. For sequential approvals,
[save a queue](#work-through-a-webshare-queue-in-desktop). Clear the hours field to
return to ordinary review, which also considers TCP timeouts.

### Schedule offline reviews in Desktop

1. In **Sources → My proxies → Review replacements**, select Webshare,
   your static entries, independent controls and your own service profiles.
   Enter the UTC period and allowance. Set **Minimum TCP refusal span in
   hours** and choose **Review saved checks**. You can start with an empty
   shortlist. Use direct HTTP entries with unique public IPv4 addresses.
2. Enter **Webshare plan ID** and **Review interval in minutes** (1–15,
   default 5). Choose **Schedule offline reviews**. Verify the plan, entry
   count, threshold, interval and excluded end date before confirming.
   This only schedules a local review of saved observations. Continue
   checking the selected entries and controls separately. No Webshare
   request, address check, credential read or reservation runs on this timer.
3. Open **Review replacements → Scheduled Webshare proposals** to see
   the approval time, last and next review in UTC, balance and ranked
   results. The latest failure must still be within 15 minutes. A success,
   conflicting control or service pause can remove an entry from the list.
   If the evidence changed since the last review, choose **Review saved
   checks** here to update the list immediately. **Keep for this period**
   excludes a proposal and frees its place for another candidate.
4. Select **Add to queue** for 1–10 proposals. Choose **Save Webshare
   queue** and check the exact addresses and plan. Confirming replaces
   the saved queue selection in ranked order. The schedule itself never
   replaces a queue. Follow the [queue steps](#work-through-a-webshare-queue-in-desktop)
   to approve each estimate, verify its included cost and then authorize
   the permanent replacement separately. Declining a confirmation sends
   nothing for that step.
5. To change the schedule, choose **Stop scheduled reviews**, confirm and
   start a fresh review. Stopping removes the schedule and shortlist.
   Your saved queue, decisions and submission history remain available.

Desktop stores one schedule in the private system index, including the
selected IDs and revisions, plan and policy, a fingerprint of the original
connection and endpoints, approval time and latest shortlist. It resumes
while Desktop is running, even if the panel is closed. After a restart it
reviews an overdue schedule once. It never makes up missed observations
or carries the schedule into a new allowance period.

If the connection, managed rows or period change, check the original
selection and save a new schedule if needed. A dash for the next review
means the timer is stopped. Resolve any pending sync, estimate or replacement
before proceeding. Open the saved queue or request history to recover a
lost reply. A local slot remains reserved after an uncertain submission.
In **Request history**, an approved Webshare replacement shows its plan
and the UTC time the approval was recorded, even if the outcome is unknown.
This confirms your decision only. Check the provider result separately.

### Estimate one replacement in Desktop

1. After **Review saved checks**, look for **Estimate with Webshare** on the
   selected row. Only an eligible static Webshare proxy with a series of
   refused TCP connections gets this option. Timeouts qualify only for
   local decisions. Never use an estimate for a service block or rate limit.
2. Check the [plan requirements](#check-one-address-with-webshare). Enter
   **Webshare plan ID** as digits from 1 to 9223372036854775807 without
   leading zeros. Keep your API key in the connected system vault.
3. Choose **Estimate with Webshare** and check the proxy, plan and review
   revision in the separate confirmation. Cancel to stay offline. Approving
   allows Workbench to verify the plan and access and request one
   `dry_run=true` estimate. Webshare receives the plan ID and IP and may
   retain the calculation. A saved result for this approval can appear
   without another call.
4. An estimate leaves both the submission log and allowance unchanged.
   Never use **Record an existing request** for this calculation. If the
   reply is lost, check Webshare directly before taking further action.
   Workbench never retries a lost creation request automatically and blocks
   another one for that IP when the job ID is unknown. See the
   [status and recovery instructions](#check-one-address-with-webshare).

### Work through a Webshare queue in Desktop

1. [Rank Webshare proposals](#rank-webshare-proposals-in-desktop), check the
   [plan and account requirements](#submit-one-included-webshare-replacement)
   and enter **Webshare plan ID**. Choose **Add to queue** for 1–10 proposals.
   **Save Webshare queue** keeps them in ranked order, regardless of click
   order. This replaces the last Desktop selection and leaves the request
   history intact. Saving and reopening are offline.
2. Check the plan, addresses, confirmed count and next step. Choose
   **Estimate next replacement** and confirm the displayed address for
   one online dry run. The ordinary **Estimate with Webshare** button
   outside the queue cannot authorize a queue step.
3. Choose **Check included balance online**. Compare the monthly price and
   included replacements with Webshare. The remaining queue must fit the
   balance. Workbench infers zero extra cost from the plan. The estimate
   provides no binding quote. Stop unless you can independently verify that
   there is no extra charge.
4. Only after verifying, tick the box for this address, choose **Replace
   this IP permanently** and confirm the exact IP and plan. This spends
   one included replacement and accepts any new address. The country and
   network may change. The local reservation is made before sending and
   retained even on failure. Never also record this as an existing request.
5. Check the request code and result. Only a verified pair unlocks the
   next address. Repeat steps 2–4 separately for each one. Once complete,
   refresh the same connection in **Providers** and [check and match the
   new entries](#match-a-completed-replacement-in-desktop).

After a restart or lost reply, choose **Review replacements → Open saved
Webshare queue** in the same data directory. It reads the shared CLI log
offline. For an interrupted estimate, [check the saved step](#recover-a-lost-estimate-in-desktop).
For a pending replacement, choose **Check status with Webshare** and confirm the
code. This uses GET requests only. You can also check it in **Request
history** if the selection changed or the review expired. An unknown
outcome means there is no trusted job ID. **Never send the request again.**
Verify the result and balance directly with Webshare. You can
[find and verify the completed job in Desktop](#recover-a-lost-reply-in-desktop)
or [use its exact ID in the CLI](#recover-a-lost-queue-reply) in the same data directory.
A new review cannot bypass an unresolved request on the same plan. A
failed job stops its queue.

The private index saves the last selection, including policy IDs and
revisions, plan ID, order and review digest. It does not save credentials
or a standing authorization in the selection. Changed checks, entries,
plan, balance or account can invalidate a step. Check the history and
terms before making a fresh selection.

### Recover a lost estimate in Desktop

1. Open **My proxies → Review replacements → Open saved Webshare queue**
   in the original data directory. Check the plan, step, address and UTC
   time. If the estimate is already verified, go to **Check included
   balance online**. A declined estimate stops here. For an estimate
   still in progress with a saved job ID, choose **Verify estimate**
   and confirm a status check using GET only.
2. If the ID is unknown, choose **Find job in Webshare**. Check the plan,
   address and time before confirming. Workbench reads the plan, direct
   entry and job list by GET. Cancel to stay offline. A unique match fills
   in **Webshare estimate job ID**. The address remains blocked.
3. Check the suggested ID and creation time. Within five minutes choose
   **Verify estimate** and confirm the separate GETs for the plan, entry
   and job details. You can also enter the exact ID yourself if you
   identified the original dry run with Webshare.
4. A verified estimate returns you to the balance check for that same
   address. No replacement was submitted and no slot was used. You still
   need to verify the cost and approve the permanent replacement separately.
   If interrupted, reopen the saved queue to see the last recorded result.
   A pending or mismatched job leaves the step blocked. Do not repeat the
   calculation or clear its marker. An older attempt without a recorded
   start time cannot be recovered.

For both estimates and submissions, search needs a complete list of up to
three pages of 50 jobs. It looks for one matching request created within
the original 30-second window. An unavailable or incomplete list, no match
or multiple matches yield no suggestion. Check with Webshare directly.
If you cannot identify the exact job, leave the step blocked. Reopen the
queue and search again if the suggestion expires. A changed review, account
or plan can prevent verification. For an estimate outside the saved queue,
use the [original selection in the CLI](#recover-a-lost-estimate-in-the-cli).

### Recover a lost reply in Desktop

For an individual CLI submission, use [Request history](#recover-a-standalone-request-in-desktop).
For a saved Desktop queue, follow these steps.

1. Use this only for the last submitted request marked `unknown` in the
   saved Webshare queue. Check the step, local request code, plan, time
   and remaining balance. Never submit the request again.
2. Refresh the same account in **Sources → Providers** and finish any
   pending review. Within 15 minutes of the successful refresh, open
   **My proxies → Review replacements → Open saved Webshare queue**.
3. Choose **Find job in Webshare** and confirm reading the balance and job
   list by GET. Check the proposed ID and time. The suggestion expires in
   five minutes and leaves the reservation unchanged. Alternatively, enter
   the exact **Completed Webshare job ID** as digits from 1 to
   9223372036854775807 without leading zeros. If the ID is uncertain, stop.
4. Choose **Verify completed job**. Check the job ID, displayed plan and
   local request code in the prompt. Confirming permits separate GETs
   for the balance, job and replacement details. Cancel to skip these reads.
5. Workbench performs the [same checks as CLI recovery](#recover-a-lost-queue-reply).
   A verified pair updates the existing reservation without spending another
   slot. [Check and match the issued entry](#match-a-completed-replacement-in-desktop)
   separately. Review remaining addresses again after the refresh.

If the reply is interrupted, reopen the saved queue and check the request
code and status before doing anything else. A mismatch leaves the request
unresolved. Never submit it again. If another queue replaced the saved
selection, use the original request code with [CLI recovery](#recover-a-lost-queue-reply).

### Follow up in Desktop

1. After refreshing separately in **Providers**, open **Sources → My proxies
   → Review replacements → Request history**. This opens a separate view
   and clears unsaved review choices. It works even if no entries, control
   proxies or recent checks are available to select.
2. Select a provider and saved period. The start date is included and the
   end date excluded, both in UTC. Only periods with recorded submissions
   appear, most recent first.
3. Choose **Check saved list**. Match the local request code, recording time
   and original failure series. Compare the last sync time with the decision
   time and read the [state and reason](#follow-up-on-submitted-requests).
   A missing IP proves only that it is absent from the local list. No
   provider request or check runs and no slot is released.
4. For a saved pair, find **Checks after matching** below the request table
   by its local request code. Compare **Original failures** and the saved
   checks on the replacement for each profile. Read **Current result**
   separately from **Latest check**. Choose **Check saved list** again
   to update this snapshot. See [how to read the report](#read-checks-after-matching).

If you still have the original selections, you can also use **Follow up on
recorded requests** in the review form to match requests to addresses.
Enter the original entries, profiles, dates, limit and external usage. Use
**Request history** if the form shows a dash because a revision is gone.

### Check selected Webshare jobs in Desktop

1. Refresh the original Webshare connection in **Sources → Providers** and
   finish any pending list review. Within 15 minutes, open [Request history](#follow-up-in-desktop),
   choose the Webshare period and click **Check saved list**.
2. Select 1–10 requests by local code. Manual records have no Webshare job.
   For an unknown job ID, use [lost reply recovery](#recover-a-standalone-request-in-desktop)
   separately. Choose **Check selected Webshare jobs** and review the codes.
   Cancel to stay offline. Confirmation permits only GETs for the selected
   jobs and their replacement details. Completed jobs use the local log.
3. Read the match count and the result beside each selected code. The
   [same checks as the CLI](#check-several-recorded-webshare-jobs) apply.
   **Webshare confirmed the pair** describes the recorded job. **IP and
   port match the synced list** means the same pair also passes the
   current local list checks. A partial result preserves successful pairs.
4. For each exact match choose **Find synced entry**. Even if several
   entries changed together, a provider-confirmed IP and port can identify
   the new entry. [Check the affected profiles and save the local match](#find-a-single-webshare-change)
   separately for each request. The batch spends no slots, accepts no
   entries and makes no changes to plans, proxy lists or routes.

#### Resume an interrupted Desktop check

Open **Request history**, choose the same period and click **Check saved
list**. **Last selection in this period** restores the latest Desktop
batch from the private log, even after a restart. Workbench saves the
selection before the first GET. Opening the history checks the current
local list without contacting Webshare or opening the provider vault.
The match count can drop if the list changed or the sync is over 15
minutes old. The original job confirmation stays in the log.

- For pending or interrupted jobs, click **Select unfinished jobs**.
  This replaces the ticked boxes with the pending requests from the last
  selection. Review them, click **Check selected Webshare jobs** and
  confirm the codes. A saved `verifying` job needs only the replacement
  details. The new selection replaces the previous batch summary.
- During a provider pause, wait until the displayed UTC time. If a
  fresh sync is required, refresh the original connection and finish
  any list review. Click **Check saved list** again.
- For an unknown outcome, [verify the lost reply](#recover-a-standalone-request-in-desktop)
  separately. A failed job keeps its local reservation. Check conflicts or
  a changed connection directly with Webshare. These jobs are excluded
  from **Select unfinished jobs**. Never resubmit a replacement.

Older logs without a saved batch still show individual requests. Select
their codes manually for the first check. The CLI does not change the
Desktop selection.

### Recover a standalone request in Desktop

1. If a [single CLI submission](#submit-one-included-webshare-replacement)
   lost its reply, find its 12-character local code in **Request history**.
   **Never resend the request.** Check the original IP, plan, time and
   remaining balance directly with Webshare. Stop unless you can identify
   the exact completed replacement job.
2. In **Sources → Providers**, refresh the original Webshare connection
   and finish any pending list review. Within 15 minutes, open **My proxies
   → Review replacements → Request history**, choose the original period
   and click **Check saved list**. Find your code and check the plan ID.
   The form appears for a missing original IP with Webshare state `unknown`
   and a saved standalone reservation. Older submissions without a plan
   fingerprint cannot be verified. For a queued request, even a queue of
   one, use the [saved queue](#recover-a-lost-reply-in-desktop) or
   [CLI](#recover-a-lost-queue-reply).
3. Enter the **Completed Webshare job ID** as digits from 1 to
   9223372036854775807 without leading zeros. Choose **Verify completed job**.
   Confirm the local code, plan and job ID. Cancel to stay offline.
   Verification uses only GET requests to Webshare and applies the
   [same checks as CLI recovery](#recover-a-lost-queue-reply), including
   the original account, balance, job timing and exact IP and port pair.
4. The history refreshes after confirmation. Look for `Webshare · completed`
   on the same row. The original slot stays spent. No further slot is used.
   Choose **Find synced entry** to [check and match the new entry](#match-a-completed-replacement-in-desktop)
   separately. If the reply is interrupted, check the saved list again.
   A mismatch leaves the reservation unresolved. Check with Webshare
   before proceeding.

### Match a completed replacement in Desktop

#### Find a single Webshare change

1. Record the request you submitted separately while the original entry
   is still present. Refresh the same system-store connection in **Providers**.
   Finish any interrupted pages and approve any pending list review.
2. Open [Request history](#follow-up-in-desktop), choose the period and
   **Check saved list**. On the missing request choose **Find synced entry**.
   Desktop shows the new address, revision, sync time and whether Webshare
   kept the row ID. This is a local suggestion. Even an exact one-for-one
   change cannot establish why Webshare changed its list or what it charged.
3. Choose **Select in My proxies**. Only the exact replacement revision is
   selected. Choose the original service profile and use **Check selected**.
   Repeat for each affected profile you own. Opening the list starts no check.
4. Within 15 minutes of the sync, return to **Find synced entry**. After
   all required checks pass, choose **Save local match** and confirm the
   request code, address and revision. This consumes no additional slot.
5. For a saved match choose **Review matched entry**. The receipt preserves
   the result at acceptance. The separate current result requires fresh passes
   in the last 15 minutes, strictly after both acceptance and the latest sync.
   Use **Select in My proxies** to check it again, then reopen the result.

A suggestion without Webshare confirmation requires one applied, fully downloaded change from the original
inventory. The original access must leave in the same update that brings in
the new unique IP. A new provider row ID must be unused in the original list.
A partial list, skipped or invalid rows, conflicting IDs, multiple changes
or a local deletion cannot produce a suggestion. The private index stores
digests of the new entry revision, IP and provider row ID with the sync time.
Older changes are never reconstructed from a missing address.

#### Match manually after independent verification

1. Verify the exact request and new address with the provider separately.
   Refresh the same connection in **Providers**. After that sync, check the
   new entry on every owned profile that failed in the original series.
   Complete the checks and save the match within 15 minutes of the sync.
2. In [Request history](#follow-up-in-desktop), choose the original provider
   and period, then **Check saved list**. Find the request by its local code.
   Choose **Match new entry** on the missing row. An existing match is final.
3. Select the exact address and revision under **New entry**, then choose
   **Preview match**. Workbench lists available system-store entries managed
   by the selected provider. It rechecks the connection, original inventory,
   entry revision and saved checks using the [same rules as the CLI](#match-a-completed-replacement-in-the-cli).
   Compare the sync time, IP counts and provider row ID change with your
   records. If several addresses changed, verify each pair independently.
   Changing the selection clears the preview.
4. After all required checks pass, choose **Save local match**. Confirm the
   provider, request code, new address and revision. Cancel if unsure.
   Saving refreshes the history. If the reply is lost or the data changes,
   choose **Check saved list** again before retrying.

The local receipt appears in both history and follow-up. It shows the
match and sync times in UTC and records that affected profiles passed at the time.
The original row still describes the old IP. Matching sends nothing to the
provider, leaves the allowance unchanged and cannot verify current health
or billing.

## Prepare a private policy

For the CLI, put the same choices in a local file.

1. In **Sources → Providers**, identify your [connected account](provider-adapters.md)
   in the system store for `--data` or the unlocked encrypted file for
   `--file-copy`. Session storage is unsupported. Resolve any pending list
   review or refresh error first. Check the date of the last successful sync.
   The offline preview cannot verify current provider inventory or quota.
2. In **Sources → My proxies**, identify the static entries covered by your
   agreement and separate control entries that you own. In the browser's
   developer tools, open **Network** before opening the list. Select the local
   `POST /api/personal/list` request and look at **Response**.
   From `items[]` with the selected `storage` (`system` or `file`), copy each
   selected `id` and `revision`.
   Copy `profile_id` from `history.sites[]` only for checks of your own services.
   Keep the full response private. Do not copy URLs, credentials or notes.
3. Save a private UTF-8 JSON file, for example `review.json`. Replace the
   synthetic values below, including the dates. Each field is required.

```json
{
  "schema": "provider-replacement-policy/1",
  "source": "webshare",
  "static": [
    {"id": "acc_111111111111111111111111", "revision": 1},
    {"id": "acc_222222222222222222222222", "revision": 1}
  ],
  "controls": [
    {"id": "acc_333333333333333333333333", "revision": 1}
  ],
  "owned_profiles": ["0123456789abcdef01234567"],
  "period_start": "2026-12-01",
  "period_end": "2027-01-01",
  "limit": 2,
  "prior_used": 1,
  "already_submitted": ["acc_222222222222222222222222"]
}
```

Choose `webshare`, `proxycheap` or `proxyseller`. Each static row must still
belong to that connection. A provider label alone cannot establish ownership.
Listing a row in `static` is your confirmation that its address is fixed.
Exclude rotating services and shared gateways. Use 1–500 static rows and
1–20 controls, all on distinct public IP literals. Other logins and ports on
the same IP cannot provide independent control. Choose 1–10 exact profiles.
The file size limit is 128 KiB.

Enter your own allowance for the UTC period from `period_start` inclusive
to `period_end` exclusive, spanning 1–366 days. Zero disables planning.
`prior_used` counts all requests already charged to that allowance outside
this log, including entries in `already_submitted`. List the corresponding
static IDs in that array, or use `[]`. With `--data`, do not count that
directory's logged `submitted` decisions again. With a standalone
`--file-copy`, include all usage. The optional [Webshare comparison](#check-a-webshare-copy-against-system)
uses a separate policy. In this example one request
remains and only item 1 can qualify.

## Run the preview

```sh
python -m proxy_workbench provider-replacement --data ./data --policy review.json --dry-run
```

With `--data`, omitting `--dry-run` also gives a read-only preview. Match each `item` number
to the one-based position in your private `static` array. The JSON omits
addresses, logins, access IDs, profile IDs, service names and raw errors.
Keep it private because decision counts, timestamps and the review digest
can still reveal operational information.

The default planner reads the current revision's retained [seven-day history](personal-history.md).
A row reaches `review` only when all these conditions hold.

- At least three distinct observation times in the latest failure series
  show refused or timed-out TCP connections to that particular proxy.
  The series spans at least 15 minutes, has no gap over one hour, and ends
  no more than 15 minutes ago. The span describes observed failures only.
- Each time has a separate successful control within two minutes on the
  same owned profile, through a different IP. A conflicting control failure
  within that interval invalidates the match. Future checks are ignored.
- No later success, out-of-scope check or inconclusive result interrupts
  the series. Site blocks, verification pages, rate limits, authentication
  errors, DNS errors, ambiguous timeouts and device outages never qualify.
- The item has no prior submission or current-period decision and fits
  the remaining allowance. Entries are considered in policy order.

`planned` counts rows ready for manual review. `remaining` is the allowance
before those potential decisions. `limit_reached` means a qualifying row
did not fit. Other rows explain the missing evidence, for example
`missing_control`, `short_series`, `gap`, `stale`, `recovered`,
`inconclusive`, `outside_scope` or `no_checks`. The report includes observed
failure counts and first and last times in Unix seconds.

## Prepare a batch of proposals

To prioritize the longest observed refusal series within the remaining allowance,
add one optional field to the [private policy](#prepare-a-private-policy).
For example, add `"proposal_hours": 2,` immediately before `"limit"`.
Use a whole number from 1 to 127. History retains at most 128 observations
per entry and the gap between observations cannot exceed one hour.
Frequent checks or long records can shorten the available history.

```sh
python -m proxy_workbench provider-replacement --data ./data --policy review.json --dry-run
```

All [ordinary evidence requirements](#run-the-preview) still apply. The
current series must span at least the requested hours and consist entirely
of TCP refusals. A single TCP timeout in the series or a saved active
service pause excludes the entry. A failed control prevents a nearby
observation from counting, even when another control passed. These checks
use the saved history of the exact revisions and profiles you selected.

Read `proposals` in priority order. For example, `[3, 1]` means review
the third static entry first and the first entry second. The longest
observed span comes first. Ties favor more distinct failure times, then
the original policy order. The list excludes prior decisions and contains
at most `remaining` entries. The preview reserves no slots and sends nothing.

`rows` stays in policy order. Check `state` for the decision or quota
and `reason` for the evidence behind it. For example, a row can show
`sustained_refusal` and still have `state=limit_reached`. Compare
`span_seconds` with the requested duration for `duration_required`.
`proxy_timeout`, `control_failed`, `check_cooldown` and saved check outcomes
such as `service_error` or `network_down` identify inconclusive evidence.

Keep the same policy for each individual decision or Webshare estimate.
Only a row with `state=review` can proceed. Review again after each decision
or change to the checks or policy, as the priority order and revision can
change. To keep your chosen order across approvals, use the
[Webshare queue](#work-through-a-webshare-queue). Remove `proposal_hours`
to return to ordinary policy order and local review of TCP timeouts.

## Work through a Webshare queue

**Each submission permanently removes one IP.** These CLI steps use the same
checks as the [Desktop queue](#work-through-a-webshare-queue-in-desktop). The Webshare
estimate gives counts without a binding quote. Use this workflow only
if you can independently confirm zero additional cost for each change.
There is no unattended submission or purchase.

1. Prepare [ranked proposals](#prepare-a-batch-of-proposals) with
   `proposal_hours` and check the [Webshare requirements](#submit-one-included-webshare-replacement).
   Choose 1–10 distinct numbers from `proposals` in the order you want.
   For example, if the report suggests `[2, 3]`, choose `3,2` to consider
   item 3 first. Set `REVISION` to the **original** offline digest.
   Keep the same policy, data directory, plan ID, order and original digest
   throughout. This shell example defines a shortcut and reads progress
   locally. Replace the sample plan ID and numbers.

```sh
review_queue() {
  python -m proxy_workbench provider-replacement --data ./data --policy review.json \
    --plan-id 123 --webshare-queue 3,2 --revision "$REVISION" "$@"
}
review_queue
```

2. Check `state=ready` and `next_item`. For item 3, authorize one
   [online estimate](#check-one-address-with-webshare). After `validated`,
   request the approval using the same queue.

```sh
review_queue --item 3 --webshare-preview
review_queue --item 3 --webshare-prepare
```

3. Confirm `queue_order`, `queue_position`, the static entry, monthly price,
   included balance and a single unrestricted replacement. The remaining
   queue must fit the current included balance. `provider_price_quote=false`
   means the estimated zero extra cost is inferred from the plan.
   **Stop if you cannot verify that this step is included at no extra
   cost.** Only after verifying, set `APPROVAL` to this step's `approval`
   and explicitly authorize that one change.

```sh
review_queue --item 3 --webshare-submit "$APPROVAL" --confirm-zero-cost
review_queue
```

4. Repeat steps 2 and 3 only for the returned `next_item`, here 2, using
   a fresh approval. Keep `REVISION` unchanged. The separate `step_revision`
   identifies the current local review. At `completed`, refresh the same
   connection, check the issued entries and [match each verified pair](#match-a-completed-replacement-in-the-cli).

After an interruption run `review_queue` without any action first. For
`preview_unknown`, check `blocked_item` and [verify the lost estimate](#recover-a-lost-estimate-in-the-cli).
For `stopped`, use the latest `history[].code` with
[`--webshare-status`](#check-the-recorded-webshare-job). Only a confirmed
pair unlocks the next item. A lost POST reply without a saved job ID
leaves `unknown`. Never resend it. Verify the outcome directly with
Webshare. If the ID is available, [recover the lost reply](#recover-a-lost-queue-reply).
An unresolved job on this plan blocks a new queue with
`queue_pending`. A failed job also stops its queue and keeps its reservation.

The local index stores the queue digest, position, plan fingerprint and
next review digest with each reservation. Changes to checks, policy, account
or synced entries can invalidate the queue. An unexpected balance, changed
plan terms or an unverified fee also stops progress. Recheck the archive and
provider balance before starting another review. No item is skipped, added
or retried automatically.

### Recover a lost estimate in the CLI

Use this only for `preview_unknown`, when the reply to a dry run was lost
before Workbench saved the job ID. For an actual submission, follow
[Recover a lost queue reply](#recover-a-lost-queue-reply).

1. Check the original IP, plan and request time with Webshare. Set
   `JOB_ID` to the decimal ID of that exact dry run. If you cannot
   identify the calculation, leave the address blocked.
2. Keep the original data directory, policy, plan, revision and item.
   For a queue, keep the same order and use the `blocked_item` shown by
   [the queue command](#work-through-a-webshare-queue), here 3.

```sh
review_queue --item 3 --webshare-recover-preview "$JOB_ID"
```

For an individual estimate, use the original selection without queue flags.

```sh
python -m proxy_workbench provider-replacement --data ./data --policy review.json \
  --webshare-recover-preview "$JOB_ID" --plan-id 123 --item 1 --revision "$REVISION"
```

Recovery uses GET only. Workbench checks the account, plan, balance,
direct entry and original review. It requires a matching dry run created
within the original 30-second window. A queued estimate also has to match
its exact queue and position. Recovery spends no slots and issues no approval.

- `validated` saves the estimate. Continue with `--webshare-prepare` for
  that item. If the recovery reply was lost, check the queue again or
  use preparation to check for a saved estimate. A replacement still
  requires separate approval.
- `preview_pending` or an interrupted GET leaves the calculation unresolved.
  Repeat the recovery command after waiting for completion and any provider pause.
- `preview_failed` saves a failed calculation and blocks preparation.
- `preview_conflict` or `preview_mismatch` can indicate a different job,
  changed terms or missing evidence. Older attempts without a recorded
  start time cannot be recovered. Check with Webshare and keep the original
  index. Never remove the marker to retry.

### Recover a lost queue reply

Use this for the last submitted step of a Desktop or CLI queue, or for a
[standalone CLI submission](#submit-one-included-webshare-replacement), when
`--webshare-status` reports `submission_unknown`. **Never submit it again.**
Get the local 12-character `CODE` from the saved queue or archive. Check
the original IP, plan, time and balance directly with Webshare. Set `JOB_ID`
to the decimal ID of the completed replacement in Webshare's records.
If you cannot identify that exact job, keep the reservation unresolved.
Older standalone submissions without a saved plan fingerprint cannot be
recovered this way. A `queue_conflict` leaves those entries unchanged.

Refresh the same system-store connection in **Sources → Providers**, finish
any pending review and run this within 15 minutes of the successful refresh.

```sh
python -m proxy_workbench provider-replacement --data ./data --webshare-recover "$CODE" "$JOB_ID"
```

Workbench uses GET requests only. It checks the original plan and account,
one fewer included slot (including a final balance of zero), the exact
approved request and a single manual replacement pair with both ports.
The job must have been created during the original 30-second submission
window and completed by the refresh. Missing or inconsistent timestamps
prevent recovery. The synced list must account for the entire queue so far,
including previously verified pairs. For a standalone request it must show
exactly one removed IP and one new IP. A missing IP or a successful service
check alone cannot confirm a replacement.

Only `completed` with `provider_confirmed=true` saves the verified job ID
and pair in the existing reservation. The reported `provider_changes=1`
refers to the earlier job. No additional slot is spent. On a lost recovery
reply, check `--webshare-status` first. On `sync_required`, refresh again.
If the connection, plan, list or job evidence disagrees, the original
reservation remains and the next step stays blocked. Check with Webshare
before proceeding.

[Check and match the issued entry](#match-a-completed-replacement-in-the-cli)
separately. If the queue had more items, the refresh invalidates the old
review. Review the current entries again and approve each remaining
replacement separately.

## Check one address with Webshare

Use this optional estimate only for a fixed address on your own Webshare
account when the proxy itself refuses TCP connections. Never use it in
response to an access restriction, a verification page, HTTP 403 or HTTP
429. Wait for any service or provider pause to end. Only persisted pauses
and recorded checks are visible to Workbench.

1. Run the offline preview. Verify the exact entry at the selected position
   in your private policy and check that its state is `review`. Every failure
   in the current series must be a refused TCP connection. A TCP timeout
   can qualify for offline review only.
2. Check the numeric ID of your active [Webshare plan](https://apidocs.webshare.io/subscription/plan).
   Use a direct, non-residential plan with automatic refresh disabled and
   at least one included replacement available. Confirm that the selected
   IP belongs to that plan. The API key must already be in the connected
   system vault. Never put it in the command or the policy.
3. Set `REVISION` to the exact offline digest. Replace the sample plan ID
   and item number. Running the following command approves **one online
   Webshare dry run** for that plan, entry and revision.

```sh
python -m proxy_workbench provider-replacement --data ./data --policy review.json \
  --webshare-preview --plan-id 123 --item 1 --revision "$REVISION"
```

The command checks the plan and looks up the selected IP in Webshare's
[direct list](https://apidocs.webshare.io/proxy-list/list). It checks the
provider record ID, address, port and login against the local connection.
It then rechecks the policy, evidence, account, credentials and local
allowance. A conflict stops the operation. Refresh and review the list
before making another decision.

The [Webshare estimate](https://apidocs.webshare.io/proxy-replacement/proxy_replacement/proxy_replacement_create)
always sets `dry_run=true` and asks about exactly one IP with one unrestricted
replacement. Webshare receives the plan ID and proxy IP and can keep a
record of the calculation. Workbench sends no check history or service URLs.
The estimate cannot submit a real replacement, buy anything or change plan settings.

When checking a response, Workbench accepts the [single-IP selector](https://apidocs.webshare.io/proxy-replacement/proxy_replacement)
with an explicit count of one or with the count omitted, as in the
[provider's create example](https://apidocs.webshare.io/proxy-replacement/proxy_replacement/proxy_replacement_create).
The list must contain exactly the approved IP. The replacement count,
mode and provider totals must still match. This also applies when looking
up a lost reply. A missing field never triggers a second submission.

- `validated` means Webshare estimated one address removed and one added.
  The counts are hypothetical. The local allowance and submission log
  stay unchanged. Do not record this result as `submitted`.
- `failed` means Webshare declined the calculation. A repeated command for
  the same review can return the stored terminal result with `cached=true`.
- `preview_timeout` or a connection loss can interrupt the
  [status check](https://apidocs.webshare.io/proxy-replacement/proxy_replacement/proxy_replacement_retrieve).
  Workbench waits one second between polls, with up to ten follow-up polls
  and a 30-second request budget. If the job ID was saved, rerun the same
  command to resume with GET requests only. If the revision changed,
  review again and confirm the same entry and plan.
- `provider_rate` pauses online previews in this data directory. HTTP 429
  imposes at least one hour. Longer server deadlines and explicit HTTP 503
  retry times are respected. `check_cooldown` indicates a saved service
  pause. Wait before reviewing again.
- `preview_mismatch` means the provider response did not confirm the expected
  dry run. `preview_unknown` means a POST may still be in progress or its
  reply was lost before a trustworthy ID was saved. Check Webshare directly.
  Workbench blocks another POST for that address in this data directory
  while the result is unknown, even after a new review. If you know the
  original dry-run job ID, [verify it with GET](#recover-a-lost-estimate-in-the-cli).

The private index keeps the address and approval digests, the attempt
time and account-bound plan fingerprint, the numeric Webshare job ID when
known, the calculation state and any provider pause.
Keep this directory private and use the same one when resuming.

## Submit one included Webshare replacement

**This single-address CLI command permanently removes one IP.** Use the
same private data directory throughout. Confirm the plan, selected static entry and original
IP privately. Workbench asks for one unrestricted replacement (`any`).
The new address, country and network can change. Stop if your agreement
or intended use requires a particular location or network.

1. Complete [the estimate](#check-one-address-with-webshare) and wait for
   `validated`. Use the same plan ID, one-based item and original revision
   below. Preparation uses GET requests only.

```sh
python -m proxy_workbench provider-replacement --data ./data --policy review.json \
  --webshare-prepare --plan-id 123 --item 1 --revision "$REVISION"
```

2. Check for `confirmation_required`, one IP removed, one added,
   `included_required=1`, a positive `included_available` and
   `estimated_additional_cost_usd=0`. The field `provider_price_quote=false`
   indicates that Workbench inferred this from the included balance.
   Confirm the terms of your account before proceeding.
   Stopping here leaves the list and both allowances unchanged.

   Webshare [includes ten manual replacements per month on paid plans](https://help.webshare.io/en/articles/8375639-manual-proxy-replacement).
   The [plan API](https://apidocs.webshare.io/subscription/plan) reports
   the balance. The [replacement API](https://apidocs.webshare.io/proxy-replacement/proxy_replacement/proxy_replacement_create)
   documents rejection on insufficient allowance. The zero extra charge
   follows from these terms. The estimate supplies counts, with no price
   quote or reservation. Workbench requires an active paid plan with a
   positive monthly price, exactly ten total slots and consistent used and
   available counts. Larger balances, missing values and inconsistent
   balances fail closed. There is no purchase or upgrade request. In
   addition to the local refusal series, Webshare must mark the exact
   direct IPv4 entry invalid. A healthy row stops the operation.

3. **Only to authorize this change**, set `APPROVAL` to the 64-character
   `approval` from preparation. Keep `REVISION` set to the offline review.
   Use your exact plan ID and item again.

```sh
python -m proxy_workbench provider-replacement --data ./data --policy review.json \
  --webshare-submit "$APPROVAL" --plan-id 123 --item 1 --revision "$REVISION"
```

The command rechecks the account, plan, balance, direct entry, validated
estimate, local evidence and allowance before the single replacement POST.
A changed plan or balance invalidates the approval. Review again after
a conflict. The private index commits the submission, baseline inventory,
plan and job references, approval and request digests and one local slot
before sending. Each standalone submission also saves a fingerprint of the
plan terms bound to the account key, separate from any saved queue.
An unresolved submission blocks another preparation or submission on that
plan (`queue_pending`). Never add a second `--record submitted` for this request.
Keep the local `code`. If interrupted, find it in [the archive](#follow-up-on-submitted-requests).
The local reservation remains even on failure. Never move to a fresh or
restored database to retry a submission.

### Check the recorded Webshare job

Set `CODE` to the local 12-character code. Status can resume with GETs
alone, even after the original address was removed.

```sh
python -m proxy_workbench provider-replacement --data ./data --webshare-status "$CODE"
```

- `validating`, `validated` and `processing` on a submission are intermediate.
  For `submission_pending` or an interrupted poll, check status again.
  Respect any provider pause. The client polls at most ten more times per
  command with a 30-second budget.
- `verifying` means the job reported completion. Workbench checks the
  [replaced list](https://apidocs.webshare.io/proxy-replacement/replaced_proxy/list_replaced_proxy)
  filtered by that job ID. It requires a single manual replacement with
  the original IP and port and a different IP. A mismatch blocks local
  matching. Check with Webshare before proceeding.
- `completed` and `provider_confirmed=true` confirm the pair. Refresh the
  same connection in **Sources → Providers**, apply any pending list
  review and [check and match the new entry](#match-a-completed-replacement-in-the-cli).
  Only the confirmed new IP and port can be matched. The ordinary sync
  manages credentials. No checks, list refresh or route changes run
  automatically as part of submission.
- `failed` records a failed job. `unknown` means no trustworthy job ID
  was saved. Even a crash before transmission can leave this marker.
  Workbench never sends the request again and blocks matching. Verify
  the result and actual balance directly with Webshare. If you have the exact
  completed job ID, [recover the lost reply](#recover-a-lost-queue-reply)
  for a standalone or queued request. For a standalone request, you can
  also [verify it in Desktop](#recover-a-standalone-request-in-desktop).
  After an interrupted recovery, check status again before taking any
  other action.

In submission and status output, `provider_changes` describes the recorded
job. It remains null until the pair is confirmed. Status never submits a
replacement. The local reports show the last saved `webshare_state`.

### Check several recorded Webshare jobs

1. Copy up to ten local codes from [the archive](#follow-up-on-submitted-requests).
   Use requests submitted through Workbench on the same Webshare connection.
   Each needs its original reservation. A manual decision alone has no job.
2. Refresh that connection in **Sources → Providers** and finish any pending
   list review. Run the command within 15 minutes of the refresh. Give the
   codes together, separated by commas without spaces.

```sh
python -m proxy_workbench provider-replacement --data ./data \
  --webshare-status-batch 0123456789ab,abcdef012345
```

Each distinct code appears once in `rows`, in first-seen order. Workbench
reads each pending job once and requests the pair separately when ready.
The batch uses GET only, with a shared 30-second request budget. A saved
`verifying` job needs only the pair. Completed, failed and unknown jobs
use the local log. The command never submits a replacement, refreshes the
list, buys slots or records your acceptance.

Check `matched` and each row's `synced_entry`. A match requires the exact
old and new IPs and ports, a unique new address and a consistent provider
row ID. Two claims on one endpoint cannot both be accepted. The top-level
`provider_changes=0` describes this command. Each row's `provider_confirmed`
and `provider_changes` describe the original job. Even a confirmed job can
lack a current match after a later refresh.

Exit code 2 with `batch_incomplete` keeps successful results. Check the
individual errors. Repeat the same command after a pending status or lost
GET, respecting any provider pause. For `sync_required`, refresh first.
For `submission_unknown`, [verify the lost reply](#recover-a-lost-queue-reply)
separately. Never resend the replacement. Investigate conflicting pairs or
changed accounts directly with Webshare. For each verified pair,
[check and accept the new entry separately](#match-a-completed-replacement-in-the-cli).

## Record one decision

Use the exact `revision` from the preview and an item marked `review`.
For example, to keep item 1 for the rest of the period, run

```sh
python -m proxy_workbench provider-replacement --data ./data --policy review.json \
  --record kept --item 1 --revision "$REVISION"
```

Set `REVISION` to the 64-character digest from your preview. Use
`--record submitted` only for a request you have already made separately.
It consumes one local slot. Neither decision sends a request. Each success
returns a fresh plan, including the revision for the next decision.

The local transaction rechecks the policy, evidence, account, revisions and
available allowance. A stale digest or a duplicate attempt fails without
adding a decision. A nonzero exit with `revision_conflict` requires a fresh
preview and a check of the selected revisions. If a submission happened
outside the log, include it in the external usage before continuing.

The append-only log in `personal.sqlite3` retains counts, evidence times,
decision times and address digests separately from check history. It groups
decisions by provider within this data directory. Once a decision is recorded,
overlapping periods, changed limits and reduced external usage are refused.
A new period resets the local count and releases `kept` decisions. A recorded
`submitted` address remains excluded across periods and credential changes.
Carry any still outstanding external submissions into your next policy.

## Follow up on submitted requests

After a [provider refresh](provider-adapters.md), list periods with recorded
submissions and copy the exact source, start date and excluded end date from
one row. For example, for December 2026 run

```sh
python -m proxy_workbench provider-replacement --data ./data --list-periods
python -m proxy_workbench provider-replacement --data ./data --archive webshare 2026-12-01 2027-01-01
```

No policy file is needed. Match `rows[].code` with `recorded.code` from
`--record submitted`. This is a local reference, independent of list order.
The report includes the original number of failures and the first and last
failure times. It omits addresses, access IDs, account IDs, profile IDs and
credentials. The totals use the limit and highest external usage recorded
in this period. They cannot reflect later unlogged charges. Keep the report
private because it links a request to its original evidence and timestamps.

If you have the original policy and want the positions of those entries,
run

```sh
python -m proxy_workbench provider-replacement --data ./data --policy review.json --follow-up
```

Match `rows[].item` to the one-based position in the supplied `static` list.
With either command, the read-only report works even after the period ends
or a listed entry disappears. It reads the local system-store index without
starting a refresh or a check. It includes every local `submitted` decision
for that provider and period. It excludes `kept` decisions and external
requests listed only in `already_submitted`. The latter still count through
`prior_used`.

Each row has a decision time (`recorded_at`), a state and a reason. Check
`last_sync` for the connected account's most recent successful refresh. All
times are Unix seconds. The `counts` object totals these four states.

| State | What the local evidence shows |
| --- | --- |
| `present` | The IP is still linked. Recovery is unverified. A changed access ID or revision gives `access_changed`, even if the new login passed a check. |
| `missing` | The original entry is gone and the IP is absent from the current local managed list. Local deletions and omitted entries can also cause this result. |
| `recovered` | The original access and revision remain. Every profile in the failure series passed within the last 15 minutes, strictly after submission and any conflicting check. |
| `unknown` | Evidence is insufficient. Check the reason before drawing a conclusion. |

For `sync_required`, check the clock and wait for a successful refresh
strictly after the decision. For `account_unavailable`, check for errors
and pending list reviews. Reconnecting creates a new connection, so
`account_changed` prevents attribution to the old one. Ambiguous addresses,
unavailable entries and incomplete lists can also prevent a match.
New submissions save the connection identifier, refresh time, a digest
of the entry with its revision and the ordered profile digests and failure
counts in the private log.
Older submissions without this context return `missing_context`. In
`--follow-up` their `item` is null, as it is for `policy_entry_changed` when
the original ID and revision are absent from the policy. In `--archive`,
the original revision is matched by its saved digest. A new login on the
same IP cannot inherit successful checks. When no request matches the
current connection, the archive omits its sync time (`last_sync` is null).

Local inventory states cannot confirm a replacement, a charge or a refund. Verify these with
the provider separately. Repeating the report never changes the log, frees
a slot or makes an address eligible again. The reported `used` and
`remaining` apply to the selected period only.

### Read checks after matching

Run either [follow-up command](#follow-up-on-submitted-requests) or open
[Request history](#follow-up-in-desktop). Find the request you matched.
Its row still describes the **old** entry. The receipt records the check
at acceptance. A separate `rows[].after_match` describes the replacement.
Reading it starts no checks and changes no records or allowances.

Each item in `after_match.profiles` represents one service profile.
With `numbering=selection`, `profile` starts at 1 in the original
`owned_profiles` order, even if you reorder the policy later.
`before_failures` counts distinct failure times for that profile in the
original series. Two profiles can fail at the same time, so their counts
can add up to more than the request's failure count. Zero means the
profile was selected but had no failure in that series. Only the affected
profiles had to pass before matching.

For example, profile 1 may have three original failures and two checks after
matching, one pass followed by a TCP refusal. If the refusal is fresh,
its `state` is `refused`. A simultaneous pass on profile 2 leaves that
refusal visible. If there are no subsequent checks on profile 2,
`state=no_checks` even though the receipt still says `fresh_pass`.

| What to read | Meaning |
| --- | --- |
| `checks`, `passed`, `failures`, `inconclusive` | Saved checks strictly after matching, one per profile and timestamp. `refusals` counts TCP refusals within failures. |
| `first_at`, `last_at`, `last_result` | First and latest retained check times and the latest saved outcome. Times are Unix seconds in JSON and UTC in Desktop. |
| `last_pass_at`, `last_failure_at`, `gaps_over_1h` | Most recent pass and failure, plus intervals longer than one hour between observations. Gaps cannot establish continuous service or downtime. |
| `state` | The latest profile result at report time. A current check must be within 15 minutes and strictly after both matching and the latest sync. |

`passed`, `refused` and `failed` describe the saved attempt only. They
cannot establish the cause. An interrupted or conflicting latest attempt
can give `inconclusive`. A saved active pause can give `check_cooldown`.
`stale`, `before_sync` and `no_checks` give no current result. The separate
Webshare **Review matched entry** summary requires fresh passes on every
affected profile after any contradictory observation.

The report uses the retained history for the same provider connection,
managed entry, access revision and exact service profile. The history
holds up to 128 events per entry and may be shorter. If `trimmed_at` is
present and non-null, counts include only checks strictly after that time.
Future observations are excluded. A null time means no retained observation.
No check on a different profile, even on the same site, can fill a gap.

With `numbering=log`, an older submission saved only the affected profiles
in log order. Its numbers cannot reconstruct the original selection and
`before_failures` is null. A selected profile with no known origin at
submission gives `missing_context`. If the connection, access or match
cannot be verified, the report gives a `reason` and an empty profile list.
Check the original account, list and revision. A new login on the same IP
does not inherit results. A reconnect or pending list review can also
prevent attribution. The historical receipt stays available.

## Match a completed replacement in the CLI

Use this offline step after you have independently verified which address
the provider issued for a specific request. Workbench never chooses a
successor, contacts a provider or spends another slot during reconciliation.
A match records your decision locally. For requests sent through Workbench
it also requires the previously verified Webshare pair. It cannot verify billing.

1. Find the original `submitted` request's `source` and `code` in
   [the archive](#follow-up-on-submitted-requests). The period may have ended.
2. Refresh the same connection in **Sources → Providers**. Within 15 minutes
   of this sync, check the exact new entry on **every** owned profile that
   failed in the original series. Complete the next steps within the same
   15 minutes. A pass must be strictly later than the sync and any conflicting
   result. If you refresh again, repeat the checks.
3. In **My proxies**, identify the new entry. Copy its system-store `id` and
   integer `revision` as described in [the policy guide](#prepare-a-private-policy).
   Save a private UTF-8 file named `match.json`. Replace the example values.
   Leave out addresses, credentials and notes.

```json
{
  "schema": "provider-replacement-match/1",
  "source": "webshare",
  "code": "0123456789ab",
  "replacement": {"id": "acc_444444444444444444444444", "revision": 1}
}
```

Preview the pair without changing the log.

```sh
python -m proxy_workbench provider-replacement --data ./data --reconcile match.json
```

The original IP must have disappeared. The new IP must be unique in the
current managed list and absent from the list saved at submission.
`identity=retained` means the provider kept the original row identifier.
`identity=new` means the old identifier disappeared and the selected one
is new. Inspect `added_addresses` and `removed_addresses` for other changes.
If several rows changed, verify your exact pair against the provider's
records before proceeding. Stop if the mapping is unclear.

- `checks_required` means the selected revision lacks fresh passes. Check
  the required profiles again. No confirmation digest is issued.
- `sync_required` means the refresh is missing, too old, in the future or
  no later than the submission. `account_changed` prevents attribution
  after reconnecting.
- `ambiguous_address`, `identity_conflict` or `address_not_new` blocks the
  match. Check for duplicate IPs, swapped rows or an existing address.
  A changed login cannot establish a replacement.
- `missing_context` leaves older submissions and submissions without a
  complete initial inventory available only for follow-up. Workbench
  cannot reconstruct that inventory after the fact.

Only when `state=confirmation_required` and `replacement=fresh_pass`, set
`REVISION` to the preview's exact 64-character digest. To save this pair
permanently, run

```sh
python -m proxy_workbench provider-replacement --data ./data --reconcile match.json \
  --confirm-replacement --revision "$REVISION"
```

The write rechecks the pair, inventory and evidence in one transaction.
After a conflict, review the current entries and preview again. On a lost
reply or `already_matched`, consult `--archive` or `--follow-up`. Each
submission and replacement IP can be matched only once for this source.
The original state and allowance keep their existing meanings. The
additional `receipt` shows `operator_matched`, the match and sync times and
the check result **at the time of matching**. Only a submission through
Workbench with a verified Webshare pair has `provider_confirmed=true`.
It makes no claim about current health.

Keep the data directory private. New submissions save digests of the
managed IPs, provider row identifiers and original access in the existing
local index. A receipt adds digests for the selected IP, entry revision
and approval plus the two timestamps. New receipts also bind the provider
row, access and profile selection by digest. The report omits those private
identifiers and addresses. Use the [profile results](#read-checks-after-matching)
to review later checks.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
