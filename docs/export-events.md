# Local export events for n8n

Use this optional Python command with a local HTTP receiver. It runs separately from the GUI, scheduler and exporter. It never runs shell commands or installs an n8n node.

## Preview without sending

Point `--data` at the existing Workbench data directory, one level above `exports/`. Run this from an installed Python package or a source checkout with its dependencies available.

```sh
python -m proxy_workbench.export_events --data ./data --once
```

This reads the active publication and prints a JSON preview. It makes no requests and writes no receipt, even if a webhook is configured. Without `--once` the command watches for changes every three seconds. Stop with Ctrl+C.

## Enable local delivery explicitly

1. Configure a local n8n Webhook to accept POST and reply promptly with a 2xx status. Use a receiver you control on the same machine and in the same network namespace as this command.
2. Set `PROXY_WORKBENCH_EXPORT_WEBHOOK` in the sender’s environment using your secret manager. The required form is `http://127.0.0.1:PORT/path`. The port is mandatory. Path segments and optional `?name=value&name=value` fields accept letters, digits, dot, underscore, tilde and hyphen. Hostnames, embedded credentials, URL escapes and fragments are rejected. The sender ignores proxy settings and never follows redirects.
3. Review the preview first. The following command **sends the current eligible publication immediately** if it has no successful receipt. Omit `--once` for ongoing delivery.

```sh
python -m proxy_workbench.export_events --data ./data --send --once
```

The request body contains only these numbers. The timestamp is Unix seconds. Counts describe the publication when written. They do not measure availability now.

```json
{"published_at":1700000000.0,"scope_candidates":100,"checked":100,"passed":12,"exported":10}
```

Use the body’s `exported` count in an n8n condition, for example to flag a published list with fewer than five members. A filter or export cap can change that number. Keep the receiver's request logs private. The path or query can contain a secret. The sender stores neither the URL nor response content.

## Delivery rules

- The command follows `exports/current.json` and verifies the matching generation’s status, file sizes and checksums. It ignores loose files, diagnostic pointers and selections. Completed sweeps, including empty results, and runs that reached their goal qualify. Stopped or budget-limited runs are skipped. Invalid local state fails closed.
- The active pointer is a snapshot, not an event queue. Intermediate publications can be missed while the watcher is stopped, polling or busy. There is no replay of archived generations.
- One sender can hold `export-events.lock` per data directory. Each generation has a receipt in `export-events.sqlite3` after an attempt. It records a hash of the generation name, timestamps, attempt number, HTTP status (0 for a transport failure) and successful delivery time when applicable. Successful receipts apply across restarts and changes of destination.
- A dropped connection or 5xx triggers up to three attempts with one- and two-second delays. Socket operations time out after five seconds. A superseded generation is not retried. A redirect, 429 or another non-retryable response stops delivery immediately. After a 429, respect the receiver’s retry policy before restarting.
- The receiver can accept a request before the sender records success. Deduplicate using the stable `Idempotency-Key` header before triggering downstream actions. Exactly-once delivery is not guaranteed.

Exit codes are 0 for a successful inspection or delivery, 1 for a failed delivery, 2 for invalid configuration or local state, and 130 for interruption.
