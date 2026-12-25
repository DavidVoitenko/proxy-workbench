# Resuming an interrupted API job

Use the original job ID to read `GET /v1/jobs/{id}?progress=true`. By default a [combined run](api.md) finishes collection before freezing its check queue in SQLite. Set `check_as_collected` to `true` to check committed members during collection. Several lists can be in flight during collection. The `phase` field identifies which part to resume.

| Phase | What survives a restart | What can repeat |
| --- | --- | --- |
| `collect` | Committed members, collection costs and the identities of fully processed lists | Unfinished lists and lists whose plan or local rules changed |
| `check` | The fixed queue, committed observations and check costs | Requests for items without a committed verdict |

For a run, read collection costs under `collect` and check costs at the top level. For a standalone collection, use the top-level counters. A new member consumes an item slot only once. A repeated download spends another request and more bytes.

Each progress poll reads the job, queue counts, event position and checkpoints from one SQLite snapshot. If a pause commits during the read, the next poll sees it. After resume, live costs can be absent until the worker saves a sample matching the new event sequence. An absent sample does not mean the job spent nothing.

Leave out `progress=true` when you only need the job state. A progress poll looks up both checkpoints by key and decodes the job scope once. The [polling tests](../../tests/proxies/jobs/test_api_progress_cost.py) check query counts and a concurrent pause without relying on a timing threshold.

The counts come from the current database snapshot on every poll. When all stored queue items belong to one job, the reader can count the index by page and subtract the other states to derive the pending count, or the done count for a finished job. If another job has items, the reader counts only the requested job's indexed state ranges. The [queue tests](../../tests/proxies/jobs/test_progress_counts.py) cover both paths, including a concurrent commit and a rollback.

In the default mode, if SQLite fails while saving the check queue, the phase stays at `collect` and `progress.total` stays at zero. The collected members and their costs survive. Resuming the job rebuilds the queue from the collection and skips fully processed, unchanged lists. Checks start only after the queue and the phase change are saved together.

## Checking as lists arrive

One job owns all batches. While the phase is `collect`, `progress.finished` can already be positive. The total can grow until the queue is sealed. The first batch includes eligible members already in the collection. During recovery the worker reads membership again and keeps the finished rows in the same journal. The in-memory cursor is never used to prove an item was committed.

Collection and checking share a wall-clock deadline. Their requests and bytes use separate limits. Changing the phase cannot renew either allowance. A stop at a search goal cancels unfinished reads. If a batch rolls back, only durable members and verdicts are reused. The worker preserves spent requests when SQLite can still write the recovery record. A failed final seal leaves the job paused, so resuming can seal it without replaying completed checks.

### Last check saved, phase still open

If the final queue update failed immediately after the last allowed
request or byte, resume the same paused job. A zero transport balance can
still allow the worker to finish and publish. It verifies the current feed
plan against the saved source cursor and checks that every queued item
has a committed measurement. It then rebuilds the result from the journal
without downloading lists or starting probes. The spent requests and bytes
remain charged.

A new eligible member can leave work pending. A new source, a missing
observation, an expired deadline or a service stop can also prevent
completion. The worker keeps these cases separate from a lost final
phase update. See the [recovery tests](../../tests/proxies/checks/test_run_resume140.py).

## Choose the right owner

For a CLI run, [repeat the original command](resume-collection.md). The API returns HTTP 409 for attempts to resume or retry a CLI batch. The CLI journal holds its request budget and its remaining batches. A background worker encountering a CLI batch queued by an older client puts it back on pause.

## Recover the same job

1. If a checkpoint write fails, check whether the data folder is writable and has free space. A worker that can still record the interruption pauses the job with `E_DATA_WRITE`. The last committed progress stays in place. The worker records the requests, bytes and time already spent, including the lost batch.
2. If the worker stopped abruptly or SQLite could not record the pause, restart the worker and wait for recovery to move the stale job from `running` to `paused`. Only charges committed before the interruption are known in this case.
3. For a paused job, send `POST /v1/jobs/{id}/resume` with an empty JSON object and a fresh idempotency key. Read the same job again to check the phase, progress and remaining budget. If the budget is exhausted the job can end as `partial`.

A pause during a streamed response can leave the downloaded prefix charged even when no new members were committed. HTTP 206 can contribute recognised addresses, but a byte range cannot replace the last complete list or provide its cache validators. The worker ignores older cached generations identified as HTTP 206 when deciding whether it can reuse an answer.

For example, if list A was committed and list B was rolled back, resuming an unchanged job downloads B again. Once the queue is fixed, resuming the checks skips both downloads and all previously committed verdicts. The worker cannot guarantee a single network request for work interrupted before commit.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
