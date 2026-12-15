# Home dashboard metrics

Use this optional Python command to export a small health summary of the active publication. It writes three local files: JSON for a home dashboard, a Prometheus textfile and a shields.io endpoint. It runs separately from the GUI, scheduler and exporter. It doesn't send, publish or serve anything, open a listener or run new proxy checks.

The command reads `exports/current.json` and verifies the matching generation, as [pool alerts](pool-alerts.md) does. It counts rows whose `valid_until` is still in the future. For live gateway traffic, scrape the gateway's authenticated `/metrics` instead. See [gateway traffic](gateway-stats.md).

## Print a summary

Point `--data` at the existing Workbench data directory, one level above `exports/`.

```sh
python -m proxy_workbench.home_metrics --data ./data
```

```json
{"age_seconds": 600, "available": 12, "generated_at": 1700000600, "max_age_seconds": 86400, "minimum": 1, "published_at": 1700000000, "schema": 1, "state": "healthy"}
```

Use `--format prometheus` or `--format shields` to print another document.

## States

| State | Meaning |
| --- | --- |
| `healthy` | At least `--min` addresses (default 1) are unexpired, and the publication is at most `--max-age` seconds old (default 86400). |
| `stale` | The publication was read and verified, but it has too few unexpired addresses, has passed its own `expires_at` (`available` is `0`) or is too old. A publication time more than five minutes in the future also counts as stale. Then `age_seconds` is `null`. |
| `corrupt` | The pointer, status, manifest or a file fails verification, or the check fails. Counts and times are `null`. |
| `unpublished` | No active publication exists, or it can't be read. Counts and times are `null`. |

The output contains only the state, counts, thresholds and Unix timestamps in seconds. `age_seconds` and `available` describe the moment the summary was written. The output never contains addresses, URLs, countries, devices, names, file paths or error details.

## Save the files

Pass `--write` with a folder used only for these files. The command creates the folder if its parent exists. It refuses the data directory, a folder inside `exports/`, a folder that contains the data directory and a symbolic link.

```sh
python -m proxy_workbench.home_metrics --data ./data --min 5 --write ./home-metrics
```

| File | Use |
| --- | --- |
| `home-metrics.json` | The summary above, for a home dashboard that reads a local JSON file or URL |
| `proxy_workbench_publication.prom` | The node_exporter textfile collector |
| `shields-endpoint.json` | The shields.io [endpoint badge](https://shields.io/badges/endpoint-badge) schema |

All three files are written in full and then each one is replaced in a single step. Readers never see a partial file. Temporary files start with `.home-metrics-` and end in `.tmp`, so the textfile collector skips them. Files are readable by other local users.

A failed check is written as `corrupt` or `unpublished`, so an earlier `healthy` file is overwritten. If the data directory is missing, the files are overwritten as `unpublished` and the command exits with code 2. If the files can't be written, the command exits with code 1 and earlier files stay in place. Alert on the `generated_at` time to detect this case or a stopped schedule.

Run the command from a scheduler, such as cron or a systemd timer, at least as often as you expect new publications.

## Prometheus

Point the node_exporter textfile collector at the output folder. Metrics use the prefix `proxy_workbench_publication_`. They don't overlap the gateway's `proxy_workbench_gateway_` metrics.

| Metric | Meaning |
| --- | --- |
| `state{state="..."}` | 1 for the current state, 0 for the other three |
| `available` | Unexpired addresses |
| `published_timestamp_seconds` | When the publication was written |
| `age_seconds` | Publication age when the summary was written |
| `generated_timestamp_seconds` | When the summary was written |

Unknown values are omitted, not reported as 0 or NaN. Example alert expressions:

```text
proxy_workbench_publication_state{state="healthy"} == 0
time() - proxy_workbench_publication_generated_timestamp_seconds > 3600
```

## README badges

`shields-endpoint.json` follows the shields.io endpoint schema, for example `12 working · 10 min ago` in green. The other states show `stale` in orange, `check failed` in red and `not published` in grey. Use `--label` to change the label. It accepts up to 32 letters, digits, spaces, dots, underscores and hyphens.

The command doesn't host or upload the file. To show a badge in a README, publish the file to a public address yourself and pass it to `https://img.shields.io/endpoint?url=...`. The age text is fixed when the file is written, so update it on a schedule.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | The summary was printed or written. The health state is in the output, not in the exit code. |
| 1 | The files couldn't be written. |
| 2 | Invalid arguments, an invalid output folder or a missing data directory. |
| 130 | Interrupted. |
