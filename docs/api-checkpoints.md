# Resuming an interrupted API job

Use the original job ID to read `GET /v1/jobs/{id}?progress=true`. A [combined run](api.md) collects lists first, then fixes its check queue in SQLite. Several lists can be in flight during collection. The `phase` field identifies which part to resume.

| Phase | What survives a restart | What can repeat |
| --- | --- | --- |
| `collect` | Committed members, collection costs and the identities of fully processed lists | Unfinished lists and lists whose plan or local rules changed |
| `check` | The fixed queue, committed observations and check costs | Requests for items without a committed verdict |

For a run, read collection costs under `collect` and check costs at the top level. For a standalone collection, use the top-level counters. A new member consumes an item slot only once. A repeated download spends another request and more bytes.

If SQLite fails while saving the check queue, the phase stays at `collect` and `progress.total` stays at zero. The collected members and their costs survive. Resuming the job rebuilds the queue from the collection and skips fully processed, unchanged lists. Checks start only after the queue and the phase change are saved together.

## Choose the right owner

For a CLI run, [repeat the original command](resume-collection.md). The API returns HTTP 409 for attempts to resume or retry a CLI batch. The CLI journal holds its request budget and its remaining batches. A background worker encountering a CLI batch queued by an older client puts it back on pause.

## Recover the same job

1. If a checkpoint write fails, check whether the data folder is writable and has free space. A worker that can still record the interruption pauses the job with `E_DATA_WRITE`. The last committed progress stays in place. The worker records the requests, bytes and time already spent, including the lost batch.
2. If the worker stopped abruptly or SQLite could not record the pause, restart the worker and wait for recovery to move the stale job from `running` to `paused`. Only charges committed before the interruption are known in this case.
3. For a paused job, send `POST /v1/jobs/{id}/resume` with an empty JSON object and a fresh idempotency key. Read the same job again to check the phase, progress and remaining budget. If the budget is exhausted the job can end as `partial`.

A pause during a streamed response can leave the downloaded prefix charged even when no new members were committed. HTTP 206 can contribute recognised addresses, but a byte range cannot replace the last complete list or provide its cache validators. The worker ignores older cached generations identified as HTTP 206 when deciding whether it can reuse an answer.

For example, if list A was committed and list B was rolled back, resuming an unchanged job downloads B again. Once the queue is fixed, resuming the checks skips both downloads and all previously committed verdicts. The worker cannot guarantee a single network request for work interrupted before commit.
