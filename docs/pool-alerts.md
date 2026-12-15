# Local health alerts for the active publication

Use this optional Python command to watch how many addresses in the active publication can still be used. It runs separately from the GUI, scheduler and exporter. It never runs other programs, shows desktop notifications or contacts external services. Optionally, it posts alerts to a local HTTP receiver, such as an n8n Webhook on the same machine.

The GUI threshold and alerts are stored in the browser and are separate. Set the command's threshold with `--min`.

## Check once

Point `--data` at the existing Workbench data directory, one level above `exports/`.

```sh
python -m proxy_workbench.pool_alerts --data ./data --min 5 --once
```

The command reads `exports/current.json` and verifies the matching generation's status, file sizes and checksums. It counts rows whose `valid_until` is later than the current time. Rows without a recorded deadline are not counted. If the publication's own `expires_at` has passed, the count is 0. Rows therefore expire on schedule even when no new publication arrives.

Each check has one of four states:

| State | Meaning |
| --- | --- |
| `healthy` | At least `--min` addresses are available. |
| `below` | Fewer than `--min` addresses are available. This includes an empty publication and a fully expired one (`available` is `0`). |
| `unavailable` | No active publication exists, its generation folder is missing, or it can't be read. `available` is `null`. |
| `corrupt` | The pointer, status, manifest or a file fails verification. `available` is `null`. |

Without `--once`, the command checks every 30 seconds until you press Ctrl+C. Use `--interval SECONDS` to change this. The minimum is 5. While watching, it prints a `status` line only when the state or count changes.

## Alerts and saved state

The command stores its alert state in `pool-alerts.json` in the data directory. It holds the last state and count, the threshold, timestamps and any queued deliveries. It stores no addresses, generation names, paths or webhook settings. One process per data directory can hold `pool-alerts.lock`. A second process exits with `local_state_error`.

- **First run.** If no state file exists, the command prints `first_run`. A healthy first reading becomes the `baseline`, with no alert. An unhealthy first reading raises an `alert` immediately, with `previous` set to `null`.
- **Change.** A move from `healthy` to `below`, `unavailable` or `corrupt` raises `alert`. A move between two unhealthy states also raises `alert`. A return to `healthy` raises `recovered`.
- **Deduplication.** A repeated reading in the same state raises nothing, even if the count changes within `below` or a new publication appears.
- **Reminder.** While the state stays unhealthy, a `reminder` is raised at most once an hour. This also applies with `--once` from a scheduler. No reminder is queued while an alert for the same state is still waiting for delivery.

Changing `--min` between runs applies to the next reading and can raise an alert or recovery.

An unreadable or invalid state file stops the command with exit code 2 instead of resetting it silently. To start over, stop the command and rename `pool-alerts.json`. The next run is then a first run.

Example output:

```json
{"result": "status", "state": "below", "available": 1, "minimum": 5}
{"result": "alert", "state": "below", "previous": "healthy", "available": 1, "minimum": 5}
```

## Send alerts to a local receiver

Delivery is off unless you pass `--send`. It reuses the loopback sender from [export events](export-events.md) with its own variable.

1. Configure a local receiver to accept POST and reply promptly with a 2xx status.
2. Set `PROXY_WORKBENCH_POOL_ALERT_WEBHOOK` in the command's environment using your secret manager. The value must have the form `http://127.0.0.1:PORT/path`. It follows the same rules as `PROXY_WORKBENCH_EXPORT_WEBHOOK`: a numeric loopback address and port, no hostnames, credentials, URL escapes or fragments. The sender ignores proxy settings and never follows redirects. Never put the URL on the command line.
3. Run with `--send`:

```sh
python -m proxy_workbench.pool_alerts --data ./data --min 5 --send
```

The request body contains only states, counts and Unix timestamps in seconds:

```json
{"event": "alert", "state": "below", "previous": "healthy", "available": 1, "minimum": 5, "since": 1700000000, "at": 1700000000}
```

`event` is `alert`, `reminder` or `recovered`. `since` is when the current state began. Bodies never contain addresses, names, keys, file paths or error details.

### Delivery rules

- Each event is saved to the queue in `pool-alerts.json` before the first request. It keeps a random `Idempotency-Key` for all of its attempts, across restarts.
- Events are sent in order. A transport failure, lost response or any non-2xx status, including a redirect or 429, keeps the event queued. It is retried after 30 seconds, then with doubling delays up to one hour. Later events wait behind it. Each run makes at most one attempt per event.
- The receiver can accept a request before the sender records success. A lost response therefore resends the same event with the same `Idempotency-Key`. Deduplicate on that header before triggering downstream actions. Exactly-once delivery is not guaranteed.
- The queue holds at most 16 events. If it overflows, the oldest are dropped and the command prints `dropped` with the total count.
- Without `--send`, events are printed only and nothing is queued. Events already queued stay in the file until the next run with `--send`.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | The check finished. The health state is in the output, not in the exit code. |
| 1 | `--once --send` finished with an event still queued, after a failed attempt or while waiting for a retry. |
| 2 | Invalid arguments, an invalid webhook setting, a missing data directory, a lock held by another process or an invalid state file. |
| 130 | Interrupted. |
