# Repeating private checks

`proxy_workbench.proxies.own.schedule.Schedule` repeats one saved check profile on a fixed list of your own accesses. The timer runs inside Desktop and ends when the application closes. A plan requires an explicit, confirmed request. File schedules keep their selections, unfinished entries and service delay across restarts.

The schedule never contacts a proxy or a site itself. Each run calls the desk's ordinary `check` action, so the desk applies the denylist, the profile cooldown, quarantine and its own service backoff.

## In the desktop app

Open **Sources → My proxies**. Save a profile under **Checks and profiles**, select up to 200 rows from its storage, then open **Schedules**. Choose an interval in minutes and **Create a schedule** next to the correct profile. Check the target and count before confirming. To stop a plan, use **Remove**. With the original vault open, removal also drops the saved plan and its unfinished queue. Recorded results and a site's Retry-After remain in effect. Closing a tab leaves the process running. Quitting the app stops all plans.

In [Eco mode](../gateway/eco.md), a due private plan waits on confirmed battery power. Plans that become due during the same minute share one wait and one power recheck. Switching Eco mode on leaves a running check alone. Switching it off preserves any wait already in progress. A normal “unknown” power reading allows the check. If the power probe itself raises an exception, the scheduler retries the probe in one minute without sending a check.

Manual checks remain available. While a manual check is running, all due plans wait five minutes before trying again. A busy response from the shared queue during provider synchronization also defers all due plans together. The scheduler skips reading power and loading the access list during that wait. A completed scheduled run retains its own counters even if a manual check begins before the result is collected.

The [temporary device timer](../vpn/vpn-personal.md#recheck-only-during-this-links-lifetime)
is available separately from a confirmed, active subscription. It can
run at ten-minute intervals until the original link expires. It is never
added to saved plans. The usual minimum and restart rules below refer to
ordinary schedules.

## Restore a file schedule

Confirming **Create a schedule** saves the full ordered selection, profile ID, rule and access fingerprints and interval in the encrypted file. The file can hold 20 schedules, including those waiting for confirmation. Desktop can have up to 20 active or paused timers in memory across both stores.

1. After reopening Desktop, unlock the same file. Open **My proxies → Schedules** and look under **Saved schedules · timers off**. Each plan appears separately. Expand its selection to check the rows. Check the target, interval, unfinished count and any saved wait.
2. **Restore selection** is optional. It clears filters, replaces the checked rows in the table and fills the schedule interval. This leaves the timer off.
3. Choose **Resume** on the plan and confirm the target, count and interval. The timer always uses that plan’s complete original selection, regardless of the current table selection. Other plans remain off. Closing a confirmation leaves the timer off.
4. A restricted schedule waits until you approve the network again under **Trusted networks**. Only the requirement for approval survives. Network identities, grants, keys and passwords are never copied into a schedule.

**Delete saved plan** discards one inactive selection and its unfinished queue, including stale entries. Existing checks, history and service delays stay intact. Removing a paused timer after locking the original file only clears the in-memory timer. Unlock the original file to manage its saved selection.

## Contract

```python
schedule = Schedule(desk, clock=time.time)   # desk is a PersonalDesk
schedule.action({...})                       # one request, returns a status dict
schedule.close()                             # drop timers, stop the thread
```

`desk` provides a reentrant lock, per-job counters, worker identity and the ordinary list, check and stop actions. The keyword `background=False` disables the thread. The caller then drives runs with `run-due`, which is how the tests work. To simulate a clock correction, pass `clock` for calendar time and `monotonic` for elapsed seconds. With just one custom clock it drives both timelines.

| `action` | Fields | Effect |
| --- | --- | --- |
| `create` | `confirm: true`, `ids`, `storage`, `profile_id`, `interval_min` | Add one plan. The first run is due one interval later. |
| `list` | none | Return the status of timers in this process. |
| `list` | `saved: true` | Also return `saved` for the open file. No timer is created. |
| `create` | `confirm: true`, `saved` containing the reviewed token | Revalidate and arm one saved timer. |
| `delete` | `confirm: true`, `saved` containing the reviewed token | Remove one inactive saved selection and queue. |
| `delete` | `id` | Remove the plan. Only the worker started by this plan can be stopped. |
| `run-due` | none | Finish a completed run, or start at most one due plan. |

Each successful call returns `plans` and `thread`. `create` also returns `created`, and `run-due` returns `started` and `finished`. Refusals raise `PersonalError` with a fixed code:

| Code | Reason |
| --- | --- |
| `confirmation_required` | `confirm` is not literally `true`. |
| `select_storage` | `storage` is neither `session` nor `file`. |
| `invalid_interval` | `interval_min` is not an integer from 15 to 10080, or is shorter than the profile's own cooldown. |
| `invalid_selection` | IDs are empty, duplicated, missing, expired, pending deletion, from another storage, or more than 200. Also an unknown profile or plan ID. |
| `vault_locked`, `vault_changed` | The encrypted file is locked or changed on disk. |
| `check_selection_changed` | The reviewed token, unfinished queue or saved membership no longer matches. Refresh the list. |
| `plan_exists`, `plan_limit` | The same profile and IDs already have a plan, or 20 plans exist. |
| `invalid_request` | Unknown action or extra fields. |
| `unavailable` | The schedule is closed. |

A new plan keeps the IDs exactly as given. A matching saved plan keeps its original order. Neither adds other accesses, even from the same provider or storage.

## Before every run

The schedule reads the desk listing and pauses the plan instead of checking when any of these holds:

| Reason | Condition |
| --- | --- |
| `vault_locked` | The file storage is locked, or was locked and unlocked again since the plan was created. |
| `profile_changed` | The saved profile was deleted or its rules changed. |
| `selection_changed` | A selected access was deleted or moved, or a pending entry has a newer measurement. |
| `revision_changed` | A password was rotated, or an access expired or became unavailable. |
| `auth_failed` | The last result of a selected access is a rejected or missing login. |

A paused timer never restarts by itself. After relocking the file, a fresh confirmation of the matching saved selection replaces its old paused timer. For a changed selection, remove the stale plan and review a new one. If the file was relocked before the last result was collected, that result can still update the counters. The plan stays paused with no next run.

## Continuing a scheduled check

A scheduled HTTPS check pauses when three distinct proxy hosts return the same 502 or 504 in a row within one minute. HTTP 429 or 503, or a valid future Retry-After on 502 or 504, pauses the check immediately. The same [network outage precautions](personal.md#continue-an-interrupted-manual-check) apply as for a manual check. The service pause leaves the affected entries unfinished and preserves their previous history. Successful responses already in flight can still count.

While the plan stays active, the next eligible run continues with the unfinished entries. Counters accumulate across attempts in this cycle. After the cycle finishes, the normal interval applies to the full selection again. A new measurement on an unfinished entry pauses the plan for review. Each continuation checks the entire approved selection, current profile, trusted network restriction, traffic and quarantine limits. The stricter of the original and current provider concurrency limits applies.

Session entries disappear on exit. For file entries, Desktop saves the eligible queue and provider limits in the encrypted file before the first request. During a long check the scheduler normally polls every two seconds. When progress changes, it saves results together with the unfinished queue, counters and earliest retry. If the file cannot be saved, the plan pauses and stops sending new requests.

After a crash, [review and resume the saved schedule](#restore-a-file-schedule). A request still in flight or a result not yet saved at the time of the crash may be sent again.

Older files may have an unfinished queue with only a digest of the full selection. To restore it, select the original accounts once and confirm **Create a schedule** with the original profile and interval. The queue retains its original dispatch order. This also saves the full selection for future restarts.

The first attempt waits at least one new interval and until any longer saved delay expires. Once you confirm the restored plan, moving the clock forward cannot shorten this wait.

## Results and backoff

Reopen **Schedules** to refresh the next due time, previous run counters and the reason for a pause. A rejected request or a network failure can end a run before the desk records any completed checks.

| Desk result | Schedule response |
| --- | --- |
| Run completed | The next run is due one interval after the run finished. |
| `target_unavailable` (HTTP 429, 503 or a qualifying 502 or 504), `network_down`, `network_uncertain`, `unavailable` | The next run waits `interval × 2^n`, capped at seven days, where `n` is the number of consecutive failed runs. A later valid `Retry-After` takes precedence. A completed run resets `n`. |
| `vault_locked`, a login failure on a selected access | The plan pauses. |
| `check_cooldown` | The site has a saved Retry-After in this storage. The plan waits for that deadline. |
| `busy` (another check or provider sync) | The plan waits five minutes. |
| `interval_active`, `disconnect_first` | The plan waits one more interval. |
| `invalid_selection`, `invalid_record`, `invalid_target`, other codes | The plan pauses. |

### Quarantine

After three confirmed proxy failures in a row, an access in a confirmed plan can be checked again at the first scheduled run at least **four plan intervals** after its last recorded check. A 15-minute plan waits at least an hour. Each failed recovery starts another wait. A successful check clears quarantine and restores the normal cadence. Other eligible accesses keep their usual interval.

The scheduler checks only selected accesses against the saved target. No plan means no automatic recovery. A rejected login pauses the plan. A quarantined access marked blocked or denied locally requires a manual review. Scheduled runs skip entries at their recorded traffic limit, including reserved usage. Provider concurrency limits, service delays, profile cooldowns and vault checks still apply.

Overlapping plans share a recovery wait for the same access revision, even if a service refusal or network failure left its recorded check time unchanged. This extra wait is held in memory while a plan includes the revision. The displayed next run is the plan's next opportunity. Individual accesses can remain ineligible then.

### Sleep and clock changes

Runs missed while the computer slept are not replayed. Each overdue plan gets one opportunity to run. The oldest eligible original deadline goes first, including after several plans shared a battery or busy wait. This lets a different overdue plan run when mains power returns only briefly. Every start still requires the current vault, profile and access revisions to match. Restarting the app ends active timers and resets Eco mode. An unfinished file queue remains available after confirmation.

The scheduler keeps the original due time in `next_at`. When a delay applies, the desktop takes the later of `next_at` and `backoff_until` as the earliest next attempt. One scheduled run must finish or be cancelled before the next can start. The 60-second gap, service backoff and the one-minute power wait use elapsed time within the running process, so moving the clock forward cannot consume them. On platforms that stop the elapsed-time clock during sleep, part of that minute may remain after waking.

If the system clock moves back during a check, the finish or cancellation time cannot precede the last time the scheduler observed that check running. The calendar deadline, service backoff and gap keep this lower bound. If the clock stays behind, the wait can be longer.

## Thread

No thread exists until a plan is active. One daemon thread then wakes when a plan is due, at most every 60 seconds, and every 2 seconds while a run is in progress. The thread exits when no active plan remains or `close()` is called. Unexpected errors pause the active plans and are logged; they are not retried.

## Status privacy

The ordinary timer status contains the plan ID, storage, state, pause reason, interval, number of accesses, due times, failure count and the last result as counts and an error code. Active plans with unfinished work also report a `pending` count. Profile names, provider labels, notes, hosts, logins and target URLs are never included. A timer shows access IDs and the profile ID only while active and with its storage open. A file timer hides those IDs after relocking.

The explicit `list` request with `saved: true` also returns inactive file schedules. Valid rows include ordered IDs, revisions, counts, interval, profile ID, any pending work and wait, and a flag for network approval. A stale selection carries a reason and omits the access IDs. The opaque review token binds that file unlock, selection and queue. Confirmation accepts no overrides. A locked file returns an empty saved list. The desktop joins this response with its current private listing to display names and addresses.

## Integration

The desktop uses one scheduler per private desk and closes it before releasing the vaults. The authenticated desktop endpoint `POST /api/personal/schedule` accepts only `create`, `list` and `delete`. The internal clock action `run-due` is unavailable over HTTP. Plans store a digest of the profile rules. The scheduler fetches the actual profile again before each run.

The module detects a relocked file by the identity of `desk._file`, because the desk has no public lock counter.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
