# Repeating private checks

`proxy_workbench.personal_schedule.Schedule` repeats one saved check profile on a fixed list of your own accesses. It runs inside the desk's process and keeps nothing on disk. Closing the application discards every plan. Nothing is created on start: a plan exists only after an explicit, confirmed request.

The schedule never contacts a proxy or a site itself. Each run calls the desk's ordinary `check` action, so the desk applies the denylist, the profile cooldown, quarantine and its own service backoff.

## In the desktop app

Open **Sources → My proxies**. Save a profile under **Checks and profiles**, select up to 200 rows from its storage, then open **Schedules**. Choose an interval in minutes and **Create a schedule** next to the correct profile. Check the target and count before confirming. To stop a plan, use **Remove**. Closing a tab leaves the process running. Quit the app to discard all plans.

In [Eco mode](eco.md), a due private plan waits on confirmed battery power. Plans that become due during the same minute share one wait and one power recheck. Switching Eco mode on leaves a running check alone. Switching it off preserves any wait already in progress. A normal “unknown” power reading allows the check. If the power probe itself raises an exception, the scheduler retries the probe in one minute without sending a check.

Manual checks remain available. While a manual check is running, all due plans wait five minutes before trying again. A busy response from the shared queue during provider synchronization also defers all due plans together. The scheduler skips reading power and loading the access list during that wait. A completed scheduled run retains its own counters even if a manual check begins before the result is collected.

## Contract

```python
schedule = Schedule(desk, clock=time.time)   # desk is a PersonalDesk
schedule.action({...})                       # one request, returns a status dict
schedule.close()                             # drop all plans, stop the thread
```

`desk` provides a reentrant lock, per-job counters, worker identity and the ordinary list, check and stop actions. The keyword `background=False` disables the thread. The caller then drives runs with `run-due`, which is how the tests work. To simulate a clock correction, pass `clock` for calendar time and `monotonic` for elapsed seconds. With just one custom clock it drives both timelines.

| `action` | Fields | Effect |
| --- | --- | --- |
| `create` | `confirm: true`, `ids`, `storage`, `profile_id`, `interval_min` | Add one plan. The first run is due one interval later. |
| `list` | none | Return the status of every plan. |
| `delete` | `id` | Remove the plan. Only the worker started by this plan can be stopped. |
| `run-due` | none | Finish a completed run, or start at most one due plan. |

Each successful call returns `plans` and `thread`. `create` also returns `created`, and `run-due` returns `started` and `finished`. Refusals raise `PersonalError` with a fixed code:

| Code | Reason |
| --- | --- |
| `confirmation_required` | `confirm` is not literally `true`. |
| `select_storage` | `storage` is neither `session` nor `file`. |
| `invalid_interval` | `interval_min` is not an integer from 15 to 10080, or is shorter than the profile's own cooldown. |
| `invalid_selection` | IDs are empty, duplicated, missing, expired, pending deletion, from another storage, or more than 200. Also an unknown profile or plan ID. |
| `vault_locked` | The encrypted file is locked. |
| `plan_exists`, `plan_limit` | The same profile and IDs already have a plan, or 20 plans exist. |
| `invalid_request` | Unknown action or extra fields. |
| `unavailable` | The schedule is closed. |

The plan keeps the IDs exactly as given. It never adds other accesses, even from the same provider or storage.

## Before every run

The schedule reads the desk listing and pauses the plan instead of checking when any of these holds:

| Reason | Condition |
| --- | --- |
| `vault_locked` | The file storage is locked, or was locked and unlocked again since the plan was created. |
| `profile_changed` | The saved profile was deleted or its rules changed. |
| `selection_changed` | A selected access was deleted or moved. |
| `revision_changed` | A password was rotated, or an access expired or became unavailable. |
| `auth_failed` | The last result of a selected access is a rejected or missing login. |

A paused plan stays paused. Unlocking the file, restoring the profile or fixing the login does not restart it. Delete it and create a new plan. If the file was relocked before the last result was collected, that result can still update the counters. The plan stays paused with no next run.

## Results and backoff

Reopen **Schedules** to refresh the next due time, previous run counters and the reason for a pause. A rejected request or a network failure can end a run before the desk records any completed checks.

| Desk result | Schedule response |
| --- | --- |
| Run completed | The next run is due one interval after the run finished. |
| `target_unavailable` (HTTP 429 or 503), `network_down`, `unavailable` | The next run waits `interval × 2^n`, capped at seven days, where `n` is the number of consecutive failed runs. A later valid `Retry-After` takes precedence. A completed run resets `n`. |
| `vault_locked`, a login failure on a selected access | The plan pauses. |
| `busy` (another check or provider sync) | The plan waits five minutes. |
| `interval_active`, `disconnect_first` | The plan waits one more interval. |
| `invalid_selection`, `invalid_record`, `invalid_target`, other codes | The plan pauses. |

### Quarantine

After three confirmed proxy failures in a row, an access in a confirmed plan can be checked again at the first scheduled run at least **four plan intervals** after its last recorded check. A 15-minute plan waits at least an hour. Each failed recovery starts another wait. A successful check clears quarantine and restores the normal cadence. Other eligible accesses keep their usual interval.

The scheduler checks only selected accesses against the saved target. No plan means no automatic recovery. A rejected login pauses the plan. A quarantined access marked blocked or denied locally requires a manual review. Scheduled runs skip entries at their recorded traffic limit, including reserved usage. Provider concurrency limits, service delays, profile cooldowns and vault checks still apply.

Overlapping plans share a recovery wait for the same access revision, even if a service refusal or network failure left its recorded check time unchanged. This extra wait is held in memory while a plan includes the revision. The displayed next run is the plan's next opportunity. Individual accesses can remain ineligible then.

### Sleep and clock changes

Runs missed while the computer slept are not replayed. Each overdue plan gets one opportunity to run. The oldest eligible original deadline goes first, including after several plans shared a battery or busy wait. This lets a different overdue plan run when mains power returns only briefly. Every start still requires the current vault, profile and access revisions to match. Restarting the app discards plans and resets Eco mode.

The scheduler keeps the original due time in `next_at`. When a delay applies, the desktop takes the later of `next_at` and `backoff_until` as the earliest next attempt. One scheduled run must finish or be cancelled before the next can start. The 60-second gap and the one-minute power wait use elapsed time, so moving the clock forward cannot consume them. On platforms that stop the elapsed-time clock during sleep, part of that minute may remain after waking.

If the system clock moves back during a check, the finish or cancellation time cannot precede the last time the scheduler observed that check running. The calendar deadline, service backoff and gap keep this lower bound. If the clock stays behind, the wait can be longer.

## Thread

No thread exists until a plan is active. One daemon thread then wakes when a plan is due, at most every 60 seconds, and every 2 seconds while a run is in progress. The thread exits when no active plan remains or `close()` is called. Unexpected errors pause the active plans and are logged; they are not retried.

## Status privacy

The status contains the plan ID, storage, state, pause reason, interval, number of accesses, due times, failure count and the last result as counts and an error code. Profile names, provider labels, notes, hosts, logins and target URLs are never included. Access IDs and the profile ID are included only for active plans whose storage is open: always for `session`, and for `file` only while the file is unlocked.

## Integration

The desktop uses one scheduler per private desk and closes it before releasing the vaults. The authenticated desktop endpoint `POST /api/personal/schedule` accepts only `create`, `list` and `delete`. The internal clock action `run-due` is unavailable over HTTP. Plans store a digest of the profile rules. The scheduler fetches the actual profile again before each run.

The module detects a relocked file by the identity of `desk._file`, because the desk has no public lock counter.
