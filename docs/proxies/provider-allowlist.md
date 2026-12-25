# Monitor or move one Webshare IP authorization

Desktop can [create a home plan](#create-a-home-plan-in-desktop) and
[run it separately](#run-a-home-plan-in-desktop). If a move was interrupted,
you can [check an addition](#recover-an-interrupted-home-addition) or
[verify a removal after a network switch](#verify-after-a-home-network-switch)
in the same panel.
Use `provider-allowlist` in a private terminal to monitor **your own public
IPv4 address** or review a one-time move. You can apply the move immediately
or [schedule one approved move](#schedule-one-approved-move). For a finite
set of exclusively owned home IPv4 addresses you can also
[maintain one authorization](#maintain-approved-home-addresses). Monitoring
with `--watch-ip` stays read-only. These commands are separate from
[automatic provider refresh](provider-adapters.md). Local tests exercise
the CLI over TLS against an isolated test API. No live Webshare plan or
credentials were used.

If one of your **static proxy IPs** keeps refusing connections, use
[scheduled Webshare proposals](provider-replacement.md#schedule-offline-reviews-in-desktop)
to review the saved checks. This is separate from changing the home IP
authorized to use your proxies. A home plan grants no replacement permission.
Each permanent replacement requires its own approval.

## Before you start

IP authorization allows use of the proxies without the proxy password.
Do not use a shared address, guest network, a VPN exit or a proxy address.
Webshare's [IP authorization guide](https://help.webshare.io/en/articles/8375312-ip-authorization)
warns that adding an address can move its authorization from another
account or plan. The [create API](https://apidocs.webshare.io/ipauthorization/create)
also documents possible rejection of an existing address. The command
cannot check other accounts. Proceed only if you control the address
exclusively and have verified it is unused elsewhere.

Check the specific plan and both operations in the Webshare dashboard.
The [plan API](https://apidocs.webshare.io/subscription/plan) must report
an active paid plan with `is_unlimited_ip_authorizations` already enabled.
The tool checks the monthly plan price against your snapshot. That price
does not establish the cost of the move. Webshare's authorization API
does not supply a per-operation quote. Only declare zero additional cost
when you have independently confirmed it. If unsure, stop. A single-slot
plan is unsupported because removing the old address first can lock you out.

## Watch for changes

Create a separate owner-only file named `watch.json` with the current plan
and your existing Webshare authorization. Use mode `0600` on POSIX. The
reserved example address must be replaced with your real authorized IPv4.

```json
{
  "schema": "webshare-watch/1",
  "plan_id": 71,
  "monthly_price_usd": 9.99,
  "owned_authorization": {
    "id": 42,
    "ip_address": "192.0.2.1",
    "created_at": "2026-03-01T10:00:00Z",
    "last_used_at": null
  }
}
```

```sh
python -m proxy_workbench provider-allowlist --watch-ip --snapshot watch.json --interval 300 --draft next.json
```

The command prompts once for the API key and holds it only in process
memory. Each poll reads the plan, its authorization list and the address
seen by Webshare over direct HTTPS. No background service is installed.
Keep the terminal open. Press Ctrl+C to stop or add `--checks 4` for four
polls. The interval defaults to 300 seconds and accepts 60 through 86400.
A transport failure waits for the next poll. HTTP 429 pauses polling for
at least the interval and the longest valid `Retry-After` delay. Without
`--watch-state` this pause lasts only within the process. Do not restart
early to skip it.

Standard output is JSON Lines. The first observation emits `started`.
Subsequent notifications report a different address (`changed`), a return
to the original IP (`returned`), an interruption (`rate_limited` or
`unavailable`) or recovery (`resumed`). Repeated identical observations
stay silent. The state `already_authorized` means the address already
belongs to another entry in this plan. No addresses, record IDs, file paths
or keys are logged. A changed plan, changed input file or replaced owner
record ends the watch. An updated `last_used_at` on the same record is allowed.

Omit both `--draft` and `--watch-state` to avoid writing files. For a new
watch use **new paths** in a private local directory. A change to an
unlisted IP creates or updates a private draft containing both addresses.
The watch only replaces its own unedited draft. A return, loss of a
reliable observation or plan mismatch invalidates the candidate. Treat
any draft left after interruption as stale until a successful fresh poll.

**The watch cannot transfer access.** The draft has a separate schema and blank
approvals. `--watch-ip` and `--apply` cannot be combined. Stop the watch, verify
the proposed address, ownership and price independently, then prepare a
separate owner snapshot as described below. A finite watch exits with
code 0 for a valid final reading and 2 for an unavailable reading or error.

## Resume after a restart

To keep monitoring across terminal sessions, include `--watch-state` from
the first run. Start with separate unused paths for both outputs. After
Ctrl+C or a restart, run exactly the same command and enter your key again.

```sh
python -m proxy_workbench provider-allowlist --watch-ip --snapshot watch.json --watch-state monitor.json --draft next.json --interval 300
```

The command waits out any remaining HTTP 429 delay before the first
request. It checks the live plan revision, owner record and public IP
again. An unchanged observation produces no second `started` message and
leaves an identical draft untouched. Add `--checks 1` for one fresh poll
and check the exit code even if there is no output. Each launch starts
its own poll count. A change while the process was stopped is reported
on the next observation. Changes that came and went during downtime are
invisible. A crash between saving the state and printing a notice can
lose that notice.

The private checkpoint holds fingerprints of the input, draft, observed
address and plan, plus the last state and retry deadline. It contains no
key, cleartext IP, approval or file path. Keep it private because IPv4
fingerprints can be guessed. Omit `--draft` from every invocation to
retain only the checkpoint. Neither file is accepted by `--apply`.

- `watch_busy` means a resumable watch already holds this snapshot open.
  Stop that watch before restarting.
- `watch_mismatch` means the input bytes, input path or draft path
  changed. Check the original files and plan. Never reuse a checkpoint for
  another plan.
- If the draft was edited or removed, the state is damaged, or an output
  is unsafe, the command stops. Preserve the files and review the plan in
  the dashboard. For a new watch choose fresh output names after any
  provider delay. An older standalone draft cannot be adopted.
- If interrupted while updating the draft, rerun with the original paths.
  The command accepts only the recorded old or pending draft and checks
  the provider again before updating it. A changed plan revision stops
  the watch and invalidates the candidate.

## Prepare a private snapshot for a move

Create an owner-only UTF-8 JSON file, at most 8 KiB, mode `0600` on POSIX.
Copy exactly the old entry you own from Webshare's [authorization
list](https://apidocs.webshare.io/ipauthorization/list) or [record
lookup](https://apidocs.webshare.io/ipauthorization/retrieve) for the chosen
plan. Preserve the ID, both timestamps and null values. Enter the new
address yourself. Set `approved_at` to the moment you checked ownership
and cost, with a time zone. The snapshot expires after ten minutes.
The sample addresses below are reserved for documentation and will be
rejected. Never put an API key in the file.

```json
{
  "schema": "webshare-allowlist/1",
  "approved_at": "2026-12-16T10:00:00Z",
  "plan_id": 71,
  "monthly_price_usd": 9.99,
  "owned_authorization": {
    "id": 42,
    "ip_address": "192.0.2.1",
    "created_at": "2026-03-01T10:00:00Z",
    "last_used_at": null
  },
  "new_ip": "192.0.2.2",
  "exclusive_ip": true,
  "additional_cost_usd": 0
}
```

## Preview and confirm

Run the read-only preview first. It contacts only the fixed Webshare HTTPS
API with the key entered at the hidden prompt. It uses no environment
proxy, redirects or automatic retries.

```sh
python -m proxy_workbench provider-allowlist --snapshot owner.json
```

Compare the displayed plan, monthly price, addresses and unchanged record
IDs with the dashboard. The [public IP endpoint](https://apidocs.webshare.io/ipauthorization/whatsmyip)
must see exactly the approved new IPv4 address. The tool requires the
complete list on one page, with at most 99 entries before adding one.
A duplicate ID or IP, partial response or an already authorized destination
blocks the move. Keep the terminal private because it displays both IPs.

When ready, run the following command and check the fresh preview.

```sh
python -m proxy_workbench provider-allowlist --snapshot owner.json --apply
```

Type the exact displayed `MOVE` phrase containing the plan ID, old record
ID and new IP. Any other input cancels. The tool repeats the checks,
compares the snapshot and list, and adds the new address first. Only after
a verified creation and an exact list comparison does it recheck the
individual old record and [remove that ID](https://apidocs.webshare.io/ipauthorization/delete).
It verifies the final list again. Avoid simultaneous dashboard edits.
Webshare documents separate write operations, so a change between the
last read and a write cannot be ruled out.

## Schedule one approved move

Use this option only when you already know the next IPv4 address and
have verified exclusive ownership and zero extra cost. Prepare the same
private `webshare-allowlist/1` snapshot as for an immediate move. Keep
one copy in a dedicated local directory writable only by you. Stop any
watch first and avoid simultaneous edits or a second terminal.

```sh
python -m proxy_workbench provider-allowlist --snapshot owner.json --apply --sync-ip --checks 3 --interval 60
```

In the private terminal, check the fresh preview. The current public IP
must be the old address or the approved destination. Type the displayed
`SYNC` phrase with the plan ID, old authorization ID, destination, check
count and interval in that order. This approves **one move without a
second prompt**. Keep the process running. Ctrl+C cancels the wait.
No key or reusable consent is saved. The command installs no service.

The preview counts as the first check. By default the command checks up
to three times, 60 seconds apart. You can request 2–10 checks, 60–300
seconds apart, spanning less than ten minutes. The original approval
still expires ten minutes after `approved_at`. If starting at the old IP,
allow at least three checks. For example, an old reading followed by two
readings of the approved IP can trigger the move after two intervals.

Two consecutive matching readings are required. The command then checks
the individual old record and rechecks the plan, complete list and public
address before following the add, verify, remove and verify sequence above.
An unexpected IP, a return to the old address, a change to the plan or list
(including usage timestamps), an expired snapshot or a failed request
stops the schedule. `change_unconfirmed` means the checks ended without
two matches. HTTP 429 stops the command and reports `wait_seconds`.
Respect that delay before any new request. Drafts, watch checkpoints
and `--watch-ip` cannot be used with `--sync-ip`.

Immediately before the first write, the command creates a private
`webshare-<fingerprint>.sync.json` file beside the snapshot. Its name
depends on the plan and old record IDs. It holds a fixed format marker
and survives interruption. A marker means a write **may** have occurred,
even if no result appeared. Keep it in place. Both scheduled and
immediate moves for that record in the same directory stop with
`sync_already_claimed`, even if the snapshot was renamed. The marker
cannot protect copies in other directories or on other machines.
Verify both entries in the dashboard before any further action. A future
move needs the current authorization ID and a new approval.

## Maintain approved home addresses

Use this only if every listed public IPv4 stays exclusively under your
control for the entire approval period. A dynamically assigned address that
can be reassigned to another customer is unsafe. Check the plan, ownership
and zero extra cost for **every** possible move, including a return to the
initial address. Only the current owner record may already be authorized.

For Desktop, [create the plan in the panel](#create-a-home-plan-in-desktop).
For the CLI, create a separate private `home.json` in a dedicated local directory using
the permissions above. Copy the plan's exact `updated_at` into
`plan_updated_at` and copy its `proxy_type`. Include the initial address
and approve each address individually with `true`. Choose 2–8 distinct
public IPv4 addresses, 1–16 moves and an expiry at most seven days after
approval. Replace all example values, including the reserved addresses.

```json
{
  "schema": "webshare-home/1",
  "approved_at": "2026-12-16T10:00:00Z",
  "expires_at": "2026-12-19T10:00:00Z",
  "max_moves": 2,
  "plan_id": 71,
  "plan_updated_at": "2026-03-01T10:00:00Z",
  "proxy_type": "dedicated",
  "monthly_price_usd": 9.99,
  "additional_cost_usd": 0,
  "owned_authorization": {
    "id": 42,
    "ip_address": "192.0.2.1",
    "created_at": "2026-03-01T10:00:00Z",
    "last_used_at": null
  },
  "exclusive_ips": {
    "192.0.2.1": true,
    "192.0.2.2": true
  }
}
```

### Create a home plan in Desktop

1. Connect your own Webshare account through **Sources → Providers** using
   the **system password store**. Open **Webshare → Webshare home IP
   authorization** in private. Opening this panel only reads local state.
   It never asks for an API key or a path.
2. On first use, copy your plan ID and the ID of your own IP authorization
   from the Webshare dashboard. Enter 2–8 distinct public IPv4 addresses,
   one per line. Include the authorized address and your current public IP.
   Desktop never adds an observed address for you. Choose 1–168 hours from
   review and 1–16 moves, counting every return.
3. Select **Read Webshare details**. Desktop checks the active paid plan,
   price, unlimited IP authorizations, complete list, your individual
   record and public IP directly over HTTPS. This step uses only GET
   requests and creates no files. If either address is missing or another
   record uses a listed IP, review the addresses and dashboard.
4. Check the plan revision, price, authorization, all addresses, UTC expiry
   and move limit. Confirm exclusive ownership, no other use and zero extra
   cost independently. Type the displayed `IPS` and `SAVE` phrases within
   two minutes and select **Confirm and save local plan**. Editing a field
   requires another review. Saving rechecks Webshare and the connected
   credential, verifies the reviewed file's SHA-256 and creates the file
   atomically. **Saving starts no monitoring or moves.**

Desktop keeps the private plan at `~/.proxy-workbench-webshare/home.json`
outside Desktop backups. On POSIX, the new folder uses mode `0700` and
the file uses `0600`. Keep the original file, state and markers together
if you also use the CLI. Desktop never overwrites an existing plan,
including an expired or revoked plan. If the file is missing but Webshare
markers remain, creation is blocked. Preserve the files and
[check the dashboard](#if-interrupted).

### Run a home plan in Desktop

1. Open the same panel and verify the addresses, price, plan, expiry and
   moves left. Choose the interval and **Consecutive matching checks before
   each move**. Leave **2** for the original behavior or choose **3–10** to
   [wait for a stable connection](#wait-for-a-stable-home-connection).
   With 3–10 checks you can also [keep matches across
   restarts](#resume-matching-checks-in-desktop).
   Select **Check with Webshare** for a fresh read-only check. To
   [verify a lost removal reply at the next
   poll](#verify-a-lost-reply-on-the-next-poll), first tick **Verify
   interrupted move · Automatic refresh while Workbench runs**. The box is
   off by default. You can inspect and revoke a local approval without
   unlocking the store.
2. Verify the current authorization and observed address. Type both displayed
   `IPS` and `MAINTAIN` phrases within two minutes, then select **Start approved
   moves**. First enrollment must finish within ten minutes of the initial
   plan review (`approved_at`). Desktop checks the connected account and the
   live preview again. Only observations after you start count toward a move.
   Changing the interval, count or either checkbox clears the preview.
   With three matches and a 60-second interval, a new series takes at
   least two minutes. Two saved matches can let the first check after
   confirmation complete a move.
3. The panel updates local status every three seconds while running.
   It shows consecutive matches for a new IP and the required count.
   Refreshing this panel does not poll Webshare or increase the count.
   Leaving the page keeps the run active. **Pause moves** or quit Desktop
   to stop. A restart needs a fresh review and both confirmations. **Revoke
   this plan** permanently blocks the approval locally, including for the CLI
   using this folder. Neither action can cancel a request already sent.
   If a write is uncertain, [check the dashboard](#if-interrupted).
   For a lost removal reply you can
   [verify the interrupted move in Desktop](#verify-an-interrupted-home-move).

If a check fails, verify the plan file, system account and provider state
before trying again. A changed or disconnected account stops further moves
during a run. The rules for limits, delays and markers below apply to both
interfaces.

### Run a home plan in a terminal

Preview first. Complete initial approval within ten minutes of
`approved_at`. Keep the second command running in a private terminal.

```sh
python -m proxy_workbench provider-allowlist --snapshot home.json --maintain-ip
python -m proxy_workbench provider-allowlist --snapshot home.json --maintain-ip --apply --interval 300
```

Read the preview and type both displayed phrases. `IPS` lists each
approved IP in file order. `MAINTAIN` confirms the plan, current record
ID, remaining moves, expiry and poll interval. No more prompts appear
during that run. By default, moves require two consecutive matching Webshare
observations at least one interval apart, followed by a fresh check of the
individual record, complete list, public IP, plan revision, price and
capacity. Each verified move uses the add-first sequence above. Only the
verified new ID can become the next owner record. A return costs one move.
Usage timestamps may advance between idle polls. A change during a pending
move, an unapproved IP, another authorization for a listed IP or a changed
list of record identities stops the command.

The interval defaults to 300 seconds and accepts 60–86400. Add `--checks N`
to cap polls for one run, including its preview. Exit 0 reports `monitoring`
for no move, `pending` for an unconfirmed change or `verified` for
a completed move. Check `remaining` for the plan's unused moves. The
command stops at zero. Expiry stops further writes with `stale_snapshot`.

**Pause and resume.** Press Ctrl+C between polls. Repeat the same command,
enter your key and confirm both phrases again. Keep the original file
unchanged. Each launch starts a fresh series unless you opted in to
[resume matching checks](#resume-matching-checks-in-the-terminal).
No key or typed confirmation is saved. The private sibling `webshare-*.home.json` holds
fingerprints, the sequence of authorization IDs and any saved retry
deadline. Once enrolled, an HTTP 429 during maintenance saves a wait that
survives restart. Respect `wait_seconds` even during preview or enrollment.
Each attempted move also uses the one-shot `.sync.json` marker described
above. Keep all files together. Never edit, roll back or copy the state.
The safeguards are local to this directory and depend on its integrity.

**Revoke permanently.** Run this in the same directory, even while the
first terminal is waiting. It writes a local `.revoked` marker and requires
no key. A successful command returns `revoked`.

```sh
python -m proxy_workbench provider-allowlist --snapshot home.json --revoke-ip
```

The running command checks revocation before each poll and each write.
Revocation cannot cancel an in-flight request or undo a completed move.
It leaves the current Webshare authorization in place. If interrupted
during a move or if a claim blocks restart, check the dashboard before
acting. No interrupted write is repeated. For a new plan, review the live
record again and use a fresh approval time.

### Wait for a stable home connection

If your router briefly switches to a backup connection, choose 3–10
consecutive matching checks in Desktop before the preview or use
`--stable-polls N` with `--maintain-ip` in the terminal. Both connections
must have exclusively owned addresses already approved in the home plan.
In the terminal, omit `--apply` and `--interval` for a read-only preview.

```sh
python -m proxy_workbench provider-allowlist --snapshot home.json --maintain-ip --apply --stable-polls 3 --interval 60
```

Check the extra `STABLE 3` in the `MAINTAIN` phrase, before `VERIFY` if
enabled. With A authorized, readings B, B, A, B, B, B move access to B
only on the sixth poll, after the usual fresh checks. Returning to A
clears the count. Switching to another approved destination starts its
count at one. Neither reset spends a move. With the default two checks,
a switch during a pending move still stops the run in both interfaces.
The first check after starting must still match the approved preview
in Desktop. A switch during the final checks always stops the move.

An unapproved IP, a failed observation or a change to the plan or list
during the count, including usage timestamps, still stops maintenance.
If `--checks` ends mid-count, `pending` reports `matches` and `required`.
By default the count lasts only for this run. After a pause or restart,
select the count again and confirm a fresh preview. The plan keeps its
original expiry, remaining moves and any saved retry deadline. Verifying
an interrupted move supplies no readings for the next move. Each move,
including a return, needs a full series.

### Resume matching checks in Desktop

1. Choose 3–10 checks. Select **Keep matching checks after a pause or
   restart** before **Check with Webshare** on the first run. Confirm both
   phrases, including `STABLE 3 RESUME 0` for a new series of three.
2. Select **Pause moves** or quit between checks. Reopen **Webshare home IP
   authorization**. Desktop displays the saved count and restores the interval
   and required count. Opening the panel reads local status only.
3. Select **Keep matching checks** again and match the previous **Verify
   interrupted move** setting. Both boxes start unchecked. If the interval
   has not elapsed, wait the displayed number of seconds and select **Check
   with Webshare** again. No check runs automatically after a restart.
4. Review the current IP and the number of earlier matches Desktop can use.
   Confirm both phrases again. With `STABLE 3 RESUME 2`, the first matching
   check after confirmation can trigger a move. Desktop still checks the
   individual record, plan, full list and public IP again before writing.

A preview adds no matches. Cancel a matching review to keep the original
count, or start a confirmed run with **Keep matching checks** off to clear
it. A failed check can clear saved progress. If the gap exceeds two
intervals, start a fresh series. If this happens during confirmation,
repeat the preview. Desktop and the CLI use the same private progress
file and [timing and safety checks](#resume-matching-checks-in-the-terminal).
If the earlier run used extra read attempts, select the displayed number
again in Desktop or pass the same `--retry-reads` value in the terminal.

### Resume matching checks in the terminal

Add `--resume-polls` **from the first run** to save each confirmed partial
series in the private `webshare-*.home.json` file. It works only with
`--maintain-ip --apply --stable-polls N` for 3–10 checks. To stop after two
checks and continue the same series later, run these commands separately.

```sh
python -m proxy_workbench provider-allowlist --snapshot home.json --maintain-ip --apply --stable-polls 3 --resume-polls --interval 60 --checks 2
python -m proxy_workbench provider-allowlist --snapshot home.json --maintain-ip --apply --stable-polls 3 --resume-polls --interval 60 --checks 1
```

On **each** launch enter the key, review the fresh observation and type
both phrases within two minutes. The second phrase includes
`STABLE 3 RESUME 0` on first use. If two earlier readings still match,
it includes `STABLE 3 RESUME 2` before any `VERIFY`. The new reading can
complete the series immediately after confirmation. The CLI then rechecks
the individual record, full list, plan and public IP before writing.
Cancelling a matching review leaves the earlier count unchanged.

- Keep the same plan file, account, interval, required count, verification
  and read retry settings. You can change `--checks` between runs.
  `poll_settings_changed` stops the command before asking for a key.
  To start over, confirm a run without `--resume-polls`. A read-only
  preview adds no matches.
- Press Ctrl+C **between checks**. An early restart waits out the interval.
  A gap longer than two intervals starts over. The CLI compares system and
  monotonic clocks. A rollback or inconsistent elapsed times can stop the
  run with `clock_changed` or force a fresh series. Check the system time.
  No time spent offline counts as an observation.
- Use one process per snapshot. A second process reports `watch_busy`.
  The saved count is tied to the original plan, current record, destination
  and exact authorization list. A failed or interrupted check can clear it.
  Expiry, revocation, move limits and provider delays still apply. Once a
  move starts, the count cannot authorize another attempt. For a lost reply,
  follow [the interruption instructions](#if-interrupted).

### Verify a lost reply on the next poll

Select the checkbox before the Desktop check or start the CLI with this
option. The second confirmation phrase includes `VERIFY`. In Desktop,
selecting extra attempts adds `RETRY N` after `VERIFY`. This choice lasts
only for the current run.

```sh
python -m proxy_workbench provider-allowlist --snapshot home.json --maintain-ip --apply --verify-on-poll --interval 300
```

If the connection drops during removal or the final read, maintenance
shows the unconfirmed removal and uses the next poll for **GET requests
only**. It checks the saved claim, new record, public IP, plan and exact
final list as in [manual verification](#verify-an-interrupted-home-move).
A match counts one move. Desktop shows **Move verified** and the updated
balance. The CLI reports the number of such matches in `reconciled`.
If moves remain, the same approved run continues at the chosen interval.
Any further move needs a fresh series of matching polls.

Each verification attempt consumes one poll from `--checks`. A lost
creation reply, a mismatch, HTTP 429 or exhaustion of the checks ends
the run. A connection loss during verification also ends the run unless
you enable [bounded read-only retries](#retry-verification-on-an-unstable-connection).
No write is retried. Respect any `wait_seconds` and check
the dashboard.

After a restart, the CLI command above first checks any saved removal.
You can limit that run to one poll with `--checks 1`. If more polls and
moves remain, check the fresh preview and enter both phrases again
before new moves can start. In Desktop, verify a pending move manually
after a restart and start a fresh run separately.

### Recover an interrupted home addition

If a home move stopped with `add_unconfirmed` or `added_no_delete`, stop
maintenance, keep the plan, private state and claim together, and respect
any `wait_seconds`. Check the dashboard from the approved new IP.

**In Desktop**, open **Sources → Providers → Webshare → Webshare home IP
authorization**. With the saved addition and original claim in place,
select **Check interrupted addition** and confirm the read. This works
after a restart. Desktop only sends GET requests. It shows both IDs and
the new IP if they match the saved creation reply and full list. If the
address is missing or its creation cannot be confirmed, keep the files
and check Webshare. Never submit the addition again. None of these checks
removes an entry, starts monitoring or uses a move. The separate terminal
step below is required to finish a confirmed addition.

**In a private terminal**, use the same account. For a Desktop plan substitute
`~/.proxy-workbench-webshare/home.json` for `home.json`.

```sh
python -m proxy_workbench provider-allowlist --snapshot home.json --recover-add-ip
```

This sends GET requests only. Before adding an address, home maintenance
saves fingerprints of the target and complete original list. Once Webshare
returns a valid creation response, it saves a fingerprint of the expected
list including that exact new record. Recovery checks the plan, price,
current IP and full list twice and looks up the individual records.
Every row must match, including usage timestamps.

- `add_unproven` means the address appeared but the creation reply was
  lost or unusable. The same IP could have been added independently.
  `add_not_observed` means the address was absent from both reads.
  Both results leave the move blocked, even with `--apply`. Review the
  dashboard. Never repeat the creation to test its outcome.
- `no_pending_add` means there is no creation checkpoint. This includes
  older interruptions and moves that already reached the removal step.
  For a saved removal use [removal verification](#verify-an-interrupted-home-move).
- Only `preview` confirms a saved creation reply and matching live records.
  Verify both IDs, exclusive ownership and zero extra cost again before
  continuing.

```sh
python -m proxy_workbench provider-allowlist --snapshot home.json --recover-add-ip --apply
```

Type the displayed `FINISH` phrase with the plan ID, old ID, new ID and
new IP within the two-minute review. The command repeats the checks,
then removes **only the old ID** once. It never sends another creation
request. A verified final list counts one move and ends the command.
Start maintenance separately to use any remaining moves. If the removal
reply is lost, only read-only removal verification remains available.

### Verify an interrupted home move

If a home run reports `removal_unconfirmed` or stops during the final
check, Webshare may already have completed the move. Stop the run, check
the dashboard and wait out any `wait_seconds`. Keep the original plan,
private state and claim in place. Check from the approved new IP. If your
connection has already changed again, see
[verification after a home network switch](#verify-after-a-home-network-switch).

**In Desktop**, open **Sources → Providers → Webshare → Webshare home IP
authorization**. Refresh the local status after any wait. The panel offers
**Verify interrupted move** only for a saved removal with a valid claim
and a connected system account. Check that the old ID is gone and the new
ID belongs to your current public IP in the Webshare dashboard. Select the
button and confirm the plan and both IDs. Cancelling sends no request.
If the result is unavailable, refresh local status before taking any
further action. Verification never starts monitoring.

**In a terminal**, run this once. For a Desktop plan use
`~/.proxy-workbench-webshare/home.json`.

```sh
python -m proxy_workbench provider-allowlist --snapshot home.json --reconcile-ip
```

Both interfaces make **only GET requests to Webshare**. Before requesting removal, home
maintenance saves the verified new record ID and a fingerprint of the
expected final list. Verification checks the plan, public IP and complete
list twice, with a separate lookup of the new record between checks. The
old ID must be absent and every row must match, including usage timestamps.
An exact match returns `verified`, counts one move in the local state and
reports `remaining`. The old claim stays in place. To continue with unused
moves, start maintenance separately and confirm both phrases again.

If either entry is uncertain, both entries remain, the plan expired or was
revoked, or any row changed, verification cannot settle the move.
`no_pending_removal` means there is no saved removal to verify. This also
applies to lost creation replies, earlier versions without the fingerprint
and moves already counted. Keep the files and review the dashboard. Never
repeat a write to find out whether it succeeded.

### Verify after a home network switch

Suppose Webshare moved access from home A to home B, the removal reply
was lost and you are now at home C. Check in the dashboard that A is gone
and B has the expected new record ID. If C was already approved in the
same home plan and is still exclusively yours, you can verify the past
move from C. This also works after a return to A.

**In Desktop**, reopen **Sources → Providers → Webshare → Webshare home IP
authorization**. Opening or refreshing the panel reads local status only.
It cannot tell which network you are on until you request a check.

1. For a saved removal, review the plan and the old and new IDs. Under
   **Current network after a switch**, select your current public IPv4
   from the approved addresses. If you are still on B, leave **Still at
   the move destination** selected for [ordinary verification](#verify-an-interrupted-home-move).
   Stop if your current IP is absent from the plan.
2. After switching networks, type the displayed `VERIFY` phrase including
   the plan ID, both authorization IDs and your selected IP. Choose any
   [extra read attempts](#retry-verification-on-an-unstable-connection).
   Select **Verify interrupted move** and review the confirmation. Cancelling
   sends no request. Changing the network clears the phrase.
3. Desktop compares the public IP with your choice on both reads of every
   attempt. A mismatch leaves the move unconfirmed. Keep the files, refresh
   local status and check both records in Webshare. After a restart, choose
   the network and confirm again.
4. On an exact match, Desktop shows the authorized IP B, the observed IP C
   and the remaining moves. **Access stays at B.** Verification uses only
   GET requests, counts one move locally and leaves monitoring stopped.
   To move access to C with a remaining move, select **Check with Webshare**,
   [confirm a new run](#run-a-home-plan-in-desktop) and wait for fresh checks.

**In a private terminal**, use the same home plan. For a Desktop plan use
`~/.proxy-workbench-webshare/home.json`.

```sh
python -m proxy_workbench provider-allowlist --snapshot home.json --reconcile-ip --after-switch
```

After entering your key, check the plan ID, old ID and new ID in the
prompt. Type the displayed `VERIFY` phrase followed by a space and your
**current public IPv4**. Enter the address only at the prompt. Webshare
must observe that exact address on both reads. If you add `--retry-reads`,
the same address is required on every attempt. All checks on the saved
claim, plan, new authorization and complete final list still apply.

`verified` with `authorized_here: false` counts the move to B once.
**Access stays at B.** The command sends only GET requests and exits.
It cannot recover an addition or start another move. To move access to C,
start maintenance separately, confirm both phrases and wait for fresh
matching checks. If you are connected through B, use ordinary
`--reconcile-ip` without `--after-switch`.

### Retry verification on an unstable connection

If the connection drops again while checking a saved removal, you can
allow a limited number of extra checks. Use the original home plan and
the same approved new IP, including after a restart. If your network
changed, [select the current approved IP](#verify-after-a-home-network-switch)
before confirming. All attempts in that verification require the same IP.

**In Desktop**, zero extra attempts means one verification. Choose 1–9
extra attempts to allow up to 2–10 complete checks per interrupted move.

- For a pending removal, check both authorization IDs in the dashboard.
  Set **Extra verification attempts** and **Seconds between verification
  attempts** (60–86400, default 300). Select **Verify interrupted move**.
  Review the plan, both IDs, total attempts and interval before confirming.
  Desktop starts the first check immediately. An exact match uses one
  move from the same local balance as the CLI. Monitoring stays off.
- For an approved run, select the **Verify interrupted move** checkbox
  and extra attempts before **Check with Webshare**. Verification uses
  **Seconds between checks**. For two extra attempts, confirm the second
  phrase ending in `VERIFY RETRY 2`. Changing the options clears the
  preview. Each subsequent move still requires new matching checks.

The panel shows the attempt number, limit and pause after a disconnect.
Select **Stop verification** during a manual check or **Pause moves**
during monitoring to stop before the next request. Closing Desktop also
stops the run. Reopening the panel only reads local status. Confirm
verification again to continue. A changed credential during verification
stops the checks. No retry can create or delete an authorization.

**In the terminal**, to keep automatic maintenance running through a
second disconnect, include both verification options.

```sh
python -m proxy_workbench provider-allowlist --snapshot home.json --maintain-ip --apply --verify-on-poll --retry-reads 2 --interval 60 --checks 5
```

If the first two polls match and the removal reply is lost, the command
has three polls left to verify that move. A partially read response consumes a
poll. The command waits a minute and starts the entire verification
again if the retry budget, poll limit and approval period allow it.
The retry budget applies separately to each interrupted removal.
`read_attempts` counts all verification attempts in this run. The first
mismatch in the plan or list stops verification before the next request.
Check the dashboard before deciding whether to verify again.

If the command restarts with a pending removal, it verifies that removal
first. An exact match counts one move. Starting new moves after a restart
still requires a fresh preview and both phrases. Within an approved run,
the next move still needs a full series of new observations. Retries
never apply to ordinary observations, creation, or deletion.

To verify a single pending removal and exit, use this command. It allows
three attempts in total and cannot start maintenance.

```sh
python -m proxy_workbench provider-allowlist --snapshot home.json --reconcile-ip --retry-reads 2 --interval 60
```

The first full match counts the move once and ends this command. Both
commands accept 1–9 additional attempts with `--retry-reads`. Without it,
verification runs once. The interval defaults to 300 seconds and accepts
60–86400. Each verification attempt uses GET only.

Only a transport failure such as a timeout or interrupted response can
trigger another attempt. A mismatch, invalid response, HTTP error, changed
local files or a failed local save stops the run. A retry must fit before
plan expiry. Revocation during the wait blocks the next request. HTTP 429
preserves the provider delay across restarts. Respect `wait_seconds` before
trying again. If attempts run out, the saved removal remains available
for verification. The retry count applies only to this invocation.

## If interrupted

The JSON result contains fixed states and error codes. For a single move,
exit 0 means `preview` or `verified`. Exit 2 with `no_write` means no write
was issued in this invocation. During maintenance, exit 2 may also follow
earlier verified moves. Check `remaining` and the dashboard.
For exit 3 check the dashboard. For a home plan, check the saved
[addition](#recover-an-interrupted-home-addition) or
[removal](#verify-an-interrupted-home-move) before acting.

| State | What to check |
| --- | --- |
| `add_unconfirmed` | The new address may have been added. No delete was attempted. |
| `added_no_delete` | Both entries were seen after creation. The command stopped before sending a delete. |
| `removal_unconfirmed` | Check whether the old entry remains and confirm the new address before acting again. |

No error triggers another write, fallback or automatic cleanup. For HTTP 429,
wait at least [Webshare's documented minute](https://apidocs.webshare.io/#rate-limits)
and any longer delay specified by the provider. Never repeat a move blindly.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
